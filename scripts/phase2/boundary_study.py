"""Phase 2D: early-exercise boundary validation (synthetic). Config (predefined):
configs/phase2/boundary.toml. Output: docs/phase2/data/boundary.json and the printed tables.
    uv run --no-sync python -I scripts/phase2/boundary_study.py
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
import tomllib
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.pricing.bsm import bsm_price  # noqa: E402
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract  # noqa: E402
from amopt.pricing.fd import FDConfig, FDEngine  # noqa: E402
from amopt.pricing.lattice import CRRConfig, CRREngine  # noqa: E402
from amopt.pricing.lattice.lr import LRConfig, LREngine  # noqa: E402
from amopt.validation.boundary_ie import put_boundary_ie  # noqa: E402

CFG_PATH = ROOT / "configs" / "phase2" / "boundary.toml"
CFG = tomllib.loads(CFG_PATH.read_text())


def _h(c: dict[str, Any], m: int) -> float:
    d = abs(math.log(c["K"] / c["S"]))
    return d / m if d > 0 else c["sigma"] * math.sqrt(c["T"]) / m


def pde(c: dict[str, Any], m: int) -> Any:
    cfg = FDConfig(log_step=_h(c, m), time_steps=10 * m, boundary=True, time_grid=CFG["time_grid"])
    res = FDEngine(cfg).price(
        VanillaContract.of(c["right"], "american", c["K"], c["T"]),
        MarketState(c["S"], c["r"], c["q"], c["sigma"]),
    )
    return res.diagnostics["boundary"]


def lattice(c: dict[str, Any], kind: str) -> Any:
    n = CFG["lattice_steps"] + (1 if kind == "lr" else 0)
    eng = (
        LREngine(LRConfig(steps=n, boundary=True))
        if kind == "lr"
        else CRREngine(CRRConfig(steps=n, boundary=True))
    )
    res = eng.price(
        VanillaContract.of(c["right"], "american", c["K"], c["T"]),
        MarketState(c["S"], c["r"], c["q"], c["sigma"]),
    )
    return res.diagnostics["boundary"]


def at(b: Any, t: float, which: str) -> dict[str, float]:
    i = int(np.argmin(np.abs(b.times - t)))
    raw = float(b.exercise_upper[i] if which == "upper" else b.exercise_lower[i])
    out = {"t": float(b.times[i]), "raw": raw}
    if b.exercise_upper_interp is not None:
        arr = b.exercise_upper_interp if which == "upper" else b.exercise_lower_interp
        unc = b.interp_uncertainty_upper if which == "upper" else b.interp_uncertainty_lower
        out.update({"interp": float(arr[i]), "unc": float(unc[i])})
    return out


def boundary_cases() -> list[dict[str, Any]]:
    rows = []
    for c in CFG["case"]:
        if c["kind"] == "dividend_event":
            continue
        ends = ["upper"] if c["kind"] == "put_lower_tail" else ["lower", "upper"]
        ref, ref2, p = (
            pde(c, CFG["reference_m"]),
            pde(c, CFG["reference_m"] // 2),
            pde(c, CFG["pde_m"]),
        )
        crr, lr = lattice(c, "crr"), lattice(c, "lr")
        ie = None
        if c["right"] == "put" and c["r"] > 0:
            ie = (
                put_boundary_ie(c["K"], c["T"], c["r"], c["q"], c["sigma"], CFG["ie_n"]),
                put_boundary_ie(c["K"], c["T"], c["r"], c["q"], c["sigma"], CFG["ie_n"] // 2),
            )
        print(f"\n### {c['name']}")
        print(
            "| t/T | end | reference (interp +- unc) | ref m/2 diff | PDE nodal err "
            "| PDE interp err (+- unc) "
            "| CRR nodal err | LR nodal err | covered |"
        )
        print("|---|---|---|---|---|---|---|---|---|")
        for f in CFG["time_fractions"]:
            t = f * c["T"]
            for end in ends:
                R, R2, P = at(ref, t, end), at(ref2, t, end), at(p, t, end)
                C, L = at(crr, t, end), at(lr, t, end)
                rv = R["interp"] if math.isfinite(R["interp"]) else R["raw"]
                r2 = R2["interp"] if math.isfinite(R2["interp"]) else R2["raw"]
                pv = P["interp"] if math.isfinite(P["interp"]) else P["raw"]
                budget = 2.0 * (P["unc"] + R["unc"] + abs(rv - r2))
                cov = abs(pv - rv) <= budget if math.isfinite(pv) and math.isfinite(rv) else None
                row = {
                    "case": c["name"],
                    "t_frac": f,
                    "end": end,
                    "ref": rv,
                    "ref_unc": R["unc"],
                    "ref_m2_diff": rv - r2,
                    "pde_raw_err": P["raw"] - rv,
                    "pde_interp_err": pv - rv,
                    "pde_unc": P["unc"],
                    "crr_raw_err": C["raw"] - rv,
                    "lr_raw_err": L["raw"] - rv,
                    "times": [R["t"], P["t"], C["t"], L["t"]],
                    "covered": cov,
                }
                if ie is not None:
                    (ta, ba), (tb, bb) = ie
                    v_ie = float(np.interp(math.sqrt(c["T"] - P["t"]), np.sqrt(ta), ba))
                    u_ie = abs(v_ie - float(np.interp(math.sqrt(c["T"] - P["t"]), np.sqrt(tb), bb)))
                    row.update(
                        {
                            "ie": v_ie,
                            "ie_unc": u_ie,
                            "pde_interp_err_ie": pv - v_ie,
                            "pde_raw_err_ie": P["raw"] - v_ie,
                            "ref_err_ie": rv - v_ie,
                            "covered_ie": abs(pv - v_ie) <= 2 * (P["unc"] + u_ie),
                        }
                    )
                rows.append(row)
                print(
                    f"| {f} | {end} | {rv:.5f} +- {R['unc']:.1e} | {rv - r2:+.1e} | "
                    f"{P['raw'] - rv:+.2e} | {pv - rv:+.2e} (+- {P['unc']:.1e}) | "
                    f"{C['raw'] - rv:+.2e} | {L['raw'] - rv:+.2e} | {cov} |"
                )
    ie_rows = [r for r in rows if "ie" in r]
    if ie_rows:
        print("\nIndependent reference (integral equation, put): errors against IE")
        print(
            "| t/T | IE B (+- unc) | PDE ref m=512 err | PDE m=128 nodal err "
            "| PDE m=128 interp err "
            "(+- unc) | covered |"
        )
        print("|---|---|---|---|---|---|")
        for r in ie_rows:
            print(
                f"| {r['t_frac']} | {r['ie']:.6f} (+- {r['ie_unc']:.1e}) "
                f"| {r['ref_err_ie']:+.2e} | {r['pde_raw_err_ie']:+.2e} "
                f"| {r['pde_interp_err_ie']:+.2e} (+- {r['pde_unc']:.1e}) "
                f"| {r['covered_ie']} |"
            )
    return rows


def dividend_case() -> list[dict[str, Any]]:
    c = next(c for c in CFG["case"] if c["kind"] == "dividend_event")
    K, T, r, v, td, D = c["K"], c["T"], c["r"], c["sigma"], c["dividend_time"], c["dividend_amount"]
    f = lambda s_: (s_ - K) - float(bsm_price(s_ - D, K, T - td, r, 0.0, v, is_call=True).price)  # noqa: E731
    exact = brentq(f, K + D + 1e-9, 20 * K, xtol=1e-12)
    print(f"\n### {c['name']}: exact cum-dividend critical price S* = {exact:.8f}")
    print("| space steps | nodal | nodal err | sub-grid | sub-grid err | unc | covered (2 unc) |")
    print("|---|---|---|---|---|---|---|")
    rows = []
    for N in c["pde_space_steps"]:
        res = FDEngine(FDConfig(space_steps=N, time_steps=N)).price(
            VanillaContract.of("call", "american", K, T),
            MarketState(c["S"], r, 0.0, v, (CashDividend(td, D),)),
        )
        ((tt, nodal, est, unc),) = res.diagnostics["dividend_exercise_boundary"]
        cov = abs(est - exact) <= 2 * unc
        rows.append(
            {
                "N": N,
                "t": tt,
                "nodal": nodal,
                "interp": est,
                "unc": unc,
                "exact": exact,
                "covered": cov,
            }
        )
        print(
            f"| {N} | {nodal:.5f} | {nodal - exact:+.2e} | {est:.6f} | {est - exact:+.2e} | "
            f"{unc:.1e} | {cov} |"
        )
    return rows


def main() -> None:
    out = {
        "config_sha256": hashlib.sha256(CFG_PATH.read_bytes()).hexdigest(),
        "boundary": boundary_cases(),
        "dividend_event": dividend_case(),
    }
    cov = [r["covered"] for r in out["boundary"] if r["covered"] is not None]
    print(f"\nsub-grid coverage (boundary cases): {sum(cov)}/{len(cov)}")
    ci = [r["covered_ie"] for r in out["boundary"] if "covered_ie" in r]
    print(f"sub-grid coverage against the independent IE reference: {sum(ci)}/{len(ci)}")
    (ROOT / "docs" / "phase2" / "data" / "boundary.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
