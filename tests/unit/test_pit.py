"""Point-in-time store: five timestamps, revisions, availability rules (Phase 2V-B)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from amopt.data.pit import PITRecord, PITStore, open_interest_record, trading_day_after

pytestmark = pytest.mark.unit

T0 = datetime(2025, 3, 3, 21, 0, tzinfo=UTC)  # a Monday close
ING = datetime(2026, 12, 22, tzinfo=UTC)  # bulk ingestion long after the fact


def rec(rid: str, kind: str, pub: datetime, eff: datetime | None = None, **kw: object) -> PITRecord:
    return PITRecord(rid, kind, "SYN", pub, pub, ING, eff or pub, {"v": 1.0}, **kw)  # type: ignore[arg-type]


def test_visibility_is_by_publication_not_ingestion_or_effect() -> None:
    s = PITStore(
        [
            rec("a", "underlying_close", T0),
            rec("d", "dividend_announced", T0, eff=T0 + timedelta(days=20)),
        ]
    )
    v = s.view(T0 + timedelta(minutes=1))
    ids = {r.record_id for r in v.records()}
    assert ids == {"a", "d"}  # ingested in 2026 but published in 2025: visible
    assert s.view(T0 - timedelta(minutes=1)).records() == []


def test_revision_visible_only_after_its_revision_time() -> None:
    orig = rec("c", "underlying_close", T0)
    fix = PITRecord(
        "c-rev",
        "underlying_close",
        "SYN",
        T0,
        T0,
        ING,
        T0,
        {"v": 2.0},
        revised_ts=T0 + timedelta(days=3),
        supersedes_id="c",
    )
    s = PITStore([orig, fix])
    before = s.view(T0 + timedelta(days=1)).records()
    after = s.view(T0 + timedelta(days=4)).records()
    assert [r.record_id for r in before] == ["c"]
    assert [r.record_id for r in after] == ["c-rev"]


def test_correction_needs_both_fields() -> None:
    with pytest.raises(ValueError, match="correction"):
        PITRecord("x", "quote", "K", T0, T0, ING, T0, {}, revised_ts=T0)


def test_naive_timestamps_rejected() -> None:
    with pytest.raises(ValueError, match="timezone"):
        PITRecord("x", "quote", "K", T0.replace(tzinfo=None), T0, ING, T0, {})


def test_open_interest_available_next_open_only() -> None:
    nxt = trading_day_after(T0)
    r = open_interest_record("oi", "K", T0, 123.0, nxt, ING)
    s = PITStore([r])
    assert s.view(T0 + timedelta(hours=1)).records("open_interest") == []
    assert len(s.view(nxt).records("open_interest")) == 1
    assert nxt.weekday() < 5


def test_forecast_dividends_hidden_unless_enabled() -> None:
    s = PITStore([rec("f", "dividend_forecast", T0), rec("a", "dividend_announced", T0)])
    t = T0 + timedelta(hours=1)
    assert {r.record_id for r in s.view(t).records()} == {"a"}
    assert {r.record_id for r in s.view(t, allow_forecast_dividends=True).records()} == {"a", "f"}


def test_unknown_vintage_refused_unless_allowed_and_flagged() -> None:
    r = PITRecord("u", "quote", "K", T0, T0, ING, T0, {}, vintage_known=False)
    s = PITStore([r])
    t = T0 + timedelta(hours=1)
    assert s.view(t).records() == []
    v = s.view(t, allow_unknown_vintage=True)
    assert len(v.records()) == 1
    assert v.vintage_unknown


def test_announced_action_is_information_but_not_applicable() -> None:
    ca = rec("split", "corporate_action", T0, eff=T0 + timedelta(days=10))
    s = PITStore([ca])
    mid = s.view(T0 + timedelta(days=5))
    assert [r.record_id for r in mid.records("corporate_action")] == ["split"]  # announced
    assert mid.applicable_adjustments() == []  # not yet effective
    late = s.view(T0 + timedelta(days=11))
    assert [r.record_id for r in late.applicable_adjustments()] == ["split"]


def test_access_log_and_future_copies() -> None:
    s = PITStore([rec("p", "quote", T0), rec("f", "quote", T0 + timedelta(days=2))])
    t = T0 + timedelta(days=1)
    v = s.view(t)
    v.records("quote")
    assert v.accessed == ["p"]
    assert [r.record_id for r in s.without_future(t).all()] == ["p"]
    pert = s.perturbed_future(t, lambda r: {"v": 99.0})
    by = {r.record_id: r.payload["v"] for r in pert.all()}
    assert by == {"p": 1.0, "f": 99.0}


def test_store_is_append_only() -> None:
    s = PITStore([rec("p", "quote", T0)])
    with pytest.raises(ValueError, match="append-only"):
        s.add(rec("p", "quote", T0))
