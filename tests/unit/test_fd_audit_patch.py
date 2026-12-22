"""Regression tests for the Phase 1D audit patch (review of PR #3 at 132106c).

1. Calendar-time theta with cash dividends (maturity and ex-dates move together).
2. Operator admissibility for European pricing; no accepted negative prices.
3. Degenerate numerical inputs return statuses, never exceptions.
4. Policy-iteration termination is accepted only through a scaled residual test.
"""

from __future__ import annotations

import math
from functools import cache
from typing import Any

import pytest
from _model_a import european_model_a

from amopt.pricing.contracts import CashDividend, MarketState, PricingStatus, VanillaContract
from amopt.pricing.fd import Convection, FDConfig, FDEngine

pytestmark = pytest.mark.unit
H = 1e-5  # bump for the quadrature reference
Divs = tuple[tuple[float, float], ...]


def _price(right: str, ex: str, S: float, K: float, T: float, r: float, q: float, v: float,
           divs: tuple[tuple[float, float], ...] = (), **kw: Any) -> Any:  # fmt: skip
    cash = tuple(CashDividend(t, D) for t, D in divs)
    return FDEngine(FDConfig(**kw)).price(
        VanillaContract.of(right, ex, K, T), MarketState(S, r, q, v, cash)
    )


@cache
def _ref_theta(right: str, r: float, divs: tuple[tuple[float, float], ...]) -> float:
    """Independent dV/dt (S = K = 100, T = 1, q = 0, sigma = 0.2) from model-A quadrature,
    valuation shifted with expiry and ex-dates fixed; one-sided if a bump would cross."""

    def f(s: float) -> float:
        return european_model_a(100.0, 100.0, 1.0 - s, r, 0.0, 0.2,
                                [(t - s, D) for t, D in divs], right == "call")  # fmt: skip

    if min(t for t, _ in divs) <= H:
        return (3 * f(0.0) - 4 * f(-H) + f(-2 * H)) / (2 * H)
    return (f(H) - f(-H)) / (2 * H)


THETA_CASES = [
    ("call", 0.05, ((0.5, 8.0),)),  # the audit reproduction (reference -6.21712)
    ("put", 0.05, ((0.5, 8.0),)),
    ("call", -0.01, ((0.3, 2.0), (0.8, 2.0))),
    ("put", -0.01, ((0.3, 2.0), (0.8, 2.0))),
    ("call", 0.05, ((5e-5, 3.0),)),  # ex-date inside the forward bump: one-sided
    ("put", 0.05, ((5e-5, 3.0),)),
    ("call", 0.05, ((1.5e-4, 3.0),)),  # ex-date just outside the bump
    ("put", 0.03, ((0.999, 4.0),)),  # ex-date just before expiry
]


def test_audit_reproduction_value() -> None:
    assert _ref_theta("call", 0.05, ((0.5, 8.0),)) == pytest.approx(-6.21712, abs=2e-5)
    res = _price("call", "european", 100, 100, 1.0, 0.05, 0.0, 0.2, ((0.5, 8.0),),
                 space_steps=1000, time_steps=1000, greeks=True)  # fmt: skip
    assert res.greeks.theta == pytest.approx(-6.21712, abs=3e-4)  # was -5.43172


@pytest.mark.parametrize(("right", "r", "divs"), THETA_CASES)
def test_european_calendar_theta_matches_quadrature(right: str, r: float, divs: Divs) -> None:
    """Measured errors at N = M = 1000: <= 1.4e-4 (<= 3.5e-5 at 2000, second order)."""
    res = _price(right, "european", 100, 100, 1.0, r, 0.0, 0.2, divs,
                 space_steps=1000, time_steps=1000, greeks=True)  # fmt: skip
    assert res.status is PricingStatus.OK
    assert abs(res.greeks.theta - _ref_theta(right, r, divs)) < 4e-4
    crossing = min(t for t, _ in divs) <= 1e-4  # default bump 1e-4 * T
    avail = res.diagnostics["greek_availability"]["theta"]
    assert avail.startswith("ok (one-sided backward") == crossing


@pytest.mark.parametrize(("right", "r", "divs"), THETA_CASES)
def test_american_calendar_theta_matches_operator_theta(right: str, r: float, divs: Divs) -> None:
    """Independent estimate: -(L_h V) at the spot (continuation, no event at valuation).
    Measured agreement <= 3.3e-5 at N = M = 2000."""
    res = _price(right, "american", 100, 100, 1.0, r, 0.0, 0.2, divs,
                 space_steps=1000, time_steps=1000, greeks=True)  # fmt: skip
    assert res.status is PricingStatus.OK
    assert abs(res.greeks.theta - res.diagnostics["theta_operator"]) < 1.5e-4


@pytest.mark.parametrize("ex", ["european", "american"])
def test_theta_continuous_across_the_one_sided_switch(ex: str) -> None:
    """t_d = 0.5 h (one-sided) vs 1.5 h (central): theta is continuous in t_d (> 0)."""
    th = [_price("call", ex, 100, 100, 1.0, 0.05, 0.0, 0.2, ((td, 3.0),), space_steps=800,
                 time_steps=800, greeks=True).greeks.theta for td in (5e-5, 1.5e-4)]  # fmt: skip
    assert abs(th[0] - th[1]) < 3e-4


def test_expiry_sensitivity_is_a_separate_diagnostic() -> None:
    """dV/dT with ex-dates fixed relative to valuation: +5.43168 by quadrature (the old,
    mislabelled 'theta' was its negative)."""
    res = _price("call", "european", 100, 100, 1.0, 0.05, 0.0, 0.2, ((0.5, 8.0),),
                 space_steps=1000, time_steps=1000, greeks=True)  # fmt: skip
    up = european_model_a(100, 100, 1 + H, 0.05, 0, 0.2, [(0.5, 8.0)], True)
    dn = european_model_a(100, 100, 1 - H, 0.05, 0, 0.2, [(0.5, 8.0)], True)
    ref = (up - dn) / (2 * H)
    assert ref == pytest.approx(5.43168, abs=2e-5)
    assert res.diagnostics["expiry_sensitivity_dV_dT"] == pytest.approx(ref, abs=4e-4)
    assert abs(res.greeks.theta + ref) > 0.5


def test_no_dividend_theta_unchanged() -> None:
    """Without dividends calendar theta = -dV/dT; the patch must not move it."""
    res = _price("put", "american", 36.0, 40.0, 1.0, 0.06, 0.0, 0.2, (),
                 log_step=math.log(40 / 36) / 128, time_steps=1280, greeks=True)  # fmt: skip
    assert abs(res.greeks.theta - (-0.47361)) < 2e-5
    assert "expiry_sensitivity_dV_dT" not in res.diagnostics


def test_shift_rules() -> None:
    cash = (CashDividend(0.5, 1.0), CashDividend(2.0, 1.0))
    divs, why = FDEngine._shifted(1.0, cash, 0.6)
    assert divs is None
    assert "ex-dividend" in why
    divs, why = FDEngine._shifted(1.0, cash, 1.0)
    assert divs is None
    assert "expiry" in why
    divs, why = FDEngine._shifted(1.0, cash, -0.1)  # moving valuation earlier never crosses
    assert why == "ok"
    assert divs == ((0.5, 1.0),)  # tau_d = T - t_d unchanged; t >= T ignored


# ------------------------------------------------------------------ 2. admissibility
def test_central_peclet_failure_is_invalid_for_european() -> None:
    """Audit reproduction: was -0.02847686 with status OK."""
    res = _price("put", "european", 85.0, 100.0, 1.0, 0.20, 0.0, 0.001,
                 space_steps=100, time_steps=100, convection=Convection.CENTRAL)  # fmt: skip
    assert res.status is PricingStatus.INVALID_GRID
    assert math.isnan(res.value)
    assert "Peclet" in res.diagnostics["reason"]
    auto = _price("put", "european", 85.0, 100.0, 1.0, 0.20, 0.0, 0.001,
                  space_steps=100, time_steps=100)  # fmt: skip
    assert auto.status is PricingStatus.OK
    assert auto.value >= 0.0
    assert auto.diagnostics["convection_used"] == "upwind"


def test_dominance_failure_is_invalid_for_european() -> None:
    res = _price("put", "european", 100.0, 100.0, 10.0, -0.5, 0.0, 0.2,
                 scheme="be", time_steps=2, space_steps=200)  # fmt: skip
    assert res.status is PricingStatus.INVALID_GRID


def test_cn_monotonicity_diagnostics_reported() -> None:
    res = _price("put", "european", 100.0, 100.0, 1.0, 0.05, 0.0, 0.2,
                 space_steps=400, time_steps=50)  # fmt: skip
    assert res.status is PricingStatus.OK
    assert res.diagnostics["cn_explicit_monotone"] is False  # coarse k: CN explicit part
    assert res.diagnostics["negative_grid_nodes"] == 0
    assert res.value > 0.0


def test_negative_price_is_never_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force a negative grid (simulating a non-monotone CN result): NUMERICAL_FAILURE, the
    value is reported unclipped."""
    import amopt.pricing.fd.bsm_pde as m

    real = m.solve

    def fake(*a: Any, **k: Any) -> Any:
        sol, why, st, d = real(*a, **k)
        if sol is not None:
            sol.values = sol.values - 100.0
        return sol, why, st, d

    monkeypatch.setattr(m, "solve", fake)
    res = _price("put", "european", 100.0, 100.0, 1.0, 0.05, 0.0, 0.2,
                 space_steps=200, time_steps=200)  # fmt: skip
    assert res.status is PricingStatus.NUMERICAL_FAILURE
    assert res.value < 0.0
    assert "negative price" in res.diagnostics["reason"]


# ------------------------------------------------------------------ 3. degenerate inputs
@pytest.mark.parametrize(
    ("sigma", "kw", "fragment"),
    [
        (1e-200, {}, "too small for a grid"),  # was ZeroDivisionError
        (0.20, {"log_step": 1e-320}, "resolution"),  # was OverflowError
        (0.20, {"log_step": 1e-9}, "nodes"),  # 1e9 nodes requested
        (0.20, {"log_step": 1e300}, "float64 range"),
    ],
)
def test_degenerate_grids_give_statuses(sigma: float, kw: dict[str, Any], fragment: str) -> None:
    res = _price("call", "european", 100.0, 100.0, 1.0, 0.05 if sigma > 1e-100 else 0.0, 0.0,
                 sigma, (), **kw)  # fmt: skip
    assert res.status is PricingStatus.INVALID_GRID
    assert math.isnan(res.value)
    assert fragment in res.diagnostics["reason"]


def test_work_budget_is_checked_before_marching() -> None:
    import amopt.pricing.fd.bsm_pde as m

    grid, _ = m.build_grid(100.0, 100.0, 1.0, 0.05, 0.0, 0.2, FDConfig(space_steps=40_000))
    assert grid is not None
    sol, why, st, _ = m.solve(grid, 100.0, 1.0, 0.05, 0.0, 0.2, True, False,
                              FDConfig(time_steps=999_999))  # fmt: skip
    assert sol is None
    assert st is PricingStatus.INVALID_GRID
    assert "work" in str(why)


def test_non_finite_operator_is_reported() -> None:
    import amopt.pricing.fd.bsm_pde as m

    grid, _ = m.build_grid(100.0, 100.0, 1.0, 0.05, 0.0, 0.2, FDConfig())
    assert grid is not None
    sol, why, st, _ = m.solve(grid, 100.0, 1.0, 0.05, 0.0, 1e200, True, False, FDConfig())
    assert sol is None
    assert st is PricingStatus.INVALID_GRID
    assert "not finite" in str(why)


def test_greeks_with_huge_volatility_bump_inputs_do_not_raise() -> None:
    res = _price("put", "american", 100.0, 100.0, 1.0, 0.05, 0.0, 5.0, (),
                 space_steps=200, time_steps=200, greeks=True)  # fmt: skip
    assert res.status in (PricingStatus.OK, PricingStatus.INVALID_GRID)
    if res.status is PricingStatus.OK:
        assert all(math.isfinite(getattr(res.greeks, g)) or
                   not res.diagnostics["greek_availability"][g].startswith("ok")
                   for g in ("delta", "gamma", "vega", "theta", "rho"))  # fmt: skip


# ------------------------------------------------------------------ 4. LCP acceptance
LCP_CASES = [
    ("poor conditioning: sigma = 3, fine grid", ("put", 100.0, 100.0, 1.0, 0.05, 0.0, 3.0),
     {"space_steps": 3000, "time_steps": 300}),
    ("low volatility (upwind)", ("put", 100.0, 100.0, 1.0, 0.05, 0.0, 0.02),
     {"space_steps": 400, "time_steps": 400}),
    ("negative rates, double continuation", ("put", 100.0, 100.0, 2.0, -0.05, -0.10, 0.2),
     {"space_steps": 800, "time_steps": 400}),
    ("fine grid (8229 nodes)", ("put", 36.0, 40.0, 1.0, 0.06, 0.0, 0.2),
     {"log_step": math.log(40 / 36) / 256, "time_steps": 2560}),
    ("deep ITM short maturity", ("put", 50.0, 100.0, 0.05, 0.08, 0.0, 0.3),
     {"space_steps": 800, "time_steps": 200}),
]  # fmt: skip


@pytest.mark.parametrize(("name", "args", "kw"), LCP_CASES, ids=[c[0] for c in LCP_CASES])
def test_lcp_acceptance_measures(name: str, args: tuple[Any, ...], kw: dict[str, Any]) -> None:
    right, S, K, T, r, q, v = args
    res = _price(right, "american", S, K, T, r, q, v, (), **kw)
    d = res.diagnostics
    assert res.status is PricingStatus.OK, d.get("reason")
    assert d["lcp_acceptance_failures"] == 0
    assert d["lcp_primal_violation_max"] <= 1.0
    assert d["lcp_dual_violation_max"] <= 1.0
    assert d["lcp_scaled_residual_max"] <= 1.0


def test_acceptance_failure_is_not_converged(monkeypatch: pytest.MonkeyPatch) -> None:
    """If the stopping rule fires but the residual test fails, the step is NOT accepted:
    corrupting the linear solve makes the iterate infeasible."""
    import amopt.pricing.fd.bsm_pde as m

    real = m._gtsv

    def corrupt(dl: Any, d: Any, du: Any, b: Any) -> Any:
        return real(dl, d, du, b) * (1.0 + 1e-6)

    monkeypatch.setattr(m, "_gtsv", corrupt)
    res = _price("put", "american", 36.0, 40.0, 1.0, 0.06, 0.0, 0.2, (),
                 space_steps=200, time_steps=50)  # fmt: skip
    assert res.status is PricingStatus.NOT_CONVERGED
    assert res.diagnostics["lcp_acceptance_failures"] > 0


@pytest.mark.parametrize("call", [True, False])
@pytest.mark.parametrize(("r", "td", "D"), [(0.05, 0.5, 8.0), (0.05, 5e-5, 3.0), (0.03, 0.999, 4.0),
                                           (0.05, 0.94, 4.0)])  # fmt: skip
def test_reference_quadrature_is_accurate(call: bool, r: float, td: float, D: float) -> None:
    """The fixed-node model-A reference against adaptive quadrature with the kink as a
    breakpoint (scipy quad, 1e-14): measured agreement <= 4e-15."""
    import warnings

    from scipy import integrate

    from amopt.pricing.bsm import bsm_price

    S, K, T, q, sig = 100.0, 100.0, 1.0, 0.0, 0.2
    dr, vol = (r - q - 0.5 * sig * sig) * td, sig * math.sqrt(td)

    def f(z: float) -> float:
        s = max(S * math.exp(dr + vol * z) - D, 0.0)
        v = (float(bsm_price(s, K, T - td, r, q, sig, is_call=call).price) if s > 0
             else (0.0 if call else K * math.exp(-r * (T - td))))  # fmt: skip
        return v * math.exp(-0.5 * z * z)

    zk = (math.log((K + D) / S) - dr) / vol
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        val, _ = integrate.quad(f, -12, 12, points=[zk], epsabs=1e-14, epsrel=1e-14, limit=1000)
    ref = math.exp(-r * td) * val / math.sqrt(2 * math.pi)
    assert european_model_a(S, K, T, r, q, sig, [(td, D)], call) == pytest.approx(ref, abs=1e-12)


# ------------------------------------------------------------------ review 2 (a152fc9)
def test_strike_alignment_overflow_is_invalid_grid() -> None:
    """S = 101 (strike off the spot node) with log_step = 1e-320: round(inf) used to raise."""
    res = _price("call", "european", 101.0, 100.0, 1.0, 0.05, 0.0, 0.20, (), log_step=1e-320)
    assert res.status is PricingStatus.INVALID_GRID
    assert "resolution" in res.diagnostics["reason"]
    res = _price("call", "european", 101.0, 100.0, 1.0, 0.05, 0.0, 0.20, (), log_step=1e-12)
    assert res.status is PricingStatus.INVALID_GRID  # 1e10 cells requested by the alignment


def _shift_values(monkeypatch: pytest.MonkeyPatch, delta: float, only_american: bool) -> None:
    import amopt.pricing.fd.bsm_pde as m

    real = m.solve

    def fake(*a: Any, **k: Any) -> Any:
        sol, why, st, d = real(*a, **k)
        american = a[7]
        if sol is not None and (american or not only_american):
            sol.values = sol.values + delta
        return sol, why, st, d

    monkeypatch.setattr(m, "solve", fake)


def test_rounding_negative_price_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    """A deep-OTM value pushed to -1e-19 (rounding level, the reviewer's magnitude): status
    ROUNDING_NEGATIVE, value unclipped."""
    import amopt.pricing.fd.bsm_pde as m

    real = m.solve

    def fake(*a: Any, **k: Any) -> Any:
        sol, why, st, d = real(*a, **k)
        if sol is not None:
            sol.values = sol.values.copy()
            sol.values[a[0].spot_index] = -8.45e-19
        return sol, why, st, d

    monkeypatch.setattr(m, "solve", fake)
    res = _price("call", "european", 30.0, 100.0, 0.25, 0.03, 0.0, 0.1, (),
                 space_steps=200, time_steps=200)  # fmt: skip
    assert res.status is PricingStatus.ROUNDING_NEGATIVE
    assert res.value == -8.45e-19
    assert res.diagnostics["price_sign_class"] == "negative_rounding"


def test_negative_premium_is_classified(monkeypatch: pytest.MonkeyPatch) -> None:
    # rounding-level: the American solve lowered by 1e-14 below a zero-premium case
    _shift_values(monkeypatch, -1e-14, only_american=True)
    # Pinned to the LCP path: since the Phase 2 patch this no-exercise call would otherwise be
    # priced by the European identity (ADR-0018), and this test targets the LCP's guard.
    res = _price("call", "american", 100.0, 100.0, 1.0, 0.05, 0.0, 0.25, (),
                 space_steps=300, time_steps=300, european_twin=True,
                 no_exercise_identity=False)  # fmt: skip
    assert res.status is PricingStatus.OK
    assert res.diagnostics["early_exercise_premium"] < 0.0
    assert res.diagnostics["early_exercise_premium_class"] == "negative_rounding"


def test_material_negative_premium_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    _shift_values(monkeypatch, -1e-6, only_american=True)
    # Pinned to the LCP path: since the Phase 2 patch this no-exercise call would otherwise be
    # priced by the European identity (ADR-0018), and this test targets the LCP's guard.
    res = _price("call", "american", 100.0, 100.0, 1.0, 0.05, 0.0, 0.25, (),
                 space_steps=300, time_steps=300, european_twin=True,
                 no_exercise_identity=False)  # fmt: skip
    assert res.status is PricingStatus.NUMERICAL_FAILURE
    assert "American below European" in res.diagnostics["reason"]


def test_dividend_jump_undershoot_is_recorded_not_clipped() -> None:
    """Measured (576-case sweep): the cubic jump undershoots to -5.1e-5 here (deep OTM put
    region after a large ex-date close to expiry). Recorded as material; the price itself is
    unaffected and positive."""
    res = _price("put", "european", 30.0, 100.0, 1.0, 0.03, 0.0, 0.1, ((0.95, 20.0),),
                 space_steps=150, time_steps=150, dividend_interpolation="cubic")  # fmt: skip
    d = res.diagnostics
    assert res.status is PricingStatus.OK
    assert d["dividend_jump_negative_nodes_material"] > 0
    assert d["dividend_jump_min_value"] < -d["rounding_bound"]
    assert any("undershoot" in w for w in d["warnings"])


def test_rounding_negative_grid_nodes_are_counted_separately() -> None:
    """Measured with the cubic jump: final grid minimum -1.6e-51 (rounding) for this deep-OTM
    call. (The pchip default produces no negative node here.)"""
    res = _price("call", "european", 30.0, 100.0, 1.0, 0.03, 0.0, 0.1, ((0.95, 20.0),),
                 space_steps=150, time_steps=150, dividend_interpolation="cubic")  # fmt: skip
    d = res.diagnostics
    assert d["negative_grid_nodes"] == 0  # material
    assert d["negative_grid_nodes_rounding"] >= 1
    assert -d["rounding_bound"] <= d["min_grid_value"] < 0.0
    assert res.status is PricingStatus.OK


def test_pchip_default_does_not_undershoot() -> None:
    """Phase 2 decision (predefined study): the shape-preserving default has no undershoot in
    the case where the cubic spline goes to -5.1e-5."""
    res = _price("put", "european", 30.0, 100.0, 1.0, 0.03, 0.0, 0.1, ((0.95, 20.0),),
                 space_steps=150, time_steps=150)  # fmt: skip
    d = res.diagnostics
    assert FDConfig().dividend_interpolation == "pchip"
    assert d["dividend_jump_negative_nodes_material"] == 0
    assert d["dividend_jump_min_value"] >= -d["rounding_bound"]
