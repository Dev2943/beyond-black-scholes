"""Phase 2 PDE features: graded / adaptive time grids, sub-grid exercise boundaries, the
cum-dividend critical price, and the independent integral-equation boundary.

Expected values are independent of the code under test: the American references are the
benchmark register entry (4.486674 +- 5e-6) and the uniform 40000-step study reference; the
dividend critical price is the root of S - K = C_BSM(S - D) (closed form + root finding)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.optimize import brentq

from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import (
    CashDividend,
    MarketState,
    PricingStatus,
    VanillaContract,
)
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.lattice.crr import ExerciseBoundary
from amopt.validation.boundary_ie import boundary_at, put_boundary_ie

pytestmark = pytest.mark.unit

PUT = VanillaContract.of("put", "american", 40.0, 1.0)
MKT = MarketState(36.0, 0.06, 0.0, 0.20)
REF = 4.486674  # benchmark register, tolerance 5e-6
# Level 4 of the predefined adaptive ladder (configs/phase2/time_stepping.toml): dnorm and dt0
# are refined together (Forsyth & Vetzal 2002, section 10); dnorm alone is not enough.
ADAPT_L4 = FDConfig(space_steps=800, time_grid="adaptive", adaptive_dnorm=0.025,
                    adaptive_dt0_rel=6.25e-5)  # fmt: skip


@pytest.mark.parametrize("grid", ["uniform", "graded", "adaptive"])
def test_time_grids_price_benchmark(grid: str) -> None:
    cfg = FDConfig(space_steps=800, time_steps=400, time_grid=grid, adaptive_dnorm=0.025)
    res = FDEngine(cfg).price(PUT, MKT)
    assert res.status is PricingStatus.OK
    # space error at 800 nodes is ~1e-4; the time grids must not add more than that
    assert abs(res.value - REF) < 5e-4


def test_graded_beats_uniform_at_equal_steps() -> None:
    """Phase 2C finding, pinned: at 100 steps graded CN-R4 is >= 10x more accurate in time."""
    ref = FDEngine(FDConfig(space_steps=400, time_steps=20000, time_grid="graded")).price(PUT, MKT)
    u = FDEngine(FDConfig(space_steps=400, time_steps=100)).price(PUT, MKT)
    g = FDEngine(FDConfig(space_steps=400, time_steps=100, time_grid="graded")).price(PUT, MKT)
    assert abs(g.value - ref.value) * 10 < abs(u.value - ref.value)


def test_adaptive_reports_steps_and_greeks() -> None:
    res = FDEngine(FDConfig(space_steps=400, time_grid="adaptive", greeks=True)).price(PUT, MKT)
    assert res.status is PricingStatus.OK
    steps = res.diagnostics["adaptive_steps"]
    assert isinstance(steps, int)
    assert steps > 10
    assert res.greeks is not None
    assert math.isfinite(res.greeks.theta)


def test_adaptive_lands_on_ex_dates_and_converges() -> None:
    """With a cash dividend the adaptive ladder converges (error ratio ~4 per level, measured
    in Phase 2C) but with a constant ~14x larger than without the dividend: pinned as a ratio,
    not as an absolute tolerance (docs/phase2/time-stepping.md, finding T-5)."""
    c = VanillaContract.of("call", "american", 100.0, 1.0)
    m = MarketState(100.0, 0.05, 0.0, 0.25, (CashDividend(0.37, 3.0),))
    ref = FDEngine(FDConfig(space_steps=800, time_steps=8000, time_grid="graded")).price(c, m)
    errs = []
    for k in (2, 3, 4):
        cfg = FDConfig(space_steps=800, time_grid="adaptive", adaptive_dnorm=0.4 / 2**k,
                       adaptive_dt0_rel=0.016 / 4**k)  # fmt: skip
        a = FDEngine(cfg).price(c, m)
        assert a.status is PricingStatus.OK
        nodes = a.diagnostics["dividend_exercise_nodes"]
        assert isinstance(nodes, list)
        assert len(nodes) == 1
        errs.append(abs(a.value - ref.value))
    assert errs[0] / errs[1] > 3.0
    assert errs[1] / errs[2] > 3.0


def test_adaptive_accuracy_depends_on_initial_step() -> None:
    """Phase 2C finding, pinned: with the coarse default dt0 the Rannacher start dominates."""
    c = VanillaContract.of("put", "american", 100.0, 2.0)
    m = MarketState(100.0, -0.05, -0.10, 0.20)
    ref = FDEngine(FDConfig(space_steps=800, time_steps=4000, time_grid="graded")).price(c, m)
    coarse = FDEngine(FDConfig(space_steps=800, time_grid="adaptive", adaptive_dnorm=0.025))
    fine = FDEngine(ADAPT_L4)
    assert abs(fine.price(c, m).value - ref.value) * 10 < abs(coarse.price(c, m).value - ref.value)


def test_adaptive_negative_rate_mmatrix() -> None:
    m = MarketState(100.0, -0.05, -0.10, 0.20)
    c = VanillaContract.of("put", "american", 100.0, 2.0)
    a = FDEngine(ADAPT_L4).price(c, m)
    g = FDEngine(FDConfig(space_steps=800, time_steps=2000, time_grid="graded")).price(c, m)
    assert a.status is PricingStatus.OK
    assert abs(a.value - g.value) < 1e-4


def test_unknown_time_grid_is_rejected() -> None:
    with pytest.raises(ValueError, match="time_grid"):
        FDConfig(time_grid="weekly")


def test_integral_equation_boundary_converges() -> None:
    b1 = boundary_at(40.0, 1.0, 0.06, 0.0, 0.2, 0.5, n=500)
    b2 = boundary_at(40.0, 1.0, 0.06, 0.0, 0.2, 0.5, n=1000)
    assert abs(b1 - b2) < 1e-4
    _, B = put_boundary_ie(40.0, 1.0, 0.06, 0.0, 0.2, n=200)
    assert B[0] == 40.0
    assert np.all(np.diff(B) < 0.0)  # decreasing in time to expiry


def test_integral_equation_rejects_nonpositive_rate() -> None:
    with pytest.raises(ValueError, match="r > 0"):
        put_boundary_ie(40.0, 1.0, -0.01, 0.0, 0.2)


def test_subgrid_boundary_beats_nodal_against_independent_reference() -> None:
    D = math.log(40.0 / 36.0)
    cfg = FDConfig(log_step=D / 128, time_steps=1280, boundary=True, time_grid="graded")
    b = FDEngine(cfg).price(PUT, MKT).diagnostics["boundary"]
    assert isinstance(b, ExerciseBoundary)
    assert b.exercise_upper_interp is not None
    assert b.interp_uncertainty_upper is not None
    tau, B = put_boundary_ie(40.0, 1.0, 0.06, 0.0, 0.2, n=1000)
    sel = b.times < 0.99
    ie = np.interp(np.sqrt(1.0 - b.times[sel]), np.sqrt(tau), B)
    e_int = np.abs(b.exercise_upper_interp[sel] - ie)
    e_raw = np.abs(b.exercise_upper[sel] - ie)
    assert np.median(e_int) < 0.5 * np.median(e_raw)
    # the stated uncertainty covers the error at (almost) every date
    cover = e_int <= 2.0 * b.interp_uncertainty_upper[sel] + 1e-4
    assert cover.mean() > 0.95
    # raw nodal values are preserved alongside the estimate
    assert np.all(np.isfinite(b.exercise_upper[sel]))


def test_lattice_boundaries_have_no_subgrid_estimate() -> None:
    from amopt.pricing.lattice import CRRConfig, CRREngine

    b = CRREngine(CRRConfig(steps=200, boundary=True)).price(PUT, MKT).diagnostics["boundary"]
    assert isinstance(b, ExerciseBoundary)
    assert b.exercise_upper_interp is None


def test_dividend_critical_price_matches_closed_form() -> None:
    K, T, r, v, td, D = 100.0, 1.0, 0.05, 0.25, 0.5, 5.0

    def f(s: float) -> float:
        return (s - K) - float(bsm_price(s - D, K, T - td, r, 0.0, v, is_call=True).price)

    exact = brentq(f, K + D + 1e-9, 20 * K, xtol=1e-12)
    res = FDEngine(FDConfig(space_steps=2000, time_steps=2000)).price(
        VanillaContract.of("call", "american", K, T),
        MarketState(100.0, r, 0.0, v, (CashDividend(td, D),)),
    )
    recs = res.diagnostics["dividend_exercise_boundary"]
    assert isinstance(recs, list)
    assert len(recs) == 1
    t, nodal, est, unc = (float(v) for v in recs[0])
    assert abs(t - td) < 1e-12
    assert abs(est - exact) < 1e-3
    assert abs(est - exact) <= 2 * unc
    assert abs(nodal - exact) > abs(est - exact)
