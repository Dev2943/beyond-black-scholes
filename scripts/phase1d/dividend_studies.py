"""Convergence of the FD engine with discrete cash dividends (ADR-0014 item 8), synthetic.

    uv run --no-sync python -I scripts/phase1d/dividend_studies.py

Joint refinement N = M; successive differences and observed orders, with the Rannacher
restart after each ex-date (default) and without it (monkeypatched schedule, study only).
"""

from __future__ import annotations

import itertools
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import amopt.pricing.fd.bsm_pde as pde  # noqa: E402
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract  # noqa: E402
from amopt.pricing.fd import FDConfig, FDEngine  # noqa: E402

DIVS = (CashDividend(110 / 365, 2.0), CashDividend(292 / 365, 2.0))
ST = MarketState(100.0, 0.05, 0.0, 0.25, DIVS)
NS = (250, 500, 1000, 2000, 4000)


def _no_restart(T: float, cfg: FDConfig, div_taus: list[float],
                counts: tuple[int, ...] | None = None) -> Any:  # fmt: skip
    marks = [0.0, *sorted(div_taus), T]
    steps: list[tuple[float, float]] = []
    jumps: dict[int, int] = {}
    order = sorted(range(len(div_taus)), key=lambda i: div_taus[i])
    used: list[int] = []
    n_min = 8 if div_taus else 1  # same minimum as the engine
    for seg, (a, b) in enumerate(itertools.pairwise(marks)):
        n = counts[seg] if counts is not None else max(n_min, round(cfg.time_steps * (b - a) / T))
        used.append(n)
        k = (b - a) / n
        if seg == 0:
            R = min(cfg.rannacher_half_steps // 2, n)
            steps += [(0.5 * k, 1.0)] * (2 * R) + [(k, 0.5)] * (n - R)
        else:
            steps += [(k, 0.5)] * n
        if seg < len(order):
            jumps[len(steps) - 1] = order[seg]
    return steps, jumps, tuple(used)


def run(label: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for right, ex in (("call", "european"), ("put", "european"), ("call", "american"),
                      ("put", "american")):  # fmt: skip
        c = VanillaContract.of(right, ex, 100.0, 1.0)
        vals, gam = [], []
        for n in NS:
            p = FDEngine(FDConfig(space_steps=n, time_steps=n, greeks=True)).price(c, ST)
            vals.append(p.value)
            gam.append(p.greeks.gamma if p.greeks else math.nan)
        dv = [b - a for a, b in itertools.pairwise(vals)]
        dg = [b - a for a, b in itertools.pairwise(gam)]
        ov = [math.log2(abs(dv[i] / dv[i + 1])) for i in range(len(dv) - 1)]
        og = [math.log2(abs(dg[i] / dg[i + 1])) if dg[i + 1] else None for i in range(len(dg) - 1)]
        out[f"{right} {ex}"] = {
            "values": vals,
            "value_orders": ov,
            "gamma": gam,
            "gamma_orders": og,
        }
        print(
            f"{label:11s} {right:4s} {ex:8s} V(4000)={vals[-1]:.8f} value orders "
            f"{[round(x, 2) for x in ov]} gamma orders "
            f"{[round(x, 2) if x is not None else None for x in og]}"
        )
    return out


def main() -> None:
    res = {"restart": run("restart")}
    orig = pde._schedule
    pde._schedule = _no_restart  # type: ignore[assignment]
    try:
        res["no_restart"] = run("no restart")
    finally:
        pde._schedule = orig
    out = ROOT / "docs" / "phase1d" / "results" / "dividend_studies.json"
    out.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
