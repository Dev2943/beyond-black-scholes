"""Robust Black-Scholes-Merton implied volatility (European, continuous dividend yield).

Design (ADR-0008, ADR-0009; mathematics in docs/phase1ab/mathematics.md):

* **Transform.** The quote is converted to the price of the out-of-the-money equivalent option by
  put-call parity, then normalised: b* = OTM price / (sqrt(F K) e^{-rT}). The solver finds
  u = ln(sigma sqrt T) with ln b(x, e^u) = ln b*. Working with ln b keeps relative precision for
  premiums down to the smallest float64. Working in ln sigma makes the objective close to
  linear across tails and the wings.
* **Solvers.** Brent (zeroin, the default), bisection, and safeguarded Newton. All three start
  from the same verified sign-change bracket and stop on the same bracket-width criterion, so
  their iteration counts are comparable.
* **Success is not a residual test.** SUCCESS needs four things:
  (i) the solver reached the bracket tolerance;
  (ii) the residual is consistent with the price's precision;
  (iii) the root is strictly inside the search range;
  (iv) the price determines sigma to within ``max_rel_uncertainty``.
  For (iv), the precision of the price is propagated into sigma through the elasticity
  d ln b / d ln s. That precision includes float64 rounding of the quote, the parity
  subtraction, rounding of ln(F/K), and the kernel's measured evaluation error.
  So a tiny premium with full relative precision is identifiable. A deep-ITM quote whose time
  value is lost in the parity subtraction is not.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

import numpy as np
from numpy.typing import ArrayLike
from scipy.special import log_ndtr

from amopt.pricing._kernel import SQRT_2PI, log_norm_otm_scalar
from amopt.pricing.bsm import MAX_EXPONENT, MAX_LOG_SCALE, MAX_TOTAL_VOL

EPS: Final = float(np.finfo(np.float64).eps)

#: Bound on the kernel's relative evaluation error: KERNEL_REL_ERROR_EPS * eps plus
#: KERNEL_LOG_ERROR_EPS * eps * |ln b| (rounding of the Gaussian exponent -x^2/(2 s^2)).
#: The stability report measured both on 6,000 points against 50-digit mpmath:
#: - the |ln b| part peaks at about 2 eps |ln b|;
#: - the constant part reaches at most 9.4 eps.
#: Both bounds below have a margin of at least 2x over those figures.
KERNEL_REL_ERROR_EPS: Final = 32.0
KERNEL_LOG_ERROR_EPS: Final = 4.0

_ITER_TOL_EPS: Final = 4.0
_SUBNORMAL: Final = 5e-324


class IVStatus(StrEnum):
    SUCCESS = "SUCCESS"
    INVALID_INPUT = "INVALID_INPUT"
    PRICE_OUT_OF_BOUNDS = "PRICE_OUT_OF_BOUNDS"
    BOUNDARY_SOLUTION = "BOUNDARY_SOLUTION"
    NOT_IDENTIFIABLE = "NOT_IDENTIFIABLE"
    BRACKET_EXHAUSTED = "BRACKET_EXHAUSTED"
    NON_CONVERGENCE = "NON_CONVERGENCE"
    #: Valid inputs outside the supported numerical domain (same domain as amopt.pricing.bsm).
    OUT_OF_DOMAIN = "OUT_OF_DOMAIN"


class BoundKind(StrEnum):
    """What an endpoint of a sigma interval means (audit finding 5).

    Only ``ZERO`` and ``INFINITY`` are mathematical no-arbitrage boundaries. ``SEARCH_CAP`` and
    ``SEARCH_FLOOR`` are limits of the finite numerical search: the true endpoint lies beyond
    them, and the reported number is the search limit itself, never 0 or inf.
    """

    FINITE = "finite"
    ZERO = "zero"  # sigma = 0: price at (or within precision of) the lower bound
    INFINITY = "infinity"  # sigma -> inf: price at (or within precision of) the upper bound
    SEARCH_CAP = "search_cap"  # true endpoint > sigma_max; value reported = sigma_max
    SEARCH_FLOOR = "search_floor"  # true endpoint below the smallest sigma searched
    UNRESOLVED = "unresolved"  # the edge's own inversion did not converge


_Edge = tuple[float, BoundKind]


class IVMethod(StrEnum):
    BRENT = "brent"
    BISECTION = "bisection"
    NEWTON = "newton"


@dataclass(frozen=True, slots=True)
class IVResult:
    """Outcome of one implied-volatility inversion.

    ``iv`` is set only for SUCCESS (the estimate) and BOUNDARY_SOLUTION (0.0 or inf). In every
    other case it is NaN. ``root`` keeps the solver's answer whenever one exists, so a caller can
    inspect a NOT_IDENTIFIABLE root without mistaking it for a result.
    """

    iv: float
    status: IVStatus
    reason: str
    method: IVMethod
    root: float = math.nan
    iterations: int = 0
    function_evals: int = 0
    residual: float = math.nan
    residual_rel_otm: float = math.nan
    vega: float = math.nan
    bracket: tuple[float, float] = (math.nan, math.nan)
    sigma_rel_uncertainty: float = math.nan
    precision_interval: tuple[float, float] = (math.nan, math.nan)
    interval: tuple[float, float] | None = None
    diagnostics: dict[str, float] = field(default_factory=dict)
    #: Meaning of each endpoint of ``precision_interval`` and ``interval`` (see BoundKind).
    precision_interval_kinds: tuple[BoundKind, BoundKind] | None = None
    interval_kinds: tuple[BoundKind, BoundKind] | None = None
    #: The four questions kept apart (audit finding 5). None means "not applicable / not asked".
    #: converged: the root finder met its bracket tolerance with a consistent residual.
    converged: bool | None = None
    #: numerically_identifiable: price precision pins sigma to max_rel_uncertainty.
    numerically_identifiable: bool | None = None
    #: economically_identifiable: True if the bid/ask band maps to a finite sigma interval;
    #: False if it spans both mathematical bounds; None if no band or only partly bounded.
    economically_identifiable: bool | None = None
    #: Price fixed independently of sigma (T = 0 or S = 0); NaN otherwise.
    deterministic_price: float = math.nan

    @property
    def ok(self) -> bool:
        return self.status is IVStatus.SUCCESS


# --------------------------------------------------------------------------------------------
# Scalar helpers
# --------------------------------------------------------------------------------------------


def _log_moneyness(S: float, K: float) -> float:
    ratio = S / K
    if 0.5 < ratio < 2.0:
        return math.log1p((S - K) / K)
    if 1e-300 < ratio < 1e300:
        return math.log(ratio)
    return math.log(S) - math.log(K)


@dataclass(frozen=True, slots=True)
class _Problem:
    x: float  # log forward moneyness ln(F/K)
    xe: float  # -|x|, the OTM-equivalent moneyness
    log_scale: float  # ln(sqrt(F K) e^{-rT})
    sqrtT: float
    upper_otm: float  # min(S e^{-qT}, K e^{-rT}): supremum of the OTM price
    parity_abs_err: float  # rounding error bound of the parity subtraction
    x_abs_err: float  # rounding error bound of x


def _f_and_slope(p: _Problem, u: float, log_b_target: float) -> tuple[float, float, float]:
    """Return (f, df/du, ln b) with f(u) = ln b(xe, e^u) - ln b*.

    df/du = d ln b / d ln s = s * b_s / b is formed in log space, so it stays finite when s,
    b and the normalised vega b_s are all far below the float64 range.
    """
    s = math.exp(u)
    log_b = log_norm_otm_scalar(p.xe, s) if s > 0.0 else -math.inf
    if not math.isfinite(log_b):
        return -math.inf, math.inf, log_b
    slope = math.exp(min(u + _log_vega_n(p.xe, s) - log_b, 700.0))
    return log_b - log_b_target, slope, log_b


def _log_vega_n(xe: float, s: float) -> float:
    """ln(d b / d s) = ln phi(x/s) - s^2/8."""
    z = xe / s
    return -0.5 * z * z - 0.125 * s * s - math.log(SQRT_2PI)


# --------------------------------------------------------------------------------------------
# Root finders on a verified bracket f(lo) < 0 < f(hi)
# --------------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Solve:
    root: float
    lo: float
    hi: float
    iterations: int
    evals: int
    converged: bool
    reason: str


def _tol(u: float) -> float:
    return _ITER_TOL_EPS * EPS * max(1.0, abs(u))


def _bisection(f: Callable[[float], float], lo: float, hi: float, max_iter: int) -> _Solve:
    evals = 0
    for it in range(1, max_iter + 1):
        mid = 0.5 * (lo + hi)
        if hi - lo <= _tol(mid) or mid <= lo or mid >= hi:
            return _Solve(mid, lo, hi, it - 1, evals, True, "bracket width below tolerance")
        fm = f(mid)
        evals += 1
        if fm == 0.0:
            return _Solve(mid, mid, mid, it, evals, True, "exact zero")
        if fm < 0.0:
            lo = mid
        else:
            hi = mid
    return _Solve(0.5 * (lo + hi), lo, hi, max_iter, evals, False, "max_iter reached")


def _brent(
    f: Callable[[float], float], a: float, b: float, fa: float, fb: float, max_iter: int
) -> _Solve:
    """Brent's zeroin (Brent 1973, ch. 4). The bracket [b, c] always has a sign change."""
    c, fc = a, fa
    d = e = b - a
    evals = 0
    for it in range(1, max_iter + 1):
        if (fb > 0.0) == (fc > 0.0):
            c, fc = a, fa
            d = e = b - a
        if abs(fc) < abs(fb):
            a, b, c = b, c, b
            fa, fb, fc = fb, fc, fb
        tol = 0.5 * _tol(b)
        m = 0.5 * (c - b)
        if abs(m) <= tol or fb == 0.0:
            lo, hi = (b, c) if b < c else (c, b)
            reason = "exact zero" if fb == 0.0 else "bracket width below tolerance"
            return _Solve(b, lo, hi, it - 1, evals, True, reason)
        if abs(e) < tol or abs(fa) <= abs(fb):
            d = e = m
        else:
            s = fb / fa
            if a == c:
                p = 2.0 * m * s
                q = 1.0 - s
            else:
                qq = fa / fc
                r = fb / fc
                p = s * (2.0 * m * qq * (qq - r) - (b - a) * (r - 1.0))
                q = (qq - 1.0) * (r - 1.0) * (s - 1.0)
            if p > 0.0:
                q = -q
            else:
                p = -p
            if 2.0 * p < min(3.0 * m * q - abs(tol * q), abs(e * q)):
                e = d
                d = p / q
            else:
                d = e = m
        a, fa = b, fb
        b = b + d if abs(d) > tol else b + math.copysign(tol, m)
        fb = f(b)
        evals += 1
    lo, hi = (b, c) if b < c else (c, b)
    return _Solve(b, lo, hi, max_iter, evals, False, "max_iter reached")


def _newton(
    fs: Callable[[float], tuple[float, float]], lo: float, hi: float, u0: float, max_iter: int
) -> _Solve:
    """Newton on ln b vs ln s, kept inside the bracket; falls back to bisection when a step
    leaves the bracket or |f| fails to halve over two steps."""
    u = min(max(u0, lo), hi)
    if not lo < u < hi:
        u = 0.5 * (lo + hi)
    evals = 0
    f_hist: list[float] = []
    for it in range(1, max_iter + 1):
        fu, dfu = fs(u)
        evals += 1
        if fu == 0.0:
            return _Solve(u, u, u, it, evals, True, "exact zero")
        if fu < 0.0:
            lo = u
        else:
            hi = u
        f_hist.append(abs(fu))
        step = -fu / dfu if dfu > 0.0 and math.isfinite(dfu) else math.nan
        un = u + step
        stalled = len(f_hist) >= 3 and f_hist[-1] > 0.5 * f_hist[-3]
        if not (math.isfinite(un) and lo < un < hi) or stalled:
            un = 0.5 * (lo + hi)
        if abs(un - u) <= _tol(un) or hi - lo <= _tol(un):
            return _Solve(un, lo, hi, it, evals, True, "step below tolerance")
        u = un
    return _Solve(u, lo, hi, max_iter, evals, False, "max_iter reached")


# --------------------------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------------------------


def implied_vol(
    price: float,
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    *,
    is_call: bool,
    method: IVMethod | str = IVMethod.BRENT,
    price_lower: float | None = None,
    price_upper: float | None = None,
    sigma_max: float = 10.0,
    max_rel_uncertainty: float = 1e-4,
    price_rel_precision: float = EPS,
    max_iter: int = 200,
) -> IVResult:
    """Invert one European BSM price.

    Parameters
    ----------
    price_lower, price_upper:
        Optional bid/ask (or any price-uncertainty band) around ``price``. Each side is inverted
        separately into ``interval``. If the band reaches both no-arbitrage bounds, sigma is
        economically unidentified and the status is NOT_IDENTIFIABLE.
    sigma_max:
        Upper end of the search range. Prices needing more volatility give BRACKET_EXHAUSTED.
    max_rel_uncertainty:
        Largest relative width (half-width / sigma) of the sigma interval implied by the price's
        numerical precision that still counts as SUCCESS.
    price_rel_precision:
        Relative precision of ``price`` itself. The default treats it as an exact float64.
    """
    method = IVMethod(method)

    def fail(status: IVStatus, reason: str, **kw: object) -> IVResult:
        return IVResult(iv=math.nan, status=status, reason=reason, method=method, **kw)  # type: ignore[arg-type]

    # ---- validation ------------------------------------------------------------------
    vals = (price, S, K, T, r, q, sigma_max, price_rel_precision)
    if not all(math.isfinite(v) for v in vals) or math.isnan(max_rel_uncertainty):
        return fail(IVStatus.INVALID_INPUT, "non-finite input")
    if S < 0 or K <= 0 or T < 0 or sigma_max <= 0 or max_rel_uncertainty <= 0:
        return fail(IVStatus.INVALID_INPUT, "S<0, K<=0, T<0 or non-positive solver setting")
    if price_rel_precision < 0 or max_iter < 1:
        return fail(IVStatus.INVALID_INPUT, "negative precision or max_iter < 1")
    if abs(r * T) > MAX_EXPONENT or abs(q * T) > MAX_EXPONENT:
        return fail(IVStatus.OUT_OF_DOMAIN, "carry |rT| or |qT| above 700")
    for bound in (price_lower, price_upper):
        if bound is not None and not math.isfinite(bound):
            return fail(IVStatus.INVALID_INPUT, "non-finite price band")
    if price_lower is not None and price_lower > price:
        return fail(IVStatus.INVALID_INPUT, "price_lower > price")
    if price_upper is not None and price_upper < price:
        return fail(IVStatus.INVALID_INPUT, "price_upper < price")
    if T == 0.0 or S == 0.0:
        return _deterministic(
            price, S, K, T, r, is_call, method, price_rel_precision, price_lower, price_upper
        )
    lm = _log_moneyness(S, K)
    if abs(lm) > MAX_EXPONENT:
        return fail(IVStatus.OUT_OF_DOMAIN, "|ln(S/K)| above 700")
    if math.log(S) - q * T > MAX_LOG_SCALE or math.log(K) - r * T > MAX_LOG_SCALE:
        return fail(IVStatus.OUT_OF_DOMAIN, "S e^{-qT} or K e^{-rT} above 1e300")
    if not sigma_max * math.sqrt(T) <= MAX_TOTAL_VOL:
        return fail(IVStatus.OUT_OF_DOMAIN, "sigma_max * sqrt(T) above 1e150")

    # ---- OTM transform -----------------------------------------------------------------
    sqrtT = math.sqrt(T)
    x = lm + (r - q) * T
    sq = S * math.exp(-q * T)
    kq = K * math.exp(-r * T)
    fwd_intr = kq * math.expm1(x) if abs(x) <= 1.0 else sq - kq
    itm_part = max(fwd_intr, 0.0) if is_call else max(-fwd_intr, 0.0)
    used_parity = itm_part > 0.0
    otm_target = price - itm_part
    parity_err = 2.0 * EPS * (sq + kq) if used_parity else 0.0
    prob = _Problem(
        x=x,
        xe=-abs(x),
        log_scale=0.5 * (math.log(S) - q * T + math.log(K) - r * T),
        sqrtT=sqrtT,
        upper_otm=min(sq, kq),
        parity_abs_err=parity_err,
        x_abs_err=2.0 * EPS * (1.0 + abs(lm) + abs((r - q) * T)),
    )
    # The last term is the spacing of subnormal floats: below 2.2e-308 a price carries fewer
    # than 53 significant bits, so its relative precision is worse than eps.
    abs_prec = (
        price_rel_precision * abs(price) + parity_err + EPS * abs(otm_target) + 2.0 * _SUBNORMAL
    )
    diag: dict[str, float] = {
        "x": x,
        "otm_target": otm_target,
        "used_parity": float(used_parity),
        "abs_price_precision": abs_prec,
    }

    # ---- bid/ask interval (each side is a separate inversion) ---------------------------
    interval: tuple[float, float] | None = None
    interval_kinds: tuple[BoundKind, BoundKind] | None = None
    econ: bool | None = None
    if price_lower is not None or price_upper is not None:
        lo_p = price if price_lower is None else price_lower
        hi_p = price if price_upper is None else price_upper
        lo_e = _band_edge(lo_p, S, K, T, r, q, is_call, method, sigma_max, lower=True)
        hi_e = _band_edge(hi_p, S, K, T, r, q, is_call, method, sigma_max, lower=False)
        interval, interval_kinds = (lo_e[0], hi_e[0]), (lo_e[1], hi_e[1])
        if lo_e[1] is BoundKind.ZERO and hi_e[1] is BoundKind.INFINITY:
            econ = False
        elif lo_e[1] is BoundKind.FINITE and hi_e[1] is BoundKind.FINITE:
            econ = True
    band = {"interval": interval, "interval_kinds": interval_kinds}

    # ---- bounds ------------------------------------------------------------------------
    if otm_target < -abs_prec:
        return fail(
            IVStatus.PRICE_OUT_OF_BOUNDS,
            "price below the no-arbitrage lower bound",
            diagnostics=diag,
            **band,
        )
    if otm_target > prob.upper_otm + abs_prec:
        return fail(
            IVStatus.PRICE_OUT_OF_BOUNDS,
            "price above the no-arbitrage upper bound",
            diagnostics=diag,
            **band,
        )
    if otm_target <= abs_prec:
        hi_edge = _sigma_for_otm(prob, abs_prec, method, sigma_max)
        return IVResult(
            iv=0.0,
            status=IVStatus.BOUNDARY_SOLUTION,
            reason="price equals the lower bound within its precision; sigma = 0",
            method=method,
            precision_interval=(0.0, hi_edge[0]),
            precision_interval_kinds=(BoundKind.ZERO, hi_edge[1]),
            numerically_identifiable=False,
            economically_identifiable=econ,
            diagnostics=diag,
            **band,  # type: ignore[arg-type]
        )
    if otm_target >= prob.upper_otm - abs_prec:
        lo_edge = _sigma_for_otm(prob, prob.upper_otm - abs_prec, method, sigma_max)
        return IVResult(
            iv=math.inf,
            status=IVStatus.BOUNDARY_SOLUTION,
            reason="price equals the upper bound within its precision; sigma = inf",
            method=method,
            precision_interval=(lo_edge[0], math.inf),
            precision_interval_kinds=(lo_edge[1], BoundKind.INFINITY),
            numerically_identifiable=False,
            economically_identifiable=econ,
            diagnostics=diag,
            **band,  # type: ignore[arg-type]
        )

    log_b_target = math.log(otm_target) - prob.log_scale
    diag["log_b_target"] = log_b_target
    out = _solve(prob, log_b_target, method, sigma_max, max_iter)
    if isinstance(out, str):
        return fail(
            IVStatus.BRACKET_EXHAUSTED,
            out,
            diagnostics=diag,
            converged=False,
            economically_identifiable=econ,
            **band,
        )
    sol, f_lo, f_hi = out
    u = sol.root
    s = math.exp(u)
    sigma = s / sqrtT
    f_root, elasticity, log_b = _f_and_slope(prob, u, log_b_target)

    # ---- precision propagation -----------------------------------------------------------
    rho_eval = KERNEL_REL_ERROR_EPS * EPS + KERNEL_LOG_ERROR_EPS * EPS * abs(log_b)
    # d ln b / dx for the OTM call: 1/2 + e^{-x/2} N(d2) / b
    d2 = prob.xe / s - 0.5 * s
    log_tail = -0.5 * prob.xe + float(log_ndtr(d2)) - log_b + math.log(prob.x_abs_err)
    rho_x = 0.5 * prob.x_abs_err + math.exp(min(log_tail, 700.0))
    rho_price = abs_prec / otm_target
    rho_total = rho_price + rho_eval + rho_x
    rel_unc_first = rho_total / elasticity + _tol(u)
    (lo_sig, lo_kind), (hi_sig, hi_kind) = _precision_interval(
        prob, log_b_target, rho_total, sigma, rel_unc_first, method, sigma_max
    )
    if hi_kind is BoundKind.FINITE and lo_kind in (BoundKind.FINITE, BoundKind.ZERO):
        rel_unc = max(sigma - lo_sig, hi_sig - sigma) / sigma if sigma > 0 else math.inf
    else:  # an endpoint is a search limit, infinity or unresolved: uncertainty is unbounded
        rel_unc = math.inf
    vega = math.exp(min(prob.log_scale + _log_vega_n(prob.xe, s), 700.0)) * sqrtT
    # Same assembly as bsm_price's NORMAL regime (OTM kernel + parity), in scalar form;
    # a unit test checks it against bsm_price itself.
    model_price = math.exp(log_b + prob.log_scale) + itm_part
    diag.update(
        {
            "elasticity": elasticity,
            "rho_price": rho_price,
            "rho_eval": rho_eval,
            "rho_x": rho_x,
            "f_at_root": f_root,
            "f_bracket_lo": f_lo,
            "f_bracket_hi": f_hi,
        }
    )
    common = {
        "root": sigma,
        "iterations": sol.iterations,
        "function_evals": sol.evals,
        "residual": model_price - price,
        "residual_rel_otm": math.expm1(f_root),
        "vega": vega,
        "bracket": (math.exp(sol.lo) / sqrtT, math.exp(sol.hi) / sqrtT),
        "sigma_rel_uncertainty": rel_unc,
        "precision_interval": (lo_sig, hi_sig),
        "precision_interval_kinds": (lo_kind, hi_kind),
        "diagnostics": diag,
        "economically_identifiable": econ,
        **band,
    }
    # The root is only resolved to the bracket tolerance in u, which moves ln b by
    # elasticity * tol(u); a residual within that plus the price precision is consistent.
    residual_allowed = rho_total + 2.0 * elasticity * _tol(u) + 8.0 * EPS
    diag["residual_allowed"] = residual_allowed
    converged = sol.converged and abs(f_root) <= residual_allowed
    num_ident = rel_unc <= max_rel_uncertainty
    common["converged"] = converged
    common["numerically_identifiable"] = num_ident

    if not sol.converged:
        return fail(IVStatus.NON_CONVERGENCE, sol.reason, **common)
    if not converged:
        return fail(
            IVStatus.NON_CONVERGENCE,
            "residual larger than the price precision allows",
            **common,
        )
    if not num_ident:
        return fail(
            IVStatus.NOT_IDENTIFIABLE,
            f"price precision leaves sigma uncertain by {rel_unc:.3g} (relative)",
            **common,
        )
    if econ is False:
        return fail(
            IVStatus.NOT_IDENTIFIABLE,
            "the price band spans both no-arbitrage bounds (economically unidentified)",
            **common,
        )
    return IVResult(
        iv=sigma,
        status=IVStatus.SUCCESS,
        reason=sol.reason,
        method=method,
        **common,  # type: ignore[arg-type]
    )


def implied_vol_array(
    price: ArrayLike,
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    r: ArrayLike,
    q: ArrayLike,
    *,
    is_call: ArrayLike,
    method: IVMethod | str = IVMethod.BRENT,
    **kwargs: float,
) -> list[IVResult]:
    """Broadcast :func:`implied_vol` over arrays (a loop; each element is independent)."""
    arrs = np.broadcast_arrays(
        np.asarray(price, np.float64),
        np.asarray(S, np.float64),
        np.asarray(K, np.float64),
        np.asarray(T, np.float64),
        np.asarray(r, np.float64),
        np.asarray(q, np.float64),
        np.asarray(is_call, np.bool_),
    )
    flat = [a.ravel() for a in arrs]
    return [
        implied_vol(
            float(flat[0][i]),
            float(flat[1][i]),
            float(flat[2][i]),
            float(flat[3][i]),
            float(flat[4][i]),
            float(flat[5][i]),
            is_call=bool(flat[6][i]),
            method=method,
            **kwargs,  # type: ignore[arg-type]
        )
        for i in range(flat[0].size)
    ]


# --------------------------------------------------------------------------------------------
# Internals
# --------------------------------------------------------------------------------------------


def _solve(
    prob: _Problem, log_b_target: float, method: IVMethod, sigma_max: float, max_iter: int
) -> tuple[_Solve, float, float] | str:
    """Find a verified bracket in u = ln s, then run the chosen solver."""

    def f(u: float) -> float:
        return _f_and_slope(prob, u, log_b_target)[0]

    u_hi = math.log(sigma_max * prob.sqrtT)
    f_hi = f(u_hi)
    if not f_hi > 0.0:
        if f_hi == 0.0:
            return _Solve(u_hi, u_hi, u_hi, 0, 1, True, "exact zero at sigma_max"), 0.0, 0.0
        return "the price needs sigma > sigma_max"

    # Lower end: an asymptotic guess with ln b(u_lo) well below the target, then expand.
    L = max(-log_b_target, 1.0)
    if prob.xe < 0.0:
        u_lo = math.log(-prob.xe) - 0.5 * math.log(2.0 * (2.0 * L + 50.0))
    else:  # x = 0: b ~ s / sqrt(2 pi)
        u_lo = log_b_target + math.log(SQRT_2PI) - math.log(4.0)
    u_lo = min(u_lo, u_hi - 1.0)
    f_lo = f(u_lo)
    expansions = 0
    while f_lo >= 0.0 and expansions < 60:
        u_lo -= max(1.0, abs(u_lo))
        f_lo = f(u_lo)
        expansions += 1
    if f_lo >= 0.0:
        return "no lower bracket found"
    # The kernel returns -inf only for genuine underflow; move inside so f is finite.
    lo_in, hi_in = u_lo, u_hi
    tries = 0
    while math.isinf(f_lo) and tries < 200:
        mid = 0.5 * (lo_in + hi_in)
        fm = f(mid)
        if fm >= 0.0:
            hi_in = mid
        else:
            lo_in, f_lo = mid, fm
        tries += 1
    if math.isinf(f_lo):
        return "no finite lower bracket found"
    u_lo = lo_in

    if method is IVMethod.BRENT:
        sol = _brent(f, u_lo, u_hi, f_lo, f_hi, max_iter)
    elif method is IVMethod.BISECTION:
        sol = _bisection(f, u_lo, u_hi, max_iter)
    else:

        def fs(u: float) -> tuple[float, float]:
            v, d, _ = _f_and_slope(prob, u, log_b_target)
            return v, d

        u0 = 0.5 * math.log(-2.0 * prob.xe) if prob.xe < 0.0 else log_b_target + math.log(SQRT_2PI)
        sol = _newton(fs, u_lo, u_hi, u0, max_iter)
    return sol, f_lo, f_hi


def _sigma_for_log_b(prob: _Problem, log_b: float, method: IVMethod, sigma_max: float) -> _Edge:
    """sigma with ln b(sigma) = log_b, with the meaning of the answer.

    ln b >= the supremum x_e/2 can only be reached as sigma -> inf (a mathematical bound). Not
    reaching it by sigma_max is a search cap, reported as (sigma_max, SEARCH_CAP), never inf.
    """
    if log_b >= 0.5 * prob.xe:
        return math.inf, BoundKind.INFINITY
    out = _solve(prob, log_b, method, sigma_max, 200)
    if isinstance(out, str):
        if "sigma_max" in out:
            return sigma_max, BoundKind.SEARCH_CAP
        return 0.0, BoundKind.SEARCH_FLOOR
    sol = out[0]
    if not sol.converged:
        return math.exp(sol.root) / prob.sqrtT, BoundKind.UNRESOLVED
    return math.exp(sol.root) / prob.sqrtT, BoundKind.FINITE


def _sigma_for_otm(prob: _Problem, otm_price: float, method: IVMethod, sigma_max: float) -> _Edge:
    if otm_price <= 0.0:
        return 0.0, BoundKind.ZERO
    if otm_price >= prob.upper_otm:
        return math.inf, BoundKind.INFINITY
    return _sigma_for_log_b(prob, math.log(otm_price) - prob.log_scale, method, sigma_max)


def _precision_interval(
    prob: _Problem,
    log_b_target: float,
    rho: float,
    sigma: float,
    rel_first_order: float,
    method: IVMethod,
    sigma_max: float,
) -> tuple[_Edge, _Edge]:
    """sigma range whose prices are within the relative precision rho of the target."""
    if rel_first_order < 1e-3:
        return (
            (sigma * (1.0 - rel_first_order), BoundKind.FINITE),
            (sigma * (1.0 + rel_first_order), BoundKind.FINITE),
        )
    lo: _Edge = (
        (0.0, BoundKind.ZERO)
        if rho >= 1.0
        else _sigma_for_log_b(prob, log_b_target + math.log1p(-rho), method, sigma_max)
    )
    hi = _sigma_for_log_b(prob, log_b_target + math.log1p(rho), method, sigma_max)
    return lo, hi


def _band_edge(
    p: float,
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    is_call: bool,
    method: IVMethod,
    sigma_max: float,
    *,
    lower: bool,
) -> _Edge:
    """Inversion of one side of a price band, keeping the meaning of every endpoint."""
    res = implied_vol(
        p,
        S,
        K,
        T,
        r,
        q,
        is_call=is_call,
        method=method,
        sigma_max=sigma_max,
        max_rel_uncertainty=math.inf,
    )
    if res.status is IVStatus.SUCCESS or (
        res.status is IVStatus.NOT_IDENTIFIABLE and math.isfinite(res.root)
    ):
        return res.root, BoundKind.FINITE
    if res.status is IVStatus.BOUNDARY_SOLUTION:
        return (0.0, BoundKind.ZERO) if res.iv == 0.0 else (math.inf, BoundKind.INFINITY)
    if res.status is IVStatus.PRICE_OUT_OF_BOUNDS:
        return (0.0, BoundKind.ZERO) if "below" in res.reason else (math.inf, BoundKind.INFINITY)
    if res.status is IVStatus.BRACKET_EXHAUSTED:
        if "sigma_max" in res.reason:
            return sigma_max, BoundKind.SEARCH_CAP
        return 0.0, BoundKind.SEARCH_FLOOR
    return (0.0 if lower else sigma_max), BoundKind.UNRESOLVED


def _deterministic(
    price: float,
    S: float,
    K: float,
    T: float,
    r: float,
    is_call: bool,
    method: IVMethod,
    price_rel_precision: float,
    price_lower: float | None,
    price_upper: float | None,
) -> IVResult:
    """T = 0 or S = 0: the price is fixed independently of sigma (audit finding 2).

    The quote is first checked against that unique price. Only a consistent quote is
    NOT_IDENTIFIABLE (every sigma >= 0 reproduces it); an inconsistent one is
    PRICE_OUT_OF_BOUNDS, because no sigma can produce it.
    """
    if T == 0.0:
        det = max(S - K, 0.0) if is_call else max(K - S, 0.0)
        scale = S + K
        why = "T = 0: the value is the intrinsic value"
    else:  # S == 0, T > 0: GBM is absorbed at 0
        kq = K * math.exp(-r * T)
        det = 0.0 if is_call else kq
        scale = kq
        why = "S = 0: the value is 0 for a call and K e^{-rT} for a put"
    tol = price_rel_precision * abs(price) + 2.0 * EPS * scale + 2.0 * _SUBNORMAL
    band_lo = price if price_lower is None else price_lower
    band_hi = price if price_upper is None else price_upper
    has_band = price_lower is not None or price_upper is not None
    band_ok = band_lo - tol <= det <= band_hi + tol
    diag = {"deterministic_price": det, "abs_price_precision": tol}
    if abs(price - det) > tol:
        side = "below" if price < det else "above"
        return IVResult(
            iv=math.nan,
            status=IVStatus.PRICE_OUT_OF_BOUNDS,
            reason=f"{why} ({det!r}); the price is {side} it, so no sigma reproduces it",
            method=method,
            deterministic_price=det,
            economically_identifiable=None,
            interval=(math.nan, math.nan) if has_band and not band_ok else None,
            diagnostics=diag,
        )
    every = ((0.0, math.inf), (BoundKind.ZERO, BoundKind.INFINITY))
    return IVResult(
        iv=math.nan,
        status=IVStatus.NOT_IDENTIFIABLE,
        reason=f"{why} ({det!r}); the price matches it and every sigma >= 0 reproduces it",
        method=method,
        deterministic_price=det,
        precision_interval=every[0],
        precision_interval_kinds=every[1],
        interval=every[0] if has_band else None,
        interval_kinds=every[1] if has_band else None,
        numerically_identifiable=False,
        economically_identifiable=False if has_band else None,
        diagnostics=diag,
    )
