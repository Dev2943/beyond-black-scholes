"""Barone-Adesi & Whaley (1987) quadratic approximation for American calls and puts.

An APPROXIMATION benchmark only: every result carries ``diagnostics["approximation"] = True``.
It is never an exact reference, and its error against converged numerical methods is model
approximation error, reported separately from discretisation error (validation harness).

Source verified against the paper (J. Finance 42(2):301-320, June 1987; scanned copy supplied
in the session, docs/phase2/literature.md L-BAW):
- p. 303 eqs (5)-(6): c, p with cost of carry b; d1 = [ln(S/X) + (b + sigma^2/2)T]/(sigma sqrt T).
  With b = r - q these are the BSM prices with dividend yield q.
- p. 305-306 eqs (9)-(13): M = 2r/sigma^2, N = 2b/sigma^2, K(T) = 1 - e^{-rT};
  q1,2 = [-(N-1) -/+ sqrt((N-1)^2 + 4M/K)]/2.
- p. 307 eqs (18)-(20): call, S < S*: C = c + A2 (S/S*)^{q2}; S >= S*: C = S - X;
  A2 = (S*/q2){1 - e^{(b-r)T} N[d1(S*)]}; S* solves (19)
  S* - X = c(S*, T) + {1 - e^{(b-r)T} N[d1(S*)]} S*/q2. Footnote 6: if b >= r use (5).
- p. 308 eqs (23)-(25): put, S > S**: P = p + A1 (S/S**)^{q1}; S <= S**: P = X - S;
  A1 = -(S**/q1){1 - e^{(b-r)T} N[-d1(S**)]}; S** solves (24)
  X - S** = p(S**, T) - {1 - e^{(b-r)T} N[-d1(S**)]} S**/q1.
- p. 309 eqs (26)-(29): Newton iteration on the tangent of the RHS, slope (27)
  b_i = e^{(b-r)T} N[d1](1 - 1/q2) + [1 - e^{(b-r)T} n[d1]/(sigma sqrt T)]/q2, update (28),
  stop at |LHS - RHS|/X < 1e-5 (29). This implementation iterates to 1e-12 (the paper's 1e-5 is
  available as ``newton_tol``) and falls back to bisection on a bracket if Newton fails.
- p. 310 eqs (30)-(33): seeds S*(inf) = X/[1 - 1/q2(inf)], q2(inf) with 4M in place of 4M/K,
  S* = X + [S*(inf) - X][1 - e^{h2}], h2 = -(bT + 2 sigma sqrt T) X/[S*(inf) - X];
  S** = S**(inf) + [X - S**(inf)] e^{h1}, h1 = (bT - 2 sigma sqrt T) X/[X - S**(inf)].
  Footnote 9: b in the put exponent bounded above by 0.6 sigma/sqrt T (seed only).

Applicability (statuses, never silent):
- European contracts, cash dividends: UNSUPPORTED (not what the approximation is for).
- r <= 0: UNSUPPORTED. The derivation (p. 306) uses M/K > 0 with r > 0, and with r < 0 the exercise
  region can be bounded (double continuation region), which one critical price cannot represent.
- T > 1: computed, flagged ``outside_recommended_range`` (p. 318: for T > 1 use finite
  differences or binomial).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final

from scipy.special import ndtr

from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import (
    ContractPrice,
    ExerciseStyle,
    MarketState,
    PricingStatus,
    VanillaContract,
)

SQRT_2PI: Final = math.sqrt(2.0 * math.pi)


def _n(x: float) -> float:
    return math.exp(-0.5 * x * x) / SQRT_2PI


def _N(x: float) -> float:
    return float(ndtr(x))


@dataclass(frozen=True, slots=True)
class Critical:
    value: float
    iterations: int
    method: str  # "newton" or "bisection"
    residual: float  # |LHS - RHS| / X at the returned value


def _euro(S: float, X: float, T: float, r: float, b: float, v: float, call: bool) -> float:
    return float(bsm_price(S, X, T, r, r - b, v, is_call=call).price)


def _d1(S: float, X: float, T: float, b: float, v: float) -> float:
    return (math.log(S / X) + (b + 0.5 * v * v) * T) / (v * math.sqrt(T))


def critical_price(X: float, T: float, r: float, b: float, v: float, call: bool,
                   newton_tol: float = 1e-12, max_iter: int = 200) -> Critical:  # fmt: skip
    """S* (call) or S** (put) from eqs (19)/(24) with the seeds (31)/(33)."""
    M, N, K = 2.0 * r / (v * v), 2.0 * b / (v * v), -math.expm1(-r * T)
    vt = v * math.sqrt(T)
    g = math.exp((b - r) * T)
    disc = math.sqrt((N - 1.0) ** 2 + 4.0 * M / K)
    disc_inf = math.sqrt((N - 1.0) ** 2 + 4.0 * M)
    if call:
        q = 0.5 * (-(N - 1.0) + disc)
        q_inf = 0.5 * (-(N - 1.0) + disc_inf)
        s_inf = X / (1.0 - 1.0 / q_inf)
        h = -(b * T + 2.0 * vt) * X / (s_inf - X)
        s = X + (s_inf - X) * (1.0 - math.exp(h))

        def F(S: float) -> tuple[float, float]:
            d1 = _d1(S, X, T, b, v)
            rhs = _euro(S, X, T, r, b, v, True) + (1.0 - g * _N(d1)) * S / q
            slope = g * _N(d1) * (1.0 - 1.0 / q) + (1.0 - g * _n(d1) / vt) / q  # (27)
            return (S - X) - rhs, slope  # LHS - RHS, dRHS/dS

        lo_b, hi_b = X, max(2.0 * s_inf, 4.0 * X)
    else:
        q = 0.5 * (-(N - 1.0) - disc)
        q_inf = 0.5 * (-(N - 1.0) - disc_inf)
        s_inf = X / (1.0 - 1.0 / q_inf)
        b_seed = min(b, 0.6 * v / math.sqrt(T))  # footnote 9
        h = (b_seed * T - 2.0 * vt) * X / (X - s_inf)
        s = s_inf + (X - s_inf) * math.exp(h)

        def F(S: float) -> tuple[float, float]:
            d1 = _d1(S, X, T, b, v)
            rhs = _euro(S, X, T, r, b, v, False) - (1.0 - g * _N(-d1)) * S / q
            slope = -g * _N(-d1) - ((1.0 - g * _N(-d1)) + g * _n(d1) / vt) / q
            return (X - S) - rhs, slope

        lo_b, hi_b = max(1e-12 * X, min(s_inf, X) * 1e-3), X
    for it in range(1, max_iter + 1):
        f, slope = F(s)
        if abs(f) / X < newton_tol:
            return Critical(s, it, "newton", abs(f) / X)
        # tangent of the RHS meets the LHS: call LHS slope +1, put LHS slope -1 (eq. 28)
        den = (1.0 - slope) if call else (1.0 + slope)
        s_new = s + f / den if den != 0.0 else math.nan
        if not (math.isfinite(s_new) and s_new > 0.0):
            break
        s = s_new
    # bisection fallback on [lo_b, hi_b] (f changes sign across the critical price)
    flo, fhi = F(lo_b)[0], F(hi_b)[0]
    if not flo * fhi < 0.0:
        return Critical(math.nan, max_iter, "failed", math.nan)
    for it in range(1, 400):
        mid = 0.5 * (lo_b + hi_b)
        fm = F(mid)[0]
        if abs(fm) / X < newton_tol or hi_b - lo_b < 1e-15 * X:
            return Critical(mid, it, "bisection", abs(fm) / X)
        if fm * flo < 0.0:
            hi_b, fhi = mid, fm
        else:
            lo_b, flo = mid, fm
    return Critical(0.5 * (lo_b + hi_b), 400, "bisection", math.nan)


def baw_price(S: float, X: float, T: float, r: float, q: float, v: float, call: bool,
              newton_tol: float = 1e-12) -> tuple[float, dict[str, object]]:  # fmt: skip
    """BAW value and diagnostics. Preconditions (checked by the engine): S, X, T, v > 0,
    r > 0."""
    b = r - q
    diag: dict[str, object] = {"approximation": True, "method": "Barone-Adesi & Whaley (1987)",
                               "cost_of_carry_b": b}  # fmt: skip
    euro = _euro(S, X, T, r, b, v, call)
    diag["european"] = euro
    if call and b >= r:  # footnote 6: never exercised early
        diag["regime"] = "no early exercise (b >= r): European formula (5)"
        return euro, diag
    M, N, K = 2.0 * r / (v * v), 2.0 * b / (v * v), -math.expm1(-r * T)
    disc = math.sqrt((N - 1.0) ** 2 + 4.0 * M / K)
    g = math.exp((b - r) * T)
    crit = critical_price(X, T, r, b, v, call, newton_tol)
    diag.update({"critical_price": crit.value, "critical_iterations": crit.iterations,
                 "critical_method": crit.method, "critical_residual": crit.residual})  # fmt: skip
    if not math.isfinite(crit.value):
        return math.nan, diag
    sc = crit.value
    d1 = _d1(sc, X, T, b, v)
    if call:
        q2 = 0.5 * (-(N - 1.0) + disc)
        a2 = (sc / q2) * (1.0 - g * _N(d1))
        diag.update({"q2": q2, "A2": a2})
        value = euro + a2 * (S / sc) ** q2 if sc > S else S - X
    else:
        q1 = 0.5 * (-(N - 1.0) - disc)
        a1 = -(sc / q1) * (1.0 - g * _N(-d1))
        diag.update({"q1": q1, "A1": a1})
        value = euro + a1 * (S / sc) ** q1 if sc < S else X - S
    diag["regime"] = "exercise region" if value == (S - X if call else X - S) else "continuation"
    return value, diag


class BAWEngine:
    """Barone-Adesi & Whaley (1987) approximation implementing ``Pricer`` (American only)."""

    name = "baw_approximation"

    def __init__(self, newton_tol: float = 1e-12) -> None:
        self.newton_tol = newton_tol

    def price(self, contract: VanillaContract, state: MarketState) -> ContractPrice:
        S, X, T = state.spot, contract.strike, contract.maturity
        r, q, v = state.rate, state.dividend_yield, state.volatility

        def result(value: float, status: PricingStatus, **d: object) -> ContractPrice:
            return ContractPrice(value=value, status=status, engine=self.name, contract=contract,
                                 state=state, diagnostics={"approximation": True, **d})  # fmt: skip

        if contract.exercise is not ExerciseStyle.AMERICAN:
            return result(math.nan, PricingStatus.UNSUPPORTED,
                          reason="BAW approximates American exercise only")  # fmt: skip
        if state.cash_dividends:
            why = "BAW (1987) assumes a constant proportional carry, no cash dividends"
            return result(math.nan, PricingStatus.UNSUPPORTED, reason=why)
        if not (r > 0.0):
            return result(math.nan, PricingStatus.UNSUPPORTED,
                          reason=("BAW (1987) requires r > 0 (K(T) = 1 - e^{-rT} > 0; with r < 0 "
                                  "the exercise region can be bounded)"))  # fmt: skip
        if not (S > 0.0 and T > 0.0 and v > 0.0) or not all(
            math.isfinite(z) for z in (S, X, T, r, q, v)
        ):
            return result(math.nan, PricingStatus.UNSUPPORTED,
                          reason="BAW needs S, T, sigma > 0 and finite inputs")  # fmt: skip
        if v * math.sqrt(T) > 50.0 or abs(r * T) > 50.0 or abs(q * T) > 50.0:
            return result(math.nan, PricingStatus.OUT_OF_DOMAIN,
                          reason="BAW inputs outside the evaluated domain")  # fmt: skip
        value, diag = baw_price(S, X, T, r, q, v, contract.is_call, self.newton_tol)
        diag["outside_recommended_range"] = T > 1.0  # p. 318
        if not math.isfinite(value):
            return result(math.nan, PricingStatus.NUMERICAL_FAILURE,
                          reason="critical price not found", **diag)  # fmt: skip
        return result(value, PricingStatus.OK, **diag)
