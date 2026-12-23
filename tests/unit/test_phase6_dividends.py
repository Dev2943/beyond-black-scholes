"""Discrete cash dividends under the Phase 6 models (ADR-0014 model A; Phase 6 audit decision).

Validated against independent methods: the Phase 1D FD engine (Black-Scholes), exact Monte
Carlo with the spot drop (Merton), and QuantLib's FD engine (Heston, tests/reference).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from amopt.models.american import MCSettings, ModelEngine
from amopt.models.dynamics import Heston, Merton
from amopt.models.engines import FourierEngine, MertonSeriesEngine
from amopt.models.fd1d import price_fd1d
from amopt.models.mc import european_mc, simulate_heston, simulate_merton
from amopt.pricing.contracts import CashDividend, MarketState, PricingStatus, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine

S, R, Q = 100.0, 0.04, 0.0
DIVS = ((0.3, 2.0), (0.8, 2.0))
STATE = MarketState(S, R, Q, 0.25, tuple(CashDividend(t, d) for t, d in DIVS))


@pytest.mark.parametrize("call", [False, True])
@pytest.mark.parametrize("american", [False, True])
@pytest.mark.parametrize("K", [90.0, 100.0, 110.0])
def test_fd1d_dividends_match_the_phase1d_engine(call: bool, american: bool, K: float) -> None:
    f = price_fd1d(S, K, 1.0, R, Q, call=call, american=american, sigma=0.25, dividends=DIVS)
    c = VanillaContract.of("call" if call else "put", "american" if american else "european",
                           K, 1.0)  # fmt: skip
    e = FDEngine(FDConfig(space_steps=1600, time_steps=1600)).price(c, STATE)
    assert f.ok
    assert e.ok
    assert abs(f.value - e.value) <= 5e-4  # measured <= 1.25e-4 (two independent grids)


def test_zero_dividends_reproduce_the_no_dividend_price_exactly() -> None:
    a = price_fd1d(S, 100, 1, R, Q, call=False, american=True, sigma=0.3, lam=0.4, mu_j=-0.1,
                   delta=0.2)  # fmt: skip
    b = price_fd1d(S, 100, 1, R, Q, call=False, american=True, sigma=0.3, lam=0.4, mu_j=-0.1,
                   delta=0.2, dividends=((1.5, 3.0),))  # fmt: skip
    assert a.ok
    assert b.ok
    assert a.value == b.value
    assert b.diagnostics["dividends_ignored_after_expiry"] == 1


def test_american_call_gains_an_early_exercise_premium_from_a_dividend() -> None:
    kw = {"sigma": 0.2, "lam": 0.3, "mu_j": -0.05, "delta": 0.1}
    eu = price_fd1d(S, 90, 1, R, 0.0, call=True, american=False, dividends=((0.9, 5.0),), **kw)  # type: ignore[arg-type]
    am = price_fd1d(S, 90, 1, R, 0.0, call=True, american=True, dividends=((0.9, 5.0),), **kw)  # type: ignore[arg-type]
    nd_e = price_fd1d(S, 90, 1, R, 0.0, call=True, american=False, **kw)  # type: ignore[arg-type]
    nd_a = price_fd1d(S, 90, 1, R, 0.0, call=True, american=True, **kw)  # type: ignore[arg-type]
    assert abs(nd_a.value - nd_e.value) < 1e-6  # no dividend, q = 0: no early exercise
    assert am.value - eu.value > 0.1


def test_merton_fd_with_dividends_matches_exact_monte_carlo() -> None:
    m = Merton(0.2, 0.5, -0.1, 0.15)
    P = simulate_merton(m, S, R, Q, np.array([0.0, 0.3, 0.8, 1.0]), 400_000, 7, dividends=DIVS)
    for K in (90.0, 110.0):
        mc = european_mc(P, K, R, call=False)
        f = price_fd1d(S, K, 1.0, R, Q, call=False, american=False, sigma=0.2, lam=0.5,
                       mu_j=-0.1, delta=0.15, dividends=DIVS)  # fmt: skip
        assert f.ok
        assert abs(mc.value - f.value) <= 3.5 * mc.se + 5e-4


def test_paths_hold_the_cum_dividend_price_at_the_ex_date_and_drop_after() -> None:
    h = Heston(0.04, 1.5, 0.04, 0.5, -0.7)
    t = np.array([0.0, 0.5, 0.5 + 1e-9, 1.0])
    P = simulate_heston(h, S, R, Q, t, 1000, 3, dividends=((0.5, 30.0),))
    # just after the ex-date the spot is 30 lower (up to a 1e-9-year diffusion step)
    gap = P.S[:, 1] - P.S[:, 2]
    alive = P.S[:, 1] > 30
    assert np.allclose(gap[alive], 30.0, atol=0.05)
    with pytest.raises(ValueError, match="recording times"):
        simulate_heston(h, S, R, Q, np.array([0.0, 1.0]), 100, 3, dividends=((0.5, 1.0),))


def test_the_control_variate_mean_is_refused_with_dividends() -> None:
    m = Merton(0.2, 0.5, -0.1, 0.15)
    P = simulate_merton(m, S, R, Q, np.array([0.0, 0.3, 1.0]), 1000, 1, dividends=((0.3, 1.0),))
    with pytest.raises(ValueError, match="control variate"):
        european_mc(P, 100.0, R, call=False, control_mean=S * math.exp(R - Q))


def test_no_engine_ignores_announced_dividends() -> None:
    c = VanillaContract.of("put", "european", 100.0, 1.0)
    h = Heston(0.04, 1.5, 0.04, 0.5, -0.7)
    m = Merton(0.2, 0.5, -0.1, 0.15)
    for e in (FourierEngine(h), FourierEngine(m), MertonSeriesEngine(m)):
        assert e.price(c, STATE).status is PricingStatus.UNSUPPORTED
    routed = ModelEngine(m).price(c, STATE)
    assert routed.ok
    assert routed.diagnostics["route"] == "fd1d"
    assert str(routed.diagnostics["cash_dividends"]).startswith("modelled")
    fd = price_fd1d(S, 100, 1, R, Q, call=False, american=False, sigma=0.2, lam=0.5,
                    mu_j=-0.1, delta=0.15)  # fmt: skip
    assert routed.value > fd.value + 1.0  # the dividends raise the put; not dropped


def test_model_engine_routes_heston_contracts() -> None:
    h = Heston(0.04, 1.5, 0.04, 0.5, -0.7)
    eng = ModelEngine(h, mc=MCSettings(n_paths=20_000, n_train=10_000, dates_per_year=20))
    eu = eng.price(VanillaContract.of("put", "european", 100.0, 1.0), STATE)
    am = eng.price(VanillaContract.of("put", "american", 100.0, 1.0), STATE)
    plain = eng.price(VanillaContract.of("put", "european", 100.0, 1.0),
                      MarketState(S, R, Q, 0.25))  # fmt: skip
    assert eu.ok
    assert eu.diagnostics["route"] == "mc-qe"
    assert am.diagnostics["route"] == "lsm-qe"
    assert am.diagnostics["estimate_kind"] == "estimated_lower_bound"
    assert plain.ok
    assert str(plain.diagnostics["route"]).startswith("heston-cos")
    assert am.value > eu.value - 3 * float(eu.diagnostics["se"])  # type: ignore[arg-type]
