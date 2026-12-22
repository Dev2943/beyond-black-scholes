"""Reproducible data-quality report (Phase 4): ``python -m amopt.data.audit``.

Reads a Parquet store (and optionally a collection log), and writes ``quality_report.json`` and
``quality_report.md``. The report is a pure function of the stored rows, the log and the
calendar: no wall-clock time appears in it, so rerunning on the same store gives a
byte-identical report (its own SHA-256 is printed).

Contents, per dataset and underlying: provenance (with a banner whenever any row is synthetic
or a sample), session coverage against the exchange calendar (missing sessions listed), rows
per session, rejection and flag counts by reason, relative-spread quantiles by tenor bucket,
clock consistency (quote after retrieval, publication before the event, option-underlying
desynchronisation), duplicates and conflicts from the collection log, and the dataset
fingerprint from :mod:`amopt.data.datasets`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from amopt.data.calendar import TradingCalendar
from amopt.data.collect import read_log
from amopt.data.datasets import build_manifest
from amopt.data.licensing import load_registry
from amopt.data.store import ParquetStore

__all__ = ["TENOR_BUCKETS", "build_report", "main", "render_markdown"]

TENOR_BUCKETS: tuple[tuple[str, int, int], ...] = (
    ("0-7d", 0, 7),
    ("8-30d", 8, 30),
    ("31-90d", 31, 90),
    ("91-365d", 91, 365),
    (">365d", 366, 100_000),
)


def _bucket(days: int) -> str:
    for name, lo, hi in TENOR_BUCKETS:
        if lo <= days <= hi:
            return name
    return "expired"


def _q(xs: list[float]) -> dict[str, float | None]:
    if not xs:
        return {"n": 0, "p10": None, "p50": None, "p90": None}
    a = np.asarray(xs)
    return {
        "n": len(xs),
        "p10": round(float(np.quantile(a, 0.1)), 6),
        "p50": round(float(np.quantile(a, 0.5)), 6),
        "p90": round(float(np.quantile(a, 0.9)), 6),
    }


def build_report(
    store: ParquetStore, calendar: TradingCalendar, log: Sequence[dict[str, Any]] = ()
) -> dict[str, Any]:
    quotes = store.read_rows("option_quotes")
    unds = store.read_rows("underlying_quotes")
    rejs = store.read_rows("rejections")
    und_by_snap = {(u["snapshot_id"], u["underlying"]): u for u in unds}
    datasets: dict[str, Any] = {}
    by_ds: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for q in quotes:
        by_ds[q["dataset_id"]].append(q)
    for ds, rows in sorted(by_ds.items()):
        prov = Counter(r["provenance"] for r in rows)
        per_u: dict[str, Any] = {}
        for u in sorted({r["underlying"] for r in rows}):
            ur = [r for r in rows if r["underlying"] == u]
            days = sorted({r["trade_date"] for r in ur})
            sessions = calendar.sessions(days[0], days[-1])
            missing = [s.isoformat() for s in sessions if s not in set(days)]
            non_sessions = [d.isoformat() for d in days if not calendar.is_session(d)]
            per_day = Counter(r["trade_date"] for r in ur)
            rr = [x for x in rejs if x["dataset_id"] == ds and x["underlying"] == u]
            rej_ids = {
                (x["snapshot_id"], x["contract_id"]) for x in rr if x["severity"] == "reject"
            }
            spreads: dict[str, list[float]] = defaultdict(list)
            desync: list[float] = []
            future = early_pub = 0
            for r in ur:
                if r["quote_ts"] > r["retrieved_ts"]:
                    future += 1
                if r["published_ts"] < r["quote_ts"]:
                    early_pub += 1
                ul = und_by_snap.get((r["snapshot_id"], u))
                if ul is not None:
                    desync.append(abs((r["quote_ts"] - ul["quote_ts"]).total_seconds()))
                if (r["snapshot_id"], r["contract_id"]) in rej_ids:
                    continue
                b, a = r["bid"], r["ask"]
                if b is not None and a is not None and a + b > 0:
                    spreads[_bucket((r["expiry"] - r["trade_date"]).days)].append(
                        (a - b) / (0.5 * (a + b))
                    )
            per_u[u] = {
                "first_trade_date": days[0].isoformat(),
                "last_trade_date": days[-1].isoformat(),
                "sessions_in_range": len(sessions),
                "sessions_with_data": len(days),
                "missing_sessions": missing,
                "non_session_dates": non_sessions,
                "rows": len(ur),
                "rows_per_session": _q([float(v) for v in per_day.values()]),
                "rejected_rows": len(rej_ids),
                "reasons": dict(sorted(Counter(x["reason"] for x in rr).items())),
                "rel_spread_by_tenor": {
                    name: _q(spreads[name]) for name, _, _ in TENOR_BUCKETS if name in spreads
                },
                "clock_checks": {
                    "quote_after_retrieval": future,
                    "published_before_event": early_pub,
                    "underlying_desync_s": _q(desync),
                },
            }
        lic = store.registry.get(ds)
        try:
            fp = build_manifest(store, ds).fingerprint
        except Exception as e:  # manifest problems are reported, not raised
            fp = f"unavailable: {e}"
        logs = [x for x in log if x["dataset_id"] == ds]
        datasets[ds] = {
            "provenance": dict(sorted(prov.items())),
            "registered_provenance": lic.provenance if lic else None,
            "licence_status": lic.status if lic else "unregistered",
            "fingerprint": fp,
            "underlyings": per_u,
            "collection_log": {
                "runs": len(logs),
                "status": dict(sorted(Counter(x["status"] for x in logs).items())),
                "duplicates": sum(x.get("n_duplicates", 0) for x in logs),
                "conflicts": sum(x.get("n_conflicts", 0) for x in logs),
            },
        }
    kinds = sorted({p for d in datasets.values() for p in d["provenance"]})
    return {
        "report": "amopt data-quality report",
        "schema": "amopt.quality.v1",
        "provenance_present": kinds,
        "datasets": datasets,
    }


def render_markdown(rep: dict[str, Any]) -> str:
    out = ["# Data-quality report", ""]
    kinds = rep["provenance_present"]
    if any(k != "observed" for k in kinds):
        out += [
            f"> **Provenance: {', '.join(kinds)}.** Rows marked synthetic or sample are NOT "
            "market data; nothing in them is evidence about markets.",
            "",
        ]
    for ds, d in rep["datasets"].items():
        out += [
            f"## Dataset `{ds}`",
            "",
            f"- provenance: {d['provenance']} (registered: {d['registered_provenance']}, "
            f"licence status: {d['licence_status']})",
            f"- fingerprint: `{d['fingerprint']}`",
            f"- collection log: {d['collection_log']}",
            "",
        ]
        for u, x in d["underlyings"].items():
            out += [
                f"### {u}",
                "",
                f"- trade dates {x['first_trade_date']} .. {x['last_trade_date']}: "
                f"{x['sessions_with_data']} of {x['sessions_in_range']} sessions; missing: "
                f"{x['missing_sessions'] or 'none'}; non-session dates: "
                f"{x['non_session_dates'] or 'none'}",
                f"- rows {x['rows']}, per session {x['rows_per_session']}; rejected "
                f"{x['rejected_rows']}",
                f"- clock checks: {x['clock_checks']}",
                "",
                "| reason | count |",
                "|---|---|",
            ]
            out += [f"| {k} | {v} |" for k, v in x["reasons"].items()] or ["| (none) | 0 |"]
            out += [
                "",
                "| tenor | n | p10 | p50 | p90 (relative spread, accepted quotes) |",
                "|---|---|---|---|---|",
            ]
            out += [
                f"| {k} | {v['n']} | {v['p10']} | {v['p50']} | {v['p90']} |"
                for k, v in x["rel_spread_by_tenor"].items()
            ]
            out.append("")
    return "\n".join(out) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m amopt.data.audit")
    ap.add_argument("--store", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--log", type=Path)
    ap.add_argument("--licences", type=Path, default=Path("data/licences.toml"))
    ap.add_argument("--calendar-start", type=date.fromisoformat, default=date(2010, 1, 1))
    ap.add_argument("--calendar-end", type=date.fromisoformat, default=date(2028, 12, 31))
    a = ap.parse_args(argv)
    store = ParquetStore(a.store, load_registry(a.licences))
    cal = TradingCalendar(start=a.calendar_start, end=a.calendar_end)
    rep = build_report(store, cal, read_log(a.log) if a.log else ())
    a.out.mkdir(parents=True, exist_ok=True)
    js = json.dumps(rep, indent=2, sort_keys=True, default=str) + "\n"
    md = render_markdown(rep)
    (a.out / "quality_report.json").write_text(js, encoding="utf-8")
    (a.out / "quality_report.md").write_text(md, encoding="utf-8")
    print(f"quality_report.json sha256 {hashlib.sha256(js.encode()).hexdigest()}")
    print(f"quality_report.md   sha256 {hashlib.sha256(md.encode()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
