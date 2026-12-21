"""Phase 1A: finite-difference verification of all five Greeks.

Two independent checks:

1. **Float64 step-size sweep** on amopt's own price function. Central differences with
   relative steps h = 10^-1 ... 10^-12 trace the error curve: truncation O(h^2) for large steps,
   rounding O(eps/h) (first derivatives) or O(eps/h^2) (gamma) for small ones. The best
   error is compared with the theoretical optimum.
2. **High-precision FD** on a 60-digit mpmath price with h = 1e-20. This checks amopt's analytic
   Greeks, *including the sign and unit conventions*, independently of the analytic mpmath
   formulas, which share our derivation.

Writes docs/phase1ab/data/greeks_fd_sweep.csv and prints a JSON summary.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import mpmath as mp

from amopt.pricing.bsm import bsm_greeks, bsm_price
from amopt.validation.mpref import bsm_price_mp

ROOT = Path(__file__).resolve().parents[2]
EPS = 2.220446049250313e-16

POINTS = {
    "ATM 1y q=2%": (100, 100, 1.0, 0.05, 0.02, 0.2),
    "ITM call 6m": (100, 80, 0.5, 0.03, 0.0, 0.25),
    "OTM 3m": (100, 125, 0.25, 0.03, 0.01, 0.3),
    "short 1w": (100, 102, 7 / 365, 0.04, 0.0, 0.35),
    "long 10y": (100, 90, 10.0, 0.02, 0.03, 0.15),
    "high vol": (100, 100, 1.0, 0.01, 0.0, 2.0),
    "negative rates": (100, 105, 2.0, -0.01, -0.005, 0.18),
    "deep OTM wing": (100, 160, 0.5, 0.02, 0.0, 0.2),
}
IDX = {"S": 0, "sigma": 5, "T": 2, "r": 3}
GREEK_ARG = {"delta": "S", "gamma": "S", "vega": "sigma", "theta": "T", "rho": "r"}


def _bump(args: tuple[float, ...], key: str, h: float) -> tuple[float, ...]:
    a = list(args)
    a[IDX[key]] += h
    return tuple(a)


def fd_float(args: tuple[float, ...], call: bool, greek: str, rel: float) -> float:
    key = GREEK_ARG[greek]
    base = args[IDX[key]]
    h = rel * max(abs(base), 1.0 if key == "r" else abs(base))

    def V(a: tuple[float, ...]) -> float:
        return float(bsm_price(*a, is_call=call).price)

    if greek == "gamma":
        return (V(_bump(args, key, h)) - 2 * V(args) + V(_bump(args, key, -h))) / (h * h)
    d = (V(_bump(args, key, h)) - V(_bump(args, key, -h))) / (2 * h)
    return -d if greek == "theta" else d


def fd_mp(args: tuple[float, ...], call: bool, greek: str) -> mp.mpf:
    key = GREEK_ARG[greek]
    with mp.workdps(80):
        h = mp.mpf("1e-20")

        def V(a: tuple[mp.mpf, ...]) -> mp.mpf:
            return bsm_price_mp(*a, call, dps=80)

        a0 = tuple(mp.mpf(x) for x in args)
        up = list(a0)
        dn = list(a0)
        up[IDX[key]] += h
        dn[IDX[key]] -= h
        if greek == "gamma":
            return (V(tuple(up)) - 2 * V(a0) + V(tuple(dn))) / (h * h)
        d = (V(tuple(up)) - V(tuple(dn))) / (2 * h)
        return -d if greek == "theta" else d


def main() -> None:
    rows = []
    summary: dict[str, dict[str, dict[str, float]]] = {}
    steps = [10.0**-k for k in range(1, 13)]
    for name, args in POINTS.items():
        for call in (True, False):
            g = bsm_greeks(*args, is_call=call)
            for greek in GREEK_ARG:
                analytic = float(getattr(g, greek))
                errs = []
                for h in steps:
                    fd = fd_float(args, call, greek, h)
                    e = abs(fd - analytic) / max(abs(analytic), 1e-300)
                    errs.append((h, e))
                    rows.append(
                        {
                            "point": name,
                            "right": "C" if call else "P",
                            "greek": greek,
                            "rel_step": h,
                            "fd": fd,
                            "analytic": analytic,
                            "rel_error": e,
                        }
                    )
                best_h, best_e = min(errs, key=lambda t: t[1])
                mp_fd = fd_mp(args, call, greek)
                mp_err = float(abs(mp.mpf(analytic) - mp_fd) / abs(mp_fd))
                summary.setdefault(name + (" C" if call else " P"), {})[greek] = {
                    "best_rel_error_float_fd": best_e,
                    "best_rel_step": best_h,
                    "rel_error_vs_mp_fd": mp_err,
                }
    out = ROOT / "docs" / "phase1ab" / "data" / "greeks_fd_sweep.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    worst = {
        greek: {
            "worst_best_float_fd": max(
                v[greek]["best_rel_error_float_fd"] for v in summary.values()
            ),
            "worst_vs_mp_fd": max(v[greek]["rel_error_vs_mp_fd"] for v in summary.values()),
        }
        for greek in GREEK_ARG
    }
    theory = {
        "first_derivative_optimum ~ (eps)^(2/3)": EPS ** (2 / 3),
        "second_derivative_optimum ~ (eps)^(1/2)": math.sqrt(EPS),
    }
    print(json.dumps({"worst": worst, "theory": theory, "per_point": summary}, indent=1))


if __name__ == "__main__":
    main()
