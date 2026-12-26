"""Regression tests for the H5 fold-audit defect (docs/phase10/h5-fold-audit.md).

The fold audit of ``forecast_eval.evaluate`` checked L5 (no contract listed after the
origin) only at each fold's FIRST test origin, ``f.test[0]``. A fold whose first origin had
no eligible target (an early-close session without quotes, for example) failed L5 with
``no_targets_at_origin`` although its later origins were testable, and a contract listed
after a LATER origin of a fold was never examined. Both defects were reproduced on 8596ba7
before the fix (docs/phase10/h5-fold-audit/reproduction-on-8596ba7.txt).

Every scenario below is built on the synthetic market: no real data is read.
"""

from __future__ import annotations

import copy
import dataclasses
from typing import Any

import numpy as np
import pytest

from amopt.forecasting import arch_ml
from amopt.forecasting.arch_ml import ML_METHODS
from amopt.validation import forecast_eval as fe
from amopt.validation.ml_audit import L5_UNTESTABLE, l5_fold_evidence, ml_audit, ml_fold_audit
from amopt.validation.splits import SplitConfig, walk_forward
from amopt.validation.synthetic_market import generate

H = 5
CFG = fe.EvalConfig(horizon=H, n_draws=20, initial_window=110, test_size=10,
                    methods=("persistence", "ml_direct_ridge"))  # fmt: skip


@pytest.fixture(scope="module")
def market() -> tuple[Any, Any, Any]:
    mk, tables = generate("sticky_strike", n_days=170, holdout=20, seed=5)
    return mk, tables, fe.observe_all(mk, tables, mk.holdout_start - 1)


@pytest.fixture(autouse=True)
def _small_ml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(arch_ml, "STATE_MIN_ROWS", 30)
    monkeypatch.setattr(arch_ml, "MIN_ROWS", 1000)


def _folds(mk: Any) -> list[Any]:
    sc = SplitConfig(horizon=H, initial_window=CFG.initial_window, test_size=CFG.test_size,
                     embargo=H, holdout=mk.n_days - mk.holdout_start)  # fmt: skip
    return walk_forward(mk.n_days, sc)


def _origins(f: Any) -> list[int]:
    return list(f.test[:: CFG.origin_step])


def _without_quotes(obs: Any, days: list[int]) -> dict[int, Any]:
    """Observations where ``days`` have no two-sided quote (as an early-close session):
    every bid is zero, so no contract is an eligible target there."""
    out = dict(obs)
    for d in days:
        out[d] = dataclasses.replace(obs[d], bid=np.zeros_like(obs[d].bid))
    return out


def _listed_late(mk: Any, obs: Any, t: int, hide_at: list[int] = []) -> tuple[Any, Any]:  # noqa: B006
    """A copy of the market in which one eligible target at origin ``t`` is listed after
    ``t`` (a genuine future-listing violation), and observations in which that contract is
    not quoted at the origins ``hide_at`` (so it is a target at ``t`` only)."""
    i = fe.universe(mk, obs, t, H)[0]
    cid = int(obs[t].cids[i])
    m2 = copy.copy(mk)
    m2.contracts = list(mk.contracts)
    m2.contracts[cid] = dataclasses.replace(mk.contracts[cid], listed=t + 1)
    obs2 = dict(obs)
    for d in hide_at:
        bid = obs[d].bid.copy()
        bid[obs[d].cids == cid] = 0.0
        obs2[d] = dataclasses.replace(obs[d], bid=bid)
    return m2, obs2


def _entry(res: dict[str, Any], fold: int) -> dict[str, Any]:
    fa = res["fold_audit"]
    every = {x["fold"]: x for x in fa.get("folds", [])} or {x["fold"]: x for x in fa["failures"]}
    if fold in every:
        found: dict[str, Any] = every[fold]
        return found
    return {"fold": fold, "all_pass": True, "fails": {}}  # old format: only failures listed


@pytest.mark.slow
def test_baseline_every_fold_has_targets_and_passes(market: Any) -> None:
    mk, tables, obs = market
    res = fe.evaluate(mk, tables, obs, CFG)
    fa = res["fold_audit"]
    assert fa["folds_audited"] == res["folds"] >= 3
    assert fa["all_pass"], fa["failures"]


def test_empty_first_origin_with_later_targets_passes(market: Any) -> None:
    """The H5 defect: an empty first origin no longer fails a fold whose later origins
    are testable, and the audit says how many origins it checked."""
    mk, tables, obs = market
    f = _folds(mk)[1]
    o = _origins(f)
    obs2 = _without_quotes(obs, [o[0]])
    assert fe.universe(mk, obs2, o[0], H) == []  # the scenario: no target at the first origin
    assert all(fe.universe(mk, obs2, t, H) for t in o[1:])
    res = fe.evaluate(mk, tables, obs2, CFG)
    e = _entry(res, f.index)
    assert e["all_pass"], e
    assert res["fold_audit"]["all_pass"], res["fold_audit"]["failures"]
    ev = e["l5"]
    assert ev["status"] == "pass"
    assert ev["origins_evaluated"] == len(o)
    assert ev["origins_with_targets"] == len(o) - 1
    assert ev["empty_origins"] == [o[0]]
    assert ev["targets_checked"] > 0


@pytest.mark.slow
def test_several_empty_origins_including_the_first(market: Any) -> None:
    mk, tables, obs = market
    f = _folds(mk)[0]
    o = _origins(f)
    obs2 = _without_quotes(obs, [*o[:3], o[5]])
    res = fe.evaluate(mk, tables, obs2, CFG)
    e = _entry(res, f.index)
    assert e["all_pass"], e
    assert e["l5"]["empty_origins"] == [*o[:3], o[5]]
    assert e["l5"]["origins_with_targets"] == len(o) - 4


def test_a_wholly_untestable_fold_is_never_passed(market: Any) -> None:
    """No evaluated origin of the fold has an eligible target: L5 cannot be tested, so the
    fold FAILS, as untestable (not as a leak), and the run's fold audit fails."""
    mk, tables, obs = market
    f = _folds(mk)[1]
    obs2 = _without_quotes(obs, _origins(f))
    res = fe.evaluate(mk, tables, obs2, CFG)
    e = _entry(res, f.index)
    assert not e["all_pass"]
    assert e["fails"]["L5"] == ["fold_untestable:no_eligible_target_at_any_evaluated_origin"]
    assert e["l5"]["status"] == "untestable"
    assert e["l5"]["origins_with_targets"] == 0
    assert e["l5"]["targets_checked"] == 0
    fa = res["fold_audit"]
    assert not fa["all_pass"]
    assert fa["untestable_folds"] == [f.index]
    assert fa["leak_folds"] == []
    # the other folds were audited normally and pass
    assert all(x["all_pass"] for x in fa["folds"] if x["fold"] != f.index)


@pytest.mark.slow
def test_a_contract_listed_after_a_later_origin_is_caught(market: Any) -> None:
    """The latent defect: a future-listed target at a LATER origin of a fold went unseen."""
    mk, tables, obs = market
    f = _folds(mk)[1]
    t = _origins(f)[4]
    m2, obs2 = _listed_late(mk, obs, t, hide_at=_origins(f)[:4])
    assert all(m2.contracts[int(obs2[d].cids[i])].listed <= d
               for d in _origins(f)[:1] for i in fe.universe(m2, obs2, d, H))  # fmt: skip
    res = fe.evaluate(m2, tables, obs2, CFG)
    e = _entry(res, f.index)
    assert not e["all_pass"], e
    assert e["fails"]["L5"] == ["ml_direct_ridge:target_listed_after_origin"]
    assert e["l5"]["status"] == "leak"
    assert e["l5"]["violations"] == [{"origin": t, "targets": 1}]
    # (the contract is also an eligible target of earlier folds' origins, where its listing
    # after those origins is equally a violation)
    assert f.index in res["fold_audit"]["leak_folds"]


@pytest.mark.slow
def test_a_leak_at_the_first_origin_is_still_caught(market: Any) -> None:
    mk, tables, obs = market
    f = _folds(mk)[0]
    t = _origins(f)[0]
    m2, obs2 = _listed_late(mk, obs, t)
    res = fe.evaluate(m2, tables, obs2, CFG)
    e = _entry(res, f.index)
    assert not e["all_pass"]
    assert "ml_direct_ridge:target_listed_after_origin" in e["fails"]["L5"]


@pytest.mark.slow
def test_a_leak_is_not_hidden_by_an_empty_first_origin(market: Any) -> None:
    mk, tables, obs = market
    f = _folds(mk)[1]
    o = _origins(f)
    obs2 = _without_quotes(obs, [o[0]])
    m2, obs3 = _listed_late(mk, obs2, o[3], hide_at=o[1:3])
    res = fe.evaluate(m2, tables, obs3, CFG)
    e = _entry(res, f.index)
    assert not e["all_pass"]
    assert e["l5"]["status"] == "leak"
    assert e["l5"]["empty_origins"] == [o[0]]
    assert e["l5"]["violations"] == [{"origin": o[3], "targets": 1}]


# ================================================= fast: the audit functions themselves
CUT = 104


@pytest.fixture(scope="module")
def clean_diag(market: Any) -> dict[str, Any]:
    mk, _t, obs = market
    mp = pytest.MonkeyPatch()
    mp.setattr(arch_ml, "STATE_MIN_ROWS", 30)
    _f, failed, diag, _ = fe._fit_all(mk, obs, ML_METHODS, CUT, H)
    mp.undo()
    assert failed == {}
    return diag


ORIGINS = list(range(110, 120))


def _fold(diag: Any, listed: dict[int, list[int]]) -> dict[str, Any]:
    return ml_fold_audit(diag, methods=ML_METHODS, cut=CUT, origins=ORIGINS, H=H,
                         listed_by_origin=listed)  # fmt: skip


def test_unit_empty_initial_origins_and_later_eligible_origins(clean_diag: Any) -> None:
    listed = {t: ([] if t < 113 else [t - 30, t - 2, t]) for t in ORIGINS}
    a = _fold(clean_diag, listed)
    assert a["all_pass"], a
    ev = a["L5"]["evidence"]
    assert ev == {
        "status": "pass",
        "origins_evaluated": 10,
        "origins_with_targets": 7,
        "empty_origins": [110, 111, 112],
        "targets_checked": 21,
        "violations": [],
    }
    # the single-origin audit of the same first origin fails, as before (unchanged)
    one = ml_audit(clean_diag, methods=ML_METHODS, cut=CUT, origin=110, H=H, listed=[])
    assert one["L5"]["fails"] == ["no_targets_at_origin"]


def test_unit_a_wholly_empty_fold_fails_as_untestable(clean_diag: Any) -> None:
    a = _fold(clean_diag, {t: [] for t in ORIGINS})
    assert not a["all_pass"]
    assert a["L5"]["fails"] == [L5_UNTESTABLE]
    assert a["L5"]["evidence"]["status"] == "untestable"
    assert all(a[c]["pass"] for c in ("L3", "L4", "L7", "L8", "L9"))  # only L5 is untestable


def test_unit_genuine_future_listing_at_any_origin(clean_diag: Any) -> None:
    listed = {t: [t - 5] for t in ORIGINS} | {116: [100, 117], 118: [119, 120, 50]}
    a = _fold(clean_diag, listed)
    assert not a["all_pass"]
    assert a["L5"]["fails"] == sorted(f"{m}:target_listed_after_origin" for m in ML_METHODS)
    assert a["L5"]["evidence"]["violations"] == [{"origin": 116, "targets": 1},
                                                 {"origin": 118, "targets": 2}]  # fmt: skip


def test_unit_a_leak_with_empty_origins_is_a_leak_not_untestable() -> None:
    ev = l5_fold_evidence({110: [], 111: [], 112: [113]})
    assert ev["status"] == "leak"
    assert ev["empty_origins"] == [110, 111]
    assert l5_fold_evidence({110: [110], 111: [111]})["status"] == "pass"  # listed on the origin
    assert l5_fold_evidence({110: [], 111: []})["status"] == "untestable"


def test_unit_other_controls_are_still_audited(clean_diag: Any) -> None:
    listed = {t: [t - 5] for t in ORIGINS}
    bad = {m: {k: v for k, v in d.items() if k != "fit_max_obs_day"} for m, d in clean_diag.items()}
    a = _fold(bad, listed)
    assert not a["all_pass"]
    assert any("missing:fit_max_obs_day" in x for x in a["L8"]["fails"])
    # L8 is checked against the FIRST evaluated origin (the strictest)
    late = ml_fold_audit(clean_diag, methods=ML_METHODS, cut=CUT, origins=[CUT + 2, CUT + 20],
                         H=H, listed_by_origin={CUT + 2: [1], CUT + 20: [1]})  # fmt: skip
    assert any("cutoff_within_h_of_origin" in x for x in late["L8"]["fails"])
    a = ml_fold_audit(clean_diag, methods=ML_METHODS, cut=CUT, origins=ORIGINS, H=H,
                      listed_by_origin=listed, failed={"ml_resid_ridge": "boom"})  # fmt: skip
    assert not a["all_pass"]


def test_unit_evidence_must_cover_exactly_the_evaluated_origins(clean_diag: Any) -> None:
    with pytest.raises(ValueError, match="exactly the evaluated origins"):
        ml_fold_audit(clean_diag, methods=ML_METHODS, cut=CUT, origins=ORIGINS, H=H,
                      listed_by_origin={110: [1]})  # fmt: skip
    with pytest.raises(ValueError, match="no evaluated origin"):
        l5_fold_evidence({})


def test_unit_fold_listing_is_the_forecast_universe(market: Any) -> None:
    mk, _t, obs = market
    got = fe.fold_listing(mk, obs, [120, 125], H)
    for t in (120, 125):
        want = [mk.contracts[int(obs[t].cids[i])].listed for i in fe.universe(mk, obs, t, H)]
        assert got[t] == want
        assert got[t]
    assert fe.fold_listing(mk, _without_quotes(obs, [120]), [120], H) == {120: []}
