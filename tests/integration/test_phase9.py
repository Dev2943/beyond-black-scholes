"""Phase 9: learners, point-in-time features, ML methods, constraints and leakage controls
(SYNTHETIC markets only)."""

from __future__ import annotations

import math
from typing import Any, ClassVar

import numpy as np
import pytest

from amopt.forecasting import arch_ml
from amopt.forecasting.arch_ml import ML_METHODS, make_ml_methods
from amopt.forecasting.engine import History
from amopt.forecasting.features import FEATURES, feature_names, origin_features, target_universe
from amopt.forecasting.learners import GBDT, LocScale, Preprocessor, ridge_fit
from amopt.forecasting.methods import GENUINE, NUMERICAL, Draws
from amopt.validation import forecast_eval as fe
from amopt.validation.ml_audit import ml_audit
from amopt.validation.synthetic_market import generate

H = 5
T0 = 140


# ---------------------------------------------------------------------- learners
def _nonlinear(n: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 6))
    y = np.sin(2 * X[:, 0]) + X[:, 1] ** 2 + 0.3 * rng.normal(size=n)
    return X, y


def test_gbdt_learns_a_nonlinear_function_deterministically_and_stops_early() -> None:
    X, y = _nonlinear(6000, 0)
    Xt, yt = _nonlinear(2000, 1)
    g = GBDT(seed=3).fit(X[:4500], y[:4500], X[4500:], y[4500:])
    b0, b = ridge_fit(X, y, 1e-3)
    assert np.mean((g.predict(Xt) - yt) ** 2) < 0.5 * np.mean((b0 + Xt @ b - yt) ** 2)
    g2 = GBDT(seed=3).fit(X[:4500], y[:4500], X[4500:], y[4500:])
    assert np.array_equal(g.predict(Xt), g2.predict(Xt))
    assert len(g.trees) == g.best_iter <= g.n_trees
    noise = GBDT(seed=3).fit(X[:4500], np.random.default_rng(9).normal(size=4500), X[4500:],
                             np.random.default_rng(10).normal(size=1500))  # fmt: skip
    assert len(noise.trees) < 40  # no signal: early stopping keeps few trees


def test_preprocessing_is_fitted_on_training_rows_only() -> None:
    rng = np.random.default_rng(0)
    X = rng.normal(size=(500, 3))
    X[rng.random(X.shape) < 0.1] = np.nan
    pp = Preprocessor().fit(X[:400])
    state = (pp.med.copy(), pp.lo.copy(), pp.hi.copy(), pp.mu.copy(), pp.sd.copy())
    Z = pp.transform(X[400:] * 1000.0)  # wildly different later rows change nothing fitted
    assert all(np.array_equal(a, b) for a, b in zip(state, (pp.med, pp.lo, pp.hi, pp.mu, pp.sd),
                                                    strict=True))  # fmt: skip
    assert Z.shape[1] == 3 + pp.indicators.size
    assert np.all(np.isfinite(Z))
    assert np.max(np.abs(Z[:, :3])) <= np.max(np.abs((pp.hi - pp.mu) / pp.sd)) + 1e-9  # winsorized


def test_location_scale_forecasts_are_calibrated_on_held_out_rows() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(size=(8000, 1))
    y = 2 * x[:, 0] + np.exp(0.5 * x[:, 0]) * rng.normal(size=8000)
    b0, b = ridge_fit(x[:4000], y[:4000], 1e-6)
    ls = LocScale().fit(x[4000:6000], y[4000:6000] - (b0 + x[4000:6000] @ b))
    D = ls.sample(b0 + x[6000:] @ b, x[6000:], 400, np.random.default_rng(2))
    lo, hi = np.quantile(D, 0.1, axis=1), np.quantile(D, 0.9, axis=1)
    inside = (y[6000:] > lo) & (y[6000:] < hi)
    assert abs(inside.mean() - 0.8) < 0.03
    # the scale model matters: coverage holds in both halves of x
    assert abs(inside[x[6000:, 0] > 0].mean() - 0.8) < 0.05
    assert abs(inside[x[6000:, 0] <= 0].mean() - 0.8) < 0.05


# ---------------------------------------------------------------------- features
def test_every_feature_has_a_derived_source_and_an_availability_policy() -> None:
    for f in FEATURES:
        assert f.availability
        assert f.source in ("derived", "vendor_trade_count")
        assert f.source != "vendor" or f.optional  # never vendor IV or Greeks (L9)
    assert "log_volume" not in feature_names(False)  # synthetic markets: none fabricated
    assert "log_open_interest" not in feature_names(False)


@pytest.fixture(scope="module")
def market() -> tuple[Any, Any, Any]:
    mk, tables = generate("sticky_strike", n_days=170, holdout=20, seed=5)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    return mk, tables, obs


def test_features_at_an_origin_ignore_the_future(market: Any) -> None:
    mk, tables, obs = market
    o = obs[T0]
    h = History(mk, T0)
    idx = target_universe(h, o, T0, H)
    assert idx == fe.universe(mk, obs, T0, H)  # the evaluator's target rule, exactly
    F = origin_features(h, lambda d: obs[d], T0, H, idx)
    tr = mk.truncated(T0)
    o2 = fe.observe_all(tr, tables, T0)
    F2 = origin_features(History(tr, T0), lambda d: o2[d], T0, H, idx)
    assert np.array_equal(F, F2, equal_nan=True)
    assert np.isfinite(F).mean() > 0.9


# ------------------------------------------------------------------ ML methods
@pytest.fixture(scope="module")
def fitted(market: Any) -> Any:
    mk, _tables, obs = market
    mp = pytest.MonkeyPatch()
    mp.setattr(arch_ml, "STATE_MIN_ROWS", 30)  # a short test market; registered value 120
    out = fe._fit_all(mk, obs, ("frozen_iv", *ML_METHODS), T0 - H - 21, H)
    mp.undo()
    return out


def test_every_ml_method_fits_and_forecasts_genuinely(market: Any, fitted: Any) -> None:
    mk, tables, obs = market
    f, failed, diag, _ = fitted
    assert failed == {}
    _meta, P, fails, st = fe._forecast_origin(mk, obs, tables, f, T0, H, 60, 1,
                                              ("frozen_iv", *ML_METHODS))  # fmt: skip
    for m in ML_METHODS:
        assert set(np.asarray(st[m]).tolist()) == {GENUINE}, m
        assert np.all(np.isfinite(P[m])), m
    for m in ("ml_direct_ridge", "ml_direct_gbdt", "ml_direct_gbdt_c", "ml_ens"):
        assert fails[f"{m}:price_draws"] == P[m].size
    # unconstrained direct draws are never clipped; the constrained variant is projected
    assert (
        fails["ml_direct_gbdt_c:bound_violation_draws"]
        == fails["ml_direct_gbdt:bound_violation_draws"]
    )
    assert np.all(P["ml_direct_gbdt_c"] >= 0)
    if fails["ml_direct_gbdt:bound_violation_draws"]:
        assert np.any(P["ml_direct_gbdt"] < 0) or np.any(
            P["ml_direct_gbdt"] > P["ml_direct_gbdt_c"]
        )
    assert abs(sum(f["ml_ens"].ens["weights"].values()) - 1.0) < 1e-9
    assert diag["ml_direct_ridge"]["importance"]  # interpretability is recorded
    assert diag["ml_direct_gbdt"]["training_last_target_day"] <= T0 - H - 21


def test_the_evaluator_scores_direct_price_draws_as_drawn() -> None:
    class Direct:
        name, measure = "d", "P"
        diagnostics: ClassVar[dict[str, Any]] = {}

        def draw(self, h: Any, t: int, obs: Any, specs: Any, tau2: Any, n: int, rng: Any) -> Draws:
            P = np.ones((len(specs), n))
            P[0, 0] = math.nan
            st = np.full(len(specs), GENUINE, np.int8)
            return Draws({}, np.full_like(P, math.nan), 0, st, price=P, bound_violations=3)

    mk, tables = generate("sticky_strike", n_days=60, holdout=10, seed=2)
    obs = fe.observe_all(mk, tables, 49)
    _m, P, fails, st = fe._forecast_origin(mk, obs, tables, {"d": Direct()}, 40, 1, 4, 0, ["d"])
    assert int(st["d"][0]) == NUMERICAL  # non-finite: NUMERICAL, not repaired
    assert np.all(P["d"][1:] == 1.0)  # used as drawn: no repricing
    assert fails["d:bound_violation_draws"] == 3


def test_ml_methods_pass_l1_l2_l6(market: Any, monkeypatch: Any) -> None:
    mk, tables, obs = market
    monkeypatch.setattr(arch_ml, "STATE_MIN_ROWS", 30)
    cfg = fe.EvalConfig(horizon=H, n_draws=30, methods=("persistence", "frozen_iv", *ML_METHODS))
    lk = fe.leakage_checks(mk, tables, obs, cfg, [T0])
    assert lk["all_pass"], lk[f"{T0}:detail"]
    for c in ("L1_truncated", "L2_perturbed", "L6_fit_on_training_only"):
        assert lk[f"{T0}:detail"][c]["untestable"] == []


def test_ml_methods_ignore_future_rates_and_dividends(market: Any, monkeypatch: Any) -> None:
    """The PR #11 review wrappers: a day-varying rate and a realized dividend calendar; L1
    deletes, L2 perturbs future rates, dividend amounts, declaration dates and ex-dates."""
    import test_pr11_review as rv

    mk, tables, _ = market
    # a short test market: fewer training rows than the registered minimums (2000, 120)
    monkeypatch.setattr(arch_ml, "STATE_MIN_ROWS", 30)
    monkeypatch.setattr(arch_ml, "MIN_ROWS", 1000)
    rates = 0.03 + 0.015 * np.sin(np.arange(mk.n_days) / 25.0)
    w = rv.WrappedRate(mk, rates, realized_calendar=True)
    t = rv._origin_with_undeclared_dividend(mk)
    o = fe.observe_all(w, tables, w.holdout_start - 1)  # type: ignore[arg-type]
    cfg = fe.EvalConfig(horizon=H, n_draws=30, methods=("persistence", *ML_METHODS))
    lk = fe.leakage_checks(w, tables, o, cfg, [t])  # type: ignore[arg-type]
    assert lk["all_pass"], lk[f"{t}:detail"]
    for c in ("L1_truncated", "L2_perturbed", "L6_fit_on_training_only"):
        assert lk[f"{t}:detail"][c]["untestable"] == []


def test_the_ml_audit_passes_clean_fits_and_catches_injected_leaks(
    market: Any, fitted: Any
) -> None:
    mk, _tables, obs = market
    _f, _failed, diag, _ = fitted
    listed = [mk.contracts[int(obs[T0].cids[i])].listed for i in fe.universe(mk, obs, T0, H)]
    kw: dict[str, Any] = dict(methods=ML_METHODS, cut=T0 - H - 21, origin=T0, H=H, listed=listed)
    assert ml_audit(diag, **kw)["all_pass"]
    bad = {m: dict(d) for m, d in diag.items()}
    bad["ml_direct_ridge"]["l7_max_abs_corr"] = 1.0  # a target copy among the features
    bad["ml_resid_ridge"]["training_last_target_day"] = T0  # trained on the test period
    fa = dict(bad["ml_direct_gbdt"]["feature_audit"])
    fa["vendor_iv_or_greeks"] = ["vendor_delta"]
    bad["ml_direct_gbdt"]["feature_audit"] = fa
    a = ml_audit(bad, **kw)
    # the audit now names the method AND the reason (PR #12 audit A)
    assert [x.split(":")[0] for x in a["L7"]["fails"]] == ["ml_direct_ridge"]
    assert [x.split(":")[0] for x in a["L8"]["fails"]] == ["ml_resid_ridge"]
    assert [x.split(":")[0] for x in a["L9"]["fails"]] == ["ml_direct_gbdt"]
    assert not ml_audit(diag, **(kw | {"listed": [*listed, T0 + 1]}))["L5"]["pass"]


def test_make_ml_methods_knows_every_registered_name() -> None:
    assert set(make_ml_methods(ML_METHODS)) == set(ML_METHODS)
