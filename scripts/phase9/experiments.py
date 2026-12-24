"""Phase 9 registered experiments: machine-learning and hybrid forecasts against the
strongest simple benchmarks (SYNTHETIC ONLY; nothing here is market data).

    UV_SYSTEM_CERTS=1 uv run --no-sync python -I scripts/phase9/experiments.py
    UV_SYSTEM_CERTS=1 uv run --no-sync python -I scripts/phase9/experiments.py --smoke

Checks configs/phase9/EXP-9-SYN-H{1,5,20}.toml against artifacts/phase9/registry.jsonl
(registered before the seed-29 markets existed), generates the two synthetic markets (one
process each), evaluates every method under protocol v2 at h = 1, 5 (every origin) and 20
(every 5th origin; provisional), runs the L1/L2/L6 leakage checks and the ML audit
(L3, L4, L5, L7, L8, L9), the primary DM family (Holm over the whole family), the
secondary tests (per style, ablations, the strongest G method, point accuracy), and writes
docs/phase9/data/*.json.

``--smoke`` is the synthetic dry run: the same code on a small seed-98 market into /tmp.
It prints only timings, statuses, leakage and audit outcomes, memory and storage, never a
performance number (so nothing about forecast accuracy is seen outside a registered run).
"""

from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import resource
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.forecasting.arch_ml import ML_METHODS  # noqa: E402
from amopt.validation import forecast_eval as fe  # noqa: E402
from amopt.validation.governance import Preregistration, Registry, canonical_sha256  # noqa: E402
from amopt.validation.ml_audit import ml_audit  # noqa: E402
from amopt.validation.synthetic_market import DGPS, generate  # noqa: E402

OUT = ROOT / "docs" / "phase9" / "data"
REG = ROOT / "artifacts" / "phase9" / "registry.jsonl"
HORIZONS = {1: 1, 5: 1, 20: 5}  # horizon -> origin step
#: fixed before registration (docs/phase9/specification.md §6): the strongest Phase 7/8
#: method (garch) and the strongest architecture-G method (g_lsc_boot), from EXP-8-SYN
STRONGEST = "garch"
STRONGEST_G = "g_lsc_boot"
BENCHMARKS = ("persistence", "persistence_dist", "frozen_iv", STRONGEST, STRONGEST_G)
METHODS = (*BENCHMARKS, *ML_METHODS)
CANDIDATES = ("ml_direct_ridge", "ml_direct_quad", "ml_direct_gbdt", "ml_resid_ridge",
              "ml_resid_gbdt", "ml_state_ridge", "ml_ens")  # fmt: skip
PRIMARY_BENCH = ("persistence_dist", "frozen_iv", STRONGEST)
PAIRS = [(c, b) for c in CANDIDATES for b in PRIMARY_BENCH]
ABLATIONS = [
    ("ml_direct_gbdt_noscale", "ml_direct_gbdt"),
    ("ml_direct_gbdt_c", "ml_direct_gbdt"),
    ("ml_direct_quad", "ml_direct_ridge"),
    ("ml_direct_gbdt", "ml_direct_ridge"),
    ("ml_ens", "ml_direct_ridge"),
    ("ml_ens", "ml_direct_gbdt"),
    ("ml_resid_gbdt", "ml_resid_ridge"),
]
VS_G = [(c, STRONGEST_G) for c in CANDIDATES]
POINT_PAIRS = [(c, "persistence") for c in CANDIDATES]
PROMOTION = {"coverage_vs_frozen": 0.95, "cov80": (0.75, 0.85), "bad_status_share": 0.01,
             "time_vs_frozen": 20.0}  # fmt: skip

SMOKE = "--smoke" in sys.argv
#: ``--replication R1``: the prospective replication after the PR #12 audit (seed 31): the
#: registration's [runtime] section decides the comparisons and binds code, lock and seeds
REPL = sys.argv[sys.argv.index("--replication") + 1] if "--replication" in sys.argv else ""
if REPL not in ("", "R1"):
    raise SystemExit(f"unknown replication {REPL!r}")
SEED = 98 if SMOKE else (31 if REPL == "R1" else 29)
PATTERN = f"EXP-9-SYN-{REPL}-H*.toml" if REPL else "EXP-9-SYN-H[0-9]*.toml"
if REPL:
    OUT = OUT / REPL.lower()


def _fingerprint(mk: Any) -> str:
    h = hashlib.sha256()
    for u in mk.underlyings:
        h.update(np.ascontiguousarray(mk.spot(u)).tobytes())
    for d in range(mk.n_days):
        q = mk.quotes(d)
        h.update(q.cids.tobytes() + q.bid.tobytes() + q.ask.tobytes())
    return h.hexdigest()


def _finite(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_finite(v) for v in x]
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


def _audit(mk: Any, obs: Any, H: int, origins: list[int]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for t in origins:
        cut = t - H - 21
        _, failed, diag, _ = fe._fit_all(mk, obs, ML_METHODS, cut, H)
        listed = [mk.contracts[int(obs[t].cids[i])].listed for i in fe.universe(mk, obs, t, H)]
        a = ml_audit(diag, methods=ML_METHODS, cut=cut, origin=t, H=H, listed=listed)
        a["fit_failures"] = failed
        out[str(t)] = a
    out["all_pass"] = all(v["all_pass"] for k, v in out.items() if k != "all_pass")
    return out


def run_dgp(dgp: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    log = lambda m: print(f"[{dgp}] {m}", flush=True)  # noqa: E731
    n_days, hold = (420, 60) if SMOKE else (1250, 250)
    mk, tables = generate(dgp, n_days=n_days, holdout=hold, seed=SEED, progress=True)
    t_gen = time.perf_counter() - t0
    log(f"generated in {t_gen:.0f} s, {tables.built} American tables")
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    t_obs = time.perf_counter() - t0 - t_gen
    out: dict[str, Any] = {
        "dgp": dgp,
        "params": mk.params,
        "fingerprint": _fingerprint(mk),
        "n_days": mk.n_days,
        "holdout_start": mk.holdout_start,
        "timing_s": {"generate": round(t_gen, 1), "observe": round(t_obs, 1)},
        "by_horizon": {},
    }
    origins = [300] if SMOKE else [600, 900]
    for H, step in HORIZONS.items():
        t1 = time.perf_counter()
        cfg = fe.EvalConfig(horizon=H, n_draws=200, origin_step=step, methods=METHODS)
        res = fe.evaluate(mk, tables, obs, cfg, progress=log)
        summ = fe.summarize(res, METHODS)
        leak = fe.leakage_checks(mk, tables, obs, cfg, origins)
        audit = _audit(mk, obs, H, origins)
        b: dict[str, Any] = {
            "leakage": leak,
            "ml_audit": audit,
            # the audit of EVERY evaluated fold (PR #12 audit A)
            "fold_audit": res.get("fold_audit"),
            "valid": bool(
                leak["all_pass"]
                and audit["all_pass"]
                and res.get("fold_audit", {}).get("all_pass")
                and res.get("fold_audit", {}).get("folds_audited") == res["folds"]
            ),
            "fit_failures": res["fit_failures"],
            "numerical": res["numerical"],
            "cost_s": {k: round(v, 2) for k, v in res["cost_s"].items()},
            "fit_diagnostics_last_fold": res["fit_diagnostics_last_fold"],
            "excluded_target_not_quoted": res["excluded_target_not_quoted"],
            "folds": res["folds"],
            "max_target_day": res["max_target_day"],
            "availability": summ["availability"],
            "seconds": round(time.perf_counter() - t1, 1),
        }
        if not SMOKE:  # performance numbers exist only in the registered run
            b |= {
                "summary": summ,
                "tests": fe.dm_family(res, PAIRS, H, origin_step=step),
                "tests_by_style": {
                    st: fe.dm_family(res, PAIRS, H, origin_step=step, style=st)
                    for st in ("european", "american")
                },
                "ablation_tests": fe.dm_family(res, ABLATIONS, H, origin_step=step),
                "vs_strongest_g_tests": fe.dm_family(res, VS_G, H, origin_step=step),
                "point_tests": fe.dm_family(res, POINT_PAIRS, H, loss="ae", origin_step=step),
            }
        out["by_horizon"][str(H)] = b
        log(f"h={H}: {summ['n_eligible']} eligible; leakage {leak['all_pass']}; "
            f"ML audit {audit['all_pass']}; {b['seconds']:.0f} s")  # fmt: skip
    out["timing_s"]["total"] = round(time.perf_counter() - t0, 1)
    out["peak_rss_gib"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 3)
    return out


def check_replication(regs: list[Preregistration]) -> list[str]:
    """Every problem that stops a replication run: an inconsistent [runtime] section, a
    binding (code, lock, vintage, seeds) that differs from this run, or registered methods
    and comparisons that differ from the runner's."""
    from amopt.validation.real_research import supported_methods
    from amopt.validation.runtime_spec import (
        RuntimeSpec,
        check_binding,
        code_sha256,
        lock_sha256,
        validate_runtime,
    )

    errs: list[str] = []
    used = {"markets": SEED, "draws_rng": fe.EvalConfig(horizon=1).seed}
    for p in regs:
        errs += validate_runtime(p, supported_methods())
        rs = RuntimeSpec.from_prereg(p)
        errs += check_binding(rs, code=code_sha256(ROOT), lock=lock_sha256(ROOT),
                              vintage=f"generated: seed {SEED}", seeds=used)  # fmt: skip
        if set(rs.methods) != set(METHODS):
            errs.append(f"{p.experiment_id}: registered methods differ from the runner's")
        for d in DGPS:
            if rs.pairs(p, world=d) != PAIRS:
                errs.append(f"{p.experiment_id}: comparisons for {d} differ from PAIRS")
    return errs


def main() -> None:
    regs = [
        Preregistration.from_toml(p) for p in sorted((ROOT / "configs" / "phase9").glob(PATTERN))
    ]
    reg = Registry(REG)
    known = {e["experiment_id"] for e in reg.verify()}
    for p in regs:  # the smoke run too: Phase 9 registers BEFORE its dry run (R-8-14)
        if p.experiment_id not in known:
            raise SystemExit(f"{p.experiment_id} is not registered: register it before running")
        reg.check_unchanged(p)
    if REPL:  # registration-to-runtime consistency and binding (PR #12 audit B)
        errs = check_replication(regs)
        if errs:
            raise SystemExit("STOP:\n  " + "\n  ".join(errs))
    out_dir = Path("/tmp/phase9-smoke") if SMOKE else OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    with mp.get_context("fork").Pool(len(DGPS)) as pool:
        results = pool.map(run_dgp, DGPS)
    for p in regs:
        reg.check_unchanged(p)
    family: dict[str, Any] = {}
    if not SMOKE:
        for H in HORIZONS:
            for key, field in (("", "tests"), (":european", None), (":american", None),
                               (":ablation", "ablation_tests"), (":vs_g", "vs_strongest_g_tests"),
                               (":point", "point_tests")):  # fmt: skip
                tests = []
                for r in results:
                    b = r["by_horizon"][str(H)]
                    src = b[field] if field else b["tests_by_style"][key[1:]]
                    tests += [dict(t, dgp=r["dgp"]) for t in src]
                fe.holm_adjust(tests)
                family[f"{H}{key}"] = tests
    meta = {
        "SYNTHETIC": "every number comes from simulated markets; none is market data",
        "registrations": {p.experiment_id: p.sha256 for p in regs},
        "fingerprints": {r["dgp"]: r["fingerprint"] for r in results},
        "market_seed": SEED,
        "protocol": "v2",
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "timing_s": {r["dgp"]: r["timing_s"] for r in results},
        "peak_rss_gib": {r["dgp"]: r["peak_rss_gib"] for r in results},
    }
    for r in results:
        (out_dir / f"{r['dgp']}.json").write_text(json.dumps(r, indent=1, sort_keys=True,
                                                             default=str) + "\n")  # fmt: skip
    if not SMOKE:
        (out_dir / "inference.json").write_text(json.dumps(family, indent=1, sort_keys=True,
                                                           default=str) + "\n")  # fmt: skip
        meta["results_sha256"] = canonical_sha256(
            _finite(json.loads(json.dumps(family, default=str)))
        )
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    if not SMOKE:
        for p in regs:
            reg.log("results", p.experiment_id, {"results_sha256": meta["results_sha256"]})
    print("done", json.dumps(meta["timing_s"]), "peak GiB", meta["peak_rss_gib"])


if __name__ == "__main__":
    main()
