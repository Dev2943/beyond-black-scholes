"""Controls for acquiring the OptionMetrics IvyDB US subset from WRDS (Phase 5 review).

The WRDS client runs only on the user's machine (``scripts/wrds/optionmetrics_pull.py``); this
module holds everything that can be tested offline, behind a small :class:`Connection`
protocol that a fake implements in the tests. Every stage refuses to run when an earlier one
did not succeed, and records what it did so the next stage can check it:

1. **discover** maps ``optionm`` tables to datasets, checks the mapped columns on EVERY table
   the research years need (not only the latest annual table) and the year coverage. Only a
   fully successful run writes ``discovery.json``; a failed run deletes any stale manifest and
   writes a local diagnostic report instead. A manifest is *current* only for the adapter's
   exact column mapping (``COLUMNS_SHA256``), the requested years and 30 days.
2. **secids** writes the Security_Name candidates for the tickers; ``secids.json`` (written by
   the user) is accepted only if every secid appears among those candidates for its ticker.
3. **estimate** counts the rows of every part of the full request, auxiliary tables included,
   and coverage per secid; it is bound to the dataset specification's hash.
4. **approve** binds the full acquisition to the reviewed specification: the user retypes the
   specification hash printed by ``estimate``. An empty marker file is refused.
5. **sample / full** download the planned parts. Sample and full use the same plan generator,
   so they have the same metadata dependencies (Option_Info and Security_Name included). Each
   part is written to a temporary file, checked (readable Parquet, row count, sha256) and
   renamed; the per-mode manifest is updated after every part. A rerun skips verified parts,
   removes temporary leftovers, and refuses files that are unknown, stale or corrupted.
6. **validate** checks the sample against its manifest, normalizes it with the adapter, and
   fails on missing files, zero normalized rows for a confirmed underlying, an ambiguous
   Option_Info, or an unconfirmed zero-curve unit. It writes a LOCAL diagnostic report (row
   level: may carry identifiers) and a SHAREABLE aggregate-only summary, which is scanned for
   identifiers before it is written.

Licensing has two layers. The tracked register ``data/licences.toml`` records what the
dataset's TERMS permit (``acquire_local``, ``research``, ``publish_aggregates`` for derived
results; never redistribution of rows). The PERSONAL authorization (who, when, the statement
confirmed, the retention deadline) is written by ``authorize`` to the git-ignored
``data/wrds/authorization.json`` and never to the tracked register. secids, sample and full need
both; full also needs a retention deadline that has not passed. The full acquisition is then
bound by ``approve`` to the specification, its estimate, the current discovery manifest and a
PASS validation of a sample drawn under them. Nothing here writes outside ``out``.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import resource
import shutil
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from amopt.data.adapters.optionmetrics import (
    COLUMNS_SHA256,
    DATASET,
    OptionIdMap,
    check_columns,
    normalize_distributions,
    normalize_option_prices,
    normalize_security_prices,
    normalize_zero_curve,
    option_info_by_secid,
)
from amopt.data.adapters.optionmetrics_sql import (
    coverage_sql,
    match_tables,
    pull_sql,
    secid_sql,
)
from amopt.data.adapters.wrds_stream import DEFAULT_CHUNK_ROWS, MAX_CHUNK_ROWS
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry
from amopt.data.licensing import LicenceError, Purpose, load_registry, require_use
from amopt.data.quality import screen
from amopt.data.schema import Provenance, UnderlyingQuote

__all__ = [
    "AUTH_STATEMENT",
    "DATASETS",
    "AcquisitionError",
    "AcquisitionSpec",
    "Connection",
    "DownloadConfig",
    "Part",
    "RetryPolicy",
    "StreamingConnection",
    "accept_reconciliation",
    "approve",
    "assert_shareable",
    "download",
    "estimate",
    "load_secids",
    "lookup_secids",
    "migrate_sample_v1",
    "plan",
    "reconcile",
    "record_authorization",
    "require_acquisition",
    "require_approval",
    "require_authorization",
    "require_discovery",
    "require_licence",
    "run_discovery",
    "validate_sample",
    "verify",
]

DATASETS = (
    "option_info",
    "security_name",
    "option_price",
    "security_price",
    "distribution",
    "zero_curve",
    "forward_price",
    "index_dividend",
    "volatility_surface",
    "historical_volatility",
)
UNDATED = ("option_info", "security_name")
ALLOWED_TICKERS = ("SPY", "SPX", "XSP", "QQQ", "IWM")
MAX_DISCOVERY_AGE = timedelta(days=30)
PARTITIONING = "v2:option_price=monthly,dated=annual"
MONTHLY = ("option_price",)


class AcquisitionError(RuntimeError):
    """A stage refused to run, or found a problem; the message says what to do."""


class Connection(Protocol):
    """What the stages need from a WRDS connection (the script wraps ``wrds.Connection``)."""

    def list_tables(self, library: str) -> list[str]: ...

    def describe_table(self, library: str, table: str) -> list[str]: ...

    def raw_sql(self, sql: str) -> pa.Table: ...


class StreamingConnection(Connection, Protocol):
    """A connection that can stream a result in chunks with ONE fixed Arrow schema (the WRDS
    adapter does this with a server-side cursor; see :mod:`amopt.data.adapters.wrds_stream`)."""

    def iter_sql(self, sql: str, chunk_rows: int) -> Iterator[pa.Table]: ...


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, default=str).encode()


def _file_sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_json(p: Path, obj: Any) -> None:
    """Atomic JSON write (temporary file, fsync, rename)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True, default=str)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, p)


def _read_json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise AcquisitionError(f"{p.name}: unreadable ({e.__class__.__name__})") from e


def _now() -> datetime:
    return datetime.now(UTC)


# ================================================================================= licensing
def require_licence(licences: Path, purpose: Purpose) -> None:
    """Refuse unless the tracked register ``data/licences.toml`` documents that the WRDS
    dataset's terms permit the purpose (dataset-level terms, not a personal authorization)."""
    try:
        require_use(load_registry(licences), DATASET, purpose)
    except LicenceError as e:
        raise AcquisitionError(f"licence check failed: {e}") from e


AUTH_STATEMENT = (
    "I hold an approved UMass Amherst WRDS account and I have read the WRDS Terms of Use and "
    "the WRDS Data Download and Analysis Policy. I authorize downloading OptionMetrics IvyDB "
    "US subsets to this machine for my own academic research, keeping the raw data private "
    "and deleting it when my affiliation ends. A full acquisition additionally needs my "
    "separate approval of an estimated, sample-validated specification"
)
AUTH_FILE = "authorization.json"


def record_authorization(
    out: Path, by: str, on: date, statement: str, *, retain_until: date | None = None
) -> Path:
    """Record the user's PERSONAL authorization in ``<out>/authorization.json``.

    ``out`` is the git-ignored ``data/wrds/`` folder: the authorization (name, date, statement,
    retention deadline) is personal and stays on the user's machine; the tracked register
    ``data/licences.toml`` only records what the dataset's terms permit. The statement is
    generic (it authorizes local research downloads, not a specification, which does not
    exist yet when this runs); the full acquisition is bound separately by :func:`approve`.
    Re-running replaces the record (e.g. to add ``retain_until``)."""
    if statement.strip() != AUTH_STATEMENT:
        raise AcquisitionError("the authorization statement was not confirmed verbatim")
    if not by.strip():
        raise AcquisitionError("the authorization needs your name")
    if retain_until is not None and retain_until < on:
        raise AcquisitionError("retain_until lies before the authorization date")
    p = out / AUTH_FILE
    _write_json(
        p,
        {
            "dataset": DATASET,
            "authorized_by": by.strip(),
            "authorized_on": on.isoformat(),
            "statement_sha256": _sha(AUTH_STATEMENT.encode()),
            "statement": AUTH_STATEMENT,
            "retain_until": retain_until.isoformat() if retain_until else None,
        },
    )
    return p


def require_authorization(
    out: Path, *, need_retention: bool = False, today: date | None = None
) -> dict[str, Any]:
    """The local authorization must exist, match the current statement and, for the full
    acquisition, carry a retention deadline that has not passed."""
    p = out / AUTH_FILE
    if not p.exists():
        raise AcquisitionError("no local authorization: run `authorize` first")
    a = _read_json(p)
    cur = _sha(AUTH_STATEMENT.encode())
    if (
        a.get("dataset") != DATASET
        or a.get("statement_sha256") != cur
        or _sha(str(a.get("statement", "")).encode()) != cur
    ):
        raise AcquisitionError("the local authorization is for another statement: re-authorize")
    ru = a.get("retain_until")
    if ru is not None and (today or date.today()) > date.fromisoformat(ru):
        raise AcquisitionError(f"the retention deadline {ru} has passed: delete the data")
    if need_retention and ru is None:
        raise AcquisitionError(
            "the full acquisition needs a retention deadline: re-run `authorize` with "
            "--retain-until YYYY-MM-DD (WRDS: delete when your affiliation ends)"
        )
    return dict(a)


def require_acquisition(licences: Path, out: Path, *, need_retention: bool = False) -> None:
    """Both the dataset terms (tracked register) and the personal authorization (local)."""
    require_licence(licences, Purpose.ACQUIRE_LOCAL)
    require_authorization(out, need_retention=need_retention)


# ================================================================================= discovery
def run_discovery(
    conn: Connection, out: Path, years: Sequence[int], *, now: datetime | None = None
) -> dict[str, Any]:
    """Discover tables and check columns on every table the years need. Returns the manifest;
    raises AcquisitionError (after writing ``discovery_failed.json``) if anything is wrong."""
    now = now or _now()
    out.mkdir(parents=True, exist_ok=True)
    for stale in ("discovery.json", "tables.json", "described_columns.json"):
        (out / stale).unlink(missing_ok=True)  # a failed run must not leave a usable mapping
    tables = match_tables(conn.list_tables("optionm"))
    problems: list[str] = []
    needed: dict[str, set[str]] = {}
    for ds in DATASETS:
        by_year = tables.get(ds, {})
        if not by_year:
            problems.append(f"{ds}: no table matched")
            continue
        if ds in UNDATED:
            if "all" not in by_year:
                problems.append(f"{ds}: expected one undated table, found {sorted(by_year)}")
                continue
            needed[ds] = {by_year["all"]}
            continue
        # the same rule as plan(): the year's own table, else an undated table
        chosen = {y: by_year.get(str(y)) or by_year.get("all") for y in years}
        missing_years = [y for y, t in chosen.items() if t is None]
        if missing_years:
            problems.append(f"{ds}: no table for {missing_years}")
        needed[ds] = {t for t in chosen.values() if t is not None}
    described: dict[str, list[str]] = {}
    for ds, names in sorted(needed.items()):
        for t in sorted(names):
            cols = [c.lower() for c in conn.describe_table("optionm", t)]
            described[t] = cols
            miss = check_columns(ds, cols)
            if miss:
                problems.append(f"{ds} ({t}): missing {miss}; available {cols}")
    op_years = sorted(int(y) for y in tables.get("option_price", {}) if y != "all")
    gaps = (
        [y for y in range(op_years[0], op_years[-1] + 1) if y not in op_years] if op_years else []
    )
    manifest = {
        "ok": not problems,
        "created_utc": now.isoformat(),
        "columns_sha256": COLUMNS_SHA256,
        "years": sorted(int(y) for y in years),
        "tables": tables,
        "described": described,
        "option_price_years_available": op_years,
        "option_price_year_gaps": gaps,
        "problems": problems,
    }
    if problems:
        _write_json(out / "discovery_failed.json", manifest)
        raise AcquisitionError(
            "discovery failed; nothing was written that later steps can use:\n  "
            + "\n  ".join(problems)
        )
    (out / "discovery_failed.json").unlink(missing_ok=True)
    _write_json(out / "discovery.json", manifest)
    return manifest


def require_discovery(
    out: Path, years: Sequence[int], *, now: datetime | None = None
) -> dict[str, Any]:
    p = out / "discovery.json"
    if not p.exists():
        raise AcquisitionError("no successful discovery manifest: run `discover`")
    m = _read_json(p)
    if not m.get("ok"):
        raise AcquisitionError("the discovery manifest records a failure: rerun `discover`")
    if m.get("columns_sha256") != COLUMNS_SHA256:
        raise AcquisitionError("the adapter's column mapping changed since discovery: rerun it")
    if not set(years) <= set(m.get("years", [])):
        raise AcquisitionError("discovery did not cover the requested years: rerun it")
    created = datetime.fromisoformat(m["created_utc"])
    if (now or _now()) - created > MAX_DISCOVERY_AGE:
        raise AcquisitionError("the discovery manifest is older than 30 days: rerun `discover`")
    return dict(m)


def discovery_sha(m: Mapping[str, Any]) -> str:
    return _sha(_canon({k: m[k] for k in ("columns_sha256", "tables", "described", "years")}))


# =================================================================================== secids
def lookup_secids(
    conn: Connection, out: Path, discovery: Mapping[str, Any], tickers: Sequence[str]
) -> pa.Table:
    for t in tickers:
        if t not in ALLOWED_TICKERS:
            raise AcquisitionError(f"ticker {t!r} is not in the research universe")
    table = discovery["tables"]["security_name"]["all"]
    res = conn.raw_sql(secid_sql(table, list(tickers)))
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(res, out / "secid_candidates.parquet")
    return res


def load_secids(out: Path) -> dict[str, int]:
    """``secids.json`` written by the user, accepted only against the looked-up candidates."""
    p, c = out / "secids.json", out / "secid_candidates.parquet"
    if not p.exists():
        raise AcquisitionError('write data/wrds/secids.json yourself, e.g. {"SPY": <secid>}')
    if not c.exists():
        raise AcquisitionError("run `secids` first: secids are checked against its candidates")
    raw = _read_json(p)
    if not isinstance(raw, dict) or not raw:
        raise AcquisitionError("secids.json must be a non-empty object {ticker: secid}")
    cand: dict[str, set[int]] = {}
    for r in pq.read_table(c).to_pylist():
        cand.setdefault(str(r["ticker"]).strip().upper(), set()).add(int(r["secid"]))
    ids: dict[str, int] = {}
    for t, v in raw.items():
        if t not in ALLOWED_TICKERS:
            raise AcquisitionError(f"secids.json: ticker {t!r} is not in the research universe")
        if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
            raise AcquisitionError(f"secids.json: {t} must map to a positive integer secid")
        if v not in cand.get(t, set()):
            raise AcquisitionError(
                f"secids.json: {t} -> {v} is not among the Security_Name candidates for {t}"
            )
        ids[t] = v
    if len(set(ids.values())) != len(ids):
        raise AcquisitionError("secids.json: two tickers share one secid")
    return dict(sorted(ids.items()))


# ===================================================================================== spec
@dataclass(frozen=True)
class AcquisitionSpec:
    """Everything that defines the dataset requested; its hash binds estimate and approval."""

    secids: tuple[tuple[str, int], ...]
    years: tuple[int, ...] = tuple(range(2015, 2026))
    sample_start: date = date(2023, 3, 13)
    sample_end: date = date(2023, 3, 17)
    max_dte: int = 730
    surface_days: tuple[int, ...] = (30, 91, 182, 365)
    div_lookback_days: int = 400
    datasets: tuple[str, ...] = DATASETS
    columns_sha256: str = COLUMNS_SHA256
    #: How the FULL acquisition is cut into parts (v2: option prices by calendar month, the
    #: other dated datasets by year). Part of the specification, so changing it changes the
    #: specification hash and therefore needs a new estimate, sample validation and approval.
    partitioning: str = PARTITIONING

    def __post_init__(self) -> None:
        if not self.secids:
            raise AcquisitionError("the specification needs at least one confirmed secid")
        if self.sample_start > self.sample_end or self.sample_start.year != self.sample_end.year:
            raise AcquisitionError("the sample window must be ordered and inside one year")
        if self.sample_start.year not in self.years:
            raise AcquisitionError("the sample window must lie inside the research years")

    @classmethod
    def of(cls, secids: Mapping[str, int], **kw: Any) -> AcquisitionSpec:
        return cls(tuple(sorted(secids.items())), **kw)

    @property
    def ids(self) -> list[int]:
        return [s for _, s in self.secids]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def sha256(self) -> str:
        return _sha(_canon(self.to_dict()))

    def legacy_v1_sha256(self) -> str:
        """The hash this specification had before ``partitioning`` existed (annual parts for
        every dataset). Used ONLY to recognise a sample downloaded under v1 for migration."""
        d = self.to_dict()
        d.pop("partitioning")
        return _sha(_canon(d))


@dataclass(frozen=True)
class Part:
    mode: str
    dataset: str
    label: str
    table: str
    sql: str

    @property
    def key(self) -> str:
        return f"{self.dataset}/{self.label}"

    def path(self, out: Path) -> Path:
        return out / self.mode / self.dataset / f"{self.label}.parquet"


def _table_for(discovery: Mapping[str, Any], ds: str, year: int) -> str:
    by = discovery["tables"][ds]
    t = by.get(str(year)) or by.get("all")
    if t is None:
        raise AcquisitionError(f"{ds}: no discovered table for {year}")
    return str(t)


def _month_end(y: int, m: int) -> date:
    return (date(y + (m == 12), m % 12 + 1, 1)) - timedelta(days=1)


def plan(spec: AcquisitionSpec, discovery: Mapping[str, Any], mode: str) -> list[Part]:
    """The parts of a sample or full acquisition. Both modes come from this one function, so
    they carry the same metadata dependencies and filters; they differ only in the window."""
    if mode not in ("sample", "full"):
        raise ValueError("mode must be 'sample' or 'full'")
    parts: list[Part] = []
    for ds in spec.datasets:
        if ds in UNDATED:
            t = _table_for(discovery, ds, spec.years[0])
            parts.append(Part(mode, ds, "all", t, pull_sql(ds, t, secids=spec.ids)))
            continue
        if mode == "sample":
            windows = [(str(spec.sample_start.year), spec.sample_start, spec.sample_end)]
        elif ds in MONTHLY and spec.partitioning == PARTITIONING:
            windows = [
                (f"{y}-{m:02d}", date(y, m, 1), _month_end(y, m))
                for y in spec.years
                for m in range(1, 13)
            ]
        else:
            windows = [(str(y), date(y, 1, 1), date(y, 12, 31)) for y in spec.years]
        for label, start, end in windows:
            t = _table_for(discovery, ds, start.year)
            if ds == "distribution" and (mode == "sample" or start.year == spec.years[0]):
                # look back so that amounts declared before the first window are known
                start = start - timedelta(days=spec.div_lookback_days)
            sql = pull_sql(
                ds,
                t,
                secids=None if ds == "zero_curve" else spec.ids,
                start=start,
                end=end,
                max_days_to_expiry=spec.max_dte if ds == "option_price" else None,
                surface_days=spec.surface_days if ds == "volatility_surface" else None,
            )
            parts.append(Part(mode, ds, label, t, sql))
    return parts


# ================================================================================= estimate
def estimate(
    conn: Connection, out: Path, spec: AcquisitionSpec, discovery: Mapping[str, Any]
) -> dict[str, Any]:
    """Row counts of every full-acquisition part (auxiliary tables included) and option-price
    coverage per secid and year; written to ``estimate.json`` with the specification hash."""
    parts = plan(spec, discovery, "full")
    rows: list[dict[str, Any]] = []
    for p in parts:
        n = int(conn.raw_sql(f"SELECT COUNT(*) AS n FROM ({p.sql}) AS sub").column("n")[0].as_py())
        rows.append({"key": p.key, "table": p.table, "rows": n})
    coverage: list[dict[str, Any]] = []
    for y in spec.years:
        t = _table_for(discovery, "option_price", y)
        res = conn.raw_sql(coverage_sql(t, spec.ids, date(y, 1, 1), date(y, 12, 31)))
        for r in res.to_pylist():
            coverage.append(
                {"year": y, **{k: r[k] for k in ("secid", "n", "first_date", "last_date")}}
            )
    by_ds: Counter[str] = Counter()
    for r in rows:
        by_ds[r["key"].split("/")[0]] += r["rows"]
    est = {
        "spec": spec.to_dict(),
        "spec_sha256": spec.sha256(),
        "discovery_sha256": discovery_sha(discovery),
        "created_utc": _now().isoformat(),
        "parts": rows,
        "rows_by_dataset": dict(sorted(by_ds.items())),
        "total_rows": sum(r["rows"] for r in rows),
        "option_price_coverage": coverage,
        "secids_without_option_rows": sorted(
            set(spec.ids) - {int(c["secid"]) for c in coverage if c["n"]}
        ),
    }
    _write_json(out / "estimate.json", est)
    return est


# ================================================================================= approval
VALIDATION_RECORD = Path("reports") / "validation_record.json"


def _validation_record(
    out: Path, spec: AcquisitionSpec, discovery: Mapping[str, Any]
) -> tuple[dict[str, Any], str]:
    """The current PASS record of the sample validation, checked against the specification,
    the discovery manifest and the sample as it is on disk now."""
    p = out / VALIDATION_RECORD
    if not p.exists():
        raise AcquisitionError("no successful sample validation: run `sample` and `validate`")
    rec = _read_json(p)
    if rec.get("status") != "PASS":
        raise AcquisitionError("the sample validation did not pass")
    if rec.get("spec_sha256") != spec.sha256():
        raise AcquisitionError("the sample was validated for another specification")
    if rec.get("discovery_sha256") != discovery_sha(discovery):
        raise AcquisitionError("the sample was validated under another discovery manifest")
    man = _manifest_path(out, "sample")
    if not man.exists() or _file_sha(man) != rec.get("sample_manifest_sha256"):
        raise AcquisitionError("the sample changed after it was validated: validate again")
    problems = verify(out, spec, discovery, "sample")
    if problems:
        raise AcquisitionError("the validated sample no longer verifies: " + "; ".join(problems))
    return dict(rec), _file_sha(p)


def approve(
    out: Path,
    spec: AcquisitionSpec,
    discovery: Mapping[str, Any],
    typed_sha256: str,
    approved_by: str,
) -> Path:
    """Bind the full acquisition to (1) the reviewed specification, whose hash the user
    retypes, (2) its estimate, (3) the current discovery manifest and (4) a PASS validation of
    a sample drawn under that same specification and discovery."""
    est_p = out / "estimate.json"
    if not est_p.exists():
        raise AcquisitionError("run `estimate` first: approval binds to its specification")
    est = _read_json(est_p)
    if est.get("spec_sha256") != spec.sha256():
        raise AcquisitionError("estimate.json is for another specification: rerun `estimate`")
    if est.get("discovery_sha256") != discovery_sha(discovery):
        raise AcquisitionError("estimate.json was made under another discovery: rerun it")
    _, rec_sha = _validation_record(out, spec, discovery)
    if typed_sha256.strip().lower() != spec.sha256():
        raise AcquisitionError("the typed hash does not match the reviewed specification")
    if not approved_by.strip():
        raise AcquisitionError("approval needs the approver's name")
    p = out / "APPROVED_FULL.json"
    _write_json(
        p,
        {
            "spec_sha256": spec.sha256(),
            "estimate_sha256": _file_sha(est_p),
            "discovery_sha256": discovery_sha(discovery),
            "validation_record_sha256": rec_sha,
            "approved_by": approved_by.strip(),
            "approved_utc": _now().isoformat(),
        },
    )
    return p


def require_approval(out: Path, spec: AcquisitionSpec, discovery: Mapping[str, Any]) -> None:
    """The approval must match the specification, the estimate file, the CURRENT discovery
    manifest and the PASS validation record, all as they are now."""
    if (out / "APPROVED_FULL").exists():
        raise AcquisitionError(
            "an old empty APPROVED_FULL marker is not an approval: delete it and run `approve`"
        )
    p = out / "APPROVED_FULL.json"
    if not p.exists():
        raise AcquisitionError("no approval: run `estimate`, `sample`, `validate`, then `approve`")
    a = _read_json(p)
    if a.get("spec_sha256") != spec.sha256():
        raise AcquisitionError("the approval was given for another specification")
    est_p = out / "estimate.json"
    if not est_p.exists() or _file_sha(est_p) != a.get("estimate_sha256"):
        raise AcquisitionError("estimate.json changed after the approval: review and re-approve")
    if a.get("discovery_sha256") != discovery_sha(discovery):
        raise AcquisitionError("discovery changed after the approval: review and re-approve")
    _, rec_sha = _validation_record(out, spec, discovery)
    if rec_sha != a.get("validation_record_sha256"):
        raise AcquisitionError("the sample validation changed after the approval: re-approve")


# ======================================================================= download / verify
def _manifest_path(out: Path, mode: str) -> Path:
    return out / mode / "manifest.json"


def _load_manifest(out: Path, mode: str, spec: AcquisitionSpec, disc_sha: str) -> dict[str, Any]:
    p = _manifest_path(out, mode)
    if not p.exists():
        return {"spec_sha256": spec.sha256(), "discovery_sha256": disc_sha, "parts": {}}
    m = _read_json(p)
    if m.get("spec_sha256") != spec.sha256():
        raise AcquisitionError(
            f"{mode}/manifest.json belongs to another specification: move {mode}/ aside first"
        )
    return dict(m)


def _check_part(path: Path, entry: Mapping[str, Any]) -> str | None:
    """None if the file matches its manifest entry, else what is wrong."""
    if not path.exists():
        return "missing file"
    if _file_sha(path) != entry.get("sha256"):
        return "sha256 mismatch (corrupted or replaced)"
    try:
        n = pq.read_metadata(path).num_rows
    except Exception:
        return "unreadable Parquet"
    if n != entry.get("rows"):
        return "row count differs from the manifest"
    return None


@dataclass(frozen=True)
class RetryPolicy:
    """Retries of one part after a TRANSIENT failure (dropped connection, timeout). Anything
    else (SQL error, schema change, integrity failure) stops at once."""

    attempts: int = 4
    delays_s: tuple[float, ...] = (10.0, 60.0, 300.0)


@dataclass(frozen=True)
class DownloadConfig:
    chunk_rows: int = DEFAULT_CHUNK_ROWS
    compression: str = "zstd"
    compression_level: int = 3
    #: refuse to start a part unless this much disk stays free afterwards
    min_free_bytes: int = 2 * 1024**3
    #: and unless free space covers this multiple of the estimated remaining bytes
    free_factor: float = 2.0
    #: bytes per row assumed before any part has been written (measured sample density is
    #: about 30 B/row over all datasets; 64 is conservative)
    prior_bytes_per_row: float = 64.0
    #: stop (after the current part) if the process's peak resident memory exceeds this
    max_rss_bytes: int = 6 * 1024**3
    retry: RetryPolicy = RetryPolicy()

    def __post_init__(self) -> None:
        if not 1 <= self.chunk_rows <= MAX_CHUNK_ROWS:
            raise AcquisitionError(f"chunk_rows must be in [1, {MAX_CHUNK_ROWS}]")
        if self.compression not in ("zstd", "snappy", "gzip"):
            raise AcquisitionError("compression must be zstd, snappy or gzip")


#: natural keys that must be unique within a part (a duplicate stops the part; nothing is
#: dropped). Only keys documented by the vendor are enforced.
UNIQUE_KEYS: dict[str, tuple[str, ...]] = {"option_price": ("optionid", "date")}
#: peak bytes per row held for the uniqueness check: one packed int64 per row, plus the
#: sorted copy made at the end of the part (8 + 8). Keys that cannot be packed losslessly
#: fall back to the exact two-column check (12 B/row plus a hash table), with a message.
UNIQUE_KEY_BYTES_PER_ROW = 16
_DAY_BITS = 20  # dates as days since 1970-01-01 must lie in [0, 2**20): up to year 4840
#: the column that a dated part's window applies to
WINDOW_COLUMN: dict[str, str] = {
    "option_price": "date", "security_price": "date", "zero_curve": "date",
    "forward_price": "date", "index_dividend": "date", "volatility_surface": "date",
    "historical_volatility": "date",
}  # fmt: skip


def _peak_rss_bytes() -> int:
    """Peak resident set size of this process (ru_maxrss is KiB on Linux, bytes on macOS)."""
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(r if sys.platform == "darwin" else r * 1024)


def _transient(e: BaseException) -> bool:
    name = type(e).__name__
    return isinstance(e, ConnectionError | TimeoutError) or name in (
        "OperationalError", "InterfaceError", "DisconnectionError",
    )  # fmt: skip


def _chunks(conn: Connection, sql: str, chunk_rows: int) -> Iterator[pa.Table]:
    it = getattr(conn, "iter_sql", None)
    if it is not None:
        yield from it(sql, chunk_rows)
        return
    t = conn.raw_sql(sql)  # a connection without streaming (tests, small tables)
    if t.num_rows == 0:
        yield t
    for i in range(0, t.num_rows, chunk_rows):
        yield t.slice(i, chunk_rows)


def _window(part_sql: str) -> tuple[date, date] | None:
    m = re.search(r"BETWEEN '([\d-]+)' AND '([\d-]+)'", part_sql)
    return (date.fromisoformat(m.group(1)), date.fromisoformat(m.group(2))) if m else None


def _write_part(conn: Connection, p: Part, tmp: Path, cfg: DownloadConfig) -> dict[str, Any]:
    """Stream one part into ``tmp`` (row group per chunk); checks schema stability, the part's
    date window and (where documented) key uniqueness. Returns its statistics."""
    writer: pq.ParquetWriter | None = None
    schema: pa.Schema | None = None
    rows = chunks = 0
    keys: list[Any] = []  # packed int64 arrays, or Arrow tables after a fallback
    packed = True
    win = _window(p.sql)
    wcol = WINDOW_COLUMN.get(p.dataset)
    t0 = time.monotonic()
    try:
        for tb in _chunks(conn, p.sql, cfg.chunk_rows):
            if schema is None:
                schema = tb.schema
                writer = pq.ParquetWriter(tmp, schema, compression=cfg.compression,
                                          compression_level=cfg.compression_level)  # fmt: skip
            elif not tb.schema.equals(schema):
                raise AcquisitionError(f"{p.key}: the result schema changed between chunks")
            if tb.num_rows and win and wcol and wcol in tb.column_names:
                col = tb.column(wcol)
                lo, hi = pc.min(col).as_py(), pc.max(col).as_py()
                if lo is None or lo < win[0] or hi > win[1]:
                    raise AcquisitionError(
                        f"{p.key}: rows dated {lo}..{hi} outside the part window {win[0]}..{win[1]}"
                    )
            ukey = UNIQUE_KEYS.get(p.dataset)
            if ukey and tb.num_rows and all(c in tb.column_names for c in ukey):
                k = _pack_keys(tb, ukey) if packed else None
                if k is None and packed:  # convert what was collected so far, keep exact
                    packed = False
                    keys = [_unpack_table(a, ukey) for a in keys]
                keys.append(k if k is not None else tb.select(list(ukey)))
            assert writer is not None
            writer.write_table(tb)
            rows += tb.num_rows
            chunks += 1
    finally:
        if writer is not None:
            writer.close()
    dup = 0
    if keys and packed:
        allk = np.sort(np.concatenate(keys))
        del keys
        dup = int(np.count_nonzero(allk[1:] == allk[:-1]))
        del allk
    elif keys:
        kt = pa.concat_tables(keys)
        dup = kt.num_rows - kt.group_by(list(kt.column_names)).aggregate([]).num_rows
    if dup:
        raise AcquisitionError(f"{p.key}: {dup} duplicate {UNIQUE_KEYS[p.dataset]} rows")
    with tmp.open("rb") as fh:
        os.fsync(fh.fileno())
    meta = pq.read_metadata(tmp)
    if meta.num_rows != rows:
        raise AcquisitionError(f"{p.key}: the written file does not read back")
    return {"rows": rows, "chunks": chunks, "row_groups": meta.num_row_groups,
            "seconds": round(time.monotonic() - t0, 2),
            "schema_sha256": _sha(str(meta.schema.to_arrow_schema()).encode())}  # fmt: skip


def _pack_keys(tb: pa.Table, ukey: tuple[str, ...]) -> np.ndarray[Any, np.dtype[np.int64]] | None:
    """(optionid, date) packed losslessly into one int64, or None if it cannot be."""
    if ukey != ("optionid", "date"):
        return None
    oid, day = tb.column("optionid"), tb.column("date")
    if oid.null_count or day.null_count or not pa.types.is_integer(oid.type):
        return None
    if not pa.types.is_date32(day.type):
        return None
    o = oid.to_numpy().astype(np.int64)
    d = day.cast(pa.int32()).to_numpy().astype(np.int64)
    if o.min() < 0 or o.max() >= 2 ** (63 - _DAY_BITS) or d.min() < 0 or d.max() >= 2**_DAY_BITS:
        return None
    return np.asarray((o << _DAY_BITS) | d, dtype=np.int64)


def _unpack_table(a: Any, ukey: tuple[str, ...]) -> pa.Table:
    if isinstance(a, pa.Table):
        return a
    o, d = a >> _DAY_BITS, a & (2**_DAY_BITS - 1)
    return pa.table({ukey[0]: o, ukey[1]: pa.array(d.astype(np.int32)).cast(pa.date32())})


class _Lock:
    """An exclusive advisory lock (``flock``) on ``<dir>/<name>``. The kernel releases it when
    the holder exits or is killed, so a lock is never mistaken for stale while its holder
    lives (the file may be empty while the pid is being written) and is never held by a dead
    process (pid reuse cannot keep it). The pid in the file is for messages only."""

    def __init__(self, path: Path, fd: int) -> None:
        self.path, self.fd = path, fd

    def release(self) -> None:
        if self.fd < 0:
            return
        try:
            self.path.unlink(missing_ok=True)  # unlink while held: no one can take this inode
        finally:
            os.close(self.fd)
            self.fd = -1


def lock_holder(path: Path) -> str | None:
    """'running (pid N)' if a live process holds the lock at ``path``, 'stale' if the file is
    left over from a killed process, None if there is no lock file."""
    import fcntl

    try:
        fd = os.open(path, os.O_RDONLY)
    except FileNotFoundError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        pid = path.read_text().strip() if path.exists() else ""
        return f"running (pid {pid or 'not yet written'})"
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return "stale"
    finally:
        os.close(fd)


def _lock(base: Path, name: str = ".download.lock", what: str = "download") -> _Lock:
    import fcntl

    base.mkdir(parents=True, exist_ok=True)
    lk = base / name
    while True:
        fd = os.open(lk, os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            pid = lk.read_text().strip() if lk.exists() else ""
            raise AcquisitionError(
                f"another {what} (pid {pid or 'not yet written'}) is running in {base}"
            ) from None
        try:
            same = os.stat(lk).st_ino == os.fstat(fd).st_ino
        except FileNotFoundError:
            same = False
        if same:  # else the previous holder unlinked it after we opened it: try again
            break
        os.close(fd)
    os.ftruncate(fd, 0)
    os.write(fd, str(os.getpid()).encode())
    os.fsync(fd)
    return _Lock(lk, fd)


QUARANTINE = "quarantine"


def _scan(base: Path) -> list[Path]:
    """Parquet and temporary files of a download, outside its quarantine."""
    q = base / QUARANTINE
    return [f for f in base.rglob("*") if f.is_file() and q not in f.parents
            and f.suffix in (".parquet", ".tmp")]  # fmt: skip


def _quarantine(out: Path, base: Path, files: list[Path], stamp: str) -> list[str]:
    moved = []
    for f in files:
        rel = f.relative_to(base)
        dest = base / QUARANTINE / stamp / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(f, dest)
        moved.append(str(rel))
    if files:
        _fsync_dir(base / QUARANTINE / stamp)
    return moved


def _settle_pending(
    out: Path, base: Path, m: dict[str, Any], mode: str, say: Callable[[str], None]
) -> bool:
    """Resolve commits interrupted between finalizing a part (rename into place) and recording
    it. A pending entry was written, with the sha256 of the fully checked temporary file,
    BEFORE the rename. If the final file exists with exactly that sha256 and row count, the
    commit is completed; if it differs it is quarantined (never trusted); if it is absent the
    rename never happened and the part is simply downloaded again. Returns True if the
    manifest changed."""
    pend = m.get("pending", {})
    if not pend:
        return False
    stamp = _now().strftime("%Y%m%dT%H%M%SZ")
    for key, entry in sorted(pend.items()):
        dest = base / f"{key}.parquet"
        if not dest.exists():
            say(f"{key}: an interrupted commit never reached its final file; downloading again")
        elif _check_part(dest, entry) is None:
            m["parts"][key] = entry
            say(f"{key}: completed an interrupted commit (sha256 and rows match the journal)")
        else:
            moved = _quarantine(out, base, [dest], stamp)
            m.setdefault("recoveries", []).append({
                "utc": _now().isoformat(), "by": "download (automatic)",
                "reason": f"{key}: file of an interrupted commit differs from its journal",
                "quarantined": moved, "removed_entries": [], "dir": f"{QUARANTINE}/{stamp}",
            })  # fmt: skip
            say(f"{key}: the file of an interrupted commit differs from its journal; moved to "
                f"{mode}/{QUARANTINE}/{stamp}/ and downloading again")  # fmt: skip
    m["pending"] = {}
    _write_json(_manifest_path(out, mode), m)
    return True


def recover(
    out: Path,
    spec: AcquisitionSpec,
    discovery: Mapping[str, Any],
    mode: str,
    *,
    by: str,
    reason: str,
) -> dict[str, Any]:
    """Explicit recovery of a damaged download. Under the download lock, every file that the
    manifest cannot vouch for is MOVED (never deleted) to ``<mode>/quarantine/<utc>/``:
    leftover temporary files, files outside the plan, planned files without a manifest entry
    (orphans), and recorded parts that fail their sha256, Parquet or row-count check (their
    manifest entries are removed, so the next download fetches them again). Interrupted
    commits are settled first. The action is recorded in the manifest (``recoveries``).
    Verified parts are never touched."""
    if not by.strip() or len(reason.strip()) < 10:
        raise AcquisitionError("recover needs --by and a --reason of at least 10 characters")
    disc = discovery_sha(discovery)
    m = _load_manifest(out, mode, spec, disc)
    if m.get("discovery_sha256") != disc:
        raise AcquisitionError(f"{mode}/manifest.json was made under another discovery")
    base = out / mode
    lock = _lock(base)
    try:
        log: list[str] = []
        _settle_pending(out, base, m, mode, log.append)
        planned = {p.key for p in plan(spec, discovery, mode)}
        bad: list[Path] = []
        removed: list[str] = []
        for f in _scan(base):
            key = f"{f.relative_to(base).parent.as_posix()}/{f.name.split('.')[0]}"
            if f.suffix == ".tmp" or key not in planned or key not in m["parts"]:
                bad.append(f)
            elif _check_part(f, m["parts"][key]) is not None:
                bad.append(f)
                del m["parts"][key]
                removed.append(key)
        for key in sorted(k for k in m["parts"] if not (base / f"{k}.parquet").exists()):
            del m["parts"][key]  # recorded but missing: download again
            removed.append(key)
        stamp = _now().strftime("%Y%m%dT%H%M%SZ")
        moved = _quarantine(out, base, sorted(bad), stamp)
        rec = {"utc": _now().isoformat(), "by": by, "reason": reason, "quarantined": moved,
               "removed_entries": sorted(removed), "dir": f"{QUARANTINE}/{stamp}"}  # fmt: skip
        m.setdefault("recoveries", []).append(rec)
        _write_json(_manifest_path(out, mode), m)
        return rec | {"log": log}
    finally:
        lock.release()


def _expected_rows(out: Path, spec: AcquisitionSpec) -> dict[str, int]:
    p = out / "estimate.json"
    if not p.exists():
        return {}
    est = _read_json(p)
    if est.get("spec_sha256") != spec.sha256():
        return {}
    return {r["key"]: int(r["rows"]) for r in est.get("parts", [])}


def download(
    conn: Connection,
    out: Path,
    spec: AcquisitionSpec,
    discovery: Mapping[str, Any],
    mode: str,
    *,
    log: list[str] | None = None,
    config: DownloadConfig | None = None,
    progress: Callable[[str], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    disk_free: Callable[[Path], int] | None = None,
) -> dict[str, Any]:
    """Download the planned parts; resumable, never overwriting or duplicating a part.

    Each part is streamed in ``config.chunk_rows`` chunks into a temporary file (one Parquet row
    group per chunk), checked (schema stable across chunks, rows inside the part's window,
    unique documented keys, rows read back), fsynced and renamed into place; only then is it
    recorded in the manifest. Before each part the free disk must cover ``min_free_bytes``
    plus ``free_factor`` times the estimated bytes still to come. Transient failures are
    retried per ``config.retry``; the partial file is removed first."""
    cfg = config or DownloadConfig()
    log = log if log is not None else []

    def say(msg: str) -> None:
        log.append(msg)
        if progress is not None:
            progress(msg)

    free_of = disk_free or (lambda q: shutil.disk_usage(q).free)
    parts = plan(spec, discovery, mode)
    disc = discovery_sha(discovery)
    m = _load_manifest(out, mode, spec, disc)
    if m.get("discovery_sha256") != disc:
        raise AcquisitionError(f"{mode}/manifest.json was made under another discovery")
    base = out / mode
    lock = _lock(base)
    try:
        _settle_pending(out, base, m, mode, say)
        for tmp in [f for f in _scan(base) if f.suffix == ".tmp"]:
            tmp.unlink()  # never renamed into place, so never recorded or trusted
            say(f"removed an incomplete temporary file {tmp.relative_to(out)}")
        planned = {p.key for p in parts}
        for f in _scan(base):
            key = f"{f.relative_to(base).parent.as_posix()}/{f.stem}"
            if key not in planned or key not in m["parts"]:
                raise AcquisitionError(
                    f"unexpected file {f.relative_to(out)} (not in the plan or the manifest): "
                    "run `optionmetrics_pull.py recover` to move it to quarantine"
                )
        expected = _expected_rows(out, spec)
        total_expected = sum(expected.get(p.key, 0) for p in parts) or None
        done_rows = sum(int(e["rows"]) for e in m["parts"].values())
        done_bytes = sum(int(e["bytes"]) for e in m["parts"].values())
        t_start = time.monotonic()
        new_rows = 0
        for i, p in enumerate(parts, 1):
            dest = p.path(out)
            entry = m["parts"].get(p.key)
            if entry is not None:
                if entry.get("sql_sha256") != _sha(p.sql.encode()):
                    raise AcquisitionError(f"{p.key}: downloaded with another query; move it aside")
                problem = _check_part(dest, entry)
                if problem:
                    raise AcquisitionError(
                        f"{p.key}: {problem}; run `optionmetrics_pull.py recover` to move it to "
                        "quarantine and download it again"
                    )
                say(f"{p.key}: already downloaded and verified; skipped")
                continue
            bpr = done_bytes / done_rows if done_rows > 1000 else cfg.prior_bytes_per_row
            remaining = sum(expected.get(q.key, 0) for q in parts[i - 1:]
                            if q.key not in m["parts"])  # fmt: skip
            need = cfg.min_free_bytes + int(cfg.free_factor * bpr * remaining)
            free = free_of(out)
            if free < need:
                raise AcquisitionError(
                    f"{p.key}: {free / 2**30:.2f} GiB free, {need / 2**30:.2f} GiB needed "
                    f"({remaining:,} estimated rows still to come at {bpr:.0f} B/row, x"
                    f"{cfg.free_factor:g}, plus {cfg.min_free_bytes / 2**30:.1f} GiB reserve)"
                )
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".tmp")
            stats: dict[str, Any] = {}
            for attempt in range(1, cfg.retry.attempts + 1):
                try:
                    stats = _write_part(conn, p, tmp, cfg)
                    break
                except Exception as e:
                    tmp.unlink(missing_ok=True)
                    if not _transient(e) or attempt == cfg.retry.attempts:
                        raise
                    delay = cfg.retry.delays_s[min(attempt - 1, len(cfg.retry.delays_s) - 1)]
                    say(f"{p.key}: transient failure ({type(e).__name__}: {e}); "
                        f"retry {attempt}/{cfg.retry.attempts - 1} in {delay:g} s")  # fmt: skip
                    sleep(delay)
                    if hasattr(conn, "reconnect"):
                        conn.reconnect()
            size = tmp.stat().st_size
            entry = {
                "table": p.table,
                "sql_sha256": _sha(p.sql.encode()),
                "rows": stats["rows"],
                "bytes": size,
                "sha256": _file_sha(tmp),
                "schema_sha256": stats["schema_sha256"],
                "row_groups": stats["row_groups"],
                "chunk_rows": cfg.chunk_rows,
                "compression": cfg.compression,
                "utc": _now().isoformat(),
            }
            # two-phase commit: journal the checked file's sha256, rename, then record
            m.setdefault("pending", {})[p.key] = entry
            _write_json(_manifest_path(out, mode), m)
            os.replace(tmp, dest)
            _fsync_dir(dest.parent)
            m["parts"][p.key] = entry
            del m["pending"][p.key]
            m["format"] = {"partitioning": spec.partitioning, "compression": cfg.compression}
            _write_json(_manifest_path(out, mode), m)
            done_rows += stats["rows"]
            done_bytes += size
            new_rows += stats["rows"]
            rss = _peak_rss_bytes()
            exp = expected.get(p.key)
            el = time.monotonic() - t_start
            rate = new_rows / el if el > 0 else 0.0
            pct = f"{100 * done_rows / total_expected:.1f}%" if total_expected else "n/a"
            eta = (f"{(total_expected - done_rows) / rate / 60:.0f} min"
                   if total_expected and rate > 0 else "n/a")  # fmt: skip
            say(
                f"[{i}/{len(parts)}] {p.key}: {stats['rows']:,} rows"
                + (f" (estimate {exp:,})" if exp is not None else "")
                + f", {size / 2**20:.1f} MiB, {stats['seconds']:.1f} s; total {pct}, "
                f"{rate:,.0f} rows/s, ETA {eta}; peak RSS {rss / 2**20:.0f} MiB; "
                f"free {free_of(out) / 2**30:.1f} GiB"
            )
            if rss > cfg.max_rss_bytes:
                raise AcquisitionError(
                    f"peak memory {rss / 2**30:.2f} GiB exceeded the "
                    f"{cfg.max_rss_bytes / 2**30:.1f} GiB limit: rerun with a smaller "
                    "--chunk-rows (progress is kept)"
                )
    finally:
        lock.release()
    return m


def _fsync_dir(d: Path) -> None:
    try:
        fd = os.open(d, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def reconcile(out: Path, spec: AcquisitionSpec, mode: str = "full") -> dict[str, Any]:
    """Downloaded rows per part against ``estimate.json``. Any difference is listed; a
    difference is a FINDING to explain (for example a vendor vintage change between the
    estimate and the download), never silently accepted. ``status`` is MATCH, DIFFERENCES or
    NO_ESTIMATE."""
    expected = _expected_rows(out, spec)
    man = _manifest_path(out, mode)
    got = {k: int(v["rows"]) for k, v in _read_json(man).get("parts", {}).items()} \
        if man.exists() else {}  # fmt: skip
    if not expected:
        return {"status": "NO_ESTIMATE", "differences": [], "downloaded_rows": sum(got.values())}
    diffs = []
    for k in sorted(set(expected) | set(got)):
        e, g = expected.get(k), got.get(k)
        if e != g:
            diffs.append({"key": k, "estimate": e, "downloaded": g,
                          "relative": None if not e or g is None else (g - e) / e})  # fmt: skip
    rep = {
        "status": "MATCH" if not diffs else "DIFFERENCES",
        "estimate_rows": sum(expected.values()),
        "downloaded_rows": sum(got.values()),
        "differences": diffs,
        "note": "differences must be explained (e.g. vendor vintage changes) and recorded with "
        "`reconcile --accept REASON`; they are never accepted silently",
    }
    acc = out / mode / "reconciliation_acceptance.json"
    if diffs and acc.exists():
        a = _read_json(acc)
        if a.get("differences_sha256") == _sha(_canon(diffs)):
            rep["status"] = "DIFFERENCES_ACCEPTED"
            rep["accepted"] = a
    return rep


def accept_reconciliation(out: Path, spec: AcquisitionSpec, reason: str, by: str) -> Path:
    """Record a reviewed explanation of the current differences (bound to their hash)."""
    rep = reconcile(out, spec)
    if rep["status"] not in ("DIFFERENCES", "DIFFERENCES_ACCEPTED"):
        raise AcquisitionError(f"nothing to accept (status {rep['status']})")
    if len(reason.strip()) < 20 or not by.strip():
        raise AcquisitionError("give a reason of at least 20 characters and your name")
    p = out / "full" / "reconciliation_acceptance.json"
    _write_json(p, {"differences_sha256": _sha(_canon(rep["differences"])),
                    "n_differences": len(rep["differences"]), "reason": reason.strip(),
                    "accepted_by": by.strip(), "utc": _now().isoformat()})  # fmt: skip
    return p


def migrate_sample_v1(out: Path, spec: AcquisitionSpec, discovery: Mapping[str, Any]) -> list[str]:
    """Carry a sample downloaded under the v1 specification (no ``partitioning`` field) over
    to the current specification WITHOUT re-downloading it, and WITHOUT carrying over any
    approval-chain record:

    * the old manifest must belong to ``spec.legacy_v1_sha256()`` and the current discovery,
      every part must verify against it, and every part's SQL must be IDENTICAL under the new
      plan (the sample window is unchanged; only the full plan changed);
    * the old manifest is kept as ``manifest.v1.json``; the new one records the migration;
    * ``estimate.json``, the validation record and any approval are moved aside with a
      ``.v1`` suffix: they were bound to the old hash, so ``validate``, ``estimate`` and
      ``approve`` must be run again (no gate is bypassed and the old hash is not reused)."""
    man = _manifest_path(out, "sample")
    if not man.exists():
        raise AcquisitionError("no sample manifest to migrate")
    m = _read_json(man)
    if m.get("spec_sha256") == spec.sha256():
        raise AcquisitionError("the sample already belongs to the current specification")
    if m.get("spec_sha256") != spec.legacy_v1_sha256():
        raise AcquisitionError(
            "the sample manifest belongs neither to this specification's v1 form nor to it: "
            "download the sample again"
        )
    if m.get("discovery_sha256") != discovery_sha(discovery):
        raise AcquisitionError("the sample was made under another discovery: download it again")
    notes: list[str] = []
    for p in plan(spec, discovery, "sample"):
        e = m["parts"].get(p.key)
        if e is None:
            raise AcquisitionError(f"{p.key}: missing from the old manifest")
        if e.get("sql_sha256") != _sha(p.sql.encode()):
            raise AcquisitionError(f"{p.key}: the query differs under the new plan; re-download")
        prob = _check_part(p.path(out), e)
        if prob:
            raise AcquisitionError(f"{p.key}: {prob}")
    shutil.copy2(man, man.with_name("manifest.v1.json"))
    m2 = dict(m)
    m2["spec_sha256"] = spec.sha256()
    m2["migrated_from"] = {
        "spec_sha256": m["spec_sha256"],
        "manifest_sha256": _file_sha(man),
        "utc": _now().isoformat(),
        "reason": "partitioning added (v2); sample queries unchanged",
    }
    _write_json(man, m2)
    notes.append(f"sample manifest migrated {m['spec_sha256'][:12]} -> {spec.sha256()[:12]}")
    for rel in ("estimate.json", str(VALIDATION_RECORD), "APPROVED_FULL.json"):
        f = out / rel
        if f.exists():
            os.replace(f, f.with_name(f.stem + ".v1" + f.suffix))
            notes.append(f"{rel}: bound to the old hash; moved aside as {f.stem}.v1{f.suffix}")
    notes.append("next: validate (local), estimate (WRDS), then approve the NEW hash")
    return notes


def verify(
    out: Path,
    spec: AcquisitionSpec,
    discovery: Mapping[str, Any],
    mode: str,
    *,
    deep: bool = False,
) -> list[str]:
    """Problems with a download (empty list: complete and intact). ``deep`` also reads every
    row group of every file (the sha256 already detects any changed byte)."""
    problems: list[str] = []
    p = _manifest_path(out, mode)
    if not p.exists():
        return [f"{mode}: no manifest (nothing downloaded)"]
    m = _read_json(p)
    if m.get("spec_sha256") != spec.sha256():
        problems.append(f"{mode}: manifest belongs to another specification")
    if m.get("discovery_sha256") != discovery_sha(discovery):
        problems.append(f"{mode}: manifest was made under another discovery")
    parts = plan(spec, discovery, mode)
    for part in parts:
        entry = m.get("parts", {}).get(part.key)
        if entry is None:
            problems.append(f"{part.key}: not downloaded (partial acquisition)")
            continue
        if entry.get("sql_sha256") != _sha(part.sql.encode()):
            problems.append(f"{part.key}: downloaded with another query")
        problem = _check_part(part.path(out), entry)
        if problem:
            problems.append(f"{part.key}: {problem}")
        elif deep:
            try:
                pf = pq.ParquetFile(part.path(out))
                n = sum(pf.read_row_group(g).num_rows for g in range(pf.num_row_groups))
                if n != entry.get("rows"):
                    problems.append(f"{part.key}: row groups hold {n} rows")
            except Exception as e:
                problems.append(f"{part.key}: unreadable row group ({type(e).__name__})")
    base = out / mode
    planned = {q.key for q in parts}
    held = lock_holder(base / ".download.lock")
    if held is not None and held != "stale":
        problems.append(f"{mode}: a download is {held} (.download.lock)")
    elif held == "stale":
        problems.append(
            f"{mode}: .download.lock left by a killed download (the next run clears it)"
        )
    if m.get("pending"):
        problems.append(f"{mode}: interrupted commit(s) {sorted(m['pending'])}: rerun the download")
    for f in _scan(base):
        key = f"{f.relative_to(base).parent.as_posix()}/{f.stem}"
        if f.suffix == ".tmp":
            problems.append(f"{f.relative_to(out)}: incomplete temporary file")
        elif key not in planned:
            problems.append(f"{f.relative_to(out)}: file outside the plan")
        elif key not in m.get("parts", {}):
            problems.append(f"{f.relative_to(out)}: file without a manifest entry (orphan)")
    return problems


# ================================================================================= reports
_FORBIDDEN = [
    (re.compile(r"\b\d{5,}\b"), "a long number (secid, optionid or strike)"),
    (re.compile(r"\b[A-Z0-9.]{1,6}\s+\d{6}[CP]\d+\b"), "an option symbol"),
    (re.compile(r"\b(?=[0-9A-Z]{8,9}\b)(?=\w*\d)(?=\w*[A-Z])[0-9A-Z]{8,9}\b"), "a CUSIP-like code"),
]
_ID_KEYS = re.compile(r"\b(secid|optionid|cusip|issuer|symbol|ticker_by_secid)\b", re.I)


def assert_shareable(obj: Any, path: str = "$") -> None:
    """Raise if a report meant for sharing contains anything but aggregates: every leaf must be
    a number, bool or null, or a short label with no identifier pattern."""
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            if _ID_KEYS.search(str(k)):
                raise AcquisitionError(f"shareable report: {path} has an identifier field {k!r}")
            assert_shareable(str(k), f"{path}.<key>")
            assert_shareable(v, f"{path}.{k}")
        return
    if isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            assert_shareable(v, f"{path}[{i}]")
        return
    if obj is None or isinstance(obj, (bool, int, float)):
        return
    if not isinstance(obj, str):
        raise AcquisitionError(f"shareable report: {path} is not a plain value")
    if len(obj) > 120:
        raise AcquisitionError(f"shareable report: {path} is free text, not a label")
    for rx, what in _FORBIDDEN:
        if rx.search(obj):
            raise AcquisitionError(f"shareable report: {path} contains {what}")


def _same_snapshot(u: UnderlyingQuote, quotes: Sequence[Any]) -> UnderlyingQuote:
    """Pair an underlying close with the option snapshot of the same underlying and date for
    the QUALITY SCREEN only (the 15:59/16:00 minute is reported, never used as a feature)."""
    for q in quotes:
        if q.underlying == u.underlying and q.trade_date == u.trade_date:
            return replace(u, snapshot_id=q.snapshot_id)
    return u


@dataclass
class ValidationResult:
    status: str  # "PASS" | "FAIL"
    failures: list[str]
    shareable: dict[str, Any]
    local: dict[str, Any] = field(default_factory=dict)
    spec_sha256: str = ""
    discovery_sha256: str = ""


def _rows(p: Path) -> list[dict[str, Any]]:
    return list(pq.read_table(p).to_pylist())


def validate_sample(
    out: Path,
    spec: AcquisitionSpec,
    discovery: Mapping[str, Any],
    zero_unit: str | None,
    *,
    provenance: Provenance = Provenance.OBSERVED,
    dataset_id: str = DATASET,
) -> ValidationResult:
    """Validate the downloaded sample. Missing or unverified files, zero normalized quotes or
    underlying rows for a confirmed ticker, an unresolved Option_Info or an unconfirmed
    zero-curve unit make the result FAIL; nothing is treated as a pass by default."""
    failures = verify(out, spec, discovery, "sample")
    if failures:
        return ValidationResult("FAIL", failures, {"status": "FAIL", "stage": "files"})
    parts = {p.dataset: p.path(out) for p in plan(spec, discovery, "sample")}
    tick = {s: t for t, s in spec.secids}
    cal = TradingCalendar()
    info, info_counts = option_info_by_secid(_rows(parts["option_info"]), tick)
    for t, s in spec.secids:
        if s not in info:
            failures.append(f"{t}: Option_Info missing or ambiguous")
    opt_rows = _rows(parts["option_price"])
    batch = normalize_option_prices(
        opt_rows,
        ticker_by_secid=tick,
        info_by_secid=info,
        calendar=cal,
        registry=ContractRegistry(),
        idmap=OptionIdMap(),
        dataset_id=dataset_id,
        provenance=provenance,
    )
    unds = normalize_security_prices(
        _rows(parts["security_price"]),
        ticker_by_secid=tick,
        calendar=cal,
        dataset_id=dataset_id,
        provenance=provenance,
    )
    divs = normalize_distributions(
        _rows(parts["distribution"]),
        ticker_by_secid=tick,
        calendar=cal,
        dataset_id=dataset_id,
        provenance=provenance,
    )
    zr = _rows(parts["zero_curve"])
    zvals = [float(r["rate"]) for r in zr if r.get("rate") is not None]
    rates = (
        normalize_zero_curve(
            zr, calendar=cal, rate_unit=zero_unit, dataset_id=dataset_id, provenance=provenance
        )
        if zero_unit
        else []
    )
    q_by = Counter(q.underlying for q in batch.quotes)
    u_by = Counter(u.underlying for u in unds)
    for t, _ in spec.secids:
        if q_by[t] == 0:
            failures.append(f"{t}: zero normalized option quotes in the sample")
        if u_by[t] == 0:
            failures.append(f"{t}: zero underlying rows in the sample")
    if not zvals:
        failures.append("zero curve: no rows in the sample")
    if zero_unit is None:
        failures.append("zero curve: unit not confirmed (rerun validate with --zero-unit)")
    elif not rates:
        failures.append("zero curve: no usable rows after normalization")
    res = screen(batch.quotes, [_same_snapshot(u, batch.quotes) for u in unds])
    acc_by = Counter(q.underlying for q in res.accepted)
    for t, _ in spec.secids:
        if q_by[t] > 0 and acc_by[t] == 0:
            failures.append(f"{t}: every normalized quote was rejected by the quality screen")
    names = _rows(parts["security_name"])
    shareable: dict[str, Any] = {
        "status": "FAIL" if failures else "PASS",
        "provenance": provenance.value,
        "sample_window_days": (spec.sample_end - spec.sample_start).days + 1,
        "tickers": [t for t, _ in spec.secids],
        "rows_downloaded": {ds: pq.read_metadata(p).num_rows for ds, p in sorted(parts.items())},
        "option_info": info_counts,
        "quotes_normalized": len(batch.quotes),
        "quotes_by_underlying": dict(sorted(q_by.items())),
        "quotes_by_underlying_root_settlement_style": {
            k: v for k, v in sorted(batch.stats.items()) if not k.startswith("expiry_indicator")
        },
        "expiry_indicator_by_root": {
            k.split(":", 1)[1]: v
            for k, v in sorted(batch.stats.items())
            if k.startswith("expiry_indicator")
        },
        "option_rows_excluded_by_reason": batch.excluded,
        "vendor_iv_missing_share": (
            round(sum(q.vendor_iv is None for q in batch.quotes) / len(batch.quotes), 4)
            if batch.quotes
            else None
        ),
        "screen_reasons": res.reasons(),
        "quotes_accepted_by_screen_by_underlying": dict(sorted(acc_by.items())),
        "underlying_rows_by_ticker": dict(sorted(u_by.items())),
        "dividends_ingested": len(divs.dividends),
        "distributions_excluded_by_reason": divs.excluded,
        "security_name_rows": len(names),
        "zero_curve_rows": len(zvals),
        "zero_curve_rate_min": min(zvals) if zvals else None,
        "zero_curve_rate_max": max(zvals) if zvals else None,
        "zero_curve_unit_confirmed": zero_unit,
        "failures": failures,
        "check_by_eye": [
            "zero-curve unit: a maximum near 5 means percent, near 0.05 decimal",
            "SPX AM and SPXW PM counts; XSP AM and PM counts by series",
            "exclusion reasons: any large count is a convention to confirm, not to override",
            "open interest: the value on date d should be the positions after d-1",
        ],
    }
    assert_shareable(shareable)
    local = {
        "WARNING": "row-level diagnostics from licensed data: keep on this machine",
        "option_issues": batch.issues,
        "distribution_issues": divs.issues,
        "security_name_rows": names,
        "screen_rows": [asdict(r) for r in res.rows][:500],
    }
    return ValidationResult(
        shareable["status"],
        failures,
        shareable,
        local,
        spec_sha256=spec.sha256(),
        discovery_sha256=discovery_sha(discovery),
    )


def write_reports(out: Path, result: ValidationResult) -> tuple[Path, Path]:
    """LOCAL diagnostics under reports/local/, aggregates under reports/shareable/."""
    loc = out / "reports" / "local" / "sample_diagnostics.json"
    sh = out / "reports" / "shareable" / "sample_summary.json"
    _write_json(loc, result.local or {"failures": result.failures})
    assert_shareable(result.shareable)
    _write_json(sh, result.shareable)
    md = ["# OptionMetrics sample summary (aggregate counts only)", ""]
    md += [f"- **{k}**: {v}" for k, v in result.shareable.items()]
    sh.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    with contextlib.suppress(FileNotFoundError):
        (out / "reports" / "sample_report.json").unlink()  # the old mixed report
    rec = out / VALIDATION_RECORD
    man = _manifest_path(out, "sample")
    if result.status == "PASS" and man.exists() and result.spec_sha256:
        _write_json(
            rec,
            {
                "status": "PASS",
                "spec_sha256": result.spec_sha256,
                "discovery_sha256": result.discovery_sha256,
                "sample_manifest_sha256": _file_sha(man),
                "shareable_summary_sha256": _file_sha(sh),
                "created_utc": _now().isoformat(),
            },
        )
    else:
        rec.unlink(missing_ok=True)  # a failed validation leaves no usable record
    return loc, sh
