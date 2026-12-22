"""Supplementary (post hoc, labelled as such): how accurate is the predefined time-stepping
reference (uniform CN-R4, 40000 steps)? Compare it with graded CN-R4 at 40000 and 80000 steps and
adaptive at dnorm 0.003 on the same space grid; re-score the stored study rows against the graded
80000-step reference. Writes docs/phase2/data/time_stepping_reference_check.json."""

from __future__ import annotations

import json
import math
import sys
import tomllib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.pricing.fd import FDConfig  # noqa: E402
from amopt.pricing.fd.bsm_pde import build_grid, solve, spot_greeks  # noqa: E402

CFG = tomllib.loads((ROOT / "configs" / "phase2" / "time_stepping.toml").read_text())
DATA = json.loads((ROOT / "docs" / "phase2" / "data" / "time_stepping.json").read_text())


def price(c: dict[str, float | str], cfg: FDConfig) -> tuple[float, float, float]:
    call = c["right"] == "call"
    S, K, T, r, q, v = (float(c[k]) for k in ("S", "K", "T", "r", "q", "sigma"))
    grid, _ = build_grid(S, K, T, r, q, v, cfg)
    assert grid is not None
    sol, why, _, _ = solve(grid, K, T, r, q, v, call, True, cfg)
    assert sol is not None, why
    val, d, g, _ = spot_greeks(grid, sol.values, S)
    return val, d, g


def main() -> None:
    nodes = CFG["space_nodes_target"]
    out = []
    for ci, c in enumerate(CFG["case"]):
        u40 = price(c, FDConfig(space_steps=nodes, time_steps=40000))
        g40 = price(c, FDConfig(space_steps=nodes, time_steps=40000, time_grid="graded"))
        g80 = price(c, FDConfig(space_steps=nodes, time_steps=80000, time_grid="graded"))
        ad = price(
            c,
            FDConfig(
                space_steps=nodes, time_grid="adaptive", adaptive_dnorm=0.003, adaptive_dt0_rel=1e-6
            ),
        )
        rec = {
            "case": ci,
            "uniform40000": u40,
            "graded40000": g40,
            "graded80000": g80,
            "adaptive0.003": ad,
            "ref_uncertainty_price": abs(g80[0] - g40[0]),
            "predefined_ref_error_price": u40[0] - g80[0],
        }
        print(c["name"])
        print(
            f"   price  uniform40k {u40[0]:.11f}  graded40k {g40[0]:.11f}  graded80k "
            f"{g80[0]:.11f}  adaptive {ad[0]:.11f}"
        )
        print(
            f"   uniform40k - graded80k = {u40[0] - g80[0]:+.2e}; graded40k - graded80k = "
            f"{g40[0] - g80[0]:+.2e}; adaptive - graded80k = {ad[0] - g80[0]:+.2e}"
        )
        # re-score
        for s in CFG["schedules"]:
            sel = sorted(
                (r for r in DATA["rows"] if r["case"] == ci and r["schedule"] == s),
                key=lambda r: r["level"],
            )
            e = np.array([abs(r["price"] - g80[0]) for r in sel])
            n = np.array([r["steps"] for r in sel], dtype=float)
            p = [math.log(e[i] / e[i + 1]) / math.log(n[i + 1] / n[i]) for i in range(len(e) - 1)]
            rec[f"rescored_{s}"] = {"steps": n.tolist(), "err_price": e.tolist(), "orders": p}
            print(
                f"   {s:9s} rescored price err {[f'{x:.1e}' for x in e]} orders "
                f"{[round(x, 2) for x in p]}"
            )
        out.append(rec)
    (ROOT / "docs" / "phase2" / "data" / "time_stepping_reference_check.json").write_text(
        json.dumps(out, indent=1)
    )


if __name__ == "__main__":
    main()
