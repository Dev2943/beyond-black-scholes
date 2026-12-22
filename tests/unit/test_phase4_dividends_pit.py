"""Phase 4: dividends, corporate actions and open interest as point-in-time records."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from _phase4 import T0, quote

from amopt.data.calendar import TradingCalendar
from amopt.data.corporate_actions import price_adjustment_factor, to_pit_record
from amopt.data.dividends import pricing_dividends, to_pit_records, unpriced_schedules
from amopt.data.pit import PITStore
from amopt.data.pit_bridge import build_pit_store, quote_records
from amopt.data.schema import CorporateActionRow, DividendRow, Provenance, SchemaError

pytestmark = pytest.mark.unit
CAL = TradingCalendar()
SCHED = datetime(2026, 1, 2, 14, 30, tzinfo=UTC)  # schedule for the year published
DECL = datetime(2026, 12, 1, 21, 0, tzinfo=UTC)  # amount declared
EX = date(2026, 12, 18)


def div(status: str = "declared", amount: float | None = 1.9, **kw: object) -> DividendRow:
    base: dict[str, object] = dict(
        dataset_id="sample_fixtures", provenance=Provenance.SAMPLE, dividend_id="SPY-2026-12",
        underlying="SPY", kind="regular", status=status, amount=amount, currency="USD",
        ex_date=EX, record_date=EX, pay_date=date(2027, 1, 29), schedule_published_ts=SCHED,
        declaration_ts=DECL if status == "declared" else None, source="fixture",
    )  # fmt: skip
    base.update(kw)
    return DividendRow(**base)  # type: ignore[arg-type]


EXPIRY = CAL.option_close_utc(date(2027, 1, 15), "SPY", expiring=True)


def test_amount_is_invisible_before_its_declaration() -> None:
    """The vendor-field trap: a source reporting the schedule date as the "declaration date"
    would leak the amount by eleven months. Kept apart, the amount appears only at DECL."""
    st = PITStore(to_pit_records(div(), CAL))
    before = st.view(DECL - timedelta(seconds=1))
    assert pricing_dividends(before, "SPY", before.origin, EXPIRY) == ([], False)
    assert unpriced_schedules(before, "SPY", before.origin, EXPIRY) == []  # hidden by default
    sched = st.view(DECL - timedelta(seconds=1), allow_forecast_dividends=True)
    assert unpriced_schedules(sched, "SPY", sched.origin, EXPIRY) == ["SPY-2026-12"]
    after = st.view(DECL)
    divs, used_forecast = pricing_dividends(after, "SPY", after.origin, EXPIRY)
    assert not used_forecast
    assert len(divs) == 1
    t, amt = divs[0]
    assert amt == 1.9
    assert t == pytest.approx((CAL.open_utc(EX) - DECL).total_seconds() / (365 * 86400))


def test_effective_time_is_the_ex_date_open() -> None:
    (ann,) = [r for r in to_pit_records(div(), CAL) if r.kind == "dividend_announced"]
    assert ann.effective_ts == CAL.open_utc(EX)
    assert ann.published_ts == DECL
    after_ex = PITStore([ann]).view(CAL.open_utc(EX) + timedelta(minutes=1))
    assert pricing_dividends(after_ex, "SPY", after_ex.origin, EXPIRY) == ([], False)


def test_forecasts_are_used_only_when_allowed_and_flagged() -> None:
    st = PITStore(to_pit_records(div("forecast", 1.95), CAL))
    t = SCHED + timedelta(days=30)
    assert pricing_dividends(st.view(t), "SPY", t, EXPIRY) == ([], False)
    divs, used = pricing_dividends(st.view(t, allow_forecast_dividends=True), "SPY", t, EXPIRY)
    assert used
    assert [a for _, a in divs] == [1.95]


def test_declared_amount_beats_the_forecast_of_the_same_dividend() -> None:
    recs = to_pit_records(div("forecast", 1.95), CAL) + [
        r for r in to_pit_records(div(), CAL) if r.kind == "dividend_announced"
    ]
    st = PITStore(recs)
    divs, used = pricing_dividends(st.view(DECL, allow_forecast_dividends=True), "SPY", DECL,
                                   EXPIRY)  # fmt: skip
    assert not used
    assert [a for _, a in divs] == [1.9]


def test_scheduled_and_declared_rows_of_one_dividend_merge() -> None:
    st = build_pit_store(CAL, dividends=[div("scheduled", None), div()])
    kinds = sorted(r.kind for r in st.all())
    assert kinds == ["dividend_announced", "dividend_forecast"]


def test_ex_date_must_be_a_session() -> None:
    with pytest.raises(SchemaError, match="not a session"):
        to_pit_records(div(ex_date=date(2026, 12, 25)), CAL)


def test_open_interest_available_from_the_next_session_open_across_a_holiday() -> None:
    # Phase 5 review: OI is available from the next open after its date, but never before the
    # row that carries it. The row here was available before that open (published 11-26), so
    # the holiday rule alone decides; a row published later (T0) moves the OI with it.
    early = CAL.close_utc(date(2026, 11, 25))
    q = quote(open_interest=5000, oi_date=date(2026, 11, 25), trade_date=date(2026, 11, 27),
              quote_ts=early, published_ts=early, retrieved_ts=early)  # fmt: skip
    (oi,) = [r for r in quote_records(q, CAL) if r.kind == "open_interest"]
    assert oi.published_ts == CAL.open_utc(date(2026, 11, 27))  # Thanksgiving skipped
    assert oi.event_ts == CAL.close_utc(date(2026, 11, 25))
    late = quote(open_interest=5000, oi_date=date(2026, 11, 25), trade_date=date(2026, 11, 27),
                 quote_ts=T0, published_ts=T0, retrieved_ts=T0)  # fmt: skip
    (oi2,) = [r for r in quote_records(late, CAL) if r.kind == "open_interest"]
    assert oi2.published_ts == T0  # not available before its row


def test_corporate_action_visible_when_announced_applied_when_effective() -> None:
    pub = datetime(2026, 12, 1, 21, 0, tzinfo=UTC)
    a = CorporateActionRow("sample_fixtures", Provenance.SAMPLE, "ca1", "SPY", "split",
                           date(2027, 1, 4), pub, 2, 1)  # fmt: skip
    st = PITStore([to_pit_record(a, CAL)])
    mid = datetime(2026, 12, 15, tzinfo=UTC)
    assert [r.record_id for r in st.view(mid).records("corporate_action")] == ["ca:ca1"]
    assert st.view(mid).applicable_adjustments() == []
    assert len(st.view(CAL.open_utc(date(2027, 1, 4))).applicable_adjustments()) == 1
    assert st.view(pub - timedelta(seconds=1)).records("corporate_action") == []
    assert price_adjustment_factor([a], date(2026, 12, 31), date(2027, 1, 5)) == 0.5
    assert price_adjustment_factor([a], date(2027, 1, 4), date(2027, 1, 5)) == 1.0
    late = CorporateActionRow("sample_fixtures", Provenance.SAMPLE, "ca2", "SPY", "split",
                              date(2027, 1, 4), datetime(2027, 1, 5, tzinfo=UTC), 2, 1)  # fmt: skip
    with pytest.raises(SchemaError, match="after it took effect"):
        to_pit_record(late, CAL)
