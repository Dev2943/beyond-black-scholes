"""Finite-difference BSM PDE: operator checks, LCP/policy iteration, convergence, Greeks."""

from __future__ import annotations

import itertools
import math
from typing import Any

import numpy as np
import pytest

from amopt.pricing.bsm import bsm_greeks, bsm_price
from amopt.pricing.contracts import MarketState, PricingStatus, VanillaContract
from amopt.pricing.fd import Convection, FDConfig, FDEngine, check_m_matrix, operator
from amopt.pricing.lattice import RegionKind
from amopt.pricing.lattice.crr import ExerciseBoundary

pytestmark = pytest.mark.unit

AP = (36.0, 40.0, 1.0, 0.06, 0.0, 0.2)
D_AP = math.log(40.0 / 36.0)


def _fd(right: str, ex: str, S: float, K: float, T: float, r: float, q: float, v: float,
        **kw: Any) -> tuple[float, PricingStatus, dict[str, Any], Any]:  # fmt: skip
    res = FDEngine(FDConfig(**kw)).price(
        VanillaContract.of(right, ex, K, T), MarketState(S, r, q, v)
    )
    return res.value, res.status, dict(res.diagnostics), res.greeks


def test_config_validation() -> None:
    with pytest.raises(ValueError, match="rannacher"):
        FDConfig(rannacher_half_steps=3)
    with pytest.raises(ValueError, match="space_steps"):
        FDConfig(space_steps=1)


def test_m_matrix_check_central_and_upwind() -> None:
    # Peclet: sigma^2/2 >= |mu| h/2 fails for tiny sigma and large drift on a coarse grid
    op_c = operator(0.5, 0.0, 0.01, 0.1, Convection.CENTRAL)
    assert not check_m_matrix(op_c, 0.5, 0.01).z_pattern
    op_a = operator(0.5, 0.0, 0.01, 0.1, Convection.AUTO)
    assert op_a.scheme == "upwind"
    assert check_m_matrix(op_a, 0.5, 0.01).ok
    # negative rate: margin 1 + theta k r
    op = operator(-0.5, 0.0, 0.2, 0.01, Convection.AUTO)
    chk = check_m_matrix(op, 1.0, 5.0)
    assert not chk.ok
    assert chk.dominance_margin == pytest.approx(1.0 - 2.5, abs=1e-12)


def test_invalid_operator_is_reported_not_patched() -> None:
    """r = -0.5, T = 10, BE with 2 steps: theta k |r| = 2.5 >= 1, A is not diagonally dominant."""
    val, st, d, _ = _fd("put", "american", 100.0, 100.0, 10.0, -0.5, 0.0, 0.2,
                        scheme="be", time_steps=2, space_steps=200)  # fmt: skip
    assert st is PricingStatus.INVALID_GRID
    assert math.isnan(val)
    assert "diagonally dominant" in str(d["reason"])
    val, st, d, _ = _fd("put", "american", 36.0, 40.0, 1.0, 0.06, 0.0, 0.01,
                        convection="central", space_steps=50, time_steps=50)  # fmt: skip
    assert st is PricingStatus.INVALID_GRID
    assert "Peclet" in str(d["reason"])
    _, st, d, _ = _fd("put", "american", 36.0, 40.0, 1.0, 0.06, 0.0, 0.01,
                      space_steps=50, time_steps=50)  # fmt: skip
    assert st is PricingStatus.OK
    assert d["convection_used"] == "upwind"


def test_grid_beyond_float64_is_reported() -> None:
    val, st, d, _ = _fd("put", "european", 100.0, 100.0, 1.0, 0.0, 0.0, 200.0)
    assert st is PricingStatus.INVALID_GRID
    assert math.isnan(val)
    assert "float64" in str(d["reason"])


def test_european_space_second_order() -> None:
    """Measured (CN R4, M = 2000): value errors -7.49e-3, -1.87e-3, -4.68e-4 at h = .02/.01/.005;
    observed order 2.00."""
    S, K, T, r, q, v = 100.0, 100.0, 1.0, 0.05, 0.02, 0.25
    ex = float(bsm_price(S, K, T, r, q, v, is_call=False).price)
    errs = [_fd("put", "european", S, K, T, r, q, v, log_step=h, time_steps=2000)[0] - ex
            for h in (0.02, 0.01, 0.005)]  # fmt: skip
    for a, b in itertools.pairwise(errs):
        assert 3.8 < a / b < 4.2
    assert abs(errs[-1]) < 5e-4


@pytest.mark.parametrize(("half", "gamma_ok"), [(0, False), (2, False), (4, True)])
def test_rannacher_gamma_at_coarse_time_step(half: int, gamma_ok: bool) -> None:
    """ATM European put, h = 0.0025, M = 25, errors vs the same grid at M = 12800 (study):
    gamma error R0 2.47, R2 1.8e-4 (erratic in M), R4 5.5e-6 (second order)."""
    S, K, T, r, q, v = 100.0, 100.0, 1.0, 0.05, 0.02, 0.25
    _, _, _, g = _fd("put", "european", S, K, T, r, q, v, log_step=0.0025, time_steps=25,
                     rannacher_half_steps=half, greeks=True)  # fmt: skip
    ref = float(bsm_greeks(S, K, T, r, q, v, is_call=False).gamma)
    err = abs(g.gamma - ref)
    assert (err < 2e-5) is gamma_ok


def test_european_greeks_vs_bsm() -> None:
    S, K, T, r, q, v = 100.0, 105.0, 0.75, 0.04, 0.02, 0.3
    for right in ("call", "put"):
        _, st, d, g = _fd(right, "european", S, K, T, r, q, v, log_step=0.0025, time_steps=1000,
                          greeks=True)  # fmt: skip
        assert st is PricingStatus.OK
        ref = bsm_greeks(S, K, T, r, q, v, is_call=right == "call")
        bound = {"delta": 2e-5, "gamma": 2e-6, "vega": 2e-3, "theta": 2e-3, "rho": 2e-3}
        for k, b in bound.items():
            assert abs(getattr(g, k) - float(getattr(ref, k))) < b, k
        avail = d["greek_availability"]
        assert isinstance(avail, dict)
        assert all(str(x).startswith("ok") for x in avail.values())


def test_american_put_lcp_solution_quality() -> None:
    """Measured: residual ~1e-16; PI mean 1.2-1.7 solves per step, max <= 26 (bound N + 1)."""
    val, st, d, _ = _fd("put", "american", *AP, log_step=D_AP / 64, time_steps=640)
    assert st is PricingStatus.OK
    assert float(d["complementarity_residual_max"]) < 1e-14
    assert int(d["pi_iterations_max"]) <= int(d["nodes"]) - 1
    assert abs(val - 4.486674) < 6e-5  # measured error at m = 64: -4.6e-5


def test_policy_iteration_fine_grid_terminates() -> None:
    """Regression: on 8229 nodes the exact-comparison policy rule cycled at rounding level far
    out of the money (c = 0, x ~ 0) and hit its cap. The rounding-level tie rule fixes it."""
    val, st, d, _ = _fd("put", "american", *AP, log_step=D_AP / 256, time_steps=2560)
    assert st is PricingStatus.OK
    assert int(d["pi_iterations_max"]) < 100
    assert abs(val - 4.486674) < 1e-5


def test_american_dominates_european_on_the_same_grid() -> None:
    for right, S, K, r, q in [("put", 36.0, 40.0, 0.06, 0.0), ("call", 100.0, 100.0, 0.03, 0.08),
                              ("put", 100.0, 90.0, -0.01, 0.0)]:  # fmt: skip
        _, st, d, _ = _fd(right, "american", S, K, 1.0, r, q, 0.3, space_steps=400,
                          time_steps=400, european_twin=True)  # fmt: skip
        assert st is PricingStatus.OK
        assert float(d["early_exercise_premium"]) >= -1e-12


def test_no_early_exercise_cases() -> None:
    """Call with q = 0, and put with r <= 0, q = 0: no early exercise; EEP is 0 to rounding."""
    for right, r, q in [("call", 0.05, 0.0), ("put", -0.01, 0.0)]:
        _, _, d, _ = _fd(right, "american", 100.0, 100.0, 1.0, r, q, 0.25, space_steps=400,
                         time_steps=400, european_twin=True)  # fmt: skip
        assert abs(float(d["early_exercise_premium"])) < 1e-10


def test_exercise_region_shapes() -> None:
    _, _, d, _ = _fd("call", "american", 100.0, 100.0, 2.0, -0.10, -0.05, 0.20,
                     space_steps=800, time_steps=400, boundary=True)  # fmt: skip
    b = d["boundary"]
    assert isinstance(b, ExerciseBoundary)
    assert b.double_continuation_expected
    assert b.bounded_interval_dates > 0
    assert b.disconnected_dates == 0
    _, _, d, _ = _fd("put", "american", *AP, space_steps=800, time_steps=400, boundary=True)
    b = d["boundary"]
    assert isinstance(b, ExerciseBoundary)
    kinds = set(np.unique(b.region_kind).tolist())
    assert kinds <= {RegionKind.NONE, RegionKind.LOWER_TAIL}
    crit = b.critical_spot[np.isfinite(b.critical_spot)]
    assert np.all(crit < 40.0)


def test_american_put_theta_is_instantaneous() -> None:
    """Instantaneous theta -0.47361 (PDE central, PDE operator, LR and QuantLib-FD central
    differences agree; docs/phase1d/theta-discrepancy.md). Measured at m = 128: -0.473600."""
    _, _, d, g = _fd("put", "american", *AP, log_step=D_AP / 128, time_steps=1280, greeks=True)
    assert g is not None
    assert abs(g.theta - (-0.47361)) < 2e-5
    assert abs(float(d["theta_operator"]) - (-0.47361)) < 2e-5


def test_degenerate_regimes() -> None:
    val, st, d, _ = _fd("put", "american", 90.0, 100.0, 10.0, 0.05, 0.04, 0.0)
    assert st is PricingStatus.OK
    assert d["regime"] == "zero_vol"
    assert val == pytest.approx(10.0, abs=1e-12)
    val, st, _, _ = _fd("call", "american", 120.0, 100.0, 0.0, 0.05, 0.0, 0.2)
    assert val == 20.0


def test_off_node_strike_uses_cell_average() -> None:
    """|ln(S/K)| < h/2: the strike cannot be a node; value still converges (second order)."""
    S, K, T, r, q, v = 100.0, 100.05, 1.0, 0.05, 0.02, 0.25
    ex = float(bsm_price(S, K, T, r, q, v, is_call=True).price)
    errs = []
    for h in (0.02, 0.01, 0.005):
        val, _, d, _ = _fd("call", "european", S, K, T, r, q, v, log_step=h, time_steps=2000)
        assert d["strike_on_node"] is False
        errs.append(abs(val - ex))
    assert errs[2] < errs[1] < errs[0]
    assert errs[1] / errs[2] > 3.0
