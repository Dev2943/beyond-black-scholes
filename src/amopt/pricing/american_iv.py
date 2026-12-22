"""American implied volatility (Phase 5A).

The American implied volatility of a price P is the sigma at which a *named* American pricing
engine (with the contract's actual early-exercise right and the stated dividends) reproduces
P. It is model- and engine-dependent by construction, and it is never replaced by a European
BSM inversion (:func:`amopt.pricing.iv.implied_vol` refuses nothing; this module is the only
place an American price is inverted, and it always prices American exercise).

Method
------
1. **Bounds** (model-free, valid for every sigma; ``american_price_bounds``): a put lies in
   ``[max(K - S, K e^{-rT} - S e^{-qT} + PV(D), 0), K]`` and a call in
   ``[max(S - K, S e^{-qT} - PV(D) - K e^{-rT}, 0), S max(1, e^{-qT})]``. A price outside
   them has no implied volatility (PRICE_OUT_OF_BOUNDS).
2. **Bracket**: the American value is nondecreasing in sigma, so the engine's values at
   ``sigma_min`` and ``sigma_max`` bracket every attainable price. A price below P(sigma_min)
   is a BOUNDARY_SOLUTION at the floor (or not identifiable, see 4); above P(sigma_max) is
   BRACKET_EXHAUSTED (the true sigma is beyond the search cap).
3. **Root**: Brent's method on P(sigma) - price. It needs only continuity and a sign change,
   which matters because a finite-difference engine whose grid scales with sigma is
   continuous but not smooth in sigma; Newton would be unreliable.
4. **Identifiability**: early exercise makes P flat in sigma where immediate exercise is
   optimal for all low volatilities (deep in-the-money puts): P(sigma) = intrinsic on
   [0, sigma_edge]. A price at intrinsic then identifies only that sigma <= sigma_edge
   (NOT_IDENTIFIABLE, with that interval). More generally the price precision (engine error
   plus rounding) divided by vega is the sigma uncertainty; when it exceeds
   ``max_rel_uncertainty`` the root is reported but flagged numerically non-identifiable.
5. **Engine error propagation**: if ``error_engine`` is given (e.g. the same FD engine on a
   finer grid, or Leisen-Reimer where cash dividends are absent), the engine error is
   |P_engine(sigma*) - P_error_engine(sigma*)| and the sigma uncertainty it induces is that
   error over the American vega. The interval of sigmas consistent with the price given the
   engine error is reported separately from the bid-ask interval.
6. **Bid-ask interval**: bid and ask are inverted separately into the interval of American
   sigmas consistent with the quote (with endpoint kinds, as in ``amopt.pricing.iv``).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from scipy.optimize import brentq

from amopt.pricing.contracts import (
    ContractPrice,
    ExerciseStyle,
    MarketState,
    Pricer,
    VanillaContract,
)
from amopt.pricing.iv import BoundKind, IVStatus

__all__ = [
    "AmericanIVResult",
    "american_implied_vol",
    "american_price_bounds",
]


@dataclass(frozen=True)
class AmericanIVResult:
    iv: float  # SUCCESS: the root; BOUNDARY_SOLUTION: the floor; otherwise NaN
    status: IVStatus
    reason: str
    engine: str
    root: float = math.nan
    price_bounds: tuple[float, float] = (math.nan, math.nan)
    bracket_prices: tuple[float, float] = (math.nan, math.nan)
    vega: float = math.nan  # dP/dsigma of the engine at the root (per unit sigma)
    engine_error: float = math.nan  # |P_engine - P_error_engine| at the root
    sigma_engine_uncertainty: float = math.nan  # engine_error / vega
    engine_interval: tuple[float, float] = (math.nan, math.nan)
    interval: tuple[float, float] | None = None  # from bid / ask
    interval_kinds: tuple[BoundKind, BoundKind] | None = None
    identifiable_interval: tuple[float, float] | None = None  # when NOT_IDENTIFIABLE
    numerically_identifiable: bool | None = None
    function_evals: int = 0
    diagnostics: dict[str, float] = field(default_factory=dict)
    #: why an interval or an engine-error estimate is missing (text; empty when nothing is)
    notes: tuple[str, ...] = ()

    @property
    def diagnostics_text(self) -> str:
        return "; ".join(self.notes)

    @property
    def ok(self) -> bool:
        return self.status is IVStatus.SUCCESS


def american_price_bounds(contract: VanillaContract, state: MarketState) -> tuple[float, float]:
    """Model-free bounds on an American price (every sigma >= 0).

    Lower: immediate exercise, and the European lower bound (an American option is worth at
    least its European twin), using the spot-drop dividend model (ADR-0014; dividends capped
    at the spot). Upper: a put is worth at most K; a call at most S max(1, e^{-qT})."""
    S, K, T = state.spot, contract.strike, contract.maturity
    r, q = state.rate, state.dividend_yield
    pv = sum(d.amount * math.exp(-r * d.time) for d in state.cash_dividends if d.time < T)
    pv = min(pv, S)
    disc_q = math.exp(-q * T)
    if contract.is_call:
        lo = max(S - K, S * disc_q - pv - K * math.exp(-r * T), 0.0)
        up = S * max(1.0, disc_q)
    else:
        lo = max(K - S, K * math.exp(-r * T) - S * disc_q + pv, 0.0)
        up = K
    return lo, up


def _price(
    engine: Pricer, contract: VanillaContract, state: MarketState, sigma: float
) -> ContractPrice:
    return engine.price(contract, replace(state, volatility=sigma))


def american_implied_vol(
    price: float,
    contract: VanillaContract,
    state: MarketState,
    engine: Pricer,
    *,
    bid: float | None = None,
    ask: float | None = None,
    error_engine: Pricer | None = None,
    sigma_min: float = 1e-3,
    sigma_max: float = 5.0,
    xtol: float = 1e-7,
    price_tol: float = 1e-8,
    max_rel_uncertainty: float = 1e-2,
    max_iter: int = 100,
) -> AmericanIVResult:
    """Invert an American price with ``engine`` (``state.volatility`` is ignored).

    ``price_tol`` is the absolute price tolerance used to decide that a price sits on a
    bound or on the flat (exercise-region) part of P(sigma)."""
    if contract.exercise is not ExerciseStyle.AMERICAN:
        raise ValueError(
            "american_implied_vol inverts American contracts only; use "
            "amopt.pricing.iv.implied_vol for European prices"
        )
    name = getattr(engine, "name", type(engine).__name__)
    if not (math.isfinite(price) and contract.maturity > 0 and state.spot > 0):
        return AmericanIVResult(
            math.nan, IVStatus.INVALID_INPUT, "price must be finite, T > 0 and S > 0", name
        )
    lo_b, up_b = american_price_bounds(contract, state)
    evals = 0

    def P(sig: float) -> float:
        nonlocal evals
        evals += 1
        res = _price(engine, contract, state, sig)
        if not res.ok:
            raise _EngineFailureError(f"{name} at sigma={sig:.6g}: {res.status.value}")
        return res.value

    if price < lo_b - price_tol or price > up_b + price_tol:
        return AmericanIVResult(
            math.nan,
            IVStatus.PRICE_OUT_OF_BOUNDS,
            f"price {price:.6g} outside model-free bounds [{lo_b:.6g}, {up_b:.6g}]",
            name,
            price_bounds=(lo_b, up_b),
        )
    # Some engines are invalid at very low sigma (a lattice whose branch probabilities leave
    # [0, 1] when the drift dominates). The floor is then raised geometrically to the first
    # sigma the engine supports, and the effective floor is reported; it never silently moves.
    base_diag: dict[str, float] = {}
    sig_lo = sigma_min
    while True:
        try:
            p_lo = P(sig_lo)
            break
        except _EngineFailureError as e:
            if 2.0 * sig_lo >= 0.5 * sigma_max:
                return AmericanIVResult(
                    math.nan,
                    IVStatus.NON_CONVERGENCE,
                    str(e),
                    name,
                    price_bounds=(lo_b, up_b),
                    function_evals=evals,
                )
            sig_lo *= 2.0
    if sig_lo > sigma_min:
        base_diag["sigma_floor_effective"] = sig_lo
        sigma_min = sig_lo
    try:
        p_hi = P(sigma_max)
    except _EngineFailureError as e:
        return AmericanIVResult(
            math.nan,
            IVStatus.NON_CONVERGENCE,
            str(e),
            name,
            price_bounds=(lo_b, up_b),
            function_evals=evals,
            diagnostics=dict(base_diag),
        )

    def mk(iv: float, status: IVStatus, reason: str, **kw: Any) -> AmericanIVResult:
        kw["diagnostics"] = {**base_diag, **kw.get("diagnostics", {})}
        return AmericanIVResult(
            iv,
            status,
            reason,
            name,
            price_bounds=(lo_b, up_b),
            bracket_prices=(p_lo, p_hi),
            function_evals=evals,
            **kw,
        )

    if price > p_hi + price_tol:
        return mk(
            math.nan,
            IVStatus.BRACKET_EXHAUSTED,
            f"price above the engine value at sigma_max={sigma_max}",
        )
    if price < p_lo - price_tol:
        return mk(
            sigma_min,
            IVStatus.BOUNDARY_SOLUTION,
            f"price below the engine value at the search floor sigma={sigma_min:.4g}: the "
            "true sigma is below the floor (the engine's valid floor if it was raised)",
            root=sigma_min,
        )
    # flat region: P(sigma) == price over an interval starting at sigma_min
    if abs(price - p_lo) <= price_tol:
        try:
            edge = _flat_edge(P, sigma_min, sigma_max, p_lo, price_tol)
        except _EngineFailureError as e:
            return mk(math.nan, IVStatus.NON_CONVERGENCE, str(e))
        return mk(
            math.nan,
            IVStatus.NOT_IDENTIFIABLE,
            f"price equals the engine value for every sigma in "
            f"[{sigma_min:.3g}, {edge:.4g}] (immediate exercise optimal "
            "at low volatility)",
            identifiable_interval=(0.0, edge),
            numerically_identifiable=False,
        )
    try:
        root = brentq(
            lambda s: P(s) - price, sigma_min, sigma_max, xtol=xtol, rtol=1e-15, maxiter=max_iter
        )
        h = max(1e-4, 1e-3 * root)
        vega = (P(root + h) - P(max(sigma_min, root - h))) / (root + h - max(sigma_min, root - h))
    except (_EngineFailureError, RuntimeError, ValueError) as e:
        return mk(math.nan, IVStatus.NON_CONVERGENCE, str(e))
    diag: dict[str, float] = {}
    notes: list[str] = []
    eng_err = math.nan
    s_unc = math.nan
    eng_int = (math.nan, math.nan)
    error_engine_failed = False
    if error_engine is not None:
        ref = _price(error_engine, contract, state, root)
        if ref.ok:
            eng_err = abs(ref.value - P(root))
            diag["error_engine_price"] = ref.value
        else:
            # an engine-error estimate was requested and could not be made: the root's
            # precision is unknown, which is not the same as zero engine error
            error_engine_failed = True
            name_e = getattr(error_engine, "name", type(error_engine).__name__)
            notes.append(f"error engine {name_e} failed: {ref.status.value}")
    precision = (eng_err if math.isfinite(eng_err) else 0.0) + price_tol
    if vega > 0 and not error_engine_failed:
        s_unc = precision / vega
        eng_int = (max(0.0, root - s_unc), root + s_unc)
    ident: bool | None = (
        None if error_engine_failed else bool(vega > 0 and s_unc / root <= max_rel_uncertainty)
    )
    interval, kinds = None, None
    if bid is not None or ask is not None:
        problem = _quote_problem(bid, ask)
        if problem:
            notes.append(f"no bid-ask interval: {problem} quote")
        else:
            interval, kinds = _band(
                P, bid, ask, sigma_min, sigma_max, p_lo, p_hi, lo_b, up_b, xtol, max_iter,
                price_tol,
            )  # fmt: skip
    if error_engine_failed:
        status = IVStatus.NOT_IDENTIFIABLE
        reason = "engine error could not be measured (" + notes[0] + ")"
    elif ident:
        status, reason = IVStatus.SUCCESS, "ok"
    else:
        status = IVStatus.NOT_IDENTIFIABLE
        reason = (
            f"sigma uncertainty {s_unc:.3g} from price precision "
            f"{precision:.3g} / vega {vega:.3g} exceeds "
            f"{max_rel_uncertainty:.0%} of sigma"
        )
    return mk(
        root if status is IVStatus.SUCCESS else math.nan,
        status,
        reason,
        root=root,
        vega=vega,
        engine_error=eng_err,
        sigma_engine_uncertainty=s_unc,
        engine_interval=eng_int,
        interval=interval,
        interval_kinds=kinds,
        numerically_identifiable=ident,
        diagnostics=diag,
        notes=tuple(notes),
    )


def _quote_problem(bid: float | None, ask: float | None) -> str:
    """'' when the given edges can be inverted, else what is wrong with them."""
    for x in (bid, ask):
        if x is not None and not math.isfinite(x):
            return "non-finite"
        if x is not None and x < 0:
            return "negative"
    if bid is not None and ask is not None and bid > ask:
        return "crossed"
    return ""


class _EngineFailureError(RuntimeError):
    pass


def _flat_edge(
    P: Callable[[float], float], lo: float, hi: float, p_flat: float, tol: float
) -> float:
    """Largest sigma at which P is still within tol of its flat value (bisection)."""
    a, b = lo, hi
    for _ in range(60):
        m = 0.5 * (a + b)
        if P(m) <= p_flat + tol:
            a = m
        else:
            b = m
        if b - a < 1e-6:
            break
    return a


def _band(
    P: Callable[[float], float],
    bid: float | None,
    ask: float | None,
    smin: float,
    smax: float,
    p_lo: float,
    p_hi: float,
    lo_b: float,
    up_b: float,
    xtol: float,
    max_iter: int,
    tol: float,
) -> tuple[tuple[float, float], tuple[BoundKind, BoundKind]]:
    def edge(x: float | None, low_side: bool) -> tuple[float, BoundKind]:
        if x is None:
            return (smin, BoundKind.SEARCH_FLOOR) if low_side else (smax, BoundKind.SEARCH_CAP)
        if x <= lo_b + tol and low_side:
            return 0.0, BoundKind.ZERO
        if x >= up_b - tol and not low_side:
            return math.inf, BoundKind.INFINITY
        if x <= p_lo + tol:
            return smin, BoundKind.SEARCH_FLOOR
        if x >= p_hi - tol:
            return smax, BoundKind.SEARCH_CAP
        try:
            return brentq(
                lambda s: P(s) - x, smin, smax, xtol=xtol, maxiter=max_iter
            ), BoundKind.FINITE
        except (RuntimeError, ValueError):
            return math.nan, BoundKind.UNRESOLVED

    a, ka = edge(bid, True)
    b, kb = edge(ask, False)
    return (a, b), (ka, kb)
