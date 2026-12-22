"""Phase 5A: American implied volatility (round trips, bounds, identifiability, intervals,
engine-error propagation) and the guarantee that no European inversion is substituted."""

from __future__ import annotations

import math

import pytest

from amopt.pricing.american_iv import american_implied_vol, american_price_bounds
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.iv import BoundKind, IVStatus, implied_vol
from amopt.pricing.lattice.lr import LRConfig, LREngine

pytestmark = pytest.mark.unit
FD = FDEngine(FDConfig(space_steps=200, time_steps=200))
FD_FINE = FDEngine(FDConfig(space_steps=400, time_steps=400))
LR = LREngine(LRConfig(steps=501))
DIV = (CashDividend(0.1, 1.9), CashDividend(0.35, 1.9))


@pytest.mark.parametrize("right", ["put", "call"])
@pytest.mark.parametrize(("K", "T"), [(540.0, 0.1), (600.0, 0.25), (660.0, 0.5)])
@pytest.mark.parametrize("sigma", [0.12, 0.3])
def test_round_trip_with_cash_dividends(right: str, K: float, T: float, sigma: float) -> None:
    c = VanillaContract.of(right, "american", K, T)
    st = MarketState(600.0, 0.04, 0.0, sigma, DIV)
    p = FD.price(c, st).value
    r = american_implied_vol(p, c, st, FD)
    if r.status is IVStatus.NOT_IDENTIFIABLE:  # deep ITM at low vol: flat region
        assert r.identifiable_interval is not None
        assert r.identifiable_interval[1] >= sigma - 1e-6
        return
    assert r.ok, r.reason
    assert r.iv == pytest.approx(sigma, abs=1e-6)


def test_round_trip_without_dividends_with_lr() -> None:
    c = VanillaContract.of("put", "american", 620.0, 0.5)
    st = MarketState(600.0, 0.04, 0.01, 0.25)
    r = american_implied_vol(LR.price(c, st).value, c, st, LR)
    assert r.ok
    assert r.iv == pytest.approx(0.25, abs=1e-7)
    assert r.engine == "leisen_reimer"


def test_european_contracts_are_refused() -> None:
    with pytest.raises(ValueError, match="American contracts only"):
        american_implied_vol(5.0, VanillaContract.of("put", "european", 100, 1),
                             MarketState(100, 0.05, 0, 0.2), FD)  # fmt: skip


def test_american_iv_is_not_the_european_bsm_inversion() -> None:
    """For an in-the-money put the BSM inversion of the American price overstates sigma: the
    early-exercise premium is read as volatility. The two are kept apart."""
    c = VanillaContract.of("put", "american", 110.0, 1.0)
    st = MarketState(100.0, 0.05, 0.0, 0.2)
    p = LR.price(c, st).value
    am = american_implied_vol(p, c, st, LR)
    eu = implied_vol(p, 100.0, 110.0, 1.0, 0.05, 0.0, is_call=False)
    assert am.iv == pytest.approx(0.2, abs=1e-6)
    assert eu.iv > 0.2 + 0.02


def test_bounds_and_out_of_bounds_prices() -> None:
    put = VanillaContract.of("put", "american", 110.0, 1.0)
    st = MarketState(100.0, 0.05, 0.0, 0.2)
    assert american_price_bounds(put, st) == (10.0, 110.0)
    call = VanillaContract.of("call", "american", 90.0, 1.0)
    lo, up = american_price_bounds(
        call, MarketState(100.0, 0.05, 0.0, 0.2, (CashDividend(0.5, 2.0),))
    )
    assert lo == pytest.approx(100 - 2 * math.exp(-0.025) - 90 * math.exp(-0.05))
    assert up == 100.0
    assert american_implied_vol(9.0, put, st, LR).status is IVStatus.PRICE_OUT_OF_BOUNDS
    assert american_implied_vol(111.0, put, st, LR).status is IVStatus.PRICE_OUT_OF_BOUNDS
    near_cap = american_implied_vol(105.0, put, st, LR, sigma_max=1.0)
    assert near_cap.status is IVStatus.BRACKET_EXHAUSTED


def test_deep_in_the_money_put_at_intrinsic_is_not_identifiable() -> None:
    c = VanillaContract.of("put", "american", 800.0, 0.25)
    st = MarketState(600.0, 0.05, 0.0, 0.2)
    r = american_implied_vol(200.0, c, st, FD)
    assert r.status is IVStatus.NOT_IDENTIFIABLE
    assert r.identifiable_interval is not None
    lo, edge = r.identifiable_interval
    assert lo == 0.0
    assert edge > 0.2
    from dataclasses import replace

    assert FD.price(c, replace(st, volatility=0.5 * edge)).value == pytest.approx(200.0, abs=1e-8)


def test_bid_ask_interval_and_kinds() -> None:
    c = VanillaContract.of("put", "american", 600.0, 0.25)
    st = MarketState(600.0, 0.04, 0.0, 0.2, DIV[:1])
    p = FD.price(c, st).value
    r = american_implied_vol(p, c, st, FD, bid=p - 0.1, ask=p + 0.1)
    assert r.interval is not None
    assert r.interval[0] < r.iv < r.interval[1]
    assert r.interval_kinds == (BoundKind.FINITE, BoundKind.FINITE)
    lo_b, _ = american_price_bounds(c, st)
    r0 = american_implied_vol(p, c, st, FD, bid=lo_b, ask=p + 0.1)
    assert r0.interval is not None
    assert r0.interval[0] == 0.0
    assert r0.interval_kinds is not None
    assert r0.interval_kinds[0] is BoundKind.ZERO


def test_engine_error_propagates_to_sigma_uncertainty() -> None:
    c = VanillaContract.of("put", "american", 600.0, 0.25)
    st = MarketState(600.0, 0.04, 0.0, 0.2, DIV[:1])
    p = FD.price(c, st).value
    r = american_implied_vol(p, c, st, FD, error_engine=FD_FINE)
    assert r.ok
    assert r.engine_error > 0
    assert r.sigma_engine_uncertainty == pytest.approx((r.engine_error + 1e-8) / r.vega)
    lo, hi = r.engine_interval
    assert lo < r.iv < hi
    coarse = FDEngine(FDConfig(space_steps=40, time_steps=40))
    pc = coarse.price(c, st).value
    strict = american_implied_vol(pc, c, st, coarse, error_engine=FD_FINE, max_rel_uncertainty=1e-4)
    assert strict.status is IVStatus.NOT_IDENTIFIABLE  # engine error dominates
    assert math.isfinite(strict.root)


def test_floor_is_raised_and_reported_when_the_engine_is_invalid_at_low_sigma() -> None:
    """Regression (Phase 5 first full study run): LR 801 is an invalid lattice at
    sigma = 1e-3 for T = 0.25, q = 2%, so the inversion used to stop at NON_CONVERGENCE. The
    floor now moves up to the first valid sigma and the move is reported."""
    lr = LREngine(LRConfig(steps=801))
    fd = FDEngine(FDConfig(space_steps=400, time_steps=400))
    c = VanillaContract.of("put", "american", 90.0, 0.25)
    st = MarketState(100.0, 0.04, 0.02, 0.25)
    assert not lr.price(c, MarketState(100.0, 0.04, 0.02, 1e-3)).ok
    r = american_implied_vol(fd.price(c, st).value, c, st, lr)
    assert r.status is IVStatus.SUCCESS
    assert r.iv == pytest.approx(0.25, abs=2e-3)  # FD 400 truth vs LR 801 inversion
    assert r.diagnostics["sigma_floor_effective"] > 1e-3
    assert lr.price(c, MarketState(100.0, 0.04, 0.02, r.diagnostics["sigma_floor_effective"])).ok
