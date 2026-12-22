"""Synthetic SPY-like (American) and SPX-like (European) chains in the Phase 4 schema.

FOR TESTS AND DEMONSTRATIONS ONLY. Every row is ``provenance = synthetic`` in the dataset
``synthetic_chains``; the Parquet store refuses to put them in any other dataset. Nothing
generated here is evidence about markets.

The generator exercises every part of the pipeline on realistic shapes: an American ETF chain
with discrete quarterly dividends (priced by the FD engine), a European cash-settled index
chain with a continuous yield (closed form), a real exchange calendar, a published-in-advance
dividend schedule with amounts declared later, a rate curve, bid/ask spreads and quote times a
few seconds before the snapshot.

Deliberate simplifications, so nobody mistakes the output for a market model: the index level
is exactly ``spx_ratio`` times the ETF price (real SPY is not SPX/10: fees, dividend timing and
tracking differ); the volatility smile is a fixed quadratic in log-moneyness; the market prices
dividends with their realised amounts; spreads are a fixed fraction of the price.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from amopt.core.seeds import generator
from amopt.data.adapters.protocol import RawSnapshot, build_quote, snapshot_id
from amopt.data.calendar import TradingCalendar
from amopt.data.carry import bey_to_cc
from amopt.data.contracts import ContractRegistry
from amopt.data.dividends import YEAR_SECONDS
from amopt.data.schema import (
    AvailabilityPolicy,
    DividendRow,
    OptionQuote,
    Provenance,
    RateRow,
    Right,
    UnderlyingQuote,
)
from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine

__all__ = ["SyntheticChainConfig", "SyntheticChains", "generate"]

DATASET = "synthetic_chains"
PROV = Provenance.SYNTHETIC


@dataclass(frozen=True)
class SyntheticChainConfig:
    start: date = date(2026, 3, 2)
    n_sessions: int = 4
    spy0: float = 600.0
    spx_ratio: float = 10.0
    drift: float = 0.05
    path_vol: float = 0.16
    rate_bey_pct: float = 4.0
    spx_yield: float = 0.013
    spy_dividend: float = 1.9
    expiry_days: tuple[int, ...] = (14, 45, 120)
    moneyness: tuple[float, ...] = (0.9, 0.95, 1.0, 1.05, 1.1)
    half_spread_rel: float = 0.02
    min_half_spread: float = 0.01
    seed: int = 20260302
    fd_steps: int = 200


@dataclass
class SyntheticChains:
    quotes: list[OptionQuote]
    underlyings: list[UnderlyingQuote]
    dividends: list[DividendRow]
    rates: list[RateRow]
    sessions: list[date]
    registry: ContractRegistry
    truth: dict[str, float] = field(default_factory=dict)  # contract/snapshot -> sigma used


def smile(k: float, T: float) -> float:
    """The synthetic world's implied volatility at log-moneyness k = ln(K/F) and maturity T."""
    return max(0.05, 0.17 - 0.25 * k + 0.5 * k * k + 0.01 * math.sqrt(T))


def _third_friday(y: int, m: int) -> date:
    d = date(y, m, 15)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def _expiry(cal: TradingCalendar, d: date, days: int) -> date:
    e = d + timedelta(days=days)
    e += timedelta(days=(4 - e.weekday()) % 7)  # next Friday
    while not cal.is_session(e):
        e -= timedelta(days=1)
    return e


def generate(
    cfg: SyntheticChainConfig | None = None, calendar: TradingCalendar | None = None
) -> SyntheticChains:
    cfg = cfg or SyntheticChainConfig()
    cal = calendar or TradingCalendar()
    rng = generator(cfg.seed, "synthetic_chains")
    first = cfg.start if cal.is_session(cfg.start) else cal.next_session(cfg.start)
    sessions = [first]
    while len(sessions) < cfg.n_sessions:
        sessions.append(cal.next_session(sessions[-1]))
    r = bey_to_cc(cfg.rate_bey_pct)
    reg = ContractRegistry()
    policy = AvailabilityPolicy("forward")
    fd = FDEngine(FDConfig(space_steps=cfg.fd_steps, time_steps=cfg.fd_steps))

    # dividends: schedule for the year published on its first session, amounts declared 20
    # calendar days before each ex-date
    years = sorted({s.year for s in sessions} | {sessions[-1].year + 1})
    divs: list[DividendRow] = []
    for y in years:
        sched_pub = cal.open_utc(cal.next_session(date(y, 1, 1)))
        for month in (3, 6, 9, 12):
            ex = _third_friday(y, month)
            while not cal.is_session(ex):
                ex -= timedelta(days=1)
            decl = cal.open_utc(cal.previous_session(ex - timedelta(days=19)))
            divs.append(
                DividendRow(
                    DATASET,
                    PROV,
                    f"SPY-{ex.isoformat()}",
                    "SPY",
                    "regular",
                    "declared",
                    cfg.spy_dividend,
                    "USD",
                    ex,
                    ex,
                    None,
                    sched_pub,
                    decl,
                    "synthetic schedule",
                )
            )
    ex_opens = [(cal.open_utc(d.ex_date), float(d.amount or 0.0)) for d in divs]

    quotes: list[OptionQuote] = []
    unds: list[UnderlyingQuote] = []
    rates: list[RateRow] = []
    truth: dict[str, float] = {}
    S = cfg.spy0
    dt = 1.0 / 252.0
    strikes: dict[tuple[str, date, float], float] = {}
    for i, s in enumerate(sessions):
        if i > 0:
            z = float(rng.standard_normal())
            S *= math.exp(
                (cfg.drift - 0.5 * cfg.path_vol**2) * dt + cfg.path_vol * math.sqrt(dt) * z
            )
            S -= sum(a for t, a in ex_opens if t.date() == s)
        snap = cal.snapshot_utc(s)
        retrieved = snap + timedelta(seconds=3)
        for tenor, label in ((1 / 12, "1 Mo"), (3 / 12, "3 Mo"), (6 / 12, "6 Mo"), (1.0, "1 Yr")):
            rates.append(
                RateRow(
                    DATASET,
                    PROV,
                    f"synthetic_flat:{s.isoformat()}",
                    s,
                    tenor,
                    cfg.rate_bey_pct,
                    f"synthetic_bey_pct:{label}",
                    r,
                    cal.open_utc(cal.next_session(s)),
                    "synthetic flat curve",
                )
            )
        for und, root, level in (("SPY", "SPY", S), ("SPX", "SPXW", S * cfg.spx_ratio)):
            raw = RawSnapshot("synthetic", und, snap, retrieved, (), s)
            sid = snapshot_id("synthetic", DATASET, und, s, "1545")
            uts = snap - timedelta(seconds=1)
            if und == "SPY":
                ub, ua, ul, kind = round(level - 0.01, 2), round(level + 0.01, 2), None, "quote"
            else:
                ub, ua, ul, kind = None, None, round(level, 2), "index_value"
            unds.append(
                UnderlyingQuote(
                    DATASET, PROV, sid, und, kind, ub, ua, ul, uts, retrieved, retrieved, s
                )
            )
            for days in cfg.expiry_days:
                # listed contracts persist: expiries and strikes are fixed on the first session
                e = _expiry(cal, sessions[0], days)
                if e < s:
                    continue
                close = cal.option_close_utc(e, root, expiring=True)
                for right in (Right.CALL, Right.PUT):
                    for m in cfg.moneyness:
                        qts = snap - timedelta(seconds=float(rng.uniform(0, 30)))
                        key = (und, e, m)
                        priced = _price(
                            und, level, m, right, qts, close, r, cfg, ex_opens, fd, strikes.get(key)
                        )
                        if priced is None:
                            continue
                        K, mid, sig = priced
                        strikes.setdefault(key, K)
                        hw = max(cfg.min_half_spread, cfg.half_spread_rel * mid)
                        q = build_quote(
                            raw=raw,
                            dataset_id=DATASET,
                            provenance=PROV,
                            registry=reg,
                            policy=policy,
                            root=root,
                            expiry=e,
                            right=right,
                            strike=K,
                            vendor_symbol=None,
                            bid=max(0.0, round(mid - hw, 2)),
                            ask=round(mid + hw, 2),
                            bid_size=int(rng.integers(1, 500)),
                            ask_size=int(rng.integers(1, 500)),
                            last=None,
                            volume=int(rng.integers(0, 5000)),
                            open_interest=int(rng.integers(100, 50000)),
                            oi_date=cal.previous_session(s),
                            vendor_iv=None,
                            vendor_delta=None,
                            quote_ts=qts,
                        )
                        quotes.append(q)
                        truth[f"{q.snapshot_id}|{q.contract_id}"] = sig
    return SyntheticChains(quotes, unds, divs, rates, sessions, reg, truth)


def _price(
    und: str,
    level: float,
    m: float,
    right: Right,
    qts: datetime,
    close: datetime,
    r: float,
    cfg: SyntheticChainConfig,
    ex_opens: list[tuple[datetime, float]],
    fd: FDEngine,
    strike: float | None = None,
) -> tuple[float, float, float] | None:
    """(strike, model mid, sigma) of one synthetic contract."""
    T = (close - qts).total_seconds() / YEAR_SECONDS
    is_call = right is Right.CALL
    if und == "SPY":
        live = [
            ((t - qts).total_seconds() / YEAR_SECONDS, a) for t, a in ex_opens if qts < t <= close
        ]
        pv = sum(a * math.exp(-r * t) for t, a in live)
        F = (level - pv) * math.exp(r * T)
        K = strike if strike is not None else float(round(F * m))
        sig = smile(math.log(K / F), T)
        state = MarketState(level, r, 0.0, sig, tuple(CashDividend(t, a) for t, a in live))
        res = fd.price(VanillaContract.of("call" if is_call else "put", "american", K, T), state)
        return (K, res.value, sig) if res.ok else None
    F = level * math.exp((r - cfg.spx_yield) * T)
    K = strike if strike is not None else float(round(F * m / 5) * 5)
    sig = smile(math.log(K / F), T)
    p = bsm_price(level, K, T, r, cfg.spx_yield, sig, is_call=is_call)
    return K, float(p.price), sig
