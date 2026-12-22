"""Dataset manifests and fingerprints (Phase 4).

A manifest describes one dataset as stored: its licence as registered, its provenance, the
schema version, every file with its SHA-256 and row count, coverage (underlyings, first and
last trade dates, sessions), and a row-level fingerprint.

The fingerprint is order-independent: the SHA-256 of the sorted per-row payload hashes
(ingestion time excluded). It changes if any row is added, removed or altered, and not if the
same rows are written in a different order or file split. It is the ``dataset_fingerprint`` a
holdout lock binds to (:class:`amopt.validation.governance.HoldoutLock`), so a lock made for
one vintage of the data cannot open another.

Manifests are written once (the writer refuses to overwrite) and can be re-verified against the
store with :func:`verify_manifest`.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from amopt.core.hashing import canonical_sha256, file_sha256
from amopt.data.schema import SCHEMA_VERSION
from amopt.data.store import PARTITIONS, ParquetStore, row_hash

__all__ = [
    "DatasetManifest",
    "ManifestError",
    "build_manifest",
    "verify_manifest",
    "write_manifest",
]


class ManifestError(RuntimeError):
    pass


@dataclass(frozen=True)
class DatasetManifest:
    dataset_id: str
    schema_version: str
    provenance: str
    licence: dict[str, Any]
    created_utc: str
    fingerprint: str
    tables: dict[str, dict[str, Any]]  # table -> {rows, fingerprint, files: {relpath: sha}}
    coverage: dict[str, Any] = field(default_factory=dict)


def _table_fingerprint(files: list[Path]) -> tuple[str, int]:
    hashes: list[str] = []
    for f in files:
        hashes.extend(row_hash(r) for r in pq.read_table(f, partitioning=None).to_pylist())
    return canonical_sha256(sorted(hashes)), len(hashes)


def build_manifest(
    store: ParquetStore, dataset_id: str, created: datetime | None = None
) -> DatasetManifest:
    lic = store.registry.get(dataset_id)
    if lic is None:
        raise ManifestError(f"dataset {dataset_id!r} is not registered")
    tables: dict[str, dict[str, Any]] = {}
    underlyings: set[str] = set()
    dates: set[str] = set()
    for table in PARTITIONS:
        files = store.files(table, dataset_id)
        if not files:
            continue
        fp, n = _table_fingerprint(files)
        tables[table] = {
            "rows": n,
            "fingerprint": fp,
            "files": {str(f.relative_to(store.root)): file_sha256(f) for f in files},
        }
        for f in files:
            parts = dict(p.split("=", 1) for p in f.relative_to(store.root / table).parts[:-1])
            if "underlying" in parts:
                underlyings.add(parts["underlying"])
            if "trade_date" in parts:
                dates.add(parts["trade_date"])
    if not tables:
        raise ManifestError(f"dataset {dataset_id!r} has no stored rows")
    fingerprint = canonical_sha256({t: v["fingerprint"] for t, v in sorted(tables.items())})
    return DatasetManifest(
        dataset_id=dataset_id,
        schema_version=SCHEMA_VERSION,
        provenance=lic.provenance or "unknown",
        licence={
            "branch": lic.branch,
            "source": lic.source,
            "licence": lic.licence,
            "permitted": sorted(p.value for p in lic.permitted),
            "status": lic.status,
            "retain_until": lic.retain_until.isoformat() if lic.retain_until else None,
        },
        created_utc=(created or datetime.now(UTC)).isoformat(),
        fingerprint=fingerprint,
        tables=tables,
        coverage={
            "underlyings": sorted(underlyings),
            "first_trade_date": min(dates) if dates else None,
            "last_trade_date": max(dates) if dates else None,
            "trade_dates": len(dates),
        },
    )


def write_manifest(m: DatasetManifest, path: Path) -> Path:
    if path.exists():
        raise ManifestError(f"{path} exists; manifests are written once")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(m), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def verify_manifest(store: ParquetStore, path: Path) -> DatasetManifest:
    """Recompute files and fingerprints; raise ManifestError on any difference."""
    d = json.loads(path.read_text(encoding="utf-8"))
    m = DatasetManifest(**d)
    now = build_manifest(store, m.dataset_id, datetime.fromisoformat(m.created_utc))
    for t, v in m.tables.items():
        cur = now.tables.get(t)
        if cur is None:
            raise ManifestError(f"table {t} is missing from the store")
        if cur["files"] != v["files"]:
            raise ManifestError(f"table {t}: files differ from the manifest")
        if cur["fingerprint"] != v["fingerprint"]:
            raise ManifestError(f"table {t}: row fingerprint differs")
    if set(now.tables) != set(m.tables):
        raise ManifestError(f"tables differ: {sorted(set(now.tables) ^ set(m.tables))}")
    if now.fingerprint != m.fingerprint:
        raise ManifestError("dataset fingerprint differs")
    return m
