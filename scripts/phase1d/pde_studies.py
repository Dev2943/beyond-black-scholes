"""Phase 1D convergence, stability and cross-method studies (synthetic inputs only).

Writes docs/phase1d/results/pde_studies.json and prints the tables used in
docs/phase1d/convergence-report.md. Deterministic; run with
    uv run --no-sync python -I scripts/phase1d/pde_studies.py
"""

from __future__ import annotations

import itertools
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.pricing.bsm import bsm_greeks, bsm_price  # noqa: E402
from amopt.pricing.contracts import MarketState, VanillaContract  # noqa: E402
from amopt.pricing.fd import FDConfig, FDEngine  # noqa: E402
from amopt.pricing.lattice import CRRConfig, CRREngine  # noqa: E402
from amopt.pricing.lattice.lr import LRConfig, LREngine  # noqa: E402

OUT = ROOT / "docs" / "phase1d" / "results"
RESULTS: dict[str, Any] = {}


def fd(right: str, ex: str, S: float, K: float, T: float, r: float, q: float, v: float,
       **kw: Any) -> Any:  # fmt: skip
    return FDEngine(FDConfig(**kw)).price(
        VanillaContract.of(right, ex, K, T), MarketState(S, r, q, v)
    )


def orders(errs: list[float]) -> list[float | None]:
    out: list[float | None] = []
    for a, b in itertools.pairwise(errs):
        out.append(math.log2(abs(a) / abs(b)) if a and b else None)
    return out


def table(title: str, header: list[str], rows: list[list[Any]]) -> None:
    print(f"\n### {title}\n")
    print("| " + " | ".join(header) + " |")
    print("|" + "---|" * len(header))
    for row in rows:
        cells = [f"{c:.3e}" if isinstance(c, float) and (abs(c) < 1e-2 or abs(c) > 1e4) and c != 0
                 else f"{c:.6g}" if isinstance(c, float) else str(c) for c in row]  # fmt: skip
        print("| " + " | ".join(cells) + " |")


# --------------------------------------------------------------------------- European
def european_studies() -> None:
    S, K, T, r, q, v = 100.0, 100.0, 1.0, 0.05, 0.02, 0.25  # kink at the spot node: worst case
    ex = {k: float(getattr(bsm_greeks(S, K, T, r, q, v, is_call=False), k))
          for k in ("delta", "gamma", "theta")}  # fmt: skip
    ex["value"] = float(bsm_price(S, K, T, r, q, v, is_call=False).price)
    res: dict[str, Any] = {"case": [S, K, T, r, q, v, "put"], "exact": ex}
    # time convergence at fixed space (h = 0.0025): errors against a fine-time solution on the
    # same x grid (CN R4, M = 12800), so the spatial error (~1.2e-4 in V) is excluded.
    ref = fd("put", "european", S, K, T, r, q, v, log_step=0.0025, time_steps=12800, greeks=True)
    rt = {"value": ref.value, **{g: getattr(ref.greeks, g) for g in ("delta", "gamma", "theta")}}
    res["time_reference_same_grid"] = rt
    rows = []
    for label, kw in [("BE", {"scheme": "be"}), ("CN R0", {"rannacher_half_steps": 0}),
                      ("CN R2", {"rannacher_half_steps": 2}),
                      ("CN R4", {"rannacher_half_steps": 4})]:  # fmt: skip
        errs: dict[str, list[float]] = {"value": [], "delta": [], "gamma": [], "theta": []}
        for M in (25, 50, 100, 200, 400):
            p = fd("put", "european", S, K, T, r, q, v, log_step=0.0025, time_steps=M,
                   greeks=True, **kw)  # fmt: skip
            errs["value"].append(p.value - rt["value"])
            for g in ("delta", "gamma", "theta"):
                errs[g].append(getattr(p.greeks, g) - rt[g])
        res[f"time_{label}"] = errs
        for g, e in errs.items():
            o = orders(e)
            rows.append([label, g, *e, *(f"{x:.2f}" if x is not None else "-" for x in o)])
    table(
        "European put ATM, time convergence at h = 0.0025 (errors vs same-grid M = 12800; orders)",
        ["scheme", "qty", "M=25", "50", "100", "200", "400", "p1", "p2", "p3", "p4"],
        rows,
    )
    # space convergence at fine time (CN R4, M = 2000)
    rows = []
    errs = {"value": [], "delta": [], "gamma": []}
    for h in (0.04, 0.02, 0.01, 0.005, 0.0025):
        p = fd("put", "european", S, K, T, r, q, v, log_step=h, time_steps=2000, greeks=True)
        errs["value"].append(p.value - ex["value"])
        errs["delta"].append(p.greeks.delta - ex["delta"])
        errs["gamma"].append(p.greeks.gamma - ex["gamma"])
    res["space"] = errs
    for g, e in errs.items():
        rows.append([g, *e, *(f"{x:.2f}" for x in orders(e))])
    table(
        "European put ATM, space convergence (CN R4, M = 2000; h = 0.04..0.0025)",
        ["qty", "h=.04", ".02", ".01", ".005", ".0025", "p1", "p2", "p3", "p4"],
        rows,
    )
    # domain
    rows = []
    for sd in (3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        p = fd("put", "european", S, K, T, r, q, v, log_step=0.005, time_steps=1000, domain_sd=sd)
        rows.append([sd, p.value - ex["value"], p.diagnostics["s_min"], p.diagnostics["s_max"]])
    res["domain"] = rows
    table(
        "European put ATM, domain study (h = 0.005, M = 1000)",
        ["domain_sd", "error", "S_min", "S_max"],
        rows,
    )
    RESULTS["european"] = res


# --------------------------------------------------------------------------- American put
AP = (36.0, 40.0, 1.0, 0.06, 0.0, 0.2)


def american_studies() -> None:
    S, K, T, r, q, v = AP
    D = math.log(K / S)
    res: dict[str, Any] = {"case": [*AP, "put"]}
    # joint refinement: h = D/m, M = 10 m (both halve together), CN R4
    rows, vals = [], []
    for m in (8, 16, 32, 64, 128, 256):
        t0 = time.perf_counter()
        p = fd("put", "american", S, K, T, r, q, v, log_step=D / m, time_steps=10 * m)
        dt = time.perf_counter() - t0
        d = p.diagnostics
        vals.append(p.value)
        rows.append([m, d["nodes"], 10 * m, p.value, d["pi_iterations_mean"],
                     d["pi_iterations_max"], d["complementarity_residual_max"],
                     d["m_matrix_margin"], f"{dt:.2f}s"])  # fmt: skip
    diffs = [b - a for a, b in itertools.pairwise(vals)]
    ratios = [diffs[i] / diffs[i + 1] for i in range(len(diffs) - 1)]
    p_obs = math.log2(ratios[-1])
    rich = vals[-1] + diffs[-1] / (2**p_obs - 1)
    res["joint"] = {"values": vals, "diff_ratios": ratios, "observed_order": p_obs,
                    "richardson": rich, "rows": rows}  # fmt: skip
    table(
        "American put (S36 K40 T1 r6% s20%), joint refinement h = ln(K/S)/m, M = 10m, CN R4",
        ["m", "nodes", "M", "value", "PI mean", "PI max", "compl. resid", "M-margin", "time"],
        rows,
    )
    print("\nstationary-iterate stops are reported per run in diagnostics['pi_stationary_stops']")
    print(
        f"\nsuccessive-difference ratios {[f'{x:.3f}' for x in ratios]}, observed order "
        f"{p_obs:.3f}, Richardson {rich:.9f}"
    )
    # time convergence at fixed fine space, per scheme
    rows = []
    hfix = D / 128
    for label, kw in [("BE", {"scheme": "be"}), ("CN R0", {"rannacher_half_steps": 0}),
                      ("CN R2", {"rannacher_half_steps": 2}),
                      ("CN R4", {"rannacher_half_steps": 4})]:  # fmt: skip
        vs, ds, gs = [], [], []
        for M in (50, 100, 200, 400, 800, 1600):
            p = fd("put", "american", S, K, T, r, q, v, log_step=hfix, time_steps=M, greeks=True,
                   **kw)  # fmt: skip
            vs.append(p.value)
            ds.append(p.greeks.delta)
            gs.append(p.greeks.gamma)
        for name, xs in (("value", vs), ("delta", ds), ("gamma", gs)):
            dd = [b - a for a, b in itertools.pairwise(xs)]
            o = [
                math.log2(abs(dd[i] / dd[i + 1])) if dd[i + 1] else None for i in range(len(dd) - 1)
            ]
            rows.append([label, name, xs[-1], *dd,
                         *(f"{x:.2f}" if x is not None else "-" for x in o)])  # fmt: skip
        res[f"time_{label}"] = {"value": vs, "delta": ds, "gamma": gs}
    table("American put, time refinement at h = ln(K/S)/128 (successive differences; orders)",
          ["scheme", "qty", "M=1600", "d(50,100)", "d(100,200)", "d(200,400)", "d(400,800)",
           "d(800,1600)", "p1", "p2", "p3", "p4"], rows)  # fmt: skip
    # space convergence at fine time
    vs = []
    for m in (8, 16, 32, 64, 128, 256):
        vs.append(fd("put", "american", S, K, T, r, q, v, log_step=D / m, time_steps=4000).value)
    dd = [b - a for a, b in itertools.pairwise(vs)]
    res["space"] = {
        "values": vs,
        "orders": [math.log2(abs(dd[i] / dd[i + 1])) for i in range(len(dd) - 1)],
    }
    print("\nAmerican put space refinement (M = 4000): values", [f"{x:.9f}" for x in vs])
    print("   orders", [f"{x:.2f}" for x in res["space"]["orders"]])
    # domain
    rows = []
    for sd in (3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        p = fd("put", "american", S, K, T, r, q, v, log_step=D / 64, time_steps=640, domain_sd=sd)
        rows.append([sd, p.value, p.diagnostics["s_min"], p.diagnostics["s_max"]])
    base = rows[-1][1]
    rows = [[*rw, rw[1] - base] for rw in rows]
    res["domain"] = rows
    table(
        "American put, domain study (h = ln(K/S)/64, M = 640); change vs domain_sd = 10",
        ["domain_sd", "value", "S_min", "S_max", "change"],
        rows,
    )
    RESULTS["american_put"] = res


def cross_method() -> None:
    S, K, T, r, q, v = AP
    c = VanillaContract.of("put", "american", K, T)
    st = MarketState(S, r, q, v)
    out: dict[str, Any] = {"fd_richardson": RESULTS["american_put"]["joint"]["richardson"]}
    a, b = 12801, 25601
    va = LREngine(LRConfig(steps=a, european_twin=False)).price(c, st).value
    vb = LREngine(LRConfig(steps=b, european_twin=False)).price(c, st).value
    out["lr_12801"], out["lr_25601"] = va, vb
    out["lr_richardson_first_order"] = (b * vb - a * va) / (b - a)
    crr = [
        CRREngine(CRRConfig(steps=n, european_twin=False)).price(c, st).value
        for n in (20000, 20001)
    ]
    out["crr_odd_even_avg_20000"] = 0.5 * sum(crr)
    print("\n### American put cross-method\n")
    for k_, v_ in out.items():
        print(f"- {k_}: {v_:.9f}")
    RESULTS["cross_method"] = out


# --------------------------------------------------------------------------- theta
def theta_study() -> None:
    S, K, T, r, q, v = AP
    st = MarketState(S, r, q, v)
    D = math.log(K / S)
    out: dict[str, Any] = {}
    # European proof: QuantLib's definition (forward difference over 0.99 day) vs instantaneous
    h = 0.99 / 365.0
    eu_exact = float(bsm_greeks(S, K, T, r, q, v, is_call=False).theta)
    p0 = float(bsm_price(S, K, T, r, q, v, is_call=False).price)
    pm = float(bsm_price(S, K, T - h, r, q, v, is_call=False).price)
    out["european"] = {"bsm_theta": eu_exact, "bsm_forward_0p99day": (pm - p0) / h}
    # American: PDE calendar-time theta (central, frozen grid) under refinement
    rows = []
    for m in (32, 64, 128, 256):
        p = fd("put", "american", S, K, T, r, q, v, log_step=D / m, time_steps=10 * m, greeks=True)
        fwd_m = fd("put", "american", S, K, T - h, r, q, v, log_step=D / m, time_steps=10 * m).value
        rows.append([m, p.greeks.theta, p.diagnostics["theta_operator"],
                     (fwd_m - p.value) / h])  # fmt: skip
    out["american_pde"] = rows
    table(
        "American put theta (per year): PDE central calendar repricing, operator theta, and "
        "QuantLib's definition (forward difference over 0.99 day) on the same PDE",
        ["m", "central (instantaneous)", "operator -(L_h V)", "forward 0.99 day"],
        rows,
    )
    lr = []
    for n in (6401, 12801):
        lr.append(LREngine(LRConfig(steps=n, greeks=True, european_twin=False)).price(
            VanillaContract.of("put", "american", K, T), st).greeks.theta)  # fmt: skip
    out["lr_theta_calendar"] = lr
    cfgs = [CRRConfig(steps=n, greeks=True, european_twin=False) for n in (10000, 10001)]
    crr = [CRREngine(c).price(VanillaContract.of("put", "american", K, T), st).greeks.theta
           for c in cfgs]  # fmt: skip
    out["crr_tree_theta"] = crr
    print("\nLR calendar theta n=6401/12801:", lr, " CRR tree theta n=10000/10001:", crr)
    print(
        "European: BSM theta",
        eu_exact,
        " BSM forward 0.99 day",
        out["european"]["bsm_forward_0p99day"],
    )
    RESULTS["theta"] = out


# --------------------------------------------------------------------------- rates/dividends
def rate_dividend_cases() -> None:
    cases = [
        ("call DCR r<q<0", "call", 100.0, 100.0, 2.0, -0.10, -0.05, 0.20),
        ("put DCR q<r<0", "put", 100.0, 100.0, 2.0, -0.05, -0.10, 0.20),
        ("put r<0, q=0", "put", 100.0, 100.0, 1.0, -0.01, 0.0, 0.25),
        ("call q=8%", "call", 100.0, 100.0, 1.0, 0.03, 0.08, 0.30),
        ("put q=8%", "put", 100.0, 90.0, 1.0, 0.03, 0.08, 0.30),
    ]
    rows = []
    for name, right, S, K, T, r, q, v in cases:
        c = VanillaContract.of(right, "american", K, T)
        st = MarketState(S, r, q, v)
        p = FDEngine(FDConfig(space_steps=2000, time_steps=2000, boundary=True,
                              european_twin=True)).price(c, st)  # fmt: skip
        a, b = 6401, 12801
        la = LREngine(LRConfig(steps=a, european_twin=False)).price(c, st).value
        lb = LREngine(LRConfig(steps=b, european_twin=False)).price(c, st).value
        lrx = (b * lb - a * la) / (b - a)
        bd = p.diagnostics["boundary"]
        rows.append([name, p.status.value, p.value, lrx, p.value - lrx,
                     p.diagnostics["early_exercise_premium"], bd.bounded_interval_dates,
                     bd.disconnected_dates, p.diagnostics["convection_used"],
                     p.diagnostics["complementarity_residual_max"]])  # fmt: skip
    RESULTS["rates_dividends"] = rows
    table("Negative-rate and dividend cases: PDE (N = M = 2000) vs LR first-order extrapolation",
          ["case", "status", "PDE", "LR extrap.", "PDE - LR", "EEP (PDE)", "bounded dates",
           "multi-segment dates", "convection", "compl. resid"], rows)  # fmt: skip


def main() -> None:
    t0 = time.perf_counter()
    european_studies()
    american_studies()
    cross_method()
    theta_study()
    rate_dividend_cases()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pde_studies.json").write_text(json.dumps(RESULTS, indent=1, default=str))
    print(f"\ntotal {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
