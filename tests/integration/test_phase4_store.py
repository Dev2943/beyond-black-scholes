"""Phase 4: Parquet store guarantees, manifests and fingerprints (synthetic data only)."""

from __future__ import annotations

import subprocess
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from amopt.data.calendar import TradingCalendar
from amopt.data.datasets import ManifestError, build_manifest, verify_manifest, write_manifest
from amopt.data.licensing import LicenceError, load_registry
from amopt.data.schema import Provenance
from amopt.data.store import ParquetStore
from amopt.validation.synthetic_chains import SyntheticChains, generate

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = load_registry(ROOT / "data" / "licences.toml")


def CLOCK() -> datetime:
    return datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def syn() -> SyntheticChains:
    return generate(calendar=TradingCalendar())


def _store(root: Path) -> ParquetStore:
    return ParquetStore(root, REGISTRY, clock=CLOCK)


def test_round_trip_preserves_every_field(tmp_path: Path, syn: SyntheticChains) -> None:
    st = _store(tmp_path)
    (w,) = st.write("option_quotes", syn.quotes)
    assert (w.written, w.duplicates, w.conflicts) == (len(syn.quotes), 0, [])
    back = {(q.snapshot_id, q.contract_id): q for q in st.read("option_quotes")}
    for q in syn.quotes:
        got = back[(q.snapshot_id, q.contract_id)]
        assert got == replace(q, ingested_ts=CLOCK())
        assert type(got.right) is type(q.right)  # enums restored, not plain strings
        assert type(got.exercise) is type(q.exercise)
    for table, rows in (("underlying_quotes", syn.underlyings), ("dividends", syn.dividends),
                        ("rates", syn.rates)):  # fmt: skip
        st.write(table, rows)
        back_rows = st.read(table)
        assert len(back_rows) == len(rows)
        for r in rows:
            assert replace(r, ingested_ts=CLOCK()) in back_rows


def test_duplicates_are_skipped_and_conflicts_refused(tmp_path: Path, syn: SyntheticChains) -> None:
    st = _store(tmp_path)
    st.write("option_quotes", syn.quotes)
    (again,) = st.write("option_quotes", syn.quotes)
    assert (again.written, again.duplicates) == (0, len(syn.quotes))
    changed = replace(syn.quotes[0], bid=(syn.quotes[0].bid or 0) + 0.01)
    (w,) = st.write("option_quotes", [changed])
    assert w.written == 0
    assert len(w.conflicts) == 1
    assert len(st.read("option_quotes")) == len(syn.quotes)  # nothing overwritten
    fix = replace(changed, revised_ts=CLOCK(), supersedes=f"{changed.snapshot_id}:x")
    (w2,) = st.write("option_quotes", [fix])  # a correction is a new row
    assert w2.written == 1


def test_provenance_cannot_cross_datasets(tmp_path: Path, syn: SyntheticChains) -> None:
    st = _store(tmp_path)
    as_observed = replace(syn.quotes[0], provenance=Provenance.OBSERVED)
    with pytest.raises(LicenceError, match="provenance"):
        st.write("option_quotes", [as_observed])
    into_vendor = replace(syn.quotes[0], dataset_id="massive_options")
    with pytest.raises(LicenceError, match="not_approved"):
        st.write("option_quotes", [into_vendor])
    unknown = replace(syn.quotes[0], dataset_id="nobody")
    with pytest.raises(LicenceError, match="not registered"):
        st.write("option_quotes", [unknown])


def test_unignored_paths_in_a_git_tree_need_commit_permission(
    tmp_path: Path, syn: SyntheticChains
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / ".gitignore").write_text("ignored/\n")
    reg = dict(REGISTRY)
    base = REGISTRY["synthetic_chains"]
    no_commit = frozenset(p for p in base.permitted if p.value != "commit_to_git")
    reg["observed_test"] = replace(base, dataset_id="observed_test", permitted=no_commit)
    row = replace(syn.quotes[0], dataset_id="observed_test")
    with pytest.raises(LicenceError, match="git work tree"):
        ParquetStore(repo / "data", reg, clock=CLOCK).write("option_quotes", [row])
    (w,) = ParquetStore(repo / "ignored", reg, clock=CLOCK).write("option_quotes", [row])
    assert w.written == 1


def test_files_are_content_addressed_and_never_rewritten(tmp_path: Path,
                                                         syn: SyntheticChains) -> None:  # fmt: skip
    from amopt.core.hashing import file_sha256

    st = _store(tmp_path / "a")
    first = [q for q in syn.quotes if q.trade_date == syn.sessions[0] and q.underlying == "SPY"]
    (w,) = st.write("option_quotes", first[:5])
    (f,) = w.files
    sha = file_sha256(f)
    (w_other,) = _store(tmp_path / "b").write("option_quotes", first[:5])
    assert w_other.files[0].name == f.name  # same rows, same content address
    (w2,) = st.write("option_quotes", first[5:])  # same partition, new rows
    assert len(w2.files) == 1
    assert w2.files[0] != f
    assert file_sha256(f) == sha  # the earlier file is untouched
    assert len(list(f.parent.glob("part-*.parquet"))) == 2


def test_partition_pruning(tmp_path: Path, syn: SyntheticChains) -> None:
    st = _store(tmp_path)
    st.write("option_quotes", syn.quotes)
    d1, d2 = syn.sessions[1], syn.sessions[2]
    files = st.files("option_quotes", "synthetic_chains", {"underlying": "SPY",
                                                           "trade_date": (d1, d2)})  # fmt: skip
    assert len(files) == 2
    rows = st.read_rows("option_quotes", where={"underlying": "SPY", "trade_date": (d1, d2)},
                        columns=["snapshot_id", "contract_id", "bid"],
                        filters=[("bid", ">", 5.0)])  # fmt: skip
    assert rows
    assert all(r["bid"] > 5.0 for r in rows)
    assert set(rows[0]) == {"snapshot_id", "contract_id", "bid"}


def test_manifest_fingerprint_and_tamper_detection(tmp_path: Path, syn: SyntheticChains) -> None:
    a, b = _store(tmp_path / "a"), _store(tmp_path / "b")
    a.write("option_quotes", syn.quotes)
    half = len(syn.quotes) // 2
    b.write("option_quotes", syn.quotes[half:])  # same rows, other order and file split
    b.write("option_quotes", syn.quotes[:half])
    assert build_manifest(a, "synthetic_chains").fingerprint == build_manifest(
        b, "synthetic_chains").fingerprint  # fmt: skip
    m = build_manifest(a, "synthetic_chains", datetime(2026, 12, 22, tzinfo=UTC))
    path = write_manifest(m, tmp_path / "manifest.json")
    with pytest.raises(ManifestError, match="written once"):
        write_manifest(m, path)
    assert verify_manifest(a, path).fingerprint == m.fingerprint
    assert m.coverage["underlyings"] == ["SPX", "SPY"]
    assert m.licence["status"] == "available"
    a.write("option_quotes", [replace(syn.quotes[0], snapshot_id="extra")])
    with pytest.raises(ManifestError):
        verify_manifest(a, path)


def test_holdout_lock_binds_to_the_dataset_manifest(tmp_path: Path, syn: SyntheticChains) -> None:
    """Phase 2V governance on Phase 4 data: the holdout definition names the manifest
    fingerprint, so a different vintage of the data cannot be evaluated under the lock."""
    from amopt.validation.governance import (
        HoldoutAccessError,
        HoldoutGuard,
        HoldoutLock,
        Preregistration,
        Registry,
    )

    st = _store(tmp_path / "s")
    st.write("option_quotes", syn.quotes)
    fp = build_manifest(st, "synthetic_chains").fingerprint
    reg = Registry(tmp_path / "registry.jsonl")
    p = Preregistration.from_toml(ROOT / "configs" / "phase2v" / "example_registration.toml")
    reg.register(p)
    lock = HoldoutLock(tmp_path / "lock.json", reg)
    dates = [s.isoformat() for s in syn.sessions]
    lock.create(p.experiment_id, {"dates": dates[-1:], "dataset_fingerprint": fp}, p.sha256)
    assert HoldoutGuard(dates, fp, lock).development_mask().tolist() == [True] * 3 + [False]
    st.write("option_quotes", [replace(syn.quotes[0], snapshot_id="new-vintage")])
    fp2 = build_manifest(st, "synthetic_chains").fingerprint
    with pytest.raises(HoldoutAccessError):
        HoldoutGuard(dates, fp2, lock).development_mask()
