"""Phase 10B: the locked final-holdout workflow (implemented and tested on SYNTHETIC
fixtures only; the real 2024-2025 holdout needs the owner's separate explicit approval).

The sequence, each step recorded in the hash-chained registry:

1. **Freeze.** ``build_freeze`` collects everything that decides a holdout result:
   - the selected models and their hyperparameters (class source, default fields, module
     constants);
   - the features and their availability policies;
   - preprocessing;
   - forecasting conventions (the protocol's point-in-time rules) and sample rules (the
     protocol's universe and targets);
   - the statistical tests (inference settings and registered comparisons) and the
     evaluation protocol (the registration);
   - the code and dependency lock hashes.

   The holdout experiment's registration carries the manifest's hash in ``[freeze]``.
   ``LockedHoldout.freeze`` creates the ``HoldoutLock``, whose definition holds the holdout
   dates, the dataset fingerprint and the freeze hash.
2. **Approve.** ``approve`` records the owner's explicit approval (a name and a statement).
3. **Open (once).** ``open`` requires the approval, and a freshly rebuilt manifest equal to
   the frozen one. Any difference (a retuned hyperparameter, a changed feature, code, lock,
   protocol or test) is REFUSED and logged as ``holdout_denied``. The lock's own checks then
   refuse a re-opening, a changed protocol and a tampered lock file. Opening returns the
   single ``HoldoutKey``.
4. **Read (once).** Holdout rows are served only through ``governance.HoldoutGuard`` with
   that key, exactly once.
5. **Record (once).** ``record_result`` logs the result. A second result for the same
   holdout is refused.
"""

from __future__ import annotations

import dataclasses
import hashlib
import inspect
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from amopt.core.hashing import canonical_sha256
from amopt.validation.governance import (
    GovernanceError,
    HoldoutKey,
    HoldoutLock,
    HoldoutReuseError,
    Preregistration,
    Registry,
)

__all__ = ["FREEZE_FIELDS", "HoldoutRetuneError", "LockedHoldout", "build_freeze"]

FREEZE_FIELDS = (
    "selected_models",
    "hyperparameters",
    "features",
    "preprocessing",
    "conventions",
    "sample_rules",
    "statistical_tests",
    "evaluation_protocol",
    "code_sha256",
    "lock_sha256",
)


class HoldoutRetuneError(GovernanceError):
    """The current models, settings or code differ from the frozen manifest."""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _method_params(name: str) -> dict[str, Any]:
    """A model's class, the hash of its source, and its default (unfitted) fields."""
    from amopt.forecasting.arch_g import make_g_methods
    from amopt.forecasting.arch_ml import make_ml_methods
    from amopt.forecasting.methods import make_methods
    from amopt.validation.forecast_eval import PersistenceDist

    if name == "persistence_dist":
        m: Any = PersistenceDist()
    else:
        made = (
            make_methods([name], "returns_only") | make_g_methods([name]) | make_ml_methods([name])
        )
        if name not in made:
            raise ValueError(f"unknown model {name!r}")
        m = made[name]
    cls = type(m)
    fields = {}
    if dataclasses.is_dataclass(m):
        for f in dataclasses.fields(m):
            v = getattr(m, f.name)
            if isinstance(v, int | float | str | bool | tuple) or v is None:
                fields[f.name] = repr(v)
    src = "".join(inspect.getsource(k) for k in cls.__mro__ if k.__module__.startswith("amopt"))
    return {
        "class": f"{cls.__module__}.{cls.__qualname__}",
        "source_sha256": _sha(src),
        "fields": fields,
    }


def _ml_constants() -> dict[str, str]:
    from amopt.forecasting import arch_ml, learners

    names = (
        "LAMBDAS",
        "QUAD_CORE",
        "STATE_FEATURES",
        "FIRST_DAY",
        "MIN_ROWS",
        "STATE_MIN_ROWS",
        "GBDT_PARAMS",
        "ENS_STEP",
    )
    out = {n: repr(getattr(arch_ml, n)) for n in names}
    out["LocScale.lam"] = repr(learners.LocScale().lam)
    return out


def build_freeze(
    *,
    selected_models: Sequence[str],
    registration: Path,
    protocol: Path,
    root: Path,
) -> dict[str, Any]:
    """The freeze manifest, rebuilt from the CURRENT code and configuration."""
    from amopt.forecasting import features, learners
    from amopt.validation.runtime_spec import code_sha256, lock_sha256

    if not selected_models:
        raise ValueError("nothing selected: a holdout needs at least one frozen model")
    pr = Preregistration.from_toml(registration)
    proto = tomllib.loads(protocol.read_text())
    c = pr.content
    return {
        "selected_models": sorted(selected_models),
        "hyperparameters": {
            "models": {m: _method_params(m) for m in sorted(selected_models)},
            "ml_constants": _ml_constants(),
        },
        "features": [
            {"name": f.name, "source": f.source, "availability": f.availability}
            for f in features.FEATURES
        ],
        "preprocessing": {
            "Preprocessor_source_sha256": _sha(inspect.getsource(learners.Preprocessor))
        },
        "conventions": {
            "protocol_sha256": _sha(protocol.read_text()),
            "point_in_time": proto.get("point_in_time", {}),
        },
        "sample_rules": {
            "universe": proto.get("universe", {}),
            "targets": proto.get("targets", {}),
            "splits": {k: str(v) for k, v in proto.get("splits", {}).items()},
        },
        "statistical_tests": {
            "inference": c.get("inference", {}),
            "comparisons": c.get("runtime", {}).get("comparisons", []),
        },
        "evaluation_protocol": {
            "experiment_id": pr.experiment_id,
            "splits": c.get("splits", {}),
            "metrics": c.get("metrics", []),
            "runtime": {
                k: v
                for k, v in c.get("runtime", {}).items()
                if k not in ("code_sha256", "lock_sha256")
            },
        },
        "code_sha256": code_sha256(root),
        "lock_sha256": lock_sha256(root),
    }


def _differences(a: Mapping[str, Any], b: Mapping[str, Any]) -> list[str]:
    return [
        k
        for k in FREEZE_FIELDS
        if canonical_sha256({"v": a.get(k)}) != canonical_sha256({"v": b.get(k)})
    ]


class LockedHoldout:
    """Freeze, approve, open once, read once, record once."""

    def __init__(self, lock_path: Path, registry: Registry, registration: Path) -> None:
        self.lock = HoldoutLock(lock_path, registry)
        self.registry = registry
        self.registration = registration
        self.prereg = Preregistration.from_toml(registration)
        self.eid = self.prereg.experiment_id

    def freeze(
        self, manifest: Mapping[str, Any], *, dates: Sequence[Any], dataset_fingerprint: str
    ) -> dict[str, Any]:
        missing = [k for k in FREEZE_FIELDS if k not in manifest]
        if missing:
            raise GovernanceError(f"the freeze manifest lacks {missing}")
        fsha = canonical_sha256(dict(manifest))
        reg_f = self.prereg.content.get("freeze", {}).get("freeze_sha256")
        if reg_f != fsha:
            raise GovernanceError(
                "the registration's [freeze].freeze_sha256 is not this manifest's hash"
            )
        body = self.lock.create(
            self.eid,
            {
                "dates": [str(d) for d in dates],
                "dataset_fingerprint": dataset_fingerprint,
                "freeze_sha256": fsha,
            },
            self.prereg.sha256,
        )
        self.registry.log(
            "holdout_freeze", self.eid, {"freeze_sha256": fsha, "manifest": dict(manifest)}
        )
        return body

    def approve(self, *, by: str, statement: str) -> dict[str, Any]:
        if not by.strip() or len(statement.strip()) < 20:
            raise GovernanceError(
                "an approval needs the owner's name and a statement (>= 20 chars)"
            )
        self.lock.read()  # a lock must exist and be intact
        return self.registry.log("holdout_approval", self.eid, {"by": by, "statement": statement})

    def _frozen(self) -> dict[str, Any]:
        es = [
            e
            for e in self.registry.verify()
            if e["kind"] == "holdout_freeze" and e["experiment_id"] == self.eid
        ]
        if not es:
            raise GovernanceError("not frozen")
        return dict(es[-1]["data"]["manifest"])

    def open(self, *, actor: str, current: Mapping[str, Any]) -> HoldoutKey:
        body = self.lock.read()
        entries = self.registry.verify()
        lock_seq = max(
            e["seq"]
            for e in entries
            if e["kind"] == "holdout_lock" and e["experiment_id"] == self.eid
        )
        if not any(
            e["kind"] == "holdout_approval"
            and e["experiment_id"] == self.eid
            and e["seq"] > lock_seq
            for e in entries
        ):
            self.registry.log(
                "holdout_denied", self.eid, {"actor": actor, "reason": "no owner approval"}
            )
            raise GovernanceError(
                "the holdout needs the owner's recorded approval after the freeze"
            )
        diff = _differences(self._frozen(), current)
        if canonical_sha256(dict(current)) != body["definition"]["freeze_sha256"] or diff:
            self.registry.log(
                "holdout_denied",
                self.eid,
                {"actor": actor, "reason": "retuning or changes after the freeze", "fields": diff},
            )
            raise HoldoutRetuneError(f"changed since the freeze: {diff or ['manifest']}")
        return self.lock.open(self.prereg.sha256, actor)

    def record_result(self, key: HoldoutKey, summary: Mapping[str, Any]) -> dict[str, Any]:
        body = self.lock.read()
        if body["state"] != "opened" or key.definition_sha256 != body["definition_sha256"]:
            raise GovernanceError("a result needs the key of this holdout's opening")
        nonce = hashlib.sha256(key.nonce.encode()).hexdigest()
        opened = [
            e
            for e in self.registry.verify()
            if e["kind"] == "holdout_open" and e["experiment_id"] == self.eid
        ]
        if not opened or opened[-1]["data"]["nonce_sha256"] != nonce:
            raise GovernanceError("the key does not match the recorded opening")
        if any(
            e["kind"] == "holdout_result" and e["experiment_id"] == self.eid
            for e in self.registry.verify()
        ):
            self.registry.log("holdout_denied", self.eid, {"reason": "second result"})
            raise HoldoutReuseError("the holdout result was already recorded (single evaluation)")
        return self.registry.log("holdout_result", self.eid, {"summary": dict(summary)})
