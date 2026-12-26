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

import hashlib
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
    "rate_at",
    "reprice",
    "years",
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
    root: str = ""  # e.g. SPX, SPXW, XSP, SPY (real data); "" for the synthetic markets
    settlement: str = ""  # "AM" or "PM" settlement timing (real data); "" for synthetic
    key: str = ""  # the persistent contract identity (normalized contract_id) on real data


@dataclass(frozen=True)
class DividendInfo:
    underlying: str
    ex_day: int
    amount: float
    declared: int  # the day the amount becomes public


@dataclass(frozen=True)
class QuoteBlock:
    """One day's quotes. ``origin_ok``: the contract may be a forecast ORIGIN target that day
    (it passed the registered origin-eligibility rule); ``calib_ok``: the quote may enter
    that day's surface calibration. A quote with neither flag is kept for TARGET retrieval by
    contract identity only. None means every quote (the synthetic markets)."""

    cids: NDArray[np.int64]
    bid: F64
    ask: F64
    origin_ok: NDArray[np.bool_] | None = None
    calib_ok: NDArray[np.bool_] | None = None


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

    def scheduled_ex_dates(self, u: str, as_of: int) -> Sequence[int] | None:
        """Ex-dates of a PUBLISHED schedule known on ``as_of`` (None: the market publishes no
        schedule; ex-dates are then the declared ones plus forecasts from history)."""
        ...

    def realized_ex_dates(self, u: str) -> Sequence[int]:
        """Every realized ex-date: for ex-post reporting strata ONLY, never a forecast input."""
        ...

    def realized_variance(self, u: str) -> tuple[F64, str] | None: ...


def rate_at(data: Any, day: int, tau: float | None = None) -> float:
    """The continuously compounded zero rate OBSERVED on ``day`` for maturity ``tau`` (years):
    the market's ``rate_on(day, tau)`` if it has a curve (real data), else its constant
    ``rate`` (the synthetic markets). Call it only for days at or before the information
    cutoff; scenario repricing receives its rate explicitly (see :func:`reprice`)."""
    f = getattr(data, "rate_on", None)
    return float(f(day, tau)) if f is not None else float(data.rate)


def years(
    data: Any,
    from_day: int,
    to_day: int | None = None,
    contract: Any = None,
    *,
    as_of: int | None = None,
) -> float:
    """Time in years from the observation of ``from_day`` to ``to_day`` or to ``contract``'s
    expiry: the market's own convention if it has one (real data: Actual/365 calendar time,
    observation at the close, expiry at its AM or PM settlement time), else trading days x dt
    (the synthetic markets). ``as_of``: the day whose knowledge fixes the settlement time
    (real data; default ``from_day``): a forecast made at t of day t + H passes t."""
    f = getattr(data, "years", None)
    if f is not None:
        if as_of is None:
            return float(f(from_day, to_day, contract))
        return float(f(from_day, to_day, contract, as_of=as_of))
    end = contract.expiry if contract is not None else to_day
    assert end is not None
    return (end - from_day) * float(data.dt)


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

    def rate(self, day: int, tau: float | None = None) -> float:
        self._check(day, "rate")
        return rate_at(self.data, day, tau)

    def expected_ex_dates(self, u: str, as_of: int, until: int) -> list[int]:
        """Ex-dates in (as_of, until] that a forecaster can know or estimate on ``as_of``:
        declared ones; a published schedule if the market has one; otherwise forecasts from
        the history of KNOWN ex-dates (the median spacing of the last five, projected from
        the latest known ex-date). Realized future ex-dates are never read."""
        self._check(as_of, "dividends")
        known = self.dividends_known(u, as_of)
        out = {d.ex_day for d in known if as_of < d.ex_day <= until}
        sched = self.data.scheduled_ex_dates(u, as_of)
        if sched is not None:
            out |= {e for e in sched if as_of < e <= until}
            return sorted(out)
        exs = sorted({d.ex_day for d in known})
        if len(exs) >= 2:
            gap = int(np.median(np.diff(exs[-5:])))
            if gap > 0:
                e = exs[-1] + gap
                while e <= until:
                    if e > as_of and not any(abs(e - x) < gap // 2 for x in out):
                        out.add(e)
                    e += gap
        return sorted(out)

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
    for ex in h.expected_ex_dates(u, info_day, expiry - 1):
        if valuation_day < ex < expiry:
            out.append((years(h.data, valuation_day, ex), float(by_ex.get(ex, last))))
    return tuple(out)


@dataclass
class TableCache:
    """American tables keyed by (contract, valuation day, dividend schedule, rate, tau).

    A table is a deterministic function of its key, so what the cache keeps changes cost,
    never a value. By default it keeps every table (the synthetic studies). For the real
    panel (Phase 10A memory hotfix) two options bound memory:

    * ``max_tables``: keep at most that many tables, least recently used first out. An
      origin's target tables are built once and shared by every method, so a capacity
      above one origin's American targets loses nothing.
    * ``memo_observations``: an observation needs a table only to invert ONE implied
      volatility. With this set, ``observe`` keeps the inverted value (or the failure), keyed
      by a digest of every input (table key, mid and spot), and drops the table: 24 bytes
      per American quote instead of about 15 KiB. An identical re-observation (the leakage
      checks re-observe the days before each origin) gets the identical value; any differing
      input, which is what a leak would look like, is a different key and is recomputed.
    """

    rate: float
    tables: dict[tuple[int, int, tuple[tuple[float, float], ...], float], AmericanTable] = field(
        default_factory=dict
    )
    built: int = 0
    failures: Counter[str] = field(default_factory=Counter)
    max_tables: int | None = None
    memo_observations: bool = False
    iv_memo: dict[bytes, float | str] = field(default_factory=dict)
    memo_hits: int = 0

    def get(
        self,
        c: ContractSpec,
        day: int,
        dt: float,
        q: float,
        schedule: tuple[tuple[float, float], ...],
        rate: float | None = None,
        tau: float | None = None,
    ) -> AmericanTable | None:
        """The table of ``c`` valued on ``day`` with time to expiry ``tau`` (default: trading
        days x dt), dividends ``schedule`` and the GIVEN rate (for scenarios: the rate frozen
        at the forecast origin)."""
        r = self.rate if rate is None else rate
        T = (c.expiry - day) * dt if tau is None else tau
        key = (c.cid, day, schedule, r)
        tb = self.tables.get(key)
        if tb is None:
            try:
                tb = build_table(c.strike, T, r, q, call=c.call, dividends=schedule)
                self.built += 1
            except (TableError, ValueError) as e:
                self.failures[type(e).__name__] += 1
                return None
            self.tables[key] = tb
            if self.max_tables is not None and len(self.tables) > self.max_tables:
                del self.tables[next(iter(self.tables))]  # the least recently used
        elif self.max_tables is not None:  # mark as most recently used
            del self.tables[key]
            self.tables[key] = tb
        return tb

    def observed_iv(
        self,
        c: ContractSpec,
        day: int,
        dt: float,
        q: float,
        schedule: tuple[tuple[float, float], ...],
        rate: float,
        tau: float,
        mid: float,
        spot: float,
    ) -> float:
        """The implied volatility of an American quote, exactly as
        ``get(...).implied_vol(mid, spot)`` (NaN when the table fails): memoized without the
        table when ``memo_observations`` is set."""
        if not self.memo_observations:
            tb = self.get(c, day, dt, q, schedule, rate, tau)
            return tb.implied_vol(mid, spot) if tb is not None else math.nan
        key = hashlib.blake2b(
            repr((c.cid, c.strike, c.call, day, schedule, rate, tau, q, mid, spot)).encode(),
            digest_size=16,
        ).digest()
        hit = self.iv_memo.get(key)
        if hit is not None:
            self.memo_hits += 1
            if isinstance(hit, str):  # a failed build: counted again, as a rebuild would be
                self.failures[hit] += 1
                return math.nan
            return hit
        T = (c.expiry - day) * dt if tau is None else tau
        try:
            tb = build_table(c.strike, T, rate, q, call=c.call, dividends=schedule)
            self.built += 1
        except (TableError, ValueError) as e:
            self.failures[type(e).__name__] += 1
            self.iv_memo[key] = type(e).__name__
            return math.nan
        v = tb.implied_vol(mid, spot)
        self.iv_memo[key] = float(v)
        return float(v)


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
    origin_mask: NDArray[np.bool_] | None = None
    calib_mask: NDArray[np.bool_] | None = None

    def origin_ok(self, i: int) -> bool:
        return self.origin_mask is None or bool(self.origin_mask[i])

    def calib_ok(self, i: int) -> bool:
        return self.calib_mask is None or bool(self.calib_mask[i])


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
        T = years(data, day, contract=c)
        tau[i] = T
        if not (qb.bid[i] > 0 and T > 0):
            fails["no_two_sided_quote"] += 1
            continue
        S, q = spot[c.underlying], data.yield_of(c.underlying)
        if c.american:
            sched = dividend_schedule(h, c.underlying, day, day, c.expiry)
            r_d = h.rate(day, T)  # the day's own curve: information at ``day``
            v = tables.observed_iv(c, day, data.dt, q, sched, r_d, T, float(mid[i]), S)
        else:
            res = implied_vol(float(mid[i]), S, c.strike, T, h.rate(day, T), q, is_call=c.call)
            v = res.iv if res.ok else math.nan
        if math.isfinite(v):
            iv[i] = v
        else:
            fails["iv_not_identifiable"] += 1
    surf: dict[str, Surface | None] = {}
    cal = np.ones(n, bool) if qb.calib_ok is None else np.asarray(qb.calib_ok, bool)
    for u in data.underlyings:
        sel = np.array([h.contract(int(c)).underlying == u for c in qb.cids], bool)
        sel = sel & np.isfinite(iv) & cal if n else np.zeros(0, bool)
        if sel.sum() < 6:
            surf[u] = None
            fails[f"{u}:no_surface"] += 1
            continue
        K = np.array([h.contract(int(c)).strike for c in qb.cids[sel]])
        m = np.log(K / spot[u]) / np.sqrt(tau[sel])
        surf[u] = fit_surface(spot[u], tau[sel], m, iv[sel])
        if surf[u] is None:  # fewer than two expiries with enough points (counted since the
            fails[f"{u}:no_surface_fit"] += 1  # Phase 7 run; it did not count these)
    return DayObs(day, spot, qb.cids, qb.bid, qb.ask, mid, iv, tau, surf, fails,
                  origin_mask=qb.origin_ok, calib_mask=qb.calib_ok)  # fmt: skip


def reprice(
    c: ContractSpec,
    S: F64,
    sig: F64,
    *,
    tau: float,
    rate: float,
    q: float,
    table: AmericanTable | None,
) -> tuple[F64, int]:
    """Scenario prices of contract ``c`` (spot draws S, volatility draws sig) with time to
    expiry ``tau`` at the target date, and the scenario's ``rate`` and yield ``q``: all
    EXPLICIT forecast inputs (the caller freezes the rate at the origin); nothing is read from
    the market. American contracts use ``table``, which was built with the same rate. Returns
    (prices, number of points clamped by the American table)."""
    if c.american:
        if table is None:
            return np.full(S.shape, math.nan), S.size
        return table.value(S, sig)
    return bs_price(
        S,
        np.full(S.shape, c.strike),
        np.full(S.shape, tau),
        rate,
        q,
        sig,
        np.full(S.shape, c.call),
    ), 0
