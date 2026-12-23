"""Phase 7 registered forecasting experiments (SYNTHETIC ONLY; nothing here is market data).

    UV_SYSTEM_CERTS=1 uv run --no-sync python -I scripts/phase7/experiments.py

Checks configs/phase7/EXP-7-SYN-H{1,5,20}.toml against artifacts/phase7/registry.jsonl
(registered before any result), generates the two synthetic markets (one process each),
evaluates every method at h = 1, 5 (every origin) and 20 (every 5th origin), runs the leakage
checks, the early-exercise-premium study and the DM / Holm inference, and writes
docs/phase7/data/*.json. The registrations are checked unchanged afterwards.
"""

from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.forecasting.methods import METHODS  # noqa: E402
from amopt.validation import forecast_eval as fe  # noqa: E402
from amopt.validation.governance import Preregistration, Registry, canonical_sha256  # noqa: E402
from amopt.validation.synthetic_market import DGPS, generate  # noqa: E402

OUT = ROOT / "docs" / "phase7" / "data"
REG = ROOT / "artifacts" / "phase7" / "registry.jsonl"
HORIZONS = {1: 1, 5: 1, 20: 5}  # horizon -> origin step
PAIRS = [("frozen_iv", "persistence")] + [
    (m, "frozen_iv") for m in METHODS if m not in ("persistence", "frozen_iv")
]


def _fingerprint(mk: Any) -> str:
    h = hashlib.sha256()
    for u in mk.underlyings:
        h.update(np.ascontiguousarray(mk.spot(u)).tobytes())
    for d in range(mk.n_days):
        q = mk.quotes(d)
        h.update(q.cids.tobytes() + q.bid.tobytes() + q.ask.tobytes())
    return h.hexdigest()


SMOKE = "--smoke" in sys.argv  # a tiny run of the same code into /tmp (not the experiment)
# --replication: the registered replication EXP-7-SYN-R1-H* (fresh markets, seed 11)
REPLICATION = "--replication" in sys.argv
SEED = 11 if REPLICATION else 7
PATTERN = "EXP-7-SYN-R1-H*.toml" if REPLICATION else "EXP-7-SYN-H*.toml"


def run_dgp(dgp: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    log = lambda m: print(f"[{dgp}] {m}", flush=True)  # noqa: E731
    n_days, hold = (400, 60) if SMOKE else (1250, 250)
    mk, tables = generate(dgp, n_days=n_days, holdout=hold, seed=SEED, progress=True)
    t_gen = time.perf_counter() - t0
    log(f"generated in {t_gen:.0f} s, {tables.built} American tables")
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    t_obs = time.perf_counter() - t0 - t_gen
    obs_fail: dict[str, int] = {}
    for o in obs.values():
        for k, v in o.failures.items():
            obs_fail[k] = obs_fail.get(k, 0) + v
    out: dict[str, Any] = {
        "dgp": dgp,
        "params": mk.params,
        "fingerprint": _fingerprint(mk),
        "n_days": mk.n_days,
        "holdout_start": mk.holdout_start,
        "observation_failures": obs_fail,
        "timing_s": {"generate": round(t_gen, 1), "observe": round(t_obs, 1)},
        "by_horizon": {},
    }
    for H, step in HORIZONS.items():
        t1 = time.perf_counter()
        cfg = fe.EvalConfig(horizon=H, n_draws=200, origin_step=step)
        res = fe.evaluate(mk, tables, obs, cfg, progress=log)
        n_rows = len(res["rows"])
        avail = [m for m in METHODS if sum(m in r for r in res["rows"]) >= 0.95 * n_rows]
        summ = fe.summarize(res, avail)
        tests = fe.dm_family(res, PAIRS, H, origin_step=step)
        leak = fe.leakage_checks(mk, tables, obs, cfg, [300] if SMOKE else [600, 900])
        out["by_horizon"][str(H)] = {
            "summary": summ,
            "tests": tests,
            "leakage": leak,
            "fit_failures": res["fit_failures"],
            "numerical": res["numerical"],
            "cost_s": {k: round(v, 2) for k, v in res["cost_s"].items()},
            "fit_diagnostics_last_fold": res["fit_diagnostics_last_fold"],
            "excluded_target_not_quoted": res["excluded_target_not_quoted"],
            "methods_scored_on_common_targets": avail,
            "folds": res["folds"],
            "max_target_day": res["max_target_day"],
            "seconds": round(time.perf_counter() - t1, 1),
        }
        log(f"h={H}: {summ['n_targets']} common targets, leakage {leak['all_pass']}")
    eval_days = list(range(260, mk.holdout_start - 1, 10 if not SMOKE else 40))
    out["eep"] = fe.eep_study(mk, obs, eval_days)
    out["timing_s"]["total"] = round(time.perf_counter() - t0, 1)
    return out


def main() -> None:
    regs = [
        Preregistration.from_toml(p) for p in sorted((ROOT / "configs" / "phase7").glob(PATTERN))
    ]
    reg = Registry(REG)
    known = {e["experiment_id"] for e in reg.verify()}
    for p in regs:
        if p.experiment_id not in known:
            raise SystemExit(f"{p.experiment_id} is not registered: register it before running")
        reg.check_unchanged(p)
    out_dir = Path("/tmp/phase7-smoke") if SMOKE else OUT / "replication" if REPLICATION else OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    with mp.get_context("fork").Pool(len(DGPS)) as pool:
        results = pool.map(run_dgp, DGPS)
    for p in regs:
        reg.check_unchanged(p)
    # Holm across each registration's primary family (both DGPs, nine comparisons each)
    family = {}
    for H in HORIZONS:
        tests = []
        for r in results:
            for t in r["by_horizon"][str(H)]["tests"]:
                tests.append(dict(t, dgp=r["dgp"]))
        fe.holm_adjust(tests)
        family[str(H)] = tests
    meta = {
        "SYNTHETIC": "every number comes from simulated markets; none is market data",
        "registrations": {p.experiment_id: p.sha256 for p in regs},
        "fingerprints": {r["dgp"]: r["fingerprint"] for r in results},
        "market_seed": SEED,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "timing_s": {r["dgp"]: r["timing_s"] for r in results},
    }
    for r in results:
        (out_dir / f"{r['dgp']}.json").write_text(
            json.dumps(r, indent=1, sort_keys=True, default=str) + "\n"
        )
    (out_dir / "inference.json").write_text(
        json.dumps(family, indent=1, sort_keys=True, default=str) + "\n"
    )
    meta["results_sha256"] = canonical_sha256(json.loads(json.dumps(family, default=str)))
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    if not SMOKE:
        for p in regs:
            reg.log("results", p.experiment_id, {"results_sha256": meta["results_sha256"]})
    print("done", json.dumps(meta["timing_s"]))


if __name__ == "__main__":
    main()
