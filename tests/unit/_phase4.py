"""Shared builders for the Phase 4 unit tests (sample provenance; values invented)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from amopt.data.contracts import format_occ
from amopt.data.schema import (
    ContractTerms,
    Exercise,
    OptionQuote,
    Provenance,
    Right,
    Settlement,
    UnderlyingQuote,
)

__all__ = ["T0", "quote", "terms", "und"]

T0 = datetime(2026, 12, 21, 20, 45, tzinfo=UTC)


def terms(strike: float = 600.0, root: str = "SPY", expiry: date = date(2027, 1, 15),
          right: Right = Right.CALL, deliverable: str = "100 SPY") -> ContractTerms:  # fmt: skip
    return ContractTerms("SPY", root, expiry, right, strike, Exercise.AMERICAN,
                         Settlement.PHYSICAL, "PM", 100.0, deliverable)  # fmt: skip


def quote(**kw: object) -> OptionQuote:
    t = terms()
    base: dict[str, object] = dict(
        dataset_id="sample_fixtures", provenance=Provenance.SAMPLE, snapshot_id="s1",
        contract_id="c_x", occ_symbol=format_occ("SPY", t.expiry, t.right, t.strike),
        underlying="SPY", root="SPY", expiry=t.expiry, right=t.right, strike=t.strike,
        exercise=t.exercise, settlement=t.settlement, settle_timing="PM", multiplier=100.0,
        deliverable="100 SPY", adjusted=False, bid=1.0, ask=1.1, bid_size=1, ask_size=1,
        last=None, volume=None, open_interest=None, oi_date=None, vendor_iv=None,
        vendor_delta=None, quote_ts=T0, published_ts=T0, retrieved_ts=T0,
        trade_date=date(2026, 12, 21),
    )  # fmt: skip
    base.update(kw)
    return OptionQuote(**base)  # type: ignore[arg-type]


def und(**kw: object) -> UnderlyingQuote:
    base: dict[str, object] = dict(
        dataset_id="sample_fixtures", provenance=Provenance.SAMPLE, snapshot_id="s1",
        underlying="SPY", source_kind="quote", bid=600.0, ask=600.02, last=None,
        quote_ts=T0 - timedelta(seconds=2), published_ts=T0, retrieved_ts=T0,
        trade_date=date(2026, 12, 21),
    )  # fmt: skip
    base.update(kw)
    return UnderlyingQuote(**base)  # type: ignore[arg-type]
