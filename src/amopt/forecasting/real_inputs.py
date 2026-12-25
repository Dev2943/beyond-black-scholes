"""Supporting inputs of the real research market, through the VALIDATED adapters (LOCAL ONLY).

Corrected after the PR #12 audit (D): the research entry point no longer interprets
OptionMetrics fields itself. Every row of the downloaded ``security_price``,
``distribution``, ``zero_curve`` and ``index_dividend`` parts goes through the Phase 4/5
normalizers in ``amopt.data.adapters.optionmetrics``, which carry the approved rules:

* **spots** (``normalize_security_prices``): the official close; a negative close is the
  closing bid/ask average and is used as the mid of bid/ask only when low/high carry them,
  otherwise the session has NO spot (it is never ``abs(close)``). Non-sessions are
  dropped. A session without a spot yields no origin for that underlying (counted).
* **dividends** (``normalize_distributions``): declared cash dividends only, public from
  the open of the session after the declaration date. Excluded and counted:
  - cancelled;
  - projected (vendor estimates);
  - non-cash types (sent to corporate-action review);
  - ``approx_flag`` set;
  - non-USD;
  - no declaration date or amount. A declaration date outside the calendar range (a
    placeholder such as 1900-01-01) or more than 366 days before the ex-date counts as NO
    declaration date: it is never replaced by another date (``normalize_distributions``);
  - an ex-date that is not a session.

  Regular and special cash dividends are both kept; the ex-date forecaster uses the
  ex-dates known at each origin (``engine.History.expected_ex_dates``).
* **zero curve** (``normalize_zero_curve``): continuously compounded, Actual/365, with the
  unit passed explicitly (``percent``, confirmed by the owner on the sample).
* **index dividend yield** (``normalize_vendor_analytics``): the manual does not state the
  unit, so it is checked from the values (``yield_unit``) and the run stops if unclear.

Persistent contract identity, settlement, adjusted contracts and exercise style are handled
in ``real_data.prepare_panel`` on the normalized option quotes (``contract_exclusion``).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from amopt.data.adapters import optionmetrics as om
from amopt.data.adapters.optionmetrics import DECLARATION_REASONS
from amopt.data.calendar import NEW_YORK, TradingCalendar

__all__ = ["SupportingInputs", "supporting_inputs", "yield_unit"]

DATASETS = ("security_price", "distribution", "zero_curve", "index_dividend")


@dataclass
class SupportingInputs:
    spots: dict[str, dict[date, float]]
    dividends: dict[str, list[tuple[date, float, date]]]
    curves: dict[date, list[tuple[int, float]]]
    yields: dict[str, float]
    report: dict[str, Any] = field(default_factory=dict)
    #: LOCAL diagnostics (dates, raw vendor values): never in the report, never shared
    local_issues: list[str] = field(default_factory=list)
    #: LOCAL: (underlying, ex-date) of excluded dividends with no kept dividend on the same
    #: ex-date: dividends the market does not know (for the sensitivity analysis)
    lost_dividends: list[tuple[str, date]] = field(default_factory=list)

    def fingerprint_view(self) -> dict[str, Any]:
        return {"spots": self.spots, "dividends": self.dividends, "curves": self.curves,
                "yields": self.yields}  # fmt: skip


def _rows(paths: Iterable[Path]) -> Iterable[dict[str, Any]]:
    for p in paths:
        if p.exists():
            yield from pq.read_table(p).to_pylist()


def yield_unit(values: list[float]) -> str:
    """'percent' if the median annual index yield lies in [0.2, 10], 'decimal' if in
    [0.002, 0.1]; otherwise raise (the unit is never assumed)."""
    if not values:
        raise ValueError("no index dividend yield in the training window")
    med = sorted(values)[len(values) // 2]
    if 0.2 <= med <= 10:
        return "percent"
    if 0.002 <= med <= 0.1:
        return "decimal"
    raise ValueError(f"index dividend yield median {med}: unit unclear, stopping")


def supporting_inputs(
    out: Path,
    *,
    secids: Mapping[str, int],
    underlyings: Iterable[str],
    american: Mapping[str, bool],
    years: Iterable[int],
    last_day: date,
    yield_window: tuple[date, date],
    zero_unit: str,
    calendar: TradingCalendar | None = None,
) -> SupportingInputs:
    """Read ``out/full/<dataset>/<year>.parquet`` for the years requested (never a year
    after ``last_day``'s year, so the sealed holdout years are never read), through the
    validated normalizers. ``zero_unit``: the owner-confirmed unit of the zero curve."""
    cal = calendar or TradingCalendar()
    ys = sorted(y for y in years if y <= last_day.year)
    labels = list(underlyings)
    tick = {int(secids[u]): u for u in labels if u in secids}
    missing = [u for u in labels if u not in secids]
    if missing:
        raise ValueError(f"no secid for {missing} (run the secids step)")

    def parts(ds: str, first: int | None = None) -> list[Path]:
        return [out / "full" / ds / f"{y}.parquet" for y in range(first or ys[0], ys[-1] + 1)]

    report: dict[str, Any] = {"years": ys, "last_day": last_day.isoformat()}
    # spots
    spots: dict[str, dict[date, float]] = defaultdict(dict)
    no_value: Counter[str] = Counter()
    for q in om.normalize_security_prices(_rows(parts("security_price")), ticker_by_secid=tick,
                                          calendar=cal):  # fmt: skip
        if q.trade_date > last_day:
            continue
        if q.last is not None:
            spots[q.underlying][q.trade_date] = float(q.last)
        elif q.bid is not None and q.ask is not None:
            spots[q.underlying][q.trade_date] = 0.5 * (float(q.bid) + float(q.ask))
        else:
            no_value[q.underlying] += 1
    report["spot_sessions"] = {u: len(spots.get(u, {})) for u in labels}
    report["spot_sessions_without_value"] = dict(no_value)
    # dividends (one year earlier, so the first year's ex-date forecasts have history)
    db = om.normalize_distributions(_rows(parts("distribution", ys[0] - 1)), ticker_by_secid=tick,
                                    calendar=cal)  # fmt: skip
    divs: dict[str, list[tuple[date, float, date]]] = defaultdict(list)
    for d in db.dividends:
        if d.ex_date > last_day or d.declaration_ts is None or d.amount is None:
            continue
        known = d.declaration_ts.astimezone(NEW_YORK).date()  # the session whose open publishes it
        if known > last_day:
            continue  # declared after the validation end: not part of the period
        divs[d.underlying].append((d.ex_date, float(d.amount), known))
    report["dividends_kept"] = {u: len(v) for u, v in divs.items()}
    report["dividends_excluded"] = db.excluded
    report["dividends_excluded_by_underlying"] = db.excluded_by_underlying
    report["dividends_flagged"] = db.flagged
    # an excluded row whose ex-date also has a KEPT dividend of the same underlying loses no
    # dividend (a vendor duplicate); the others are dividends the market will not know
    kept_ex = {(d.underlying, d.ex_date) for d in db.dividends}
    decl = DECLARATION_REASONS
    dup = [r for r in db.excluded_rows if r[3] in decl and (r[0], r[1]) in kept_ex]
    lost = [r for r in db.excluded_rows if r[3] in decl and (r[0], r[1]) not in kept_ex]
    report["dividends_excluded_declaration"] = {
        "with_a_kept_dividend_on_the_same_ex_date": len(dup),
        "without_one (dividends unknown to the market)": len(lost),
    }
    same = "a kept dividend has the same ex-date (no dividend lost)"
    alone = "NO kept dividend on this ex-date (unknown to the market)"
    local = [f"{u} ex {ex}: amount {amt}; {why}; {same if (u, ex) in kept_ex else alone}"
             for u, ex, amt, why in db.excluded_rows if why in decl]  # fmt: skip
    report["dividends_special_kept"] = sum(1 for d in db.dividends if d.kind == "special")
    # zero curve
    curves: dict[date, list[tuple[int, float]]] = defaultdict(list)
    for r in om.normalize_zero_curve(_rows(parts("zero_curve")), calendar=cal, rate_unit=zero_unit):
        if r.curve_date <= last_day:
            curves[r.curve_date].append((round(r.tenor_years * 365.0), float(r.rate_cc)))
    report["curve_sessions"] = len(curves)
    report["zero_unit"] = zero_unit
    # index dividend yields (European underlyings only; the ETF's cash dividends are explicit)
    yields: dict[str, float] = {}
    an = om.normalize_vendor_analytics("index_dividend", _rows(parts("index_dividend")),
                                       ticker_by_secid=tick, calendar=cal)  # fmt: skip
    for u in labels:
        if american.get(u, False):
            continue
        vals = [float(a.value) for a in an if a.underlying == u and a.value is not None
                and yield_window[0] <= a.as_of <= yield_window[1]]  # fmt: skip
        unit = yield_unit(vals)
        yields[u] = sum(vals) / len(vals) / (100.0 if unit == "percent" else 1.0)
        report[f"yield_unit:{u}"] = unit
    return SupportingInputs(dict(spots), dict(divs), dict(curves), yields, report,
                            [*local, *db.issues],
                            sorted({(u, ex) for u, ex, _a, _w in lost}))  # fmt: skip
