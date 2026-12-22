"""Phase 5B/5E on synthetic data with known parameters: SSVI and SVI recovery, benchmarks,
held-out strikes, arbitrage before and after constraints, and de-Americanization both where it
is exact and where it is misspecified (time-varying volatility). All synthetic."""

from __future__ import annotations

import math

import numpy as np
import pytest

from amopt.calibration.deamericanize import black_forward, deamericanize
from amopt.calibration.objectives import CalPoint, SliceData, fit_metrics
from amopt.calibration.svi_fit import fit_flat, fit_quadratic, fit_raw_svi, fit_ssvi
from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.lattice.lr import LRConfig, LREngine
from amopt.validation.american_truth import effective_vol, variance_time_tree
from amopt.volsurface.arbitrage import butterfly_grid
from amopt.volsurface.ssvi import SSVI
from amopt.volsurface.svi import RawSVI

pytestmark = pytest.mark.integration
TRUE = SSVI(-0.6, "power_mod", 1.2, 0.4, 1.0, (0.1, 0.25, 0.5, 1.0), (0.004, 0.01, 0.021, 0.044))
LR = LREngine(LRConfig(steps=801))
FD = FDEngine(FDConfig(space_steps=200, time_steps=200))


def synthetic_slices(noise: float, seed: int, n: int = 15) -> list[SliceData]:
    rng = np.random.default_rng(seed)
    out = []
    for i, T in enumerate(TRUE.t):
        k = np.linspace(-0.4, 0.3, n) * math.sqrt(T / 0.25)
        iv = np.sqrt(TRUE.w(k, i) / T)
        half = 0.002 + 0.004 * np.abs(k)
        mid = iv + rng.uniform(-1, 1, len(k)) * half * noise
        pts = tuple(
            CalPoint(
                T, float(a), float(m), float(m - h), float(m + h), 100.0, math.exp(-0.04 * T), a > 0
            )
            for a, m, h in zip(k, mid, half, strict=True)
        )
        out.append(SliceData(T, pts))
    return out


def test_ssvi_recovers_known_parameters_with_a_guarantee() -> None:
    f = fit_ssvi(synthetic_slices(0.5, 1), kind="power_mod", constrained=True)
    assert f.success
    assert f.guarantee_free
    sv = f.surface
    assert sv.rho == pytest.approx(-0.6, abs=0.02)
    assert sv.eta == pytest.approx(1.2, abs=0.05)
    assert sv.gamma == pytest.approx(0.4, abs=0.03)
    assert np.allclose(sv.theta, TRUE.theta, rtol=0.03)
    exact = fit_ssvi(synthetic_slices(0.0, 1), kind="power_mod", constrained=True).surface
    assert exact.rho == pytest.approx(-0.6, abs=1e-5)
    assert np.allclose(exact.theta, TRUE.theta, rtol=1e-5)


def test_svi_beats_the_benchmarks_in_and_out_of_sample() -> None:
    for s in synthetic_slices(0.5, 2, n=21):
        train = SliceData(s.T, s.points[::2])
        held = s.points[1::2]
        svi = fit_raw_svi(train, mode="penalised")
        assert svi.success
        m_svi = fit_metrics(held, svi.wfun(np.array([p.k for p in held])))
        m_flat = fit_metrics(held, fit_flat(train).wfun(np.array([p.k for p in held])))
        m_quad = fit_metrics(held, fit_quadratic(train).wfun(np.array([p.k for p in held])))
        assert m_svi["iv_rmse"] < m_quad["iv_rmse"] < m_flat["iv_rmse"]
        assert m_svi["inside_bid_ask"] >= 0.9


def test_penalised_svi_removes_grid_butterfly_arbitrage_at_a_cost() -> None:
    """Quotes generated from the arbitrageable Vogt smile: the free fit reproduces the
    arbitrage, the penalised fit removes it on the grid and pays for it in fit."""
    vogt = RawSVI(-0.0410, 0.1331, 0.3060, 0.3586, 0.4153)
    k = np.linspace(-1.2, 1.4, 27)
    iv = np.sqrt(vogt.w(k) / 1.0)
    pts = tuple(
        CalPoint(
            1.0, float(a), float(v), float(v - 0.002), float(v + 0.002), 100.0, 1.0, bool(a > 0)
        )
        for a, v in zip(k, iv, strict=True)
    )
    s = SliceData(1.0, pts)
    free = fit_raw_svi(s, mode="free")
    pen = fit_raw_svi(s, mode="penalised")
    assert butterfly_grid(free.wfun, -1.5, 1.5, 3001).violations > 0
    assert butterfly_grid(pen.wfun, -1.5, 1.5, 3001).violations == 0
    assert pen.cost > free.cost  # the constraint has a price in fit
    assert pen.diagnostics["grid_free"] == 1.0


def test_unconstrained_ssvi_can_leave_the_guaranteed_region() -> None:
    steep = SSVI(-0.7, "power_mod", 1.6, 0.45, 1.0, TRUE.t, TRUE.theta)  # eta(1+|rho|) = 2.72
    assert not steep.guarantee().free
    slices = []
    for i, T in enumerate(steep.t):
        k = np.linspace(-0.4, 0.3, 15) * math.sqrt(T / 0.25)
        iv = np.sqrt(steep.w(k, i) / T)
        slices.append(
            SliceData(
                T,
                tuple(
                    CalPoint(
                        T, float(a), float(v), float(v - 0.001), float(v + 0.001), 100.0, 1.0, a > 0
                    )
                    for a, v in zip(k, iv, strict=True)
                ),
            )
        )
    free = fit_ssvi(slices, constrained=False)
    con = fit_ssvi(slices, constrained=True)
    assert not free.guarantee_free
    assert con.guarantee_free
    assert con.cost > free.cost


# ------------------------------------------------------------------ de-Americanization
def test_deamericanization_is_exact_when_the_model_is_right() -> None:
    c = VanillaContract.of("put", "american", 620.0, 0.4)
    st = MarketState(600.0, 0.04, 0.0, 0.22, (CashDividend(0.15, 1.9),))
    p = FD.price(c, st).value
    d = deamericanize(p, c, st, FD, bid=p - 0.05, ask=p + 0.05)
    assert d.ok
    assert d.sigma_american == pytest.approx(0.22, abs=1e-6)
    eu = FD.price(VanillaContract.of("put", "european", 620.0, 0.4), st).value
    # sigma_A is found to xtol 1e-7: prices agree to vega * 1e-7 ~ 1e-5
    assert d.european_equivalent == pytest.approx(eu, abs=1e-4)
    assert d.eep_model == pytest.approx(p - eu, abs=1e-4)
    assert d.eep_model > 0
    F, _ = black_forward(st, 0.4)
    assert d.k == pytest.approx(math.log(620.0 / F))
    assert d.black_iv_interval is not None
    assert d.black_iv_interval[0] < d.black_iv < d.black_iv_interval[1]
    assert abs(d.black_iv - 0.22) < 5e-3  # spot-drop dividends vs Black: close, not equal


def test_european_control_has_no_premium() -> None:
    """A call on a non-dividend stock is never exercised early: the de-Americanizer must be a
    no-op there (the SPX/XSP-style control in miniature)."""
    c = VanillaContract.of("call", "american", 600.0, 0.5)
    st = MarketState(600.0, 0.04, 0.0, 0.2)
    d = deamericanize(LR.price(c, st).value, c, st, LR)
    assert abs(d.eep_model) < 1e-8
    bs = float(bsm_price(600.0, 600.0, 0.5, 0.04, 0.0, 0.2, is_call=True).price)
    assert d.european_equivalent == pytest.approx(bs, abs=5e-3)


def test_variance_time_tree_reduces_to_known_prices() -> None:
    const = lambda t: 0.25  # noqa: E731
    am = variance_time_tree(100.0, 110.0, 1.0, 0.05, 0.0, const, call=False, american=True)
    ref = LR.price(
        VanillaContract.of("put", "american", 110.0, 1.0), MarketState(100.0, 0.05, 0.0, 0.25)
    ).value
    assert am == pytest.approx(ref, abs=5e-3)
    eu = variance_time_tree(100.0, 110.0, 1.0, 0.05, 0.0, const, call=False, american=False)
    assert eu == pytest.approx(
        float(bsm_price(100.0, 110.0, 1.0, 0.05, 0.0, 0.25, is_call=False).price), abs=5e-3
    )


@pytest.mark.parametrize(("shape", "sign"), [("rising", -1), ("falling", 1)])
def test_deamericanization_is_biased_under_time_varying_volatility(shape: str, sign: int) -> None:
    """Same total variance, different timing: the American price moves, the true European
    price does not, so constant-sigma de-Americanization errs, with a sign set by the timing."""
    sig = (lambda t: 0.15 + 0.2 * t) if shape == "rising" else (lambda t: 0.35 - 0.2 * t)
    am = variance_time_tree(100.0, 110.0, 1.0, 0.05, 0.0, sig, call=False, american=True)
    eu_true = float(
        bsm_price(100.0, 110.0, 1.0, 0.05, 0.0, effective_vol(sig, 1.0), is_call=False).price
    )
    d = deamericanize(
        am,
        VanillaContract.of("put", "american", 110.0, 1.0),
        MarketState(100.0, 0.05, 0.0, 0.2),
        LR,
    )
    err = d.european_equivalent - eu_true
    assert sign * err > 0.2  # about 4% of the price, far above engine error


def test_penalised_svi_slices_do_not_cross_where_free_fits_do() -> None:
    """Regression (Phase 5 first full study run): the scalar crossedness penalty left calendar
    crossings of up to 7e-4 in total variance; the per-grid-point penalty removes them on the
    grid. Free fits on the same noisy quotes do cross. Finite-grid statement, not a proof."""
    from amopt.volsurface.arbitrage import crossedness

    slices = synthetic_slices(2.0, 3)
    prev_pen = prev_free = None
    worst_pen = worst_free = 0.0
    for s in slices:
        pen = fit_raw_svi(s, mode="penalised", previous=prev_pen)
        free = fit_raw_svi(s, mode="free")
        if prev_pen is not None and prev_free is not None:
            worst_pen = max(worst_pen, crossedness(prev_pen, pen.wfun))
            worst_free = max(worst_free, crossedness(prev_free, free.wfun))
        prev_pen, prev_free = pen.wfun, free.wfun
    assert worst_pen == 0.0
    assert worst_free > 0.0
