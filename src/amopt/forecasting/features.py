"""Phase 9 point-in-time features (docs/phase9/specification.md §3).

Every feature of a target contract at origin t is computed from ``History(data, t)`` and the
observation of day t (and earlier days), so it is available at the forecast origin (the
next session's open after the 15:59 ET snapshot of t). Each feature declares its group, its
source (provenance) and its availability policy. Vendor implied volatilities and Greeks are
never used (leakage control L9): every volatility and Greek here comes from our own
inversion of the quote and our own Black-Scholes formulas.

Features that a market cannot supply are EXCLUDED, never fabricated: the synthetic markets
have no volume or open interest, so those columns exist only for markets that provide them
(with open interest used only if its as-of date precedes the trade date, control L3).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.special import ndtr

from amopt.forecasting.engine import DayObs, History, bs_price, dividend_schedule, years
from amopt.forecasting.lsc import lsc_logvol
from amopt.forecasting.methods import cache_lsc

F64 = NDArray[np.float64]

__all__ = [
    "FEATURES",
    "Feature",
    "audit_features",
    "feature_names",
    "origin_features",
    "target_universe",
    "underlying_block",
]

OBS_T = "the quote snapshot of day t (15:59 ET), available at the origin (next session's open)"
SPOT_T = "closing spots up to day t"
DIV_T = (
    "dividends declared by day t; ex-dates declared, scheduled or forecast from ex-dates known at t"
)
RATE_T = "the zero curve observed on day t (frozen)"


@dataclass(frozen=True)
class Feature:
    name: str
    group: str
    source: str  # provenance: "derived" (our own computation) or "vendor"
    availability: str
    optional: bool = False  # only built if the market provides the input


FEATURES: tuple[Feature, ...] = (
    # returns and historical volatility (dividend-adjusted log returns up to t)
    Feature("ret_1", "returns", "derived", SPOT_T),
    Feature("ret_5", "returns", "derived", SPOT_T),
    Feature("ret_21", "returns", "derived", SPOT_T),
    Feature("hv_5", "hist_vol", "derived", SPOT_T),
    Feature("hv_21", "hist_vol", "derived", SPOT_T),
    Feature("hv_63", "hist_vol", "derived", SPOT_T),
    # implied-volatility surface state (LSC fit of day t's calibration quotes)
    Feature("lsc_level", "surface", "derived", OBS_T),
    Feature("lsc_skew", "surface", "derived", OBS_T),
    Feature("lsc_curv", "surface", "derived", OBS_T),
    Feature("lsc_term", "surface", "derived", OBS_T),
    Feature("d_lsc_level_1", "surface", "derived", OBS_T + " and of day t - 1"),
    Feature("d_lsc_level_5", "surface", "derived", OBS_T + " and of day t - 5"),
    # contract
    Feature("m_fwd", "contract", "derived", OBS_T + "; " + RATE_T),
    Feature("tau", "contract", "derived", "contract terms (expiry, settlement)"),
    Feature("tau_after_h", "contract", "derived", "contract terms; the horizon"),
    Feature("call", "contract", "derived", "contract terms"),
    Feature("american", "contract", "derived", "contract terms"),
    Feature("log_iv", "contract", "derived", OBS_T + " (our own inversion)"),
    Feature("iv_minus_surface", "model_diff", "derived", OBS_T),
    Feature("iv_minus_hv21", "model_diff", "derived", OBS_T + "; " + SPOT_T),
    # Greeks (European Black-Scholes at the contract's own IV; for American contracts these
    # are European-equivalent sensitivities, a feature, not a price)
    Feature("delta", "greeks", "derived", OBS_T + "; " + RATE_T),
    Feature("gamma_s2", "greeks", "derived", OBS_T + "; " + RATE_T),
    Feature("vega_rel", "greeks", "derived", OBS_T + "; " + RATE_T),
    Feature("theta_h_half", "greeks", "derived", OBS_T + "; " + RATE_T),
    # liquidity
    Feature("rel_spread", "liquidity", "derived", OBS_T),
    Feature("log_half", "liquidity", "derived", OBS_T),
    Feature("log_mid", "liquidity", "derived", OBS_T),
    Feature("log_volume", "liquidity", "vendor_trade_count", OBS_T, optional=True),
    Feature(
        "log_open_interest",
        "liquidity",
        "vendor_trade_count",
        "open interest whose as-of date precedes day t (L3)",
        optional=True,
    ),
    # rates and dividends
    Feature("rate_T", "rates", "derived", RATE_T),
    Feature("div_pv_to_expiry", "dividends", "derived", DIV_T),
    Feature("div_in_horizon", "dividends", "derived", DIV_T),
    # model fair value and early exercise
    Feature("surface_value_minus_mid", "model_diff", "derived", OBS_T + "; " + RATE_T),
    Feature("eep_half", "american", "derived", OBS_T + "; " + RATE_T),
    Feature("intrinsic_share", "contract", "derived", OBS_T),
)


def feature_names(optional: bool) -> list[str]:
    return [f.name for f in FEATURES if optional or not f.optional]


def target_universe(h: History, o: DayObs, t: int, H: int) -> list[int]:
    """The evaluator's target rule (forecast_eval.universe), restated over a History so the
    learners see exactly the targets the evaluation scores: quoted two-sided at t,
    origin-eligible, expiring after t + H."""
    return [
        i
        for i, cid in enumerate(o.cids)
        if h.contract(int(cid)).expiry > t + H
        and o.bid[i] > 0
        and o.ask[i] > o.bid[i]
        and o.origin_ok(i)
    ]


def _window_returns(h: History, u: str, t: int, n: int) -> F64:
    """The last n dividend-adjusted log returns up to t (dividends known at t)."""
    S = h.spot(u)[max(0, t - n) : t + 1]
    lo = max(0, t - n)
    divs = {d.ex_day: d.amount for d in h.dividends_known(u, t) if lo < d.ex_day <= t}
    r = np.array([math.log((S[k] + divs.get(lo + k, 0.0)) / S[k - 1]) for k in range(1, S.size)])
    return r


def underlying_block(h: History, obs: Callable[[int], DayObs], t: int, u: str) -> dict[str, float]:
    r = _window_returns(h, u, t, 63)

    def hv(n: int) -> float:
        x = r[-n:]
        return float(math.sqrt(252.0 * np.mean(x * x))) if x.size >= max(3, n // 2) else math.nan

    def ret(n: int) -> float:
        return float(r[-n:].sum()) if r.size >= n else math.nan

    x = cache_lsc(h, obs(t), u)

    def dlev(k: int) -> float:
        if t - k < 0:
            return math.nan
        return float(x[0] - cache_lsc(h, obs(t - k), u)[0])

    return {
        "ret_1": ret(1), "ret_5": ret(5), "ret_21": ret(21),
        "hv_5": hv(5), "hv_21": hv(21), "hv_63": hv(63),
        "lsc_level": float(x[0]), "lsc_skew": float(x[1]), "lsc_curv": float(x[2]),
        "lsc_term": float(x[3]), "d_lsc_level_1": dlev(1), "d_lsc_level_5": dlev(5),
    }  # fmt: skip


def origin_features(
    h: History,
    obs: Callable[[int], DayObs],
    t: int,
    H: int,
    idx: Sequence[int],
    *,
    optional: bool = False,
    extra: Callable[[str, int], F64] | None = None,
) -> F64:
    """(len(idx), F) features of the targets ``idx`` (indices into obs(t)) at origin t, in
    the order of ``feature_names(optional)``. NaN marks a value that is not identified at t;
    preprocessing imputes it from training data and adds a missing indicator."""
    if optional or extra is not None:
        # PR #12 audit A: volume and open interest stay disabled until an availability
        # contract (open interest only with an as-of date before the trade date, L3) is
        # enforced end to end; no registered experiment uses them
        raise ValueError("optional volume/open-interest features are disabled")
    o = obs(t)
    names = feature_names(optional)
    out = np.full((len(idx), len(names)), math.nan)
    if not idx:
        return out
    data = h.data
    col = {n: k for k, n in enumerate(names)}
    ublock: dict[str, dict[str, float]] = {}
    for r_, i in enumerate(idx):
        c = h.contract(int(o.cids[i]))
        u = c.underlying
        if u not in ublock:
            ublock[u] = underlying_block(h, obs, t, u)
        for k, v in ublock[u].items():
            out[r_, col[k]] = v
        S = o.spot[u]
        T = years(data, t, contract=c)
        r = h.rate(t, max(T, 1e-6))
        q = data.yield_of(u)
        F = S * math.exp((r - q) * T)
        sig = float(o.iv[i])
        mid = float(o.mid[i])
        half = max(0.5 * float(o.ask[i] - o.bid[i]), 0.005)
        sch = dividend_schedule(h, u, t, t, c.expiry)
        div_pv = sum(a * math.exp(-r * tt) for tt, a in sch)
        tH = years(data, t, t + H)
        div_h = sum(a for tt, a in sch if tt <= tH + 1e-12)
        vals: dict[str, float] = {
            "m_fwd": math.log(c.strike / F) / math.sqrt(T),
            "tau": T,
            "tau_after_h": max(T - tH, 0.0),
            "call": float(c.call),
            "american": float(c.american),
            "rel_spread": (float(o.ask[i]) - float(o.bid[i])) / max(mid, 1e-8),
            "log_half": math.log(half),
            "log_mid": math.log(max(mid, 1e-8)),
            "rate_T": r,
            "div_pv_to_expiry": div_pv / S,
            "div_in_horizon": div_h / S,
            "intrinsic_share": max((S - c.strike) if c.call else (c.strike - S), 0.0)
            / max(mid, 1e-8),
        }
        if math.isfinite(sig) and sig > 0:
            sq = sig * math.sqrt(T)
            d1 = (math.log(F / c.strike) + 0.5 * sq * sq) / sq
            pdf = math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi)
            disc_q = math.exp(-q * T)
            euro = float(bs_price(np.array([S]), np.array([c.strike]), np.array([T]), r, q,
                                  np.array([sig]), np.array([c.call]))[0])  # fmt: skip
            vega = S * disc_q * pdf * math.sqrt(T)
            gamma = disc_q * pdf / (S * sq)
            x = ublock[u]
            xs = np.array([x["lsc_level"], x["lsc_skew"], x["lsc_curv"], x["lsc_term"]])
            lv = float(lsc_logvol(xs, np.array([vals["m_fwd"]]), np.array([T]), data.dt)[0])
            surf = math.exp(lv) if math.isfinite(lv) else math.nan
            surf_val = (
                float(bs_price(np.array([S]), np.array([c.strike]), np.array([T]), r, q,
                               np.array([surf]), np.array([c.call]))[0])
                if math.isfinite(surf) else math.nan
            )  # fmt: skip
            # theta of the European price over the horizon (calendar decay at fixed inputs)
            T2 = max(T - tH, 1e-6)
            euro2 = float(bs_price(np.array([S]), np.array([c.strike]), np.array([T2]), r, q,
                                   np.array([sig]), np.array([c.call]))[0])  # fmt: skip
            vals |= {
                "log_iv": math.log(sig),
                "iv_minus_surface": math.log(sig) - lv if math.isfinite(lv) else math.nan,
                "iv_minus_hv21": math.log(sig) - math.log(x["hv_21"])
                if x["hv_21"] > 0 else math.nan,
                "delta": disc_q * (ndtr(d1) if c.call else ndtr(d1) - 1.0),
                "gamma_s2": gamma * S * S * sig * sig * T,
                "vega_rel": vega * sig / max(mid, 1e-8),
                "theta_h_half": (euro2 - euro) / half,
                "surface_value_minus_mid": (surf_val - euro) / half,
                # early-exercise premium: the American quote over its European value at the
                # same volatility (our own inversion), in half-spreads; 0 for European
                "eep_half": (mid - euro) / half if c.american else 0.0,
            }  # fmt: skip
        for k, val in vals.items():
            if k in col:
                out[r_, col[k]] = val
    return out


def audit_features(names: Sequence[str]) -> dict[str, Any]:
    """Provenance and availability of the features a method used (controls L3, L4, L9)."""
    by = {f.name: f for f in FEATURES}
    used = [by[n] for n in names]
    return {
        "features": [
            {"name": f.name, "group": f.group, "source": f.source, "availability": f.availability}
            for f in used
        ],
        "vendor_iv_or_greeks": sorted(f.name for f in used if f.source == "vendor"),
        "uses_open_interest": any(f.name == "log_open_interest" for f in used),
        "dividend_inputs": DIV_T,
    }
