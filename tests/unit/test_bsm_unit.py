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
        ({"r": 1000.0}, InputIssue.CARRY_OUT_OF_RANGE),
        ({"K": 1e-310}, InputIssue.MONEYNESS_OUT_OF_RANGE),
    ],
)
def test_invalid_inputs_are_flagged_not_raised(kwargs: dict[str, float], issue: InputIssue) -> None:
    args = {"S": 100.0, "K": 100.0, "T": 1.0, "r": 0.05, "q": 0.0, "sigma": 0.2} | kwargs
    res = bsm_price(**args, is_call=True)
    assert res.status == PriceStatus.INVALID_INPUT
    assert math.isnan(float(res.price))
    assert int(res.input_issues) & issue
    g = bsm_greeks(**args, is_call=True)
    assert g.delta_status == GreekStatus.INVALID_INPUT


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


def test_zero_vol_forward_kink_r_ne_q() -> None:
    """At F = K with sigma = 0 and r != q, delta/gamma/rho/theta are undefined; vega is the
    one-sided derivative. Search a few ulps around K = S e^{(r-q)T} for a K with x == 0."""
    S, T, r, q = 100.0, 1.0, 0.03, 0.01
    k0 = S * math.exp((r - q) * T)
    ks = [k0]
    for _ in range(8):
        ks.append(float(np.nextafter(ks[-1], np.inf)))
    ks += [float(np.nextafter(k0, -np.inf))]
    g = bsm_greeks(S, np.array(ks), T, r, q, 0.0, is_call=True)
    hits = g.delta_status == GreekStatus.UNDEFINED
    assert hits.any()
    assert (g.theta_status[hits] == GreekStatus.UNDEFINED).all()
    assert (g.rho_status[hits] == GreekStatus.UNDEFINED).all()
    assert (g.vega[hits] > 0).all()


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
