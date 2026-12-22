"""Phase 2: reproduce Longstaff & Schwartz (2001) Table 1 (Bermudan puts, 50 exercise dates per
year) with two amopt lattices. Protocol predefined in configs/phase2/ls_table1.toml.
Output: docs/phase2/data/ls_table1.json and a printed table. Synthetic computation only.
    uv run --no-sync python -I scripts/phase2/ls_table1_reproduce.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import tomllib
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.pricing.bsm import bsm_price  # noqa: E402
from amopt.pricing.lattice.crr import lattice_params  # noqa: E402
from amopt.pricing.lattice.lr import lr_params  # noqa: E402

CFG_PATH = ROOT / "configs" / "phase2" / "ls_table1.toml"
CFG = tomllib.loads(CFG_PATH.read_text())
K, R = CFG["K"], CFG["r"]


def bermudan(
    S: float, log_u: float, log_d: float, pu: float, disc: float, n: int, ex_steps: set[int]
) -> float:
    j = np.arange(n + 1)
    vals = np.maximum(K - S * np.exp(j * log_u + (n - j) * log_d), 0.0)
    for i in range(n - 1, -1, -1):
        vals = disc * (pu * vals[1:] + (1.0 - pu) * vals[:-1])
        if i in ex_steps:
            jj = np.arange(i + 1)
            vals = np.maximum(vals, K - S * np.exp(jj * log_u + (i - jj) * log_d))
    return float(vals[0])


def job(args: tuple[str, float, float, float, int]) -> float:
    kind, S, V, T, n = args
    dates = round(CFG["dates_per_year"] * T)
    if kind == "crr":
        lp = lattice_params(T, R, 0.0, V, n)
        k = n // dates
        return bermudan(S, lp.a, -lp.a, lp.p_up, lp.disc, n, {k * m for m in range(1, dates + 1)})
    p = lr_params(S, K, T, R, 0.0, V, n)
    ex = {round(m * n / dates) for m in range(1, dates + 1)}
    return bermudan(S, p.log_u, p.log_d, p.p, p.disc, n, ex)


def main() -> None:
    jobs = []
    for S, V, T, *_ in CFG["rows"]:
        dates = round(CFG["dates_per_year"] * T)
        for n in (20000 * T, 40000 * T):
            jobs += [("crr", S, V, T, int(n)), ("crr", S, V, T, int(n) + dates)]
        jobs += [("lr", S, V, T, int(20000 * T) + 1), ("lr", S, V, T, int(40000 * T) + 1)]
    with Pool(2) as pool:
        vals = dict(zip(jobs, pool.map(job, jobs), strict=True))
    out = []
    print(
        "| S | sigma | T | printed FD | CRR extrap | LR extrap | CRR - FD | CRR - LR | "
        "Euro printed | Euro amopt | LSM - CRR (s.e.) | status |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for S, V, T, fd, eu, lsm, se in CFG["rows"]:
        dates = round(CFG["dates_per_year"] * T)
        n1, n2 = int(20000 * T), int(40000 * T)
        a1 = 0.5 * (vals[("crr", S, V, T, n1)] + vals[("crr", S, V, T, n1 + dates)])
        a2 = 0.5 * (vals[("crr", S, V, T, n2)] + vals[("crr", S, V, T, n2 + dates)])
        crr = 2 * a2 - a1
        l1, l2 = vals[("lr", S, V, T, n1 + 1)], vals[("lr", S, V, T, n2 + 1)]
        lr = ((n2 + 1) * l2 - (n1 + 1) * l1) / (n2 - n1)
        euro = float(bsm_price(S, K, T, R, 0.0, V, is_call=False).price)
        ok = abs(crr - fd) <= 5e-4 and abs(crr - lr) <= 1e-4
        status = "independently_reproduced" if ok else "provisional"
        rec = {
            "S": S,
            "sigma": V,
            "T": T,
            "fd_printed": fd,
            "euro_printed": eu,
            "lsm": lsm,
            "lsm_se": se,
            "crr_extrap": crr,
            "lr_extrap": lr,
            "crr_pair_avg": [a1, a2],
            "lr_raw": [l1, l2],
            "euro_amopt": euro,
            "status": status,
        }
        out.append(rec)
        print(
            f"| {S} | {V} | {T} | {fd:.3f} | {crr:.6f} | {lr:.6f} | {crr - fd:+.1e} | "
            f"{crr - lr:+.1e} | {eu:.3f} | {euro:.4f} | {(lsm - crr) / se:+.2f} | {status} |"
        )
    n_ok = sum(r["status"] == "independently_reproduced" for r in out)
    n_eu = sum(abs(r["euro_amopt"] - r["euro_printed"]) <= 5e-4 for r in out)
    print(
        f"\nreproduced within rounding: {n_ok}/{len(out)}; European column within 5e-4: "
        f"{n_eu}/{len(out)}"
    )
    (ROOT / "docs" / "phase2" / "data" / "ls_table1.json").write_text(
        json.dumps(
            {"config_sha256": hashlib.sha256(CFG_PATH.read_bytes()).hexdigest(), "rows": out},
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
