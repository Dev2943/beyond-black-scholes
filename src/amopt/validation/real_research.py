"""Governed real-data research runs (Phase 8 after the PR #11 review; used by Phase 9).

LOCAL ONLY. Nothing here downloads data or reads credentials. A run happens only if:
1. its registration (``configs/phase8/REAL-8-H<h>.toml`` or a later phase's equivalent) is
   in the hash-chained registry and unchanged;
2. the ``[real_data]`` section of that registration equals the runtime parameters actually
   used: horizon, draws, initial window, test size, origin step, methods, leakage origins,
   hypothesis pairs and styles;
3. the fingerprints of the panel, of its supporting inputs (spots, dividends, zero curves,
   yields) and of the protocol equal those bound in the registration;
4. no earlier completed run exists for the experiment, unless a re-run reason is given; the
   reason is recorded, and each run writes to a NEW directory, so nothing is overwritten.

The run executes the evaluation, the registered leakage checks (L1, L2, L6 on the real
market: future quotes, spots, rate curves, dividends and contract metadata truncated or
perturbed) and the registered inference (DM on matched genuine targets, all contracts and
separately European and American, Holm over the registered family). It is VALID only if every
leakage check passes. An INVALID run is recorded as such and its shareable summary carries
no performance numbers.
"""

from __future__ import annotations

import hashlib
import json
import math
import tomllib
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

__all__ = ["RunSpec", "check_runtime", "fingerprint_inputs", "run_registered"]


def file_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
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


@dataclass(frozen=True)
class RunSpec:
    horizon: int
    n_draws: int
    initial_window: int
    test_size: int
    origin_step: int
    methods: tuple[str, ...]
    leakage_origins: tuple[str, ...]  # ISO dates of the origins
    pairs: tuple[tuple[str, str], ...]
    styles: tuple[str, ...]
    panel_sha256: str
    inputs_sha256: str
    protocol_sha256: str

    @classmethod
    def from_registration(cls, path: Path) -> RunSpec:
        d = tomllib.loads(path.read_text())["real_data"]
        return cls(
            horizon=int(d["horizon"]),
            n_draws=int(d["n_draws"]),
            initial_window=int(d["initial_window"]),
            test_size=int(d["test_size"]),
            origin_step=int(d["origin_step"]),
            methods=tuple(d["methods"]),
            leakage_origins=tuple(str(x) for x in d["leakage_origins"]),
            pairs=tuple((a, b) for a, b in d["pairs"]),
            styles=tuple(d.get("styles", ["all", "european", "american"])),
            panel_sha256=str(d["panel_sha256"]),
            inputs_sha256=str(d["inputs_sha256"]),
            protocol_sha256=str(d["protocol_sha256"]),
        )


def check_runtime(spec: RunSpec, actual: RunSpec) -> list[str]:
    """Every field where the run would differ from its registration."""
    return [
        f"{k}: registered {getattr(spec, k)!r}, actual {getattr(actual, k)!r}"
        for k in spec.__dataclass_fields__
        if getattr(spec, k) != getattr(actual, k)
    ]


def run_registered(
    *,
    registration: Path,
    registry: Path,
    market: RealMarket,
    actual: RunSpec,
    out_local: Path,
    out_shareable: Path,
    assert_shareable: Callable[[Any], None],
    rerun_reason: str | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    prereg = Preregistration.from_toml(registration)
    reg = Registry(registry)
    entries = reg.verify()
    if prereg.experiment_id not in {e["experiment_id"] for e in entries}:
        raise SystemExit(f"STOP: {prereg.experiment_id} is not registered (register first)")
    reg.check_unchanged(prereg)
    spec = RunSpec.from_registration(registration)
    bad = check_runtime(spec, actual)
    if bad:
        raise SystemExit("STOP: the run differs from its registration:\n  " + "\n  ".join(bad))
    done = [
        e for e in entries if e["experiment_id"] == prereg.experiment_id and e["kind"] == "results"
    ]
    if done and not (rerun_reason and len(rerun_reason.strip()) >= 20):
        raise SystemExit(
            f"STOP: {prereg.experiment_id} already has {len(done)} recorded run(s); "
            "a re-run needs --rerun-reason (at least 20 characters)"
        )
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = out_local / f"{prereg.experiment_id}-{stamp}"
    if run_dir.exists():
        raise SystemExit(f"STOP: {run_dir} exists; refusing to overwrite")
    run_dir.mkdir(parents=True)
    tables = TableCache(rate=math.nan)  # every rate is explicit (rate_on / frozen at origins)
    obs = fe.observe_all(market, tables, market.holdout_start - 1)  # type: ignore[arg-type]
    cfg = fe.EvalConfig(
        horizon=spec.horizon,
        n_draws=spec.n_draws,
        initial_window=spec.initial_window,
        test_size=spec.test_size,
        origin_step=spec.origin_step,
        methods=spec.methods,
    )
    res = fe.evaluate(market, tables, obs, cfg, progress=progress)  # type: ignore[arg-type]
    summ = fe.summarize(res, cfg.methods)
    origins = [market.days.index(date.fromisoformat(d)) for d in spec.leakage_origins]
    leak = fe.leakage_checks(market, tables, obs, cfg, origins)  # type: ignore[arg-type]
    tests: list[dict[str, Any]] = []
    for st in spec.styles:
        tests += fe.dm_family(
            res,
            list(spec.pairs),
            spec.horizon,
            origin_step=spec.origin_step,
            style=None if st == "all" else st,
        )
    fe.holm_adjust(tests)
    # Phase 9: the ML audit (L3, L4, L5, L7, L8, L9) at the registered origins
    ml = [m for m in spec.methods if m in ML_METHODS]
    audit: dict[str, Any] = {"all_pass": True, "methods": ml}
    for t in origins if ml else ():
        cut = t - spec.horizon - 21
        _, failed, diag, _ = fe._fit_all(market, obs, ml, cut, spec.horizon)  # type: ignore[arg-type]
        listed = [
            market.contracts[int(obs[t].cids[i])].listed
            for i in fe.universe(market, obs, t, spec.horizon)  # type: ignore[arg-type]
        ]
        a = ml_audit(diag, methods=ml, cut=cut, origin=t, H=spec.horizon, listed=listed)
        audit[str(t)] = a | {"fit_failures": failed}
        audit["all_pass"] = audit["all_pass"] and a["all_pass"]
    status = "VALID" if leak["all_pass"] and audit["all_pass"] else "INVALID"
    local = {
        "status": status,
        "experiment_id": prereg.experiment_id,
        "registration_sha256": prereg.sha256,
        "spec": spec.__dict__,
        "leakage": leak,
        "ml_audit": audit,
        "summary": summ,
        "tests": tests,
        "rerun_reason": rerun_reason,
        "rows": res["rows"],
        "market_params": market.params,
    }
    (run_dir / "results.json").write_text(json.dumps(local, default=str))
    share: dict[str, Any] = {
        "status": status,
        "experiment_id": prereg.experiment_id,
        "leakage_all_pass": leak["all_pass"],
        "ml_audit_all_pass": audit["all_pass"],
    }
    if status == "VALID":
        share |= {
            "availability": summ["availability"],
            "own_genuine": summ["own_genuine"],
            "tests": [
                {
                    k: t.get(k)
                    for k in (
                        "candidate",
                        "benchmark",
                        "style",
                        "n_targets",
                        "n_dates",
                        "mean_diff",
                        "p",
                        "p_holm",
                        "reject_holm",
                    )
                }
                for t in tests
            ],
        }
    else:
        share["note"] = "INVALID: a registered leakage check or ML audit failed; results withdrawn"
    assert_shareable(json.loads(json.dumps(share, default=str)))
    out_shareable.mkdir(parents=True, exist_ok=True)
    sp = out_shareable / f"{prereg.experiment_id}-{stamp}.json"
    if sp.exists():
        raise SystemExit(f"STOP: {sp} exists; refusing to overwrite")
    sp.write_text(json.dumps(share, indent=1, default=str))
    reg.log(
        "results",
        prereg.experiment_id,
        {"status": status, "run_dir": run_dir.name, "rerun_reason": rerun_reason},
    )
    return {"status": status, "run_dir": str(run_dir), "shareable": str(sp)}


def styles_supported(market: RealMarket) -> Sequence[str]:
    return sorted({"american" if c.american else "european" for c in market.contracts})
