"""Phase 1A/1B performance measurements.

Method:
- 3 warm-up calls, then 7 repeats.
- The median and the minimum are reported.
- time.perf_counter is the clock.
- Single process, with BLAS thread counts recorded.

No result here supports a "production-grade" claim. These are research measurements on one
small machine.
"""

from __future__ import annotations

import json
import math
import os
import platform
import statistics
import subprocess
import time
from collections.abc import Callable

import numpy as np
import scipy
from scipy.special import ndtr

from amopt.core.seeds import generator
from amopt.pricing.bsm import bsm_greeks, bsm_price
from amopt.pricing.iv import IVMethod, IVStatus, implied_vol


def bench(fn: Callable[[], object], number: int, repeat: int = 7) -> dict[str, float]:
    for _ in range(3):
        fn()
    times = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        for _ in range(number):
            fn()
        times.append((time.perf_counter() - t0) / number)
    return {"median_s": statistics.median(times), "min_s": min(times)}


def naive(
    S: np.ndarray, K: np.ndarray, T: np.ndarray, r: np.ndarray, q: np.ndarray, v: np.ndarray
) -> np.ndarray:
    s = v * np.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * v * v) * T) / s
    return S * np.exp(-q * T) * ndtr(d1) - K * np.exp(-r * T) * ndtr(d1 - s)


def hardware() -> dict[str, object]:
    cpu = "unknown"
    try:
        out = subprocess.run(["lscpu"], capture_output=True, text=True, check=True).stdout
        for line in out.splitlines():
            if line.startswith("Model name"):
                cpu = line.split(":", 1)[1].strip()
    except (OSError, subprocess.CalledProcessError):
        pass
    return {
        "cpu": cpu,
        "logical_cpus": os.cpu_count(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "blas_threads_env": {
            k: os.environ.get(k)
            for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
        },
    }


def main() -> None:
    rng = generator(20261221, "phase1ab/perf")
    out: dict[str, object] = {"hardware": hardware()}

    out["scalar_latency_us"] = {
        "bsm_price": bench(
            lambda: bsm_price(100.0, 105.0, 0.5, 0.03, 0.01, 0.25, is_call=True), 2000
        ),
        "bsm_greeks": bench(
            lambda: bsm_greeks(100.0, 105.0, 0.5, 0.03, 0.01, 0.25, is_call=True), 2000
        ),
    }
    for k, v in out["scalar_latency_us"].items():  # type: ignore[union-attr]
        out["scalar_latency_us"][k] = {kk: vv * 1e6 for kk, vv in v.items()}  # type: ignore[index]

    thr: dict[str, dict[str, float]] = {}
    for n in (100, 1_000, 10_000, 100_000):
        for label, lm_scale in (("near-money", 0.3), ("tail-heavy", 3.0)):
            S = np.full(n, 100.0)
            K = 100 * np.exp(rng.uniform(-lm_scale, lm_scale, n))
            T = 10 ** rng.uniform(-2, 0.7, n)
            r = rng.uniform(0, 0.06, n)
            q = rng.uniform(0, 0.03, n)
            v = rng.uniform(0.1, 0.6, n)
            c = rng.random(n) < 0.5
            num = max(1, 20_000 // n)
            args = (S, K, T, r, q, v)
            tp = bench(lambda a=args, c=c: bsm_price(*a, is_call=c), num)  # type: ignore[misc]
            tg = bench(lambda a=args, c=c: bsm_greeks(*a, is_call=c), num)  # type: ignore[misc]
            tn = bench(lambda a=args: naive(*a), num)  # type: ignore[misc]
            thr[f"n={n} {label}"] = {
                "price_Mopt_per_s": n / tp["median_s"] / 1e6,
                "greeks_Mopt_per_s": n / tg["median_s"] / 1e6,
                "naive_textbook_call_Mopt_per_s": n / tn["median_s"] / 1e6,
            }
    out["vectorised_throughput"] = thr

    iv: dict[str, object] = {}
    m = 2000
    K = 100 * np.exp(rng.uniform(-0.4, 0.4, m))
    T = 10 ** rng.uniform(-2, 0.7, m)
    v = rng.uniform(0.08, 0.8, m)
    c = rng.random(m) < 0.5
    prices = bsm_price(100.0, K, T, 0.03, 0.01, v, is_call=c).price
    for meth in IVMethod:
        lat, its, errs = [], [], []
        for i in range(m):
            args = (float(prices[i]), 100.0, float(K[i]), float(T[i]), 0.03, 0.01)
            implied_vol(*args, is_call=bool(c[i]), method=meth)  # warm
            t0 = time.perf_counter()
            res = implied_vol(*args, is_call=bool(c[i]), method=meth)
            lat.append(time.perf_counter() - t0)
            its.append(res.iterations)
            if res.status is IVStatus.SUCCESS:
                errs.append(abs(res.iv - v[i]) / v[i])
        la = np.array(lat) * 1e6
        it = np.array(its)
        iv[meth.value] = {
            "latency_us": {
                "median": float(np.median(la)),
                "p95": float(np.quantile(la, 0.95)),
                "max": float(la.max()),
            },
            "iterations": {
                "median": float(np.median(it)),
                "p95": float(np.quantile(it, 0.95)),
                "max": int(it.max()),
                "histogram": {
                    int(k): int(n_)
                    for k, n_ in zip(*np.unique(it, return_counts=True), strict=True)
                },
            },
            "success_share": len(errs) / m,
            "max_rel_error": float(max(errs)) if errs else math.nan,
        }
    out["iv_near_money_2000"] = iv
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
