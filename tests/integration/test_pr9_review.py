"""Regression tests for the external review of PR #9 at ad7cfbc (processing cache validity,
lock acquisition, interrupted commits, recovery, monthly-boundary contract identity).

Each test was run against ad7cfbc first; the failures are saved in
docs/data/pr9-review/reproduction-on-ad7cfbc.txt. Synthetic rows and invented secids only."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest
import test_optionmetrics_acquisition as t

from amopt.data.adapters import optionmetrics_acquire as acq
from amopt.data.adapters import optionmetrics_process as proc
from amopt.data.schema import Provenance

pytestmark = pytest.mark.integration


def _run(out: Path, spec: acq.AcquisitionSpec, disc: dict[str, Any], **kw: Any) -> list[str]:
    kw = {"provenance": Provenance.SAMPLE, "dataset_id": "sample_fixtures"} | kw
    return list(proc.process(out, spec, disc, **kw))


def _redownload(
    db: t.StreamingFake, out: Path, spec: acq.AcquisitionSpec, disc: dict[str, Any], key: str
) -> None:
    """A legitimate replacement of one part (for example a vendor revision): the part is
    removed with its manifest entry and downloaded again."""
    man = acq._manifest_path(out, "full")
    m = acq._read_json(man)
    del m["parts"][key]
    acq._write_json(man, m)
    (out / "full" / f"{key}.parquet").unlink()
    acq.download(db, out, spec, disc, "full", config=t._cfg())


def _setup_full(tmp_path: Path) -> tuple[t.StreamingFake, Path, dict[str, Any], Any]:
    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    return db, out, disc, spec


def _recomputed(lines: list[str]) -> set[str]:
    return {x.split(":")[0] for x in lines if "skipped" not in x}


# ------------------------------------------------------------------- B. cache invalidation
def test_a_changed_security_price_part_recomputes_its_months(tmp_path: Path) -> None:
    db, out, disc, spec = _setup_full(tmp_path)
    _run(out, spec, disc)
    for r in db.tables["secprd"]:
        r["close"] += 1.0
    _redownload(db, out, spec, disc, "security_price/2023")
    assert {f"2023-{m:02d}" for m in range(1, 13)} <= _recomputed(_run(out, spec, disc))


def test_a_changed_option_info_part_recomputes_every_month(tmp_path: Path) -> None:
    db, out, disc, spec = _setup_full(tmp_path)
    _run(out, spec, disc)
    db.tables["opinfd"][0]["exercise_style"] = "E"
    _redownload(db, out, spec, disc, "option_info/all")
    assert len(_recomputed(_run(out, spec, disc))) == 24


def test_a_changed_dividend_part_recomputes_its_months(tmp_path: Path) -> None:
    db, out, disc, spec = _setup_full(tmp_path)
    _run(out, spec, disc)
    db.tables["distrd"][0]["amount"] = 1.80  # ex-date 2022-12-16: the 2022 dividend part
    _redownload(db, out, spec, disc, "distribution/2022")
    assert len(_recomputed(_run(out, spec, disc))) == 24  # 2022 and every later month


def test_a_changed_normalization_configuration_recomputes(tmp_path: Path) -> None:
    _db, out, disc, spec = _setup_full(tmp_path)
    _run(out, spec, disc)
    assert len(_recomputed(_run(out, spec, disc, dataset_id="other_dataset"))) == 24
    assert len(_recomputed(_run(out, spec, disc, provenance=Provenance.OBSERVED))) == 24


def test_a_changed_output_schema_recomputes(tmp_path: Path, monkeypatch: Any) -> None:
    _db, out, disc, spec = _setup_full(tmp_path)
    _run(out, spec, disc)
    real = proc.arrow_schema  # type: ignore[attr-defined]
    monkeypatch.setattr(
        proc, "arrow_schema", lambda n: real(n).with_metadata({b"schema_version": b"test"})
    )
    assert len(_recomputed(_run(out, spec, disc))) == 24


def test_the_implementation_hash_covers_every_module_that_shapes_the_output() -> None:
    files = {Path(f).name for f in proc.implementation_files()}
    for name in ("optionmetrics.py", "optionmetrics_process.py", "quality.py",
                 "contracts.py", "schema.py", "calendar.py", "store.py", "hashing.py"):  # fmt: skip
        assert name in files, name


def test_reprocessing_the_previous_month_invalidates_the_next_boundary_check(
    tmp_path: Path,
) -> None:
    """March's boundary report depends on February's optionid terms. When February is
    re-downloaded with changed terms for an optionid that also trades in March, March must be
    recomputed and must report the change; it must not keep its stale count."""
    db = t.StreamingFake(t._big_db())
    feb = [dict(r, date=date(2023, 2, 15)) for r in db.tables["opprcd2023"]
           if r["date"] == date(2023, 3, 13)]  # fmt: skip
    db.tables["opprcd2023"] += feb
    db.tables["secprd"] += [dict(r, date=date(2023, 2, 15)) for r in db.tables["secprd"]
                            if r["date"] == date(2023, 3, 13)]  # fmt: skip
    out, disc, spec = t._setup(tmp_path, db)
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    _run(out, spec, disc)
    months = acq._read_json(out / "normalized" / "manifest.json")["months"]
    assert months["2023-03"]["optionid_terms_changed_at_month_start"] == 0
    for r in db.tables["opprcd2023"]:
        if r["date"] == date(2023, 2, 15) and r["optionid"] == 10_000:
            r["contract_size"] = 104  # a deliverable adjustment in February only
    _redownload(db, out, spec, disc, "option_price/2023-02")
    again = _run(out, spec, disc)
    assert "2023-03" in _recomputed(again)
    months = acq._read_json(out / "normalized" / "manifest.json")["months"]
    assert months["2023-03"]["optionid_terms_changed_at_month_start"] == 1


# --------------------------------------------------------------------- C. locks and commits
_HOLDER = """
import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR)
fcntl.flock(fd, fcntl.LOCK_EX)
open(sys.argv[2], "w").close()
time.sleep(30)
"""


def test_a_live_lock_whose_pid_is_not_yet_written_is_not_taken_as_stale(
    tmp_path: Path,
) -> None:
    """A starting download holds the lock but has not yet written its pid (the file is
    empty). A second download must refuse, not delete the lock and run concurrently."""
    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    base = out / "full"
    base.mkdir(parents=True)
    ready = tmp_path / "ready"
    holder = subprocess.Popen([sys.executable, "-c", _HOLDER, str(base / ".download.lock"),
                               str(ready)])  # fmt: skip
    try:
        while not ready.exists():
            time.sleep(0.05)
        assert (base / ".download.lock").read_text() == ""
        with pytest.raises(acq.AcquisitionError, match="another download"):
            acq.download(db, out, spec, disc, "full", config=t._cfg())
        assert not list(base.rglob("*.parquet"))
    finally:
        holder.kill()
        holder.wait()


def test_a_dead_holders_lock_with_a_reused_pid_is_recovered(tmp_path: Path) -> None:
    """The lock file names a pid that now belongs to an unrelated live process (pid reuse);
    the holder itself is dead, so the lock is free and the download proceeds."""
    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    base = out / "sample"
    base.mkdir(parents=True)
    (base / ".download.lock").write_text(str(os.getppid()))  # alive, but holds nothing
    acq.download(db, out, spec, disc, "sample", config=t._cfg())
    assert acq.verify(out, spec, disc, "sample") == []


def test_a_crash_between_finalizing_a_part_and_the_manifest_update_resumes(
    tmp_path: Path, monkeypatch: Any
) -> None:
    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    real = acq._write_json
    calls = {"n": 0}

    def crash_on_second_manifest_write(p: Path, obj: Any) -> None:
        if p.name == "manifest.json" and len(obj.get("parts", {})) == 2:
            calls["n"] += 1
            raise KeyboardInterrupt("simulated kill after os.replace, before the manifest")
        real(p, obj)

    monkeypatch.setattr(acq, "_write_json", crash_on_second_manifest_write)
    with pytest.raises(KeyboardInterrupt):
        acq.download(db, out, spec, disc, "full", config=t._cfg())
    monkeypatch.setattr(acq, "_write_json", real)
    log: list[str] = []
    acq.download(db, out, spec, disc, "full", config=t._cfg(), log=log)
    assert calls["n"] == 1
    assert any("interrupted commit" in x for x in log)
    assert acq.verify(out, spec, disc, "full", deep=True) == []


def test_an_interrupted_commit_whose_file_changed_is_quarantined_not_trusted(
    tmp_path: Path, monkeypatch: Any
) -> None:
    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    real = acq._write_json

    def crash(p: Path, obj: Any) -> None:
        if p.name == "manifest.json" and len(obj.get("parts", {})) == 2:
            raise KeyboardInterrupt
        real(p, obj)

    monkeypatch.setattr(acq, "_write_json", crash)
    with pytest.raises(KeyboardInterrupt):
        acq.download(db, out, spec, disc, "full", config=t._cfg())
    monkeypatch.setattr(acq, "_write_json", real)
    m = acq._read_json(acq._manifest_path(out, "full"))
    (key,) = set(m.get("pending", {}))
    victim = out / "full" / f"{key}.parquet"
    victim.write_bytes(victim.read_bytes()[:-20] + b"\0" * 20)  # damaged after the crash
    log: list[str] = []
    acq.download(db, out, spec, disc, "full", config=t._cfg(), log=log)
    assert any("quarantine" in x for x in log)
    assert list((out / "full" / "quarantine").rglob("*.parquet"))
    assert acq.verify(out, spec, disc, "full", deep=True) == []


def test_orphaned_and_corrupted_parts_are_refused_then_recovered_explicitly(
    tmp_path: Path,
) -> None:
    db, out, disc, spec = _setup_full(tmp_path)
    m = acq._read_json(acq._manifest_path(out, "full"))
    # an orphan: a planned file with no manifest entry and no pending commit
    orphan_key = "option_price/2023-05"
    del m["parts"][orphan_key]
    acq._write_json(acq._manifest_path(out, "full"), m)
    # a corrupted recorded part
    bad = out / "full" / "option_price" / "2023-03.parquet"
    bad.write_bytes(bad.read_bytes()[:-30] + b"\1" * 30)
    # a foreign file
    (out / "full" / "option_price" / "copy.parquet").write_bytes(b"PAR1")
    with pytest.raises(acq.AcquisitionError, match="recover"):
        acq.download(db, out, spec, disc, "full", config=t._cfg())
    report = acq.recover(out, spec, disc, "full", by="test", reason="simulated damage")
    assert sorted(report["quarantined"]) == sorted(
        ["option_price/2023-03.parquet", "option_price/2023-05.parquet",
         "option_price/copy.parquet"]
    )  # fmt: skip
    rec = acq._read_json(acq._manifest_path(out, "full"))["recoveries"]
    assert rec[-1]["by"] == "test"
    assert rec[-1]["quarantined"] == report["quarantined"]
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    assert acq.verify(out, spec, disc, "full", deep=True) == []
    q = list((out / "full" / "quarantine").rglob("*.parquet"))
    assert len(q) == 3  # nothing deleted


def test_recovery_refuses_while_a_download_holds_the_lock(tmp_path: Path) -> None:
    _db, out, disc, spec = _setup_full(tmp_path)
    ready = tmp_path / "ready"
    holder = subprocess.Popen([sys.executable, "-c", _HOLDER,
                               str(out / "full" / ".download.lock"), str(ready)])  # fmt: skip
    try:
        while not ready.exists():
            time.sleep(0.05)
        with pytest.raises(acq.AcquisitionError, match="another download"):
            acq.recover(out, spec, disc, "full", by="test", reason="should not run")
        assert any("running" in p for p in acq.verify(out, spec, disc, "full"))
    finally:
        holder.kill()
        holder.wait()


def test_duplicate_keys_are_found_across_chunks_with_bounded_key_storage(
    tmp_path: Path,
) -> None:
    """Duplicates in different chunks are found; keys equal in one column only are not."""
    db = t.StreamingFake(t._big_db())
    rows = db.tables["opprcd2023"]
    rows.append(dict(rows[0]))  # an exact duplicate (optionid, date), in a later chunk
    out, disc, spec = t._setup(tmp_path, db)
    with pytest.raises(acq.AcquisitionError, match="1 duplicate"):
        acq.download(db, out, spec, disc, "full", config=t._cfg(chunk_rows=7))
    rows.pop()
    rows.append(dict(rows[0], date=date(2023, 3, 20)))  # same optionid, another date
    rows.append(dict(rows[0], optionid=99_999))  # same date, another optionid
    db.tables["secprd"] += [dict(r, date=date(2023, 3, 20)) for r in db.tables["secprd"][:3]]
    out2, disc2, spec2 = t._setup(tmp_path / "b", db)
    acq.download(db, out2, spec2, disc2, "full", config=t._cfg(chunk_rows=7))
    assert acq.verify(out2, spec2, disc2, "full") == []
    assert acq.UNIQUE_KEY_BYTES_PER_ROW <= 16


# ------------------------------------------------------- contract identity across months
def test_contract_identity_is_continuous_across_months_and_breaks_on_a_term_change(
    tmp_path: Path,
) -> None:
    db = t.StreamingFake(t._big_db())
    base_rows = [r for r in db.tables["opprcd2023"] if r["date"] == date(2023, 3, 13)]
    db.tables["opprcd2023"] += [dict(r, date=date(2023, 2, 15)) for r in base_rows]
    db.tables["secprd"] += [dict(r, date=date(2023, 2, 15)) for r in db.tables["secprd"]
                            if r["date"] == date(2023, 3, 13)]  # fmt: skip
    for r in db.tables["opprcd2023"]:  # a multiplier change of one optionid in March
        if r["optionid"] == 10_001 and r["date"].month == 3:
            r["contract_size"] = 104
    out, disc, spec = t._setup(tmp_path, db)
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    _run(out, spec, disc)
    q = out / "normalized" / "option_quotes"
    feb, mar = (pq.read_table(q / f"2023-0{m}.parquet").to_pylist() for m in (2, 3))
    ids: dict[tuple[str, float], dict[str, str]] = {}
    for month, rows in (("feb", feb), ("mar", mar)):
        for r in rows:  # optionid 10_001 is the SPY 401 call
            ids.setdefault((r["occ_symbol"], r["strike"]), {})[month] = r["contract_id"]
    changed = [k for k in ids if k[0].startswith("SPY") and k[1] == 401.0]
    assert len(changed) == 1
    same = [v for k, v in ids.items() if k not in changed and len(v) == 2]
    assert same
    assert all(v["feb"] == v["mar"] for v in same)
    assert ids[changed[0]]["feb"] != ids[changed[0]]["mar"]
    months = acq._read_json(out / "normalized" / "manifest.json")["months"]
    assert months["2023-03"]["optionid_terms_changed_at_month_start"] == 1


def test_processing_records_every_input_it_depends_on(tmp_path: Path) -> None:
    _db, out, disc, spec = _setup_full(tmp_path)
    _run(out, spec, disc)
    ent = acq._read_json(out / "normalized" / "manifest.json")["months"]["2023-03"]
    deps = ent["dependencies"]
    for key in ("option_price/2023-03", "security_price/2023", "option_info/all",
                "distribution/2023"):  # fmt: skip
        assert key in deps["inputs"], key
    need = (
        "spec_sha256",
        "discovery_sha256",
        "secids",
        "dataset_id",
        "provenance",
        "schemas_sha256",
        "implementation_sha256",
        "previous_month_terms_sha256",
    )
    for k in need:
        assert k in deps, k
    json.dumps(deps)
