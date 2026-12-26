"""Governed real-data research runs (LOCAL ONLY; corrected after the PR #12 audit).

Nothing here downloads data or reads credentials. Before anything is evaluated, a run is
REFUSED unless:
1. its registration is in the hash-chained registry, unchanged, and passes
   ``runtime_spec.validate_runtime``: every primary hypothesis maps to exactly one
   comparison; benchmark ids resolve; methods are supported; styles and horizons agree;
2. the owner has recorded an explicit authorization for THIS registration (``authorize``): the
   authorization names the registration's sha256 and is recorded after its latest
   registration or amendment, so an amended registration needs a new authorization;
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
of the registered size; and the selection evidence (every method's ``forecast_ms`` and
``lookahead`` counters, persisted with the rows in ``results.json``). Otherwise the run is
INVALID: it is recorded, and its shareable summary carries no performance number.

``check_selection_runs`` verifies that the runs given to model selection belong together:
each is the recorded, VALID, authorized, NOT withdrawn run of a current registration at the
horizon it is given for, and the runs share code, lock, dataset vintage, inputs and
protocol settings. ``withdraw`` records a withdrawal; ``rerun_registration_problems``
checks that a re-registration under corrected code changes nothing but its id and code
(H5 fold-audit correction, docs/phase10/h5-fold-audit.md).

Paths (``resume``, the selection run directories) may be relative: they are resolved against
the current directory and must lie under the run's ``out_local/<experiment>/``.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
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
    "check_selection_runs",
    "fingerprint_inputs",
    "resolve_run_dir",
    "run_registered",
    "supported_methods",
]

#: the counters every evaluated method must have in a VALID run (model selection needs them)
SELECTION_COUNTERS = ("forecast_ms", "lookahead")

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


#: methods the real panel cannot support, with the reason: never registered on it
REAL_UNAVAILABLE = {
    "har_rv": "no realized-variance (intraday) series in the real data; none is fabricated, "
    "so HAR-RV is unavailable (its fit fails explicitly)",
}


def supported_real_methods() -> set[str]:
    """``supported_methods`` minus ``REAL_UNAVAILABLE``: what a real-data registration may name."""
    return supported_methods() - set(REAL_UNAVAILABLE)


def unavailable_method_errors(prereg: Preregistration) -> list[str]:
    """An explicit reason for each registered method the real panel cannot support."""
    rt = prereg.content.get("runtime") or {}
    named = {*rt.get("methods", []), *rt.get("benchmark_methods", [])}
    for c in rt.get("comparisons", []) or []:
        named |= {c.get("candidate"), c.get("benchmark")}
    return [f"{m} is unavailable on the real panel: {why}"
            for m, why in REAL_UNAVAILABLE.items() if m in named]  # fmt: skip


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


def authorize(
    registry: Path, experiment_id: str, *, registration: Path, by: str, statement: str
) -> dict[str, Any]:
    """The owner's explicit authorization to evaluate one registered real-data experiment, as
    registered NOW: it records the registration file's sha256, which must equal the
    registry's current registration of ``experiment_id``."""
    if len(statement.strip()) < 20 or not by.strip():
        raise ValueError("an authorization needs the owner's name and a statement (>= 20 chars)")
    prereg = Preregistration.from_toml(registration)
    if prereg.experiment_id != experiment_id:
        raise ValueError(f"{registration} registers {prereg.experiment_id}, not {experiment_id}")
    reg = Registry(registry)
    if experiment_id not in {e["experiment_id"] for e in reg.verify() if e["kind"] == "register"}:
        raise ValueError(f"{experiment_id} is not registered")
    reg.check_unchanged(prereg)
    return reg.log(
        "authorization",
        experiment_id,
        {"by": by, "statement": statement, "registration_sha256": prereg.sha256},
    )


def _authorized(entries: Sequence[Mapping[str, Any]], eid: str, sha: str) -> bool:
    """An authorization of registration ``sha`` recorded after its latest register/amend."""
    last = max((e["seq"] for e in entries if e["experiment_id"] == eid
                and e["kind"] in ("register", "amend")), default=None)  # fmt: skip
    return last is not None and any(
        e["kind"] == "authorization"
        and e["experiment_id"] == eid
        and e["seq"] > last
        and (e.get("data") or {}).get("registration_sha256") == sha
        for e in entries
    )


def resolve_run_dir(path: Path, out_local: Path, experiment_id: str | None = None) -> Path:
    """``path`` (relative to the current directory, or absolute) resolved, checked to be a
    directory directly under ``out_local/<experiment>/``. ``experiment_id`` None: any."""
    p = (path if path.is_absolute() else Path.cwd() / path).resolve()
    base = out_local.resolve()
    parent = p.parent
    if not p.is_dir():
        raise SystemExit(f"STOP: {path} (resolved: {p}) is not a directory")
    if parent.parent != base or (experiment_id is not None and parent.name != experiment_id):
        where = base / (experiment_id or "<experiment>")
        raise SystemExit(f"STOP: {path} (resolved: {p}) is not a run directory under {where}/")
    return p


#: registration fields that legitimately differ between horizons of one experiment family
_PER_HORIZON = re.compile(
    r"^\.(experiment_id|title|hypotheses\[\d+\]\.statement|inference\.(hac_lag|bootstrap_block)"
    r"|splits\.(embargo|horizon)|runtime\.horizons|runtime\.real\.leakage_origins)$"
)


def _flat(x: Any, path: str = "") -> dict[str, Any]:
    if isinstance(x, Mapping):
        out: dict[str, Any] = {}
        for k, v in x.items():
            out |= _flat(v, f"{path}.{k}")
        return out
    if isinstance(x, list) and x and all(isinstance(v, Mapping) for v in x):
        out = {}
        for i, v in enumerate(x):
            out |= _flat(v, f"{path}[{i}]")
        return out
    return {path: x}


def check_selection_runs(
    runs: Mapping[int, Path], *, registry: Path, out_local: Path
) -> dict[int, dict[str, Any]]:
    """The ``results.json`` of each run given to model selection, after checking that they
    belong together (PR #13 F6). Each run must be:

    * a run directory under ``out_local/<experiment>/`` (relative paths: current directory);
    * VALID, evaluated at the horizon it is given for, and complete in its selection evidence;
    * the run the registry recorded (a VALID ``results`` entry for that directory), of the
      experiment's CURRENT registration (not amended since), authorized for that registration
      before the run was recorded; that registration's horizon is the one given.

    Across the runs: the same code, lock, dataset vintage and inputs (panel, supporting
    inputs, protocol), and registrations that agree on every field except the per-horizon
    ones (ids, wording, HAC lag, bootstrap block, embargo, horizon, leakage origins).
    Raises ``SystemExit`` listing every problem."""
    reg = Registry(registry)
    entries = reg.verify()
    base = out_local.resolve()
    problems: list[str] = []
    loaded: dict[int, dict[str, Any]] = {}
    contents: dict[int, Mapping[str, Any]] = {}
    for H, path in sorted(runs.items()):
        d = resolve_run_dir(path, out_local)
        eid, rel = d.parent.name, str(d.relative_to(base))
        f = d / "results.json"
        if not f.exists():
            problems.append(f"h = {H}: {rel} has no results.json (incomplete run)")
            continue
        r: dict[str, Any] = json.loads(f.read_text())
        loaded[H] = r
        if r.get("status") != "VALID":
            problems.append(f"h = {H}: {rel} is {r.get('status')}, not VALID")
        if r.get("experiment_id") != eid:
            problems.append(f"h = {H}: {rel} belongs to {r.get('experiment_id')}, not {eid}")
        if r.get("horizon") != H:
            problems.append(f"h = {H}: {rel} was evaluated at horizon {r.get('horizon')!r}")
        if not isinstance(r.get("numerical"), Mapping) or r.get("missing_selection_evidence"):
            problems.append(f"h = {H}: {rel} lacks recorded selection evidence (counters)")
        sha = r.get("registration_sha256")
        mine = [e for e in entries if e["experiment_id"] == eid]
        regs = [e for e in mine if e["kind"] in ("register", "amend")]
        if not regs:
            problems.append(f"h = {H}: {eid} is not registered")
            continue
        cur = regs[-1]
        contents[H] = cur["data"]["content"]
        now = str(cur["data"]["prereg_sha256"])
        if now != sha:
            problems.append(f"h = {H}: {rel} ran under registration {str(sha)[:12]}, but {eid} "
                            f"is now {now[:12]} (amended since)")  # fmt: skip
        if contents[H].get("runtime", {}).get("horizons") != [H]:
            problems.append(f"h = {H}: {eid} is registered for horizons "
                            f"{contents[H].get('runtime', {}).get('horizons')}")  # fmt: skip
        rec = [e for e in mine if e["kind"] == "results" and e["data"].get("run_dir") == rel]
        if not rec or rec[-1]["data"].get("status") != "VALID":
            problems.append(f"h = {H}: the registry records no VALID result for {rel}")
            continue
        if any(e["kind"] == "withdrawal" and e["data"].get("run_dir") == rel for e in mine):
            problems.append(f"h = {H}: {rel} is withdrawn")
            continue
        if not any(e["kind"] == "authorization" and cur["seq"] < e["seq"] < rec[-1]["seq"]
                   and (e.get("data") or {}).get("registration_sha256") == sha
                   for e in mine):  # fmt: skip
            problems.append(f"h = {H}: no authorization of registration {str(sha)[:12]} "
                            f"preceded the recorded run {rel}")  # fmt: skip
    if len(loaded) == len(runs) and len(runs) > 1:
        first, *rest = sorted(loaded)
        for H in rest:
            for k in ("code", "lock", "vintage", "inputs"):
                a_, b_ = (loaded[x].get("binding", {}).get(k) for x in (first, H))
                if a_ is None or a_ != b_:
                    problems.append(f"h = {first} and h = {H} differ in {k} (or it is missing)")
        if len(contents) == len(runs):
            fa = {k: v for k, v in _flat(contents[first]).items() if not _PER_HORIZON.match(k)}
            for H in rest:
                fb = {k: v for k, v in _flat(contents[H]).items() if not _PER_HORIZON.match(k)}
                diff = sorted(k for k in set(fa) | set(fb) if fa.get(k) != fb.get(k))
                if diff:
                    more = " ..." if len(diff) > 8 else ""
                    problems.append(f"h = {first} and h = {H} registrations differ in "
                                    f"{', '.join(diff[:8])}{more}")  # fmt: skip
    if problems:
        raise SystemExit("STOP: the selection inputs do not belong together:\n  "
                         + "\n  ".join(problems))  # fmt: skip
    return loaded


def withdraw(
    registry: Path, experiment_id: str, run_dir: str, *, by: str, reason: str
) -> dict[str, Any]:
    """Record that a completed run is WITHDRAWN (H5 fold-audit correction). Only the
    registry is read: the run's results are not opened. The run's ``results`` entry stays
    as it was; a withdrawn run can never be given to model selection."""
    if len(reason.strip()) < 20 or not by.strip():
        raise ValueError("a withdrawal needs the owner's name and a reason (>= 20 chars)")
    reg = Registry(registry)
    mine = [e for e in reg.verify() if e["experiment_id"] == experiment_id]
    rec = [e for e in mine if e["kind"] == "results" and e["data"].get("run_dir") == run_dir]
    if not rec:
        raise ValueError(f"the registry records no completed run {run_dir} of {experiment_id}")
    if any(e["kind"] == "withdrawal" and e["data"].get("run_dir") == run_dir for e in mine):
        raise ValueError(f"{run_dir} is already withdrawn")
    return reg.log("withdrawal", experiment_id, {
        "run_dir": run_dir, "status_recorded": rec[-1]["data"].get("status"),
        "results_seq": rec[-1]["seq"], "by": by, "reason": reason,
    })  # fmt: skip


#: the only registration fields a governed RE-RUN under corrected code may change
RERUN_MAY_DIFFER = frozenset({".experiment_id", ".runtime.code_sha256"})


def rerun_registration_problems(
    registry: Path, old_experiment_id: str, new: Preregistration
) -> list[str]:
    """Problems with ``new`` as the re-registration of ``old_experiment_id`` under a new
    experiment id and corrected code: every field except the experiment id and the code
    fingerprint must equal the old CURRENT registration (methods, hypotheses, splits,
    inference, thresholds, seeds, inputs, holdout statement, sensitivity analysis)."""
    reg = Registry(registry)
    entries = reg.verify()
    regs = [
        e
        for e in entries
        if e["experiment_id"] == old_experiment_id and e["kind"] in ("register", "amend")
    ]
    if not regs:
        return [f"{old_experiment_id} is not registered"]
    problems = []
    if any(e["experiment_id"] == new.experiment_id and e["kind"] == "register" for e in entries):
        problems.append(f"{new.experiment_id} is already registered")
    old = regs[-1]["data"]["content"]
    fa, fb = _flat(old), _flat(dict(new.content))
    diff = sorted(k for k in set(fa) | set(fb) if fa.get(k) != fb.get(k))
    extra = [k for k in diff if k not in RERUN_MAY_DIFFER]
    if extra:
        more = " ..." if len(extra) > 8 else ""
        problems.append(f"differs from {old_experiment_id} in {', '.join(extra[:8])}{more}")
    if ".runtime.code_sha256" not in diff:
        problems.append("the code fingerprint is unchanged: a re-run under the same code needs "
                        "no new registration")  # fmt: skip
    if new.experiment_id == old_experiment_id:
        problems.append("the re-registration needs a new experiment id")
    return problems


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
    observe_workers: int = 1,
    obs_cache: Path | None = None,
    heartbeat: float = 60.0,
) -> dict[str, Any]:
    """``actual_binding``: code, lock, vintage, seeds, inputs (panel_sha256, inputs_sha256,
    protocol_sha256) as computed for THIS run. ``resume``: an INCOMPLETE run directory of the
    same experiment, started with the identical binding (Phase 10A); its completed folds are
    reused, and the resumption is logged. ``observe_workers``: processes observing sessions
    in parallel (identical observations; not part of the binding). ``obs_cache``: the root
    of the shared observation cache (``obs_cache``): observations are built once for the
    binding, reused by every horizon and resumption, and spot-verified on each run."""
    prereg = Preregistration.from_toml(registration)
    reg = Registry(registry)
    entries = reg.verify()
    ids = {e["experiment_id"] for e in entries if e["kind"] == "register"}
    if prereg.experiment_id not in ids:
        raise SystemExit(f"STOP: {prereg.experiment_id} is not registered (register first)")
    reg.check_unchanged(prereg)
    if prereg.content["price_provenance"] != "observed_market":
        raise SystemExit('STOP: a real-data run needs price_provenance = "observed_market"')
    bad = unavailable_method_errors(prereg) + validate_runtime(prereg, supported_real_methods())
    if bad:
        raise SystemExit("STOP: the registration is not runnable:\n  " + "\n  ".join(bad))
    rs, rr = RuntimeSpec.from_prereg(prereg), RealRun.from_prereg(prereg)
    if not _authorized(entries, prereg.experiment_id, prereg.sha256):
        raise SystemExit(
            f"STOP: {prereg.experiment_id} has no owner authorization of its current "
            f"registration {prereg.sha256[:12]} (an amended registration needs a new one)"
        )
    H = rs.horizons[0]
    bad = check_leakage_origins(rr.leakage_origins, market.days, initial_window=rr.initial_window,
                                H=H, holdout_start=market.holdout_start)  # fmt: skip
    bad += check_binding(rs, code=actual_binding["code"], lock=actual_binding["lock"],
                         vintage=actual_binding["vintage"], seeds=actual_binding["seeds"],
                         inputs=actual_binding["inputs"])  # fmt: skip
    if bad:
        raise SystemExit("STOP: the run differs from its registration:\n  " + "\n  ".join(bad))
    out_local = out_local.resolve()
    started = {"registration_sha256": prereg.sha256, "binding": _canon(dict(actual_binding))}
    if resume is not None:
        resume = resolve_run_dir(resume, out_local, prereg.experiment_id)
        if (resume / "results.json").exists():
            raise SystemExit(f"STOP: {resume} is complete; a completed run is never resumed")
        bf = resume / "binding.json"
        if not bf.exists() or json.loads(bf.read_text()) != started:
            raise SystemExit("STOP: the run to resume was started with a different binding")
        reg.log("resume", prereg.experiment_id, {"run_dir": str(resume.relative_to(out_local))})
        args = (
            out_local,
            out_shareable,
            assert_shareable,
            rerun_reason,
            progress,
            observe_workers,
            obs_cache,
            heartbeat,
        )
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
                    out_shareable, assert_shareable, rerun_reason, progress,
                    observe_workers, obs_cache, heartbeat)  # fmt: skip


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
    observe_workers: int = 1,
    obs_cache: Path | None = None,
    heartbeat: float = 60.0,
) -> dict[str, Any]:
    # every rate is explicit (rate_on / frozen at origins). Bounded memory (Phase 10A memory
    # hotfix): observation tables are not kept, only their inverted values (memo), and at
    # most 4,096 target tables (one origin needs far fewer); values are unchanged
    tables = TableCache(rate=math.nan, max_tables=4096, memo_observations=True)
    obs_info: dict[str, Any] = {"source": "computed", "verified_sessions": []}
    if obs_cache is not None:
        # the shared observation cache (Phase 10A readiness): built or resumed, then loaded
        # with every integrity check, then spot-verified against a fresh computation
        from amopt.validation.obs_cache import CacheError, CacheKey, ObservationCache
        from amopt.validation.parallel_observe import ObservationWorkerError

        cache = ObservationCache(obs_cache, CacheKey.from_binding(actual_binding, market))
        try:
            built = cache.build(market, workers=observe_workers, progress=progress,
                                heartbeat=heartbeat)  # fmt: skip
            t_load = time.perf_counter()
            obs = cache.load(tables, progress=progress)
            t_load = time.perf_counter() - t_load
            vs = cache.verification_sessions(market)
            if progress is not None:
                progress(f"verifying sessions {vs} of the cache against a fresh computation")
            t_ver = time.perf_counter()
            verified = cache.verify(market, obs, vs)
            t_ver = time.perf_counter() - t_ver
        except CacheError as e:
            raise SystemExit(f"STOP: observation cache: {e}") from e
        except ObservationWorkerError as e:
            raise SystemExit(f"STOP: {e} (completed chunks are kept; rerun once fixed)") from e
        obs_info = {"source": "cache", "key": cache.key.digest, "dir": cache.dir.name, **built,
                    "load_seconds": round(t_load, 1), "verified_sessions": verified,
                    "verify_seconds": round(t_ver, 1)}  # fmt: skip
    else:
        if progress is not None:
            progress(f"observing {market.holdout_start:,} sessions with {observe_workers} "
                     "worker(s) (no cache)")  # fmt: skip
        obs = fe.observe_all(market, tables, market.holdout_start - 1,  # type: ignore[arg-type]
                             workers=observe_workers, progress=progress)  # fmt: skip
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
    if progress is not None:
        progress(f"leakage checks at {len(origins)} origins (re-observation uses the memo)")
    leak = fe.leakage_checks(market, tables, obs, cfg, origins,  # type: ignore[arg-type]
                             progress=progress)  # fmt: skip
    # the registered family, in registration order, every member kept (untestable: p = 1)
    prim = rs.primary(prereg)
    tests: list[dict[str, Any]] = []
    for c in prim:
        got = fe.dm_family(res, [(c.candidate, c.benchmark)], H, origin_step=rr.origin_step,
                           style=None if c.style == "all" else c.style)  # fmt: skip
        tests += [dict(x, hypothesis=c.hypothesis, style=c.style) for x in got]
    fe.holm_adjust(tests)
    # the pre-registered SECONDARY dividend sensitivity analysis: computed after the primary
    # family is complete, from the same rows, and never mixed into it
    from amopt.validation.sensitivity import run_sensitivity, spec_of

    spec = spec_of(prereg.content)
    sens: dict[str, Any] | None = None
    sens_inputs_ok = True
    if spec is not None:
        dx = (market.params.get("inputs") or {}).get("dividends_excluded_declaration") or {}
        lost = dx.get("without_one (dividends unknown to the market)")
        registered = len(spec["lost_ex_dates"]) + int(spec.get("lost_outside_period", 0))
        sens_inputs_ok = lost is None or int(lost) == registered
        pairs = [(c.hypothesis, c.candidate, c.benchmark) for c in prim if c.style == spec["style"]]
        sens = run_sensitivity(res, spec, pairs, days=market.days, H=H, origin_step=rr.origin_step)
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
    num = res.get("numerical")
    num = num if isinstance(num, Mapping) else {}
    absent = [f"{m}:{k}" for m in rs.methods for k in SELECTION_COUNTERS
              if not isinstance(num.get(f"{m}:{k}"), (int, float))]  # fmt: skip
    ran = {
        "leakage_at_every_origin": len(origins) >= MIN_LEAKAGE_ORIGINS
        and all(f"{t}:detail" in leak for t in origins),
        "ml_origin_audit": (not ml) or len(audit["origins"]) == len(origins),
        # every fold audited, each with its L5 evidence over every evaluated origin (H5
        # fold-audit correction: an audit without that evidence did not run)
        "ml_fold_audit": (not ml)
        or (
            fold.get("folds_audited") == res.get("folds")
            and len(fold.get("folds") or []) == res.get("folds")
            and all(isinstance(x.get("l5"), Mapping) for x in fold.get("folds") or [])
        ),
        "inference_family_complete": len(tests) == len(prim) and len(prim) > 0,
        "selection_evidence_recorded": isinstance(res.get("rows"), list) and not absent,
        # a cached run must have checked the cache against fresh observations
        "observations_verified": obs_info["source"] == "computed"
        or len(obs_info["verified_sessions"]) >= 1,
        # a registered sensitivity analysis ran, on the inputs it was registered for
        "sensitivity_as_registered": spec is None or (sens is not None and sens_inputs_ok),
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
             "horizon": H, "methods": list(rs.methods), "numerical": dict(num),
             "observations": obs_info, "sensitivity": sens,
             "missing_selection_evidence": absent, "fit_failures": res.get("fit_failures"),
             "cost_s": res.get("cost_s"), "folds": res.get("folds"),
             "excluded_target_not_quoted": res.get("excluded_target_not_quoted"),
             "rows": res["rows"], "market_params": market.params}  # fmt: skip
    (run_dir / "results.json").write_text(json.dumps(local, default=str))
    share: dict[str, Any] = {"status": status, "experiment_id": prereg.experiment_id,
                             "checks_ran": ran, "checks_passed": passed}  # fmt: skip
    if status == "VALID":
        keys = ("hypothesis", "candidate", "benchmark", "style", "n_targets", "n_dates",
                "mean_diff", "p", "p_holm", "reject_holm", "untestable")  # fmt: skip
        share |= {"availability": summ["availability"], "own_genuine": summ["own_genuine"],
                  "tests": [{k: t.get(k) for k in keys} for t in tests]}  # fmt: skip
        if sens is not None:  # aggregate tests and counts only (no dates)
            share["sensitivity"] = {
                **{k: sens[k] for k in ("id", "kind", "underlying", "excluded_origin_sessions",
                                        "excluded_rows", "rows_kept")},
                "tests": [{k: t.get(k) for k in keys} for t in sens["tests"]],
            }  # fmt: skip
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
