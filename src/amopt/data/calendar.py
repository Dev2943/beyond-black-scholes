"""Trading calendar from an actual exchange calendar (Phase 4).

Sessions, holidays and early closes come from ``exchange_calendars`` (calendar ``XNYS``: the
NYSE holiday and early-close rules, including ad hoc closures it records). Times are converted
through the IANA time-zone database, so daylight-saving changes are handled by the library
rather than by fixed UTC offsets. US-listed equity and index options follow the NYSE holiday
schedule (NYSE, "Holidays & Trading Hours"; Cboe, "Hours & Holidays").

Option classes close later than equities. The product table below records, per root, the
regular-session close relative to the equity close and its source; the rules need verifying
against the exchange before they become evidence (risk R-4-03):

* SPY, QQQ, IWM (ETF options): 4:15 p.m. ET, 1:15 p.m. ET on early-close days.
* SPX/SPXW and XSP (cash-settled index options): 4:15 p.m. ET, except that expiring
  p.m.-settled series stop trading at 4:00 p.m. ET (1:00 p.m. on early-close days).

The near-close snapshot time defaults to 15:45 ET (the time of Cboe DataShop's intraday EOD
snapshot), moved to 15 minutes before the equity close on early-close days.

Coverage. Sessions beyond the exchange's published horizon are projected by rule: ad hoc
closures (national days of mourning, weather) cannot be known in advance. Queries outside the
calendar's built range raise :class:`CalendarCoverageError`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import cache
from typing import Any
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd

__all__ = [
    "NEW_YORK",
    "PRODUCT_HOURS",
    "CalendarCoverageError",
    "ProductHours",
    "TradingCalendar",
]

NEW_YORK = ZoneInfo("America/New_York")


class CalendarCoverageError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ProductHours:
    close_offset: timedelta  # regular-session close relative to the equity close
    expiring_close_offset: timedelta  # on the series' last trading day
    source: str
    verified: bool  # checked against the exchange's own published rule in this phase


_ETF = ProductHours(
    timedelta(minutes=15),
    timedelta(minutes=15),
    "Cboe extended-hours page: ETF options that trade to 4:15 p.m. ET stay in RTH; NYSE: eligible"
    " options close 1:15 p.m. on early-close days. Expiring-series close NOT verified.",
    False,
)
_INDEX_PM = ProductHours(
    timedelta(minutes=15),
    timedelta(0),
    "Cboe SPX specifications: RTH 9:30-4:15 p.m. ET; expiring SPXW stop at 4:00 p.m. ET "
    "(1:00 p.m. on half days). XSP: same rule per Cboe rule filing SR-CBOE-2025 (FR 2025-09622).",
    False,
)
PRODUCT_HOURS: dict[str, ProductHours] = {
    "SPY": _ETF,
    "QQQ": _ETF,
    "IWM": _ETF,
    "SPX": _INDEX_PM,
    "SPXW": _INDEX_PM,
    "XSP": _INDEX_PM,
}


def _ts(d: date) -> pd.Timestamp:
    return pd.Timestamp(d.isoformat())


def _utc(ts: Any) -> datetime:
    out: datetime = pd.Timestamp(ts).to_pydatetime()
    if out.tzinfo is None:
        raise CalendarCoverageError("calendar returned a naive timestamp")
    return out.astimezone(UTC)


@cache
def _calendar(name: str, start: date, end: date) -> Any:
    return xcals.get_calendar(name, start=start.isoformat(), end=end.isoformat())


class TradingCalendar:
    """Sessions of one exchange calendar between ``start`` and ``end`` (inclusive)."""

    def __init__(
        self, name: str = "XNYS", start: date = date(2010, 1, 1), end: date = date(2028, 12, 31)
    ) -> None:
        self.name = name
        self.start, self.end = start, end
        self._cal = _calendar(name, start, end)

    def _check(self, d: date) -> None:
        if not self.start <= d <= self.end:
            raise CalendarCoverageError(
                f"{d.isoformat()} is outside the calendar range {self.start}..{self.end}"
            )

    # ------------------------------------------------------------------ sessions
    def is_session(self, d: date) -> bool:
        self._check(d)
        return bool(self._cal.is_session(_ts(d)))

    def sessions(self, start: date, end: date) -> list[date]:
        self._check(start)
        self._check(end)
        idx = self._cal.sessions_in_range(_ts(start), _ts(end))
        return [t.date() for t in idx]

    def next_session(self, d: date) -> date:
        self._check(d)
        nxt = self._cal.date_to_session(_ts(d + timedelta(days=1)), direction="next")
        out: date = nxt.date()
        self._check(out)
        return out

    def previous_session(self, d: date) -> date:
        self._check(d)
        prv = self._cal.date_to_session(_ts(d - timedelta(days=1)), direction="previous")
        out: date = prv.date()
        self._check(out)
        return out

    def offset(self, session: date, n: int) -> date:
        """The session ``n`` sessions after (n > 0) or before (n < 0) ``session``."""
        if not self.is_session(session):
            raise ValueError(f"{session.isoformat()} is not a session")
        out: date = self._cal.session_offset(_ts(session), n).date()
        self._check(out)
        return out

    def sessions_between(self, a: date, b: date) -> int:
        """Number of sessions s with a < s <= b (a and b sessions)."""
        return len(self.sessions(a, b)) - 1

    def holidays(self, start: date, end: date) -> list[date]:
        """Weekdays in [start, end] that are not sessions."""
        days = (start + timedelta(days=i) for i in range((end - start).days + 1))
        return [d for d in days if d.weekday() < 5 and not self.is_session(d)]

    def early_closes(self, start: date, end: date) -> list[date]:
        return [d for d in self.sessions(start, end) if self.is_early_close(d)]

    # ------------------------------------------------------------------ times
    def open_utc(self, session: date) -> datetime:
        if not self.is_session(session):
            raise ValueError(f"{session.isoformat()} is not a session")
        return _utc(self._cal.session_open(_ts(session)))

    def close_utc(self, session: date) -> datetime:
        """The equity (primary listing) close."""
        if not self.is_session(session):
            raise ValueError(f"{session.isoformat()} is not a session")
        return _utc(self._cal.session_close(_ts(session)))

    def is_early_close(self, session: date) -> bool:
        local = self.close_utc(session).astimezone(NEW_YORK)
        return local.time() < time(16, 0)

    def option_close_utc(self, session: date, root: str, *, expiring: bool = False) -> datetime:
        hours = PRODUCT_HOURS.get(root)
        if hours is None:
            raise KeyError(f"no trading-hours rule recorded for option root {root!r}")
        off = hours.expiring_close_offset if expiring else hours.close_offset
        return self.close_utc(session) + off

    def snapshot_utc(self, session: date, local: time = time(15, 45)) -> datetime:
        """Near-close snapshot time: ``local`` ET, or 15 minutes before an early equity close."""
        target = datetime.combine(session, local, tzinfo=NEW_YORK).astimezone(UTC)
        return min(target, self.close_utc(session) - timedelta(minutes=15))

    def session_of(self, ts: datetime) -> date | None:
        """The session whose [open, option close] window contains ``ts`` (None outside)."""
        if ts.tzinfo is None:
            raise ValueError("ts must be timezone-aware")
        d = ts.astimezone(NEW_YORK).date()
        if not self.is_session(d):
            return None
        if self.open_utc(d) <= ts <= self.close_utc(d) + timedelta(minutes=15):
            return d
        return None
