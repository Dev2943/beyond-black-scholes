"""Phase 10A data readiness: estimate reconciliation and a data quality and coverage report
(LOCAL ONLY, bounded memory).

* ``check_estimate`` compares the acquisition's ``estimate.json`` with the owner's records:
  the approved specification hash, and the estimated total of 80,628,011 rows. Combined with
  ``optionmetrics_acquire.reconcile`` (downloaded rows per part against the estimate), it
  shows that the download is the approved one and complete.
* ``quality_report`` reads the normalized option quotes one row group (one trading day) at
  a time, with a few columns only, and never opens a month at or after the holdout start.
  Per month and root it counts rows, sessions, two-sided quotes, adjusted contracts,
  non-standard multipliers, unknown settlement timings and exercise styles. It lists
  sessions without quotes against the XNYS calendar, split into early-close sessions (every
  quote excluded by the approved rule, because the quote time is undocumented) and
  unexplained ones, and rejection and flag reasons from the screens. The shareable view
  holds counts only (no prices, no contract identifiers).
* ``verified_coverage`` gives the months that actually contain quotes, from the two verified
  manifests only (acquisition ``full/manifest.json`` and normalization
  ``normalized/manifest.json``). It never opens a quote file: partition files are listed by
  name to check that each has a manifest entry. Every month must agree across the two
  manifests: the normalized month's recorded option-price input hash equals the verified
  download's, and its input row count equals the download's. A month with no rows or no
  trade dates is EMPTY, not covered. The owner's layout has 132 partitions (2015-01 to
  2025-12), and the last four are empty: coverage ends in August 2025.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from amopt.data.calendar import TradingCalendar

__all__ = [
    "APPROVED_SPEC_SHA256",
    "ESTIMATED_ROWS",
    "Coverage",
    "CoverageError",
    "check_estimate",
    "quality_report",
    "shareable",
    "verified_coverage",
]

#: the owner's records (2026-12-23 update): the approved full acquisition specification and
#: the estimated size of the historical dataset
APPROVED_SPEC_SHA256 = "24f6186fafa065eeafd8065a630afa70d8d3db7f7f02c535ef35a3c0cab3e7d3"
ESTIMATED_ROWS = 80_628_011
COLUMNS = (
    "trade_date",
    "root",
    "bid",
    "ask",
    "adjusted",
    "multiplier",
    "settle_timing",
    "exercise",
)


def _false(x: Any) -> Any:
    return pc.fill_null(x, False)


def _counts(t: pa.Table, cols: list[str]) -> dict[str, Counter[str]]:
    """Per-root counts of one row group, vectorized (no per-row Python loop)."""
    n = t.num_rows
    bid, ask = t.column("bid"), t.column("ask")
    two = _false(pc.and_(pc.greater(bid, 0), pc.greater(ask, bid)))
    adj = (
        _false(pc.cast(t.column("adjusted"), pa.bool_()))
        if "adjusted" in cols
        else pa.array([False] * n)
    )
    nsm = (
        _false(pc.not_equal(pc.cast(t.column("multiplier"), pa.float64()), 100.0))
        if "multiplier" in cols
        else pa.array([False] * n)
    )
    st = t.column("settle_timing") if "settle_timing" in cols else pa.array([None] * n, pa.string())
    unk = pc.invert(_false(pc.is_in(st, value_set=pa.array(["AM", "PM"]))))
    ex = (
        pc.utf8_upper(
            pc.utf8_slice_codeunits(
                pc.fill_null(pc.cast(t.column("exercise"), pa.string()), "?"), 0, 1
            )
        )
        if "exercise" in cols
        else pa.array(["?"] * n)
    )
    tb = pa.table(
        {
            "root": pc.cast(t.column("root"), pa.string()),
            "two": pc.cast(two, pa.int64()),
            "adj": pc.cast(adj, pa.int64()),
            "nsm": pc.cast(nsm, pa.int64()),
            "unk": pc.cast(unk, pa.int64()),
            "ex": ex,
        }
    )
    out: dict[str, Counter[str]] = defaultdict(Counter)
    agg = (
        tb.group_by("root")
        .aggregate(
            [("two", "sum"), ("adj", "sum"), ("nsm", "sum"), ("unk", "sum"), ("root", "count")]
        )
        .to_pylist()
    )
    for r in agg:
        out[r["root"]].update(
            {
                "rows": r["root_count"],
                "two_sided": r["two_sum"],
                "adjusted": r["adj_sum"],
                "non_standard_multiplier": r["nsm_sum"],
                "settlement_unknown": r["unk_sum"],
            }
        )
    for r in tb.group_by(["root", "ex"]).aggregate([("ex", "count")]).to_pylist():
        out[r["root"]][f"exercise_{r['ex']}"] += r["ex_count"]
    return out


def check_estimate(
    out: Path, *, approved: str = APPROVED_SPEC_SHA256, expected: int = ESTIMATED_ROWS
) -> dict[str, Any]:
    p = out / "estimate.json"
    if not p.exists():
        return {"status": "NO_ESTIMATE", "problems": ["estimate.json missing"]}
    est = json.loads(p.read_text())
    total = sum(int(r["rows"]) for r in est.get("parts", []))
    problems = []
    if est.get("spec_sha256") != approved:
        problems.append("estimate.json is not for the approved specification")
    if total != expected:
        problems.append(f"estimated rows {total:,} differ from the recorded {expected:,}")
    return {
        "status": "MATCH" if not problems else "DIFFERENT",
        "problems": problems,
        "estimate_rows": total,
        "parts": len(est.get("parts", [])),
        "spec_sha256": est.get("spec_sha256"),
    }


def quality_report(
    normalized: Path, *, holdout_start: date, calendar: TradingCalendar | None = None
) -> dict[str, Any]:
    cal = calendar or TradingCalendar()
    months = sorted((normalized / "option_quotes").glob("*.parquet"))
    per: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    sessions_seen: set[date] = set()
    sealed, opened = [], []
    first: date | None = None
    last: date | None = None
    for f in months:
        y, m = (int(x) for x in f.stem.split("-"))
        if date(y, m, 1) >= holdout_start:
            sealed.append(f.stem)  # listed, never opened
            continue
        opened.append(f.stem)
        pf = pq.ParquetFile(f)
        cols = [c for c in COLUMNS if c in pf.schema_arrow.names]
        for g in range(pf.metadata.num_row_groups):
            t = pf.read_row_group(g, columns=cols)
            if t.num_rows == 0:
                continue
            d = t.column("trade_date")[0].as_py()
            sessions_seen.add(d)
            first = d if first is None or d < first else first
            last = d if last is None or d > last else last
            for root, c in _counts(t, cols).items():
                per[f.stem][root].update(c)
            del t
    for mth in per:  # sessions per month
        per[mth]["_all"] = Counter(
            {"sessions": len({d for d in sessions_seen if d.strftime("%Y-%m") == mth})}
        )
    rej: Counter[str] = Counter()
    for f in sorted((normalized / "rejections").glob("*.parquet")):
        y, m = (int(x) for x in f.stem.split("-"))
        if date(y, m, 1) >= holdout_start:
            continue
        pf = pq.ParquetFile(f)
        col = "reason" if "reason" in pf.schema_arrow.names else None
        if col is None:
            continue
        for g in range(pf.metadata.num_row_groups):
            vc = pc.value_counts(pf.read_row_group(g, columns=[col]).column(col))
            for item in vc.to_pylist():
                rej[str(item["values"])] += int(item["counts"])
    missing: list[str] = []
    early: list[str] = []
    if first and last:
        expected = set(cal.sessions(first, last))
        gone = sorted(expected - sessions_seen)
        missing = [d.isoformat() for d in gone]
        early = [d.isoformat() for d in gone if cal.is_early_close(d)]
    return {
        "months_opened": opened,
        "months_sealed_not_opened": sealed,
        "first_session": first.isoformat() if first else None,
        "last_session": last.isoformat() if last else None,
        "sessions_with_quotes": len(sessions_seen),
        "sessions_without_quotes": missing,
        # early-close sessions: every quote excluded by the approved rule (quote time undocumented)
        "sessions_without_quotes_early_close": early,
        "sessions_without_quotes_unexplained": [d for d in missing if d not in early],
        "by_month_root": {m: {r: dict(c) for r, c in v.items()} for m, v in sorted(per.items())},
        "screen_reasons": dict(sorted(rej.items())),
    }


def shareable(rep: Mapping[str, Any]) -> dict[str, Any]:
    """Counts only: totals per root and year, reasons, coverage. No dates of individual
    missing sessions, no prices, no contract identifiers."""
    tot: dict[str, Counter[str]] = defaultdict(Counter)
    for m, roots in rep["by_month_root"].items():
        for r, c in roots.items():
            if r == "_all":
                continue
            tot[f"{m[:4]}:{r}"].update(c)
    return {
        "months_opened": len(rep["months_opened"]),
        "months_sealed_not_opened": len(rep["months_sealed_not_opened"]),
        "sessions_with_quotes": rep["sessions_with_quotes"],
        "sessions_without_quotes": len(rep["sessions_without_quotes"]),
        "sessions_without_quotes_early_close": len(rep["sessions_without_quotes_early_close"]),
        "sessions_without_quotes_unexplained": len(rep["sessions_without_quotes_unexplained"]),
        "totals_by_year_root": {k: dict(v) for k, v in sorted(tot.items())},
        "screen_reasons": rep["screen_reasons"],
    }


# ------------------------------------------------------------------- coverage
class CoverageError(ValueError):
    """The manifests do not establish the data's coverage."""


def _month_label_end(label: str) -> date:
    y, m = (int(x) for x in label.split("-"))
    return date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)


@dataclass(frozen=True)
class Coverage:
    """The months that contain quotes, from the verified manifests (no quote file opened).

    ``trade_dates`` is the manifest's count of distinct dates in the DOWNLOADED month,
    including dates whose rows normalization excluded entirely and any non-session date. So
    counts can show a month SHORT (fewer downloaded dates than sessions) but can never prove
    every session has a quote. ``early_close`` counts the XNYS early-close sessions of months
    where the manifest records early-close exclusions: on those sessions every quote is
    excluded by the approved rule (the quote time is undocumented), so they have no quotes.
    Session-level completeness is checked by the quality report on the development months,
    and at the single opening for the holdout (PR #13 hotfix H3)."""

    covered: tuple[str, ...]
    empty: tuple[str, ...]
    trade_dates: Mapping[str, int]
    sessions: Mapping[str, int]
    quotes: Mapping[str, int]
    normalized_manifest_sha256: str
    acquisition_manifest_sha256: str
    early_close: Mapping[str, int] = field(default_factory=dict)

    @property
    def first_month(self) -> str:
        return self.covered[0]

    @property
    def last_month(self) -> str:
        return self.covered[-1]

    @property
    def last_month_short(self) -> bool:
        """True when the last covered month has fewer downloaded dates than XNYS sessions."""
        return self.last_month in self.short_months()

    @property
    def end(self) -> date:
        """The last calendar day of the last covered month."""
        return _month_label_end(self.last_month)

    def short_months(self) -> dict[str, tuple[int, int]]:
        """Covered months with fewer DOWNLOADED dates than XNYS sessions: month -> (dates,
        sessions). An empty result does not mean every session has quotes (see the class)."""
        return {m: (self.trade_dates[m], self.sessions[m]) for m in self.covered
                if self.trade_dates[m] < self.sessions[m]}  # fmt: skip

    def sessions_excluded_by_rule(self, before: str | None = None) -> int:
        """Early-close sessions (all quotes excluded by the approved rule) in covered months,
        optionally only months before ``before`` (``YYYY-MM``)."""
        return sum(n for m, n in self.early_close.items()
                   if m in self.covered and (before is None or m < before))  # fmt: skip

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(self.record(), sort_keys=True).encode()).hexdigest()

    def record(self) -> dict[str, Any]:
        """Counts only: shareable."""
        return {
            "first_month": self.first_month,
            "last_month": self.last_month,
            "covered_months": len(self.covered),
            "empty_months": list(self.empty),
            "xnys_sessions": sum(self.sessions[m] for m in self.covered),
            "downloaded_dates": sum(self.trade_dates[m] for m in self.covered),
            "early_close_sessions_excluded_by_rule": self.sessions_excluded_by_rule(),
            "short_months": {k: list(v) for k, v in self.short_months().items()},
            "last_month_short": self.last_month_short,
            "session_check": "counts show short months only; sessions are checked by `quality`",
            "quotes": sum(self.quotes[m] for m in self.covered),
            "normalized_manifest_sha256": self.normalized_manifest_sha256,
            "acquisition_manifest_sha256": self.acquisition_manifest_sha256,
        }


#: the approved Phase 4 rule's exclusion reason (normalize_option_prices)
EARLY_CLOSE_REASON = "early-close session (quote time undocumented)"


def verified_coverage(
    out: Path, *, mode: str = "full", calendar: TradingCalendar | None = None
) -> Coverage:
    """The data's genuine coverage from the acquisition and normalization manifests under
    ``out`` (``data/wrds``). Raises ``CoverageError`` unless both manifests exist, agree on
    every month, and every partition file has an entry. Quote files are never opened."""
    cal = calendar or TradingCalendar()
    npath = out / "normalized" / "manifest.json"
    apath = out / mode / "manifest.json"
    for p in (npath, apath):
        if not p.exists():
            raise CoverageError(f"{p} is missing: coverage cannot be established without it")
    nraw, araw = npath.read_bytes(), apath.read_bytes()
    months: Mapping[str, Any] = json.loads(nraw).get("months") or {}
    parts: Mapping[str, Any] = json.loads(araw).get("parts") or {}
    if not months:
        raise CoverageError(f"{npath} records no months")
    files = {f.stem for f in (out / "normalized" / "option_quotes").glob("*.parquet")}
    unlisted = sorted(files - set(months))
    if unlisted:
        raise CoverageError(f"partition files without a normalization manifest entry: {unlisted}")
    missing = sorted(set(months) - files)
    if missing:
        raise CoverageError(f"manifest months without a partition file: {missing}")
    covered: list[str] = []
    empty: list[str] = []
    td: dict[str, int] = {}
    ss: dict[str, int] = {}
    qq: dict[str, int] = {}
    ec: dict[str, int] = {}
    for label in sorted(months):
        ent = months[label]
        key = f"option_price/{label}"
        part = parts.get(key)
        if part is None:
            raise CoverageError(f"{label}: no verified download part {key}")
        dep = ((ent.get("dependencies") or {}).get("inputs") or {}).get(key)
        if dep != part.get("sha256"):
            raise CoverageError(
                f"{label}: the normalized month was made from another download of {key}"
            )
        for k in ("rows_in", "quotes", "trade_dates"):
            if not isinstance(ent.get(k), int):
                raise CoverageError(f"{label}: the normalization manifest lacks {k}")
        if ent["rows_in"] != part.get("rows"):
            raise CoverageError(
                f"{label}: {ent['rows_in']:,} rows normalized but {part.get('rows')} downloaded"
            )
        y, m = (int(x) for x in label.split("-"))
        td[label], qq[label] = ent["trade_dates"], ent["quotes"]
        month_sessions = cal.sessions(date(y, m, 1), _month_label_end(label))
        ss[label] = len(month_sessions)
        if (ent.get("excluded_by_reason") or {}).get(EARLY_CLOSE_REASON, 0) > 0:
            ec[label] = sum(1 for d in month_sessions if cal.is_early_close(d))
        (covered if ent["quotes"] > 0 and ent["trade_dates"] > 0 else empty).append(label)
    if not covered:
        raise CoverageError("no month contains quotes")
    gaps = [e for e in empty if covered[0] < e < covered[-1]]
    if gaps:
        raise CoverageError(f"empty months inside the coverage: {gaps}; investigate before use")
    return Coverage(
        covered=tuple(covered),
        empty=tuple(empty),
        trade_dates=td,
        sessions=ss,
        quotes=qq,
        normalized_manifest_sha256=hashlib.sha256(nraw).hexdigest(),
        acquisition_manifest_sha256=hashlib.sha256(araw).hexdigest(),
        early_close=ec,
    )
