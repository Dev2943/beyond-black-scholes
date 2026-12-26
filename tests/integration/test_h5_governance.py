"""The governed re-run after the H5 fold-audit correction (docs/phase10/h5-fold-audit.md):
withdrawal, the re-registration check, the fold-audit preview, the ``ml_fold_audit``
evidence requirement and the verified migration of a cache built by 8596ba7.

Synthetic markets and registries only: no real data, results or holdout are read.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

# fixtures shared with the calendar hotfix tests (synthetic RealMarkets)
from test_calendar_10a import euro, odd  # noqa: F401

from amopt.forecasting.engine import TableCache
from amopt.validation import forecast_eval as fe
from amopt.validation import real_research as rr
from amopt.validation.governance import Preregistration, Registry
from amopt.validation.obs_cache import (
    MIGRATE_FROM,
    CacheError,
    CacheKey,
    MigrationSource,
    ObservationCache,
    code_sha256_except,
    identical,
    migrate,
)
from amopt.validation.runtime_spec import ROOT, code_sha256

#: runtime_spec.code_sha256 of main at 8596ba7 (PR #17), the code of the H1/H5 cache
CODE_8596BA7 = "2331dff2c55540ae0e2183036924bef79262af8175b3c0059f6a6ec71eeda219"


# ============================================================ migration of the 8596ba7 cache
def test_the_8596ba7_entry_and_its_unchanged_files() -> None:
    src = MIGRATE_FROM[CODE_8596BA7]
    assert src.calendar_rules_changed is False
    assert code_sha256(ROOT) != CODE_8596BA7  # this IS a code change: a new cache key
    # every code file outside the declared ones is byte-identical to 8596ba7's
    assert code_sha256_except(ROOT, src.changed) == src.unchanged_sha256
    assert not any("forecasting" in p or "pricing" in p or "data/" in p for p in src.changed)


def test_code_sha256_except_frames_files_like_code_sha256() -> None:
    assert code_sha256_except(ROOT, ()) == code_sha256(ROOT)


def _old_and_new(tmp: Path, mk: Any, chunks: int) -> tuple[ObservationCache, ObservationCache]:
    from test_calendar_10a import BINDING

    old = ObservationCache(tmp, CacheKey.from_binding(BINDING | {"code": CODE_8596BA7}, mk))
    with contextlib.suppress(KeyboardInterrupt):
        old.build(mk, _fail_after=chunks)
    return old, ObservationCache(tmp, CacheKey.from_binding(BINDING, mk))


def test_a_cache_built_by_8596ba7_migrates_including_calendar_excluded_sessions(
    tmp_path: Path,
    odd: Any,  # noqa: F811
) -> None:
    """8596ba7 already applied today's calendar rules, so sessions that lost quotes to them
    (2018-12-05) are migratable from it, unlike from 523c56a (test_calendar_10a m3)."""
    mk, _, _ = odd
    excl = {int(k) for k, v in mk.params["expiry_exclusions"]["by_session"].items() if v}
    assert excl  # the scenario: sessions that lost quotes to the calendar rules
    n = max(excl) // 20 + 2  # every chunk up to and past the excluded sessions
    old, new = _old_and_new(tmp_path, mk, n)
    assert any(a <= d < e for d in excl for a, e in old.spans[:n])
    before = {f.name: f.read_bytes() for f in old.dir.iterdir()}
    built = len(old.manifest()["chunks"])
    info = migrate(tmp_path, old.dir.name, new, mk)
    assert info["migrated_chunks"] == built >= max(excl) // 20 + 1
    assert {f.name: f.read_bytes() for f in old.dir.iterdir()} == before  # old cache untouched
    rec = json.loads((new.dir / "migration.json").read_text())
    assert rec["from"]["code"] == CODE_8596BA7
    assert any("identical to 2331dff2c555" in c for c in rec["checks"])
    new.build(mk, workers=1)
    fresh = fe.observe_all(mk, TableCache(rate=float("nan")), mk.n_days - 1)
    assert identical(new.load(), fresh)


def test_the_migration_refuses_if_any_other_file_changed(
    tmp_path: Path,
    euro: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old, new = _old_and_new(tmp_path, euro, 1)
    src = MIGRATE_FROM[CODE_8596BA7]
    monkeypatch.setitem(MIGRATE_FROM, CODE_8596BA7, MigrationSource(
        src.rationale, calendar_rules_changed=False, changed=src.changed,
        unchanged_sha256="0" * 64))  # fmt: skip
    with pytest.raises(CacheError, match="more than the files the migration was written for"):
        migrate(tmp_path, old.dir.name, new, euro)
    assert not new.dir.exists()


def test_a_changed_cached_observation_is_still_caught(
    tmp_path: Path,
    euro: Any,  # noqa: F811
) -> None:
    import hashlib
    import pickle

    old, new = _old_and_new(tmp_path, euro, 1)
    name = "chunk-00000-00019.pkl"
    part = pickle.loads((old.dir / name).read_bytes())
    for o in part["obs"].values():
        o.iv[:] = o.iv * 1.0001
    blob = pickle.dumps(part, protocol=5)
    (old.dir / name).write_bytes(blob)
    m = json.loads((old.dir / "manifest.json").read_text())
    m["chunks"][name] |= {"sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)}
    (old.dir / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(CacheError, match="re-observed with the current code differs"):
        migrate(tmp_path, old.dir.name, new, euro)


# ============================================================ withdrawal and selection
def test_withdrawal_is_recorded_and_bars_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_pr13_review import _two_runs

    reg, dirs = _two_runs(tmp_path, monkeypatch)
    local = tmp_path / "local"
    rel5 = str(dirs[5].relative_to(local))
    with pytest.raises(ValueError, match="reason"):
        rr.withdraw(reg, "REAL-TEST-H5", rel5, by="Dev Golakiya", reason="short")
    with pytest.raises(ValueError, match="no completed run"):
        rr.withdraw(reg, "REAL-TEST-H5", "REAL-TEST-H5/none", by="Dev Golakiya",
                    reason="the fold audit was defective in this code")  # fmt: skip
    before = (dirs[5] / "results.json").read_bytes()
    e = rr.withdraw(reg, "REAL-TEST-H5", rel5, by="Dev Golakiya",
                    reason="the fold audit was defective in this code")  # fmt: skip
    assert e["kind"] == "withdrawal"
    assert e["data"]["status_recorded"] == "VALID"
    assert (dirs[5] / "results.json").read_bytes() == before  # results untouched
    with pytest.raises(ValueError, match="already withdrawn"):
        rr.withdraw(reg, "REAL-TEST-H5", rel5, by="Dev Golakiya",
                    reason="the fold audit was defective in this code")  # fmt: skip
    with pytest.raises(SystemExit, match="is withdrawn"):
        rr.check_selection_runs(dirs, registry=reg, out_local=local)
    # the results entry of the run is preserved, as recorded
    kinds = [x["kind"] for x in Registry(reg).verify() if x["experiment_id"] == "REAL-TEST-H5"]
    assert kinds.count("results") == 1
    assert kinds[-1] == "withdrawal"


def _rereg(tmp: Path, src: Path, new_id: str, **edits: str) -> Path:
    text = src.read_text()
    old_id = Preregistration.from_toml(src).experiment_id
    text = text.replace(f'experiment_id = "{old_id}"', f'experiment_id = "{new_id}"')
    for a, b in edits.items():
        text = text.replace(a, b)
    p = tmp / f"{new_id}.toml"
    p.write_text(text)
    return p


def test_a_faithful_re_registration_changes_only_the_id_and_the_code(tmp_path: Path) -> None:
    from test_pr12_review import BIND, _draft

    src = _draft(tmp_path)
    reg = tmp_path / "registry.jsonl"
    Registry(reg).register(Preregistration.from_toml(src))
    code = BIND["code"]
    ok = _rereg(tmp_path, src, "REAL-TEST2-H1", **{code: "d" * 64})
    assert rr.rerun_registration_problems(reg, "REAL-TEST-H1", Preregistration.from_toml(ok)) == []
    same_code = _rereg(tmp_path, src, "REAL-TEST3-H1")
    assert any("code fingerprint is unchanged" in x for x in rr.rerun_registration_problems(
        reg, "REAL-TEST-H1", Preregistration.from_toml(same_code)))  # fmt: skip
    edits = (
        {"economic_threshold = 0.10": "economic_threshold = 0.05"},
        {"alpha = 0.05": "alpha = 0.10"},
        {"n_draws = 200": "n_draws = 300"},
        {"test_size = 63": "test_size = 42"},
        {"draws = 20261224": "draws = 1"},
    )
    for edit in edits:  # fmt: skip
        bad = _rereg(tmp_path, src, "REAL-TEST4-H1", **({code: "d" * 64} | edit))
        probs = rr.rerun_registration_problems(reg, "REAL-TEST-H1", Preregistration.from_toml(bad))
        assert any(x.startswith("differs from REAL-TEST-H1 in") for x in probs), edit
    assert rr.rerun_registration_problems(reg, "REAL-NONE-H1", Preregistration.from_toml(ok)) == [
        "REAL-NONE-H1 is not registered"
    ]
    Registry(reg).register(Preregistration.from_toml(ok))
    assert any("already registered" in x for x in rr.rerun_registration_problems(
        reg, "REAL-TEST-H1", Preregistration.from_toml(ok)))  # fmt: skip


# ============================================================ the ml_fold_audit requirement
def test_a_fold_audit_without_per_origin_evidence_did_not_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fold audit in the old format (no L5 evidence over the evaluated origins) cannot
    make a run VALID: the check counts as not run."""
    from test_pr12_review import _registered, _run, _stub

    old_format = {"folds_audited": 3, "all_pass": True, "failures": []}
    new_format = old_format | {"folds": [{"fold": i, "all_pass": True, "l5": {"status": "pass"}}
                                         for i in range(3)]}  # fmt: skip
    monkeypatch.setattr(fe, "_fit_all", lambda *a, **k: ({}, {}, {}, {}))
    monkeypatch.setattr(fe, "universe", lambda *a, **k: [])
    monkeypatch.setattr(rr, "ml_audit", lambda *a, **k: {"all_pass": True})  # origin audit
    for fold, ran, status in ((old_format, False, "INVALID"), (new_format, True, "VALID")):
        d = tmp_path / str(ran)
        d.mkdir()
        _stub(monkeypatch, fold=fold)
        p, reg = _registered(d, candidates=("ml_direct_ridge",))
        out = _run(p, reg, d)
        share = json.loads(Path(out["shareable"]).read_text())
        assert share["checks_ran"]["ml_fold_audit"] is ran
        assert out["status"] == status


# ============================================================ the rerun CLI
def _cli() -> Any:
    spec = importlib.util.spec_from_file_location("rerun_cli_test", ROOT / "scripts" / "real" /
                                                  "rerun.py")  # fmt: skip
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_cli_runs_withdraw_and_compare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from test_pr12_review import BIND
    from test_pr13_review import _two_runs

    reg, dirs = _two_runs(tmp_path, monkeypatch)
    mod = _cli()
    fake = SimpleNamespace(REG=reg, OUT=tmp_path / "out")
    (tmp_path / "out" / "reports").mkdir(parents=True)
    (tmp_path / "out" / "reports" / "local").symlink_to(tmp_path / "local")
    monkeypatch.setattr(mod, "_research", lambda: fake)
    monkeypatch.chdir(tmp_path)
    mod.main(["runs", "--experiment", "REAL-TEST-H5"])
    runs = json.loads(capsys.readouterr().out)
    assert [r["kind"] for r in runs] == ["results"]
    assert runs[0]["status"] == "VALID"
    stamp = dirs[5].name
    mod.main(["withdraw", "--experiment", "REAL-TEST-H5", "--run-dir",
              f"out/reports/local/REAL-TEST-H5/{stamp}", "--name", "Dev Golakiya",
              "--reason", "the fold audit was defective in this code"])  # fmt: skip
    w = json.loads(capsys.readouterr().out)
    assert w["kind"] == "withdrawal"
    assert w["run_dir"] == f"REAL-TEST-H5/{stamp}"
    with pytest.raises(SystemExit, match="already withdrawn"):
        mod.main(["withdraw", "--experiment", "REAL-TEST-H5", "--run-dir",
                  f"out/reports/local/REAL-TEST-H5/{stamp}", "--name", "Dev Golakiya",
                  "--reason", "the fold audit was defective in this code"])  # fmt: skip
    src = tmp_path / "REAL-TEST-H5.toml"
    ok = _rereg(tmp_path, src, "REAL-TEST2-H5", **{BIND["code"]: "d" * 64})
    mod.main(["compare", "--old-experiment", "REAL-TEST-H5", "--registration", str(ok)])
    assert "every field except the experiment id and the code" in capsys.readouterr().out
    bad = _rereg(tmp_path, src, "REAL-TEST3-H5", **{"n_draws = 200": "n_draws = 300"})
    with pytest.raises(SystemExit, match="not a faithful re-registration"):
        mod.main(["compare", "--old-experiment", "REAL-TEST-H5", "--registration", str(bad)])


def test_cli_preview_reads_origin_observations_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    euro: Any,  # noqa: F811
) -> None:
    from dataclasses import dataclass

    from test_calendar_10a import BINDING

    from amopt.validation import real_registration as rg

    @dataclass(frozen=True)
    class Proto:
        index_yield: Any = None

    days = list(euro.days)
    cfg = rg.DraftConfig("REAL-PV", horizons=(1,), candidates=("garch",), initial_window=20,
                         test_size=10)  # fmt: skip
    origins = [days[30].isoformat(), days[40].isoformat()]
    text = rg.toml_text(cfg, 1, binding=BINDING, leakage_origins=origins,
                        period=(days[0], days[-1]), holdout="sealed")  # fmt: skip
    reg_file = tmp_path / "REAL-PV-H1.toml"
    reg_file.write_text(text)
    cache_root = tmp_path / "observations"
    ObservationCache(cache_root, CacheKey.from_binding(BINDING, euro)).build(euro)
    fake = SimpleNamespace(
        REG=tmp_path / "registry.jsonl", OUT=tmp_path, OBS_CACHE=cache_root, LICENCES=None,
        acq=SimpleNamespace(require_licence=lambda *a, **k: None),
        _protocol=lambda: (Proto(), None),
        _inputs=lambda *a, **k: SimpleNamespace(yields=None),
        _binding=lambda inp: dict(BINDING), _market=lambda proto, inp: euro,
    )  # fmt: skip
    mod = _cli()
    monkeypatch.setattr(mod, "_research", lambda: fake)
    monkeypatch.setattr(fe, "evaluate", lambda *a, **k: pytest.fail("preview must not evaluate"))
    monkeypatch.setattr(fe, "_fit_all", lambda *a, **k: pytest.fail("preview must not fit"))
    mod.main(["preview", "--zero-unit", "percent", "--registration", str(reg_file)])
    out = json.loads(capsys.readouterr().out)
    cached = ObservationCache(cache_root, CacheKey.from_binding(BINDING, euro)).load()
    cfg1 = fe.EvalConfig(horizon=1, initial_window=20, test_size=10)
    want = fe.fold_audit_preview(euro, cached, cfg1)
    assert out == {"experiment": "REAL-PV-H1", **want}
    assert out["folds"] >= 2
    assert out["untestable_folds"] == []
    assert out["leak_folds"] == []
    assert all(isinstance(f["empty_origins"], int) for f in out["per_fold"])
