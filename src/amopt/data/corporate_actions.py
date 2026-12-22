"""Corporate actions and OCC contract adjustments (Phase 4).

The authority for an option adjustment is the OCC information memo, not a formula. The action
record therefore carries the memo's terms (new root, new deliverable, strike divisor or strike
reduction), and :func:`adjusted_terms` applies them. One case is applied by rule when the memo
fields are absent, because its convention is uniform: a whole-number forward split (2-for-1,
3-for-1, ...) divides strikes by the split factor, multiplies the number of contracts by it,
and leaves the deliverable at 100 shares and the root unchanged. Every other split ratio,
reverse splits, special dividends, spin-offs and mergers need the memo terms, and the function
refuses without them instead of guessing (risk R-4-08).

Point in time. An action is visible as information from ``published_ts`` (announcement) and its
adjustment may be applied only from the effective date (:meth:`amopt.data.pit.PITView.
applicable_adjustments`; leakage check L5).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta

from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractGeneration, ContractRegistry
from amopt.data.pit import PITRecord
from amopt.data.schema import ContractTerms, CorporateActionRow, SchemaError

__all__ = [
    "adjusted_terms",
    "apply_action",
    "position_factor",
    "price_adjustment_factor",
    "to_pit_record",
]


_ONE_DAY = timedelta(days=1)


def _round_strike(x: float) -> float:
    return round(x, 3)


def _whole_forward_split(a: CorporateActionRow) -> int | None:
    if a.ratio_new is None or a.ratio_old is None:
        return None
    m = a.ratio_new / a.ratio_old
    return round(m) if m >= 2 and abs(m - round(m)) < 1e-12 else None


def adjusted_terms(t: ContractTerms, a: CorporateActionRow) -> ContractTerms:
    """The contract's terms after ``a`` (see the module notes for which cases need the memo)."""
    if a.underlying != t.underlying:
        raise SchemaError(f"action {a.action_id} is for {a.underlying}, not {t.underlying}")
    memo = any(
        x is not None for x in (a.new_root, a.new_deliverable, a.strike_divisor, a.strike_subtract)
    )
    if not memo:
        if a.action_type == "split" and (m := _whole_forward_split(a)) is not None:
            return replace(t, strike=_round_strike(t.strike / m))
        raise SchemaError(
            f"action {a.action_id} ({a.action_type}, ratio {a.ratio_new}:{a.ratio_old}) needs "
            "the OCC memo terms (new_root / new_deliverable / strike change); not inferred"
        )
    strike = t.strike
    if a.strike_divisor is not None:
        if a.strike_divisor <= 0:
            raise SchemaError("strike_divisor must be > 0")
        strike = strike / a.strike_divisor
    if a.strike_subtract is not None:
        strike = strike - a.strike_subtract
    if strike <= 0:
        raise SchemaError(f"adjusted strike {strike} is not positive")
    deliverable = a.new_deliverable or t.deliverable
    return replace(
        t,
        root=a.new_root or t.root,
        strike=_round_strike(strike),
        deliverable=deliverable,
        adjusted=t.adjusted or deliverable != t.deliverable,
    )


def position_factor(a: CorporateActionRow) -> float:
    """Contracts held after per contract held before (whole forward splits; else 1)."""
    if a.action_type == "split" and a.new_deliverable is None and a.strike_divisor is None:
        m = _whole_forward_split(a)
        if m is not None:
            return float(m)
    return 1.0


def apply_action(
    registry: ContractRegistry, a: CorporateActionRow, contract_ids: list[str]
) -> list[ContractGeneration]:
    """Append the adjusted generation to every listed contract alive on the effective date."""
    out = []
    for cid in contract_ids:
        try:
            cur = registry.terms_on(cid, a.effective_date - _ONE_DAY)
        except KeyError:
            continue
        if cur.underlying != a.underlying or cur.expiry < a.effective_date:
            continue
        out.append(registry.adjust(cid, adjusted_terms(cur, a), a.effective_date, a.action_id))
    return out


def price_adjustment_factor(actions: list[CorporateActionRow], start: date, end: date) -> float:
    """Factor that puts an underlying price at ``start`` on the share basis of ``end``
    (splits with effective date in (start, end]); multiply the earlier price by it."""
    f = 1.0
    for a in actions:
        if a.action_type == "split" and start < a.effective_date <= end:
            if a.ratio_new is None or a.ratio_old is None:
                raise SchemaError(f"split {a.action_id} without ratios")
            f *= a.ratio_old / a.ratio_new
    return f


def to_pit_record(
    a: CorporateActionRow, calendar: TradingCalendar, ingested_ts: datetime | None = None
) -> PITRecord:
    if not calendar.is_session(a.effective_date):
        raise SchemaError(f"effective date {a.effective_date} of {a.action_id} is not a session")
    eff = calendar.open_utc(a.effective_date)
    if a.published_ts > eff:
        raise SchemaError(f"action {a.action_id} published after it took effect")
    payload = {
        "action_id": a.action_id,
        "action_type": a.action_type,
        "ratio_new": a.ratio_new,
        "ratio_old": a.ratio_old,
        "cash_amount": a.cash_amount,
        "new_root": a.new_root,
        "new_deliverable": a.new_deliverable,
        "occ_memo": a.occ_memo,
    }
    return PITRecord(
        f"ca:{a.action_id}",
        "corporate_action",
        a.underlying,
        a.published_ts,
        a.published_ts,
        ingested_ts or a.ingested_ts or a.published_ts,
        eff,
        payload,
    )
