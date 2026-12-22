"""amopt FD PDE vs QuantLib 1.40 FdBlackScholesVanillaEngine, and the theta-definition check.

QuantLib is a reference, not ground truth: both libraries are second-order-in-space FD solvers
with different meshes, boundary treatments and LCP handling, so prices are compared after each
side's own Richardson extrapolation, within twice the measured maximum spread (3.6e-5).

Theta: QuantLib's FD theta is (V(t + h) - V(t))/h with h = 0.99 * min(1/365, first stopping
time) (ql/methods/finitedifferences/solvers/fdm1dimsolver.cpp, Fdm1DimSolver constructor and
thetaAt), a one-sided calendar difference over ~1 day, not the instantaneous dV/dt.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from amopt.pricing.bsm import bsm_greeks, bsm_price
from amopt.pricing.contracts import MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine

ql: Any = pytest.importorskip("QuantLib")
TODAY = ql.Date(2, 1, 2025)
DC = ql.Actual365Fixed()
H_QL = 0.99 / 365.0


def _qfd(S: float, K: float, days: int, r: float, q: float, v: float, call: bool, am: bool,
         n: int) -> tuple[float, float]:  # fmt: skip
    ql.Settings.instance().evaluationDate = TODAY
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(S)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, q, DC, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, r, DC, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(TODAY, ql.NullCalendar(), v, DC)),
    )
    ex = ql.AmericanExercise(TODAY, TODAY + days) if am else ql.EuropeanExercise(TODAY + days)
    o = ql.VanillaOption(ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K), ex)
    o.setPricingEngine(ql.FdBlackScholesVanillaEngine(proc, n, n))
    return float(o.NPV()), float(o.theta())


def test_quantlib_fd_theta_is_a_one_day_forward_difference() -> None:
    """European put S36 K40 T1 r6%: QuantLib FD theta converges to the 0.99-day forward
    difference of the exact BSM price (-0.0053742), not to the analytic theta (-0.0050582)."""
    S, K, T, r, q, v = 36.0, 40.0, 1.0, 0.06, 0.0, 0.2
    analytic = float(bsm_greeks(S, K, T, r, q, v, is_call=False).theta)
    fwd = (float(bsm_price(S, K, T - H_QL, r, q, v, is_call=False).price)
           - float(bsm_price(S, K, T, r, q, v, is_call=False).price)) / H_QL  # fmt: skip
    _, th = _qfd(S, K, 365, r, q, v, False, False, 2000)
    assert th == pytest.approx(fwd, abs=3e-6)  # measured 1.0e-6 at n = 2000
    assert abs(th - analytic) > 3e-4


def test_american_theta_definitions() -> None:
    """amopt's 0.99-day forward difference reproduces QuantLib's theta (measured 3.0e-5 at
    QuantLib n = 2000); the instantaneous theta (-0.47361) differs from both by ~4e-4."""
    S, K, T, r, q, v = 36.0, 40.0, 1.0, 0.06, 0.0, 0.2
    D = math.log(K / S)
    cfg = FDConfig(log_step=D / 128, time_steps=1280, greeks=True)
    st = MarketState(S, r, q, v)
    base = FDEngine(cfg).price(VanillaContract.of("put", "american", K, T), st)
    short = FDEngine(cfg).price(VanillaContract.of("put", "american", K, T - H_QL), st)
    fwd = (short.value - base.value) / H_QL
    _, th = _qfd(S, K, 365, r, q, v, False, True, 2000)
    assert th == pytest.approx(fwd, abs=6e-5)
    assert base.greeks is not None
    assert abs(base.greeks.theta - th) > 3e-4


CASES = [
    (100.0, 100.0, 730, -0.10, -0.05, 0.20, True),  # call, double continuation region
    (100.0, 100.0, 730, -0.05, -0.10, 0.20, False),  # put, double continuation region
    (100.0, 100.0, 365, 0.03, 0.08, 0.30, True),  # dividend call
]


@pytest.mark.slow
@pytest.mark.parametrize("case", CASES)
def test_american_prices_agree_after_extrapolation(case: tuple[Any, ...]) -> None:
    S, K, days, r, q, v, call = case
    T = DC.yearFraction(TODAY, TODAY + days)
    c = VanillaContract.of("call" if call else "put", "american", K, T)
    st = MarketState(S, r, q, v)
    a1 = FDEngine(FDConfig(space_steps=1000, time_steps=1000)).price(c, st).value
    a2 = FDEngine(FDConfig(space_steps=2000, time_steps=2000)).price(c, st).value
    q2, _ = _qfd(S, K, days, r, q, v, call, True, 2000)
    q4, _ = _qfd(S, K, days, r, q, v, call, True, 4000)
    assert a2 + (a2 - a1) / 3.0 == pytest.approx(2 * q4 - q2, abs=7e-5)


def _qfd_div(S: float, K: float, r: float, v: float, call: bool, am: bool, n: int,
             divs: list[tuple[int, float]]) -> float:  # fmt: skip
    """QuantLib FD with cash dividends, CashDividendModel Spot (the default), i.e. model A of
    ADR-0014: fdmdividendhandler.cpp interpolates V at max(S_min, S - D); the American
    condition is applied after the jump (fdmstepconditioncomposite.cpp, vanillaComposite)."""
    ql.Settings.instance().evaluationDate = TODAY
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(S)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, 0.0, DC, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, r, DC, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(TODAY, ql.NullCalendar(), v, DC)),
    )
    sched = ql.DividendVector([TODAY + d for d, _ in divs], [a for _, a in divs])
    ex = ql.AmericanExercise(TODAY, TODAY + 365) if am else ql.EuropeanExercise(TODAY + 365)
    o = ql.VanillaOption(ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K), ex)
    o.setPricingEngine(ql.FdBlackScholesVanillaEngine(proc, sched, n, n))
    return float(o.NPV())


@pytest.mark.slow
@pytest.mark.parametrize("call", [True, False])
@pytest.mark.parametrize("am", [False, True])
def test_cash_dividends_match_quantlib_spot_model(call: bool, am: bool) -> None:
    """After Richardson on both sides the measured differences are 6.6e-6 .. 1.6e-5."""
    from amopt.pricing.contracts import CashDividend

    S, K, r, v = 100.0, 100.0, 0.05, 0.25
    days = [(110, 2.0), (292, 2.0)]
    st = MarketState(S, r, 0.0, v, tuple(CashDividend(d / 365.0, a) for d, a in days))
    c = VanillaContract.of("call" if call else "put", "american" if am else "european", K, 1.0)
    a1 = FDEngine(FDConfig(space_steps=1000, time_steps=1000)).price(c, st).value
    a2 = FDEngine(FDConfig(space_steps=2000, time_steps=2000)).price(c, st).value
    q2 = _qfd_div(S, K, r, v, call, am, 2000, days)
    q4 = _qfd_div(S, K, r, v, call, am, 4000, days)
    assert a2 + (a2 - a1) / 3.0 == pytest.approx(2 * q4 - q2, abs=4e-5)
