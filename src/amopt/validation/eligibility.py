"""Experiment-specific eligibility of screened quotes (after the first real WRDS sample).

Why. The Phase 4 quality screen answers "is this a structurally valid observation?". Its
``flag`` reasons (``zero_bid``, ``wide_spread``, ``locked``, ``open_interest_missing``,
``nonstandard_deliverable``, ``carry_missing``) are NON-FATAL BY DESIGN: a zero bid or a wide
spread is a true fact about the market, not a data error, so the screen keeps the quote. That
is why the validated sample accepted all 186,058 normalized quotes while flagging 14,374 zero
bids and 10,771 wide spreads: the flags are intentional warnings, not a screening defect.
(Two real gaps were found and are closed here: the sample validation applied no model-free
bound check, and the staleness and desync rules cannot fire on end-of-day snapshots whose
quote and retrieval times coincide; both are now reported as such.)

Whether a flagged quote may be USED depends on the experiment, so eligibility is decided per
PURPOSE and per VARIANT, and every failing rule is recorded (nothing is dropped without a
reason, and a quote's reasons are all kept, not only the first):

* ``calibration``: fitting surfaces or model parameters to today's prices. A zero bid gives no
  two-sided price, and a mid of a tick-wide quote carries a large relative error, so the base
  variant requires bid > 0, a relative spread <= 0.5, a mid >= 0.05, at least 7 days to
  expiry, a standard deliverable and an out-of-the-money (or at-the-money) quote;
* ``forecasting``: a quote used as a forecast origin or target. It needs a two-sided price
  (bid > 0) at its own observation time and must outlive the forecast horizon. Note: requiring
  the TARGET to be observable conditions on information at the target date. That selection is
  reported with the results and never used to choose models;
* ``executable``: evaluation against executable prices (buy at the ask, sell at the bid). The
  spread is the object of study, so the base variant does not cap it; it requires both sides
  > 0 and open interest > 0.

Variants ``strict``, ``base`` and ``loose`` exist so that results can be shown to be (or not
to be) sensitive to the filter; the base variant is the one fixed for each registered
experiment before it runs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from amopt.data.schema import OptionQuote, RejectionRow

__all__ = [
    "PURPOSES",
    "VARIANTS",
    "EligibilityRules",
    "QuoteEligibility",
    "assess",
    "rules_for",
    "summarize",
]

PURPOSES = ("calibration", "forecasting", "executable")
VARIANTS = ("strict", "base", "loose")


@dataclass(frozen=True)
class EligibilityRules:
    purpose: str
    variant: str
    require_bid: bool = True
    max_rel_spread: float | None = 0.5  # (ask - bid) / mid; None: no cap
    min_mid: float = 0.0
    min_days: int = 0  # calendar days from trade date to expiry
    standard_deliverable: bool = True
    otm_only: bool = False
    require_open_interest: bool = False
    min_volume: int = 0
    horizon_days: int = 0  # forecasting: the contract must outlive the horizon


_TABLE: dict[tuple[str, str], dict[str, object]] = {
    ("calibration", "strict"): {
        "max_rel_spread": 0.25,
        "min_mid": 0.10,
        "min_days": 14,
        "otm_only": True,
        "require_open_interest": True,
    },
    ("calibration", "base"): {
        "max_rel_spread": 0.5,
        "min_mid": 0.05,
        "min_days": 7,
        "otm_only": True,
    },
    ("calibration", "loose"): {
        "max_rel_spread": 1.0,
        "min_mid": 0.01,
        "min_days": 2,
        "otm_only": False,
    },
    ("forecasting", "strict"): {
        "max_rel_spread": 0.5,
        "min_mid": 0.10,
        "min_days": 7,
        "require_open_interest": True,
    },
    ("forecasting", "base"): {"max_rel_spread": 1.0, "min_mid": 0.05, "min_days": 2},
    ("forecasting", "loose"): {
        "require_bid": False,
        "max_rel_spread": None,
        "min_mid": 0.0,
        "min_days": 1,
        "standard_deliverable": False,
    },
    ("executable", "strict"): {
        "max_rel_spread": 0.5,
        "require_open_interest": True,
        "min_volume": 1,
    },
    ("executable", "base"): {"max_rel_spread": None, "require_open_interest": True},
    ("executable", "loose"): {"max_rel_spread": None},
}


def rules_for(purpose: str, variant: str = "base", *, horizon_days: int = 0) -> EligibilityRules:
    if (purpose, variant) not in _TABLE:
        raise ValueError(f"unknown purpose/variant {purpose!r}/{variant!r}")
    kw = dict(_TABLE[(purpose, variant)])
    return EligibilityRules(purpose, variant, horizon_days=horizon_days, **kw)  # type: ignore[arg-type]


@dataclass(frozen=True)
class QuoteEligibility:
    contract_id: str
    snapshot_id: str
    eligible: bool
    reasons: tuple[str, ...]


def _reasons(
    q: OptionQuote, rules: EligibilityRules, rejected: bool, spot: float | None
) -> list[str]:
    out: list[str] = []
    if rejected:
        out.append("screen_reject")
    bid, ask = q.bid, q.ask
    if ask is None or ask <= 0:
        out.append("no_ask")
        return out
    if bid is None:
        out.append("no_bid")
        return out
    if rules.require_bid and bid <= 0:
        out.append("zero_bid")
    mid = 0.5 * (bid + ask)
    if mid < rules.min_mid:
        out.append("mid_below_minimum")
    if rules.max_rel_spread is not None and mid > 0 and (ask - bid) / mid > rules.max_rel_spread:
        out.append("spread_above_maximum")
    days = (q.expiry - q.trade_date).days
    if days < max(rules.min_days, rules.horizon_days + 1):
        out.append("too_close_to_expiry")
    if rules.standard_deliverable and q.adjusted:
        out.append("nonstandard_deliverable")
    if rules.otm_only:
        if spot is None:
            out.append("no_spot_for_moneyness")
        elif (q.right.value == "C" and q.strike < spot) or (
            q.right.value == "P" and q.strike > spot
        ):
            out.append("in_the_money")
    if rules.require_open_interest and not (q.open_interest or 0) > 0:
        out.append("no_open_interest")
    if rules.min_volume and (q.volume or 0) < rules.min_volume:
        out.append("volume_below_minimum")
    return out


def assess(
    quotes: Iterable[OptionQuote],
    screen_rows: Iterable[RejectionRow],
    rules: EligibilityRules,
    *,
    spot: Mapping[tuple[str, object], float] | None = None,
    extra_rejects: Mapping[tuple[str, str], Sequence[str]] | None = None,
) -> list[QuoteEligibility]:
    """Eligibility of each quote for ``rules`` with every failing reason. ``spot`` maps
    (underlying, trade_date) to the reference spot; ``extra_rejects`` maps (snapshot_id,
    contract_id) to further reasons (for example a failed model-free bound check)."""
    rej = {(r.snapshot_id, r.contract_id) for r in screen_rows if r.severity == "reject"}
    out = []
    for q in quotes:
        k = (q.snapshot_id, q.contract_id)
        s = spot.get((q.underlying, q.trade_date)) if spot is not None else None
        rs = _reasons(q, rules, k in rej, s)
        if extra_rejects and k in extra_rejects:
            rs += list(extra_rejects[k])
        out.append(QuoteEligibility(q.contract_id, q.snapshot_id, not rs, tuple(rs)))
    return out


def summarize(results: Sequence[QuoteEligibility]) -> dict[str, object]:
    """Aggregate counts only (shareable): eligible, excluded, and every reason's count (a quote
    with several reasons counts once under each), plus the number excluded by EXACTLY one."""
    reasons: Counter[str] = Counter()
    single: Counter[str] = Counter()
    for r in results:
        reasons.update(r.reasons)
        if len(r.reasons) == 1:
            single[r.reasons[0]] += 1
    n = len(results)
    ok = sum(r.eligible for r in results)
    return {
        "quotes": n,
        "eligible": ok,
        "excluded": n - ok,
        "eligible_share": round(ok / n, 4) if n else None,
        "reasons": dict(sorted(reasons.items())),
        "sole_reason": dict(sorted(single.items())),
    }
