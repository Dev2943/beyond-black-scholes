"""Phase 1C studies of the CRR lattice. Prints one JSON document.

Sections:
- convergence: raw errors for odd and even step sequences, observed rates (least-squares slope
  of log|error| on log n, per parity), and the error envelope.
- strike_alignment: error * n against the fractional position of K between terminal nodes.
- richardson: does 2 V(2n) - V(n) beat V(2n)? Counted per case, not assumed.
- american_reference: QuantLib FD Richardson references, with their own uncertainty.
- zero_vol_limit: CRR as sigma -> 0 on admissible lattices, against the discrete-date and
  continuous-time deterministic values.
- boundary: early-exercise boundary at fixed times across n, per parity, and its limits.
- greeks: lattice Greeks against analytic (European) and QuantLib FD (American).
- performance: time and peak memory vs n, with fitted exponents.
"""

from __future__ import annotations

import json
import math
import os
import platform
import statistics
import time
import tracemalloc
from typing import Any

import numpy as np
import QuantLib as ql  # type: ignore[import-untyped]
import scipy

from amopt.pricing.bsm import bsm_greeks, bsm_price
from amopt.pricing.contracts import MarketState, VanillaContract
from amopt.pricing.deterministic import continuous_american, discrete_american
from amopt.pricing.lattice import CRRConfig, CRREngine, min_admissible_steps


def crr(
    right: str,
    ex: str,
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    v: float,
    n: int,
    **kw: Any,
) -> Any:
    return CRREngine(CRRConfig(steps=n, european_twin=False, **kw)).price(
        VanillaContract.of(right, ex, K, T), MarketState(S, r, q, v)
    )


def ql_fd(
    S: float,
    K: float,
    days: int,
    r: float,
    q: float,
    v: float,
    call: bool,
    grid: int,
    greeks: bool = False,
) -> Any:
    today = ql.Date(2, 1, 2025)
    ql.Settings.instance().evaluationDate = today
    dc = ql.Actual365Fixed()
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(S)),
        ql.YieldTermStructureHandle(ql.FlatForward(today, q, dc, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(today, r, dc, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(today, ql.NullCalendar(), v, dc)),
    )
    opt = ql.VanillaOption(
        ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K),
        ql.AmericanExercise(today, today + days),
    )
    opt.setPricingEngine(ql.FdBlackScholesVanillaEngine(proc, grid, grid))
    if greeks:
        return opt.NPV(), opt.delta(), opt.gamma(), opt.theta()
    return opt.NPV()


def fit_rate(ns: list[int], errs: list[float]) -> float:
    x = np.log(np.array(ns, float))
    y = np.log(np.maximum(np.abs(np.array(errs)), 1e-300))
    return float(-np.polyfit(x, y, 1)[0])


EURO_CASES = {
    "ATM call q=2%": ("call", 100.0, 100.0, 1.0, 0.05, 0.02, 0.2),
    "OTM put K=90": ("put", 100.0, 90.0, 0.5, 0.03, 0.0, 0.25),
    "ITM call K=80, 2y": ("call", 100.0, 80.0, 2.0, 0.04, 0.01, 0.3),
}
# days chosen so T = days/365 matches QuantLib exactly
AMER_CASES = {
    "benchmark put S36 K40": ("put", 36.0, 40.0, 365, 0.06, 0.0, 0.2),
    "call q=3%": ("call", 100.0, 100.0, 365, 0.05, 0.03, 0.25),
    "call q=6% 3y OTM": ("call", 100.0, 120.0, 1095, 0.04, 0.06, 0.35),
}
NS = [25, 50, 100, 200, 400, 800, 1600, 3200, 6400]


def convergence() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, (rt, S, K, T, r, q, v) in EURO_CASES.items():
        ref = float(bsm_price(S, K, T, r, q, v, is_call=rt == "call").price)
        rows = {}
        for parity, shift in (("even", 0), ("odd", 1)):
            ns = [n + shift for n in NS]
            errs = [crr(rt, "european", S, K, T, r, q, v, n).value - ref for n in ns]
            rows[parity] = {
                "n": ns,
                "error": errs,
                "error_times_n": [e * n for e, n in zip(errs, ns, strict=True)],
                "observed_rate": fit_rate(ns, errs),
                "sign_changes": int(np.sum(np.diff(np.sign(errs)) != 0)),
            }
        out[name] = rows
    return out


def strike_alignment() -> dict[str, Any]:
    rt, S, K, T, r, q, v = EURO_CASES["OTM put K=90"]
    ref = float(bsm_price(S, K, T, r, q, v, is_call=False).price)
    fr, en = [], []
    for n in range(400, 801):
        a = v * math.sqrt(T / n)
        pos = (math.log(K / S) / a + n) / 2.0  # terminal node index of K (fractional)
        fr.append(pos - math.floor(pos))
        en.append((crr(rt, "european", S, K, T, r, q, v, n).value - ref) * n)
    fr_a, en_a = np.array(fr), np.array(en)
    corr = float(np.corrcoef(np.abs(fr_a - 0.5), en_a)[0, 1])
    near = en_a[np.abs(fr_a - 0.5) > 0.45]  # strike almost on a node
    mid = en_a[np.abs(fr_a - 0.5) < 0.05]  # strike half-way between nodes
    return {
        "case": "OTM put K=90, n = 400..800",
        "error_times_n_range": [float(en_a.min()), float(en_a.max())],
        "corr(|frac-0.5|, error*n)": corr,
        "mean error*n, strike on a node": float(near.mean()) if near.size else None,
        "mean error*n, strike between nodes": float(mid.mean()) if mid.size else None,
    }


def american_refs() -> dict[str, Any]:
    out = {}
    for name, (rt, S, K, days, r, q, v) in AMER_CASES.items():
        f2, f4, f8 = (ql_fd(S, K, days, r, q, v, rt == "call", g) for g in (2000, 4000, 8000))
        r1, r2 = 2 * f4 - f2, 2 * f8 - f4
        out[name] = {"fd": [f2, f4, f8], "fd_richardson": r2, "fd_ref_uncertainty": abs(r2 - r1)}
    return out


def american_convergence(refs: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, (rt, S, K, days, r, q, v) in AMER_CASES.items():
        ref = refs[name]["fd_richardson"]
        rows = {}
        for parity, shift in (("even", 0), ("odd", 1)):
            ns = [n + shift for n in NS]
            vals = [crr(rt, "american", S, K, days / 365, r, q, v, n).value for n in ns]
            errs = [x - ref for x in vals]
            rows[parity] = {
                "n": ns,
                "value": vals,
                "error": errs,
                "observed_rate": fit_rate(ns[3:], errs[3:]),
            }
        avg = [
            (a + b) / 2 - ref
            for a, b in zip(rows["even"]["value"], rows["odd"]["value"], strict=True)
        ]
        rows["odd_even_average_error"] = avg
        out[name] = rows
    return out


def richardson(refs: dict[str, Any]) -> dict[str, Any]:
    improved, worse, cases = 0, 0, []
    for name, (rt, S, K, T, r, q, v) in EURO_CASES.items():
        ref = float(bsm_price(S, K, T, r, q, v, is_call=rt == "call").price)
        for n in (100, 101, 400, 401, 1600, 1601):
            res = crr(rt, "european", S, K, T, r, q, v, n, richardson=True)
            e2n, er = (
                abs(res.diagnostics["value_2n"] - ref),
                abs(res.diagnostics["richardson"] - ref),
            )
            improved += er < e2n
            worse += er >= e2n
            cases.append({"case": name, "n": n, "err_V2n": e2n, "err_richardson": er})
    for name, (rt, S, K, days, r, q, v) in AMER_CASES.items():
        ref = refs[name]["fd_richardson"]
        for n in (100, 101, 400, 401, 1600, 1601):
            res = crr(rt, "american", S, K, days / 365, r, q, v, n, richardson=True)
            e2n, er = (
                abs(res.diagnostics["value_2n"] - ref),
                abs(res.diagnostics["richardson"] - ref),
            )
            improved += er < e2n
            worse += er >= e2n
            cases.append({"case": name, "n": n, "err_V2n": e2n, "err_richardson": er})
    return {"improved": improved, "not_improved": worse, "cases": cases}


def zero_vol_limit() -> dict[str, Any]:
    out = {}
    S, K, T, r, q = 120.0, 100.0, 10.0, 0.05, 0.04  # Z1: interior optimum
    cont = continuous_american(S, K, T, r, q, is_call=True)
    for n in (10, 2000):
        rows = []
        for v in (0.2, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001):
            nmin = min_admissible_steps(T, r, q, v)
            res = crr("call", "american", S, K, T, r, q, v, n)
            rows.append(
                {
                    "sigma": v,
                    "min_admissible_steps": nmin,
                    "status": res.status.value,
                    "value": res.value if res.ok else None,
                }
            )
        disc = discrete_american(S, K, T, r, q, n, is_call=True)
        out[f"n={n}"] = {
            "rows": rows,
            "discrete_date_value": disc.value,
            "discrete_tau": disc.tau,
            "continuous_value": cont.value,
            "continuous_tau": cont.tau,
        }
    return out


def boundary() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label, (rt, S, K, T, r, q, v) in {
        "put S36 K40 r6%": ("put", 36.0, 40.0, 1.0, 0.06, 0.0, 0.2),
        "call q=6% r=4%": ("call", 100.0, 100.0, 1.0, 0.04, 0.06, 0.3),
    }.items():
        per_n = {}
        for n in (500, 1000, 2000, 4000):
            res = crr(rt, "american", S, K, T, r, q, v, n, boundary=True)
            b = res.diagnostics["boundary"]
            pts = {}
            for t_frac in (0.0, 0.25, 0.5, 0.75, 0.95, 0.999):
                i = min(round(t_frac * n), n - 1)
                sel = {}
                for par in (0, 1):
                    ii = i if i % 2 == par else max(i - 1, 0)
                    sel["even" if par == 0 else "odd"] = float(b.critical_spot[ii])
                pts[f"t={t_frac}"] = sel
            per_n[f"n={n}"] = {
                "points": pts,
                "disconnected_dates": int(b.disconnected_dates),
                "tie_nodes": int(b.tie_nodes.sum()),
                "exercised_nodes": int(b.exercised_nodes.sum()),
            }
        limit = K if rt == "put" else K * max(1.0, r / q)
        out[label] = {
            "per_n": per_n,
            "theoretical_limit_at_expiry": limit,
            "limit_note": "put, q=0: S*(T-) -> K; call: S*(T-) -> K max(1, r/q)",
        }
    return out


def greeks() -> dict[str, Any]:
    out: dict[str, Any] = {"european_vs_analytic": {}, "american_vs_quantlib_fd": {}}
    for name, (rt, S, K, T, r, q, v) in EURO_CASES.items():
        g = bsm_greeks(S, K, T, r, q, v, is_call=rt == "call")
        ref = {k: float(getattr(g, k)) for k in ("delta", "gamma", "vega", "theta", "rho")}
        rows = {}
        for n in (500, 2000, 8000):
            lg = crr(rt, "european", S, K, T, r, q, v, n, greeks=True).greeks
            rows[f"n={n}"] = {k: (getattr(lg, k) - ref[k]) / abs(ref[k]) for k in ref}
        out["european_vs_analytic"][name] = rows
    for name, (rt, S, K, days, r, q, v) in AMER_CASES.items():
        _, d, gm, th = ql_fd(S, K, days, r, q, v, rt == "call", 4000, greeks=True)
        h = 1e-3
        case = (S, K, days, r, q, v, rt == "call")

        def fd_bump(case: tuple[Any, ...] = case, **kw: float) -> float:
            S_, K_, days_, r_, q_, v_, c_ = case
            return float(ql_fd(S_, K_, days_, kw.get("r", r_), q_, kw.get("v", v_), c_, 4000))

        vega = (fd_bump(v=v + h * v) - fd_bump(v=v - h * v)) / (2 * h * v)
        rho = (fd_bump(r=r + 1e-4) - fd_bump(r=r - 1e-4)) / 2e-4
        ref = {"delta": d, "gamma": gm, "theta": th, "vega": vega, "rho": rho}
        rows = {}
        for n in (2000, 8000):
            lg = crr(rt, "american", S, K, days / 365, r, q, v, n, greeks=True).greeks
            rows[f"n={n}"] = {k: (getattr(lg, k) - ref[k]) / abs(ref[k]) for k in ref}
        out["american_vs_quantlib_fd"][name] = {"reference": ref, "rel_diff": rows}
    return out


def performance() -> dict[str, Any]:
    c = VanillaContract.of("put", "american", 40.0, 1.0)
    st = MarketState(36.0, 0.06, 0.0, 0.2)
    rows = []
    for n in (100, 500, 1000, 2000, 4000, 8000, 16000):
        rep = 5 if n <= 2000 else 3
        res: dict[str, Any] = {"n": n}
        for label, cfg in {
            "price": CRRConfig(steps=n, european_twin=False),
            "price+european_twin": CRRConfig(steps=n),
            "price+boundary": CRRConfig(steps=n, european_twin=False, boundary=True),
            "price+greeks": CRRConfig(steps=n, european_twin=False, greeks=True),
        }.items():
            eng = CRREngine(cfg)
            eng.price(c, st)
            ts = []
            for _ in range(rep):
                t0 = time.perf_counter()
                eng.price(c, st)
                ts.append(time.perf_counter() - t0)
            res[label + "_s"] = statistics.median(ts)
        tracemalloc.start()
        CRREngine(CRRConfig(steps=n, european_twin=False, boundary=True)).price(c, st)
        res["peak_mem_bytes_with_boundary"] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        rows.append(res)
    big = [r_ for r_ in rows if r_["n"] >= 1000]
    t_exp = float(
        np.polyfit(np.log([r_["n"] for r_ in big]), np.log([r_["price_s"] for r_ in big]), 1)[0]
    )
    m_exp = float(
        np.polyfit(
            np.log([r_["n"] for r_ in big]),
            np.log([r_["peak_mem_bytes_with_boundary"] for r_ in big]),
            1,
        )[0]
    )
    return {
        "rows": rows,
        "time_exponent_n>=1000": t_exp,
        "memory_exponent_n>=1000": m_exp,
        "env": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "quantlib": ql.__version__,
            "cpus": os.cpu_count(),
            "platform": platform.platform(),
            "OPENBLAS_NUM_THREADS": os.environ.get("OPENBLAS_NUM_THREADS"),
        },
        "method": "median of 5 (n<=2000) or 3 runs after one warm-up; tracemalloc peak for one run",
    }


def main() -> None:
    t0 = time.perf_counter()
    refs = american_refs()
    out = {
        "convergence_european": convergence(),
        "strike_alignment": strike_alignment(),
        "american_reference": refs,
        "convergence_american": american_convergence(refs),
        "richardson": richardson(refs),
        "zero_vol_limit": zero_vol_limit(),
        "boundary": boundary(),
        "greeks": greeks(),
        "performance": performance(),
    }
    out["runtime_s"] = time.perf_counter() - t0
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
