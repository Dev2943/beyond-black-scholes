"""Leisen-Reimer studies: moneyness/maturity regimes, LR vs CRR vs BSM, American orders,
runtime and memory (synthetic inputs only).

    uv run --no-sync python -I scripts/phase1d/lr_studies.py
"""

from __future__ import annotations

import itertools
import json
import math
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.pricing.bsm import bsm_price  # noqa: E402
from amopt.pricing.contracts import MarketState, VanillaContract  # noqa: E402
from amopt.pricing.fd import FDConfig, FDEngine  # noqa: E402
from amopt.pricing.lattice import CRRConfig, CRREngine  # noqa: E402
from amopt.pricing.lattice.lr import LRConfig, LREngine  # noqa: E402

OUT: dict[str, Any] = {}
S, R, Q, V = 100.0, 0.05, 0.02, 0.25


def european_regimes() -> None:
    rows = []
    for T in (0.1, 1.0, 5.0):
        for K in (80.0, 100.0, 120.0):
            c = VanillaContract.of("put", "european", K, T)
            st = MarketState(S, R, Q, V)
            ref = float(bsm_price(S, K, T, R, Q, V, is_call=False).price)
            lr = [LREngine(LRConfig(steps=n)).price(c, st).value - ref for n in (101, 401, 1601)]
            crr = [CRREngine(CRRConfig(steps=n)).price(c, st).value - ref for n in (100, 400, 1600)]
            o = [math.log2(abs(a / b)) / 2 for a, b in itertools.pairwise(lr)]
            rows.append([T, K, *lr, *(round(x, 2) for x in o), *crr])
    OUT["european_regimes"] = rows
    print("| T | K | LR err n=101 | 401 | 1601 | order(101->401) | order(401->1601) |"
          " CRR err n=100 | 400 | 1600 |")  # fmt: skip
    print("|---|---|---|---|---|---|---|---|---|---|")
    for rw in rows:
        print("| " + " | ".join(f"{x:.3e}" if isinstance(x, float) and abs(x) < 1e-2 and x
                                else str(x) for x in rw) + " |")  # fmt: skip


def american_regimes() -> None:
    rows = []
    for T in (0.25, 1.0, 3.0):
        for K in (90.0, 100.0, 110.0):
            c = VanillaContract.of("put", "american", K, T)
            st = MarketState(S, R, Q, V)
            ns = (201, 401, 801, 1601, 3201)
            vals = [LREngine(LRConfig(steps=n, european_twin=False)).price(c, st).value for n in ns]
            d = [b - a for a, b in itertools.pairwise(vals)]
            o = [math.log2(abs(d[i] / d[i + 1])) for i in range(len(d) - 1)]
            mono = all(x > 0 for x in d) or all(x < 0 for x in d)
            rows.append([T, K, vals[-1], *(round(x, 2) for x in o), mono])
    OUT["american_regimes"] = rows
    print("\n| T | K | LR n=3201 | order | order | order | monotone |")
    print("|---|---|---|---|---|---|---|")
    for rw in rows:
        print("| " + " | ".join(str(x) for x in rw) + " |")


def performance() -> None:
    rows = []
    c = VanillaContract.of("put", "american", 40.0, 1.0)
    st = MarketState(36.0, 0.06, 0.0, 0.2)
    D = math.log(40.0 / 36.0)
    cases: list[tuple[str, Any]] = []
    for n in (1001, 4001, 16001):
        cases.append((f"LR n={n}", LREngine(LRConfig(steps=n, european_twin=False))))
        cases.append((f"CRR n={n - 1}", CRREngine(CRRConfig(steps=n - 1, european_twin=False))))
    for m in (64, 128, 256):
        cases.append(
            (f"PDE m={m}, M={10 * m}", FDEngine(FDConfig(log_step=D / m, time_steps=10 * m)))
        )
    for label, eng in cases:
        eng.price(c, st)  # warm
        t0 = time.perf_counter()
        res = eng.price(c, st)
        val = res.value
        dt = time.perf_counter() - t0
        if "nodes" in res.diagnostics:
            label = f"{label}, nodes={res.diagnostics['nodes']}"
        tracemalloc.start()
        eng.price(c, st)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rows.append([label, val, val - 4.486674, f"{dt * 1e3:.1f} ms", f"{peak / 1e6:.2f} MB"])
    OUT["performance"] = rows
    print("\n| engine | value | error vs 4.486674 | time | peak traced memory |")
    print("|---|---|---|---|---|")
    for rw in rows:
        print(f"| {rw[0]} | {rw[1]:.8f} | {rw[2]:+.2e} | {rw[3]} | {rw[4]} |")


def main() -> None:
    european_regimes()
    american_regimes()
    performance()
    (ROOT / "docs" / "phase1d" / "results" / "lr_studies.json").write_text(
        json.dumps(OUT, indent=1, default=str)
    )


if __name__ == "__main__":
    main()
