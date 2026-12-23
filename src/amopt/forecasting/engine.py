"""Point-in-time market view, observation and consistent scenario repricing (Phase 7).

* :class:`History` exposes a market only up to its cutoff day: every accessor refuses a later
  day (``LookaheadError``) and records what it served. Methods receive a History, never the
  market, so the leakage checks (L1: delete the future, L2: perturb it) must leave their
  outputs bit-for-bit unchanged.
* :func:`dividend_schedule` is the ONE dividend assumption every method uses: amounts declared
  by the information day are used exactly; scheduled ex-dates not yet declared get the last
  declared amount and are flagged as forecasts (leakage control L4).
* :func:`observe` turns one day's quotes into implied volatilities that WE compute (European:
  Black-Scholes with the known carry; American: inversion of the dividend-aware repricing table)
  and a fitted surface per underlying (:mod:`amopt.forecasting.surface`). Vendor values are
  never used (L9).
* :func:`reprice` maps a method's scenarios (spot, implied volatility) to option prices with the
  same engines for every method: Black-Scholes for European contracts and the American
  tables (:mod:`amopt.forecasting.american_table`) for American ones. So methods differ only in
  the scenarios they generate.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from scipy.special import ndtr

from amopt.forecasting.american_table import AmericanTable, TableError, build_table
from amopt.forecasting.surface import Surface, fit_surface
from amopt.pricing.iv import implied_vol

__all__ = [
    "ContractSpec",
    "DayObs",
    "DividendInfo",
    "History",
    "LookaheadError",
    "MarketData",
    "TableCache",
    "bs_price",
    "dividend_schedule",
    "observe",
    "reprice",
]

F64 = NDArray[np.float64]


@dataclass(frozen=True)
class ContractSpec:
    cid: int
    underlying: str
    american: bool
    call: bool
    strike: float
    expiry: int  # day index of expiry
    listed: int  # first day quoted


@dataclass(frozen=True)
class DividendInfo:
    underlying: str
    ex_day: int
    amount: float
    declared: int  # the day the amount becomes public


@dataclass(frozen=True)
class QuoteBlock:
    cids: NDArray[np.int64]
    bid: F64
    ask: F64


class MarketData(Protocol):
    """What a forecasting run may know about a market (implemented by the synthetic markets
    in :mod:`amopt.validation.synthetic_market`; the real-data adapter comes with Phase 8)."""

    @property
    def n_days(self) -> int: ...

    @property
    def dt(self) -> float: ...

    @property
    def rate(self) -> float: ...

    @property
    def underlyings(self) -> tuple[str, ...]: ...

    @property
    def contracts(self) -> Sequence[ContractSpec]: ...

    def yield_of(self, u: str) -> float: ...

    def spot(self, u: str) -> F64: ...

    def quotes(self, day: int) -> QuoteBlock: ...

    def dividends(self, u: str) -> Sequence[DividendInfo]: ...

    def ex_calendar(self, u: str) -> Sequence[int]: ...

    def realized_variance(self, u: str) -> tuple[F64, str] | None: ...


def rate_at(data: Any, day: int) -> float:
    """The continuously compounded rate for valuations on ``day``: the market's
    ``rate_on(day)`` if it has one (real data: the zero curve known that day), else its constant
    ``rate`` (the synthetic markets). The only Phase 8 change to the Phase 7 interface."""
    f = getattr(data, "rate_on", None)
    return float(f(day)) if f is not None else float(data.rate)


class LookaheadError(RuntimeError):
    """A method asked for data after its cutoff."""


@dataclass
class History:
    data: MarketData
    cutoff: int
    reads: Counter[str] = field(default_factory=Counter)

    def _check(self, day: int, what: str) -> None:
        if day > self.cutoff:
            raise LookaheadError(f"{what} for day {day} after the cutoff {self.cutoff}")
        self.reads[what] += 1

    def spot(self, u: str) -> F64:
        self.reads["spot"] += 1
        return np.asarray(self.data.spot(u)[: self.cutoff + 1])

    def quotes(self, day: int) -> QuoteBlock:
        self._check(day, "quotes")
        return self.data.quotes(day)

    def dividends_known(self, u: str, as_of: int) -> list[DividendInfo]:
        self._check(as_of, "dividends")
        return [d for d in self.data.dividends(u) if d.declared <= as_of]

    def ex_calendar(self, u: str) -> Sequence[int]:
        return self.data.ex_calendar(u)  # the public schedule of ex-dates (not the amounts)

    def realized_variance(self, u: str) -> tuple[F64, str] | None:
        rv = self.data.realized_variance(u)
        if rv is None:
            return None
        self.reads["rv"] += 1
        return np.asarray(rv[0][: self.cutoff + 1]), rv[1]

    def contract(self, cid: int) -> ContractSpec:
        return self.data.contracts[cid]


def dividend_schedule(
    h: History, u: str, info_day: int, valuation_day: int, expiry: int
) -> tuple[tuple[float, float], ...]:
    """((ex-date - valuation) in years, amount) for ex-dates in (valuation, expiry): declared
    amounts as of ``info_day``; undeclared scheduled ex-dates at the last declared amount."""
    known = h.dividends_known(u, info_day)
    by_ex = {d.ex_day: d.amount for d in known}
    last = max(known, key=lambda d: d.declared).amount if known else 0.0
    out = []
    for ex in h.ex_calendar(u):
        if valuation_day < ex < expiry:
            out.append(((ex - valuation_day) * h.data.dt, float(by_ex.get(ex, last))))
    return tuple(out)


@dataclass
class TableCache:
    """American tables keyed by (contract, valuation day, dividend schedule)."""

    rate: float
    tables: dict[tuple[int, int, tuple[tuple[float, float], ...], float], AmericanTable] = field(
        default_factory=dict
    )
    built: int = 0
    failures: Counter[str] = field(default_factory=Counter)

    def get(
        self,
        c: ContractSpec,
        day: int,
        dt: float,
        q: float,
        schedule: tuple[tuple[float, float], ...],
        rate: float | None = None,
    ) -> AmericanTable | None:
        r = self.rate if rate is None else rate
        key = (c.cid, day, schedule, r)
        if key not in self.tables:
            T = (c.expiry - day) * dt
            try:
                self.tables[key] = build_table(c.strike, T, r, q, call=c.call, dividends=schedule)
                self.built += 1
            except (TableError, ValueError) as e:
                self.failures[type(e).__name__] += 1
                return None
        return self.tables[key]


def bs_price(S: F64, K: F64, T: F64, r: float, q: float, sig: F64, call: F64) -> F64:
    """Vectorised Black-Scholes (continuous yield); ``call`` is a boolean array."""
    S, K, T, sig, call = np.broadcast_arrays(S, K, np.maximum(T, 1e-10), sig, call)
    sq = sig * np.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * sig * sig) * T) / sq
    d2 = d1 - sq
    c = S * np.exp(-q * T) * ndtr(d1) - K * np.exp(-r * T) * ndtr(d2)
    p = c - S * np.exp(-q * T) + K * np.exp(-r * T)
    return np.asarray(np.where(call, c, p), dtype=np.float64)


@dataclass
class DayObs:
    day: int
    spot: dict[str, float]
    cids: NDArray[np.int64]
    bid: F64
    ask: F64
    mid: F64
    iv: F64  # our implied volatility (NaN where not identifiable)
    tau: F64
    surface: dict[str, Surface | None]
    failures: Counter[str]
    grids: dict[str, F64] = field(default_factory=dict)  # cached log-IV grids (methods)


def observe(h: History, day: int, tables: TableCache) -> DayObs:
    """Implied volatilities and surfaces of one day from its quotes (information at ``day``)."""
    qb = h.quotes(day)
    data = h.data
    spot = {u: float(h.spot(u)[day]) for u in data.underlyings}
    n = qb.cids.size
    mid = 0.5 * (qb.bid + qb.ask)
    iv = np.full(n, math.nan)
    tau = np.empty(n)
    fails: Counter[str] = Counter()
    for i, cid in enumerate(qb.cids):
        c = h.contract(int(cid))
        T = (c.expiry - day) * data.dt
        tau[i] = T
        if not (qb.bid[i] > 0 and T > 0):
            fails["no_two_sided_quote"] += 1
            continue
        S, q = spot[c.underlying], data.yield_of(c.underlying)
        if c.american:
            sched = dividend_schedule(h, c.underlying, day, day, c.expiry)
            tb = tables.get(c, day, data.dt, q, sched, table_rate(data, day))
            v = tb.implied_vol(float(mid[i]), S) if tb is not None else math.nan
        else:
            res = implied_vol(float(mid[i]), S, c.strike, T, rate_at(data, day), q, is_call=c.call)
            v = res.iv if res.ok else math.nan
        if math.isfinite(v):
            iv[i] = v
        else:
            fails["iv_not_identifiable"] += 1
    surf: dict[str, Surface | None] = {}
    for u in data.underlyings:
        sel = np.array([h.contract(int(c)).underlying == u for c in qb.cids]) & np.isfinite(iv)
        if sel.sum() < 6:
            surf[u] = None
            fails[f"{u}:no_surface"] += 1
            continue
        K = np.array([h.contract(int(c)).strike for c in qb.cids[sel]])
        m = np.log(K / spot[u]) / np.sqrt(tau[sel])
        surf[u] = fit_surface(spot[u], tau[sel], m, iv[sel])
        if surf[u] is None:  # fewer than two expiries with enough points (counted since the
            fails[f"{u}:no_surface_fit"] += 1  # Phase 7 run; it did not count these)
    return DayObs(day, spot, qb.cids, qb.bid, qb.ask, mid, iv, tau, surf, fails)


def table_rate(data: Any, day: int) -> float | None:
    """The rate to pass to TableCache.get: None (the cache's constant) unless the market
    has a day-dependent rate."""
    return rate_at(data, day) if hasattr(data, "rate_on") else None


def reprice(
    c: ContractSpec, day: int, S: F64, sig: F64, data: MarketData, table: AmericanTable | None
) -> tuple[F64, int]:
    """Scenario prices of contract ``c`` at ``day`` (spot draws S, volatility draws sig);
    returns (prices, number of points clamped by the American table)."""
    T = (c.expiry - day) * data.dt
    if c.american:
        if table is None:
            return np.full(S.shape, math.nan), S.size
        return table.value(S, sig)
    q = data.yield_of(c.underlying)
    return bs_price(
        S,
        np.full(S.shape, c.strike),
        np.full(S.shape, T),
        rate_at(data, day),
        q,
        sig,
        np.full(S.shape, c.call),
    ), 0
