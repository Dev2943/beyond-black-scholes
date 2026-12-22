"""Phase 1A unit tests: anchors, regimes, statuses and Greek conventions."""

from __future__ import annotations

import math

import numpy as np
import pytest

from amopt.pricing.bsm import (
    GreekStatus,
    InputIssue,
    PriceStatus,
    Regime,
    bsm_greeks,
    bsm_price,
)

EPS = float(np.finfo(np.float64).eps)


def price(*a: float, call: bool = True) -> float:
    return float(bsm_price(*a, is_call=call).price)


# ---- register anchors (independently reproduced values, docs benchmarks/register.toml) ----


@pytest.mark.parametrize(
    ("args", "call", "ref"),
    [
        ((100, 100, 1, 0.05, 0, 0.2), True, 10.450583572185567),
        ((100, 100, 1, 0.05, 0, 0.2), False, 5.5735260222569677),
        ((42, 40, 0.5, 0.1, 0, 0.2), True, 4.7594223928715332),
    ],
)
def test_register_anchors(args: tuple[float, ...], call: bool, ref: float) -> None:
    assert price(*args, call=call) == pytest.approx(ref, abs=1e-12, rel=0)


def test_scalar_inputs_give_0d_arrays() -> None:
    res = bsm_price(100, 100, 1, 0.05, 0, 0.2, is_call=True)
    assert res.price.shape == ()
    assert isinstance(float(res.price), float)


def test_broadcasting_shape() -> None:
    res = bsm_price(100, np.array([[90.0], [110.0]]), [0.5, 1.0, 2.0], 0.01, 0.0, 0.2, is_call=True)
    assert res.price.shape == (2, 3)


# ---- regimes ---------------------------------------------------------------------------


def test_zero_vol_is_discounted_deterministic_payoff_not_intrinsic() -> None:
    S, K, T, r, q = 100.0, 100.0, 2.0, 0.05, 0.01
    c = price(S, K, T, r, q, 0.0, call=True)
    assert c == pytest.approx(S * math.exp(-q * T) - K * math.exp(-r * T), rel=1e-15)
    assert c > 0.0  # intrinsic (S - K)^+ would be 0
    p = price(S, K, T, r, q, 0.0, call=False)
    assert p == 0.0


def test_zero_vol_negative_rate_put() -> None:
    S, K, T, r, q = 100.0, 100.0, 1.0, -0.01, 0.0
    p = price(S, K, T, r, q, 0.0, call=False)
    assert p == pytest.approx(K * math.exp(-r * T) - S, rel=1e-14)


def test_small_vol_converges_to_zero_vol_limit() -> None:
    for call in (True, False):
        for K in (90.0, 100.0, 110.0):
            lim = price(100, K, 1, 0.03, 0.01, 0.0, call=call)
            near = price(100, K, 1, 0.03, 0.01, 1e-9, call=call)
            # error of the limit is O(sigma) at the kink, exponentially small elsewhere
            assert abs(near - lim) <= 100 * 1e-9


def test_expiry_is_intrinsic() -> None:
    assert price(110, 100, 0, 0.05, 0.02, 0.3, call=True) == 10.0
    assert price(90, 100, 0, 0.05, 0.02, 0.3, call=False) == 10.0
    assert price(90, 100, 0, 0.05, 0.02, 0.3, call=True) == 0.0


def test_zero_spot() -> None:
    assert price(0, 100, 1, 0.05, 0.0, 0.2, call=True) == 0.0
    assert price(0, 100, 1, 0.05, 0.0, 0.2, call=False) == pytest.approx(100 * math.exp(-0.05))


def test_regime_codes() -> None:
    res = bsm_price(
        [100, 100, 0, 100], 100, [1, 0, 1, 1], 0.05, 0, [0.2, 0.2, 0.2, 0.0], is_call=True
    )
    assert list(res.regime) == [Regime.NORMAL, Regime.EXPIRY, Regime.ZERO_SPOT, Regime.ZERO_VOL]


@pytest.mark.parametrize(
    ("kwargs", "issue"),
    [
        ({"S": -1.0}, InputIssue.NEGATIVE_SPOT),
        ({"K": 0.0}, InputIssue.NONPOSITIVE_STRIKE),
        ({"T": -0.1}, InputIssue.NEGATIVE_TIME),
        ({"sigma": -0.2}, InputIssue.NEGATIVE_VOL),
        ({"r": math.nan}, InputIssue.NONFINITE),
    ],
)
def test_invalid_inputs_are_flagged_not_raised(kwargs: dict[str, float], issue: InputIssue) -> None:
    args = {"S": 100.0, "K": 100.0, "T": 1.0, "r": 0.05, "q": 0.0, "sigma": 0.2} | kwargs
    res = bsm_price(**args, is_call=True)
    assert res.status == PriceStatus.INVALID_INPUT
    assert res.regime == Regime.INVALID
    assert math.isnan(float(res.price))
    assert int(res.input_issues) & issue
    g = bsm_greeks(**args, is_call=True)
    assert g.delta_status == GreekStatus.INVALID_INPUT


@pytest.mark.parametrize(
    ("kwargs", "issue"),
    [
        ({"r": 1000.0}, InputIssue.CARRY_OUT_OF_RANGE),
        ({"K": 1e-310}, InputIssue.MONEYNESS_OUT_OF_RANGE),
        ({"T": 4.0, "sigma": 1e308}, InputIssue.TOTAL_VOL_OUT_OF_RANGE),  # audit case 3a
        (
            {"S": 1e308, "K": 1e308, "r": -1.0, "q": -1.0},
            InputIssue.SCALE_OUT_OF_RANGE,
        ),  # audit 3c
    ],
)
def test_out_of_domain_inputs_get_a_structured_status(
    kwargs: dict[str, float], issue: InputIssue
) -> None:
    """Valid but outside the numerical domain: OUT_OF_DOMAIN, never OK with NaN/inf (audit 3)."""
    args = {"S": 100.0, "K": 100.0, "T": 1.0, "r": 0.05, "q": 0.0, "sigma": 0.2} | kwargs
    res = bsm_price(**args, is_call=True)
    assert res.status == PriceStatus.OUT_OF_DOMAIN
    assert res.regime == Regime.OUT_OF_DOMAIN
    assert int(res.input_issues) & issue
    g = bsm_greeks(**args, is_call=True)
    for name in ("delta", "gamma", "vega", "theta", "rho"):
        assert getattr(g, f"{name}_status") == GreekStatus.OUT_OF_DOMAIN


def test_gamma_overflow_is_flagged_not_analytic() -> None:
    """Audit case 3b: gamma ~ 4e317 at sigma = 1e-320 exceeds float64; report OVERFLOW."""
    g = bsm_greeks(100, 100, 1, 0, 0, 1e-320, is_call=True)
    assert math.isinf(float(g.gamma))
    assert g.gamma_status == GreekStatus.OVERFLOW
    for name in ("delta", "vega", "theta", "rho"):
        assert math.isfinite(float(getattr(g, name)))


def test_no_non_finite_value_is_ever_reported_as_ok() -> None:
    rng = np.random.default_rng(0)
    n = 4000
    S = 10 ** rng.uniform(-300, 308, n)
    K = 10 ** rng.uniform(-300, 308, n)
    T = 10 ** rng.uniform(-320, 4, n)
    r, q = rng.uniform(-2, 2, n), rng.uniform(-2, 2, n)
    v = 10 ** rng.uniform(-320, 308, n)
    c = rng.random(n) < 0.5
    res = bsm_price(S, K, T, r, q, v, is_call=c)
    assert np.isfinite(res.price[res.status == PriceStatus.OK]).all()
    g = bsm_greeks(S, K, T, r, q, v, is_call=c)
    for name in ("delta", "gamma", "vega", "theta", "rho"):
        val, st = getattr(g, name), getattr(g, f"{name}_status")
        good = np.isin(st, (GreekStatus.ANALYTIC, GreekStatus.EXACT_LIMIT, GreekStatus.UNDERFLOW))
        assert np.isfinite(val[good]).all(), name


def test_invalid_element_does_not_contaminate_neighbours() -> None:
    res = bsm_price([100, -1, 100], 100, 1, 0.05, 0, 0.2, is_call=True)
    assert np.isfinite(res.price[[0, 2]]).all()
    assert math.isnan(res.price[1])


def test_deep_otm_underflow_is_flagged() -> None:
    res = bsm_price(100, 1e6, 0.01, 0, 0, 0.1, is_call=True)
    assert res.status == PriceStatus.UNDERFLOW


def test_tiny_premium_keeps_relative_precision() -> None:
    # Old pricer returned the initial guess for these; here we check the price itself.
    from amopt.validation.mpref import bsm_price_mp

    for K, v in ((260, 0.5), (300, 0.5), (200, 0.3), (400, 0.2)):
        got = price(100, K, 0.1, 0, 0, v, call=True)
        ref = float(bsm_price_mp(100, K, 0.1, 0, 0, v, True))
        assert got == pytest.approx(ref, rel=64 * EPS)


# ---- Greek conventions and degenerate points ------------------------------------------------


def test_greek_conventions_match_hull_style_values() -> None:
    g = bsm_greeks(100, 100, 1, 0.05, 0, 0.2, is_call=True)
    # theta = dV/dt (per year): negative for this long call
    assert float(g.theta) < 0
    # vega per 1.00 of vol, rho per 1.00 of rate
    assert float(g.vega) == pytest.approx(37.52403469169379, rel=1e-13)
    assert float(g.rho) == pytest.approx(53.232481545376345, rel=1e-13)


def test_expiry_kink_greeks_undefined() -> None:
    g = bsm_greeks(100, 100, 0, 0.05, 0, 0.2, is_call=True)
    for name in ("delta", "gamma", "theta"):
        assert getattr(g, f"{name}_status") == GreekStatus.UNDEFINED
        assert math.isnan(float(getattr(g, name)))
    assert g.vega_status == GreekStatus.EXACT_LIMIT
    assert float(g.vega) == 0.0
    assert g.rho_status == GreekStatus.EXACT_LIMIT
    assert float(g.rho) == 0.0


def test_expiry_away_from_kink_exact_values() -> None:
    g = bsm_greeks(110, 100, 0, 0.05, 0.02, 0.2, is_call=True)
    assert float(g.delta) == 1.0
    assert float(g.gamma) == 0.0
    assert float(g.theta) == pytest.approx(0.02 * 110 - 0.05 * 100)
    assert g.gamma_status == GreekStatus.EXACT_LIMIT


def test_expiry_kink_zero_vol_theta_is_one_sided_derivative() -> None:
    g = bsm_greeks(100, 100, 0, 0.05, 0.01, 0.0, is_call=True)
    assert float(g.theta) == pytest.approx(-100 * 0.04)
    assert g.theta_status == GreekStatus.EXACT_LIMIT


def test_zero_vol_near_kink_side_agrees_with_exact_arithmetic() -> None:
    """Audit finding 4. Near F = K with sigma = 0 and r != q there is no true kink for float
    inputs. Each Greek is either resolved, with a side that must agree with exact x computed in
    mpmath, or UNRESOLVED_KINK. It is never UNDEFINED and never a guessed exact limit."""
    import mpmath as mp

    S, T, r, q = 100.0, 1.0, 0.03, 0.01
    k0 = S * math.exp((r - q) * T)
    ks = [k0]
    for _ in range(12):
        ks.append(float(np.nextafter(ks[-1], np.inf)))
    k = k0
    for _ in range(12):
        k = float(np.nextafter(k, -np.inf))
        ks.append(k)
    g = bsm_greeks(S, np.array(ks), T, r, q, 0.0, is_call=True)
    assert not (g.delta_status == GreekStatus.UNDEFINED).any()
    with mp.workdps(50):
        for i, K in enumerate(ks):
            x_true = mp.log(mp.mpf(S) / mp.mpf(K)) + (mp.mpf(r) - mp.mpf(q)) * mp.mpf(T)
            st = g.delta_status[i]
            if st == GreekStatus.EXACT_LIMIT:
                expected = math.exp(-q * T) if x_true > 0 else 0.0
                assert float(g.delta[i]) == pytest.approx(expected, rel=1e-15)
                assert float(g.vega[i]) == 0.0  # not a kink, so the one-sided vega is 0
            else:
                assert st == GreekStatus.UNRESOLVED_KINK
                assert math.isnan(float(g.vega[i]))
                assert abs(x_true) < 1e-15


def test_one_ulp_above_strike_is_resolved_not_a_kink() -> None:
    """Audit finding 4, exact input: S = 100.00000000000001 > K = 100 with r = q = 0, so F > K
    exactly. Delta = 1 and vega = 0 are exact (the old code said 'undefined' and vega = 39.9)."""
    g = bsm_greeks(100.00000000000001, 100, 1, 0, 0, 0, is_call=True)
    assert float(g.delta) == 1.0
    assert g.delta_status == GreekStatus.EXACT_LIMIT
    assert float(g.vega) == 0.0
    assert g.vega_status == GreekStatus.EXACT_LIMIT
    assert float(g.rho) == pytest.approx(100.0)


def test_true_kink_is_undefined() -> None:
    g = bsm_greeks(100, 100, 1, 0.03, 0.03, 0.0, is_call=True)
    assert g.delta_status == GreekStatus.UNDEFINED
    assert g.gamma_status == GreekStatus.UNDEFINED
    assert g.rho_status == GreekStatus.UNDEFINED
    assert g.vega_status == GreekStatus.EXACT_LIMIT
    assert float(g.vega) > 0


def test_zero_vol_kink_theta_defined_when_r_equals_q() -> None:
    g = bsm_greeks(100, 100, 1, 0.03, 0.03, 0.0, is_call=True)
    assert g.theta_status == GreekStatus.EXACT_LIMIT
    assert float(g.theta) == 0.0
    assert g.delta_status == GreekStatus.UNDEFINED


def test_vega_one_sided_at_zero_vol_matches_small_vol() -> None:
    g0 = bsm_greeks(100, 100, 1, 0.02, 0.02, 0.0, is_call=True)
    g1 = bsm_greeks(100, 100, 1, 0.02, 0.02, 1e-8, is_call=True)
    assert float(g0.vega) == pytest.approx(float(g1.vega), rel=1e-7)


def test_zero_spot_greeks() -> None:
    g = bsm_greeks(0, 100, 1, 0.05, 0.01, 0.2, is_call=False)
    assert float(g.delta) == pytest.approx(-math.exp(-0.01))
    assert float(g.theta) == pytest.approx(0.05 * 100 * math.exp(-0.05))
    assert float(g.rho) == pytest.approx(-100 * math.exp(-0.05))


def test_underflowed_greek_is_flagged_not_called_zero() -> None:
    g = bsm_greeks(100, 1e5, 0.01, 0, 0, 0.1, is_call=True)
    assert g.gamma_status == GreekStatus.UNDERFLOW
    assert g.vega_status == GreekStatus.UNDERFLOW
