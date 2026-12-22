"""Independent value of the Longstaff-Schwartz (2001) Table 1 case as a *discrete-exercise*
(Bermudan) put: S = 36, K = 40, T = 1, r = 0.06, q = 0, sigma = 0.20, exercise at t = j/50,
j = 1..50 (50 opportunities per year, as the reviewer's transcription of the table notes states).
Whether exercise at t = 0 is allowed does not matter here (immediate value 4 < continuation).

Two independent lattices (synthetic inputs):
- Leisen-Reimer (amopt lr_params; odd n), exercise only on nodes at the exercise dates;
- CRR exact probability, n a multiple of 50.
Each is extrapolated in n. Writes docs/phase1d/results/bermudan_ls.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.pricing.lattice.crr import lattice_params  # noqa: E402
from amopt.pricing.lattice.lr import lr_params  # noqa: E402

S, K, T, R, Q, V = 36.0, 40.0, 1.0, 0.06, 0.0, 0.2
DATES = 50


def bermudan(log_u: float, log_d: float, pu: float, disc: float, n: int,
             ex_steps: set[int]) -> float:  # fmt: skip
    j = np.arange(n + 1)
    vals = np.maximum(K - S * np.exp(j * log_u + (n - j) * log_d), 0.0)
    for i in range(n - 1, -1, -1):
        vals = disc * (pu * vals[1:] + (1.0 - pu) * vals[:-1])
        if i in ex_steps:
            jj = np.arange(i + 1)
            vals = np.maximum(vals, K - S * np.exp(jj * log_u + (i - jj) * log_d))
    return float(vals[0])


def crr(n: int) -> float:
    lp = lattice_params(T, R, Q, V, n)
    k = n // DATES
    return bermudan(lp.a, -lp.a, lp.p_up, lp.disc, n, {k * m for m in range(1, DATES + 1)})


def lr(n: int) -> float:
    """Exercise dates j/50 fall on steps round(j n / 50) (exact only when 50 | n, impossible
    for odd n); the nearest step is used and the mismatch shrinks as 1/n."""
    p = lr_params(S, K, T, R, Q, V, n)
    ex = {round(m * n / DATES) for m in range(1, DATES + 1)}
    return bermudan(p.log_u, p.log_d, p.p, p.disc, n, ex)


def main() -> None:
    out: dict[str, object] = {}
    cs = {n: crr(n) for n in (5000, 10000, 20000, 20050, 40000, 40050)}
    avg20 = 0.5 * (cs[20000] + cs[20050])
    avg40 = 0.5 * (cs[40000] + cs[40050])
    out["crr"] = cs
    out["crr_pair_avg_20000"] = avg20
    out["crr_pair_avg_40000"] = avg40
    out["crr_richardson"] = 2 * avg40 - avg20
    ls = {n: lr(n) for n in (10001, 20001, 40001)}
    out["lr"] = ls
    out["lr_richardson_first_order"] = (40001 * ls[40001] - 20001 * ls[20001]) / 20000
    for k_, v_ in out.items():
        print(k_, v_)
    (ROOT / "docs" / "phase1d" / "results" / "bermudan_ls.json").write_text(
        json.dumps(out, indent=1, default=str)
    )


if __name__ == "__main__":
    main()
