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
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

import pyarrow as pa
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
    "Part",
    "approve",
    "assert_shareable",
    "download",
    "estimate",
    "load_secids",
    "lookup_secids",
    "plan",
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


class AcquisitionError(RuntimeError):
    """A stage refused to run, or found a problem; the message says what to do."""


class Connection(Protocol):
    """What the stages need from a WRDS connection (the script wraps ``wrds.Connection``)."""

    def list_tables(self, library: str) -> list[str]: ...

    def describe_table(self, library: str, table: str) -> list[str]: ...

    def raw_sql(self, sql: str) -> pa.Table: ...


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
        windows = (
            [(str(spec.sample_start.year), spec.sample_start, spec.sample_end)]
            if mode == "sample"
            else [(str(y), date(y, 1, 1), date(y, 12, 31)) for y in spec.years]
        )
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


def download(
    conn: Connection,
    out: Path,
    spec: AcquisitionSpec,
    discovery: Mapping[str, Any],
    mode: str,
    *,
    log: list[str] | None = None,
) -> dict[str, Any]:
    """Download the planned parts; resumable, never overwriting or duplicating a part."""
    log = log if log is not None else []
    parts = plan(spec, discovery, mode)
    disc = discovery_sha(discovery)
    m = _load_manifest(out, mode, spec, disc)
    if m.get("discovery_sha256") != disc:
        raise AcquisitionError(f"{mode}/manifest.json was made under another discovery")
    base = out / mode
    for tmp in base.rglob("*.tmp") if base.exists() else []:
        tmp.unlink()
        log.append(f"removed an incomplete temporary file {tmp.relative_to(out)}")
    planned = {p.key for p in parts}
    for f in base.rglob("*.parquet") if base.exists() else []:
        key = f"{f.parent.name}/{f.stem}"
        if key not in planned or key not in m["parts"]:
            raise AcquisitionError(
                f"unexpected file {f.relative_to(out)} (not in the plan or the manifest): "
                "remove it or move it aside"
            )
    for p in parts:
        dest = p.path(out)
        entry = m["parts"].get(p.key)
        if entry is not None:
            if entry.get("sql_sha256") != _sha(p.sql.encode()):
                raise AcquisitionError(f"{p.key}: downloaded with another query; move it aside")
            problem = _check_part(dest, entry)
            if problem:
                raise AcquisitionError(f"{p.key}: {problem}; delete it to download again")
            log.append(f"{p.key}: already downloaded and verified; skipped")
            continue
        res = conn.raw_sql(p.sql)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".tmp")
        pq.write_table(res, tmp)
        with tmp.open("rb") as fh:
            os.fsync(fh.fileno())
        if pq.read_metadata(tmp).num_rows != res.num_rows:
            tmp.unlink()
            raise AcquisitionError(f"{p.key}: the written file does not read back")
        os.replace(tmp, dest)
        m["parts"][p.key] = {
            "table": p.table,
            "sql_sha256": _sha(p.sql.encode()),
            "rows": res.num_rows,
            "bytes": dest.stat().st_size,
            "sha256": _file_sha(dest),
            "utc": _now().isoformat(),
        }
        _write_json(_manifest_path(out, mode), m)
        log.append(f"{p.key}: {res.num_rows} rows from {p.table}")
    return m


def verify(out: Path, spec: AcquisitionSpec, discovery: Mapping[str, Any], mode: str) -> list[str]:
    """Problems with a download (empty list: complete and intact)."""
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
    base = out / mode
    planned = {q.key for q in parts}
    for f in base.rglob("*"):
        if f.suffix == ".tmp":
            problems.append(f"{f.relative_to(out)}: incomplete temporary file")
        elif f.suffix == ".parquet" and f"{f.parent.name}/{f.stem}" not in planned:
            problems.append(f"{f.relative_to(out)}: file outside the plan")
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
