"""Provider-independent ingestion interface (Phase 4).

An adapter is split into two halves so that everything except the network call is testable
offline and reproducible:

* ``fetch(underlying, as_of) -> RawSnapshot``: the network call (HTTP through an injected
  :class:`Transport`), returning the raw response text and the retrieval time. It raises
  :class:`TransientError` for failures worth retrying (timeouts, HTTP 429/5xx) and
  :class:`PermanentError` for those that are not (authentication, entitlement, HTTP 4xx).
* ``normalize(raw) -> NormalizedSnapshot``: a pure function of the raw text, producing schema
  records (:mod:`amopt.data.schema`) and a list of field-level issues.

Raw responses can be archived (they are the vendor's data, so only where the licence permits
retention) and re-normalized later with a newer adapter version.

Terms a chain response does not carry (exercise style, settlement, AM/PM, the deliverable) come
from :data:`PRODUCTS`, a reference table of option roots with its sources. A root missing from
the table is an error, not a default.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol, runtime_checkable

from amopt.data.contracts import ContractRegistry, format_occ, parse_occ
from amopt.data.schema import (
    AvailabilityPolicy,
    ContractTerms,
    Exercise,
    OptionQuote,
    Provenance,
    Right,
    SchemaError,
    Settlement,
    UnderlyingQuote,
)

__all__ = [
    "PRODUCTS",
    "AdapterError",
    "ChainSource",
    "NormalizedSnapshot",
    "PermanentError",
    "Product",
    "RawSnapshot",
    "TransientError",
    "Transport",
    "build_quote",
    "product_terms",
    "snapshot_id",
]


class AdapterError(RuntimeError):
    pass


class TransientError(AdapterError):
    """Worth retrying (timeout, connection reset, HTTP 429 or 5xx)."""


class PermanentError(AdapterError):
    """Not worth retrying (authentication, entitlement, malformed request, HTTP 4xx)."""


@dataclass(frozen=True, slots=True)
class Product:
    underlying: str
    exercise: Exercise
    settlement: Settlement
    settle_timing: str
    multiplier: float
    deliverable: str
    source: str
    #: AM/PM settlements this root has been listed with; empty = only ``settle_timing``. A
    #: root with several (XSP) needs the series' own settlement from the data source; the
    #: default ``settle_timing`` applies only to sources that state no per-series value.
    allowed_timings: tuple[str, ...] = ()

    def timings(self) -> tuple[str, ...]:
        return self.allowed_timings or (self.settle_timing,)


PRODUCTS: dict[str, Product] = {
    "SPY": Product(
        "SPY",
        Exercise.AMERICAN,
        Settlement.PHYSICAL,
        "PM",
        100.0,
        "100 SPY",
        "Cboe/OCC: SPY options are American-style, physically settled",
    ),
    "QQQ": Product(
        "QQQ",
        Exercise.AMERICAN,
        Settlement.PHYSICAL,
        "PM",
        100.0,
        "100 QQQ",
        "Cboe/OCC: ETF options are American-style, physically settled",
    ),
    "IWM": Product(
        "IWM",
        Exercise.AMERICAN,
        Settlement.PHYSICAL,
        "PM",
        100.0,
        "100 IWM",
        "Cboe/OCC: ETF options are American-style, physically settled",
    ),
    "SPX": Product(
        "SPX",
        Exercise.EUROPEAN,
        Settlement.CASH,
        "AM",
        100.0,
        "cash x 100 SPX",
        "Cboe SPX specifications: European, cash-settled, standard AM-settled",
    ),
    "SPXW": Product(
        "SPX",
        Exercise.EUROPEAN,
        Settlement.CASH,
        "PM",
        100.0,
        "cash x 100 SPX",
        "Cboe SPX specifications: SPXW weeklys/EOM are PM-settled",
    ),
    "XSP": Product(
        "XSP",
        Exercise.EUROPEAN,
        Settlement.CASH,
        "PM",
        100.0,
        "cash x 100 XSP",
        "Cboe XSP (Mini-SPX, 1/10 of SPX): European, cash-settled. Listed AM-settled "
        "under Cboe Rule 4.13; PM-settled XSP approved in 2013 (SEC Release 34-70087, pilot) "
        "and made permanent in 2023 (SEC Release 34-98455); Cboe's current specification "
        "lists the XSP root as PM. Settlement therefore varies by series and date: "
        "historical rows need the source's per-series flag",
        ("AM", "PM"),
    ),
}


@dataclass(frozen=True)
class RawSnapshot:
    source: str  # adapter name, e.g. "massive"
    underlying: str
    requested_ts: datetime
    retrieved_ts: datetime
    pages: tuple[str, ...]  # raw response bodies (JSON or CSV text), in order
    trade_date: date
    label: str = "1545"  # which snapshot of the session (near-close by default)


@dataclass
class NormalizedSnapshot:
    snapshot_id: str
    quotes: list[OptionQuote]
    underlying: UnderlyingQuote | None
    issues: list[str] = field(default_factory=list)


@runtime_checkable
class Transport(Protocol):
    def get(
        self, url: str, params: Mapping[str, str], headers: Mapping[str, str], timeout: float
    ) -> tuple[int, str]: ...


@runtime_checkable
class ChainSource(Protocol):
    name: str
    dataset_id: str
    provenance: Provenance

    def fetch(self, underlying: str, as_of: datetime, trade_date: date) -> RawSnapshot: ...

    def normalize(self, raw: RawSnapshot, registry: ContractRegistry) -> NormalizedSnapshot: ...


def snapshot_id(source: str, dataset_id: str, underlying: str, trade_date: date, label: str) -> str:
    """Deterministic: re-collecting the same session gives the same id (idempotent writes)."""
    return f"{source}:{dataset_id}:{underlying}:{trade_date.isoformat()}:{label}"


def product_terms(
    root: str,
    expiry: date,
    right: Right,
    strike: float,
    *,
    multiplier: float | None = None,
    deliverable: str | None = None,
    exercise: Exercise | None = None,
    settle_timing: str | None = None,
) -> ContractTerms:
    """Contract terms from the product table (a root missing from it is an error).

    ``settle_timing`` is the source's per-series AM/PM value; it must be one the root has
    been listed with (``Product.timings``), otherwise the row is refused."""
    prod = PRODUCTS.get(root)
    if prod is None:
        raise SchemaError(f"option root {root!r} is not in the product table")
    if exercise is not None and exercise is not prod.exercise:
        raise SchemaError(f"{root}: vendor exercise {exercise} contradicts product table")
    if settle_timing is not None and settle_timing not in prod.timings():
        raise SchemaError(
            f"{root}: settlement {settle_timing} contradicts the product table {prod.timings()}"
        )
    timing = settle_timing or prod.settle_timing
    mult = prod.multiplier if multiplier is None else multiplier
    deliv = deliverable or prod.deliverable
    adjusted = deliv != prod.deliverable or mult != prod.multiplier
    return ContractTerms(
        prod.underlying,
        root,
        expiry,
        right,
        strike,
        prod.exercise,
        prod.settlement,
        timing,
        mult,
        deliv,
        adjusted,
    )


def build_quote(
    *,
    raw: RawSnapshot,
    dataset_id: str,
    provenance: Provenance,
    registry: ContractRegistry,
    policy: AvailabilityPolicy,
    root: str,
    expiry: date,
    right: Right,
    strike: float,
    vendor_symbol: str | None,
    bid: float | None,
    ask: float | None,
    bid_size: int | None,
    ask_size: int | None,
    last: float | None,
    volume: int | None,
    open_interest: int | None,
    oi_date: date | None,
    vendor_iv: float | None,
    vendor_delta: float | None,
    quote_ts: datetime,
    bid_ts: datetime | None = None,
    ask_ts: datetime | None = None,
    multiplier: float | None = None,
    deliverable: str | None = None,
    exercise: Exercise | None = None,
    contract_id: str | None = None,
    settle_timing: str | None = None,
    published_ts: datetime | None = None,
    vintage_known: bool = True,
) -> OptionQuote:
    """Assemble one quote: product terms, OCC symbol cross-check, persistent id, clocks.

    ``contract_id`` overrides the registry lookup when the caller tracks ids itself (e.g. the
    OptionMetrics adapter maps the vendor's ``optionid``). ``published_ts`` is required with a
    ``vendor_release`` policy and refused otherwise."""
    if (published_ts is None) == (policy.mode == "vendor_release"):
        raise SchemaError("published_ts must be given exactly when policy is vendor_release")
    terms = product_terms(
        root,
        expiry,
        right,
        strike,
        multiplier=multiplier,
        deliverable=deliverable,
        exercise=exercise,
        settle_timing=settle_timing,
    )
    mult, deliv, adjusted = terms.multiplier, terms.deliverable, terms.adjusted
    occ = format_occ(root, expiry, right, strike)
    if vendor_symbol is not None:
        vr, ve, vrt, vk = parse_occ(vendor_symbol)
        if (vr, ve, vrt, round(vk * 1000)) != (root, expiry, right, round(strike * 1000)):
            raise SchemaError(f"vendor symbol {vendor_symbol!r} disagrees with its fields")
    sid = snapshot_id(raw.source, dataset_id, raw.underlying, raw.trade_date, raw.label)
    return OptionQuote(
        dataset_id=dataset_id,
        provenance=provenance,
        snapshot_id=sid,
        contract_id=contract_id or registry.resolve(terms, raw.trade_date),
        occ_symbol=occ,
        underlying=terms.underlying,
        root=root,
        expiry=expiry,
        right=right,
        strike=strike,
        exercise=terms.exercise,
        settlement=terms.settlement,
        settle_timing=terms.settle_timing,
        multiplier=mult,
        deliverable=deliv,
        adjusted=adjusted,
        bid=bid,
        ask=ask,
        bid_size=bid_size,
        ask_size=ask_size,
        last=last,
        volume=volume,
        open_interest=open_interest,
        oi_date=oi_date,
        vendor_iv=vendor_iv,
        vendor_delta=vendor_delta,
        quote_ts=quote_ts,
        published_ts=(
            published_ts
            if published_ts is not None
            else policy.published(quote_ts, raw.retrieved_ts)
        ),
        retrieved_ts=raw.retrieved_ts,
        trade_date=raw.trade_date,
        bid_ts=bid_ts,
        ask_ts=ask_ts,
        vintage_known=vintage_known,
    )
