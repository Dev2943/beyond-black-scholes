"""Phase 10B preparation: the one-time final-holdout workflow, end to end on SYNTHETIC
fixtures only (synthetic markets and a synthetic development record). Nothing here reads
real data, and no result here says anything about real markets."""

from __future__ import annotations

import dataclasses
import json
import tomllib
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from amopt.core.hashing import canonical_sha256
from amopt.data.calendar import TradingCalendar
from amopt.validation import forecast_eval as fe
from amopt.validation import holdout_10b as hb
from amopt.validation.forecast_eval import holdout_walk_forward
from amopt.validation.governance import (
    GovernanceError,
    HoldoutReuseError,
    Preregistration,
    Registry,
)
from amopt.validation.holdout_workflow import HoldoutRetuneError, build_freeze
from amopt.validation.splits import SplitConfig
from amopt.validation.synthetic_market import generate

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = tomllib.loads((ROOT / "configs/real/holdout-protocol.toml").read_text())
CANDIDATES = ("garch", "ml_resid_ridge")
METHODS = ("persistence", "persistence_dist", "frozen_iv", *CANDIDATES)
N_DAYS, HOLDOUT = 160, 40
DEV_INPUTS = {"panel_sha256": "syn-panel", "inputs_sha256": "syn-inputs", "protocol_sha256": "syn"}
SENS_LEAD = 3  # a synthetic declaration lead (sessions)
SELECTION_REPORT = {
    "styles": {
        st: {
            "selected": None,
            "platform_forecast": "benchmark:frozen_iv",
            "finding": "no candidate passed: the better benchmark is used (a negative finding)",
            "candidates": {c: {"pass": False} for c in CANDIDATES},
        }
        for st in ("european", "american")
    }
}


def dev_content() -> dict[str, Any]:
    """A synthetic stand-in for the REAL-10A-DEV2-H1 registration (the layout of
    real_registration.toml_text; settings scaled down for a 160-session market)."""
    return {
        "experiment_id": "SYN-10A-DEV2-H1",
        "seeds": {"draws": 7},
        "runtime": {
            "methods": list(METHODS),
            "styles": ["european", "american"],
            "n_draws": 40,
            "horizons": [1],
            "benchmark_methods": {"B1": "persistence_dist", "B2": "frozen_iv"},
            "real": {"initial_window": 60, "test_size": 10, "origin_step": 1},
        },
    }


def synthetic_days(n: int) -> list[date]:
    return list(TradingCalendar().sessions(date(2023, 6, 1), date(2025, 1, 31)))[:n]


def plan_for(days: list[date], first: int, *, vintage: str = "syn-vintage") -> hb.HoldoutPlan:
    held = days[first:]
    months = sorted({d.strftime("%Y-%m") for d in held})
    return hb.HoldoutPlan(
        start=held[0],
        end=held[-1],
        sessions=tuple(d.isoformat() for d in held),
        months=tuple(months),
        vintage_sha256=vintage,
        months_fingerprint=canonical_sha256({"syn": months, "v": vintage}),
        development_end=days[first - 1],
    )


@pytest.fixture(scope="module")
def market() -> dict[str, Any]:
    mk, tables = generate("sticky_strike", n_days=N_DAYS, holdout=HOLDOUT, seed=11)
    first = mk.holdout_start
    full = dataclasses.replace(mk, holdout_start=mk.n_days)  # the holdout's whole history
    obs = fe.observe_all(full, tables, full.n_days - 1)
    days = synthetic_days(N_DAYS)
    return {"full": full, "tables": tables, "obs": obs, "first": first, "days": days}


def lifecycle(
    tmp: Path,
    market: dict[str, Any] | None,
    *,
    eid: str = "SYN-10B-HOLDOUT",
    registry: Registry | None = None,
    plan: hb.HoldoutPlan | None = None,
) -> dict[str, Any]:
    """Register and freeze a holdout experiment on the synthetic market (or ``plan``)."""
    if plan is None:
        assert market is not None
        plan = plan_for(market["days"], market["first"])
    sel = hb.frozen_selection(
        SELECTION_REPORT,
        report_sha256="syn-selection",
        development_runs={"h1": "syn-run-1", "h5": "syn-run-5"},
    )
    binding = {
        "code": "syn-code",
        "lock": "syn-lock",
        "vintage": plan.vintage_sha256,
        "holdout_months": plan.months_fingerprint,
        "zero_curve_unit": "percent",
    }
    content = hb.registration_content(
        experiment_id=eid,
        plan=plan,
        selection=sel,
        development=dev_content(),
        candidates=CANDIDATES,
        binding=binding,
        protocol=PROTOCOL,
        development_inputs=DEV_INPUTS,
        sensitivity_lead=SENS_LEAD,
    )
    reg_path = tmp / f"{eid}.toml"
    reg_path.write_text(hb.toml_dumps(content))
    manifest = build_freeze(
        selected_models=["frozen_iv"],
        registration=reg_path,
        protocol=ROOT / "configs/real/protocol.toml",
        root=ROOT,
    )
    manifest = {**manifest, "development_selection": sel, "holdout_protocol": PROTOCOL}
    reg_path.write_text(hb.toml_dumps(hb.with_freeze(content, manifest)))
    registry = registry or Registry(tmp / "registry.jsonl")
    pr = Preregistration.from_toml(reg_path)
    if not any(e["kind"] == "register" and e["experiment_id"] == eid for e in registry.verify()):
        registry.register(pr)
    registry.check_unchanged(pr)  # an earlier attempt registered exactly this content
    sh = hb.SealedHoldout(tmp / f"{eid}.lock", registry, reg_path, plan)
    sh.freeze(manifest)
    return {
        "sh": sh,
        "registry": registry,
        "manifest": manifest,
        "binding": binding,
        "plan": plan,
        "selection": sel,
        "reg_path": reg_path,
        "content": content,
    }


def approve(sh: hb.SealedHoldout) -> None:
    sh.approve(
        by="Synthetic Owner", statement="I approve opening the synthetic holdout once for this test"
    )


# ---------------------------------------------------------------- folds and coverage
def test_holdout_folds_start_at_the_holdout_and_end_at_the_coverage_boundary() -> None:
    for H in (1, 5):
        cfg = SplitConfig(horizon=H, initial_window=60, test_size=10, embargo=H)
        folds = holdout_walk_forward(N_DAYS, cfg, 120)
        origins = [j for f in folds for j in f.test]
        assert origins[0] == 120
        assert origins[-1] == N_DAYS - 1 - H  # the last h sessions have no target
        assert origins == sorted(set(origins))
        for f in folds:  # every training target realised before the block, beyond the embargo
            assert max(f.train) + H < f.test[0] - H
            assert f.train[0] == 0  # expanding from the first session


def test_a_holdout_evaluation_needs_the_full_history(market: dict[str, Any]) -> None:
    mk, _ = generate("sticky_strike", n_days=N_DAYS, holdout=HOLDOUT, seed=11)
    cfg = fe.EvalConfig(
        horizon=1,
        methods=("frozen_iv",),
        initial_window=60,
        test_size=10,
        first_origin=mk.holdout_start,
    )
    with pytest.raises(ValueError, match="full history"):
        fe.eval_folds(mk, cfg)


# ---------------------------------------------------------------- selection is frozen
def test_a_benchmark_fallback_is_never_a_promoted_model() -> None:
    sel = hb.frozen_selection(SELECTION_REPORT, report_sha256="x", development_runs={})
    for st in ("european", "american"):
        v = sel["styles"][st]
        assert v == {**v, "deployed": "frozen_iv", "kind": "benchmark_fallback", "promoted": False}
        assert v["failed_candidates"] == sorted(CANDIDATES)
    promoted = json.loads(json.dumps(SELECTION_REPORT))
    promoted["styles"]["european"]["selected"] = "garch"
    v = hb.frozen_selection(promoted, report_sha256="x", development_runs={})["styles"]
    assert v["european"]["kind"] == "promoted_model"
    assert v["american"]["kind"] == "benchmark_fallback"
    broken = json.loads(json.dumps(SELECTION_REPORT))
    broken["styles"]["american"]["platform_forecast"] = "garch"
    with pytest.raises(GovernanceError, match="no benchmark fallback"):
        hb.frozen_selection(broken, report_sha256="x", development_runs={})


def test_the_registration_is_complete_and_round_trips(
    tmp_path: Path, market: dict[str, Any]
) -> None:
    lc = lifecycle(tmp_path, market)
    c = Preregistration.from_toml(lc["reg_path"]).content
    assert Preregistration(c).validate() == []
    prim = [h for h in c["hypotheses"] if h["kind"] == "primary"]
    assert len(prim) == 4
    assert all(h["id"].startswith("HB1-") for h in prim)
    assert sum(h["id"].startswith("HB2-") for h in c["hypotheses"]) == 2 * 2 * len(CANDIDATES) * 2
    assert c["holdout"]["period_id"] == lc["plan"].period_id
    assert c["holdout"]["deployed"]["european"]["kind"] == "benchmark_fallback"
    assert c["runtime"]["initial_window"] == 60  # development settings copied unchanged
    assert c["freeze"]["freeze_sha256"] == canonical_sha256(lc["manifest"])


def etf_spec(lc: dict[str, Any], market: dict[str, Any]) -> dict[str, Any]:
    """The S6 rule on the synthetic American underlying (ETF): one dividend "lost" inside the
    holdout, one before it (cannot touch a holdout origin), one of another underlying."""
    ho = lc["content"]["holdout"]
    sec = {**ho["sensitivity"], "underlying": "ETF"}
    content = {**lc["content"], "holdout": {**ho, "sensitivity": sec}}
    d = market["days"]
    lost = [("ETF", d[140]), ("ETF", d[10]), ("IDX", d[141])]
    return hb.sensitivity_spec(content, lost, lc["plan"])


# ---------------------------------------------------------------- the one-time lifecycle
@pytest.fixture(scope="module")
def executed(tmp_path_factory: pytest.TempPathFactory, market: dict[str, Any]) -> dict[str, Any]:
    tmp = tmp_path_factory.mktemp("exec")
    lc = lifecycle(tmp, market)
    sh = lc["sh"]
    approve(sh)
    access = sh.start(
        actor="test",
        current_manifest=lc["manifest"],
        binding=lc["binding"],
        exec_dir=tmp / "exec" / "run1",
    )
    access.check()
    cfg = hb.eval_config_of(lc["content"], [d.isoformat() for d in market["days"]])
    result = hb.evaluate_holdout(
        market["full"],
        market["tables"],
        market["obs"],
        market["first"],
        cfg,
        lc["selection"],
        year_of=hb.years_of(market["days"]),
        checkpoint=access.exec_dir / "folds",
        run_key="k",
        sensitivity=etf_spec(lc, market),
        days=market["days"],
    )
    share = hb.shareable_summary(sh.eid, lc["plan"], result)
    sh.record_result(
        access, status=result["status"], summary={"shareable_sha256": canonical_sha256(share)}
    )
    return {**lc, "tmp": tmp, "access": access, "result": result, "share": share}


def test_the_execution_evaluates_both_horizons_once(executed: dict[str, Any]) -> None:
    r = executed["result"]
    assert r["status"] == "VALID", (r["checks_ran"], r["checks_passed"])
    assert set(r["runs"]) == {1, 5}
    first = executed["plan"].sessions[0]
    for H, run in r["runs"].items():
        ts = sorted({row["t"] for row in run["rows"]})
        assert ts[0] >= N_DAYS - HOLDOUT, first
        assert ts[-1] <= N_DAYS - 1 - H
    hb1 = [t for t in r["tests"] if t["family"] == "HB1"]
    assert len(hb1) == 4
    assert all(t["family_size"] == 4 for t in hb1)
    assert {t["candidate"] for t in hb1} == {"frozen_iv"}
    assert {t["benchmark"] for t in hb1} == {"persistence_dist"}
    for H in (1, 5):
        fam = [t for t in r["tests"] if t["family"] == f"HB2-h{H}"]
        assert len(fam) == 2 * len(CANDIDATES) * 2
        assert all(t["family_size"] == len(fam) for t in fam)
    assert set(r["hb1"]) == {"european", "american"}
    for v in r["hb1"].values():  # protocol v2: per-horizon results, then the style
        assert v["outcome"] in ("SUPPORTED", "CONTRADICTED", "INCONCLUSIVE")
        assert set(v["by_horizon"]) == {"h1", "h5"}
        assert v["underpowered"] == {"h1": True, "h5": True}  # 40 sessions << 250 dates


def test_the_holdout_never_promotes(executed: dict[str, Any]) -> None:
    share = executed["share"]
    assert "selected" not in json.dumps(share).replace("selected_models", "")
    assert share["deployed"]["european"] == {
        "deployed": "frozen_iv",
        "kind": "benchmark_fallback",
        "promoted": False,
    }
    assert share["promotion_from_holdout"].startswith("none")
    assert executed["result"]["hb4_descriptive"] is not None  # reported, descriptively


def test_the_shareable_summary_passes_the_shareable_check(executed: dict[str, Any]) -> None:
    from amopt.data.adapters.optionmetrics_acquire import assert_shareable

    assert_shareable(json.loads(json.dumps(executed["share"], default=str)))


def test_the_manifest_rebuilt_from_the_final_registration_equals_the_frozen_one(
    executed: dict[str, Any],
) -> None:
    """What `holdout.py execute` does: rebuild from the REGISTERED file (with its [freeze]
    section) and compare; the freeze section itself is not part of the manifest."""
    m = build_freeze(
        selected_models=["frozen_iv"],
        registration=executed["reg_path"],
        protocol=ROOT / "configs/real/protocol.toml",
        root=ROOT,
    )
    m = {**m, "development_selection": executed["selection"], "holdout_protocol": PROTOCOL}
    assert canonical_sha256(m) == canonical_sha256(executed["manifest"])


def test_the_shareable_summary_has_aggregates_only(executed: dict[str, Any]) -> None:
    text = json.dumps(executed["share"])
    for key in ('"rows"', '"y"', '"bid"'):
        assert key not in text
    for t in executed["share"]["tests"]:
        assert set(t) == set(hb.SHARE_TEST_KEYS)


def test_a_second_execution_is_refused(executed: dict[str, Any]) -> None:
    sh = executed["sh"]
    with pytest.raises(GovernanceError):
        sh.start(
            actor="again",
            current_manifest=executed["manifest"],
            binding=executed["binding"],
            exec_dir=executed["tmp"] / "exec" / "run2",
        )
    with pytest.raises(HoldoutReuseError):
        executed["access"].check()  # the data closes with the recorded result
    with pytest.raises(HoldoutReuseError):
        sh.resume(
            exec_dir=executed["access"].exec_dir,
            current_manifest=executed["manifest"],
            binding=executed["binding"],
            actor="again",
        )
    st = hb.period_state(executed["registry"], executed["plan"])
    assert st["state"] == "reported"
    assert st["result_status"] == "VALID"


def test_a_new_experiment_id_cannot_reopen_the_period(
    executed: dict[str, Any], market: dict[str, Any]
) -> None:
    with pytest.raises(hb.HoldoutPeriodError, match="evaluated once"):
        lifecycle(
            executed["tmp"], market, eid="SYN-10B-HOLDOUT-AGAIN", registry=executed["registry"]
        )


def test_an_overlapping_period_with_another_vintage_cannot_reopen_it(
    executed: dict[str, Any], market: dict[str, Any]
) -> None:
    other = plan_for(market["days"], market["first"] + 5, vintage="a re-downloaded vintage")
    assert other.period_id != executed["plan"].period_id
    with pytest.raises(hb.HoldoutPeriodError):
        lifecycle(
            executed["tmp"],
            market,
            eid="SYN-10B-OTHER-VINTAGE",
            registry=executed["registry"],
            plan=other,
        )


def test_the_registry_records_every_step(executed: dict[str, Any]) -> None:
    kinds = [e["kind"] for e in hb.period_state(executed["registry"], executed["plan"])["events"]]
    for k in (
        "holdout_period_lock",
        "holdout_lock",
        "holdout_freeze",
        "holdout_approval",
        "holdout_open",
        "holdout_execution_started",
        "holdout_result",
    ):
        assert k in kinds, k
    assert kinds.index("holdout_execution_started") < kinds.index("holdout_result")


# ---------------------------------------------------------------- refusals before opening
def test_opening_needs_the_owners_approval(tmp_path: Path, market: dict[str, Any]) -> None:
    lc = lifecycle(tmp_path, market)
    with pytest.raises(GovernanceError, match="approval"):
        lc["sh"].start(
            actor="t",
            current_manifest=lc["manifest"],
            binding=lc["binding"],
            exec_dir=tmp_path / "x",
        )
    with pytest.raises(GovernanceError, match="name the holdout"):
        lc["sh"].approve(by="Owner", statement="I approve opening this experiment now please")


def test_retuning_after_the_freeze_refuses_the_opening(
    tmp_path: Path, market: dict[str, Any]
) -> None:
    lc = lifecycle(tmp_path, market)
    approve(lc["sh"])
    changed = {**lc["manifest"], "hyperparameters": {"retuned": True}}
    with pytest.raises(HoldoutRetuneError):
        lc["sh"].start(
            actor="t", current_manifest=changed, binding=lc["binding"], exec_dir=tmp_path / "x"
        )
    kinds = [e["kind"] for e in lc["registry"].verify()]
    assert "holdout_denied" in kinds
    assert "holdout_execution_started" not in kinds


def test_a_different_data_period_is_refused(tmp_path: Path, market: dict[str, Any]) -> None:
    lc = lifecycle(tmp_path, market)
    other = plan_for(market["days"], market["first"], vintage="changed")
    with pytest.raises(GovernanceError, match="period"):
        hb.SealedHoldout(tmp_path / "y.lock", lc["registry"], lc["reg_path"], other)


def test_an_unopened_lock_can_be_abandoned_and_replaced(
    tmp_path: Path, market: dict[str, Any]
) -> None:
    lc = lifecycle(tmp_path, market)
    with pytest.raises(hb.HoldoutPeriodError, match="locked by"):
        lifecycle(tmp_path, market, eid="SYN-10B-SECOND", registry=lc["registry"])
    lc["sh"].abandon(by="Owner", reason="re-freeze after a documented code correction")
    second = lifecycle(tmp_path, market, eid="SYN-10B-SECOND", registry=lc["registry"])
    assert hb.period_state(lc["registry"], lc["plan"])["active_lock"] == "SYN-10B-SECOND"
    assert second["sh"].eid == "SYN-10B-SECOND"


# ---------------------------------------------------------------- restarts and failures
def test_a_crashed_execution_resumes_only_unchanged(tmp_path: Path, market: dict[str, Any]) -> None:
    lc = lifecycle(tmp_path, market)
    sh = lc["sh"]
    approve(sh)
    access = sh.start(
        actor="t",
        current_manifest=lc["manifest"],
        binding=lc["binding"],
        exec_dir=tmp_path / "exec",
    )
    sh.record_failure(access, "power cut during fold 3")
    # a restart is a continuation of the SAME execution, with the same manifest and binding
    again = sh.resume(
        exec_dir=tmp_path / "exec",
        current_manifest=lc["manifest"],
        binding=lc["binding"],
        actor="t",
    )
    again.check()
    with pytest.raises(GovernanceError, match="binding changed"):
        sh.resume(
            exec_dir=tmp_path / "exec",
            current_manifest=lc["manifest"],
            binding={**lc["binding"], "vintage": "other"},
            actor="t",
        )
    with pytest.raises(GovernanceError, match="freeze manifest changed"):
        sh.resume(
            exec_dir=tmp_path / "exec",
            current_manifest={**lc["manifest"], "x": 1},
            binding=lc["binding"],
            actor="t",
        )
    # a new opening, a new lock or a new guard is never possible: only closing it
    with pytest.raises(GovernanceError):
        sh.start(
            actor="t",
            current_manifest=lc["manifest"],
            binding=lc["binding"],
            exec_dir=tmp_path / "exec2",
        )
    with pytest.raises(hb.HoldoutPeriodError):
        sh.abandon(by="Owner", reason="trying to get a fresh look at the holdout")
    sh.record_incomplete(by="Owner", reason="the binding changed after the crash; closing it")
    st = hb.period_state(lc["registry"], lc["plan"])
    assert st["state"] == "reported"
    assert st["result_status"] == "INCOMPLETE"
    with pytest.raises(HoldoutReuseError):
        again.check()
    failures = [e for e in st["events"] if e["kind"] == "holdout_execution_failed"]
    assert len(failures) == 1  # the failed attempt is preserved


def test_an_invalid_result_is_recorded_without_numbers(executed: dict[str, Any]) -> None:
    bad = {**executed["result"], "status": "INVALID"}
    share = hb.shareable_summary("x", executed["plan"], bad)
    assert "tests" not in share
    assert share["note"].startswith("INVALID")


def test_resumed_folds_are_identical(executed: dict[str, Any], market: dict[str, Any]) -> None:
    """A restart reuses the checkpointed folds of the same execution bit for bit."""
    cfg = hb.eval_config_of(executed["content"], [d.isoformat() for d in market["days"]])
    again = hb.evaluate_holdout(
        market["full"],
        market["tables"],
        market["obs"],
        market["first"],
        cfg,
        executed["selection"],
        year_of=hb.years_of(market["days"]),
        checkpoint=executed["access"].exec_dir / "folds",
        run_key="k",
    )
    for H in (1, 5):
        assert again["runs"][H]["rows"] == executed["result"]["runs"][H]["rows"]
    assert [t["p"] for t in again["tests"]] == [t["p"] for t in executed["result"]["tests"]]


# ---------------------------------------------------------------- the real-data path
def test_sealed_months_open_only_within_the_single_opening(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """The real-data path on the SYNTHETIC OptionMetrics fixture (fake WRDS database, real
    adapters): the development panel never opens the sealed month; the holdout panel and
    market need the period's access, and close with its result."""
    import pyarrow.parquet as pq
    import test_optionmetrics_acquisition as t

    from amopt.data.adapters import optionmetrics_acquire as acq
    from amopt.data.adapters import optionmetrics_process as proc
    from amopt.data.schema import Provenance
    from amopt.forecasting import real_data as rd

    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE, dataset_id="sample_fixtures"))
    label = {t.SPY: "SPY", t.SPX: "SPX"}
    spots: dict[str, dict[date, float]] = {"SPY": {}, "SPX": {}}
    for r in db.tables["secprd"]:
        if r["secid"] in label:
            spots[label[r["secid"]]][r["date"]] = r["close"]
    p = rd.RealProtocol(
        underlyings={"SPX": ("SPX", "SPXW"), "SPY": ("SPY",)},
        american={"SPX": False, "SPY": True},
        start=date(2022, 1, 1),
        validation_end=date(2023, 6, 30),
        holdout_start=date(2023, 7, 1),
        index_yield={"SPX": 0.015},
    )
    opened: list[str] = []
    real = pq.ParquetFile

    def spy(path: Any, *a: Any, **k: Any) -> Any:
        opened.append(Path(path).stem)
        return real(path, *a, **k)

    monkeypatch.setattr(pq, "ParquetFile", spy)
    dev = tmp_path / "panel.parquet"
    lines = list(rd.prepare_panel(out / "normalized", spots, p, dev))
    assert "2023-07" not in opened
    assert any("2023-07: sealed" in x for x in lines)
    end = date(2023, 7, 31)
    sessions = list(TradingCalendar().sessions(date(2023, 7, 1), end))
    plan = hb.HoldoutPlan(
        start=sessions[0],
        end=sessions[-1],
        sessions=tuple(d.isoformat() for d in sessions),
        months=("2023-07",),
        vintage_sha256="fixture",
        months_fingerprint="fixture-months",
        development_end=p.validation_end,
    )

    class Forged:
        period_id = plan.period_id

        def check(self) -> None:
            return None  # claims to be valid

    for bad in (None, Forged()):  # no access, or a look-alike object: refused
        with pytest.raises(GovernanceError, match="single opening"):
            hb.unsealed_protocol(p, plan, bad)
    lc = lifecycle(tmp_path, None, plan=plan)
    with pytest.raises(GovernanceError):  # registered and frozen, but not yet opened
        hb.unsealed_protocol(
            p,
            plan,
            hb.HoldoutAccess(
                lc["sh"].eid,
                plan.period_id,
                "guess",
                "x",
                lc["registry"],
                tmp_path / f"{lc['sh'].eid}.lock",
                tmp_path / "exec",
            ),
        )
    assert "2023-07" not in opened  # refused before any sealed month was read
    approve(lc["sh"])
    access = lc["sh"].start(
        actor="t",
        current_manifest=lc["manifest"],
        binding=lc["binding"],
        exec_dir=tmp_path / "exec",
    )
    other = dataclasses.replace(plan, months_fingerprint="another-vintage")
    with pytest.raises(GovernanceError, match="another holdout period"):
        hb.unsealed_protocol(p, other, access)
    q = hb.unsealed_protocol(p, plan, access)
    assert (q.validation_end, q.holdout_start) == (sessions[-1], date(2023, 8, 1))
    assert (p.validation_end, p.holdout_start) == (date(2023, 6, 30), date(2023, 7, 1))
    hold = tmp_path / "holdout" / "panel.parquet"
    lines = list(rd.prepare_panel(out / "normalized", spots, q, hold))  # the unchanged loader
    assert "2023-07" in opened
    # the sealed month is processed (the fixture's July quotes are of expired contracts, so
    # the universe keeps none of them), within the plan only
    assert any(x.startswith("2023-07: ") and "sealed" not in x for x in lines), lines
    days = pq.read_table(hold).column("date").to_pylist()
    assert max(days) <= end
    kw: dict[str, Any] = {
        "spots": spots,
        "dividends": {"SPY": [(date(2023, 3, 17), 1.5, date(2023, 3, 14))]},
        "curves": {d: [(10, 0.044), (60, 0.046)] for d in days},
    }
    mk = rd.RealMarket.from_panel(hold, q, **kw)
    assert mk.days[-1] == sessions[-1]
    assert mk.holdout_start == mk.n_days  # the holdout's whole history
    lc["sh"].record_result(access, status="INVALID", summary={})
    with pytest.raises(HoldoutReuseError):
        hb.unsealed_protocol(p, plan, access)


def test_the_10a_aggregate_report_is_shareable(executed: dict[str, Any]) -> None:
    """report_10a.horizon_report on synthetic runs: aggregates only, passes the share check."""
    import importlib.util

    from amopt.data.adapters.optionmetrics_acquire import assert_shareable
    from amopt.validation.model_selection import Criteria

    spec = importlib.util.spec_from_file_location("report_10a", ROOT / "scripts/real/report_10a.py")
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for run in executed["result"]["runs"].values():
        for style in ("european", "american"):
            rep = mod._f(mod.horizon_report(run, style, list(METHODS), Criteria()))
            assert set(rep["per_method"]) == set(METHODS)
            assert all("rows" not in str(k) for k in rep)
            assert all(t["style"] == style for t in rep["tests"])
            assert_shareable(json.loads(json.dumps(rep, default=str)))


def test_the_holdout_cli_guards_and_never_loads_without_the_opening() -> None:
    """scripts/real/holdout.py: every step's required arguments, and the loader refuses
    before reading anything when there is no live access."""
    import importlib.util
    import sys

    sys.path.insert(0, str(ROOT / "scripts" / "real"))
    spec = importlib.util.spec_from_file_location("holdout_cli", ROOT / "scripts/real/holdout.py")
    assert spec is not None
    assert spec.loader is not None
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    steps = cli.build_parser()._actions[1].choices
    assert set(steps) == {
        "status",
        "draft",
        "register",
        "freeze",
        "approve",
        "abandon",
        "execute",
        "resume",
        "close",
        "anchor",
    }
    for argv, msg in (
        (["execute"], "needs --registration"),
        (["resume", "--registration", "x.toml"], "needs --exec-dir"),
        (["draft"], "needs --h1 and --h5"),
    ):
        with pytest.raises(SystemExit, match=msg):
            cli.main(argv)
    with pytest.raises(GovernanceError, match="single opening"):
        cli._load(None, None, None, None, "percent")


# ---------------------------------------------------------------- corrective audit F2, F3
def test_every_test_has_the_registered_power_classification(executed: dict[str, Any]) -> None:
    """F2: every HB1, HB2 and sensitivity test carries the holdout power rule, and its power
    count never exceeds the non-overlapping dates."""
    r = executed["result"]
    sens = [
        t
        for H in (1, 5)
        for t in r["secondary"][f"h{H}"]["S6_spy_dividend_sensitivity"].get("tests", [])
    ]
    for t in [*r["tests"], *sens]:
        for k in ("n_nonoverlapping_dates", "n_power_dates", "mde", "economic_threshold"):
            assert k in t, (t["hypothesis"], k)
        assert t["n_power_dates"] <= t["n_nonoverlapping_dates"]
        assert t["powered"] is False  # 40 synthetic holdout sessions: nothing is powered
    assert r["power_rule"].startswith("powered iff min(")
    for v in r["hb1"].values():
        assert all(not h["powered"] for h in v["by_horizon"].values())


def test_every_promised_secondary_analysis_is_reported(executed: dict[str, Any]) -> None:
    """F3: S1-S6 per horizon (S1-S4 per style), in the local result and the summary."""
    r, share = executed["result"], executed["share"]
    for sec in (r["secondary"], share["secondary"]):
        for H in (1, 5):
            hv = sec[f"h{H}"]
            for style in ("european", "american"):
                assert set(hv[style]) == {
                    "S1_calibration",
                    "S2_availability",
                    "S3_point_accuracy",
                    "S4_transaction_cost",
                }
                assert "frozen_iv" in hv[style]["S1_calibration"]
                assert "persistence" not in hv[style]["S1_calibration"]  # a point method
                pt = hv[style]["S3_point_accuracy"]["garch"]["matched_vs_point_persistence"]
                assert pt["n"] > 0
                tc = hv[style]["S4_transaction_cost"]["frozen_iv"]
                assert 0 <= tc["share_beyond_half_spread"] <= 1
                assert tc["loss_beyond_half_spread_hs"] >= 0
            assert set(hv["S5_cost"]) == {"seconds", "forecast_ms"}
            assert hv["S6_spy_dividend_sensitivity"]["applicable"] is True
    assert r["checks_ran"]["secondary_analyses_complete"] is True
    assert r["checks_ran"]["sensitivity_as_registered"] is True


def test_the_dividend_sensitivity_is_a_separate_family(executed: dict[str, Any]) -> None:
    """F3: the Phase 10A rule, its own Holm family (american HB1 and HB2 members), never
    mixed into the primary or secondary families; the summary shows no excluded date."""
    r = executed["result"]
    for H in (1, 5):
        sv = r["secondary"][f"h{H}"]["S6_spy_dividend_sensitivity"]
        assert sv["underlying"] == "ETF"
        assert sv["excluded_rows"] > 0
        members = {
            t["hypothesis"] for t in r["tests"] if t["horizon"] == H and t["style"] == "american"
        }
        assert {t["hypothesis"] for t in sv["tests"]} == members
        assert all(t["family_size"] == len(members) for t in sv["tests"])
        shared = executed["share"]["secondary"][f"h{H}"]["S6_spy_dividend_sensitivity"]
        assert "lost_ex_dates" not in json.dumps(shared)


def test_a_sensitivity_without_lost_dividends_is_reported_not_dropped(
    executed: dict[str, Any],
) -> None:
    r = executed["result"]
    sec = hb.secondary_analyses(
        r["runs"], METHODS, origin_step=1, tests=r["tests"], sensitivity=None, days=None
    )
    for H in (1, 5):
        sv = sec[f"h{H}"]["S6_spy_dividend_sensitivity"]
        assert sv == {
            "applicable": False,
            "reason": "no SPY dividend was lost to the declaration rule inside the holdout",
        }
