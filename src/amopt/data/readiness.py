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
  sessions without quotes against the XNYS calendar, and rejection and flag reasons from
  the screens. The shareable view holds counts only (no prices, no contract identifiers).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from amopt.data.calendar import TradingCalendar

__all__ = [
    "APPROVED_SPEC_SHA256",
    "ESTIMATED_ROWS",
    "check_estimate",
    "quality_report",
    "shareable",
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
    if first and last:
        expected = set(cal.sessions(first, last))
        missing = sorted(d.isoformat() for d in expected - sessions_seen)
    return {
        "months_opened": opened,
        "months_sealed_not_opened": sealed,
        "first_session": first.isoformat() if first else None,
        "last_session": last.isoformat() if last else None,
        "sessions_with_quotes": len(sessions_seen),
        "sessions_without_quotes": missing,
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
        "totals_by_year_root": {k: dict(v) for k, v in sorted(tot.items())},
        "screen_reasons": rep["screen_reasons"],
    }
