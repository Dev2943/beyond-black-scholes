"""Phase 1B regression: the old bsm-pricer IV solvers vs amopt's, on correctly rounded prices.

The old project is imported read-only from --old (default ../bsm-pricer).
- Bytecode writing is disabled.
- SHA-256 hashes of its .py files are taken before and after the run.
- The run aborts if any hash changed.

Prices are 60-digit mpmath values rounded once to float64. With r and q as given and the old
model's q = 0 restriction, the true sigma is therefore known exactly.

Outputs:
- docs/phase1ab/data/iv_regression_cases.csv (the curated regression table);
- docs/phase1ab/data/iv_recovery_grid.csv (the broad grid);
- a summary JSON on stdout.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

from amopt.pricing.iv import IVStatus, implied_vol
from amopt.validation.mpref import bsm_mp

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "phase1ab" / "data"


def _hashes(path: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(path.glob("*.py"))}


def _old_solver(old: Path) -> tuple[Any, Any, Any]:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(old))
    iv = importlib.import_module("implied_vol")
    bs = importlib.import_module("black_scholes")
    return iv.implied_vol_newton, iv.implied_vol_bisection, bs.OptionType


def _run_old(fn: Any, price: float, S: float, K: float, T: float, r: float, ot: Any) -> str | float:
    try:
        return float(fn(price, S, K, T, r, ot))
    except Exception as exc:  # the old code signals failure by raising
        return f"{type(exc).__name__}"


def _row(
    case: str, S: float, K: float, T: float, r: float, v: float, call: bool, old: Any
) -> dict[str, Any]:
    newton, bisect, OT = old
    m = bsm_mp(S, K, T, r, 0.0, v, call)
    price = float(m.price)
    ot = OT.CALL if call else OT.PUT
    o_n = _run_old(newton, price, S, K, T, r, ot)
    o_b = _run_old(bisect, price, S, K, T, r, ot)
    res = implied_vol(price, S, K, T, r, 0.0, is_call=call)
    err = abs(res.iv - v) / v if res.status is IVStatus.SUCCESS else math.nan
    return {
        "case": case,
        "S": S,
        "K": K,
        "T": T,
        "r": r,
        "right": "C" if call else "P",
        "true_vol": v,
        "price": price,
        "old_newton": o_n,
        "old_bisection": o_b,
        "new_iv": res.iv,
        "new_status": res.status.value,
        "recovery_rel_error": err,
        "new_rel_uncertainty": res.sigma_rel_uncertainty,
        "residual": res.residual,
        "vega": float(m.vega),
        "iterations": res.iterations,
        "reason": res.reason,
    }


CASES: list[tuple[str, float, float, float, float, float, bool]] = [
    # Phase 0 bug reproductions (docs/phase0/01-bs-audit.md, bug 1)
    ("P0 bug: premium 3.0e-9", 100, 260, 0.1, 0.0, 0.5, True),
    ("P0 bug: premium 7.0e-12", 100, 300, 0.1, 0.0, 0.5, True),
    ("P0 bug: premium 2.4e-13", 100, 200, 0.1, 0.0, 0.3, True),
    ("tiny premium 2e-26", 100, 160, 0.05, 0.0, 0.2, True),
    ("tiny premium 1e-157", 100, 600, 0.05, 0.0, 0.3, True),
    ("deep OTM put", 100, 40, 0.25, 0.03, 0.25, False),
    ("ATM 1y", 100, 100, 1.0, 0.05, 0.2, True),
    ("deep ITM call, TV visible", 100, 70, 1.0, 0.05, 0.3, True),
    ("deep ITM call, TV lost", 100, 10, 1.0, 0.05, 0.2, True),
    ("near expiry 1h", 100, 101, 1 / 8760, 0.05, 0.4, True),
    ("near expiry 1min, OTM", 100, 100.5, 1 / 525600, 0.05, 0.3, True),
    ("low vol 0.5%", 100, 102, 0.5, 0.01, 0.005, True),
    ("high vol 300%", 100, 100, 1.0, 0.0, 3.0, True),
    ("high vol 600% long-dated", 100, 100, 10.0, 0.0, 6.0, True),
    ("negative rate put", 100, 95, 2.0, -0.01, 0.15, False),
    ("near lower bound (vol 1e-4)", 100, 90, 1.0, 0.05, 1e-4, True),
]


def _grid(old: Any) -> list[dict[str, Any]]:
    rows = []
    for lm in (-3.0, -1.5, -0.7, -0.3, -0.1, 0.0, 0.1, 0.3, 0.7, 1.5, 3.0):
        for T in (1 / 365, 0.02, 0.1, 0.5, 2.0, 10.0):
            for v in (0.01, 0.05, 0.15, 0.4, 1.0, 3.0):
                for call in (True, False):
                    K = 100.0 * math.exp(lm)
                    rows.append(_row("grid", 100.0, K, T, 0.03, v, call, old))
    return rows


def _summ(rows: list[dict[str, Any]]) -> dict[str, Any]:
    st = [r["new_status"] for r in rows]
    succ = [r for r in rows if r["new_status"] == "SUCCESS"]
    false_success = [
        r
        for r in succ
        if r["recovery_rel_error"] > 2 * r["new_rel_uncertainty"] + 4 * 2.220446049250313e-16
    ]

    def old_bad(key: str) -> tuple[int, int]:
        silent = raised = 0
        for r in rows:
            o = r[key]
            if isinstance(o, str):
                raised += 1
            elif abs(o - r["true_vol"]) / r["true_vol"] > 1e-6:
                silent += 1
        return silent, raised

    errs = np.array([r["recovery_rel_error"] for r in succ])
    return {
        "n": len(rows),
        "status_counts": {s: st.count(s) for s in sorted(set(st))},
        "false_success": len(false_success),
        "success_rel_error": {
            "max": float(errs.max()) if errs.size else None,
            "p99": float(np.quantile(errs, 0.99)) if errs.size else None,
            "p95": float(np.quantile(errs, 0.95)) if errs.size else None,
            "median": float(np.median(errs)) if errs.size else None,
        },
        "old_newton_wrong_silently_gt_1e-6": old_bad("old_newton")[0],
        "old_newton_raised": old_bad("old_newton")[1],
        "old_bisection_wrong_silently_gt_1e-6": old_bad("old_bisection")[0],
        "old_bisection_raised": old_bad("old_bisection")[1],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", type=Path, default=ROOT.parent / "bsm-pricer")
    a = ap.parse_args()
    before = _hashes(a.old)
    commit = subprocess.run(
        ["git", "-C", str(a.old), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    old = _old_solver(a.old)
    cases = [_row(*c, old=old) for c in CASES]
    grid = _grid(old)
    after = _hashes(a.old)
    if before != after:
        raise SystemExit("old project files changed during the run - aborting")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("iv_regression_cases.csv", cases), ("iv_recovery_grid.csv", grid)):
        with (OUT / name).open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(
        json.dumps(
            {
                "old_commit": commit,
                "old_files_unchanged": True,
                "old_file_sha256": before,
                "cases": _summ(cases),
                "grid": _summ(grid),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
