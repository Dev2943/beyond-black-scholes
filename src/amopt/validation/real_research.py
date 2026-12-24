"""Governed real-data research runs (LOCAL ONLY; corrected after the PR #12 audit).

Nothing here downloads data or reads credentials. Before anything is evaluated, a run is
REFUSED unless:
1. its registration is in the hash-chained registry, unchanged, and passes
   ``runtime_spec.validate_runtime``: every primary hypothesis maps to exactly one
   comparison; benchmark ids resolve; methods are supported; styles and horizons agree;
2. the owner has recorded an explicit authorization for it (``authorize``);
3. the leakage audit configuration is sufficient: at least two distinct registered
   origins, each an exchange session of the market that lies in the evaluation period (after
   the initial window plus h plus the 21-day fold gap, at least h sessions before the
   holdout);
4. the run's code, dependency lock, dataset vintage, seeds and input fingerprints (panel,
   supporting inputs, protocol) equal those bound in the registration;
5. no earlier completed run exists, unless a re-run reason of at least 20 characters is
   given. Each run writes to a NEW directory.

The run executes:
- the evaluation (every evaluated fold of an ML method is audited);
- the registered L1/L2/L6 leakage checks at every registered origin;
- the ML audit at those origins;
- the registered inference: DM on matched genuine targets with Holm over the WHOLE
  registered family (an untestable member stays in it with p = 1).

**VALID requires every mandatory check to have RUN and PASSED.** That means leakage at every
origin; the fold audit of every fold for every ML method; and a complete inference family
of the registered size. Otherwise the run is INVALID: it is recorded, and its shareable
summary carries no performance number.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from amopt.core.hashing import canonical_sha256
from amopt.forecasting.arch_ml import ML_METHODS
from amopt.forecasting.engine import TableCache
from amopt.forecasting.real_data import RealMarket
from amopt.validation import forecast_eval as fe
from amopt.validation.governance import Preregistration, Registry
from amopt.validation.ml_audit import ml_audit
from amopt.validation.runtime_spec import RuntimeSpec, check_binding, validate_runtime

__all__ = [
    "MIN_LEAKAGE_ORIGINS",
    "RealRun",
    "authorize",
    "check_leakage_origins",
    "fingerprint_inputs",
    "run_registered",
    "supported_methods",
]

MIN_LEAKAGE_ORIGINS = 2
FOLD_GAP = 21  # forecast_eval.leakage_checks fits at t - h - 21


def file_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _canon(x: Any) -> Any:
    """JSON-ready copy: mapping keys and dates become ISO strings, tuples become lists, and
    floats are written with repr precision (so the hash sees every bit)."""
    if isinstance(x, Mapping):
        return {str(k): _canon(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_canon(v) for v in x]
    if isinstance(x, float):
        return repr(x)
    if x is None or isinstance(x, bool | int | str):
        return x
    return str(x)  # dates


def fingerprint_inputs(inputs: Mapping[str, Any]) -> str:
    """Canonical sha256 of the supporting inputs (spots, dividends, curves, yields)."""
    return canonical_sha256(_canon(inputs))


def supported_methods() -> set[str]:
    from amopt.forecasting.arch_g import G_METHODS

    return {*fe.METHODS_V2, *G_METHODS, *ML_METHODS}


@dataclass(frozen=True)
class RealRun:
    """The real-data part of ``[runtime]`` (``[runtime.real]``)."""

    initial_window: int
    test_size: int
    origin_step: int
    leakage_origins: tuple[str, ...]

    @classmethod
    def from_prereg(cls, p: Preregistration) -> RealRun:
        r = p.content.get("runtime", {}).get("real")
        if not isinstance(r, Mapping):
            raise ValueError(f"{p.experiment_id}: no [runtime.real] section")
        return cls(int(r["initial_window"]), int(r["test_size"]), int(r["origin_step"]),
                   tuple(str(x) for x in r["leakage_origins"]))  # fmt: skip


def check_leakage_origins(
    origins: Sequence[str], days: Sequence[date], *, initial_window: int, H: int, holdout_start: int
) -> list[str]:
    """Problems with the registered leakage-audit origins (empty list = sufficient)."""
    errs = []
    if len(set(origins)) < MIN_LEAKAGE_ORIGINS:
        errs.append(f"at least {MIN_LEAKAGE_ORIGINS} distinct leakage origins are required "
                    f"(got {len(set(origins))})")  # fmt: skip
    if len(set(origins)) != len(origins):
        errs.append("duplicate leakage origins")
    lo, hi = initial_window + H + FOLD_GAP, holdout_start - H - 1
    day_list = list(days)
    for o in origins:
        try:
            d = date.fromisoformat(o)
        except ValueError:
            errs.append(f"leakage origin {o!r} is not an ISO date")
            continue
        if d not in day_list:
            errs.append(f"leakage origin {o} is not a session of the market")
            continue
        i = day_list.index(d)
        if not lo <= i <= hi:
            errs.append(
                f"leakage origin {o} (session {i}) is outside the evaluation period [{lo}, {hi}]"
            )
    return errs


def authorize(registry: Path, experiment_id: str, *, by: str, statement: str) -> dict[str, Any]:
    """The owner's explicit authorization to evaluate a registered real-data experiment."""
    if len(statement.strip()) < 20 or not by.strip():
        raise ValueError("an authorization needs the owner's name and a statement (>= 20 chars)")
    reg = Registry(registry)
    if experiment_id not in {e["experiment_id"] for e in reg.verify() if e["kind"] == "register"}:
        raise ValueError(f"{experiment_id} is not registered")
    return reg.log("authorization", experiment_id, {"by": by, "statement": statement})


def run_registered(
    *,
    registration: Path,
    registry: Path,
    market: RealMarket,
    actual_binding: Mapping[str, Any],
    out_local: Path,
    out_shareable: Path,
    assert_shareable: Callable[[Any], None],
    rerun_reason: str | None = None,
    progress: Callable[[str], None] | None = None,
    resume: Path | None = None,
) -> dict[str, Any]:
    """``actual_binding``: code, lock, vintage, seeds, inputs (panel_sha256, inputs_sha256,
    protocol_sha256) as computed for THIS run. ``resume``: an INCOMPLETE run directory of the
    same experiment, started with the identical binding (Phase 10A); its completed folds are
    reused, and the resumption is logged."""
    prereg = Preregistration.from_toml(registration)
    reg = Registry(registry)
    entries = reg.verify()
    ids = {e["experiment_id"] for e in entries if e["kind"] == "register"}
    if prereg.experiment_id not in ids:
        raise SystemExit(f"STOP: {prereg.experiment_id} is not registered (register first)")
    reg.check_unchanged(prereg)
    if prereg.content["price_provenance"] != "observed_market":
        raise SystemExit('STOP: a real-data run needs price_provenance = "observed_market"')
    bad = validate_runtime(prereg, supported_methods())
    if bad:
        raise SystemExit("STOP: the registration is not runnable:\n  " + "\n  ".join(bad))
    rs, rr = RuntimeSpec.from_prereg(prereg), RealRun.from_prereg(prereg)
    if not any(e["kind"] == "authorization" and e["experiment_id"] == prereg.experiment_id
               for e in entries):  # fmt: skip
        raise SystemExit(f"STOP: {prereg.experiment_id} has no recorded owner authorization")
    H = rs.horizons[0]
    bad = check_leakage_origins(rr.leakage_origins, market.days, initial_window=rr.initial_window,
                                H=H, holdout_start=market.holdout_start)  # fmt: skip
    bad += check_binding(rs, code=actual_binding["code"], lock=actual_binding["lock"],
                         vintage=actual_binding["vintage"], seeds=actual_binding["seeds"],
                         inputs=actual_binding["inputs"])  # fmt: skip
    if bad:
        raise SystemExit("STOP: the run differs from its registration:\n  " + "\n  ".join(bad))
    started = {"registration_sha256": prereg.sha256, "binding": _canon(dict(actual_binding))}
    if resume is not None:
        if resume.parent != out_local / prereg.experiment_id or not resume.is_dir():
            raise SystemExit(f"STOP: {resume} is not a run directory of {prereg.experiment_id}")
        if (resume / "results.json").exists():
            raise SystemExit(f"STOP: {resume} is complete; a completed run is never resumed")
        bf = resume / "binding.json"
        if not bf.exists() or json.loads(bf.read_text()) != started:
            raise SystemExit("STOP: the run to resume was started with a different binding")
        reg.log("resume", prereg.experiment_id, {"run_dir": str(resume.relative_to(out_local))})
        args = (out_local, out_shareable, assert_shareable, rerun_reason, progress)
        return _execute(prereg, reg, market, rs, rr, H, actual_binding, resume, resume.name, *args)
    done = [
        e for e in entries if e["experiment_id"] == prereg.experiment_id and e["kind"] == "results"
    ]
    if done and not (rerun_reason and len(rerun_reason.strip()) >= 20):
        raise SystemExit(f"STOP: {prereg.experiment_id} already has {len(done)} recorded run(s); "
                         "a re-run needs --rerun-reason (at least 20 characters)")  # fmt: skip
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = out_local / prereg.experiment_id / stamp
    if run_dir.exists():
        raise SystemExit(f"STOP: {run_dir} exists; refusing to overwrite")
    run_dir.mkdir(parents=True)
    (run_dir / "binding.json").write_text(json.dumps(started))
    return _execute(prereg, reg, market, rs, rr, H, actual_binding, run_dir, stamp, out_local,
                    out_shareable, assert_shareable, rerun_reason, progress)  # fmt: skip


def _execute(
    prereg: Preregistration,
    reg: Registry,
    market: RealMarket,
    rs: RuntimeSpec,
    rr: RealRun,
    H: int,
    actual_binding: Mapping[str, Any],
    run_dir: Path,
    stamp: str,
    out_local: Path,
    out_shareable: Path,
    assert_shareable: Callable[[Any], None],
    rerun_reason: str | None,
    progress: Callable[[str], None] | None,
) -> dict[str, Any]:
    tables = TableCache(rate=math.nan)  # every rate is explicit (rate_on / frozen at origins)
    obs = fe.observe_all(market, tables, market.holdout_start - 1)  # type: ignore[arg-type]
    cfg = fe.EvalConfig(horizon=H, n_draws=rs.n_draws, initial_window=rr.initial_window,
                        test_size=rr.test_size, origin_step=rr.origin_step, methods=rs.methods,
                        seed=int(rs.seeds.get("draws", 0)))  # fmt: skip
    run_key = canonical_sha256(
        {"registration": prereg.sha256, "binding": _canon(dict(actual_binding))}
    )
    res = fe.evaluate(market, tables, obs, cfg, progress=progress,  # type: ignore[arg-type]
                      checkpoint=run_dir / "folds", run_key=run_key)  # fmt: skip
    summ = fe.summarize(res, cfg.methods)
    origins = [market.days.index(date.fromisoformat(d)) for d in rr.leakage_origins]
    leak = fe.leakage_checks(market, tables, obs, cfg, origins)  # type: ignore[arg-type]
    # the registered family, in registration order, every member kept (untestable: p = 1)
    prim = rs.primary(prereg)
    tests: list[dict[str, Any]] = []
    for c in prim:
        got = fe.dm_family(res, [(c.candidate, c.benchmark)], H, origin_step=rr.origin_step,
                           style=None if c.style == "all" else c.style)  # fmt: skip
        tests += [dict(x, hypothesis=c.hypothesis, style=c.style) for x in got]
    fe.holm_adjust(tests)
    ml = [m for m in rs.methods if m in ML_METHODS]
    audit: dict[str, Any] = {"methods": ml, "origins": {}}
    for t in origins if ml else ():
        cut = t - H - FOLD_GAP
        _, failed, diag, _ = fe._fit_all(market, obs, ml, cut, H)  # type: ignore[arg-type]
        listed = [market.contracts[int(obs[t].cids[i])].listed
                  for i in fe.universe(market, obs, t, H)]  # type: ignore[arg-type]  # fmt: skip
        audit["origins"][str(t)] = ml_audit(diag, methods=ml, cut=cut, origin=t, H=H,
                                            listed=listed, failed=failed)  # fmt: skip
    fold = res.get("fold_audit", {})
    ran = {
        "leakage_at_every_origin": len(origins) >= MIN_LEAKAGE_ORIGINS
        and all(f"{t}:detail" in leak for t in origins),
        "ml_origin_audit": (not ml) or len(audit["origins"]) == len(origins),
        "ml_fold_audit": (not ml) or fold.get("folds_audited") == res.get("folds"),
        "inference_family_complete": len(tests) == len(prim) and len(prim) > 0,
    }
    passed = {
        "leakage": bool(leak.get("all_pass")),
        "ml_origin_audit": all(a["all_pass"] for a in audit["origins"].values()),
        "ml_fold_audit": (not ml) or bool(fold.get("all_pass")),
    }
    status = "VALID" if all(ran.values()) and all(passed.values()) else "INVALID"
    local = {"status": status, "experiment_id": prereg.experiment_id,
             "registration_sha256": prereg.sha256, "binding": dict(actual_binding),
             "checks_ran": ran, "checks_passed": passed, "leakage": leak, "ml_audit": audit,
             "fold_audit": fold, "summary": summ, "tests": tests, "rerun_reason": rerun_reason,
             "rows": res["rows"], "market_params": market.params}  # fmt: skip
    (run_dir / "results.json").write_text(json.dumps(local, default=str))
    share: dict[str, Any] = {"status": status, "experiment_id": prereg.experiment_id,
                             "checks_ran": ran, "checks_passed": passed}  # fmt: skip
    if status == "VALID":
        keys = ("hypothesis", "candidate", "benchmark", "style", "n_targets", "n_dates",
                "mean_diff", "p", "p_holm", "reject_holm", "untestable")  # fmt: skip
        share |= {"availability": summ["availability"], "own_genuine": summ["own_genuine"],
                  "tests": [{k: t.get(k) for k in keys} for t in tests]}  # fmt: skip
    else:
        share["note"] = "INVALID: a mandatory check did not run or failed; results withdrawn"
    assert_shareable(json.loads(json.dumps(share, default=str)))
    sd = out_shareable / prereg.experiment_id
    sd.mkdir(parents=True, exist_ok=True)
    sp = sd / f"{stamp}.json"
    if sp.exists():
        raise SystemExit(f"STOP: {sp} exists; refusing to overwrite")
    sp.write_text(json.dumps(share, indent=1, default=str))
    reg.log("results", prereg.experiment_id,
            {"status": status, "run_dir": str(run_dir.relative_to(out_local)),
             "rerun_reason": rerun_reason})  # fmt: skip
    return {"status": status, "run_dir": str(run_dir), "shareable": str(sp)}


def styles_supported(market: RealMarket) -> Sequence[str]:
    return sorted({"american" if c.american else "european" for c in market.contracts})
