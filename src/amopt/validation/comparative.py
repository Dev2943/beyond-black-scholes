"""Matched European-American comparison panel (Phase 4 data support for the comparative goal).

The research question needs observed European (SPX/XSP) and American (SPY) prices that can be
compared like for like. SPY and SPX are NOT the same underlying: SPY is an ETF holding the
index's stocks, with an expense ratio, quarterly cash distributions and its own supply and
demand; it trades near SPX/10 but not at it. Pairs are therefore matched on *relative* terms
measured against each underlying's own forward, never on raw strikes:

* session: both quotes from the same near-close snapshot session;
* tenor: the same expiry date when listed, else the nearest within ``tenor_tol_days``;
* moneyness: k = ln(K/F) within ``k_tol``, where F is SPX's parity-implied forward (European
  put-call parity, :func:`amopt.data.carry.parity_forward`) and SPY's forward from spot,
  the rate curve and the dividends announced by the origin (point in time);
* the same right.

Each pair carries bucket labels (tenor, moneyness, liquidity), both underlyings' carry (rate,
SPX's implied yield, SPY's dividend-equivalent yield, their difference), and a MODEL-IMPLIED
early-exercise premium for the SPY contract: FD American minus FD European price at the
volatility implied by the matched SPX quote, with SPY's own dividends. That premium is a model
output, never an observation, and is labelled so (``eep_model``). ``observed_minus_european``
is the SPY mid minus that European model price (it mixes the premium with smile and basis
differences).

Provenance: a pair is built only from legs of the same provenance, and carries it; mixing
observed and synthetic legs raises. Synthetic counterfactuals are never labelled observed.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np

from amopt.data.calendar import TradingCalendar
from amopt.data.carry import ParityFit, RateCurve, dividend_yield_equivalent, parity_forward
from amopt.data.dividends import YEAR_SECONDS
from amopt.data.schema import Exercise, OptionQuote, UnderlyingQuote
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.iv import implied_vol

__all__ = [
    "LIQUIDITY",
    "MONEYNESS",
    "TENORS",
    "MatchConfig",
    "MatchedPair",
    "match_panel",
    "summarize",
]

TENORS = (
    (0, 7, "0-7d"),
    (8, 30, "8-30d"),
    (31, 90, "31-90d"),
    (91, 365, "91-365d"),
    (366, 100_000, ">365d"),
)
MONEYNESS = (
    (-math.inf, -0.10, "k<-0.10"),
    (-0.10, -0.03, "-0.10..-0.03"),
    (-0.03, 0.03, "-0.03..0.03"),
    (0.03, 0.10, "0.03..0.10"),
    (0.10, math.inf, "k>0.10"),
)
LIQUIDITY = ((0.0, 0.02, "tight"), (0.02, 0.10, "medium"), (0.10, math.inf, "wide"))


def _label(x: float, table: Sequence[tuple[float, float, str]]) -> str:
    for lo, hi, name in table:
        inside = (lo <= x <= hi) if table is TENORS else (lo <= x < hi)
        if inside:
            return name
    return "n/a"


@dataclass(frozen=True)
class MatchConfig:
    tenor_tol_days: int = 3
    k_tol: float = 0.01
    min_parity_strikes: int = 3
    fd_steps: int = 200


@dataclass(frozen=True)
class MatchedPair:
    session: date
    provenance: str
    tenor_bucket: str
    moneyness_bucket: str
    liquidity_bucket: str
    right: str
    american_id: str
    european_id: str
    american_mid: float
    european_mid: float
    american_rel_spread: float
    european_rel_spread: float
    T_american: float
    T_european: float
    k_american: float
    k_european: float
    rate: float
    european_implied_yield: float | None
    american_dividend_yield_eq: float
    carry_difference: float | None  # SPY dividend-equivalent yield minus SPX implied yield
    iv_european: float
    eep_model: float  # MODEL-IMPLIED early-exercise premium (FD American - FD European)
    observed_minus_european: float  # SPY mid - FD European at the matched SPX volatility
    basis_note: str = "SPY and SPX differ (ETF vs index); matched on ln(K/F) and tenor only"


def _years(cal: TradingCalendar, q: OptionQuote) -> float:
    close = cal.option_close_utc(q.expiry, q.root, expiring=True)
    return (close - q.quote_ts).total_seconds() / YEAR_SECONDS


def _rel(q: OptionQuote) -> float:
    if q.bid is None or q.ask is None:
        return math.inf
    m = 0.5 * (q.bid + q.ask)
    return (q.ask - q.bid) / m if m > 0 else math.inf


def match_panel(
    calendar: TradingCalendar,
    european: Sequence[OptionQuote],
    american: Sequence[OptionQuote],
    underlyings: Sequence[UnderlyingQuote],
    curves: Mapping[date, RateCurve],
    american_dividends: Callable[[OptionQuote], list[tuple[float, float]]],
    cfg: MatchConfig | None = None,
) -> list[MatchedPair]:
    """Pairs per session (see the module notes). ``american_dividends(q)`` returns the
    (t_years, amount) dividends visible at the quote's origin before its expiry (e.g. from
    :func:`amopt.data.dividends.pricing_dividends` on a PIT view)."""
    cfg = cfg or MatchConfig()
    provs = {q.provenance for q in (*european, *american)}
    if len(provs) > 1:
        raise ValueError(f"legs of different provenance cannot be matched: {sorted(provs)}")
    if any(q.exercise is not Exercise.EUROPEAN for q in european):
        raise ValueError("the European leg must be European-exercise")
    if any(q.exercise is not Exercise.AMERICAN for q in american):
        raise ValueError("the American leg must be American-exercise")
    usable = [q for q in (*european, *american) if q.mid is not None and q.mid > 0]
    und = {(u.trade_date, u.underlying): u for u in underlyings}
    fd = FDEngine(FDConfig(space_steps=cfg.fd_steps, time_steps=cfg.fd_steps))
    out: list[MatchedPair] = []
    for s in sorted({q.trade_date for q in usable}):
        curve = curves.get(s)
        if curve is None:
            continue
        eu = [q for q in usable if q.trade_date == s and q.exercise is Exercise.EUROPEAN]
        am = [q for q in usable if q.trade_date == s and q.exercise is Exercise.AMERICAN]
        fits: dict[date, tuple[ParityFit, float]] = {}
        for e in sorted({q.expiry for q in eu}):
            legs = [q for q in eu if q.expiry == e]
            calls = {q.strike: q for q in legs if q.right.value == "C"}
            puts = {q.strike: q for q in legs if q.right.value == "P"}
            ks = sorted(set(calls) & set(puts))
            if not ks:
                continue
            T = float(np.mean([_years(calendar, calls[k]) for k in ks]))
            level = und.get((s, legs[0].underlying))
            spot = level.mid if level is not None else None
            fit = parity_forward(
                Exercise.EUROPEAN,
                T,
                ks,
                [calls[k].mid or 0 for k in ks],
                [puts[k].mid or 0 for k in ks],
                [1.0 / max(_rel(calls[k]) + _rel(puts[k]), 1e-4) ** 2 for k in ks],
                spot,
                cfg.min_parity_strikes,
            )
            if fit.ok:
                fits[e] = (fit, T)
        spy = und.get((s, am[0].underlying)) if am else None
        if spy is None or spy.mid is None or not fits:
            continue
        S = spy.mid
        for a in am:
            Ta = _years(calendar, a)
            if Ta <= 0:
                continue
            cand = sorted(fits, key=lambda e: (abs((e - a.expiry).days), e))
            e = cand[0]
            if abs((e - a.expiry).days) > cfg.tenor_tol_days:
                continue
            fit, Te = fits[e]
            r = curve.rate(Ta)
            divs = american_dividends(a)
            pv = sum(d * math.exp(-r * t) for t, d in divs if 0 < t < Ta)
            Fa = (S - pv) * math.exp(r * Ta)
            ka = math.log(a.strike / Fa)
            legs = [q for q in eu if q.expiry == e and q.right is a.right]
            best = min(legs, key=lambda q: abs(math.log(q.strike / fit.forward) - ka))
            ke = math.log(best.strike / fit.forward)
            if abs(ke - ka) > cfg.k_tol:
                continue
            if best.mid is None or a.mid is None:
                continue
            iv = implied_vol(
                best.mid,
                fit.forward * fit.discount,
                best.strike,
                Te,
                fit.rate,
                0.0,
                is_call=best.right.value == "C",
            )
            if not iv.ok:
                continue
            sig = float(iv.iv)
            right = "call" if a.right.value == "C" else "put"
            st = MarketState(
                S, r, 0.0, sig, tuple(CashDividend(t, d) for t, d in divs if 0 < t < Ta)
            )
            pa = fd.price(VanillaContract.of(right, "american", a.strike, Ta), st)
            pe = fd.price(VanillaContract.of(right, "european", a.strike, Ta), st)
            if not (pa.ok and pe.ok):
                continue
            q_eq = dividend_yield_equivalent(S, Ta, r, divs)
            q_e = fit.implied_yield
            out.append(
                MatchedPair(
                    s,
                    a.provenance.value,
                    _label((a.expiry - s).days, TENORS),
                    _label(ka, MONEYNESS),
                    _label(_rel(a), LIQUIDITY),
                    a.right.value,
                    a.contract_id,
                    best.contract_id,
                    a.mid,
                    best.mid,
                    _rel(a),
                    _rel(best),
                    Ta,
                    Te,
                    ka,
                    ke,
                    r,
                    q_e,
                    q_eq,
                    None if q_e is None else q_eq - q_e,
                    sig,
                    pa.value - pe.value,
                    a.mid - pe.value,
                )
            )
    return out


def summarize(pairs: Sequence[MatchedPair]) -> list[dict[str, object]]:
    """Counts and medians per (provenance, tenor, moneyness, liquidity, right)."""
    groups: dict[tuple[str, ...], list[MatchedPair]] = defaultdict(list)
    for p in pairs:
        groups[
            (p.provenance, p.tenor_bucket, p.moneyness_bucket, p.liquidity_bucket, p.right)
        ].append(p)
    rows = []
    for k, ps in sorted(groups.items()):
        rows.append(
            {
                "provenance": k[0],
                "tenor": k[1],
                "moneyness": k[2],
                "liquidity": k[3],
                "right": k[4],
                "pairs": len(ps),
                "median_eep_model": float(np.median([p.eep_model for p in ps])),
                "median_observed_minus_european": float(
                    np.median([p.observed_minus_european for p in ps])
                ),
                "median_carry_difference": (
                    float(
                        np.median(
                            [p.carry_difference for p in ps if p.carry_difference is not None]
                        )
                    )
                    if any(p.carry_difference is not None for p in ps)
                    else None
                ),
            }
        )
    return rows
