"""SYNTHETIC real-world (P) option markets for the Phase 7 forecasting experiments.

Nothing here is market data. Two data-generating processes (DGPs) with DIFFERENT smile
dynamics, so that no surface rule is favoured by construction of a single world:

* ``sv`` (DGP A): Heston under P (kappa 4, theta 0.03, xi 0.5, rho -0.7, drift 7%) for the
  variance and the index; quotes are priced at the implied volatilities of a Heston-Q model
  (kappa 2.5, theta 0.04: a variance risk premium) given the current variance, i.e. a smile
  that moves with the spot (scale invariance: sticky-moneyness by construction);
* ``sticky_strike`` (DGP B): a log-AR(1) ATM-volatility factor (persistence 0.985) negatively
  correlated (-0.7) with returns, realized volatility 85% of implied, rare jumps (-5% with a
  volatility spike); the smile is fixed in STRIKE space relative to a reference spot reset
  every 21 trading days (sticky-strike between resets).

Both have an INDEX with European options and a continuous yield of 1.5%, and an ETF with
American options and quarterly CASH dividends whose amounts are announced 21 trading days
before each ex-date (with a small surprise, sd 3%) on a public quarterly schedule. The ETF
moves with the index (plus small tracking noise) and drops by the dividend on each ex-date.
Quotes are the model mid +/- a half-spread rounded to the tick; bids below one tick are 0.
American mids are priced by the dividend-aware repricing tables (the same function the
forecasts use), at the information the market has on that day (declared amounts; the last
declared amount for undeclared scheduled ex-dates). Each day also has 78 simulated intraday
returns, so a genuine realized variance exists (provenance "intraday"; HAR-RV may use it).

The last ``holdout`` days are generated and SEALED: the evaluation never forms an origin or a
target there (Phase 2V holdout rule).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import RegularGridInterpolator

from amopt.forecasting.engine import (
    ContractSpec,
    DividendInfo,
    History,
    QuoteBlock,
    TableCache,
    bs_price,
    dividend_schedule,
)
from amopt.models.dynamics import Heston
from amopt.pricing.fourier import cos_price
from amopt.pricing.iv import implied_vol

__all__ = ["DGPS", "SyntheticMarket", "generate"]

F64 = NDArray[np.float64]
DGPS = ("sv", "sticky_strike")
DT = 1.0 / 252
SUBSTEPS = 78


@dataclass
class SyntheticMarket:
    name: str
    n_days: int
    dt: float
    rate: float
    underlyings: tuple[str, ...]
    contracts: list[ContractSpec]
    holdout_start: int
    _spot: dict[str, F64]
    _q: dict[str, float]
    _quotes: list[QuoteBlock]
    _divs: dict[str, list[DividendInfo]]
    _excal: dict[str, list[int]]
    _rv: dict[str, F64]
    true_iv: list[F64] = field(default_factory=list)  # per day, aligned with quotes (diagnostic)
    params: dict[str, Any] = field(default_factory=dict)

    # --- MarketData protocol
    def yield_of(self, u: str) -> float:
        return self._q[u]

    def spot(self, u: str) -> F64:
        return self._spot[u]

    def quotes(self, day: int) -> QuoteBlock:
        return self._quotes[day]

    def dividends(self, u: str) -> Sequence[DividendInfo]:
        return self._divs.get(u, [])

    def ex_calendar(self, u: str) -> Sequence[int]:
        return self._excal.get(u, [])

    def scheduled_ex_dates(self, u: str, as_of: int) -> Sequence[int] | None:
        """The quarterly ex-dividend SCHEDULE is public from day 0 by construction of the
        synthetic markets (a documented design assumption, not an observation); amounts become
        known only when declared."""
        return self._excal.get(u, [])

    def realized_ex_dates(self, u: str) -> Sequence[int]:
        return self._excal.get(u, [])

    def realized_variance(self, u: str) -> tuple[F64, str] | None:
        return (self._rv[u], "intraday") if u in self._rv else None

    # --- leakage-control variants (L1 / L2)
    def truncated(self, t: int) -> SyntheticMarket:
        """Everything after day t removed (L1)."""
        return replace(
            self,
            n_days=t + 1,
            _spot={u: s[: t + 1].copy() for u, s in self._spot.items()},
            _quotes=self._quotes[: t + 1],
            _divs={u: [d for d in ds if d.declared <= t] for u, ds in self._divs.items()},
            _rv={u: r[: t + 1].copy() for u, r in self._rv.items()},
            true_iv=self.true_iv[: t + 1],
        )

    def perturbed(self, t: int, seed: int) -> SyntheticMarket:
        """Every value after day t perturbed (L2); dividends declared after t changed."""
        rng = np.random.default_rng(seed)
        sp = {}
        for u, s in self._spot.items():
            x = s.copy()
            x[t + 1 :] *= np.exp(rng.normal(0, 0.05, x.size - t - 1))
            sp[u] = x
        qs = list(self._quotes[: t + 1])
        for qb in self._quotes[t + 1 :]:
            f = np.exp(rng.normal(0, 0.2, qb.bid.size))
            qs.append(QuoteBlock(qb.cids, qb.bid * f, qb.ask * f))
        dv = {
            u: [d if d.declared <= t else replace(d, amount=d.amount * 3.0) for d in ds]
            for u, ds in self._divs.items()
        }
        rv = {u: np.concatenate([r[: t + 1], r[t + 1 :] * 4.0]) for u, r in self._rv.items()}
        return replace(self, _spot=sp, _quotes=qs, _divs=dv, _rv=rv)


def _heston_iv_table(q: Heston, r: float, y: float) -> RegularGridInterpolator:
    v_nodes = np.exp(np.linspace(math.log(0.003), math.log(0.3), 22))
    t_days = np.array([1, 2, 3, 5, 7, 10, 15, 21, 30, 42, 50, 63, 70])
    z_nodes = np.linspace(-3.0, 3.0, 25)
    out = np.empty((v_nodes.size, t_days.size, z_nodes.size))
    for i, v in enumerate(v_nodes):
        m = Heston(float(v), q.kappa, q.theta, q.xi, q.rho)
        for j, td in enumerate(t_days):
            T = td * DT
            for k, z in enumerate(z_nodes):
                K = 100.0 * math.exp(z * math.sqrt(T))
                call = K >= 100.0

                def cf(
                    u: NDArray[np.complex128], t: float, m: Heston = m
                ) -> NDArray[np.complex128]:
                    return m.cf(u, t, r, y)

                p = cos_price(cf, 100.0, K, T, r, y, is_call=call, tol=1e-6)
                iv = implied_vol(p.value, 100.0, K, T, r, y, is_call=call) if p.ok else None
                out[i, j, k] = iv.iv if iv is not None and iv.ok else math.nan
    # fill the rare unidentifiable far-wing points from their neighbour in z
    for i in range(v_nodes.size):
        for j in range(t_days.size):
            row = out[i, j]
            good = np.isfinite(row)
            out[i, j] = np.interp(z_nodes, z_nodes[good], row[good])
    return RegularGridInterpolator(
        (np.log(v_nodes), t_days * DT, z_nodes), out, bounds_error=False, fill_value=None
    )


def _quote(mid: F64, tick: float) -> tuple[F64, F64]:
    half = np.maximum(tick, 0.02 * mid)
    bid = np.floor((mid - half) / tick + 1e-9) * tick
    ask = np.ceil((mid + half) / tick - 1e-9) * tick
    bid = np.where(bid < tick, 0.0, bid)
    return np.round(bid, 4), np.round(np.maximum(ask, tick), 4)


def generate(
    dgp: str,
    n_days: int = 1250,
    holdout: int = 250,
    seed: int = 7,
    idx_strikes: int = 9,
    etf_strikes: int = 5,
    tables: TableCache | None = None,
    progress: bool = False,
    include_etf: bool = True,
    quote_upto: int | None = None,
) -> tuple[SyntheticMarket, TableCache]:
    if dgp not in DGPS:
        raise ValueError(f"unknown DGP {dgp!r}")
    rng = np.random.default_rng([seed, DGPS.index(dgp)])
    r, q_idx = 0.03, 0.015
    tables = tables or TableCache(r)
    n_sub = n_days * SUBSTEPS
    h = DT / SUBSTEPS
    z_r = rng.standard_normal(n_sub)
    lnS = np.empty(n_days)
    rv = np.empty(n_days)
    lnS[0] = math.log(4000.0)
    rv[0] = 0.0
    state = np.empty(n_days)  # variance (sv) or log ATM vol (sticky_strike)
    params: dict[str, Any] = {"dgp": dgp, "seed": seed, "rate": r, "index_yield": q_idx}
    if dgp == "sv":
        kp, thp, xi, rho, mu = 4.0, 0.03, 0.5, -0.7, 0.07
        qm = Heston(0.03, 2.5, 0.04, xi, rho)
        params |= {"P": [kp, thp, xi, rho, mu], "Q": [2.5, 0.04, xi, rho]}
        ivt = _heston_iv_table(qm, r, q_idx)
        z_v = rho * z_r + math.sqrt(1 - rho * rho) * rng.standard_normal(n_sub)
        v, x = 0.03, lnS[0]
        state[0] = v
        for d in range(1, n_days):
            s2 = 0.0
            for k in range((d - 1) * SUBSTEPS, d * SUBSTEPS):
                vp = max(v, 0.0)
                dx = (mu - q_idx - 0.5 * vp) * h + math.sqrt(vp * h) * z_r[k]
                v = v + kp * (thp - vp) * h + xi * math.sqrt(vp * h) * z_v[k]
                x += dx
                s2 += dx * dx
            lnS[d], rv[d], state[d] = x, s2, max(v, 1e-5)
    else:
        abar, phi, sa, rho, mu = math.log(0.18), 0.985, 0.06, -0.7, 0.07
        params |= {
            "abar": abar,
            "phi": phi,
            "sa": sa,
            "rho": rho,
            "mu": mu,
            "jump_prob": 0.003,
            "jump": -0.05,
            "vol_spike": 0.25,
        }
        a = abar
        state[0] = a
        x = lnS[0]
        for d in range(1, n_days):
            sig = 0.85 * math.exp(a)
            w = z_r[(d - 1) * SUBSTEPS : d * SUBSTEPS] * math.sqrt(1 / SUBSTEPS)
            zd = float(w.sum())  # the day's standard-normal return shock
            jump = rng.uniform() < 0.003
            inc = (mu - q_idx - 0.5 * sig * sig) * h + sig * math.sqrt(DT) * w
            if jump:
                inc[SUBSTEPS // 2] += -0.05
            x += float(inc.sum())
            lnS[d], rv[d] = x, float(np.sum(inc * inc))
            ea = rho * zd + math.sqrt(1 - rho * rho) * rng.standard_normal()
            a = abar + phi * (a - abar) + sa * ea + (0.25 if jump else 0.0)
            state[d] = a
    S_idx = np.exp(lnS)
    # ETF: index returns plus tracking noise, minus cash dividends on ex-dates
    ex_days = list(range(30, n_days, 63))
    amounts, amt = [], 0.10
    for _ in ex_days:
        amt *= math.exp(rng.normal(0, 0.03))
        amounts.append(round(amt, 4))
    divs = [
        DividendInfo("ETF", e, a, max(e - 21, 0)) for e, a in zip(ex_days, amounts, strict=True)
    ]
    d_on = dict(zip(ex_days, amounts, strict=True))
    S_etf = np.empty(n_days)
    S_etf[0] = 40.0
    for d in range(1, n_days):
        S_etf[d] = S_etf[d - 1] * math.exp(lnS[d] - lnS[d - 1] + rng.normal(0, 0.0005)) - d_on.get(
            d, 0.0
        )
    spot = {"IDX": S_idx, "ETF": S_etf}
    # contracts: monthly expiries; IDX listed 63 days ahead (3 live), ETF 42 days ahead (2 live)
    contracts: list[ContractSpec] = []
    for e in range(15, n_days + 63, 21):
        for u, lead, nk, step, zr in (
            ("IDX", 63, idx_strikes, 5.0, (-1.8, 1.4)),
            ("ETF", 42, etf_strikes, 0.5, (-1.5, 1.2)),
        ):
            listed = max(e - lead, 0)
            if listed >= n_days or (u == "ETF" and not include_etf):
                continue
            S0 = spot[u][listed]
            Tl = (e - listed) * DT
            Ks = sorted(
                {
                    round(S0 * math.exp(z * 0.18 * math.sqrt(Tl)) / step) * step
                    for z in np.linspace(*zr, nk)
                }
            )
            for K in Ks:
                for call in (False, True):
                    contracts.append(
                        ContractSpec(len(contracts), u, u == "ETF", call, float(K), e, listed)
                    )
    q_of = {"IDX": q_idx, "ETF": 0.0}
    unds = ("IDX", "ETF") if include_etf else ("IDX",)
    mk = SyntheticMarket(
        dgp,
        n_days,
        DT,
        r,
        unds,
        contracts,
        n_days - holdout,
        spot,
        q_of,
        [],
        {"ETF": divs},
        {"ETF": ex_days},
        {"IDX": rv, "ETF": rv.copy()},
        [],
        params,
    )
    anchor = {u: spot[u][0] for u in spot}
    # ``quote_upto`` (diagnostics only): the SAME market (same draws) quoted up to that day;
    # use ``.truncated(quote_upto)`` on the result
    for d in range(n_days if quote_upto is None else quote_upto + 1):
        if dgp == "sticky_strike" and d % 21 == 0:
            anchor = {u: spot[u][d] for u in spot}
        live = [c for c in contracts if c.listed <= d < c.expiry]
        cids = np.array([c.cid for c in live], dtype=np.int64)
        K = np.array([c.strike for c in live])
        T = np.array([(c.expiry - d) * DT for c in live])
        und = np.array([c.underlying for c in live])
        S = np.array([spot[u][d] for u in und])
        if dgp == "sv":
            z = np.log(K / S) / np.sqrt(T)
            iv = ivt(np.column_stack([np.full(T.size, math.log(state[d])), T, z]))
        else:
            Sref = np.array([anchor[u] for u in und])
            zr_ = np.log(K / Sref) / np.sqrt(T)
            iv = (
                math.exp(state[d])
                * (1 + 0.08 * (1 - np.exp(-T / 0.15)))
                * np.maximum(0.5, 1 - 0.18 * zr_ + 0.06 * zr_ * zr_)
            )
        iv = np.clip(iv, 0.05, 1.2)
        mid = np.empty(len(live))
        hist = History(mk, d)
        for i, c in enumerate(live):
            if c.american:
                sch = dividend_schedule(hist, c.underlying, d, d, c.expiry)
                tb = tables.get(c, d, DT, 0.0, sch)
                mid[i] = float(tb.value(S[i], iv[i])[0]) if tb is not None else math.nan
        eu = ~np.array([c.american for c in live], bool)
        if np.any(eu):
            mid[eu] = bs_price(
                S[eu], K[eu], T[eu], r, q_idx, iv[eu], np.array([c.call for c in live])[eu]
            )
        tick = np.where(und == "IDX", 0.05, 0.01)
        bid, ask = np.empty(mid.size), np.empty(mid.size)
        for tk in (0.05, 0.01):
            sel = tick == tk
            bid[sel], ask[sel] = _quote(mid[sel], tk)
        ok = np.isfinite(mid)
        mk._quotes.append(QuoteBlock(cids[ok], bid[ok], ask[ok]))
        mk.true_iv.append(iv[ok])
        if progress and d % 125 == 0:
            print(f"  {dgp}: day {d}/{n_days}, tables {tables.built}", flush=True)
    return mk, tables
