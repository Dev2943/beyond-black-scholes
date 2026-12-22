"""Phase 2A/2B: run the unified validation harness on the predefined case set.

Config (predefined, version-controlled): configs/phase2/harness.toml.
Outputs: docs/phase2/data/harness.json (every row), docs/phase2/data/harness_summary.md
(tables), docs/phase2/figures/*.svg (plots). Synthetic numerical cases only.

    uv run --no-sync python -I scripts/phase2/harness_study.py
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import platform
import sys
import time
import tomllib
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _svgplot import histogram, loglog  # noqa: E402

from amopt.validation.harness import (  # noqa: E402
    ENGINES,
    Case,
    Reference,
    case_references,
    eps_bound,
    make_case,
    observed_order,
    pick_reference,
    run_engine,
    tolerance,
)
from amopt.validation.model_a_reference import european_model_a  # noqa: E402
from amopt.validation.mpref import bsm_mp  # noqa: E402

CFG_PATH = ROOT / "configs" / "phase2" / "harness.toml"
CFG = tomllib.loads(CFG_PATH.read_text())
DATA = ROOT / "docs" / "phase2" / "data"
FIG = ROOT / "docs" / "phase2" / "figures"
SMOKE = "--smoke" in sys.argv  # tiny run into /tmp to check the pipeline; never published
if SMOKE:
    CFG["sample_size"], CFG["reference_fd_steps"], CFG["reference_lr_steps"] = 3, 400, [401, 801]
    CFG["mandatory"] = CFG["mandatory"][2:3]
    for _k in CFG["engines"]:
        CFG["engines"][_k]["levels"] = CFG["engines"][_k]["levels"][:3]
    DATA = FIG = Path("/tmp/harness_smoke")
    DATA.mkdir(exist_ok=True)


def build_cases() -> list[Case]:
    grid = list(
        itertools.product(
            CFG["moneyness"], CFG["maturity"], CFG["volatility"], CFG["rate"], CFG["dividend_yield"]
        )
    )
    rng = np.random.Generator(np.random.PCG64(CFG["seed"]))
    pick = sorted(rng.choice(len(grid), size=CFG["sample_size"], replace=False).tolist())
    points: list[dict[str, Any]] = []
    for i in pick:
        m, T, v, r, q = grid[i]
        points.append(
            {
                "S": 100.0 * m,
                "K": 100.0,
                "T": T,
                "r": r,
                "q": q,
                "sigma": v,
                "cash_dividends": [],
                "tag": "sampled",
            }
        )
    for mnd in CFG["mandatory"]:
        points.append({**mnd, "cash_dividends": mnd.get("cash_dividends", []), "tag": "mandatory"})
    cases = []
    for j, p in enumerate(points):
        for right in CFG["rights"]:
            for ex in CFG["exercises"]:
                cid = f"p{j:02d}-{right}-{ex}"
                cash = tuple((float(t), float(d)) for t, d in p["cash_dividends"])
                tags = (
                    p["tag"],
                    f"m={p['S'] / p['K']:.2f}",
                    f"T={p['T']:g}",
                    f"sigma={p['sigma']:g}",
                    f"r={p['r']:g}",
                    f"q={p['q']:g}",
                    "cash" if cash else "nocash",
                )
                cases.append(
                    make_case(
                        cid,
                        right,
                        ex,
                        p["S"],
                        p["K"],
                        p["T"],
                        p["r"],
                        p["q"],
                        p["sigma"],
                        cash,
                        tags,
                    )
                )
    return cases


def ref_job(case: Case) -> tuple[str, list[Reference], dict[str, float] | None, float]:
    t0 = time.perf_counter()
    refs = case_references(case, CFG["reference_fd_steps"], tuple(CFG["reference_lr_steps"]))
    euro = None
    if case.american:  # European reference for the early-exercise premium
        c, st = case.contract, case.state
        divs = [(d.time, d.amount) for d in st.cash_dividends]
        args = (st.spot, c.strike, c.maturity, st.rate, st.dividend_yield, st.volatility)
        if divs:
            euro = {"value": european_model_a(*args, divs, c.is_call), "method": "model_a"}
        else:
            euro = {"value": float(bsm_mp(*args, c.is_call).price), "method": "mpmath"}
    return case.case_id, refs, euro, time.perf_counter() - t0


def eng_job(args: tuple[str, Case, bool]) -> list[dict[str, Any]]:
    key, case, memory = args
    levels = CFG["engines"][key]["levels"]
    return run_engine(ENGINES[key], case, levels, CFG["greek_levels_from"], memory)


def score(
    rows: list[dict[str, Any]],
    cases: dict[str, Case],
    refs: dict[str, list[Reference]],
    euros: dict[str, Any],
) -> None:
    tp, tg = CFG["tolerance"]["price"], CFG["tolerance"]
    for row in rows:
        if row["status"] != "OK":
            continue
        case, spec = cases[row["case"]], ENGINES[row["engine"]]
        ref, indep = pick_reference(refs[row["case"]], spec.family)
        K = case.contract.strike
        err = row["value"] - ref.value
        tol = tolerance(ref, K, tp["abs_target"], tp["rel_target"])
        row.update(
            {
                "ref_value": ref.value,
                "ref_method": ref.method,
                "independent": indep,
                "ref_uncertainty": ref.uncertainty,
                "error": err,
                "tol": tol,
                "scaled_error": abs(err) / tol,
                "kind": spec.kind,
            }
        )
        if spec.kind == "exact":
            b = eps_bound(ref)
            row["eps_bound"] = b
            row["within_eps_bound"] = abs(err) <= b
        if "greeks" in row and ref.greeks:
            ge = {}
            for g, val in row["greeks"].items():
                if g in ref.greeks:
                    gt = tg[g]
                    gref = Reference(
                        ref.greeks[g],
                        ref.method,
                        ref.family,
                        ref.greeks_uncertainty.get(g, math.nan),
                    )
                    t = tolerance(gref, K, gt["abs_target"], gt["rel_target"])
                    ge[g] = {
                        "error": val - ref.greeks[g],
                        "tol": t,
                        "scaled": abs(val - ref.greeks[g]) / t,
                    }
            row["greek_errors"] = ge
        eu = euros.get(row["case"])
        if eu is not None and "european_twin" in row:
            row["eep"] = row["value"] - row["european_twin"]
            row["eep_ref"] = ref.value - eu["value"]
            row["eep_error"] = row["eep"] - row["eep_ref"]


def q(vals: list[float], p: float) -> float:
    return float(np.quantile(np.asarray(vals), p)) if vals else math.nan


def summarise(rows: list[dict[str, Any]], cases: dict[str, Case]) -> str:
    L: list[str] = []
    finest = {k: CFG["engines"][k]["levels"][-1] for k in ENGINES}
    fin = [r for r in rows if r["level"] == finest[r["engine"]] or r["status"] == "UNSUPPORTED"]
    L.append("## Coverage and structured failures (finest level)\n")
    L.append("| engine | cases | OK | UNSUPPORTED | other statuses | capability mismatches |")
    L.append("|---|---|---|---|---|---|")
    for k in ENGINES:
        rs = [r for r in fin if r["engine"] == k]
        st = Counter(r["status"] for r in rs)
        other = {s: n for s, n in st.items() if s not in ("OK", "UNSUPPORTED")}
        mm = sum(1 for r in rows if r["engine"] == k and r["capability_mismatch"])
        L.append(
            f"| {k} | {len(rs)} | {st.get('OK', 0)} | {st.get('UNSUPPORTED', 0)} | "
            f"{other or '-'} | {mm} |"
        )
    L.append("\n## Finest-level price error vs independent reference\n")
    L.append(
        "Errors are engine minus reference. Results scored against a same-family "
        "reference (American with cash dividends: PDE engines vs PDE reference) are "
        "**self-consistency** and are excluded here; they are listed separately.\n"
    )
    L.append("| engine | kind | n | median abs | p90 | p99 | max abs | pass (tol) | worst case |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for k in ENGINES:
        rs = [r for r in fin if r["engine"] == k and r["status"] == "OK" and r["independent"]]
        if not rs:
            continue
        a = [abs(r["error"]) for r in rs]
        w = max(rs, key=lambda r: abs(r["error"]))
        npass = sum(r["scaled_error"] <= 1 for r in rs)
        kind = ENGINES[k].kind
        ps = f"{npass}/{len(rs)}" if kind != "approximation" else "n/a (approximation)"
        L.append(
            f"| {k} | {kind} | {len(rs)} | {q(a, 0.5):.1e} | {q(a, 0.9):.1e} | "
            f"{q(a, 0.99):.1e} | {max(a):.1e} | {ps} | {w['case']} "
            f"({' '.join(cases[w['case']].tags[1:6])}) |"
        )
    ex = [r for r in fin if r["engine"] == "bsm" and r["status"] == "OK"]
    if ex:
        L.append(
            "\nThe closed form is checked against a 60-digit mpmath evaluation of the same "
            "formula: a floating-point accuracy check, not an independent method. "
            f"Within 64 eps x condition scale: "
            f"{sum(r['within_eps_bound'] for r in ex)}/{len(ex)}; max |err| / bound = "
            f"{max(abs(r['error']) / r['eps_bound'] for r in ex):.2f}."
        )
    sc = [r for r in fin if r["status"] == "OK" and not r["independent"] and r["kind"] != "exact"]
    if sc:
        L.append(
            "\n**Self-consistency only (no independent reference):** "
            + ", ".join(f"{r['engine']}:{r['case']} {r['error']:+.1e}" for r in sc)
        )
    L.append("\n## Failing (|error| > tol) finest-level results, all listed\n")
    bad = [
        r
        for r in fin
        if r["status"] == "OK"
        and r.get("independent")
        and r["kind"] != "approximation"
        and r["scaled_error"] > 1
    ]
    if not bad:
        L.append("None.")
    else:
        L.append("| engine | case | tags | error | tol | ref method | u_ref |")
        L.append("|---|---|---|---|---|---|---|")
        for r in sorted(bad, key=lambda r: -r["scaled_error"]):
            L.append(
                f"| {r['engine']} | {r['case']} | {' '.join(cases[r['case']].tags[1:6])} "
                f"| {r['error']:+.2e} | {r['tol']:.1e} | {r['ref_method']} | "
                f"{r['ref_uncertainty']:.1e} |"
            )
    L.append("\n## Worst-case finest-level |error| by regime (discretisation engines)\n")
    for dim in ("m=", "T=", "sigma=", "r=", "q="):
        vals: dict[str, dict[str, float]] = defaultdict(dict)
        for r in fin:
            if r["status"] != "OK" or not r.get("independent") or r["kind"] != "discretisation":
                continue
            tag = next(t for t in cases[r["case"]].tags if t.startswith(dim))
            vals[tag][r["engine"]] = max(vals[tag].get(r["engine"], 0.0), abs(r["error"]))
        engs = [k for k in ENGINES if ENGINES[k].kind == "discretisation"]
        L.append(f"| {dim[:-1]} | " + " | ".join(engs) + " |")
        L.append("|---|" + "---|" * len(engs))
        for tag in sorted(vals, key=lambda t: float(t.split("=")[1])):
            L.append(
                f"| {tag.split('=')[1]} | "
                + " | ".join(f"{vals[tag].get(e, math.nan):.1e}" for e in engs)
                + " |"
            )
        L.append("")
    L.append(
        "## Observed convergence order (price; median over cases of the last two ladder "
        "steps; IQR in brackets)\n"
    )
    L.append("| engine | european | american |")
    L.append("|---|---|---|")
    for k in ENGINES:
        if ENGINES[k].kind != "discretisation":
            continue
        cells = []
        for exer in ("european", "american"):
            ps = []
            for cid, c in cases.items():
                if (c.american) != (exer == "american"):
                    continue
                rs = sorted(
                    (
                        r
                        for r in rows
                        if r["engine"] == k
                        and r["case"] == cid
                        and r["status"] == "OK"
                        and r.get("independent")
                    ),
                    key=lambda r: r["level"],
                )
                if len(rs) < 3:
                    continue
                o = observed_order([r["level"] for r in rs], [r["error"] for r in rs])[-2:]
                ps += [x for x in o if math.isfinite(x)]
            cells.append(f"{q(ps, 0.5):.2f} [{q(ps, 0.25):.2f}, {q(ps, 0.75):.2f}] (n={len(ps)})")
        L.append(f"| {k} | " + " | ".join(cells) + " |")
    L.append("\n## Greeks at the finest level (independent references only)\n")
    L.append("| engine | greek | n | median abs err | p90 | max abs | pass |")
    L.append("|---|---|---|---|---|---|---|")
    for k in ENGINES:
        for g in ("delta", "gamma", "theta"):
            rs = [
                r["greek_errors"][g]
                for r in fin
                if r["engine"] == k and r.get("independent") and g in r.get("greek_errors", {})
            ]
            if not rs:
                continue
            a = [abs(x["error"]) for x in rs]
            L.append(
                f"| {k} | {g} | {len(rs)} | {q(a, 0.5):.1e} | {q(a, 0.9):.1e} | "
                f"{max(a):.1e} | {sum(x['scaled'] <= 1 for x in rs)}/{len(rs)} |"
            )
    L.append("\n## Early-exercise premium error at the finest level (American, independent)\n")
    L.append("| engine | n | median abs | max abs |")
    L.append("|---|---|---|---|")
    for k in ENGINES:
        a = [
            abs(r["eep_error"])
            for r in fin
            if r["engine"] == k and "eep_error" in r and r.get("independent")
        ]
        if a:
            L.append(f"| {k} | {len(a)} | {q(a, 0.5):.1e} | {max(a):.1e} |")
    L.append("\n## BAW model approximation error (separate from discretisation error)\n")
    ba = [r for r in fin if r["engine"] == "baw" and r["status"] == "OK"]
    if ba:
        a = [abs(r["error"]) for r in ba]
        rel = [abs(r["error"]) / max(abs(r["ref_value"]), 1e-12) for r in ba]
        inside = [
            abs(r["error"])
            for r in ba
            if not (r.get("approx_flags") or {}).get("outside_recommended_range")
        ]
        L.append(
            f"n = {len(ba)}; |BAW - reference|: median {q(a, 0.5):.1e}, p90 {q(a, 0.9):.1e}, "
            f"max {max(a):.1e}; relative median {q(rel, 0.5):.1e}, max {max(rel):.1e}. "
            f"Within the paper's recommended range (T <= 1): n = {len(inside)}, max "
            f"{max(inside) if inside else math.nan:.1e}."
        )
    L.append("\n## Runtime (median seconds per pricing call) and peak traced memory\n")
    L.append(
        "Report-only: measured on a 2-core container with two worker processes; "
        "no runtime threshold is enforced anywhere.\n"
    )
    L.append("| engine | " + " | ".join(f"L{i}" for i in range(5)) + " | peak MiB at finest |")
    L.append("|---|" + "---|" * 6)
    for k in ENGINES:
        lv = CFG["engines"][k]["levels"]
        cells = []
        for n in lv:
            s = [
                r["seconds"]
                for r in rows
                if r["engine"] == k and r["level"] == n and r["status"] == "OK"
            ]
            cells.append(f"{q(s, 0.5):.2e} (n={n})" if s else "-")
        cells += ["-"] * (5 - len(cells))
        mem = [
            r["peak_bytes"]
            for r in rows
            if r["engine"] == k and r["level"] == lv[-1] and "peak_bytes" in r
        ]
        L.append(
            f"| {k} | " + " | ".join(cells) + f" | {max(mem) / 2**20:.2f} |"
            if mem
            else f"| {k} | " + " | ".join(cells) + " | - |"
        )
    return "\n".join(L)


def plots(rows: list[dict[str, Any]], cases: dict[str, Case]) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    for exer in ("european", "american"):
        series = {}
        for k in ("crr", "lr", "fd_uniform", "fd_graded"):
            pts = []
            for n in CFG["engines"][k]["levels"]:
                a = [
                    abs(r["error"])
                    for r in rows
                    if r["engine"] == k
                    and r["level"] == n
                    and r["status"] == "OK"
                    and r.get("independent")
                    and cases[r["case"]].american == (exer == "american")
                ]
                if a:
                    pts.append((float(n), q(a, 0.5)))
            series[f"{k} median"] = pts
            pts = []
            for n in CFG["engines"][k]["levels"]:
                a = [
                    abs(r["error"])
                    for r in rows
                    if r["engine"] == k
                    and r["level"] == n
                    and r["status"] == "OK"
                    and r.get("independent")
                    and cases[r["case"]].american == (exer == "american")
                ]
                if a:
                    pts.append((float(n), max(a)))
            series[f"{k} max"] = pts
        sel = {k: v for k, v in series.items() if "median" in k}
        loglog(
            FIG / f"convergence_median_{exer}.svg",
            f"Median |price error| vs refinement ({exer}, synthetic cases)",
            "steps (lattice) / space = time steps (PDE)",
            "|error|",
            sel,
        )
        sel = {k: v for k, v in series.items() if "max" in k}
        loglog(
            FIG / f"convergence_max_{exer}.svg",
            f"Worst-case |price error| vs refinement ({exer}, synthetic cases)",
            "steps (lattice) / space = time steps (PDE)",
            "|error|",
            sel,
        )
    finest = {k: CFG["engines"][k]["levels"][-1] for k in ENGINES}
    groups = {
        k: [
            math.log10(max(abs(r["error"]), 1e-17))
            for r in rows
            if r["engine"] == k
            and r["level"] == finest[k]
            and r["status"] == "OK"
            and r.get("independent")
        ]
        for k in ENGINES
    }
    histogram(
        FIG / "price_error_distribution.svg",
        "Finest-level price error distribution (all independent cases)",
        "log10 |error|",
        groups,
        -17,
        0,
    )


def resummarise() -> None:
    """Rebuild the summary and plots from the stored rows (no re-pricing)."""
    d = json.loads((DATA / "harness.json").read_text())
    cases = {}
    for cid, c in d["cases"].items():
        ex = "american" if c["american"] else "european"
        cash = tuple((float(t), float(a)) for t, a in c["cash"])
        cases[cid] = make_case(
            cid,
            c["right"],
            ex,
            c["S"],
            c["K"],
            c["T"],
            c["r"],
            c["q"],
            c["sigma"],
            cash,
            tuple(c["tags"]),
        )
    m = d["manifest"]
    summary = summarise(d["rows"], cases)
    plots(d["rows"], cases)
    head = (
        f"# Phase 2 harness summary (generated)\n\nconfig sha256 "
        f"`{m['config_sha256'][:16]}`, {m['cases']} cases, {m['rows']} rows, "
        f"{m['wall_seconds']:.0f} s wall. SYNTHETIC numerical cases only.\n\n"
    )
    (DATA / "harness_summary.md").write_text(head + summary + "\n")
    print(summary)


def main() -> None:
    if "--resummarise" in sys.argv:
        resummarise()
        return
    t_start = time.perf_counter()
    cases = build_cases()
    by_id = {c.case_id: c for c in cases}
    print(f"{len(cases)} cases")
    with Pool(2) as pool:
        ref_out = pool.map(ref_job, cases, chunksize=1)
        refs = {cid: r for cid, r, _, _ in ref_out}
        euros = {cid: e for cid, _, e, _ in ref_out if e is not None}
        ref_secs = {cid: s for cid, _, _, s in ref_out}
        print(f"references done {time.perf_counter() - t_start:.0f}s")
        mem_ids = {c.case_id for c in cases[: CFG["memory_cases"]]}
        jobs = [(k, c, c.case_id in mem_ids) for c in cases for k in ENGINES]
        rows = [row for out in pool.map(eng_job, jobs, chunksize=1) for row in out]
    print(f"engines done {time.perf_counter() - t_start:.0f}s")
    score(rows, by_id, refs, euros)
    summary = summarise(rows, by_id)
    plots(rows, by_id)
    manifest = {
        "config_sha256": hashlib.sha256(CFG_PATH.read_bytes()).hexdigest(),
        "uv_lock_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "machine": platform.machine(),
        "cases": len(cases),
        "rows": len(rows),
        "wall_seconds": time.perf_counter() - t_start,
        "label": "SYNTHETIC numerical validation cases; not market data",
    }
    refs_json = {
        cid: [
            r.__dict__ if hasattr(r, "__dict__") else {s: getattr(r, s) for s in r.__slots__}
            for r in rs
        ]
        for cid, rs in refs.items()
    }
    cases_json = {
        c.case_id: {
            "tags": c.tags,
            "right": "call" if c.contract.is_call else "put",
            "american": c.american,
            "K": c.contract.strike,
            "T": c.contract.maturity,
            "S": c.state.spot,
            "r": c.state.rate,
            "q": c.state.dividend_yield,
            "sigma": c.state.volatility,
            "cash": [(d.time, d.amount) for d in c.state.cash_dividends],
        }
        for c in cases
    }
    (DATA / "harness.json").write_text(
        json.dumps(
            {
                "manifest": manifest,
                "cases": cases_json,
                "references": refs_json,
                "reference_seconds": ref_secs,
                "rows": rows,
            },
            indent=1,
            default=str,
        )
    )
    head = (
        f"# Phase 2 harness summary (generated)\n\nconfig sha256 "
        f"`{manifest['config_sha256'][:16]}`, {len(cases)} cases, {len(rows)} rows, "
        f"{manifest['wall_seconds']:.0f} s wall. SYNTHETIC numerical cases only.\n\n"
    )
    (DATA / "harness_summary.md").write_text(head + summary + "\n")
    print(summary)


if __name__ == "__main__":
    main()
