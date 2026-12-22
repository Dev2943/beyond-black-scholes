"""Dividend announcements, schedules and ex-dates as point-in-time records (Phase 4).

Three kinds of dividend information reach a forecaster at different times:

1. the schedule (ex, record and pay dates), which SPY's sponsor publishes for the whole year in
   advance;
2. the declared amount, announced shortly before the ex-date;
3. our own forecast of an amount not yet declared.

Vendors sometimes report the schedule publication date in a "declaration date" field even
though the amount came later; the adapter must map that field to ``schedule_published_ts``
unless the source states that the amount was published then (R-4-07).

Rules (:func:`to_pit_records`):

* a declared amount becomes a ``dividend_announced`` record, available from ``declaration_ts``;
* a schedule (no amount) and a forecast become ``dividend_forecast`` records. A PIT view hides
  them unless forecasts are explicitly allowed, and leakage check L4 fails a pipeline that uses
  them without the flag;
* the effective time is the open of the ex-date session (the price drop happens there).

:func:`pricing_dividends` turns what a view can see into the (time in years, amount) schedule
the pricing engines take.
"""

from __future__ import annotations

from datetime import datetime

from amopt.data.calendar import TradingCalendar
from amopt.data.pit import PITRecord, PITView
from amopt.data.schema import DividendRow, SchemaError

__all__ = ["YEAR_SECONDS", "pricing_dividends", "to_pit_records", "unpriced_schedules"]

YEAR_SECONDS = 365.0 * 86400.0  # ACT/365 on elapsed time, the convention of amopt.pricing


def to_pit_records(row: DividendRow, calendar: TradingCalendar) -> list[PITRecord]:
    if not calendar.is_session(row.ex_date):
        raise SchemaError(f"ex-date {row.ex_date} of {row.dividend_id} is not a session")
    effective = calendar.open_utc(row.ex_date)
    base = {
        "dividend_id": row.dividend_id,
        "underlying": row.underlying,
        "kind_": row.kind,
        "status": row.status,
        "currency": row.currency,
        "ex_date": row.ex_date.isoformat(),
        "record_date": row.record_date.isoformat() if row.record_date else None,
        "pay_date": row.pay_date.isoformat() if row.pay_date else None,
        "source": row.source,
    }
    out: list[PITRecord] = []
    if row.status == "declared":
        assert row.declaration_ts is not None  # schema invariant
        pub = row.declaration_ts
        out.append(
            PITRecord(
                f"div:{row.dividend_id}:declared",
                "dividend_announced",
                row.underlying,
                pub,
                pub,
                row.ingested_ts or pub,
                effective,
                {**base, "amount": row.amount},
                row.revised_ts,
                f"div:{row.supersedes}:declared" if row.supersedes else None,
                row.vintage_known,
            )
        )
    if row.schedule_published_ts is not None or row.status != "declared":
        sched = row.schedule_published_ts or row.declaration_ts
        assert sched is not None  # schema invariant
        pub = sched
        amount = row.amount if row.status == "forecast" else None
        tag = "forecast" if amount is not None else "schedule"
        # the publication time is part of the id: a declared row and the earlier scheduled row
        # of the same dividend describe the same schedule record (deduplicated by id)
        out.append(
            PITRecord(
                f"div:{row.dividend_id}:{tag}:{pub.isoformat()}",
                "dividend_forecast",
                row.underlying,
                pub,
                pub,
                row.ingested_ts or pub,
                effective,
                {
                    **base,
                    "status": "forecast" if amount is not None else "scheduled",
                    "amount": amount,
                },
                vintage_known=row.vintage_known,
            )
        )
    return out


def pricing_dividends(
    view: PITView, underlying: str, origin: datetime, expiry_ts: datetime
) -> tuple[list[tuple[float, float]], bool]:
    """(t_years, amount) for dividends with ex-date open in (origin, expiry], from what the view
    can see, and whether any forecast amount was used.

    Announced amounts take precedence over forecasts for the same dividend id; schedules
    without an amount contribute nothing (an unknown amount is not zero, so a caller that needs
    a complete schedule must check for them: :func:`unpriced_schedules`)."""
    announced: dict[str, PITRecord] = {}
    forecast: dict[str, PITRecord] = {}
    for r in view.records(key=underlying):
        if r.kind == "dividend_announced":
            announced[str(r.payload["dividend_id"])] = r
        elif r.kind == "dividend_forecast" and r.payload.get("amount") is not None:
            forecast[str(r.payload["dividend_id"])] = r
    used_forecast = False
    out: list[tuple[float, float]] = []
    for did in sorted(set(announced) | set(forecast)):
        r = announced.get(did) or forecast[did]
        if not origin < r.effective_ts <= expiry_ts:
            continue
        used_forecast |= did not in announced
        out.append(
            ((r.effective_ts - origin).total_seconds() / YEAR_SECONDS, float(r.payload["amount"]))
        )
    return sorted(out), used_forecast


def unpriced_schedules(
    view: PITView, underlying: str, origin: datetime, expiry_ts: datetime
) -> list[str]:
    """Scheduled dividends (dates known, amount not) with ex-date in (origin, expiry]."""
    seen = {str(r.payload["dividend_id"]) for r in view.records("dividend_announced", underlying)}
    return sorted(
        str(r.payload["dividend_id"])
        for r in view.records("dividend_forecast", underlying)
        if r.payload.get("amount") is None
        and str(r.payload["dividend_id"]) not in seen
        and origin < r.effective_ts <= expiry_ts
    )
