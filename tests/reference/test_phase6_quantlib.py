"""Phase 6 against QuantLib 1.40 (a reference, not ground truth).

European: our COS prices for Heston and Bates against QuantLib's AnalyticHestonEngine,
COSHestonEngine and BatesEngine (QuantLib's Bates ``nu`` is the mean log jump, our ``mu_j``;
confirmed by agreement to ~1e-13 in development). American: QuantLib's FdHestonVanillaEngine /
FdBatesVanillaEngine as the independent reference for our LSM, which is a low-biased Bermudan
estimate: it must lie between the European price and the QuantLib American price plus three
standard errors. Merton has no QuantLib vanilla engine in these bindings; it is checked by
the series, COS, Gil-Pelaez and our 1D PIDE instead (unit tests)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from amopt.models.dynamics import Bates, Heston
from amopt.models.mc import simulate_heston
from amopt.pricing.fourier import cos_price
from amopt.pricing.lsm import basis_poly2d, lsm_price

ql: Any = pytest.importorskip("QuantLib")
pytestmark = pytest.mark.reference
TODAY = ql.Date(2, 1, 2025)
DC = ql.Actual365Fixed()
S, R, Q = 100.0, 0.03, 0.01
HES = Heston(0.04, 1.5, 0.05, 0.5, -0.7)
BAT = Bates(HES, 0.5, -0.1, 0.12)


def _ql(model: Heston | Bates, K: float, days: int, *, american: bool, engine: str) -> float:
    ql.Settings.instance().evaluationDate = TODAY
    rts = ql.YieldTermStructureHandle(ql.FlatForward(TODAY, R, DC, ql.Continuous))
    qts = ql.YieldTermStructureHandle(ql.FlatForward(TODAY, Q, DC, ql.Continuous))
    s0 = ql.QuoteHandle(ql.SimpleQuote(S))
    h = model.heston if isinstance(model, Bates) else model
    ex = ql.AmericanExercise(TODAY, TODAY + days) if american else ql.EuropeanExercise(TODAY + days)
    o = ql.VanillaOption(ql.PlainVanillaPayoff(ql.Option.Put, K), ex)
    if isinstance(model, Bates):
        m = ql.BatesModel(ql.BatesProcess(rts, qts, s0, h.v0, h.kappa, h.theta, h.xi, h.rho,
                                          model.lam, model.mu_j, model.delta))  # fmt: skip
        eng = (
            ql.BatesEngine(m) if engine == "analytic" else ql.FdBatesVanillaEngine(m, 200, 100, 50)
        )
    else:
        m = ql.HestonModel(ql.HestonProcess(rts, qts, s0, h.v0, h.kappa, h.theta, h.xi, h.rho))
        eng = {
            "analytic": lambda: ql.AnalyticHestonEngine(m),
            "cos": lambda: ql.COSHestonEngine(m),
            "fd": lambda: ql.FdHestonVanillaEngine(m, 200, 100, 50),
        }[engine]()
    o.setPricingEngine(eng)
    return float(o.NPV())


@pytest.mark.parametrize("model", [HES, BAT])
@pytest.mark.parametrize("K", [80.0, 100.0, 120.0])
@pytest.mark.parametrize("days", [73, 365, 1825])
def test_european_against_quantlib(model: Heston | Bates, K: float, days: int) -> None:
    T = days / 365.0
    ours = cos_price(lambda u, t: model.cf(u, t, R, Q), S, K, T, R, Q, is_call=False).value
    assert ours == pytest.approx(_ql(model, K, days, american=False, engine="analytic"), abs=1e-8)
    if isinstance(model, Heston):
        assert ours == pytest.approx(_ql(model, K, days, american=False, engine="cos"), abs=1e-7)


@pytest.mark.parametrize("model", [HES, BAT])
def test_lsm_american_against_quantlib_fd(model: Heston | Bates) -> None:
    K, days = 100.0, 365
    ref = _ql(model, K, days, american=True, engine="fd")
    eu = cos_price(lambda u, t: model.cf(u, t, R, Q), S, K, 1.0, R, Q, is_call=False).value
    times = np.linspace(0.0, 1.0, 51)
    tr = simulate_heston(model, S, R, Q, times, 60_000, 1, steps_per_interval=2)
    pr = simulate_heston(model, S, R, Q, times, 60_000, 2, steps_per_interval=2)
    res = lsm_price(tr.S, pr.S, times, K, R, call=False, train_v=tr.v, price_v=pr.v,
                    basis=basis_poly2d, price_antithetic=True)  # fmt: skip
    assert eu < res.value < ref + 3 * res.se
    assert ref > eu  # QuantLib's American carries an early-exercise premium


def _ql_div(K: float, *, american: bool) -> float:
    """QuantLib FdHestonVanillaEngine with two cash dividends (its spot-drop convention)."""
    ql.Settings.instance().evaluationDate = TODAY
    rts = ql.YieldTermStructureHandle(ql.FlatForward(TODAY, R, DC, ql.Continuous))
    qts = ql.YieldTermStructureHandle(ql.FlatForward(TODAY, Q, DC, ql.Continuous))
    s0 = ql.QuoteHandle(ql.SimpleQuote(S))
    m = ql.HestonModel(ql.HestonProcess(rts, qts, s0, HES.v0, HES.kappa, HES.theta, HES.xi,
                                        HES.rho))  # fmt: skip
    divs = ql.DividendVector([TODAY + 110, TODAY + 292], [2.0, 2.0])
    ex = ql.AmericanExercise(TODAY, TODAY + 365) if american else ql.EuropeanExercise(TODAY + 365)
    o = ql.VanillaOption(ql.PlainVanillaPayoff(ql.Option.Put, K), ex)
    o.setPricingEngine(ql.FdHestonVanillaEngine(m, divs, 200, 400, 100))
    return float(o.NPV())


@pytest.mark.parametrize("K", [90.0, 110.0])
def test_heston_cash_dividends_against_quantlib_fd(K: float) -> None:
    """Our spot-drop Monte Carlo (European) and LSM (American) under Heston with two cash
    dividends against QuantLib's FD engine with the same schedule (Phase 6 audit decision)."""
    from amopt.models.mc import european_mc

    divs = ((110 / 365, 2.0), (292 / 365, 2.0))
    t_eu = np.array([0.0, 110 / 365, 292 / 365, 1.0])
    P = simulate_heston(HES, S, R, Q, t_eu, 400_000, 9, steps_per_interval=16, dividends=divs)
    mc = european_mc(P, K, R, call=False)
    ref_eu = _ql_div(K, american=False)
    assert abs(mc.value - ref_eu) <= 3.5 * mc.se + 2e-3
    times = np.unique(np.concatenate([np.linspace(0, 1, 51), [d[0] for d in divs]]))
    tr = simulate_heston(HES, S, R, Q, times, 100_000, 11, steps_per_interval=4, dividends=divs)
    pr = simulate_heston(HES, S, R, Q, times, 200_000, 12, steps_per_interval=4, dividends=divs)
    ls = lsm_price(tr.S, pr.S, times, K, R, call=False, train_v=tr.v, price_v=pr.v,
                   basis=basis_poly2d, price_antithetic=True)  # fmt: skip
    ref_am = _ql_div(K, american=True)
    assert ref_eu < ref_am
    assert ref_eu - 3 * mc.se < ls.value < ref_am + 3 * ls.se  # LSM: a low-biased estimate
