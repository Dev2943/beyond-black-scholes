"""Phase 1B unit tests: one test per status and per documented edge case."""

from __future__ import annotations

import math

import pytest

from amopt.pricing.bsm import bsm_price
from amopt.pricing.iv import IVMethod, IVStatus, implied_vol, implied_vol_array

METHODS = list(IVMethod)


def P(S: float, K: float, T: float, r: float, q: float, v: float, call: bool) -> float:
    return float(bsm_price(S, K, T, r, q, v, is_call=call).price)


@pytest.mark.parametrize("method", METHODS)
def test_atm_round_trip(method: IVMethod) -> None:
    res = implied_vol(
        P(100, 100, 1, 0.05, 0.02, 0.2, True), 100, 100, 1, 0.05, 0.02, is_call=True, method=method
    )
    assert res.status is IVStatus.SUCCESS
    assert res.iv == pytest.approx(0.2, rel=1e-13)
    assert res.bracket[0] <= res.iv <= res.bracket[1]
    assert res.vega > 0
    assert res.iterations > 0


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize(("K", "v"), [(260, 0.5), (300, 0.5), (200, 0.3)])
def test_phase0_small_premium_bug_cases_recovered(method: IVMethod, K: float, v: float) -> None:
    """Premiums 3e-9, 7e-12 and 2.4e-13: the old pricer returned its initial guess."""
    price = P(100, K, 0.1, 0.0, 0.0, v, True)
    assert price < 1e-8
    res = implied_vol(price, 100, K, 0.1, 0.0, 0.0, is_call=True, method=method)
    assert res.status is IVStatus.SUCCESS
    assert res.iv == pytest.approx(v, rel=1e-12)


def test_tiny_premium_is_not_automatically_unidentifiable() -> None:
    price = P(100, 600, 0.05, 0.0, 0.0, 0.3, True)
    assert 0 < price < 1e-100
    res = implied_vol(price, 100, 600, 0.05, 0.0, 0.0, is_call=True)
    assert res.status is IVStatus.SUCCESS
    assert res.iv == pytest.approx(0.3, rel=1e-12)


def test_deep_itm_time_value_lost_is_not_success() -> None:
    price = P(100, 10, 1, 0.05, 0.0, 0.2, True)  # time value ~1e-30, below rounding of 90
    res = implied_vol(price, 100, 10, 1, 0.05, 0.0, is_call=True)
    assert res.status in (IVStatus.BOUNDARY_SOLUTION, IVStatus.NOT_IDENTIFIABLE)


def test_deep_itm_with_resolvable_time_value_succeeds_via_parity() -> None:
    price = P(100, 70, 1, 0.05, 0.0, 0.3, True)
    res = implied_vol(price, 100, 70, 1, 0.05, 0.0, is_call=True)
    assert res.status is IVStatus.SUCCESS
    assert res.diagnostics["used_parity"] == 1.0
    assert abs(res.iv - 0.3) <= res.sigma_rel_uncertainty * 0.3


def test_below_lower_bound() -> None:
    res = implied_vol(0.5, 100, 100, 1, 0.05, 0, is_call=True)  # forward intrinsic is 4.88
    assert res.status is IVStatus.PRICE_OUT_OF_BOUNDS
    assert math.isnan(res.iv)


def test_above_upper_bound() -> None:
    res = implied_vol(101.0, 100, 100, 1, 0.05, 0, is_call=True)
    assert res.status is IVStatus.PRICE_OUT_OF_BOUNDS


def test_exactly_at_lower_bound_is_boundary_zero_vol() -> None:
    lb = 100 - 100 * math.exp(-0.05)
    res = implied_vol(lb, 100, 100, 1, 0.05, 0, is_call=True)
    assert res.status is IVStatus.BOUNDARY_SOLUTION
    assert res.iv == 0.0
    assert res.precision_interval[0] == 0.0


def test_at_upper_bound_is_boundary_infinite_vol() -> None:
    res = implied_vol(100.0 * (1 - 1e-17), 100, 100, 1, 0.05, 0, is_call=True)
    assert res.status is IVStatus.BOUNDARY_SOLUTION
    assert math.isinf(res.iv)


def test_high_vol_near_saturation_not_identifiable() -> None:
    price = P(100, 100, 10, 0.0, 0.0, 6.0, True)  # within ~1e-13 of the upper bound
    res = implied_vol(price, 100, 100, 10, 0.0, 0.0, is_call=True, sigma_max=20.0)
    assert res.status in (IVStatus.NOT_IDENTIFIABLE, IVStatus.BOUNDARY_SOLUTION)


def test_high_vol_recovered_when_identifiable() -> None:
    price = P(100, 100, 1, 0.0, 0.0, 3.0, True)
    res = implied_vol(price, 100, 100, 1, 0.0, 0.0, is_call=True)
    assert res.status is IVStatus.SUCCESS
    assert res.iv == pytest.approx(3.0, rel=1e-10)


def test_bracket_exhausted_above_sigma_max() -> None:
    price = P(100, 100, 1, 0.0, 0.0, 3.0, True)
    res = implied_vol(price, 100, 100, 1, 0.0, 0.0, is_call=True, sigma_max=2.0)
    assert res.status is IVStatus.BRACKET_EXHAUSTED


def test_non_convergence_is_reported() -> None:
    price = P(100, 120, 0.5, 0.01, 0.0, 0.25, True)
    res = implied_vol(price, 100, 120, 0.5, 0.01, 0.0, is_call=True, method="bisection", max_iter=5)
    assert res.status is IVStatus.NON_CONVERGENCE
    assert math.isnan(res.iv)
    assert res.root > 0  # the partial answer is kept for inspection


@pytest.mark.parametrize(
    "args",
    [
        (math.nan, 100, 100, 1, 0.05, 0),
        (5.0, -100, 100, 1, 0.05, 0),
        (5.0, 100, 0, 1, 0.05, 0),
        (5.0, 100, 100, -1, 0.05, 0),
    ],
)
def test_invalid_input(args: tuple[float, ...]) -> None:
    assert implied_vol(*args, is_call=True).status is IVStatus.INVALID_INPUT


def test_expiry_not_identifiable() -> None:
    assert implied_vol(5.0, 105, 100, 0, 0.0, 0, is_call=True).status is IVStatus.NOT_IDENTIFIABLE


def test_near_expiry_short_dated() -> None:
    price = P(100, 101, 1 / 365 / 24, 0.05, 0.0, 0.4, True)  # one hour
    res = implied_vol(price, 100, 101, 1 / 365 / 24, 0.05, 0.0, is_call=True)
    assert res.status is IVStatus.SUCCESS
    assert res.iv == pytest.approx(0.4, rel=1e-10)


def test_negative_rates_and_yields() -> None:
    price = P(100, 95, 2, -0.01, -0.005, 0.15, False)
    res = implied_vol(price, 100, 95, 2, -0.01, -0.005, is_call=False)
    assert res.status is IVStatus.SUCCESS
    assert res.iv == pytest.approx(0.15, rel=1e-12)


def test_bid_ask_interval_contains_point_and_is_ordered() -> None:
    mid = P(100, 105, 0.5, 0.03, 0.01, 0.25, True)
    res = implied_vol(
        mid, 100, 105, 0.5, 0.03, 0.01, is_call=True, price_lower=mid - 0.05, price_upper=mid + 0.05
    )
    assert res.status is IVStatus.SUCCESS
    assert res.interval is not None
    assert res.interval[0] < res.iv < res.interval[1]


def test_bid_at_zero_gives_open_lower_end() -> None:
    mid = P(100, 130, 0.1, 0.05, 0.0, 0.3, True)
    res = implied_vol(
        mid, 100, 130, 0.1, 0.05, 0.0, is_call=True, price_lower=0.0, price_upper=2 * mid
    )
    assert res.interval is not None
    assert res.interval[0] == 0.0
    assert math.isfinite(res.interval[1])


def test_band_spanning_both_bounds_is_not_identifiable() -> None:
    mid = P(100, 130, 0.1, 0.05, 0.0, 0.3, True)
    res = implied_vol(
        mid, 100, 130, 0.1, 0.05, 0.0, is_call=True, price_lower=0.0, price_upper=100.0
    )
    assert res.status is IVStatus.NOT_IDENTIFIABLE
    assert "economically" in res.reason


def test_band_inconsistent_with_price_is_invalid() -> None:
    res = implied_vol(5.0, 100, 100, 1, 0, 0, is_call=True, price_lower=6.0)
    assert res.status is IVStatus.INVALID_INPUT


def test_array_wrapper_broadcasts() -> None:
    prices = [P(100, K, 1, 0.02, 0.0, 0.2, True) for K in (80, 100, 120)]
    out = implied_vol_array(prices, 100, [80, 100, 120], 1, 0.02, 0.0, is_call=True)
    assert [r.status for r in out] == [IVStatus.SUCCESS] * 3
    assert all(abs(r.iv - 0.2) < 1e-12 for r in out)


@pytest.mark.parametrize(("K", "call"), [(80, True), (80, False), (130, True), (130, False)])
def test_residual_matches_public_pricer(K: float, call: bool) -> None:
    price = P(100, K, 0.7, 0.03, 0.01, 0.27, call)
    res = implied_vol(price, 100, K, 0.7, 0.03, 0.01, is_call=call)
    assert res.status is IVStatus.SUCCESS
    public = P(100, K, 0.7, 0.03, 0.01, res.iv, call)
    assert abs((public - price) - res.residual) <= 8 * 2.2e-16 * (100 + K)


# ---- audit finding 2: deterministic prices (T = 0, S = 0) --------------------------------

from amopt.pricing.iv import BoundKind  # noqa: E402


@pytest.mark.parametrize(
    ("args", "call"),
    [
        ((-1.0, 100, 100, 0, 0.05, 0), True),  # audit: below the intrinsic value 0
        ((1.0, 100, 100, 0, 0.05, 0), True),  # audit: above the intrinsic value 0
        ((999.0, 0, 100, 1, 0.05, 0), True),  # audit: zero spot call is worth 0
        ((4.0, 105, 100, 0, 0.05, 0), True),  # expired ITM call worth 5
        ((6.0, 95, 100, 0, 0.05, 0), False),  # expired ITM put worth 5
        ((90.0, 0, 100, 1, 0.05, 0), False),  # zero spot put worth 95.12
    ],
)
def test_deterministic_price_mismatch_is_out_of_bounds(args: tuple[float, ...], call: bool) -> None:
    res = implied_vol(*args, is_call=call)
    assert res.status is IVStatus.PRICE_OUT_OF_BOUNDS
    assert math.isfinite(res.deterministic_price)


@pytest.mark.parametrize(
    ("args", "call", "det"),
    [
        ((0.0, 100, 100, 0, 0.05, 0), True, 0.0),
        ((5.0, 105, 100, 0, 0.05, 0), True, 5.0),
        ((5.0, 95, 100, 0, 0.05, 0), False, 5.0),
        ((0.0, 90, 100, 0, 0.05, 0), True, 0.0),
        ((0.0, 0, 100, 1, 0.05, 0), True, 0.0),
        ((100 * math.exp(-0.05), 0, 100, 1, 0.05, 0), False, 100 * math.exp(-0.05)),
    ],
)
def test_deterministic_price_match_is_not_identifiable(
    args: tuple[float, ...], call: bool, det: float
) -> None:
    res = implied_vol(*args, is_call=call)
    assert res.status is IVStatus.NOT_IDENTIFIABLE
    assert res.deterministic_price == pytest.approx(det)
    assert res.precision_interval == (0.0, math.inf)
    assert res.precision_interval_kinds == (BoundKind.ZERO, BoundKind.INFINITY)
    assert res.numerically_identifiable is False
    assert math.isnan(res.iv)


def test_deterministic_with_band() -> None:
    # band contains the deterministic value; the point price matches it
    res = implied_vol(5.0, 105, 100, 0, 0.05, 0, is_call=True, price_lower=4.9, price_upper=5.1)
    assert res.status is IVStatus.NOT_IDENTIFIABLE
    assert res.interval_kinds == (BoundKind.ZERO, BoundKind.INFINITY)
    assert res.economically_identifiable is False
    # point price inconsistent: rejected whatever the band says
    res = implied_vol(5.05, 105, 100, 0, 0.05, 0, is_call=True, price_lower=4.9, price_upper=5.1)
    assert res.status is IVStatus.PRICE_OUT_OF_BOUNDS


def test_deterministic_tolerance_is_one_rounding_not_more() -> None:
    det = 105.0 - 100.0
    assert implied_vol(det, 105, 100, 0, 0, 0, is_call=True).status is IVStatus.NOT_IDENTIFIABLE
    off = det + 1e-9
    assert implied_vol(off, 105, 100, 0, 0, 0, is_call=True).status is IVStatus.PRICE_OUT_OF_BOUNDS


# ---- audit finding 5: search limits are not mathematical boundaries -----------------------


def test_search_cap_is_not_infinite_volatility() -> None:
    price = P(100, 100, 1, 0.0, 0.0, 3.0, True)
    res = implied_vol(price, 100, 100, 1, 0.0, 0.0, is_call=True, sigma_max=2.0)
    assert res.status is IVStatus.BRACKET_EXHAUSTED
    assert "sigma_max" in res.reason
    assert res.converged is False
    assert math.isnan(res.iv)


def test_band_edge_beyond_cap_is_reported_as_cap() -> None:
    mid = P(100, 100, 1, 0.0, 0.0, 0.5, True)
    hi = P(100, 100, 1, 0.0, 0.0, 3.0, True)
    res = implied_vol(mid, 100, 100, 1, 0.0, 0.0, is_call=True, price_upper=hi, sigma_max=2.0)
    assert res.status is IVStatus.SUCCESS
    assert res.interval is not None
    assert res.interval_kinds is not None
    assert res.interval[1] == 2.0  # the cap itself, never inf
    assert res.interval_kinds[1] is BoundKind.SEARCH_CAP
    assert res.economically_identifiable is None  # only partly bounded


def test_band_reaching_true_upper_bound_is_infinity() -> None:
    mid = P(100, 100, 1, 0.0, 0.0, 0.5, True)
    res = implied_vol(mid, 100, 100, 1, 0.0, 0.0, is_call=True, price_upper=100.0)
    assert res.interval is not None
    assert res.interval_kinds is not None
    assert math.isinf(res.interval[1])
    assert res.interval_kinds[1] is BoundKind.INFINITY


def test_upper_boundary_precision_edge_beyond_cap() -> None:
    price = P(100, 100, 10, 0.0, 0.0, 6.0, True)  # equals S to float precision
    res = implied_vol(price, 100, 100, 10, 0.0, 0.0, is_call=True, sigma_max=2.0)
    assert res.status is IVStatus.BOUNDARY_SOLUTION
    assert math.isinf(res.iv)
    assert res.precision_interval_kinds is not None
    lo_kind = res.precision_interval_kinds[0]
    assert lo_kind in (BoundKind.SEARCH_CAP, BoundKind.FINITE)
    if lo_kind is BoundKind.SEARCH_CAP:
        assert res.precision_interval[0] == 2.0


def test_four_questions_are_reported_separately() -> None:
    mid = P(100, 105, 0.5, 0.03, 0.01, 0.25, True)
    ok = implied_vol(
        mid, 100, 105, 0.5, 0.03, 0.01, is_call=True, price_lower=mid - 0.05, price_upper=mid + 0.05
    )
    assert (ok.converged, ok.numerically_identifiable, ok.economically_identifiable) == (
        True,
        True,
        True,
    )
    assert ok.interval_kinds == (BoundKind.FINITE, BoundKind.FINITE)
    deep = P(100, 10, 1, 0.05, 0.0, 0.2, True)
    lost = implied_vol(deep, 100, 10, 1, 0.05, 0.0, is_call=True)
    assert lost.numerically_identifiable is False
    wide = implied_vol(
        mid, 100, 105, 0.5, 0.03, 0.01, is_call=True, price_lower=0.0, price_upper=100.0
    )
    assert wide.converged is True
    assert wide.numerically_identifiable is True
    assert wide.economically_identifiable is False
    assert wide.status is IVStatus.NOT_IDENTIFIABLE


def test_out_of_domain_status() -> None:
    assert implied_vol(5.0, 100, 100, 1, 1000.0, 0, is_call=True).status is IVStatus.OUT_OF_DOMAIN
    assert (
        implied_vol(5.0, 100, 100, 1e300, 0.0, 0.0, is_call=True, sigma_max=10.0).status
        is IVStatus.OUT_OF_DOMAIN
    )
