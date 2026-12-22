"""Tradier brokerage market-data adapter (Phase 4; NOT yet licensed).

Endpoints (Tradier documentation, "Get Options Chains", "Get Options Expirations", quotes
reference; retrieved 2026-12-22): ``GET /v1/markets/options/expirations``,
``GET /v1/markets/options/chains?symbol&expiration&greeks=true`` (one call per expiry; Greeks
and IV "courtesy of ORATS"), ``GET /v1/markets/quotes?symbols``. Option fields used: symbol,
root_symbol, strike, option_type, expiration_date, bid, ask, bidsize, asksize, bid_date and
ask_date (epoch milliseconds), last, volume, open_interest, contract_size, greeks.delta,
greeks.mid_iv. The chain carries no exercise style; it comes from the product table.

Access and licence (Tradier FAQ): APIs are entitled for personal use only unless one is a
Tradier Partner; market data is provided only to active Tradier Brokerage account holders and
cannot be redistributed. Historical data is not available for expired options. The dataset
entry ``tradier_chains`` is ``not_approved``.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from typing import Any

from amopt.data.adapters.massive import http_errors
from amopt.data.adapters.protocol import (
    PRODUCTS,
    NormalizedSnapshot,
    PermanentError,
    RawSnapshot,
    Transport,
    build_quote,
    snapshot_id,
)
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry, parse_occ
from amopt.data.schema import (
    AvailabilityPolicy,
    OptionQuote,
    Provenance,
    Right,
    SchemaError,
    UnderlyingQuote,
)

__all__ = ["TradierChainSource"]

BASE = "https://api.tradier.com/v1"


def _ms(x: Any) -> datetime | None:
    if not x:
        return None
    return datetime.fromtimestamp(int(x) / 1000.0, tz=UTC)


def _f(x: Any) -> float | None:
    return None if x is None else float(x)


def _i(x: Any) -> int | None:
    return None if x is None else int(x)


def _listify(x: Any) -> list[Any]:
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


class TradierChainSource:
    name = "tradier"

    def __init__(
        self,
        transport: Transport | None,
        calendar: TradingCalendar,
        *,
        dataset_id: str = "tradier_chains",
        token_env: str = "TRADIER_TOKEN",
        policy: AvailabilityPolicy | None = None,
        timeout: float = 30.0,
        max_expiries: int = 60,
    ) -> None:
        self.transport = transport
        self.calendar = calendar
        self.dataset_id = dataset_id
        self.provenance = Provenance.OBSERVED
        self.token_env = token_env
        self.policy = policy or AvailabilityPolicy("forward")
        self.timeout = timeout
        self.max_expiries = max_expiries

    def fetch(self, underlying: str, as_of: datetime, trade_date: date) -> RawSnapshot:
        if self.transport is None:
            raise PermanentError("no transport configured (offline)")
        tok = os.environ.get(self.token_env)
        if not tok:
            raise PermanentError(f"credential {self.token_env} is not set")
        h = {"Authorization": f"Bearer {tok}", "Accept": "application/json"}
        st, quote = self.transport.get(
            f"{BASE}/markets/quotes", {"symbols": underlying}, h, self.timeout
        )
        http_errors(st, quote)
        st, exp = self.transport.get(
            f"{BASE}/markets/options/expirations",
            {"symbol": underlying, "includeAllRoots": "true"},
            h,
            self.timeout,
        )
        http_errors(st, exp)
        dates = _listify((json.loads(exp).get("expirations") or {}).get("date"))
        pages = [quote]
        for d in dates[: self.max_expiries]:
            st, body = self.transport.get(
                f"{BASE}/markets/options/chains",
                {"symbol": underlying, "expiration": str(d), "greeks": "true"},
                h,
                self.timeout,
            )
            http_errors(st, body)
            pages.append(body)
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
            if "quotes" in doc:
                for uq in _listify((doc["quotes"] or {}).get("quote")):
                    if uq.get("symbol") != raw.underlying:
                        continue
                    ts = max(
                        (
                            t
                            for t in (
                                _ms(uq.get("bid_date")),
                                _ms(uq.get("ask_date")),
                                _ms(uq.get("trade_date")),
                            )
                            if t
                        ),
                        default=None,
                    )
                    if ts is None:
                        issues.append("underlying quote without a timestamp")
                        continue
                    kind = "index_value" if uq.get("type") == "index" else "quote"
                    und = UnderlyingQuote(
                        self.dataset_id,
                        self.provenance,
                        sid,
                        raw.underlying,
                        kind,
                        _f(uq.get("bid")),
                        _f(uq.get("ask")),
                        _f(uq.get("last")),
                        ts,
                        self.policy.published(ts, raw.retrieved_ts),
                        raw.retrieved_ts,
                        raw.trade_date,
                    )
                continue
            for o in _listify((doc.get("options") or {}).get("option")):
                try:
                    quotes.append(self._quote(o, raw, registry, oi_date))
                except (SchemaError, KeyError, TypeError, ValueError) as e:
                    issues.append(f"{o.get('symbol')}: {e}")
        if und is None:
            issues.append("no underlying quote in the response")
        return NormalizedSnapshot(sid, quotes, und, issues)

    def _quote(
        self, o: dict[str, Any], raw: RawSnapshot, registry: ContractRegistry, oi_date: date
    ) -> OptionQuote:
        root = o.get("root_symbol") or parse_occ(o["symbol"])[0]
        if root not in PRODUCTS:
            raise SchemaError(f"root {root} not in the product table")
        bts, ats = _ms(o.get("bid_date")), _ms(o.get("ask_date"))
        sides = [t for t in (bts, ats) if t]
        if not sides:
            raise SchemaError("no quote timestamp")
        size = _f(o.get("contract_size"))
        prod = PRODUCTS[root]
        deliverable = None
        if size is not None and prod.settlement.value == "physical" and size != 100.0:
            deliverable = f"{size:g} {prod.underlying}"
        g = o.get("greeks") or {}
        return build_quote(
            raw=raw,
            dataset_id=self.dataset_id,
            provenance=self.provenance,
            registry=registry,
            policy=self.policy,
            root=root,
            expiry=date.fromisoformat(o["expiration_date"]),
            right=Right("C" if o["option_type"] == "call" else "P"),
            strike=float(o["strike"]),
            vendor_symbol=o["symbol"],
            bid=_f(o.get("bid")),
            ask=_f(o.get("ask")),
            bid_size=_i(o.get("bidsize")),
            ask_size=_i(o.get("asksize")),
            last=_f(o.get("last")),
            volume=_i(o.get("volume")),
            open_interest=_i(o.get("open_interest")),
            oi_date=oi_date,
            vendor_iv=_f(g.get("mid_iv")),
            vendor_delta=_f(g.get("delta")),
            quote_ts=max(sides),
            bid_ts=bts,
            ask_ts=ats,
            deliverable=deliverable,
        )
