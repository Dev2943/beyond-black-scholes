"""Phase 7 registered forecasting experiments (SYNTHETIC ONLY; nothing here is market data).

    UV_SYSTEM_CERTS=1 uv run --no-sync python -I scripts/phase7/experiments.py --r2

Runs the protocol-v2 replication EXP-7-SYN-R2-H{1,5,20} (registered before its markets
existed): checks the configs against artifacts/phase7/registry.jsonl, generates the two
synthetic markets with seed 13 (one process each), evaluates every method on the fixed
universe at h = 1, 5 (every origin) and 20 (every 5th origin) with per-target statuses, runs
the leakage checks, the early-exercise-premium study, the primary DM family (matched genuine
targets, Holm over the whole family) and the secondary tests (point losses; with fallbacks),
and writes docs/phase7/data/r2/*.json. The registrations are checked unchanged afterwards.

The earlier registered runs used protocol v1 and are reproduced at their own commits:
EXP-7-SYN-H* at 953e702 and EXP-7-SYN-R1-H* at a80eecf (`git switch --detach <commit>`, then
`experiments.py` or `experiments.py --replication`). This file no longer runs them, because
the evaluation code has changed (docs/phase7/review-pr10.md).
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

from amopt.validation import forecast_eval as fe  # noqa: E402
from amopt.validation.governance import Preregistration, Registry, canonical_sha256  # noqa: E402
from amopt.validation.synthetic_market import DGPS, generate  # noqa: E402

OUT = ROOT / "docs" / "phase7" / "data"
REG = ROOT / "artifacts" / "phase7" / "registry.jsonl"
HORIZONS = {1: 1, 5: 1, 20: 5}  # horizon -> origin step
METHODS = fe.METHODS_V2
#: the registered primary family per DGP: CRPS, matched genuine targets
PAIRS = [("frozen_iv", "persistence_dist")] + [
    (m, "frozen_iv") for m in METHODS if m not in ("persistence", "persistence_dist", "frozen_iv")
]
#: secondary (reported, not in the family): point losses against point persistence, and the
#: surface rules again with their frozen-IV fallbacks included
POINT_PAIRS = [("frozen_iv", "persistence"), ("persistence_dist", "persistence")]
_SURFACE_BASED = ("sticky_strike", "sticky_moneyness", "historical_joint", "garch", "har_rv")
FALLBACK_PAIRS = [(m, "frozen_iv") for m in _SURFACE_BASED]


def _finite(x: Any) -> Any:
    """A copy for hashing: non-finite floats (an untestable test's p) become None."""
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_finite(v) for v in x]
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


def _fingerprint(mk: Any) -> str:
    h = hashlib.sha256()
    for u in mk.underlyings:
        h.update(np.ascontiguousarray(mk.spot(u)).tobytes())
    for d in range(mk.n_days):
        q = mk.quotes(d)
        h.update(q.cids.tobytes() + q.bid.tobytes() + q.ask.tobytes())
    return h.hexdigest()


SMOKE = "--smoke" in sys.argv  # a tiny run of the same code into /tmp (not the experiment)
if not SMOKE and "--r2" not in sys.argv:
    raise SystemExit(
        "this driver runs only the protocol-v2 replication (--r2); EXP-7-SYN-H* reproduce at "
        "953e702 and EXP-7-SYN-R1-H* at a80eecf"
    )
# a smoke run must never touch the registered markets: it uses its own seed
SEED = 99 if SMOKE else 13
PATTERN = "EXP-7-SYN-R2-H*.toml"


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
        cfg = fe.EvalConfig(horizon=H, n_draws=200, origin_step=step, methods=METHODS)
        res = fe.evaluate(mk, tables, obs, cfg, progress=log)
        summ = fe.summarize(res, METHODS)
        tests = fe.dm_family(res, PAIRS, H, origin_step=step)
        point = fe.dm_family(res, POINT_PAIRS, H, loss="ae", origin_step=step)
        withfb = fe.dm_family(res, FALLBACK_PAIRS, H, origin_step=step, include_fallback=True)
        leak = fe.leakage_checks(mk, tables, obs, cfg, [300] if SMOKE else [600, 900])
        out["by_horizon"][str(H)] = {
            "summary": summ,
            "tests": tests,
            "secondary_point_tests": point,
            "secondary_with_fallback_tests": withfb,
            "leakage": leak,
            "fit_failures": res["fit_failures"],
            "numerical": res["numerical"],
            "cost_s": {k: round(v, 2) for k, v in res["cost_s"].items()},
            "fit_diagnostics_last_fold": res["fit_diagnostics_last_fold"],
            "excluded_target_not_quoted": res["excluded_target_not_quoted"],
            "folds": res["folds"],
            "max_target_day": res["max_target_day"],
            "seconds": round(time.perf_counter() - t1, 1),
        }
        log(f"h={H}: {summ['n_eligible']} eligible, {summ['n_common']} common, "
            f"leakage {leak['all_pass']}")  # fmt: skip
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
        if SMOKE:  # engineering run on seed 99: no registered market is touched
            continue
        if p.experiment_id not in known:
            raise SystemExit(f"{p.experiment_id} is not registered: register it before running")
        reg.check_unchanged(p)
    out_dir = Path("/tmp/phase7-smoke") if SMOKE else OUT / "r2"
    out_dir.mkdir(parents=True, exist_ok=True)
    with mp.get_context("fork").Pool(len(DGPS)) as pool:
        results = pool.map(run_dgp, DGPS)
    for p in regs if not SMOKE else []:
        reg.check_unchanged(p)
    # Holm across each registration's primary family (both DGPs, eight comparisons each);
    # an untestable member stays in the family with p = 1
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
        "protocol": "v2",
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
    meta["results_sha256"] = canonical_sha256(_finite(json.loads(json.dumps(family, default=str))))
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    if not SMOKE:
        for p in regs:
            reg.log("results", p.experiment_id, {"results_sha256": meta["results_sha256"]})
    print("done", json.dumps(meta["timing_s"]))


if __name__ == "__main__":
    main()
