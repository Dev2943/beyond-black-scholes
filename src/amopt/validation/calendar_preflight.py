"""Calendar preflight of the development panel (Phase 10A calendar hotfix).

Before hours of observation, every distinct (root, expiry, settlement) in the panel is
classified by ``amopt.data.expiry.classify_expiry``:

* ``session``: settles at that session's open (AM) or close (PM; the early close on an
  early-close day);
* ``closure`` with a documented rule: settles by that rule, and only once the closure is
  public (rows observed before the announcement use the listed date's regular hours);
* everything else is **unresolved**: never shifted, its quotes excluded from the market.

The report is aggregate (counts and expiry dates; no price) and states every exclusion and
every unresolved convention. It also checks what the rules assume:

* no quote is dated after its expiry, or after a closure's last trading session;
* no dividend of the underlying goes ex after a resolved closure's last trading session and
  up to the day index the contract's expiry maps to (the first session after the closed
  day); the dividend schedule of such an option would otherwise include it. A violation
  makes the convention unresolved for that underlying (``conflicts``).

``status`` is "pass" when nothing is unresolved, "excluding" when unresolved rows will be
excluded, and "stop" when the panel violates an assumption the rules need (a conflict, an
unknown settlement code, or a quote dated after its expiry).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from amopt.data.calendar import TradingCalendar
from amopt.data.expiry import CLOSURES, classify_expiry

__all__ = ["PREFLIGHT_VERSION", "CalendarPreflight", "calendar_preflight"]

PREFLIGHT_VERSION = 1


@dataclass(frozen=True)
class CalendarPreflight:
    status: str  # pass | excluding | stop
    report: dict[str, Any]

    @property
    def excluded_rows(self) -> int:
        return int(self.report["excluded"]["rows"])

    def shareable(self) -> dict[str, Any]:
        """Counts and short labels only (``assert_shareable``); the full report is private."""
        r = self.report
        return {
            "version": r["version"], "status": self.status, "rows": r["rows"],
            "expiry_groups": r["expiries"], "non_session": r["non_session"],
            "excluded": r["excluded"], "unresolved_groups": len(r["unresolved"]),
            "resolved_groups": sum(1 for g in r["groups"] if g["resolved"]),
            "resolved_groups_observed_before_announcement":
                r["resolved_groups_observed_before_announcement"],
            "conflicts": len(r["conflicts"]),
            "unknown_settlement_codes": len(r["unknown_settlement_codes"]),
            "quoted_after_expiry": len(r["quoted_after_expiry"]),
            "unresolved_by_kind": dict(sorted(Counter(u["kind"] for u in r["unresolved"]).items())),
            "closures_with_rules": sorted(r["closures_recorded"]),
        }  # fmt: skip

    def summary(self) -> str:
        r = self.report
        ex = r["excluded"]
        return (
            f"calendar preflight: {r['rows']:,} rows, {r['expiries']:,} (root, expiry, "
            f"settlement) groups; non-session expiries: {r['non_session']['groups']} groups, "
            f"{r['non_session']['rows']:,} rows ({r['non_session']['resolved_rows']:,} resolved by "
            f"a documented rule); excluded: {ex['rows']:,} rows of {ex['contracts']:,} "
            f"contracts; unresolved conventions: {len(r['unresolved'])}; status {self.status}"
        )


def calendar_preflight(
    panel: Path,
    *,
    cal: TradingCalendar | None = None,
    dividends: Mapping[str, Sequence[tuple[date, float, date]]] | None = None,
    progress: Callable[[str], None] | None = None,
) -> CalendarPreflight:
    """Scan ``panel`` (one row group at a time, four columns) and classify its expiries.
    ``dividends``: the supporting inputs' kept dividends per underlying (ex date first)."""
    cal = cal or TradingCalendar()
    pf = pq.ParquetFile(panel)
    cols = ["date", "contract_id", "underlying", "root", "expiry", "settlement"]
    rows: Counter[tuple[str, date, str]] = Counter()
    first: dict[tuple[str, date, str], date] = {}
    last: dict[tuple[str, date, str], date] = {}
    under: dict[tuple[str, date, str], set[str]] = defaultdict(set)
    ids: dict[tuple[str, date, str], set[str]] = defaultdict(set)
    n_rows = 0
    every = max(1, pf.metadata.num_row_groups // 10)
    for g in range(pf.metadata.num_row_groups):
        t = pf.read_row_group(g, columns=cols)
        n_rows += t.num_rows
        agg = t.group_by(["root", "expiry", "settlement", "underlying"]).aggregate(
            [("date", "count"), ("date", "min"), ("date", "max")]
        )
        for r in agg.to_pylist():
            k = (r["root"], r["expiry"], r["settlement"])
            rows[k] += r["date_count"]
            first[k] = min(first.get(k, r["date_min"]), r["date_min"])
            last[k] = max(last.get(k, r["date_max"]), r["date_max"])
            under[k].add(r["underlying"])
        # contract counts only where they matter (non-session expiries are rare)
        exp = t.column("expiry").to_pylist()
        odd = {e for e in set(exp) if e is not None and not _is_session(cal, e)}
        if odd:
            cids = t.column("contract_id").to_pylist()
            roots = t.column("root").to_pylist()
            sets = t.column("settlement").to_pylist()
            for cid, root, e, s in zip(cids, roots, exp, sets, strict=True):
                if e in odd:
                    ids[(root, e, s)].add(cid)
        if progress is not None and ((g + 1) % every == 0 or g + 1 == pf.metadata.num_row_groups):
            progress(f"calendar preflight: row group {g + 1:,}/{pf.metadata.num_row_groups:,}")
    groups: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    conflicts: list[str] = []
    bad_codes: list[str] = []
    late: list[str] = []
    kinds: Counter[str] = Counter()
    excl_rows, excl_contracts = 0, 0
    ns_rows, ns_resolved, ns_groups = 0, 0, 0
    pre_announcement = 0
    for k in sorted(rows, key=lambda x: (x[1], x[0], x[2])):
        root, e, s = k
        if s not in ("AM", "PM"):
            bad_codes.append(f"{root} {e} settlement {s!r}")
            continue
        if last[k] > e:
            late.append(f"{root} {e} {s}: quoted on {last[k]}, after its expiry")
        v = classify_expiry(cal, e, s)
        if v.kind == "session":
            continue
        ns_groups += 1
        ns_rows += rows[k]
        kinds[v.kind] += rows[k]
        item = {"root": root, "expiry": e.isoformat(), "weekday": e.strftime("%A"),
                "settlement": s, "kind": v.kind, "resolved": v.resolved, "rows": rows[k],
                "contracts": len(ids[k]), "first_quote": first[k].isoformat(),
                "last_quote": last[k].isoformat(), "rule": v.reason}  # fmt: skip
        if v.resolved:
            c = CLOSURES[e]
            if last[k] > c.last_session:
                late.append(f"{root} {e} {s}: quoted on {last[k]}, after the last trading "
                            f"session {c.last_session}")  # fmt: skip
            nxt = cal.next_session(e)
            for u in sorted(under[k]):
                for ex, _amt, _known in (dividends or {}).get(u, []):
                    if c.last_session < ex <= nxt:
                        conflicts.append(f"{u} dividend ex {ex} falls between {root} {e}'s last "
                                         f"trading session {c.last_session} and {nxt}")  # fmt: skip
            item["announced"] = c.announced.isoformat()
            item["last_trading_session"] = c.last_session.isoformat()
            item["sources"] = list(c.sources)
            ns_resolved += rows[k]
            if first[k] < c.announced:
                pre_announcement += 1
            item["observed_before_announcement"] = first[k] < c.announced
        else:
            excl_rows += rows[k]
            excl_contracts += len(ids[k])
            unresolved.append(item)
        groups.append(item)
    status = "stop" if (conflicts or bad_codes or late) else ("excluding" if unresolved else "pass")
    report = {
        "version": PREFLIGHT_VERSION,
        "panel": panel.name,
        "rows": n_rows,
        "expiries": len(rows),
        "calendar": f"{cal.name} {cal.start}..{cal.end}",
        "non_session": {
            "groups": ns_groups,
            "rows": ns_rows,
            "resolved_rows": ns_resolved,
            "rows_by_kind": dict(sorted(kinds.items())),
        },
        "excluded": {"rows": excl_rows, "contracts": excl_contracts},
        "resolved_groups_observed_before_announcement": pre_announcement,
        "groups": groups,
        "unresolved": unresolved,
        "conflicts": conflicts,
        "unknown_settlement_codes": bad_codes,
        "quoted_after_expiry": late,
        "closures_recorded": {
            d.isoformat(): {
                "announced": c.announced.isoformat(),
                "last_session": c.last_session.isoformat(),
                "pm": c.pm_rule,
                "am": c.am_rule,
            }
            for d, c in sorted(CLOSURES.items())
        },
    }
    return CalendarPreflight(status, report)


def _is_session(cal: TradingCalendar, d: date) -> bool:
    try:
        return cal.is_session(d)
    except ValueError:  # outside the calendar's range: not a session
        return False
