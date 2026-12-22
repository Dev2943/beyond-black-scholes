"""Metrics and inference: closed-form checks and fast statistical sanity (Phase 2V-C/D).
The size/power simulations live in scripts/phase2v/inference_study.py (predefined config)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from amopt.pricing.bsm import bsm_price
from amopt.validation import inference as inf
from amopt.validation import metrics as mt

pytestmark = pytest.mark.unit


# ------------------------------------------------------------------ metrics
def test_point_and_pricing_errors() -> None:
    m = mt.point_metrics([1.0, 2.0, 4.0], [1.0, 1.0, 1.0])
    assert m == {"mae": 4 / 3, "rmse": math.sqrt(10 / 3), "median_ae": 1.0, "bias": 4 / 3}
    e = mt.pricing_errors([1.1], [1.0], bid=[0.9], ask=[1.1])
    assert e["spread_normalised"][0] == pytest.approx(1.0)
    assert mt.pricing_errors([0.06], [0.01])["relative"][0] == pytest.approx(0.05 / 0.05)


def test_bid_ask_metrics() -> None:
    r = mt.bid_ask_metrics([1.0, 1.3, 0.7], [0.9, 0.9, 0.9], [1.1, 1.1, 1.1])
    assert r["inside_share"] == pytest.approx(1 / 3)
    assert r["mean_outside_dollar"] == pytest.approx((0.2 + 0.2) / 3)
    with pytest.raises(ValueError, match="crossed"):
        mt.bid_ask_metrics([1.0], [1.2], [1.1])


def test_crps_sample_matches_gaussian_closed_form() -> None:
    rng = np.random.default_rng(1)
    y = np.array([0.3, -1.2, 2.0])
    X = rng.standard_normal((3, 200_000))
    exact = mt.crps_gaussian(np.zeros(3), np.ones(3), y)
    np.testing.assert_allclose(mt.crps_sample(X, y, fair=True), exact, atol=4e-3)
    # CRPS at y = mu of N(0,1): (sqrt(2) - 1)/sqrt(pi)
    assert mt.crps_gaussian(0.0, 1.0, 0.0) == pytest.approx((math.sqrt(2) - 1) / math.sqrt(math.pi))


def test_crps_sample_small_exact() -> None:
    # two-point sample {0, 1}, y = 0: E|X-y| = 0.5, E|X-X'| = 0.5 (non-fair) -> 0.25
    assert mt.crps_sample([[0.0, 1.0]], [0.0])[0] == pytest.approx(0.25)
    assert mt.crps_sample([[0.0, 1.0]], [0.0], fair=True)[0] == pytest.approx(0.0)


def test_pinball_is_minimised_by_the_quantile() -> None:
    rng = np.random.default_rng(2)
    y = rng.standard_normal(20_000)
    grid = np.linspace(-2, 2, 81)
    for tau in (0.1, 0.5, 0.9):
        losses = [mt.pinball_loss(np.full_like(y, g), y, tau) for g in grid]
        best = grid[int(np.argmin(losses))]
        assert abs(best - np.quantile(y, tau)) < 0.06


def test_coverage_and_interval_score() -> None:
    c = mt.coverage([0, 0, 0], [1, 1, 1], [0.5, 2.0, -1.0])
    assert c == {"coverage": 1 / 3, "mean_width": 1.0, "below": 1 / 3, "above": 1 / 3}
    assert mt.interval_score([0.0], [1.0], [2.0], alpha=0.1) == pytest.approx(1.0 + 20.0)


def test_iv_errors_only_where_identifiable() -> None:
    S, K, T = 100.0, np.array([100.0, 100.0, 300.0]), 0.5
    true = np.asarray(bsm_price(S, K, T, 0.03, 0.0, 0.2, is_call=True).price)
    pred = np.asarray(bsm_price(S, K, T, 0.03, 0.0, 0.22, is_call=True).price)
    pred[2], true[2] = 0.0, 0.0  # far OTM, zero price: not identifiable
    r = mt.iv_errors(pred, true, S, K, T, 0.03, 0.0, True)
    assert r["identifiable_share"] == pytest.approx(2 / 3)
    assert r["iv_mae"] == pytest.approx(0.02, abs=1e-8)


def test_combine_refuses_mixed_tracks_and_provenance() -> None:
    def r(track: mt.EvaluationTrack, prov: mt.PriceProvenance, ex: str) -> mt.MetricResult:
        return mt.MetricResult(
            track, prov, ex, "price", mt.ErrorSummary.from_errors(np.ones(10)), 10
        )

    T, P = mt.EvaluationTrack, mt.PriceProvenance
    with pytest.raises(ValueError, match="tracks"):
        mt.combine(
            [
                r(T.CALIBRATION_FIT, P.SYNTHETIC, "european"),
                r(T.FUTURE_FORECAST, P.SYNTHETIC, "european"),
            ]
        )
    with pytest.raises(ValueError, match="provenances"):
        mt.combine(
            [
                r(T.FUTURE_FORECAST, P.OBSERVED_MARKET, "american"),
                r(T.FUTURE_FORECAST, P.SYNTHETIC_COUNTERFACTUAL, "european"),
            ]
        )
    ok = mt.combine(
        [
            r(T.FUTURE_FORECAST, P.SYNTHETIC, "european"),
            r(T.FUTURE_FORECAST, P.SYNTHETIC, "american"),
        ]
    )
    assert ok.exercise == "mixed"
    assert ok.n == 20


# ------------------------------------------- review 2, finding 3: exact pooling
T_, P_ = mt.EvaluationTrack.FUTURE_FORECAST, mt.PriceProvenance.SYNTHETIC


def _group(errors: list[float], keep: bool = True, quantity: str = "price",
           n_total: int | None = None) -> mt.MetricResult:  # fmt: skip
    summ = mt.ErrorSummary.from_errors(errors, keep=keep)
    return mt.MetricResult(T_, P_, "european", quantity, summ,
                           len(errors) if n_total is None else n_total)  # fmt: skip


def test_reviewer_reproduction_pooled_rmse() -> None:
    """Groups {0} and {10}: the Phase 2V combine gave RMSE 5; the pooled RMSE is sqrt(50)."""
    pooled = mt.combine([_group([0.0]), _group([10.0])])
    assert pooled.values["rmse"] == 7.0710678118654755
    assert pooled.values["mae"] == 5.0


def test_pooling_equals_recomputation_from_observations() -> None:
    rng = np.random.default_rng(6)
    parts = [rng.standard_normal(n) * s for n, s in ((3, 1.0), (50, 4.0), (7, 0.1))]
    pooled = mt.combine([_group(list(x)) for x in parts]).values
    direct = mt.point_metrics(np.concatenate(parts), np.zeros(60))
    for k in ("mae", "rmse", "bias", "median_ae"):
        assert pooled[k] == pytest.approx(direct[k], rel=1e-12)


def test_median_is_not_pooled_from_summaries() -> None:
    pooled = mt.combine([_group([1.0, 2.0], keep=False), _group([10.0])])
    assert "median_ae" not in pooled.values
    with pytest.raises(ValueError, match="median"):
        mt.combine([_group([1.0, 2.0], keep=False), _group([10.0])], require=["median_ae"])


def test_iv_pools_on_identifiable_counts() -> None:
    """Group A: 1 identifiable error (0.03) out of 3 attempts; group B: 2 errors (0.0) out of 2.
    The pooled IV MAE is 0.03 / 3 identifiable, not weighted by attempts."""
    a = _group([0.03], quantity="iv", n_total=3)
    b = _group([0.0, 0.0], quantity="iv", n_total=2)
    pooled = mt.combine([a, b])
    assert pooled.n == 3
    assert pooled.values["mae"] == pytest.approx(0.01)
    assert pooled.values["identifiable_share"] == pytest.approx(3 / 5)
    with pytest.raises(ValueError, match="quantities"):
        mt.combine([a, _group([1.0])])


def test_american_iv_is_not_a_european_inversion() -> None:
    with pytest.raises(ValueError, match="American"):
        mt.iv_summary([10.0], [10.0], 100.0, 100.0, 1.0, 0.03, 0.0, True, exercise="american")


def test_missing_predictions_cannot_improve_accuracy() -> None:
    y = np.array([1.0, 2.0, 3.0, 100.0])
    good = np.array([1.0, 2.0, 3.0, 90.0])  # attempts the hard case, error 10
    shy = np.array([1.0, 2.0, 3.0, np.nan])  # abstains on it
    with pytest.raises(ValueError, match="missing"):
        mt.point_metrics(shy, y)
    with pytest.raises(ValueError, match="coverage"):
        mt.paired_errors(y, {"good": good, "shy": shy})
    errs, cov, common = mt.paired_errors(y, {"good": good, "shy": shy}, missing="intersect")
    assert common.tolist() == [True, True, True, False]
    assert cov == {"good": 1.0, "shy": 0.75}
    assert np.array_equal(errs["good"], errs["shy"])  # same rows for both


# ------------------------------------------------------------------ inference
def test_date_level_aggregation_invariances() -> None:
    dates = np.array([1, 1, 1, 2, 2])
    loss = np.array([1.0, 2.0, 3.0, 10.0, 20.0])
    d, x = inf.date_level(dates, loss)
    assert list(d) == [1, 2]
    np.testing.assert_allclose(x, [2.0, 15.0])
    perm = np.array([4, 0, 3, 2, 1])
    np.testing.assert_allclose(inf.date_level(dates[perm], loss[perm])[1], x)
    # chain size does not matter: duplicate every contract of date 1
    d2 = np.concatenate([dates, [1, 1, 1]])
    l2 = np.concatenate([loss, [1.0, 2.0, 3.0]])
    np.testing.assert_allclose(inf.date_level(d2, l2)[1], x)
    # two underlyings: equal weight per chain, then across underlyings
    u = np.array(["A", "A", "B", "A", "B"])
    np.testing.assert_allclose(inf.date_level(dates, loss, u)[1], [(1.5 + 3.0) / 2, 15.0])


def test_newey_west_known_values() -> None:
    x = np.array([1.0, -1.0, 1.0, -1.0])
    assert inf.newey_west_lrv(x, 0) == pytest.approx(1.0)
    # lag 1: 1 + 2 * (1/2) * (-3/4) = 0.25
    assert inf.newey_west_lrv(x, 1) == pytest.approx(0.25)
    with pytest.raises(ValueError, match="lag"):
        inf.newey_west_lrv(x, 4)


def test_dm_requires_lag_at_least_h_minus_1() -> None:
    with pytest.raises(ValueError, match="h - 1"):
        inf.dm_test(np.random.default_rng(0).standard_normal(100), horizon=5, lag=2)
    assert inf.default_lag(100, 20) == 19


def test_dm_default_policy_is_the_confirmed_one() -> None:
    """Phase 2V-D / review 2: truncated kernel at lag h - 1 for every h; block max(3h, 5)."""
    x = np.random.default_rng(5).standard_normal(500)
    r = inf.dm_test(x, horizon=5)
    assert (r.kernel, r.lag) == ("rectangular", 4)
    assert inf.dm_test(x, horizon=1).lag == 0  # h - 1 (review 2: the automatic lag oversized)
    assert inf.dm_test(x, horizon=5, kernel="bartlett").lag == inf.default_lag(500, 5)
    assert (inf.default_block(1), inf.default_block(5), inf.default_block(20)) == (5, 15, 60)


def test_rectangular_kernel_and_fallback() -> None:
    x = np.array([1.0, -1.0, 1.0, -1.0])
    assert inf.newey_west_lrv(x, 1, "rectangular") == pytest.approx(1.0 - 1.5)  # negative
    r = inf.dm_test(np.tile(x, 10) + 0.1, horizon=2, lag=1)
    assert r.fallback  # rectangular not positive -> Bartlett used
    assert r.lrv > 0


def test_dm_detects_a_large_effect_and_not_none() -> None:
    rng = np.random.default_rng(3)
    d = rng.standard_normal(500)
    assert inf.dm_test(d - 0.5, alternative="less").p_value < 1e-6
    assert inf.dm_test(d - d.mean()).p_value > 0.99


def test_holm_reference_example() -> None:
    rej, adj = inf.holm([0.01, 0.04, 0.03, 0.005], alpha=0.05)
    assert adj == pytest.approx([0.03, 0.06, 0.06, 0.02])
    assert rej == [True, False, False, True]


def test_mde_and_required_dates_are_inverse() -> None:
    m = inf.mde(lrv=4.0, n=400, alpha=0.05, power=0.8)
    assert m == pytest.approx((1.959963985 + 0.841621234) * 0.1, rel=1e-8)
    assert inf.required_dates(m, 4.0) in (400, 401)
    assert inf.mde(4.0, 400, family=3) > m  # multiple testing raises the bar


def test_bootstrap_is_deterministic_and_resamples_whole_dates() -> None:
    rng = np.random.default_rng(4)
    dates = np.repeat(np.arange(100), rng.integers(1, 30, size=100))
    vals = rng.standard_normal(dates.size)
    a = inf.bootstrap_panel_mean(dates, vals, block=5, reps=300, seed=9)
    b = inf.bootstrap_panel_mean(dates, vals, block=5, reps=300, seed=9)
    assert a == b
    assert a["n_dates"] == 100.0
    idx = inf.moving_blocks(10, 3, np.random.default_rng(0))
    assert idx.size == 10
    assert all((idx[i + 1] - idx[i]) % 10 == 1 for i in (0, 1, 3, 4, 6, 7))  # blocks are runs
