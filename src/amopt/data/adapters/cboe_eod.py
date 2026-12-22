"""Cboe DataShop "Option EOD Summary" file adapter (Phase 4; paid product, NOT licensed).

Product page (Cboe DataShop, retrieved 2026-12-22): two snapshots per day, 15:45 ET and end of
day; fields in order: Underlying Symbol, Quote Date, Root, Expiration, Strike, Option Type,
Open, High, Low, Close, Trade Volume, Bid Size 1545, Bid 1545, Ask Size 1545, Ask 1545,
Underlying Bid 1545, Underlying Ask 1545, (Calcs: Active Underlying Price, IV and Greeks 1545),
Bid Size EOD, Bid EOD, Ask Size EOD, Ask EOD, Underlying Bid EOD, Underlying Ask EOD, VWAP,
Open Interest. Index underlyings (SPX) have no underlying bid/ask unless a separate Cboe Global
Indices licence is held; use the parity-implied forward instead (:mod:`amopt.data.carry`).

Column names. The page lists display names; this adapter accepts them and their snake_case
forms (``bid_size_1545``). The exact header of the delivered file was not checked (gate G1).

Clocks. The 15:45 quotes were public in real time on OPRA, so bulk history uses
``AvailabilityPolicy("public_plus_delay")`` with zero delay (pit.py rule 3: availability is
reconstructed from publication, not download). The open-interest date is not stated on the
page; this adapter assumes the previous session (R-4-06), and the PIT bridge makes it
available only from the next session's open.

This is a file source: ``fetch`` is not available; use :func:`snapshots_from_csv`.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from typing import Any

from amopt.data.adapters.protocol import (
    PRODUCTS,
    NormalizedSnapshot,
    PermanentError,
    RawSnapshot,
    build_quote,
    snapshot_id,
)
from amopt.data.calendar import NEW_YORK, TradingCalendar
from amopt.data.contracts import ContractRegistry
from amopt.data.schema import (
    AvailabilityPolicy,
    OptionQuote,
    Provenance,
    Right,
    SchemaError,
    UnderlyingQuote,
)

__all__ = ["CboeEodSummarySource", "snapshots_from_csv"]


def _snake(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _rows(text: str) -> Iterator[dict[str, str]]:
    rd = csv.DictReader(io.StringIO(text))
    for r in rd:
        yield {_snake(k): (v.strip() if isinstance(v, str) else v) for k, v in r.items() if k}


def _f(x: str | None) -> float | None:
    return None if x is None or x == "" else float(x)


def _i(x: str | None) -> int | None:
    return None if x is None or x == "" else int(float(x))


def snapshots_from_csv(
    text: str, retrieved_ts: datetime, source: str = "cboe_eod", label: str = "1545"
) -> list[RawSnapshot]:
    """Split a (daily or monthly) file into one raw snapshot per (underlying, quote date)."""
    groups: dict[tuple[str, str], list[str]] = {}
    lines = text.splitlines()
    if not lines:
        return []
    header = lines[0]
    for line, row in zip(lines[1:], _rows(text), strict=True):
        u = row["underlying_symbol"].lstrip("^")
        groups.setdefault((u, row["quote_date"]), []).append(line)
    out = []
    for (u, d), body in sorted(groups.items()):
        out.append(
            RawSnapshot(
                source,
                u,
                retrieved_ts,
                retrieved_ts,
                ("\n".join([header, *body]),),
                date.fromisoformat(d),
                label,
            )
        )
    return out


class CboeEodSummarySource:
    name = "cboe_eod"

    def __init__(
        self,
        calendar: TradingCalendar,
        *,
        dataset_id: str = "cboe_datashop_eod",
        provenance: Provenance = Provenance.OBSERVED,
        policy: AvailabilityPolicy | None = None,
        snapshot: str = "1545",
    ) -> None:
        if snapshot not in ("1545", "eod"):
            raise ValueError("snapshot must be '1545' or 'eod'")
        self.calendar = calendar
        self.dataset_id = dataset_id
        self.provenance = provenance
        self.policy = policy or AvailabilityPolicy("public_plus_delay")
        self.snapshot = snapshot

    def fetch(self, underlying: str, as_of: datetime, trade_date: date) -> RawSnapshot:
        raise PermanentError("Cboe EOD Summary is a file product; use snapshots_from_csv")

    def _snap_ts(self, d: date) -> datetime:
        if self.snapshot == "1545":
            return datetime.combine(d, time(15, 45), tzinfo=NEW_YORK).astimezone(UTC)
        return self.calendar.close_utc(d)

    def normalize(self, raw: RawSnapshot, registry: ContractRegistry) -> NormalizedSnapshot:
        sid = snapshot_id(raw.source, self.dataset_id, raw.underlying, raw.trade_date, raw.label)
        ts = self._snap_ts(raw.trade_date)
        oi_date = self.calendar.previous_session(raw.trade_date)
        s = self.snapshot
        quotes: list[OptionQuote] = []
        issues: list[str] = []
        ub: float | None = None
        ua: float | None = None
        for row in _rows(raw.pages[0]):
            try:
                quotes.append(self._quote(row, raw, registry, ts, oi_date))
            except (SchemaError, KeyError, ValueError) as e:
                issues.append(f"{row.get('root')} {row.get('expiration')} {row.get('strike')}: {e}")
            ub = ub if ub is not None else _f(row.get(f"underlying_bid_{s}"))
            ua = ua if ua is not None else _f(row.get(f"underlying_ask_{s}"))
        und = None
        if ub is not None and ua is not None and ua > 0:
            und = UnderlyingQuote(
                self.dataset_id,
                self.provenance,
                sid,
                raw.underlying,
                "quote",
                ub,
                ua,
                None,
                ts,
                self.policy.published(ts, raw.retrieved_ts),
                raw.retrieved_ts,
                raw.trade_date,
            )
        else:
            issues.append(
                "no underlying bid/ask (index underlyings need a separate licence; "
                "use the parity-implied forward)"
            )
        return NormalizedSnapshot(sid, quotes, und, issues)

    def _quote(
        self,
        row: dict[str, Any],
        raw: RawSnapshot,
        registry: ContractRegistry,
        ts: datetime,
        oi_date: date,
    ) -> OptionQuote:
        root = row["root"]
        if root not in PRODUCTS:
            raise SchemaError(f"root {root} not in the product table")
        s = self.snapshot
        right = Right(row["option_type"].upper()[0])
        return build_quote(
            raw=raw,
            dataset_id=self.dataset_id,
            provenance=self.provenance,
            registry=registry,
            policy=self.policy,
            root=root,
            expiry=date.fromisoformat(row["expiration"]),
            right=right,
            strike=float(row["strike"]),
            vendor_symbol=None,
            bid=_f(row.get(f"bid_{s}")),
            ask=_f(row.get(f"ask_{s}")),
            bid_size=_i(row.get(f"bid_size_{s}")),
            ask_size=_i(row.get(f"ask_size_{s}")),
            last=_f(row.get("close")),
            volume=_i(row.get("trade_volume")),
            open_interest=_i(row.get("open_interest")),
            oi_date=oi_date,
            vendor_iv=_f(row.get(f"implied_volatility_{s}")),
            vendor_delta=_f(row.get(f"delta_{s}")),
            quote_ts=ts,
        )
