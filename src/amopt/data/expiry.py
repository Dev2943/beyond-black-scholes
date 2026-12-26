"""Option expiry dates that are not exchange sessions (Phase 10A calendar hotfix).

A listed expiry date normally is a session, and the series settles at that session's open
(AM: the opening-price settlement value) or close (PM: the closing-price settlement value).
This module decides what happens when the expiry date in the data is **not** a session, and
refuses to guess where no documented rule applies.

**What the exchanges do.** For days known to be closed when a series is listed (weekends,
scheduled holidays), the expiration date itself is moved before the series is listed: a
weekly that would expire on a closed Tuesday to Friday expires on the business day before
it, and a Monday weekly on the business day after it [Cboe Rules 4.5(d) and 4.13(e), e.g.
SR-CBOE-2026-089, SR-CBOE-2025-004]. The listed expiration date is then a session, so a
vendor ``exdate`` on such a day is not an exchange expiration date. Standard options before
February 2015 expired on the Saturday after the last trading day; the OptionMetrics adapter
maps those Saturdays to the preceding session at ingestion (``optionmetrics.py``), so none
should reach this module.

**Unscheduled closures** happen after a series is listed, so its listed expiration date
stays on the closed day and the exchanges publish how it settles. Only closures whose rule
is documented and recorded in :data:`CLOSURES` are resolved:

* **2018-12-05**, the national day of mourning for President George H. W. Bush, announced
  by NYSE and Cboe on Saturday 2018-12-01. Options expiring 2018-12-05 last traded on
  2018-12-04: SPY's last trading date was 2018-12-04, and SPX and XSP series expiring
  2018-12-05 closed at 4:00 p.m. ET on 2018-12-04 (a broker's client notice of 2018-12-04,
  reproduced on the Andlil forum; its issuer is not named there). CME
  moved its equity options expiring 2018-12-05 to expire on 2018-12-04 (SER-8289; Clearing
  Advisory 18-474). OCC processed the expiration on 2018-12-05 with unchanged timeframes,
  and the contrary-exercise cut-off was moved to 10:00 a.m. ET on 2018-12-05 (FINRA
  Information Notice 2018-12-04, citing OCC). So a **PM**-settled series' settlement value is
  the **close of 2018-12-04**. No rule for an AM-settled S&P 500 or SPY series on that day
  is recorded here, and the one AM-settled product whose rule was published (VIX weekly
  options) moved its settlement one day LATER (SOQ of 2018-12-06). An AM series expiring
  2018-12-05 is therefore left unresolved rather than assigned either day.

**No lookahead.** The closure was not known before its announcement. An observation made on
a session before ``announced`` uses the settlement time the market then expected: the
listed date at regular hours (09:30 ET for AM, 16:00 ET for PM). From the announcement on,
it uses the documented rule. A forecast uses what was known at its ORIGIN (``as_of``).

Every other non-session expiry is **unresolved**: the preflight
(``amopt.validation.calendar_preflight``) reports it, and the market excludes its quotes.
It never shifts such a date.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any

from amopt.data.calendar import NEW_YORK, CalendarCoverageError, TradingCalendar

__all__ = [
    "CLOSURES",
    "Closure",
    "ExpiryClass",
    "UnresolvedExpiryError",
    "classify_expiry",
    "settlement_utc",
]

REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE = time(16, 0)


class UnresolvedExpiryError(ValueError):
    """An expiry date that is not a session and has no documented settlement rule."""


@dataclass(frozen=True)
class Closure:
    day: date  # the closed weekday that some listed series expire on
    announced: date  # the first calendar day on which the closure was public
    last_session: date  # the last trading session of the series expiring on ``day``
    pm_rule: str | None  # the documented PM settlement, or None (unresolved)
    am_rule: str | None  # the documented AM settlement, or None (unresolved)
    sources: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.announced <= self.last_session < self.day:
            raise ValueError(f"closure {self.day}: needs announced <= last_session < day")


CLOSURES: dict[date, Closure] = {
    date(2018, 12, 5): Closure(
        day=date(2018, 12, 5),
        announced=date(2018, 12, 1),
        last_session=date(2018, 12, 4),
        pm_rule="settlement value from the close of 2018-12-04 (last trading day)",
        am_rule=None,
        sources=(
            "Cboe Global Markets press release, 2018-12-01: U.S. exchanges closed 2018-12-05",
            "broker client notice, 2018-12-04 (reproduced on the Andlil forum, issuer not "
            "named): SPY options expiring 2018-12-05 last trade "
            "2018-12-04; SPX and XSP series expiring 2018-12-05 close at 4:00 p.m. ET on "
            "2018-12-04; VIX weekly settlement by SOQ on 2018-12-06",
            "CME Group SER-8289 and Clearing Advisory 18-474, 2018-12-03: equity options "
            "expiring 2018-12-05 moved to expire on 2018-12-04",
            "FINRA Information Notice, 2018-12-04 (citing OCC Information Memo #44125): "
            "contrary exercise cut-off 10:00 a.m. ET on 2018-12-05; OCC timeframes unchanged",
        ),
    ),
}


@dataclass(frozen=True)
class ExpiryClass:
    kind: str  # session | closure | weekend | holiday | adhoc | outside
    resolved: bool
    reason: str


def classify_expiry(cal: TradingCalendar, expiry: date, settlement: str) -> ExpiryClass:
    """How ``expiry`` settles for a series of ``settlement`` timing (AM or PM)."""
    if settlement not in ("AM", "PM"):
        raise ValueError(f"unknown settlement timing {settlement!r}")
    try:
        if cal.is_session(expiry):
            return ExpiryClass("session", True, "a session: its regular open or close")
    except CalendarCoverageError:
        return ExpiryClass("outside", False, "outside the calendar's range")
    c = CLOSURES.get(expiry)
    if c is not None:
        rule = c.pm_rule if settlement == "PM" else c.am_rule
        if rule is not None:
            return ExpiryClass("closure", True, f"unscheduled closure: {rule}")
        return ExpiryClass(
            "closure", False, f"unscheduled closure {expiry}: no documented {settlement} rule"
        )
    if expiry.weekday() >= 5:
        return ExpiryClass(
            "weekend", False, "a weekend: Saturday expirations are mapped at ingestion; none "
            "should remain, and no rule is assumed"
        )  # fmt: skip
    if expiry in _adhoc(cal):
        return ExpiryClass(
            "adhoc", False, f"unscheduled closure {expiry} with no rule recorded in CLOSURES"
        )
    return ExpiryClass(
        "holiday", False, "a scheduled holiday: the exchanges list such series on the adjusted "
        "business day, so this date is not an exchange expiration date and is not shifted"
    )  # fmt: skip


def _adhoc(cal: TradingCalendar) -> set[date]:
    raw: Any = cal._cal.adhoc_holidays
    return {d.date() for d in raw}


def settlement_utc(cal: TradingCalendar, expiry: date, settlement: str, as_of: date) -> datetime:
    """The settlement time of a series expiring on ``expiry``, as known on session ``as_of``
    (the observation's day, or a forecast's origin). Raises :class:`UnresolvedExpiryError`."""
    k = classify_expiry(cal, expiry, settlement)
    if not k.resolved:
        raise UnresolvedExpiryError(f"{expiry.isoformat()} {settlement}: {k.reason}")
    if k.kind == "session":
        return cal.open_utc(expiry) if settlement == "AM" else cal.close_utc(expiry)
    c = CLOSURES[expiry]
    if as_of < c.announced:  # not yet known: the regular hours of the listed day
        local = REGULAR_OPEN if settlement == "AM" else REGULAR_CLOSE
        return datetime.combine(expiry, local, tzinfo=NEW_YORK).astimezone(UTC)
    return cal.close_utc(c.last_session)  # only a PM rule is resolved (classify_expiry)
