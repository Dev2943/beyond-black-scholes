"""Quote-quality screening with recorded reasons (Phase 4).

Every quote is checked against every rule, and every failing rule is recorded (not only the
first), with a severity:

* ``reject``: the quote is unusable as a price observation (it stays in the raw store and in
  the rejection table, so the decision is auditable and reversible);
* ``flag``: the quote is kept but marked (wide, zero bid, locked, non-standard deliverable).

The structural rules here need no model. Arbitrage-bound screening needs carry inputs and the
model-free bounds of :mod:`amopt.validation.bounds`; it is supplied by
:func:`amopt.validation.data_quality.bound_check` as an extra check, so this module keeps the
data layer free of pricing imports (ADR-0002).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from enum import StrEnum

from amopt.data.schema import OptionQuote, RejectionRow, UnderlyingQuote

__all__ = [
    "SEVERITY",
    "Check",
    "QualityConfig",
    "Reason",
    "ScreenResult",
    "screen",
]


class Reason(StrEnum):
    MISSING_QUOTE = "missing_quote"  # bid or ask absent
    NONPOSITIVE_ASK = "nonpositive_ask"
    NEGATIVE_BID = "negative_bid"
    CROSSED = "crossed"  # bid > ask
    EXPIRED = "expired"  # expiry before the snapshot's trade date
    STALE_QUOTE = "stale_quote"  # oldest side older than max_quote_age at the snapshot
    FUTURE_TIMESTAMP = "future_timestamp"  # quote time after retrieval (clock error)
    UNDERLYING_MISSING = "underlying_missing"
    UNDERLYING_DESYNC = "underlying_desync"  # option and underlying times too far apart
    ARBITRAGE_BOUND = "arbitrage_bound"  # outside model-free bounds (validation layer)
    CARRY_MISSING = "carry_missing"  # bound check impossible (flag)
    ZERO_BID = "zero_bid"
    LOCKED = "locked"  # bid == ask
    WIDE_SPREAD = "wide_spread"
    NONSTANDARD_DELIVERABLE = "nonstandard_deliverable"
    OPEN_INTEREST_MISSING = "open_interest_missing"


SEVERITY: dict[Reason, str] = {
    Reason.MISSING_QUOTE: "reject",
    Reason.NONPOSITIVE_ASK: "reject",
    Reason.NEGATIVE_BID: "reject",
    Reason.CROSSED: "reject",
    Reason.EXPIRED: "reject",
    Reason.STALE_QUOTE: "reject",
    Reason.FUTURE_TIMESTAMP: "reject",
    Reason.UNDERLYING_MISSING: "reject",
    Reason.UNDERLYING_DESYNC: "reject",
    Reason.ARBITRAGE_BOUND: "reject",
    Reason.CARRY_MISSING: "flag",
    Reason.ZERO_BID: "flag",
    Reason.LOCKED: "flag",
    Reason.WIDE_SPREAD: "flag",
    Reason.NONSTANDARD_DELIVERABLE: "flag",
    Reason.OPEN_INTEREST_MISSING: "flag",
}


@dataclass(frozen=True)
class QualityConfig:
    max_quote_age: timedelta = timedelta(minutes=30)
    max_underlying_desync: timedelta = timedelta(minutes=2)
    clock_skew: timedelta = timedelta(seconds=5)
    wide_spread_rel: float = 0.5  # (ask - bid) / mid
    wide_spread_abs: float = 0.05  # spreads at or below this are never "wide" (tick floor)


#: an extra check: (quote, its underlying or None) -> [(reason, detail)]
Check = Callable[[OptionQuote, UnderlyingQuote | None], list[tuple[Reason, str]]]


@dataclass
class ScreenResult:
    accepted: list[OptionQuote]  # no reject reason (flags allowed)
    rejected: list[OptionQuote]
    rows: list[RejectionRow] = field(default_factory=list)  # every reason, reject and flag

    def reasons(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in self.rows:
            out[r.reason] = out.get(r.reason, 0) + 1
        return dict(sorted(out.items()))


def _structural(
    q: OptionQuote, u: UnderlyingQuote | None, cfg: QualityConfig
) -> list[tuple[Reason, str]]:
    out: list[tuple[Reason, str]] = []
    if q.bid is None or q.ask is None:
        out.append((Reason.MISSING_QUOTE, f"bid={q.bid} ask={q.ask}"))
    else:
        if q.ask <= 0:
            out.append((Reason.NONPOSITIVE_ASK, f"ask={q.ask}"))
        if q.bid < 0:
            out.append((Reason.NEGATIVE_BID, f"bid={q.bid}"))
        if q.bid > q.ask:
            out.append((Reason.CROSSED, f"bid={q.bid} > ask={q.ask}"))
        elif q.bid == q.ask and q.ask > 0:
            out.append((Reason.LOCKED, f"bid=ask={q.ask}"))
        if q.bid == 0 and q.ask > 0:
            out.append((Reason.ZERO_BID, "bid=0"))
        mid = 0.5 * (q.bid + q.ask)
        spread = q.ask - q.bid
        if mid > 0 and spread > cfg.wide_spread_abs and spread / mid > cfg.wide_spread_rel:
            out.append((Reason.WIDE_SPREAD, f"relative spread {spread / mid:.3f}"))
    if q.expiry < q.trade_date:
        out.append((Reason.EXPIRED, f"expiry {q.expiry} < trade date {q.trade_date}"))
    if q.quote_ts > q.retrieved_ts + cfg.clock_skew:
        out.append((Reason.FUTURE_TIMESTAMP, "quote time after retrieval time"))
    oldest = min(t for t in (q.bid_ts, q.ask_ts, q.quote_ts) if t is not None)
    age = q.retrieved_ts - oldest
    if age > cfg.max_quote_age:
        out.append((Reason.STALE_QUOTE, f"oldest side {age} old at retrieval"))
    if u is None:
        out.append((Reason.UNDERLYING_MISSING, "no underlying quote in the snapshot"))
    elif abs(q.quote_ts - u.quote_ts) > cfg.max_underlying_desync:
        gap = abs(q.quote_ts - u.quote_ts)
        out.append((Reason.UNDERLYING_DESYNC, f"|option - underlying| = {gap}"))
    if q.adjusted:
        out.append((Reason.NONSTANDARD_DELIVERABLE, q.deliverable))
    if q.open_interest is None:
        out.append((Reason.OPEN_INTEREST_MISSING, "no open interest"))
    return out


def screen(
    quotes: Iterable[OptionQuote],
    underlyings: Sequence[UnderlyingQuote],
    config: QualityConfig | None = None,
    extra_checks: Sequence[Check] = (),
) -> ScreenResult:
    """Screen quotes against their snapshot's underlying (matched on snapshot id + symbol)."""
    cfg = config or QualityConfig()
    by_snap = {(u.snapshot_id, u.underlying): u for u in underlyings}
    acc: list[OptionQuote] = []
    rej: list[OptionQuote] = []
    rows: list[RejectionRow] = []
    for q in quotes:
        u = by_snap.get((q.snapshot_id, q.underlying))
        found = _structural(q, u, cfg)
        for chk in extra_checks:
            found.extend(chk(q, u))
        bad = False
        for reason, detail in found:
            sev = SEVERITY[reason]
            bad |= sev == "reject"
            rows.append(
                RejectionRow(
                    q.dataset_id,
                    q.provenance,
                    q.snapshot_id,
                    q.contract_id,
                    q.trade_date,
                    q.underlying,
                    reason.value,
                    sev,
                    detail,
                )
            )
        (rej if bad else acc).append(q)
    return ScreenResult(acc, rej, rows)
