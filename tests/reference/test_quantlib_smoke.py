"""Phase 0 Task 0.4: QuantLib European-option smoke test.

QuantLib is an *independent reference*, not the source of truth (ADR-0003).
This test checks three implementations against each other on documented inputs:

1. QuantLib 1.40 ``AnalyticEuropeanEngine`` (Black-Scholes-Merton process).
2. The closed form evaluated in float64 with ``scipy.special.ndtr``.
3. The closed form evaluated at 50 significant digits with mpmath.

The closed forms here live in the test on purpose: Phase 0 must not create
``amopt.pricing``. They are the textbook Black-Scholes-Merton formulas with a
continuous dividend yield q:

    d1 = [ln(S/K) + (r - q + sigma^2/2) T] / (sigma sqrt T),  d2 = d1 - sigma sqrt T
    C  = S e^{-qT} N(d1) - K e^{-rT} N(d2)
    P  = K e^{-rT} N(-d2) - S e^{-qT} N(-d1)

Conventions made explicit for QuantLib: rates and yield are continuously
compounded, day count Actual/365 Fixed, and the dates are chosen so that
T = days/365 exactly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import mpmath as mp
import pytest
from scipy.special import ndtr

ql = pytest.importorskip("QuantLib")

pytestmark = pytest.mark.reference


@dataclass(frozen=True)
class Case:
    S: float
    K: float
    r: float
    q: float
    sigma: float
    days: int  # calendar days between evaluation and expiry; T = days / 365

    @property
    def T(self) -> float:
        return self.days / 365.0


CASES = [
    Case(S=100.0, K=100.0, r=0.05, q=0.00, sigma=0.20, days=365),  # T = 1 exactly
    Case(S=42.0, K=40.0, r=0.10, q=0.00, sigma=0.20, days=365 // 2 + 1),  # T = 183/365
    Case(S=100.0, K=110.0, r=0.03, q=0.02, sigma=0.35, days=730),  # with dividend yield
]

EVAL_DATE = ql.Date(2, 1, 2025)


def closed_form_float(c: Case, call: bool) -> float:
    sq = c.sigma * math.sqrt(c.T)
    d1 = (math.log(c.S / c.K) + (c.r - c.q + 0.5 * c.sigma**2) * c.T) / sq
    d2 = d1 - sq
    df_r, df_q = math.exp(-c.r * c.T), math.exp(-c.q * c.T)
    if call:
        return float(c.S * df_q * ndtr(d1) - c.K * df_r * ndtr(d2))
    return float(c.K * df_r * ndtr(-d2) - c.S * df_q * ndtr(-d1))


def closed_form_mp(c: Case, call: bool) -> mp.mpf:
    with mp.workdps(50):
        S, K, r, q, s = (mp.mpf(str(x)) for x in (c.S, c.K, c.r, c.q, c.sigma))
        T = mp.mpf(c.days) / 365
        sq = s * mp.sqrt(T)
        d1 = (mp.log(S / K) + (r - q + s**2 / 2) * T) / sq
        d2 = d1 - sq
        N = lambda x: mp.ncdf(x)  # noqa: E731
        if call:
            return S * mp.e ** (-q * T) * N(d1) - K * mp.e ** (-r * T) * N(d2)
        return K * mp.e ** (-r * T) * N(-d2) - S * mp.e ** (-q * T) * N(-d1)


def quantlib_price(c: Case, call: bool) -> float:
    ql.Settings.instance().evaluationDate = EVAL_DATE
    dc = ql.Actual365Fixed()
    expiry = EVAL_DATE + c.days
    assert dc.yearFraction(EVAL_DATE, expiry) == pytest.approx(c.T, abs=0, rel=0)
    payoff = ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, c.K)
    option = ql.VanillaOption(payoff, ql.EuropeanExercise(expiry))
    spot = ql.QuoteHandle(ql.SimpleQuote(c.S))
    rts = ql.YieldTermStructureHandle(ql.FlatForward(EVAL_DATE, c.r, dc, ql.Continuous))
    qts = ql.YieldTermStructureHandle(ql.FlatForward(EVAL_DATE, c.q, dc, ql.Continuous))
    vts = ql.BlackVolTermStructureHandle(
        ql.BlackConstantVol(EVAL_DATE, ql.NullCalendar(), c.sigma, dc)
    )
    process = ql.BlackScholesMertonProcess(spot, qts, rts, vts)
    option.setPricingEngine(ql.AnalyticEuropeanEngine(process))
    return float(option.NPV())


# Tolerance: 1e-12 absolute on prices of order 1-20. Both float64 evaluations
# are a handful of correctly-rounded operations plus a normal CDF accurate to
# ~1e-16 relative; observed differences are ~1e-14. 1e-12 leaves two orders of
# headroom without being loose enough to hide a convention error (a one-day
# year-fraction slip moves these prices by ~1e-2).
TOL = 1e-12


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"S{c.S}-K{c.K}-q{c.q}-d{c.days}")
@pytest.mark.parametrize("call", [True, False], ids=["call", "put"])
def test_quantlib_matches_closed_form(case: Case, call: bool) -> None:
    exact = closed_form_mp(case, call)
    f64 = closed_form_float(case, call)
    qlp = quantlib_price(case, call)
    assert abs(f64 - float(exact)) < TOL
    assert abs(qlp - float(exact)) < TOL


def test_put_call_parity_in_quantlib() -> None:
    c = CASES[2]
    lhs = quantlib_price(c, True) - quantlib_price(c, False)
    rhs = c.S * math.exp(-c.q * c.T) - c.K * math.exp(-c.r * c.T)
    assert abs(lhs - rhs) < TOL
