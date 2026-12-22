"""Phase 4: the trading calendar against the exchange's own published schedule.

Expected values are copied from NYSE "Holidays & Trading Hours" (nyse.com/trade/hours-calendars,
read 2026-12-22): the 2026 and 2027 holidays, early closes at 1:00 p.m. ET for equities and
1:15 p.m. for eligible options. They are the exchange's statements, not the library's output.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from amopt.data.calendar import NEW_YORK, CalendarCoverageError, TradingCalendar

pytestmark = pytest.mark.unit

CAL = TradingCalendar()

NYSE_HOLIDAYS = {
    2026: [date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3),
           date(2026, 5, 25), date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7),
           date(2026, 11, 26), date(2026, 12, 25)],
    2027: [date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26),
           date(2027, 5, 31), date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6),
           date(2027, 11, 25), date(2027, 12, 24)],
}  # fmt: skip
NYSE_EARLY_CLOSES = {2026: [date(2026, 11, 27), date(2026, 12, 24)], 2027: [date(2027, 11, 26)]}


@pytest.mark.parametrize("year", [2026, 2027])
def test_holidays_match_the_nyse_schedule(year: int) -> None:
    assert CAL.holidays(date(year, 1, 1), date(year, 12, 31)) == NYSE_HOLIDAYS[year]


@pytest.mark.parametrize("year", [2026, 2027])
def test_early_closes_match_the_nyse_schedule(year: int) -> None:
    got = CAL.early_closes(date(year, 1, 1), date(year, 12, 31))
    assert got == NYSE_EARLY_CLOSES[year]
    for d in got:
        assert CAL.close_utc(d).astimezone(NEW_YORK).time() == time(13, 0)
        assert CAL.option_close_utc(d, "SPY").astimezone(NEW_YORK).time() == time(13, 15)


def test_daylight_saving_changes_move_the_utc_close() -> None:
    # US DST 2026: begins Sunday 8 March, ends Sunday 1 November
    assert CAL.close_utc(date(2026, 3, 6)) == datetime(2026, 3, 6, 21, 0, tzinfo=UTC)
    assert CAL.close_utc(date(2026, 3, 9)) == datetime(2026, 3, 9, 20, 0, tzinfo=UTC)
    assert CAL.close_utc(date(2026, 10, 30)) == datetime(2026, 10, 30, 20, 0, tzinfo=UTC)
    assert CAL.close_utc(date(2026, 11, 2)) == datetime(2026, 11, 2, 21, 0, tzinfo=UTC)
    for d in (date(2026, 3, 6), date(2026, 3, 9), date(2026, 11, 2)):
        assert CAL.close_utc(d).astimezone(NEW_YORK).time() == time(16, 0)
        assert CAL.open_utc(d).astimezone(NEW_YORK).time() == time(9, 30)


def et(x: datetime) -> time:
    return x.astimezone(NEW_YORK).time()


def test_option_close_times() -> None:
    d = date(2026, 12, 21)
    assert et(CAL.option_close_utc(d, "SPY")) == time(16, 15)
    assert et(CAL.option_close_utc(d, "SPXW")) == time(16, 15)
    assert et(CAL.option_close_utc(d, "SPXW", expiring=True)) == time(16, 0)
    assert et(CAL.option_close_utc(date(2026, 11, 27), "SPXW", expiring=True)) == time(13, 0)
    with pytest.raises(KeyError):
        CAL.option_close_utc(d, "AAPL")


def test_snapshot_time_moves_on_early_closes() -> None:
    assert CAL.snapshot_utc(date(2026, 12, 21)).astimezone(NEW_YORK).time() == time(15, 45)
    assert CAL.snapshot_utc(date(2026, 11, 27)).astimezone(NEW_YORK).time() == time(12, 45)


def test_session_arithmetic_across_holidays() -> None:
    assert CAL.next_session(date(2026, 11, 25)) == date(2026, 11, 27)
    assert CAL.previous_session(date(2026, 11, 27)) == date(2026, 11, 25)
    assert CAL.offset(date(2026, 12, 23), 2) == date(2026, 12, 28)  # skips 25 Dec + weekend
    assert CAL.sessions_between(date(2026, 12, 23), date(2026, 12, 28)) == 2
    assert CAL.session_of(datetime(2026, 12, 21, 21, 10, tzinfo=UTC)) == date(2026, 12, 21)
    assert CAL.session_of(datetime(2026, 12, 25, 18, 0, tzinfo=UTC)) is None
    with pytest.raises(ValueError, match="not a session"):
        CAL.offset(date(2026, 12, 25), 1)


def test_queries_outside_the_built_range_raise() -> None:
    with pytest.raises(CalendarCoverageError):
        CAL.is_session(date(2030, 1, 2))
