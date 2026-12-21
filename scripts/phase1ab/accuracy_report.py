"""Phase 1A accuracy statistics: amopt vs mpmath, vs QuantLib, and vs the textbook formula.

Reports max / median / p95 / p99 of:
- absolute and relative price error against 60-digit mpmath, plus the conditioning-scaled
  error |err| / (eps * cond), where cond = |V| + sum_i |x_i dV/dx_i|;
- relative Greek errors, compared with the Greek's own sensitivity to a 1-ulp relative
  perturbation of every input (the inherent float64 limit);
- price and Greek differences against QuantLib 1.40 under identical assumptions:
  Actual/365F, T = days/365, flat continuous curves;
- kernel accuracy per regime.

Grids are seeded (amopt.core.seeds). Prints JSON.
"""

from __future__ import annotations

import json
import math
from typing import Any

import mpmath as mp
import numpy as np
from scipy.special import ndtr

from amopt.core.seeds import generator
from amopt.pricing._kernel import log_norm_otm
from amopt.pricing.bsm import PriceStatus, bsm_greeks, bsm_price
from amopt.validation.mpref import bsm_mp

EPS = float(np.finfo(np.float64).eps)
TINY = float(np.finfo(np.float64).tiny)
GREEKS = ("delta", "gamma", "vega", "theta", "rho")


def stats(a: np.ndarray) -> dict[str, float]:
    a = a[np.isfinite(a)]
    if a.size == 0:
        return {"n": 0}
    return {
        "n": int(a.size),
        "max": float(a.max()),
        "p99": float(np.quantile(a, 0.99)),
        "p95": float(np.quantile(a, 0.95)),
        "median": float(np.median(a)),
    }


def naive_price(S: float, K: float, T: float, r: float, q: float, v: float, call: bool) -> float:
    s = v * math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * v * v) * T) / s
    d2 = d1 - s
    if call:
        return S * math.exp(-q * T) * ndtr(d1) - K * math.exp(-r * T) * ndtr(d2)
    return K * math.exp(-r * T) * ndtr(-d2) - S * math.exp(-q * T) * ndtr(-d1)


def grid(
    name: str, n: int, lm: float, t_exp: tuple[float, float], v_exp: tuple[float, float]
) -> dict[str, np.ndarray]:
    rng = generator(20261221, f"phase1ab/accuracy/{name}")
    return {
        "S": np.full(n, 100.0),
        "K": 100.0 * np.exp(rng.uniform(-lm, lm, n)),
        "T": 10 ** rng.uniform(*t_exp, n),
        "r": rng.uniform(-0.05, 0.15, n),
        "q": rng.uniform(-0.02, 0.10, n),
        "v": 10 ** rng.uniform(*v_exp, n),
        "c": rng.random(n) < 0.5,
    }


def price_study(g: dict[str, np.ndarray], greek_sens: bool) -> dict[str, Any]:
    res = bsm_price(g["S"], g["K"], g["T"], g["r"], g["q"], g["v"], is_call=g["c"])
    gr = bsm_greeks(g["S"], g["K"], g["T"], g["r"], g["q"], g["v"], is_call=g["c"])
    n = len(g["S"])
    out: dict[str, list[float]] = {
        k: [] for k in ("abs", "rel", "cond", "naive_abs", "naive_rel", "naive_cond")
    }
    gerr: dict[str, list[float]] = {k: [] for k in GREEKS}
    gratio: dict[str, list[float]] = {k: [] for k in GREEKS}
    underflow_ok = True
    rng = generator(7, "phase1ab/accuracy/perturb")
    for i in range(n):
        args = (
            float(g["S"][i]),
            float(g["K"][i]),
            float(g["T"][i]),
            float(g["r"][i]),
            float(g["q"][i]),
            float(g["v"][i]),
        )
        call = bool(g["c"][i])
        m = bsm_mp(*args, call)
        ref = float(m.price)
        if (ref < TINY) != (res.status[i] == PriceStatus.UNDERFLOW):
            underflow_ok = False
        if ref < TINY:
            continue
        cond = m.condition_scale(*args)
        e = abs(mp.mpf(float(res.price[i])) - m.price)
        ne = abs(mp.mpf(naive_price(*args, call)) - m.price)
        out["abs"].append(float(e))
        out["rel"].append(float(e / m.price))
        out["cond"].append(float(e) / (EPS * cond))
        out["naive_abs"].append(float(ne))
        out["naive_rel"].append(float(ne / m.price))
        out["naive_cond"].append(float(ne) / (EPS * cond))
        for k in GREEKS:
            refg = getattr(m, k)
            if abs(refg) < TINY:
                continue
            ge = abs(mp.mpf(float(getattr(gr, k)[i])) - refg) / abs(refg)
            gerr[k].append(float(ge))
            if greek_sens:
                sens = mp.mpf(0)
                for _ in range(6):
                    f = 1 + EPS * rng.choice([-1.0, 1.0], 6)
                    pert = tuple(a * b for a, b in zip(args, f, strict=True))
                    sens = max(sens, abs(getattr(bsm_mp(*pert, call), k) - refg) / abs(refg))
                gratio[k].append(float(ge / max(sens, mp.mpf(EPS))))
    summary: dict[str, Any] = {k: stats(np.array(v)) for k, v in out.items()}
    summary["underflow_status_correct"] = underflow_ok
    summary["n_underflow"] = int((res.status == PriceStatus.UNDERFLOW).sum())
    summary["greeks_rel"] = {k: stats(np.array(v)) for k, v in gerr.items()}
    if greek_sens:
        summary["greeks_err_over_1ulp_input_sensitivity"] = {
            k: stats(np.array(v)) for k, v in gratio.items()
        }
    return summary


def quantlib_study(n: int) -> dict[str, Any]:
    import QuantLib as ql  # type: ignore[import-untyped]

    rng = generator(20261221, "phase1ab/accuracy/quantlib")
    today = ql.Date(2, 1, 2025)
    ql.Settings.instance().evaluationDate = today
    dc = ql.Actual365Fixed()
    d_ours: list[float] = []
    d_ql: list[float] = []
    gd: dict[str, list[float]] = {k: [] for k in GREEKS}
    g_ours_mp: dict[str, list[float]] = {k: [] for k in GREEKS}
    g_ql_mp: dict[str, list[float]] = {k: [] for k in GREEKS}
    worst_case: dict[str, Any] = {}
    neg = 0
    for _ in range(n):
        days = int(rng.integers(1, 3650))
        T = days / 365.0
        S, K = 100.0, float(100 * math.exp(rng.uniform(-1.5, 1.5)))
        r, q = float(rng.uniform(-0.03, 0.1)), float(rng.uniform(-0.01, 0.08))
        v, call = float(10 ** rng.uniform(-1.7, 0.4)), bool(rng.random() < 0.5)
        proc = ql.BlackScholesMertonProcess(
            ql.QuoteHandle(ql.SimpleQuote(S)),
            ql.YieldTermStructureHandle(ql.FlatForward(today, q, dc, ql.Continuous)),
            ql.YieldTermStructureHandle(ql.FlatForward(today, r, dc, ql.Continuous)),
            ql.BlackVolTermStructureHandle(ql.BlackConstantVol(today, ql.NullCalendar(), v, dc)),
        )
        opt = ql.VanillaOption(
            ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K),
            ql.EuropeanExercise(today + days),
        )
        opt.setPricingEngine(ql.AnalyticEuropeanEngine(proc))
        qv = (opt.NPV(), opt.delta(), opt.gamma(), opt.vega(), opt.theta(), opt.rho())
        neg += qv[0] < 0
        m = bsm_mp(S, K, T, r, q, v, call)
        ours = float(bsm_price(S, K, T, r, q, v, is_call=call).price)
        g = bsm_greeks(S, K, T, r, q, v, is_call=call)
        scale = S * math.exp(-q * T) + K * math.exp(-r * T)
        d_ours.append(float(abs(mp.mpf(ours) - m.price)) / (EPS * scale))
        d_ql.append(float(abs(mp.mpf(qv[0]) - m.price)) / (EPS * scale))
        for k, val in zip(GREEKS, qv[1:], strict=True):
            a = float(getattr(g, k))
            ref = getattr(m, k)
            rd = abs(a - val) / max(abs(a), 1e-300)
            gd[k].append(rd)
            if abs(ref) >= TINY:
                g_ours_mp[k].append(float(abs(mp.mpf(a) - ref) / abs(ref)))
                g_ql_mp[k].append(float(abs(mp.mpf(val) - ref) / abs(ref)))
            if rd > worst_case.get(k, {}).get("rel_diff", 0.0):
                worst_case[k] = {
                    "rel_diff": rd,
                    "amopt": a,
                    "quantlib": val,
                    "mpmath": float(ref),
                    "inputs": {
                        "S": S,
                        "K": K,
                        "days": days,
                        "r": r,
                        "q": q,
                        "sigma": v,
                        "call": call,
                    },
                }
    return {
        "n": n,
        "price_err_vs_mp_in_eps_times_(Se^-qT+Ke^-rT)": {
            "amopt": stats(np.array(d_ours)),
            "quantlib": stats(np.array(d_ql)),
        },
        "quantlib_negative_prices": int(neg),
        "greek_rel_diff_amopt_vs_quantlib": {k: stats(np.array(v)) for k, v in gd.items()},
        "greek_rel_err_vs_mp_amopt": {k: stats(np.array(v)) for k, v in g_ours_mp.items()},
        "greek_rel_err_vs_mp_quantlib": {k: stats(np.array(v)) for k, v in g_ql_mp.items()},
        "worst_greek_disagreement": worst_case,
    }


def kernel_study(n: int) -> dict[str, Any]:
    rng = generator(20261221, "phase1ab/accuracy/kernel")
    s = 10 ** rng.uniform(-6, 1.3, n)
    a = np.where(rng.random(n) < 0.5, rng.uniform(0, 3, n), 10 ** rng.uniform(-3, 3, n))
    x = -np.abs(np.sqrt(2) * s * a + s * s / 2)
    x = np.where(rng.random(n) < 0.15, -rng.uniform(0, 1, n) * s * s / 2, x)
    L, reg = log_norm_otm(x, s)
    with mp.workdps(50):
        R = np.array(
            [
                float(
                    mp.log(
                        mp.exp(mp.mpf(xx) / 2) * mp.ncdf(mp.mpf(xx) / mp.mpf(ss) + mp.mpf(ss) / 2)
                        - mp.exp(-mp.mpf(xx) / 2)
                        * mp.ncdf(mp.mpf(xx) / mp.mpf(ss) - mp.mpf(ss) / 2)
                    )
                )
                for xx, ss in zip(x, s, strict=True)
            ]
        )
    fin = np.isfinite(R)
    e = np.abs(np.expm1(L[fin] - R[fin]))
    excess = e / EPS - 2 * np.abs(R[fin])
    names = {0: "direct erfcx", 1: "direct erfc", 2: "quadrature w (a>=1)", 3: "quadrature u (a<1)"}
    return {
        "n_finite": int(fin.sum()),
        "rel_err_b": stats(e),
        "per_regime": {
            names[int(k)]: {
                "n": int((reg[fin] == k).sum()),
                "max_rel_err": float(e[reg[fin] == k].max()),
                "max_excess_eps_over_2eps_lnb": float(excess[reg[fin] == k].max()),
            }
            for k in np.unique(reg[fin])
        },
        "ln_b_range": [float(R[fin].min()), float(R[fin].max())],
    }


def main() -> None:
    out = {
        "standard_grid": price_study(
            grid("standard", 2000, 1.0, (-2.0, 1.0), (-1.3, 0.2)), greek_sens=False
        ),
        "extreme_grid": price_study(
            grid("extreme", 2000, 3.0, (-4.0, 1.3), (-3.0, 0.7)), greek_sens=True
        ),
        "quantlib": quantlib_study(1000),
        "kernel": kernel_study(6000),
    }
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
