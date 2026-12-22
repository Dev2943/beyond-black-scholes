"""Point-in-time record store with five timestamps (Phase 2V; extends ADR-0004's two clocks).

Every record carries (handover Part 4, section 3, "Timestamp semantics"):

* ``event_ts``     when the market event happened (quote, trade, close);
* ``published_ts`` when the information became publicly available (declaration, OI release);
* ``ingested_ts``  when our system stored it (bulk history: the download date, so it is NOT
  used for availability, see below);
* ``revised_ts``   when a vendor correction was issued (nullable), with ``supersedes_id``;
* ``effective_ts`` when it takes effect (ex-date, corporate-action effective date).

Availability at forecast origin t (the rules this module enforces):

1. A record is visible iff ``published_ts <= t`` (ADR-0004: publication, never effective time).
   For a correction, its own publication time is ``revised_ts``: a correction issued after t is
   invisible and the original stays visible; once the correction is published, the original it
   supersedes disappears.
2. A record whose vintage is unknown is refused unless the view is explicitly opened with
   ``allow_unknown_vintage=True``; results from such a view are flagged (``vintage_unknown``).
3. ``ingested_ts`` never makes a record visible earlier than ``published_ts`` and is not
   needed for visibility. A record ingested after t is still visible if it was published by t
   (bulk history), which is why availability is reconstructed from ``published_ts``.
4. Open interest: the conservative convention "available from the next trading day's open" is
   applied by :func:`open_interest_record`, which sets ``published_ts`` accordingly.
5. Dividends are ``dividend_announced`` (published at declaration) or ``dividend_forecast``
   (flagged). A view hides forecasts unless ``allow_forecast_dividends=True``.
6. Corporate actions: an *announced* action (published <= t, effective > t) is visible as
   information. Whether its *adjustment* may be applied is a separate question:
   :meth:`PITView.applicable_adjustments` returns only actions with ``effective_ts <= t``.

Every access through a :class:`PITView` is logged (record ids), so the leakage suite can audit
what a pipeline actually used, not only what it returned.

All timestamps are timezone-aware UTC ``datetime`` values. Synthetic data only in Phase 2V.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Any

__all__ = [
    "KINDS",
    "PITRecord",
    "PITStore",
    "PITView",
    "open_interest_record",
    "trading_day_after",
]

KINDS = frozenset({
    "quote", "trade", "underlying_close", "open_interest", "dividend_announced",
    "dividend_forecast", "corporate_action", "rate", "vendor_iv", "vendor_greek", "target",
})  # fmt: skip


def _aware(ts: datetime | None, name: str) -> None:
    if ts is not None and ts.tzinfo is None:
        raise ValueError(f"{name} must be timezone-aware")


@dataclass(frozen=True, slots=True)
class PITRecord:
    record_id: str
    kind: str
    key: str  # instrument / series identifier, e.g. "SPY|2027-01-15|C|500" or "SPY"
    event_ts: datetime
    published_ts: datetime
    ingested_ts: datetime
    effective_ts: datetime
    payload: Mapping[str, Any]
    revised_ts: datetime | None = None
    supersedes_id: str | None = None
    vintage_known: bool = True

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown record kind {self.kind!r}")
        for n in ("event_ts", "published_ts", "ingested_ts", "effective_ts", "revised_ts"):
            _aware(getattr(self, n), n)
        if (self.revised_ts is None) != (self.supersedes_id is None):
            raise ValueError("a correction needs both revised_ts and supersedes_id")
        if self.revised_ts is not None and self.revised_ts < self.published_ts:
            raise ValueError("revised_ts precedes published_ts")
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))

    @property
    def available_ts(self) -> datetime:
        """When this record (original or correction) became knowable."""
        return self.revised_ts if self.revised_ts is not None else self.published_ts


def open_interest_record(record_id: str, key: str, oi_date: datetime, value: float,
                         next_open: datetime, ingested_ts: datetime) -> PITRecord:  # fmt: skip
    """Open interest for ``oi_date`` is assumed available only from the next trading day's
    open (conservative; the vendor convention must be confirmed per source)."""
    if not next_open > oi_date:
        raise ValueError("next_open must be after oi_date")
    return PITRecord(record_id, "open_interest", key, oi_date, next_open, ingested_ts, oi_date,
                     {"open_interest": value, "oi_date": oi_date.isoformat()})  # fmt: skip


@dataclass
class PITView:
    """What a pipeline may see at ``origin``. Every returned record id is logged."""

    origin: datetime
    _visible: dict[str, PITRecord]
    allow_forecast_dividends: bool = False
    allow_unknown_vintage: bool = False
    accessed: list[str] = field(default_factory=list)
    vintage_unknown: bool = False

    def records(self, kind: str | None = None, key: str | None = None) -> list[PITRecord]:
        out = [r for r in self._visible.values()
               if (kind is None or r.kind == kind) and (key is None or r.key == key)]  # fmt: skip
        out.sort(key=lambda r: (r.event_ts, r.record_id))
        self.accessed.extend(r.record_id for r in out)
        self.vintage_unknown |= any(not r.vintage_known for r in out)
        return out

    def applicable_adjustments(self, key: str | None = None) -> list[PITRecord]:
        """Corporate actions whose adjustment may be APPLIED at origin (effective <= origin).
        Announced-but-not-yet-effective actions are visible via records() as information."""
        return [r for r in self.records("corporate_action", key) if r.effective_ts <= self.origin]


class PITStore:
    """Append-only store of PIT records (synthetic in Phase 2V)."""

    def __init__(self, records: Iterable[PITRecord] = ()) -> None:
        self._records: dict[str, PITRecord] = {}
        for r in records:
            self.add(r)

    def add(self, r: PITRecord) -> None:
        if r.record_id in self._records:
            raise ValueError(f"duplicate record id {r.record_id!r} (the store is append-only)")
        self._records[r.record_id] = r

    def all(self) -> list[PITRecord]:
        return list(self._records.values())

    def view(self, origin: datetime, *, allow_forecast_dividends: bool = False,
             allow_unknown_vintage: bool = False) -> PITView:  # fmt: skip
        _aware(origin, "origin")
        avail = {i: r for i, r in self._records.items() if r.available_ts <= origin}
        superseded = {r.supersedes_id for r in avail.values() if r.supersedes_id is not None}
        vis: dict[str, PITRecord] = {}
        for i, r in avail.items():
            if i in superseded:
                continue
            if r.kind == "dividend_forecast" and not allow_forecast_dividends:
                continue
            if not r.vintage_known and not allow_unknown_vintage:
                continue
            vis[i] = r
        return PITView(origin, vis, allow_forecast_dividends, allow_unknown_vintage)

    def without_future(self, origin: datetime) -> PITStore:
        """A copy with every record not yet available at ``origin`` deleted (leakage test L1)."""
        return PITStore(r for r in self._records.values() if r.available_ts <= origin)

    def perturbed_future(self, origin: datetime, perturb: Any) -> PITStore:
        """A copy whose not-yet-available records have their payload replaced by
        ``perturb(record) -> payload`` (leakage test L2)."""
        out = PITStore()
        for r in self._records.values():
            if r.available_ts > origin:
                r = PITRecord(r.record_id, r.kind, r.key, r.event_ts, r.published_ts,
                              r.ingested_ts, r.effective_ts, perturb(r), r.revised_ts,
                              r.supersedes_id, r.vintage_known)  # fmt: skip
            out.add(r)
        return out


def trading_day_after(ts: datetime, days: int = 1, open_hour: int = 14,
                      open_minute: int = 30) -> datetime:  # fmt: skip
    """Synthetic calendar helper: the open (default 14:30 UTC) ``days`` weekdays after ``ts``."""
    d = ts
    n = 0
    while n < days:
        d = d + timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return d.replace(hour=open_hour, minute=open_minute, second=0, microsecond=0)
