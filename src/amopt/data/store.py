"""Parquet storage for the market-data tables (Phase 4).

Layout (Hive-style directories, one immutable file per write)::

    <root>/<table>/dataset_id=<id>/underlying=<u>/trade_date=<YYYY-MM-DD>/part-<sha>.parquet

Partition keys per table are in :data:`PARTITIONS`. Queries prune on the directory names first
and then read only the requested columns of the remaining files, with row filters pushed down
to the Parquet reader.

Guarantees enforced on every write:

* licensing: the dataset must be registered and ``available`` for research
  (:func:`amopt.data.licensing.require_use`); writing under a git work tree into a path that
  git does not ignore additionally requires the ``commit_to_git`` permission;
* provenance: every row's ``provenance`` must equal the registered provenance of its dataset,
  so synthetic or sample rows cannot enter an observed dataset (or the reverse);
* immutability: files are never overwritten; the file name is the hash of its content;
* deduplication: rows whose key (:data:`KEYS`) is already stored are skipped when identical
  and reported as conflicts (and not written) when they differ. A vendor correction is a new
  row with ``revised_ts`` and ``supersedes``, never an overwrite.

``ingested_ts`` is set by the store (the writer's clock), never by an adapter.
"""

from __future__ import annotations

import subprocess
import typing
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, fields
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from amopt.core.hashing import canonical_sha256
from amopt.data.licensing import DatasetLicence, LicenceError, Purpose, require_use
from amopt.data.schema import SCHEMA_VERSION, TABLES, Provenance, from_row, to_row

__all__ = [
    "KEYS",
    "PARTITIONS",
    "ParquetStore",
    "StoreError",
    "WriteResult",
    "arrow_schema",
    "row_hash",
]

PARTITIONS: dict[str, tuple[str, ...]] = {
    "option_quotes": ("underlying", "trade_date"),
    "underlying_quotes": ("underlying", "trade_date"),
    "rejections": ("underlying", "trade_date"),
    "dividends": ("underlying",),
    "corporate_actions": ("underlying",),
    "rates": ("curve_date",),
    "vendor_analytics": ("kind", "underlying"),
}
KEYS: dict[str, tuple[str, ...]] = {
    "option_quotes": ("snapshot_id", "contract_id", "revised_ts"),
    "underlying_quotes": ("snapshot_id", "underlying"),
    "rejections": ("snapshot_id", "contract_id", "reason"),
    "dividends": ("dividend_id", "status", "revised_ts"),
    "corporate_actions": ("action_id",),
    "rates": ("curve_id", "tenor_years"),
    "vendor_analytics": ("calculated_by", "kind", "underlying", "as_of", "key"),
}
_NOT_PAYLOAD = frozenset({"ingested_ts"})


class StoreError(RuntimeError):
    pass


def _arrow_type(tp: Any) -> tuple[Any, bool]:
    nullable = False
    args = typing.get_args(tp)
    if args and type(None) in args:
        nullable = True
        (tp,) = [a for a in args if a is not type(None)]
    if tp is bool:
        return pa.bool_(), nullable
    if tp is int:
        return pa.int64(), nullable
    if tp is float:
        return pa.float64(), nullable
    if tp is datetime:
        return pa.timestamp("us", tz="UTC"), nullable
    if tp is date:
        return pa.date32(), nullable
    if tp is str or (isinstance(tp, type) and issubclass(tp, str)):
        return pa.string(), nullable
    raise TypeError(f"no Arrow type for {tp!r}")


def arrow_schema(table: str) -> Any:
    cls = TABLES[table]
    hints = typing.get_type_hints(cls)
    cols = []
    for f in fields(cls):
        t, nullable = _arrow_type(hints[f.name])
        cols.append(pa.field(f.name, t, nullable=nullable))
    return pa.schema(cols, metadata={"amopt_schema": SCHEMA_VERSION, "table": table})


def _key(row: Mapping[str, Any], cols: Sequence[str]) -> str:
    return canonical_sha256([_jsonable(row.get(c)) for c in cols])


def _jsonable(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.astimezone(UTC).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def row_hash(row: Mapping[str, Any]) -> str:
    """Hash of a stored row's payload (everything except ingestion time)."""
    return canonical_sha256(
        {k: _jsonable(v) for k, v in sorted(row.items()) if k not in _NOT_PAYLOAD}
    )


@dataclass
class WriteResult:
    table: str
    dataset_id: str
    files: list[Path] = field(default_factory=list)
    written: int = 0
    duplicates: int = 0
    conflicts: list[dict[str, Any]] = field(default_factory=list)


def _git_ignored(path: Path) -> bool | None:
    """True/False if ``path`` is in a git work tree (ignored or not); None outside git."""
    probe = path if path.exists() else path.parent
    while not probe.exists():
        probe = probe.parent
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=probe,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except OSError:
        return None
    if top.returncode != 0:
        return None
    res = subprocess.run(
        ["git", "check-ignore", "-q", str(path)], cwd=top.stdout.strip(), check=False, timeout=10
    )
    return res.returncode == 0


class ParquetStore:
    def __init__(
        self,
        root: Path,
        registry: Mapping[str, DatasetLicence],
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.root = Path(root)
        self.registry = dict(registry)
        self.clock = clock or (lambda: datetime.now(UTC))

    # ------------------------------------------------------------------ paths
    def _partition_dir(self, table: str, dataset_id: str, row: Mapping[str, Any]) -> Path:
        d = self.root / table / f"dataset_id={dataset_id}"
        for c in PARTITIONS[table]:
            d = d / f"{c}={_jsonable(row[c])}"
        return d

    def files(
        self, table: str, dataset_id: str | None = None, where: Mapping[str, Any] | None = None
    ) -> list[Path]:
        """Parquet files of a table, pruned by directory names (``where``: partition values;
        ``trade_date`` / ``curve_date`` may be a (start, end) tuple)."""
        base = self.root / table
        if not base.exists():
            return []
        out = []
        for f in sorted(base.rglob("part-*.parquet")):
            parts = dict(p.split("=", 1) for p in f.relative_to(base).parts[:-1])
            if dataset_id is not None and parts.get("dataset_id") != dataset_id:
                continue
            if where and not all(_match(parts.get(k), v) for k, v in where.items()):
                continue
            out.append(f)
        return out

    # ------------------------------------------------------------------ guards
    def _licence(self, dataset_id: str, partition: Path) -> DatasetLicence:
        lic = require_use(self.registry, dataset_id, Purpose.RESEARCH)
        if lic.provenance is None:
            raise LicenceError(f"dataset {dataset_id!r} has no registered provenance")
        ignored = _git_ignored(partition)
        if ignored is False and Purpose.COMMIT_TO_GIT not in lic.permitted:
            raise LicenceError(
                f"{partition} is inside the git work tree and not ignored, and "
                f"{dataset_id!r} may not be committed ({lic.licence})"
            )
        return lic

    # ------------------------------------------------------------------ write
    def write(self, table: str, records: Iterable[Any]) -> list[WriteResult]:
        """Write records (schema dataclasses) of one table; one result per dataset."""
        rows: dict[str, list[dict[str, Any]]] = {}
        for rec in records:
            if not isinstance(rec, TABLES[table]):
                raise TypeError(f"{type(rec).__name__} is not a {table} record")
            row = to_row(rec)
            rows.setdefault(row["dataset_id"], []).append(row)
        return [self._write_dataset(table, ds, rs) for ds, rs in sorted(rows.items())]

    def _write_dataset(
        self, table: str, dataset_id: str, rows: list[dict[str, Any]]
    ) -> WriteResult:
        res = WriteResult(table, dataset_id)
        groups: dict[Path, list[dict[str, Any]]] = {}
        for r in rows:
            groups.setdefault(self._partition_dir(table, dataset_id, r), []).append(r)
        now = self.clock()
        schema = arrow_schema(table)
        for part, prow in sorted(groups.items()):
            lic = self._licence(dataset_id, part)
            for r in prow:
                if r["provenance"] != lic.provenance:
                    raise LicenceError(
                        f"row provenance {r['provenance']!r} differs from dataset "
                        f"{dataset_id!r} provenance {lic.provenance!r}"
                    )
            existing = self._existing(table, part)
            new: list[dict[str, Any]] = []
            batch: dict[str, str] = {}
            for r in prow:
                k = _key(r, KEYS[table])
                h = row_hash(r)
                prior = existing.get(k) or batch.get(k)
                if prior is None:
                    batch[k] = h
                    if "ingested_ts" in r and r["ingested_ts"] is None:
                        r = {**r, "ingested_ts": now}
                    new.append(r)
                elif prior == h:
                    res.duplicates += 1
                else:
                    res.conflicts.append({c: _jsonable(r.get(c)) for c in KEYS[table]})
            if not new:
                continue
            tbl = pa.Table.from_pylist(new, schema=schema)
            part.mkdir(parents=True, exist_ok=True)
            digest = canonical_sha256(sorted(row_hash(r) for r in new))[:20]
            path = part / f"part-{digest}.parquet"
            if path.exists():
                raise StoreError(f"{path} exists (content-addressed files are never rewritten)")
            tmp = path.with_suffix(".tmp")
            pq.write_table(tbl, tmp, compression="zstd")
            tmp.rename(path)
            res.files.append(path)
            res.written += len(new)
        return res

    def _existing(self, table: str, part: Path) -> dict[str, str]:
        out: dict[str, str] = {}
        if not part.exists():
            return out
        for f in sorted(part.glob("part-*.parquet")):
            for r in pq.read_table(f, partitioning=None).to_pylist():
                out[_key(r, KEYS[table])] = row_hash(r)
        return out

    # ------------------------------------------------------------------ read
    def read_rows(
        self,
        table: str,
        *,
        dataset_id: str | None = None,
        where: Mapping[str, Any] | None = None,
        columns: Sequence[str] | None = None,
        filters: list[tuple[str, str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        """Rows as dicts, sorted by the table key for a deterministic order."""
        out: list[dict[str, Any]] = []
        for f in self.files(table, dataset_id, where):
            t = pq.read_table(
                f,
                columns=list(columns) if columns else None,
                filters=filters or None,
                partitioning=None,  # the directory names are pruned above, not re-read as columns
            )
            out.extend(t.to_pylist())
        keys = [c for c in KEYS[table] if columns is None or c in columns]
        out.sort(key=lambda r: tuple(str(_jsonable(r.get(c))) for c in keys))
        return out

    def read(self, table: str, **kw: Any) -> list[Any]:
        """Validated records (schema dataclasses)."""
        rows = self.read_rows(table, **kw)
        return [from_row(table, _restore(table, r)) for r in rows]


def _restore(table: str, r: dict[str, Any]) -> dict[str, Any]:
    if "provenance" in r:
        r = {**r, "provenance": Provenance(r["provenance"])}
    return r


def _match(have: str | None, want: Any) -> bool:
    if have is None:
        return False
    if isinstance(want, tuple):
        lo, hi = (None if w is None else _jsonable(w) for w in want)
        return (lo is None or have >= lo) and (hi is None or have <= hi)
    return have == str(_jsonable(want))
