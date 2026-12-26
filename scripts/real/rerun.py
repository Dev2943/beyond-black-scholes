"""Governed re-run after the H5 fold-audit correction (LOCAL ONLY, on the owner's Mac).

docs/phase10/h5-fold-audit.md has the procedure. None of these steps opens a run's
results, downloads data, rebuilds the panel or reads the holdout.

    uv run --no-sync python scripts/real/rerun.py runs --experiment REAL-10A-DEV-H5
    uv run --no-sync python scripts/real/rerun.py withdraw --experiment REAL-10A-DEV-H5 \
        --run-dir data/wrds/reports/local/REAL-10A-DEV-H5/<stamp> \
        --name "Dev Golakiya" --reason "..."
    uv run --no-sync python scripts/real/rerun.py compare --old-experiment REAL-10A-DEV-H5 \
        --registration configs/real/drafts/REAL-10A-DEV2-H5.toml
    uv run --no-sync python scripts/real/rerun.py preview --zero-unit percent \
        --registration configs/real/drafts/REAL-10A-DEV2-H5.toml

- ``runs``: the experiment's recorded runs and withdrawals, from the registry only (run
  directory, status, re-run reason): how to find the run to withdraw;
- ``withdraw``: records in the registry that a run is withdrawn (its ``results`` entry
  stays; a withdrawn run can never be given to model selection);
- ``compare``: checks a re-registration draft against the old experiment's current
  registration: only the experiment id and the code fingerprint may differ;
- ``preview``: the fold audit's L5 evidence for every fold of a registration, from the
  observation cache's ORIGIN observations only: no method is fitted, no forecast made, no
  target outcome read. It shows, before a multi-hour run, whether any fold would be
  untestable (counts per fold only).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.validation import forecast_eval as fe  # noqa: E402
from amopt.validation import real_research as rr  # noqa: E402
from amopt.validation.governance import Preregistration, Registry  # noqa: E402


def _research() -> Any:
    """scripts/real/research.py (its paths, inputs and market), loaded as a module."""
    spec = importlib.util.spec_from_file_location("amopt_research_cli", ROOT / "scripts" /
                                                  "real" / "research.py")  # fmt: skip
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("step", choices=["runs", "withdraw", "compare", "preview"])
    ap.add_argument("--experiment")
    ap.add_argument("--old-experiment")
    ap.add_argument("--run-dir", type=Path)
    ap.add_argument("--registration", type=Path)
    ap.add_argument("--name")
    ap.add_argument("--reason")
    ap.add_argument("--zero-unit", choices=["percent", "decimal"])
    return ap


def main(argv: list[str] | None = None) -> None:
    a = build_parser().parse_args(argv)
    research = _research()
    reg_path: Path = research.REG
    if a.step == "runs":
        if not a.experiment:
            sys.exit("runs needs --experiment")
        mine = [e for e in Registry(reg_path).verify() if e["experiment_id"] == a.experiment]
        out = [{"seq": e["seq"], "kind": e["kind"], "utc": e["utc"],
                **{k: e["data"].get(k) for k in ("run_dir", "status", "rerun_reason", "reason")
                   if k in e["data"]}}
               for e in mine if e["kind"] in ("results", "withdrawal", "resume")]  # fmt: skip
        print(json.dumps(out, indent=1))
        return
    if a.step == "withdraw":
        if not (a.experiment and a.run_dir and a.name and a.reason):
            sys.exit("withdraw needs --experiment, --run-dir, --name and --reason")
        local = research.OUT / "reports" / "local"
        d = rr.resolve_run_dir(a.run_dir, local, a.experiment)
        rel = str(d.relative_to(local.resolve()))
        try:
            e = rr.withdraw(reg_path, a.experiment, rel, by=a.name, reason=a.reason)
        except ValueError as err:
            sys.exit(f"STOP: {err}")
        print(json.dumps({"seq": e["seq"], "kind": e["kind"], **e["data"]}, indent=1))
        return
    if a.registration is None:
        sys.exit(f"{a.step} needs --registration")
    new = Preregistration.from_toml(a.registration)
    if a.step == "compare":
        if not a.old_experiment:
            sys.exit("compare needs --old-experiment")
        probs = rr.rerun_registration_problems(reg_path, a.old_experiment, new)
        if probs:
            sys.exit("STOP: not a faithful re-registration:\n  " + "\n  ".join(probs))
        print(f"{new.experiment_id} equals the current registration of {a.old_experiment} in "
              "every field except the experiment id and the code fingerprint")  # fmt: skip
        return
    # preview
    if a.zero_unit is None:
        sys.exit("--zero-unit is required")
    from amopt.data.licensing import Purpose
    from amopt.forecasting.engine import TableCache
    from amopt.validation.obs_cache import CacheError, CacheKey, ObservationCache
    from amopt.validation.runtime_spec import RuntimeSpec

    research.acq.require_licence(research.LICENCES, Purpose.RESEARCH)
    proto, splits = research._protocol()
    inp = research._inputs(proto, splits, a.zero_unit)
    from dataclasses import replace

    proto = replace(proto, index_yield=inp.yields)
    binding = research._binding(inp)
    mk = research._market(proto, inp)
    cache = ObservationCache(research.OBS_CACHE, CacheKey.from_binding(binding, mk))
    if not cache.status().get("complete"):
        sys.exit(f"STOP: the observation cache {cache.dir.name} for this code is not complete: "
                 "run the migration and `research.py observe` first")  # fmt: skip
    try:
        obs = cache.load(TableCache(rate=float("nan"), max_tables=4096, memo_observations=True))
    except CacheError as err:
        sys.exit(f"STOP: observation cache: {err}")
    rs, run = RuntimeSpec.from_prereg(new), rr.RealRun.from_prereg(new)
    cfg = fe.EvalConfig(horizon=rs.horizons[0], n_draws=rs.n_draws,
                        initial_window=run.initial_window, test_size=run.test_size,
                        origin_step=run.origin_step, methods=rs.methods)  # fmt: skip
    pv = fe.fold_audit_preview(mk, obs, cfg)  # type: ignore[arg-type]
    print(json.dumps({"experiment": new.experiment_id, **pv}, indent=1))
    if pv["untestable_folds"] or pv["leak_folds"]:
        print(f"WARNING: untestable folds {pv['untestable_folds']}, folds with a future "
              f"listing {pv['leak_folds']}: the fold audit would fail; do not evaluate, send "
              "me this output (counts only)")  # fmt: skip


if __name__ == "__main__":
    main()
