"""The common vendor-adapter interface (interface only; no adapters in Phase 0).

Point-in-time rule (correction 4). Every record carries two clocks:

* ``published_at``: when the information became knowable (announcement,
  quote timestamp, file release). Visibility is decided by THIS clock.
* ``effective_at``: when it takes effect (ex-dividend date, expiry, trade date).

A record is visible at forecast origin ``t`` iff ``published_at <= t``. Its
``effective_at`` may lie in the future: a dividend announced before ``t`` with
an ex-date after ``t`` is valid information and must reach the pricing model.
Filtering on ``effective_at`` would wrongly hide it; filtering on nothing would
leak unannounced dividends.

Branches (data dependency register): A = synthetic and legally forward-
collected snapshots, B = UMass WRDS / OptionMetrics if approved, C = paid data
only after explicit approval. All implement the same Protocol.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol, runtime_checkable

__all__ = ["DividendRecord", "OptionQuoteRecord", "VendorAdapter", "visible_at"]


@dataclass(frozen=True)
class DividendRecord:
    underlying: str
    amount: float  # cash per share, in the underlying's currency
    ex_date: date  # effective_at
    published_at: datetime  # declaration time, timezone-aware UTC
    source_dataset: str


@dataclass(frozen=True)
class OptionQuoteRecord:
    underlying: str
    expiry: date
    strike: float
    right: Literal["C", "P"]
    exercise: Literal["american", "european"]
    multiplier: float  # contract multiplier; adjusted deliverables are flagged, not assumed
    deliverable_adjusted: bool
    bid: float | None
    ask: float | None
    quote_time: datetime  # published_at for a quote, timezone-aware UTC
    source_dataset: str


def visible_at[R: (DividendRecord, OptionQuoteRecord)](
    records: Iterable[R], origin: datetime
) -> Iterator[R]:
    """Records knowable at ``origin`` (by publication time, never effective time)."""
    if origin.tzinfo is None:
        raise ValueError("origin must be timezone-aware")
    for r in records:
        published = r.published_at if isinstance(r, DividendRecord) else r.quote_time
        if published.tzinfo is None:
            raise ValueError("record timestamps must be timezone-aware")
        if published <= origin:
            yield r


@runtime_checkable
class VendorAdapter(Protocol):
    """What every data source (branch A, B or C) must provide."""

    dataset_id: str  # must exist in data/licences.toml

    def option_quotes(
        self, underlying: str, start: date, end: date
    ) -> Iterator[OptionQuoteRecord]: ...

    def dividends(self, underlying: str, start: date, end: date) -> Iterator[DividendRecord]: ...
