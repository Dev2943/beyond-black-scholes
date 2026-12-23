"""Regression tests for the external review of PR #10 at a80eecf: leakage checks that compare
everything (and cannot pass on a method missing from both runs), per-method availability
accounting on a fixed universe, labelled fallbacks, a training-only probabilistic persistence
benchmark, and a Holm family that keeps untestable members. Synthetic markets only.

The behaviour at a80eecf that each test guards against is recorded in
docs/phase7/review-pr10/reproduction-on-a80eecf.txt."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np
import pytest

from amopt.forecasting.engine import History
from amopt.forecasting.methods import (
    FALLBACK,
    GENUINE,
    MISSING_INPUT,
    NUMERICAL,
    STATUS_NAMES,
    Draws,
    Method,
    SurfaceRule,
    build_panel,
    make_methods,
)
from amopt.validation import forecast_eval as fe
from amopt.validation.synthetic_market import generate

pytestmark = pytest.mark.integration
T0, H = 290, 5


@pytest.fixture(scope="module")
def market() -> tuple[Any, Any, Any]:
    mk, tables = generate("sticky_strike", n_days=340, holdout=40, seed=11, include_etf=False)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    return mk, tables, obs


def _cfg(*methods: str) -> fe.EvalConfig:
    return fe.EvalConfig(horizon=H, n_draws=40, origin_step=3, methods=tuple(methods))


# ------------------------------------------------------------- adversarial methods
class _FailsAlways(SurfaceRule):
    def fit(self, h: History, panel: Any, H: int) -> None:
        raise ValueError("cannot be fitted")


class _FitsOnlyWithFuture(SurfaceRule):
    """Fits only if the market extends past the origin (reads h.data beyond the cutoff)."""

    def fit(self, h: History, panel: Any, H: int) -> None:
        if h.data.n_days <= T0 + 1:
            raise ValueError("no future")
        super().fit(h, panel, H)


class _StateLeak(SurfaceRule):
    """Same forecasts as sticky_moneyness, but its fitted state stores the future mean spot."""

    def fit(self, h: History, panel: Any, H: int) -> None:
        super().fit(h, panel, H)
        fut = h.data.spot("IDX")[panel.cutoff + 1 :]
        self._future = float(fut.mean()) if fut.size else 0.0

    def draw(self, *a: Any) -> Draws:
        rule = self.name
        self.name = "sticky_moneyness"
        try:
            return super().draw(*a)
        finally:
            self.name = rule


class _NanFromFuture(_StateLeak):
    """Forecast values identical except that a NaN appears whenever a future exists."""

    def fit(self, h: History, panel: Any, H: int) -> None:
        SurfaceRule.fit(self, h, panel, H)

    def draw(self, h: History, t: int, *a: Any) -> Draws:
        d = super().draw(h, t, *a)
        if h.data.n_days > t + 1:
            d.iv[0, 0] = math.nan
        return d


class _StatusFromFuture(_NanFromFuture):
    """Values identical; the first target is labelled a fallback where the future rose."""

    def draw(self, h: History, t: int, *a: Any) -> Draws:
        d = _StateLeak.draw(self, h, t, *a)
        assert d.status is not None
        if h.data.n_days > t + 1:
            d.status[0] = FALLBACK
        return d


def _factory(extra: dict[str, type[Method]]) -> fe.MethodFactory:
    def make(names: Sequence[str]) -> dict[str, Method]:
        base = make_methods([n for n in names if n not in extra and n != "persistence_dist"],
                            "returns_only")  # fmt: skip
        for n in names:
            if n in extra:
                m = extra[n](n)
                m.window_policy = "returns_only"
                base[n] = m
        return base

    return make


@pytest.mark.parametrize(
    ("cls", "verdict"),
    [
        (_FailsAlways, "untestable"),
        (_FitsOnlyWithFuture, "differs"),
        (_StateLeak, "differs"),
        (_NanFromFuture, "differs"),
        (_StatusFromFuture, "differs"),
    ],
)
def test_adversarial_methods_never_pass_the_leakage_check(
    market: Any, cls: type[Method], verdict: str
) -> None:
    mk, tables, obs = market
    cfg = _cfg("persistence", "sticky_moneyness", "evil")
    lk = fe.leakage_checks(mk, tables, obs, cfg, [T0], factory=_factory({"evil": cls}))
    assert not lk["all_pass"]
    d = lk[f"{T0}:detail"]["L1_truncated"]
    assert d["per_method"]["evil"] == verdict
    assert d["per_method"]["sticky_moneyness"] == "identical"  # the honest method still passes


def test_future_dependent_targets_fail_the_check(market: Any, monkeypatch: Any) -> None:
    mk, tables, obs = market
    real = fe.universe

    def leaky_universe(mk_: Any, obs_: Any, t: int, h: int) -> list[int]:
        idx = real(mk_, obs_, t, h)
        return idx[:-1] if mk_.n_days > t + 1 else idx  # drops a target only with a future

    monkeypatch.setattr(fe, "universe", leaky_universe)
    lk = fe.leakage_checks(mk, tables, obs, _cfg("persistence", "frozen_iv"), [T0])
    assert not lk["all_pass"]
    assert lk[f"{T0}:detail"]["L1_truncated"]["global"]["targets"] is False


def test_the_v2_methods_pass_every_leakage_check(market: Any) -> None:
    mk, tables, obs = market
    lk = fe.leakage_checks(mk, tables, obs, _cfg(*fe.METHODS_V2), [T0])
    assert lk["all_pass"], lk
    for c in ("L1_truncated", "L2_perturbed", "L6_fit_on_training_only"):
        assert lk[f"{T0}:detail"][c]["untestable"] == []


# ------------------------------------------------------- availability and fallbacks
def test_the_universe_is_fixed_and_missing_inputs_are_counted_not_dropped(market: Any) -> None:
    mk, tables, obs = market
    t = T0
    o = obs[t]
    idx = fe.universe(mk, obs, t, H)
    o_iv = o.iv.copy()
    o.iv[idx[0]] = math.nan  # own IV not identifiable for one target
    try:
        fitted, *_ = fe._fit_all(mk, obs, ["frozen_iv", "sticky_strike"], t - H - 21, H)
        names = ["persistence", "frozen_iv", "sticky_strike"]
        meta, P, _, st = fe._forecast_origin(mk, obs, tables, fitted, t, H, 30, 1, names)
    finally:
        o.iv[:] = o_iv
    assert len(meta) == len(idx)  # the target stays in the universe
    assert st["frozen_iv"][0] == MISSING_INPUT
    assert np.all(np.isnan(P["frozen_iv"][0]))
    assert st["persistence"][0] == GENUINE
    assert st["sticky_strike"][0] == GENUINE  # sticky-strike does not need the own IV


def test_fallbacks_are_labelled_and_kept_out_of_genuine_evidence(market: Any) -> None:
    mk, tables, obs = market
    t = T0
    surf = dict(obs[t].surface)
    grids = dict(obs[t].grids)
    obs[t].surface.pop("IDX")
    obs[t].grids.clear()
    try:
        fitted, *_ = fe._fit_all(mk, obs, ["sticky_strike", "pca"], t - H - 21, H)
        _, _P, _, st = fe._forecast_origin(mk, obs, tables, fitted, t, H, 30, 1,
                                          ["sticky_strike", "pca"])  # fmt: skip
    finally:
        obs[t].surface.update(surf)
        obs[t].grids.update(grids)
    own_iv = np.array([obs[t].iv[i] for i in fe.universe(mk, obs, t, H)])
    # a fallback uses frozen IV; where the own IV is not identifiable there is no input left
    assert np.array_equal(st["sticky_strike"] == FALLBACK, np.isfinite(own_iv))
    assert np.array_equal(st["sticky_strike"] == MISSING_INPUT, ~np.isfinite(own_iv))
    assert np.any(st["sticky_strike"] == FALLBACK)
    assert set(st["pca"]) == {MISSING_INPUT}  # today's grid is the PCA state: no forecast


def test_availability_accounts_for_every_eligible_target(market: Any) -> None:
    mk, tables, obs = market
    cfg = fe.EvalConfig(horizon=H, n_draws=30, origin_step=7, methods=fe.METHODS_V2)
    res = fe.evaluate(mk, tables, obs, cfg)
    s = fe.summarize(res, cfg.methods)
    for m in cfg.methods:
        a = s["availability"][m]
        assert sum(a[k] for k in STATUS_NAMES) == a["eligible"] == s["n_eligible"]
        assert a["successful"] == a["genuine"]
        assert s["own_genuine"][m]["n"] == a["genuine"]
    # the baselines are scored on all their own forecasts, not on a sample chosen by others
    assert s["own_genuine"]["persistence"]["n"] == s["n_eligible"]
    assert "crps_hs" not in s["own_genuine"]["persistence"]  # a point forecast
    assert "crps_hs" in s["own_genuine"]["persistence_dist"]
    assert sum(s["own_genuine"]["persistence_dist"]["pit_deciles"]) == s["n_eligible"]
    tests = fe.dm_family(res, [("frozen_iv", "persistence_dist")], H, origin_step=7)
    assert tests[0]["n_targets"] <= s["availability"]["frozen_iv"]["genuine"]
    assert tests[0].get("n_eff_dates", 1.0) > 0  # step 7 here may leave too few dates


def test_persistence_dist_is_fitted_on_training_quotes_only(market: Any) -> None:
    mk, tables, obs = market
    cut = 200
    a = fe.PersistenceDist()
    a.fit(mk, obs, cut, H)
    alt = mk.perturbed(cut + 1, 5)
    o2 = dict(obs)
    o2.update(fe.observe_all(alt, tables, cut + 40))
    b = fe.PersistenceDist()
    b.fit(alt, o2, cut, H)
    assert fe.state_fingerprint(a) == fe.state_fingerprint(b)
    assert sum(v.size for v in (a.changes or {}).values()) > 100


# ---------------------------------------------------------------------- statistics
def test_holm_keeps_an_untestable_member_in_the_family() -> None:
    tests: list[dict[str, Any]] = [{"p": 0.01}, {"p": 0.02}, {"p": math.nan}]
    fe.holm_adjust(tests)
    assert tests[0]["p_holm"] == pytest.approx(0.03)  # 3 x 0.01: the family keeps 3 members
    assert tests[2]["untestable"]
    assert not tests[2]["reject_holm"]
    assert all(t["family_size"] == 3 for t in tests)


def test_effective_n_falls_with_autocorrelation() -> None:
    rng = np.random.default_rng(0)
    e = rng.standard_normal(4000)
    assert fe.effective_n(e, 4) == pytest.approx(4000, rel=0.1)
    ma = np.convolve(e, np.ones(5), "valid")  # MA(4): strong positive autocorrelation
    assert fe.effective_n(ma, 4) < 0.35 * ma.size


def test_numerical_status_is_assigned_after_repricing(market: Any) -> None:
    mk, tables, obs = market

    class _Inf(SurfaceRule):
        hit = -1

        def draw(self, *a: Any) -> Draws:
            self.name = "frozen_iv"
            d = super().draw(*a)
            assert d.status is not None
            k = int(np.flatnonzero(d.status == GENUINE)[0])
            type(self).hit = k
            d.iv[k, :] = math.nan  # a non-finite volatility with a GENUINE label
            return d

    fac = _factory({"bad": _Inf})
    fitted, *_ = fe._fit_all(mk, obs, ["bad"], T0 - H - 21, H, factory=fac)
    _, _, _, st = fe._forecast_origin(mk, obs, tables, fitted, T0, H, 20, 1, ["bad"])
    assert st["bad"][_Inf.hit] == NUMERICAL


def test_the_history_panel_helper_is_unchanged(market: Any) -> None:
    mk, _, obs = market
    h = History(mk, 100)
    assert build_panel(h, obs, 100).cutoff == 100
