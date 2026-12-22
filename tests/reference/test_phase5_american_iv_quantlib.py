"""Phase 5A American IV vs QuantLib (reference, not ground truth).

A QuantLib FD American price (800 x 800) at a known sigma is inverted with amopt FD and amopt
LR; both must recover the generating sigma within 3 x (engine price gap / vega) + 1e-6.

QuantLib's VanillaOption.impliedVolatility is also called. Measured here (QuantLib 1.40): it
does not use the 800 x 800 engine set on the option; its root reprices the target exactly with
the default-grid FdBlackScholesVanillaEngine(process) (|P - target| < 1e-9), so its IV carries
that engine's discretisation error (|IV - sigma| up to 2.1e-4 in these cases). The test records
both facts rather than treating QuantLib's IV as ground truth.
"""

from __future__ import annotations

from typing import Any

import pytest

from amopt.pricing.american_iv import american_implied_vol
from amopt.pricing.contracts import MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.lattice.lr import LRConfig, LREngine

ql: Any = pytest.importorskip("QuantLib")
pytestmark = pytest.mark.reference
TODAY = ql.Date(2, 1, 2025)
DC = ql.Actual365Fixed()


def _process(r: float, q: float, v: float) -> Any:
    ql.Settings.instance().evaluationDate = TODAY
    vol = ql.SimpleQuote(v)
    return ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(100.0)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, q, DC, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, r, DC, ql.Continuous)),
        ql.BlackVolTermStructureHandle(
            ql.BlackConstantVol(TODAY, ql.NullCalendar(), ql.QuoteHandle(vol), DC)
        ),
    )


def _option(K: float, days: int, call: bool) -> Any:
    payoff = ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K)
    return ql.VanillaOption(payoff, ql.AmericanExercise(TODAY, TODAY + days))


def _ql(K: float, days: int, r: float, q: float, v: float, call: bool) -> tuple[float, float]:
    proc = _process(r, q, v)
    o = _option(K, days, call)
    o.setPricingEngine(ql.FdBlackScholesVanillaEngine(proc, 800, 800))
    price = float(o.NPV())
    iv = float(o.impliedVolatility(price, proc, 1e-10, 200, 1e-3, 4.0))
    return price, iv


CASES = [  # K, days, r, q, sigma, call
    (110.0, 182, 0.04, 0.0, 0.25, False),
    (90.0, 365, 0.05, 0.0, 0.30, False),
    (100.0, 91, 0.03, 0.02, 0.20, False),
    (105.0, 365, 0.02, 0.06, 0.25, True),  # dividend-paying call: early exercise matters
]


@pytest.mark.parametrize("case", CASES)
def test_american_iv_agrees_with_quantlib(
    case: tuple[float, int, float, float, float, bool],
) -> None:
    K, days, r, q, sig, call = case
    T = days / 365.0
    price, ql_iv = _ql(K, days, r, q, sig, call)
    c = VanillaContract.of("call" if call else "put", "american", K, T)
    st = MarketState(100.0, r, q, sig)
    fd = FDEngine(FDConfig(space_steps=400, time_steps=400))
    for eng in (fd, LREngine(LRConfig(steps=1601))):
        res = american_implied_vol(price, c, st, eng)
        assert res.ok, res.reason
        # tolerance: the engines' price discrepancy at sigma divided by vega, times 3
        gap = abs(eng.price(c, st).value - price)
        tol = 3.0 * gap / res.vega + 1e-6
        assert abs(res.iv - sig) <= tol, (eng.name, res.iv, sig, tol)
        assert abs(res.iv - ql_iv) <= tol + abs(ql_iv - sig)
    # QuantLib's IV is the root of its default-grid FD engine, not of the 800 x 800 one
    o = _option(K, days, call)
    o.setPricingEngine(ql.FdBlackScholesVanillaEngine(_process(r, q, ql_iv)))
    assert float(o.NPV()) == pytest.approx(price, abs=1e-8)
    assert abs(ql_iv - sig) <= 3e-4  # measured at most 2.1e-4
