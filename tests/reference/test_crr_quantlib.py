"""CRR vs QuantLib 1.40 under identical assumptions.

QuantLib's BinomialVanillaEngine("crr") uses the log-drift probability. amopt reproduces it with
``Probability.LOG_DRIFT``; the match must be at rounding level. The exact-probability lattice (the
default) is compared with QuantLib's FD American engine, an independent numerical method, within
the measured discretisation error.
"""

from __future__ import annotations

from typing import Any

import pytest

from amopt.pricing.contracts import MarketState, VanillaContract
from amopt.pricing.lattice import CRRConfig, CRREngine, Probability

ql: Any = pytest.importorskip("QuantLib")


def _ql(
    S: float,
    K: float,
    days: int,
    r: float,
    q: float,
    v: float,
    call: bool,
    american: bool,
    engine: str,
    n: int,
) -> float:
    today = ql.Date(2, 1, 2025)
    ql.Settings.instance().evaluationDate = today
    dc = ql.Actual365Fixed()
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(S)),
        ql.YieldTermStructureHandle(ql.FlatForward(today, q, dc, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(today, r, dc, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(today, ql.NullCalendar(), v, dc)),
    )
    ex = ql.AmericanExercise(today, today + days) if american else ql.EuropeanExercise(today + days)
    opt = ql.VanillaOption(ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K), ex)
    if engine == "fd":
        opt.setPricingEngine(ql.FdBlackScholesVanillaEngine(proc, n, n))
    else:
        opt.setPricingEngine(ql.BinomialVanillaEngine(proc, engine, n))
    return float(opt.NPV())


CASES = [
    (36.0, 40.0, 365, 0.06, 0.0, 0.2, False, True),
    (100.0, 100.0, 365, 0.05, 0.03, 0.25, True, True),
    (100.0, 110.0, 730, 0.02, 0.01, 0.3, False, False),
    (100.0, 90.0, 182, -0.01, -0.005, 0.18, False, True),
    (100.0, 120.0, 1095, 0.04, 0.06, 0.35, True, True),
]


# Case 3 (r = -1%, q = -0.5% American put) is excluded from the binomial match: QuantLib 1.40's
# binomial American price there is *below its own European price* (n = 500: 1.426250 vs
# 1.430018), which violates American >= European. QuantLib's FD engine gives American =
# European = 1.429481, as amopt does; see test_negative_rate_put_consistency.
# Phase 1D: source-level cause confirmed. It is not specific to negative rates. QuantLib's
# American lattice skips the terminal payoff whenever its grid end (T/n)*n rounds below T
# (exact `now <= stoppingTimes_[1]` comparison in DiscretizedVanillaOption); n = 500 is such a
# step count for this T. See tests/reference/test_lr_quantlib.py and
# docs/phase1d/quantlib-american-terminal.md. The exclusion is kept (unchanged test scope).
BINOMIAL_CASES = [c for i, c in enumerate(CASES) if i != 3]


@pytest.mark.parametrize("case", BINOMIAL_CASES)
@pytest.mark.parametrize("n", [101, 500, 1000])
def test_log_drift_matches_quantlib_crr(case: tuple[Any, ...], n: int) -> None:
    S, K, days, r, q, v, call, am = case
    ours = CRREngine(
        CRRConfig(steps=n, probability=Probability.LOG_DRIFT, european_twin=False)
    ).price(
        VanillaContract.of(
            "call" if call else "put", "american" if am else "european", K, days / 365.0
        ),
        MarketState(S, r, q, v),
    )
    assert ours.value == pytest.approx(_ql(S, K, days, r, q, v, call, am, "crr", n), abs=1e-9)


def test_negative_rate_put_consistency() -> None:
    S, K, days, r, q, v = 100.0, 90.0, 182, -0.01, -0.005, 0.18
    T = days / 365.0
    eng = CRREngine(CRRConfig(steps=500, probability=Probability.LOG_DRIFT))
    am = eng.price(VanillaContract.of("put", "american", K, T), MarketState(S, r, q, v))
    eu = eng.price(VanillaContract.of("put", "european", K, T), MarketState(S, r, q, v))
    assert am.value >= eu.value - 1e-14
    assert eu.value == pytest.approx(_ql(S, K, days, r, q, v, False, False, "crr", 500), abs=1e-9)
    assert am.value == pytest.approx(eu.value, abs=1e-14)  # no early exercise when r < 0 here
    fd_am = _ql(S, K, days, r, q, v, False, True, "fd", 2000)
    fd_eu = _ql(S, K, days, r, q, v, False, False, "fd", 2000)
    assert fd_am == pytest.approx(fd_eu, abs=1e-12)  # QuantLib's FD agrees: American = European
    c = VanillaContract.of("put", "american", K, T)
    avg = 0.5 * sum(
        CRREngine(CRRConfig(steps=n, european_twin=False)).price(c, MarketState(S, r, q, v)).value
        for n in (10000, 10001)
    )
    assert avg == pytest.approx(fd_am, abs=2e-5)


@pytest.mark.parametrize("case", [c for c in CASES if c[7]])
def test_exact_lattice_vs_quantlib_fd_american(case: tuple[Any, ...]) -> None:
    """Independent numerical method; each side uses its own convergence treatment:
    FD Richardson 2 V(4000) - V(2000) (observed first order in the grid), and the CRR odd/even
    average at n = 10000/10001 (cancels most of the oscillation). Tolerance from the measured
    spread of both estimates (convergence report)."""
    S, K, days, r, q, v, call, _ = case
    fd = 2 * _ql(S, K, days, r, q, v, call, True, "fd", 4000) - _ql(
        S, K, days, r, q, v, call, True, "fd", 2000
    )
    c = VanillaContract.of("call" if call else "put", "american", K, days / 365.0)
    st = MarketState(S, r, q, v)
    avg = 0.5 * sum(
        CRREngine(CRRConfig(steps=n, european_twin=False)).price(c, st).value
        for n in (10000, 10001)
    )
    assert avg == pytest.approx(fd, abs=2e-4)
