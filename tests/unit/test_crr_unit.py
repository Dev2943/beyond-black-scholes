"""Phase 1C unit tests: contracts, CRR lattice, degenerate regimes, deterministic stopping."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import (
    ContractPrice,
    ExerciseStyle,
    MarketState,
    OptionRight,
    Pricer,
    PricingStatus,
    VanillaContract,
)
from amopt.pricing.deterministic import continuous_american, discrete_american, stationary_time
from amopt.pricing.engines import BSMEngine
from amopt.pricing.lattice import (
    CRRConfig,
    CRREngine,
    Probability,
    lattice_params,
    min_admissible_steps,
)


def crr(
    right: str, ex: str, S: float, K: float, T: float, r: float, q: float, v: float, **cfg: Any
) -> ContractPrice:
    return CRREngine(CRRConfig(**cfg)).price(
        VanillaContract.of(right, ex, K, T), MarketState(S, r, q, v)
    )


# ---- contracts ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kw",
    [{"strike": 0.0}, {"strike": math.nan}, {"maturity": -1.0}, {"multiplier": 0.0}],
)
def test_contract_invariants(kw: dict[str, float]) -> None:
    args: dict[str, Any] = {
        "right": "call",
        "exercise": "american",
        "strike": 100.0,
        "maturity": 1.0,
    }
    with pytest.raises(ValueError, match="must be"):
        VanillaContract.of(**(args | kw))


def test_market_state_invariants() -> None:
    with pytest.raises(ValueError, match="spot"):
        MarketState(-1.0, 0.0, 0.0, 0.2)
    with pytest.raises(ValueError, match="volatility"):
        MarketState(100.0, 0.0, 0.0, -0.2)
    MarketState(100.0, -0.02, -0.01, 0.2)  # negative rates and yields are allowed


def test_objects_are_immutable_and_engines_are_pricers() -> None:
    c = VanillaContract(OptionRight.PUT, ExerciseStyle.AMERICAN, 100.0, 1.0, multiplier=100.0)
    with pytest.raises(AttributeError):
        c.strike = 1.0  # type: ignore[misc]
    assert isinstance(CRREngine(), Pricer)
    assert isinstance(BSMEngine(), Pricer)
    res = CRREngine(CRRConfig(steps=200)).price(c, MarketState(100, 0.03, 0.0, 0.2))
    assert res.value_per_contract == pytest.approx(100 * res.value)
    with pytest.raises(TypeError):
        res.diagnostics["x"] = 1  # type: ignore[index]


def test_bsm_engine_refuses_american() -> None:
    c = VanillaContract.of("put", "american", 100.0, 1.0)
    res = BSMEngine().price(c, MarketState(100, 0.03, 0.0, 0.2))
    assert res.status is PricingStatus.UNSUPPORTED
    assert math.isnan(res.value)


def test_bsm_engine_matches_array_api() -> None:
    c = VanillaContract.of("call", "european", 105.0, 0.7)
    res = BSMEngine(greeks=True).price(c, MarketState(100, 0.03, 0.01, 0.25))
    assert res.value == float(bsm_price(100, 105, 0.7, 0.03, 0.01, 0.25, is_call=True).price)
    assert res.greeks is not None
    assert res.greeks.method == "analytic"


# ---- lattice parameters and admissibility ------------------------------------------------


def test_probabilities_sum_to_one_and_are_martingale() -> None:
    lp = lattice_params(1.0, 0.05, 0.02, 0.2, 500)
    assert lp.p_up + lp.p_down == pytest.approx(1.0, abs=4e-16)
    growth = lp.p_up * lp.u + lp.p_down * lp.d
    assert growth == pytest.approx(math.exp(0.03 / 500), rel=1e-15)


def test_probabilities_stable_for_tiny_steps() -> None:
    # sigma sqrt(dt) = 1e-7: the naive (e^g - e^-a)/(e^a - e^-a) loses ~7 digits
    lp = lattice_params(1e-10, 0.05, 0.0, 1e-2, 1)
    a = 1e-2 * math.sqrt(1e-10)
    exact = (math.expm1(0.05e-10) - math.expm1(-a)) / (2 * math.sinh(a))
    assert lp.p_up == pytest.approx(exact, rel=1e-14)


@pytest.mark.parametrize(("T", "r", "q", "v"), [(10.0, 0.5, 0.0, 0.05), (1.0, 0.1, -0.1, 0.02)])
def test_min_admissible_steps_is_tight(T: float, r: float, q: float, v: float) -> None:
    n = min_admissible_steps(T, r, q, v)
    assert n is not None
    assert n > 1
    assert lattice_params(T, r, q, v, n).admissible
    assert not lattice_params(T, r, q, v, n - 1).admissible
    assert n == math.floor((r - q) ** 2 * T / v**2) + 1


def test_invalid_lattice_is_reported_not_clipped() -> None:
    res = crr("put", "american", 100, 100, 10, 0.5, 0.0, 0.05, steps=10)
    assert res.status is PricingStatus.INVALID_LATTICE
    assert math.isnan(res.value)
    assert res.diagnostics["min_admissible_steps"] == 1000
    ok = crr("put", "american", 100, 100, 10, 0.5, 0.0, 0.05, steps=1000)
    assert ok.status is PricingStatus.OK


def test_lattice_out_of_domain() -> None:
    res = crr("call", "european", 100, 100, 1.0, 0.0, 0.0, 30.0, steps=1000)
    assert res.status is PricingStatus.OUT_OF_DOMAIN
    res = crr("call", "european", 1e308, 1e308, 1.0, -1.0, -1.0, 0.2, steps=10)
    assert res.status is PricingStatus.OUT_OF_DOMAIN


# ---- European convergence and the registered American benchmark ---------------------------


@pytest.mark.parametrize("right", ["call", "put"])
def test_european_converges_to_bsm(right: str) -> None:
    """Measured error * n is ~1.6 at n = 4000 for this OTM strike (convergence report)."""
    ref = float(bsm_price(100, 110, 1.0, 0.05, 0.02, 0.25, is_call=right == "call").price)
    errs = [
        abs(crr(right, "european", 100, 110, 1.0, 0.05, 0.02, 0.25, steps=n).value - ref)
        for n in (250, 1000, 4000)
    ]
    assert errs[2] <= 4.0 / 4000
    assert errs[2] < errs[0] / 4  # 16x more steps: at least 4x smaller despite oscillation


def test_registered_american_put_benchmark() -> None:
    """american-put-S36-K40-T1-r6-s20: provisional 4.4866 +/- 2e-4 (benchmarks/register.toml)."""
    res = crr("put", "american", 36, 40, 1.0, 0.06, 0.0, 0.2, steps=10001)
    assert res.value == pytest.approx(4.4866, abs=2e-4)


# ---- degenerate regimes ---------------------------------------------------------------------


def test_expiry_is_intrinsic_for_both_styles() -> None:
    for ex in ("european", "american"):
        assert crr("put", ex, 90, 100, 0.0, 0.05, 0.0, 0.2).value == 10.0


def test_zero_vol_european_is_discounted_payoff() -> None:
    res = crr("call", "european", 100, 100, 2.0, 0.05, 0.01, 0.0)
    assert res.value == pytest.approx(100 * math.exp(-0.02) - 100 * math.exp(-0.1), rel=1e-14)


def test_zero_vol_american_distinguishes_lattice_dates_from_continuous_time() -> None:
    # Z1: interior optimum tau* = 4.082199452; with 10 dates the lattice can only hit tau = 4
    res = crr("call", "american", 120, 100, 10.0, 0.05, 0.04, 0.0, steps=10)
    assert res.diagnostics["continuous_time_value"] == pytest.approx(20.38431744, abs=1e-8)
    assert res.diagnostics["discrete_tau"] == pytest.approx(4.0)
    assert res.value <= res.diagnostics["continuous_time_value"]  # type: ignore[operator]
    assert res.value == pytest.approx(
        discrete_american(120, 100, 10, 0.05, 0.04, 10, is_call=True).value
    )


def test_zero_spot_american_put_negative_rate_waits() -> None:
    # S = 0: exercise now pays K; waiting to T pays K e^{-rT} > K when r < 0
    res = crr("put", "american", 0.0, 100, 1.0, -0.02, 0.0, 0.2, steps=50)
    assert res.value == pytest.approx(100 * math.exp(0.02), rel=1e-14)
    res = crr("put", "american", 0.0, 100, 1.0, 0.02, 0.0, 0.2, steps=50)
    assert res.value == pytest.approx(100.0)


# ---- deterministic stopping (Z1-Z5, research handover; crr-math.md section 4) ---------------


@pytest.mark.parametrize(
    ("args", "call", "tau", "value"),
    [
        ((120, 100, 10, 0.05, 0.04), True, 4.082199452, 20.38431744),
        ((90, 100, 15, 0.04, 0.05), False, 11.778303566, 12.48590154),
        ((90, 100, 10, 0.05, 0.04), False, 0.0, 10.0),
        ((120, 100, 10, 0.04, 0.05), True, 0.0, 20.0),
        ((120, 100, 10, 0.05, 0.0), True, 10.0, 59.3469340287),
    ],
)
def test_deterministic_cases_z1_z5(
    args: tuple[float, ...], call: bool, tau: float, value: float
) -> None:
    out = continuous_american(*args, is_call=call)
    assert out.value == pytest.approx(value, abs=1e-8)
    assert out.tau == pytest.approx(tau, abs=1e-8)
    S, K, T, r, q = args
    grid = np.linspace(0, T, 200_001)
    h = S * np.exp(-q * grid) - K * np.exp(-r * grid)
    brute = np.max(np.maximum(h if call else -h, 0.0))
    assert out.value == pytest.approx(brute, abs=1e-8)


def test_stationary_time_absent_cases() -> None:
    assert stationary_time(100, 100, 0.05, 0.05) is None  # r = q
    assert stationary_time(100, 100, 0.05, 0.0) is None  # q = 0
    assert stationary_time(100, 100, 0.05, -0.02) is None  # qS/(rK) < 0


# ---- early exercise --------------------------------------------------------------------------


def test_early_exercise_premium_and_boundary() -> None:
    res = crr("put", "american", 36, 40, 1.0, 0.06, 0.0, 0.2, steps=1000, boundary=True)
    eep = res.diagnostics["early_exercise_premium"]
    assert isinstance(eep, float)
    assert eep > 0
    b = res.diagnostics["boundary"]
    crit = b.critical_spot  # type: ignore[attr-defined]
    fin = np.isfinite(crit)
    assert fin.sum() > 900
    # Odd and even dates carry interleaved node grids, so the extracted boundary is a sawtooth
    # across consecutive dates; within one parity it must rise toward K (convergence report).
    for parity in (0, 1):
        c = crit[parity::2]
        c = c[np.isfinite(c)]
        assert (np.diff(c) >= -1e-12 * 40).all()
    assert (crit[fin] < 40).all()
    assert b.disconnected_dates == 0  # type: ignore[attr-defined]


def test_call_without_dividends_never_exercised_early() -> None:
    res = crr("call", "american", 100, 90, 2.0, 0.05, 0.0, 0.3, steps=800, boundary=True)
    assert res.diagnostics["early_exercise_premium"] == pytest.approx(0.0, abs=1e-12)
    assert res.diagnostics["boundary"].exercised_nodes.sum() == 0  # type: ignore[attr-defined]


def test_zero_payoff_nodes_are_not_exercise() -> None:
    res = crr("put", "american", 100, 50, 1.0, 0.05, 0.0, 0.2, steps=300, boundary=True)
    b = res.diagnostics["boundary"]
    # every exercised node has positive payoff: the critical spot is below K
    crit = b.critical_spot[np.isfinite(b.critical_spot)]  # type: ignore[attr-defined]
    assert (crit < 50).all()


# ---- Greeks ----------------------------------------------------------------------------------


def test_european_lattice_greeks_close_to_analytic() -> None:
    res = crr("put", "european", 100, 100, 1.0, 0.05, 0.02, 0.2, steps=2000, greeks=True)
    g = (
        BSMEngine(greeks=True)
        .price(VanillaContract.of("put", "european", 100, 1.0), MarketState(100, 0.05, 0.02, 0.2))
        .greeks
    )
    assert res.greeks is not None
    assert g is not None
    assert res.greeks.delta == pytest.approx(g.delta, abs=2e-3)
    assert res.greeks.gamma == pytest.approx(g.gamma, rel=5e-3)
    assert res.greeks.vega == pytest.approx(g.vega, rel=5e-3)
    assert res.greeks.theta == pytest.approx(g.theta, rel=5e-3)
    assert res.greeks.rho == pytest.approx(g.rho, rel=5e-3)


def test_log_drift_mode_is_selectable_and_differs_at_order_one_over_n() -> None:
    a = crr("put", "american", 36, 40, 1.0, 0.06, 0.0, 0.2, steps=501).value
    b = crr(
        "put", "american", 36, 40, 1.0, 0.06, 0.0, 0.2, steps=501, probability=Probability.LOG_DRIFT
    ).value
    assert a != b
    assert abs(a - b) < 1e-3


def test_ties_are_not_reported_as_early_exercise() -> None:
    """r = q = 0: a deep-ITM put's continuation equals its payoff exactly (S is a martingale),
    so those nodes are numerical ties, not genuine early exercise."""
    tie = crr("put", "american", 100, 140, 1.0, 0.0, 0.0, 0.2, steps=400, boundary=True)
    b = tie.diagnostics["boundary"]
    assert b.exercised_nodes.sum() == 0  # type: ignore[attr-defined]
    assert b.tie_nodes.sum() > 0  # type: ignore[attr-defined]
    assert abs(tie.diagnostics["early_exercise_premium"]) < 1e-12  # type: ignore[arg-type]
    strict = crr("put", "american", 100, 140, 1.0, 1e-4, 0.0, 0.2, steps=400, boundary=True)
    assert strict.diagnostics["boundary"].exercised_nodes.sum() > 0  # type: ignore[attr-defined]


# ---- Phase 1D audit corrections ----------------------------------------------------------------

from amopt.pricing.lattice import RegionKind, step_requirement  # noqa: E402


@pytest.mark.parametrize(
    ("T", "r", "q", "v"),
    [(1.0, 0.5, 0.0, 0.05), (10.0, 0.3, -0.1, 0.02), (2.0, -0.2, 0.1, 0.03), (1.0, 0.05, 0.0, 0.4)],
)
def test_log_drift_min_steps_uses_sigma_squared(T: float, r: float, q: float, v: float) -> None:
    """Audit 1: n > (r - q - sigma^2/2)^2 T / sigma^2 (the Phase 1C code had sigma^4)."""
    req = step_requirement(T, r, q, v, Probability.LOG_DRIFT)
    expected = math.floor((r - q - 0.5 * v * v) ** 2 * T / v**2) + 1
    assert req.min_steps == expected
    assert req.verified
    assert lattice_params(T, r, q, v, expected, Probability.LOG_DRIFT).admissible
    if expected > 1:
        assert not lattice_params(T, r, q, v, expected - 1, Probability.LOG_DRIFT).admissible


@pytest.mark.parametrize("v", [1e-3, 1e-5, 1e-200])
def test_low_vol_high_carry_requirement_is_bounded(v: float) -> None:
    """Audit 1: no open-ended search; infeasible requirements are reported, not searched."""
    import time

    t0 = time.perf_counter()
    req = step_requirement(1.0, 0.25, 0.0, v)
    assert time.perf_counter() - t0 < 0.05
    c = (0.25 / v) * (0.25 / v)  # "*" gives inf on overflow; "**" would raise
    if c < 1e7:
        assert req.feasible
        assert req.min_steps == math.floor(c) + 1
    else:
        assert not req.feasible
        assert req.min_steps is None


def _avail(res: ContractPrice) -> dict[str, str]:
    out = res.diagnostics["greek_availability"]
    assert isinstance(out, dict)
    return out


def test_unsupported_inputs_give_statuses_not_exceptions() -> None:
    """Audit 2: OverflowError and ZeroDivisionError reproduced in Phase 1C."""
    a = crr("call", "american", 100, 100, 1.0, 0.0, 0.0, 1000.0, steps=1)
    assert a.status is PricingStatus.OUT_OF_DOMAIN
    b = crr("call", "american", 100, 100, 1.0, 0.05, 0.0, 1e-200, steps=1)
    assert b.status is PricingStatus.INFEASIBLE_STEPS
    assert math.isnan(a.value)
    assert math.isnan(b.value)


def test_failed_refinement_does_not_invalidate_base_price() -> None:
    """Audit 3: the 2n lattice overflows; the base price stays OK and no inf is reported."""
    res = crr(
        "call", "american", 100, 100, 1.0, 0.0, 0.0, 20.0, steps=900, richardson=True, greeks=True
    )
    assert res.status is PricingStatus.OK
    assert math.isfinite(res.value)
    assert res.diagnostics["richardson"] is None
    assert res.diagnostics["value_2n"] is None
    assert str(res.diagnostics["richardson_status"]).startswith("unavailable")
    assert res.greeks is not None
    for name in ("delta", "gamma", "vega", "theta", "rho"):
        val = getattr(res.greeks, name)
        assert math.isfinite(val) or _avail(res)[name] != "ok"


def test_bumped_greek_failure_is_reported() -> None:
    # sigma + bump pushes ln S + sigma sqrt(T n) over 700 while the base lattice is fine
    S, T, n = 100.0, 1.0, 10000
    v = (700 - math.log(S)) / math.sqrt(T * n) * (1 - 1e-6)
    res = crr("call", "european", S, 100, T, 0.0, 0.0, v, steps=n, greeks=True, european_twin=False)
    assert res.status is PricingStatus.OK
    avail = _avail(res)
    assert avail["vega"] != "ok"
    assert res.greeks is not None
    assert math.isnan(res.greeks.vega)


def test_negative_rate_call_has_bounded_exercise_interval() -> None:
    """Audit 4: r < q < 0 call. Exercise between two boundaries (double continuation region,
    Battauz, De Donno & Sbuelz 2015) is legitimate and must not be flagged as disconnected."""
    res = crr("call", "american", 100, 100, 2.0, -0.10, -0.05, 0.2, steps=400, boundary=True)
    b = res.diagnostics["boundary"]
    assert b.double_continuation_expected  # type: ignore[attr-defined]
    assert b.bounded_interval_dates > 300  # type: ignore[attr-defined]
    assert b.disconnected_dates == 0  # type: ignore[attr-defined]
    kinds = b.region_kind  # type: ignore[attr-defined]
    i = int(np.flatnonzero(kinds == RegionKind.BOUNDED_INTERVAL)[-1])
    lo, hi = b.exercise_lower[i], b.exercise_upper[i]  # type: ignore[attr-defined]
    # near expiry the interval approaches [K, K r/q] = [100, 200]
    assert 100 <= lo < hi <= 200 * 1.01


def test_standard_put_region_is_lower_tail() -> None:
    res = crr("put", "american", 36, 40, 1.0, 0.06, 0.0, 0.2, steps=500, boundary=True)
    b = res.diagnostics["boundary"]
    k = b.region_kind[b.exercised_nodes > 0]  # type: ignore[attr-defined]
    assert (k == RegionKind.LOWER_TAIL).all()
    assert not b.double_continuation_expected  # type: ignore[attr-defined]


@pytest.mark.parametrize("n", [2, 3])
def test_two_and_three_step_greeks_available(n: int) -> None:
    """Audit 5: with n = 2 the date-2 values are the terminal payoffs and must be retained."""
    res = crr("call", "american", 100, 100, 1.0, 0.05, 0.0, 0.2, steps=n, greeks=True)
    assert res.greeks is not None
    for name in ("delta", "gamma", "theta"):
        assert math.isfinite(getattr(res.greeks, name)), name
        assert _avail(res)[name] == "ok"


def test_one_step_greeks_report_unavailability() -> None:
    res = crr("call", "american", 100, 100, 1.0, 0.05, 0.0, 0.2, steps=1, greeks=True)
    assert res.greeks is not None
    assert math.isfinite(res.greeks.delta)
    av = _avail(res)
    assert av["gamma"].startswith("unavailable")
    assert math.isnan(res.greeks.gamma)
    assert av["theta"].startswith("unavailable")
    assert math.isnan(res.greeks.theta)
