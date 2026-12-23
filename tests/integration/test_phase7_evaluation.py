"""Phase 7 walk-forward evaluation on a small SYNTHETIC index-only market: every method runs on
identical targets, the holdout is never touched, the leakage checks pass for the real methods
and detect a deliberately leaky one."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from amopt.forecasting.methods import METHODS, Draws, SurfaceRule
from amopt.validation import forecast_eval as fe
from amopt.validation.synthetic_market import generate

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def market() -> tuple[Any, Any, Any]:
    mk, tables = generate("sticky_strike", n_days=340, holdout=40, seed=11, include_etf=False)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    return mk, tables, obs


def test_every_method_runs_on_identical_targets_outside_the_holdout(market: Any) -> None:
    mk, tables, obs = market
    cfg = fe.EvalConfig(horizon=5, n_draws=60, origin_step=2, methods=tuple(METHODS))
    res = fe.evaluate(mk, tables, obs, cfg)
    assert res["max_target_day"] < mk.holdout_start
    assert res["fit_failures"] == {}
    s = fe.summarize(res, list(METHODS))
    assert s["n_common"] > 100
    assert set(s["common"]) == set(METHODS)
    for m, v in s["common"].items():
        assert v["n"] == s["n_common"], m  # identical observations for every method
        if m != "persistence":
            assert 0 <= v["coverage95"] <= 1
    # persistence is a point forecast: point losses only (protocol v2)
    assert "crps_hs" not in s["common"]["persistence"]
    pairs = [("frozen_iv", "persistence_dist"), ("sticky_strike", "frozen_iv")]
    cfg2 = fe.EvalConfig(horizon=5, n_draws=60, origin_step=2,
                         methods=("persistence_dist", "frozen_iv", "sticky_strike"))  # fmt: skip
    res2 = fe.evaluate(mk, tables, obs, cfg2)
    tests = fe.dm_family(res2, pairs, 5, origin_step=2)
    fe.holm_adjust(tests)
    for t in tests:
        # origins 2 days apart: 5-day targets overlap for ceil(5 / 2) - 1 = 2 neighbours
        assert t["lag"] == 2
        assert 0 <= t["p_holm"] <= 1
    few = fe.dm_family(res2, pairs, 5, origin_step=1)  # pretend daily: lag 4 needs more dates
    assert all(t.get("lag") == 4 or "too few" in t.get("note", "") for t in few)


def test_leakage_checks_pass_for_the_methods(market: Any) -> None:
    mk, tables, obs = market
    cfg = fe.EvalConfig(horizon=5, n_draws=60, methods=fe.METHODS_V2)
    lk = fe.leakage_checks(mk, tables, obs, cfg, [290])
    assert lk["all_pass"], lk


class _Leaky(SurfaceRule):
    """Reads the realised future spot through ``History.data`` (bypassing the cutoff)."""

    def draw(self, h, t, obs, specs, tau2, n, rng) -> Draws:  # type: ignore[no-untyped-def]
        d = super().draw(h, t, obs, specs, tau2, n, rng)
        fut = {
            u: np.full(n, float(h.data.spot(u)[min(t + self.H, h.data.n_days - 1)])) for u in d.spot
        }
        return Draws(fut, d.iv, d.numerical_failures, d.status)


def test_a_leaky_method_is_detected(market: Any) -> None:
    mk, tables, obs = market
    t, H = 290, 5
    cut = t - H - 21
    fitted, *_ = fe._fit_all(mk, obs, ["sticky_moneyness"], cut, H)
    leaky = _Leaky("sticky_moneyness")
    leaky.fit(*_history_panel(mk, obs, cut), H)
    _, base, _, _ = fe._forecast_origin(mk, obs, tables, {"leaky": leaky}, t, H, 30, 1)
    alt = mk.perturbed(t, 3)
    o2 = fe.observe_all(alt, tables, t)
    leaky2 = _Leaky("sticky_moneyness")
    leaky2.fit(*_history_panel(alt, o2, cut), H)
    _, pert, _, _ = fe._forecast_origin(alt, o2, tables, {"leaky": leaky2}, t, H, 30, 1)
    assert not np.array_equal(base["leaky"], pert["leaky"])  # L2 flags it
    _, ok1, _, _ = fe._forecast_origin(mk, obs, tables, fitted, t, H, 30, 1)
    f2, *_ = fe._fit_all(alt, o2, ["sticky_moneyness"], cut, H)
    _, ok2, _, _ = fe._forecast_origin(alt, o2, tables, f2, t, H, 30, 1)
    assert np.array_equal(ok1["sticky_moneyness"], ok2["sticky_moneyness"])  # the real one passes


def _history_panel(mk: Any, obs: Any, cut: int) -> tuple[Any, Any]:
    from amopt.forecasting.engine import History
    from amopt.forecasting.methods import build_panel

    h = History(mk, cut)
    return h, build_panel(h, obs, cut)


def test_the_leakage_comparator_treats_identical_nans_as_equal_and_nothing_else() -> None:
    """Regression (Phase 7 run): identical forecasts containing NaN draws were reported as a
    leak because NaN != NaN. The comparator must accept identical arrays, NaN positions
    included, and still reject any difference."""
    a = np.array([[1.0, np.nan], [2.0, 3.0]])
    assert not np.array_equal(a, a.copy())  # the old comparison
    assert fe.same_forecast(a, a.copy())
    b = a.copy()
    b[1, 1] = 3.0 + 1e-15
    assert not fe.same_forecast(a, b)
    c = a.copy()
    c[0, 0] = np.nan
    assert not fe.same_forecast(a, c)  # a NaN where there was a value
    assert not fe.same_forecast(a, a[:1])
    assert fe._same_diag({"x": [float("nan"), 1.0]}, {"x": [float("nan"), 1.0]})
    assert not fe._same_diag({"x": [float("nan"), 1.0]}, {"x": [0.0, 1.0]})
