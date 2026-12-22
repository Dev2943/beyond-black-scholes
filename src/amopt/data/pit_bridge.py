"""Stored market-data rows -> point-in-time records (Phase 4 into the Phase 2V store).

This is where the five clocks of the stored tables become the availability rules the
validation framework enforces (:mod:`amopt.data.pit`, :mod:`amopt.validation.leakage`):

=====================  ===========  ===============================  ==================
row                    PIT kind     published_ts (availability)      effective_ts
=====================  ===========  ===============================  ==================
option quote           quote        row.published_ts                 quote_ts
underlying quote       quote        row.published_ts                 quote_ts
open interest          open_inter.  max(next open after oi_date,     oi_date close
                                    the row's published_ts)
declared dividend      div_announ.  declaration_ts                   ex-date open
dividend schedule      div_forec.   schedule_published_ts            ex-date open
corporate action       corp_action  published_ts                     effective-date open
rate curve point       rate         row.published_ts                 curve date close
=====================  ===========  ===============================  ==================

Open interest uses the actual exchange calendar for "next session open" (Phase 2V used a
weekday-only placeholder). Record ids are stable functions of the row keys, so a store rebuilt
from the same rows has the same ids.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from amopt.data.calendar import TradingCalendar
from amopt.data.corporate_actions import to_pit_record as action_record
from amopt.data.dividends import to_pit_records as dividend_records
from amopt.data.pit import PITRecord, PITStore, open_interest_record
from amopt.data.schema import CorporateActionRow, DividendRow, OptionQuote, RateRow, UnderlyingQuote

__all__ = ["build_pit_store", "quote_records", "rate_record", "underlying_record"]


def quote_records(q: OptionQuote, calendar: TradingCalendar) -> list[PITRecord]:
    ingested = q.ingested_ts or q.retrieved_ts
    rid = f"q:{q.snapshot_id}:{q.contract_id}"
    payload = {
        "contract_id": q.contract_id,
        "snapshot_id": q.snapshot_id,
        "bid": q.bid,
        "ask": q.ask,
        "mid": q.mid,
        "bid_size": q.bid_size,
        "ask_size": q.ask_size,
        "volume": q.volume,
        "strike": q.strike,
        "expiry": q.expiry.isoformat(),
        "right": q.right.value,
        "exercise": q.exercise.value,
        "underlying": q.underlying,
        "provenance": q.provenance.value,
        "dataset_id": q.dataset_id,
    }
    out = [
        PITRecord(
            rid,
            "quote",
            q.contract_id,
            q.quote_ts,
            q.published_ts,
            ingested,
            q.quote_ts,
            payload,
            q.revised_ts,
            f"q:{q.supersedes}" if q.supersedes else None,
            q.vintage_known,
        )
    ]
    if q.open_interest is not None and q.oi_date is not None:
        # available from the next open after the OI date, but never before the row carrying
        # it was itself available (a vendor end-of-day file is released after its quotes)
        nxt = max(calendar.open_utc(calendar.next_session(q.oi_date)), q.published_ts)
        oi = open_interest_record(
            f"oi:{q.snapshot_id}:{q.contract_id}",
            q.contract_id,
            calendar.close_utc(q.oi_date),
            float(q.open_interest),
            nxt,
            ingested,
        )
        out.append(replace(oi, vintage_known=q.vintage_known))
    if q.vendor_iv is not None:
        out.append(
            PITRecord(
                f"viv:{q.snapshot_id}:{q.contract_id}",
                "vendor_iv",
                q.contract_id,
                q.quote_ts,
                q.published_ts,
                ingested,
                q.quote_ts,
                {"vendor_iv": q.vendor_iv},
                vintage_known=q.vintage_known,
            )
        )
    return out


def underlying_record(u: UnderlyingQuote) -> PITRecord:
    return PITRecord(
        f"u:{u.snapshot_id}",
        "quote",
        u.underlying,
        u.quote_ts,
        u.published_ts,
        u.ingested_ts or u.retrieved_ts,
        u.quote_ts,
        {
            "bid": u.bid,
            "ask": u.ask,
            "last": u.last,
            "mid": u.mid,
            "source_kind": u.source_kind,
            "provenance": u.provenance.value,
        },
        vintage_known=u.vintage_known,
    )


def rate_record(r: RateRow, calendar: TradingCalendar) -> PITRecord:
    eff = calendar.close_utc(r.curve_date) if calendar.is_session(r.curve_date) else r.published_ts
    return PITRecord(
        f"rate:{r.curve_id}:{r.tenor_years:.6f}",
        "rate",
        r.curve_id,
        min(eff, r.published_ts),
        r.published_ts,
        r.ingested_ts or r.published_ts,
        eff,
        {
            "tenor_years": r.tenor_years,
            "rate_cc": r.rate_cc,
            "rate_quoted": r.rate_quoted,
            "basis": r.quote_basis,
        },
        vintage_known=r.vintage_known,
    )


def build_pit_store(
    calendar: TradingCalendar,
    quotes: Iterable[OptionQuote] = (),
    underlyings: Iterable[UnderlyingQuote] = (),
    dividends: Iterable[DividendRow] = (),
    actions: Iterable[CorporateActionRow] = (),
    rates: Iterable[RateRow] = (),
) -> PITStore:
    """One PIT store from stored rows (identical derived records are deduplicated by id)."""
    recs: dict[str, PITRecord] = {}

    def add(r: PITRecord) -> None:
        prior = recs.get(r.record_id)
        if prior is not None and prior != r:
            raise ValueError(f"two different records derive the id {r.record_id!r}")
        recs[r.record_id] = r

    for q in quotes:
        for r in quote_records(q, calendar):
            add(r)
    for u in underlyings:
        add(underlying_record(u))
    for d in dividends:
        for r in dividend_records(d, calendar):
            add(r)
    for a in actions:
        add(action_record(a, calendar))
    for rr in rates:
        add(rate_record(rr, calendar))
    return PITStore(recs[k] for k in sorted(recs))
