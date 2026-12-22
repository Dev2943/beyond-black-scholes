"""Phase 2C: American PDE temporal accuracy -- uniform vs graded vs adaptive (Forsyth-Vetzal)
time grids, on a fixed space grid (time error isolated against a same-grid fine reference).

Config (predefined): configs/phase2/time_stepping.toml. Output: docs/phase2/data/time_stepping.json
    uv run --no-sync python -I scripts/phase2/time_stepping_study.py
Synthetic inputs only. 2 processes.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import sys
import time
import tomllib
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.pricing.fd import FDConfig  # noqa: E402
from amopt.pricing.fd.bsm_pde import build_grid, solve, spot_greeks  # noqa: E402

CFG_PATH = ROOT / "configs" / "phase2" / "time_stepping.toml"
CFG = tomllib.loads(CFG_PATH.read_text())


def _cfg(sched: str, level: int, steps: int | None = None) -> FDConfig:
    base: dict[str, Any] = {"space_steps": CFG["space_nodes_target"]}
    if sched == "be":
        return FDConfig(**base, scheme="be", time_steps=steps or CFG["budgets"][level])
    if sched == "adaptive":
        return FDConfig(
            **base,
            time_grid="adaptive",
            time_steps=CFG["budgets"][0],
            adaptive_dnorm=CFG["adaptive_dnorm"][level],
            adaptive_dt0_rel=CFG["adaptive_dt0_rel"][level],
        )
    return FDConfig(**base, time_grid=sched, time_steps=steps or CFG["budgets"][level])


def run(args: tuple[int, str, int]) -> dict[str, Any]:
    ci, sched, level = args
    c = CFG["case"][ci]
    call = c["right"] == "call"
    cfg = (
        _cfg(sched, level)
        if sched != "reference"
        else FDConfig(space_steps=CFG["space_nodes_target"], time_steps=CFG["reference_steps"])
    )
    grid, why = build_grid(c["S"], c["K"], c["T"], c["r"], c["q"], c["sigma"], cfg)
    assert grid is not None, why
    t0 = time.perf_counter()
    sol, why, st, d = solve(grid, c["K"], c["T"], c["r"], c["q"], c["sigma"], call, True, cfg)
    dt = time.perf_counter() - t0
    assert sol is not None, why
    v, delta, gamma, _ = spot_greeks(grid, sol.values, c["S"])
    steps = d.get("adaptive_steps") or cfg.time_steps
    if sched in ("uniform", "graded", "reference"):
        steps = cfg.time_steps + 2  # + 2: four BE half steps replace two CN steps
    return {
        "case": ci,
        "schedule": sched,
        "level": level,
        "status": st.value,
        "steps": steps,
        "nodes": grid.size,
        "price": v,
        "delta": delta,
        "gamma": gamma,
        "seconds": dt,
    }


def main() -> None:
    jobs = [(ci, "reference", -1) for ci in range(len(CFG["case"]))]
    jobs += [
        (ci, s, lv)
        for ci in range(len(CFG["case"]))
        for s in CFG["schedules"]
        for lv in range(len(CFG["budgets"]))
    ]
    with Pool(2) as pool:
        rows = pool.map(run, jobs, chunksize=1)
    ref = {r["case"]: r for r in rows if r["schedule"] == "reference"}
    for r in rows:
        if r["schedule"] != "reference":
            for g in ("price", "delta", "gamma"):
                r[f"err_{g}"] = r[g] - ref[r["case"]][g]
    out: dict[str, Any] = {
        "manifest": {
            "config_sha256": hashlib.sha256(CFG_PATH.read_bytes()).hexdigest(),
            "uv_lock_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "rows": rows,
    }
    # analysis: observed orders vs steps, steps/runtime to targets
    summary = []
    for ci, c in enumerate(CFG["case"]):
        print(
            f"\n### {c['name']}  (reference price {ref[ci]['price']:.10f}, "
            f"{ref[ci]['nodes']} nodes, {ref[ci]['steps']} steps)"
        )
        for s in CFG["schedules"]:
            sel = sorted(
                (r for r in rows if r["case"] == ci and r["schedule"] == s),
                key=lambda r: r["level"],
            )
            n = np.array([r["steps"] for r in sel], dtype=float)
            row: dict[str, Any] = {"case": ci, "schedule": s, "steps": n.tolist()}
            for g in ("price", "delta", "gamma"):
                e = np.array([abs(r[f"err_{g}"]) for r in sel])
                p = [
                    math.log(e[i] / e[i + 1]) / math.log(n[i + 1] / n[i])
                    if e[i] > 0 and e[i + 1] > 0
                    else math.nan
                    for i in range(len(e) - 1)
                ]
                row[f"err_{g}"] = e.tolist()
                row[f"order_{g}"] = p
                row[f"second_order_{g}"] = bool(
                    all(x >= CFG["criteria"]["second_order_min"] for x in p[-3:])
                )
            secs = np.array([r["seconds"] for r in sel])
            for tgt in CFG["criteria"]["targets"]:
                e = np.array(row["err_price"])
                hit = np.flatnonzero(e <= tgt)
                if hit.size == 0:
                    row[f"steps_to_{tgt:g}"] = None
                    row[f"seconds_to_{tgt:g}"] = None
                    continue
                i = int(hit[0])
                if i == 0:
                    row[f"steps_to_{tgt:g}"], row[f"seconds_to_{tgt:g}"] = n[0], secs[0]
                else:  # log-log interpolation between levels i-1 and i
                    w = (math.log(tgt) - math.log(e[i - 1])) / (math.log(e[i]) - math.log(e[i - 1]))
                    row[f"steps_to_{tgt:g}"] = float(
                        math.exp(math.log(n[i - 1]) + w * math.log(n[i] / n[i - 1]))
                    )
                    row[f"seconds_to_{tgt:g}"] = float(
                        math.exp(math.log(secs[i - 1]) + w * math.log(secs[i] / secs[i - 1]))
                    )
            summary.append(row)
            print(f"{s:9s} steps {[int(x) for x in n]}")
            print(
                f"          price err {[f'{x:.1e}' for x in row['err_price']]}  orders "
                f"{[round(x, 2) for x in row['order_price']]}  "
                f"2nd-order: {row['second_order_price']}"
            )
            print(
                f"          delta err {[f'{x:.1e}' for x in row['err_delta']]}  orders "
                f"{[round(x, 2) for x in row['order_delta']]}"
            )
            print(
                f"          gamma err {[f'{x:.1e}' for x in row['err_gamma']]}  orders "
                f"{[round(x, 2) for x in row['order_gamma']]}"
            )
            print(
                "          to 1e-5: steps",
                row["steps_to_1e-05"],
                "s",
                row["seconds_to_1e-05"],
                "| to 1e-6: steps",
                row["steps_to_1e-06"],
                "s",
                row["seconds_to_1e-06"],
            )
    out["summary"] = summary
    (ROOT / "docs" / "phase2" / "data" / "time_stepping.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
