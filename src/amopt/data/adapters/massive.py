"""Massive (formerly Polygon.io) option-chain snapshot adapter (Phase 4; NOT yet licensed).

Endpoint (Massive docs, "Option Chain Snapshot", retrieved 2026-12-22):
``GET /v3/snapshot/options/{underlyingAsset}``, paginated with ``next_url``. Index chains use
the prefixed index (``I:SPX``). Plan access per the docs: not in Options Basic (free); included
in Options Starter, Developer and Advanced (15-minute delayed on Starter and Developer). The
``last_quote`` object is returned only on plans that include quotes. Whether Starter includes
quotes was not confirmed (R-4-02).

Fields used (``results[]``): ``details`` {contract_type, exercise_style, expiration_date,
shares_per_contract, strike_price, ticker}, ``last_quote`` {bid, ask, bid_size, ask_size,
last_updated (ns)}, ``day.volume``, ``open_interest`` ("held at the end of the last trading
day"), ``implied_volatility`` and ``greeks.delta`` (kept as diagnostics only),
``underlying_asset`` {price, last_updated (ns), ticker}. The docs show these sub-fields only
in a sample response, without definitions; the mapping is provisional until checked on a real
response (gate G1).

Licence (Massive Market Data Terms, updated 2025-08-28): personal, non-business use only; no
redistribution or publication; stored data deleted within 30 days after the licence ends. The
dataset entry ``massive_options`` in ``data/licences.toml`` is ``not_approved`` until the user
approves a plan.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

from amopt.data.adapters.protocol import (
    PRODUCTS,
    NormalizedSnapshot,
    PermanentError,
    RawSnapshot,
    TransientError,
    Transport,
    build_quote,
    snapshot_id,
)
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry, parse_occ
from amopt.data.schema import (
    AvailabilityPolicy,
    Exercise,
    OptionQuote,
    Provenance,
    Right,
    SchemaError,
    UnderlyingQuote,
)

__all__ = ["MassiveChainSource"]

BASE = "https://api.massive.com"
INDEX_UNDERLYINGS = {"SPX": "I:SPX", "XSP": "I:XSP"}


def _ns(x: Any) -> datetime | None:
    if x is None:
        return None
    return datetime.fromtimestamp(int(x) / 1e9, tz=UTC)


def _f(x: Any) -> float | None:
    return None if x is None else float(x)


def _i(x: Any) -> int | None:
    return None if x is None else int(x)


def http_errors(status: int, body: str) -> None:
    if status == 200:
        return
    if status in (429, 500, 502, 503, 504):
        raise TransientError(f"HTTP {status}")
    raise PermanentError(f"HTTP {status}: {body[:200]}")


class MassiveChainSource:
    name = "massive"

    def __init__(
        self,
        transport: Transport | None,
        calendar: TradingCalendar,
        *,
        dataset_id: str = "massive_options",
        api_key_env: str = "MASSIVE_API_KEY",
        policy: AvailabilityPolicy | None = None,
        timeout: float = 30.0,
        max_pages: int = 200,
    ) -> None:
        self.transport = transport
        self.calendar = calendar
        self.dataset_id = dataset_id
        self.provenance = Provenance.OBSERVED
        self.api_key_env = api_key_env
        self.policy = policy or AvailabilityPolicy("forward")
        self.timeout = timeout
        self.max_pages = max_pages

    def fetch(self, underlying: str, as_of: datetime, trade_date: date) -> RawSnapshot:
        if self.transport is None:
            raise PermanentError("no transport configured (offline)")
        key = os.environ.get(self.api_key_env)
        if not key:
            raise PermanentError(f"credential {self.api_key_env} is not set")
        headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
        url = f"{BASE}/v3/snapshot/options/{INDEX_UNDERLYINGS.get(underlying, underlying)}"
        params: Mapping[str, str] = {"limit": "250"}
        pages: list[str] = []
        while url and len(pages) < self.max_pages:
            status, body = self.transport.get(url, params, headers, self.timeout)
            http_errors(status, body)
            pages.append(body)
            url = json.loads(body).get("next_url") or ""
            params = {}  # next_url already carries the cursor
        if url:
            raise TransientError(f"more than {self.max_pages} pages; chain truncated")
        return RawSnapshot(
            self.name, underlying, as_of, datetime.now(UTC), tuple(pages), trade_date
        )

    def normalize(self, raw: RawSnapshot, registry: ContractRegistry) -> NormalizedSnapshot:
        sid = snapshot_id(raw.source, self.dataset_id, raw.underlying, raw.trade_date, raw.label)
        oi_date = self.calendar.previous_session(raw.trade_date)
        quotes: list[OptionQuote] = []
        issues: list[str] = []
        und: UnderlyingQuote | None = None
        for body in raw.pages:
            doc = json.loads(body)
            if doc.get("status") not in ("OK", "DELAYED"):
                issues.append(f"page status {doc.get('status')!r}")
            for res in doc.get("results", []):
                try:
                    q = self._quote(res, raw, registry, oi_date)
                except (SchemaError, KeyError, TypeError, ValueError) as e:
                    issues.append(f"{res.get('details', {}).get('ticker')}: {e}")
                    continue
                quotes.append(q)
                ua = res.get("underlying_asset") or {}
                if und is None and ua.get("price") is not None:
                    ts = _ns(ua.get("last_updated"))
                    if ts is None:
                        issues.append("underlying price without a timestamp")
                        continue
                    kind = "index_value" if str(ua.get("ticker", "")).startswith("I:") else "quote"
                    und = UnderlyingQuote(
                        self.dataset_id,
                        self.provenance,
                        sid,
                        raw.underlying,
                        kind,
                        None,
                        None,
                        float(ua["price"]),
                        ts,
                        self.policy.published(ts, raw.retrieved_ts),
                        raw.retrieved_ts,
                        raw.trade_date,
                    )
        if und is None:
            issues.append("no underlying price in the response")
        return NormalizedSnapshot(sid, quotes, und, issues)

    def _quote(
        self, res: Mapping[str, Any], raw: RawSnapshot, registry: ContractRegistry, oi_date: date
    ) -> OptionQuote:
        det = res["details"]
        root = parse_occ(det["ticker"])[0]
        if root not in PRODUCTS:
            raise SchemaError(f"root {root} not in the product table")
        lq = res.get("last_quote") or {}
        ts = _ns(lq.get("last_updated"))
        if ts is None:
            raise SchemaError("no quote timestamp (plan without quotes?)")
        ex = det.get("exercise_style")
        prod = PRODUCTS[root]
        shares = _f(det.get("shares_per_contract"))
        deliverable = None  # the product's standard deliverable
        if shares is not None and prod.settlement.value == "physical" and shares != 100.0:
            deliverable = f"{shares:g} {prod.underlying}"  # adjusted deliverable (OCC memo)
        return build_quote(
            raw=raw,
            dataset_id=self.dataset_id,
            provenance=self.provenance,
            registry=registry,
            policy=self.policy,
            root=root,
            expiry=date.fromisoformat(det["expiration_date"]),
            right=Right("C" if det["contract_type"] == "call" else "P"),
            strike=float(det["strike_price"]),
            vendor_symbol=det["ticker"],
            bid=_f(lq.get("bid")),
            ask=_f(lq.get("ask")),
            bid_size=_i(lq.get("bid_size")),
            ask_size=_i(lq.get("ask_size")),
            last=_f((res.get("last_trade") or {}).get("price")),
            volume=_i((res.get("day") or {}).get("volume")),
            open_interest=_i(res.get("open_interest")),
            oi_date=oi_date,
            vendor_iv=_f(res.get("implied_volatility")),
            vendor_delta=_f((res.get("greeks") or {}).get("delta")),
            quote_ts=ts,
            deliverable=deliverable,
            exercise=Exercise(ex) if ex else None,
        )
