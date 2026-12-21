"""Phase 1B solver study: Brent vs bisection vs safeguarded Newton.

All three share the bracket search, transform and acceptance logic. Only the root-finding
iteration differs. The study reports, per method and per conditioning regime:
- the status distribution;
- iterations and function evaluations (median, p95, max);
- recovery error against the true sigma (prices are amopt's own, so the comparison isolates
  the solver);
- wall time per inversion.
"""

from __future__ import annotations

import json
import math
import time

import numpy as np

from amopt.core.seeds import generator
from amopt.pricing.bsm import bsm_price
from amopt.pricing.iv import IVMethod, IVStatus, implied_vol


def regime(x: float, s: float) -> str:
    a = abs(x) / s
    if s < 1e-3:
        return "tiny total vol (s<1e-3)"
    if s > 3.0:
        return "huge total vol (s>3)"
    if a < 1:
        return "near money (|x|/s<1)"
    if a < 5:
        return "wing (1<=|x|/s<5)"
    return "deep tail (|x|/s>=5)"


def main() -> None:
    rng = generator(20261221, "phase1ab/iv_solver_study")
    n = 6000
    lm = rng.uniform(-3, 3, n)
    T = 10 ** rng.uniform(-5, 1.5, n)
    v = 10 ** rng.uniform(-2.5, 0.8, n)
    r = rng.uniform(-0.02, 0.1, n)
    q = rng.uniform(0, 0.06, n)
    call = rng.random(n) < 0.5
    K = 100 * np.exp(lm)
    prices = bsm_price(100.0, K, T, r, q, v, is_call=call).price
    out: dict[str, dict[str, dict[str, object]]] = {}
    for meth in IVMethod:
        per: dict[str, list[tuple[str, int, int, float, float]]] = {}
        for i in range(n):
            x = math.log(100 / K[i]) + (r[i] - q[i]) * T[i]
            s = v[i] * math.sqrt(T[i])
            t0 = time.perf_counter()
            res = implied_vol(
                float(prices[i]),
                100.0,
                float(K[i]),
                float(T[i]),
                float(r[i]),
                float(q[i]),
                is_call=bool(call[i]),
                method=meth,
            )
            dt = time.perf_counter() - t0
            err = abs(res.iv - v[i]) / v[i] if res.status is IVStatus.SUCCESS else math.nan
            per.setdefault(regime(x, s), []).append(
                (res.status.value, res.iterations, res.function_evals, err, dt)
            )
        summ: dict[str, dict[str, object]] = {}
        for reg, rows in sorted(per.items()):
            st = [r_[0] for r_ in rows]
            solved = [
                r_ for r_ in rows if r_[0] in ("SUCCESS", "NOT_IDENTIFIABLE", "NON_CONVERGENCE")
            ]
            it = np.array([r_[1] for r_ in solved]) if solved else np.array([0])
            ev = np.array([r_[2] for r_ in solved]) if solved else np.array([0])
            errs = np.array([r_[3] for r_ in rows if r_[0] == "SUCCESS"])
            dts = np.array([r_[4] for r_ in solved]) if solved else np.array([0.0])
            summ[reg] = {
                "n": len(rows),
                "status": {k: st.count(k) for k in sorted(set(st))},
                "iterations": {
                    "median": float(np.median(it)),
                    "p95": float(np.quantile(it, 0.95)),
                    "max": int(it.max()),
                },
                "evals": {
                    "median": float(np.median(ev)),
                    "p95": float(np.quantile(ev, 0.95)),
                    "max": int(ev.max()),
                },
                "rel_error_success": {
                    "max": float(errs.max()) if errs.size else None,
                    "median": float(np.median(errs)) if errs.size else None,
                },
                "time_us_median": float(np.median(dts) * 1e6),
                "time_us_p95": float(np.quantile(dts, 0.95) * 1e6),
            }
        out[meth.value] = summ
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
