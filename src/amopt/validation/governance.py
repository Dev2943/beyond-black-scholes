"""Experiment governance and holdout protection (Phase 2V-E).

* **Pre-registration** (:class:`Preregistration`, loaded from a TOML template): primary and
  secondary hypotheses, benchmarks, metrics with their matching losses, split design, inference
  (alpha, Holm family, HAC lag, bootstrap block/reps/seed), success and failure criteria, the
  holdout definition, dataset fingerprints, seeds, evaluation track, price provenance and the
  exercise styles covered. :meth:`Preregistration.validate` rejects incomplete registrations.
* **Registry** (:class:`Registry`): an append-only JSON-lines log. Each entry stores the
  canonical SHA-256 of its content and of the previous entry (a hash chain), so any edit,
  deletion or reordering of a past entry is detected by :meth:`Registry.verify`. A registered
  experiment is compared with its registration by :meth:`Registry.check_unchanged`; amendments
  are allowed only before the holdout is opened and are recorded with a reason.
* **Holdout lock** (:class:`HoldoutLock`): a holdout is defined (dates and dataset fingerprint)
  and locked against a frozen protocol hash. :meth:`HoldoutLock.open` succeeds once, requires
  the protocol hash that was registered, records the opening in the lock file AND in the
  registry, and every later attempt raises :class:`HoldoutReuseError` and is logged.
  :class:`HoldoutGuard` serves development rows freely and holdout rows only with the key that
  the single opening returned.

Limits (stated, not hidden): local files cannot stop a determined actor who rewrites the lock,
the registry and every hash consistently. The defence against that is the external anchor:
registrations and lock files are committed to git (and pushed) before the holdout is opened, so
history shows any rewrite. What this module guarantees is detection of accidental access,
repeated evaluation and inconsistent edits.
"""

from __future__ import annotations

import json
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from amopt.core.hashing import canonical_json, canonical_sha256

__all__ = [
    "GovernanceError",
    "HoldoutAccessError",
    "HoldoutGuard",
    "HoldoutKey",
    "HoldoutLock",
    "HoldoutReuseError",
    "Preregistration",
    "RegistrationMismatchError",
    "Registry",
    "TamperError",
    "dataset_fingerprint",
]


class GovernanceError(RuntimeError):
    pass


class TamperError(GovernanceError):
    """A governance file does not match its recorded hashes."""


class RegistrationMismatchError(GovernanceError):
    """The experiment differs from what was registered."""


class HoldoutReuseError(GovernanceError):
    """A second attempt to open a single-use holdout."""


class HoldoutAccessError(GovernanceError):
    """Holdout data requested without the key from the single opening."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def dataset_fingerprint(columns: Mapping[str, Any]) -> str:
    """SHA-256 over column names, dtypes, shapes and raw bytes (order of columns irrelevant)."""
    parts = []
    for name in sorted(columns):
        a = np.ascontiguousarray(np.asarray(columns[name]))
        parts.append([name, str(a.dtype), list(a.shape), canonical_sha256(a.tobytes().hex())])
    return canonical_sha256(parts)


# --------------------------------------------------------------------------- registration
REQUIRED_TOP = (
    "experiment_id",
    "title",
    "evaluation_track",
    "price_provenance",
    "exercise_styles",
    "hypotheses",
    "benchmarks",
    "metrics",
    "splits",
    "inference",
    "success_criteria",
    "failure_criteria",
    "holdout",
    "data",
    "seeds",
)
TRACKS = {"theoretical_pricing", "calibration_fit", "held_out_pricing", "future_forecast"}
PROVENANCES = {"observed_market", "synthetic", "synthetic_counterfactual"}


@dataclass(frozen=True)
class Preregistration:
    content: Mapping[str, Any]

    @classmethod
    def from_toml(cls, path: str | Path) -> Preregistration:
        return cls(tomllib.loads(Path(path).read_text(encoding="utf-8")))

    @property
    def experiment_id(self) -> str:
        return str(self.content["experiment_id"])

    @property
    def sha256(self) -> str:
        return canonical_sha256(self.content)

    def validate(self) -> list[str]:
        """Problems that make the registration unusable (empty list = valid)."""
        c = self.content
        errs = [f"missing {k!r}" for k in REQUIRED_TOP if k not in c]
        if errs:
            return errs
        if c["evaluation_track"] not in TRACKS:
            errs.append(f"unknown evaluation_track {c['evaluation_track']!r}")
        if c["price_provenance"] not in PROVENANCES:
            errs.append(f"unknown price_provenance {c['price_provenance']!r}")
        if not set(c["exercise_styles"]) <= {"european", "american"} or not c["exercise_styles"]:
            errs.append("exercise_styles must be a non-empty subset of {european, american}")
        hyps = c["hypotheses"]
        prim = [h for h in hyps if h.get("kind") == "primary"]
        if not prim:
            errs.append("at least one primary hypothesis is required")
        bench = {b["id"] for b in c["benchmarks"]}
        mets = {m["id"] for m in c["metrics"]}
        for h in hyps:
            for k in ("id", "kind", "statement", "metric", "benchmark", "test", "direction"):
                if k not in h:
                    errs.append(f"hypothesis {h.get('id', '?')} missing {k!r}")
            if h.get("kind") not in ("primary", "secondary"):
                errs.append(f"hypothesis {h.get('id')} kind must be primary or secondary")
            if h.get("benchmark") not in bench:
                errs.append(f"hypothesis {h.get('id')} uses an undefined benchmark")
            if h.get("metric") not in mets:
                errs.append(f"hypothesis {h.get('id')} uses an undefined metric")
        fam = set(c["inference"].get("holm_family", []))
        if fam != {h["id"] for h in prim}:
            errs.append("the Holm family must be exactly the primary hypotheses")
        sp = c["splits"]
        if sp.get("embargo", sp.get("horizon", 0)) < sp.get("horizon", 0):
            errs.append("embargo below the forecast horizon")
        inf_ = c["inference"]
        h_ = sp.get("horizon", 1)
        if inf_.get("hac_lag", 0) < h_ - 1:
            errs.append("HAC lag below h - 1")
        # Phase 2V-D: Bartlett at lag h - 1 and blocks of length h over-reject under overlap;
        # the confirmed policy is the truncated kernel at lag >= h - 1 and blocks >= max(3h, 5).
        kern = inf_.get("hac_kernel")
        if kern not in ("rectangular", "bartlett"):
            errs.append("hac_kernel must be 'rectangular' or 'bartlett'")
        if kern == "bartlett" and not inf_.get("hac_kernel_justification"):
            errs.append("a Bartlett kernel needs hac_kernel_justification (Phase 2V-D size study)")
        if inf_.get("bootstrap_block", 0) < max(3 * h_, 5):
            errs.append("bootstrap block below max(3h, 5) (Phase 2V-D coverage study)")
        if not c["success_criteria"] or not c["failure_criteria"]:
            errs.append("success and failure criteria must both be stated")

        def blank(x: Any) -> bool:
            return not isinstance(x, str) or not x.strip()

        if blank(c["title"]) or c["experiment_id"] in ("", "EXP-YYYY-NNN"):
            errs.append("experiment_id and title must be filled in")
        if any(blank(x) for x in [*c["success_criteria"], *c["failure_criteria"]]):
            errs.append("empty success or failure criterion")
        if any(blank(h.get("statement")) for h in hyps):
            errs.append("empty hypothesis statement")
        if any(blank(b.get("description")) for b in c["benchmarks"]):
            errs.append("empty benchmark description")
        if blank(c["data"].get("dataset")):
            errs.append("dataset id missing")
        if (
            c["price_provenance"] != "observed_market"
            and c["evaluation_track"] == "future_forecast"
        ) and not c.get("synthetic_disclaimer"):
            errs.append("a synthetic forecasting experiment needs synthetic_disclaimer")
        return errs


@dataclass
class Registry:
    """Append-only, hash-chained registry stored as JSON lines."""

    path: Path

    def _entries(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [json.loads(x) for x in lines if x.strip()]

    def verify(self) -> list[dict[str, Any]]:
        prev = "0" * 64
        entries = self._entries()
        for i, e in enumerate(entries):
            body = {k: v for k, v in e.items() if k != "entry_sha256"}
            if e.get("seq") != i or e.get("prev_sha256") != prev:
                raise TamperError(f"registry chain broken at entry {i}")
            if canonical_sha256(body) != e.get("entry_sha256"):
                raise TamperError(f"registry entry {i} was modified")
            prev = e["entry_sha256"]
        return entries

    def _append(self, kind: str, experiment_id: str, data: Mapping[str, Any]) -> dict[str, Any]:
        entries = self.verify()
        prev = entries[-1]["entry_sha256"] if entries else "0" * 64
        body = {
            "seq": len(entries),
            "prev_sha256": prev,
            "kind": kind,
            "experiment_id": experiment_id,
            "utc": _now(),
            "data": dict(data),
        }
        body["entry_sha256"] = canonical_sha256(body)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(canonical_json(body) + "\n")
        return body

    def register(self, prereg: Preregistration) -> dict[str, Any]:
        problems = prereg.validate()
        if problems:
            raise GovernanceError("invalid registration: " + "; ".join(problems))
        if any(
            e["kind"] == "register" and e["experiment_id"] == prereg.experiment_id
            for e in self.verify()
        ):
            raise GovernanceError(f"{prereg.experiment_id} is already registered (amend instead)")
        return self._append(
            "register",
            prereg.experiment_id,
            {"prereg_sha256": prereg.sha256, "content": dict(prereg.content)},
        )

    def current_sha256(self, experiment_id: str) -> str:
        cur = None
        for e in self.verify():
            if e["experiment_id"] == experiment_id and e["kind"] in ("register", "amend"):
                cur = e["data"]["prereg_sha256"]
        if cur is None:
            raise GovernanceError(f"{experiment_id} is not registered")
        return str(cur)

    def holdout_opened(self, experiment_id: str) -> bool:
        return any(
            e["experiment_id"] == experiment_id and e["kind"] == "holdout_open"
            for e in self.verify()
        )

    def amend(self, prereg: Preregistration, reason: str) -> dict[str, Any]:
        if not reason.strip():
            raise GovernanceError("an amendment needs a reason")
        if self.holdout_opened(prereg.experiment_id):
            raise GovernanceError("the holdout is open: the registration is frozen")
        problems = prereg.validate()
        if problems:
            raise GovernanceError("invalid amendment: " + "; ".join(problems))
        old = self.current_sha256(prereg.experiment_id)
        return self._append(
            "amend",
            prereg.experiment_id,
            {
                "prereg_sha256": prereg.sha256,
                "previous_sha256": old,
                "reason": reason,
                "content": dict(prereg.content),
            },
        )

    def check_unchanged(self, prereg: Preregistration) -> None:
        reg = self.current_sha256(prereg.experiment_id)
        if reg != prereg.sha256:
            raise RegistrationMismatchError(
                f"{prereg.experiment_id}: content {prereg.sha256[:12]} differs from the "
                f"registered {reg[:12]}"
            )

    def log(self, kind: str, experiment_id: str, data: Mapping[str, Any]) -> dict[str, Any]:
        return self._append(kind, experiment_id, data)


# --------------------------------------------------------------------------- holdout lock
@dataclass(frozen=True)
class HoldoutKey:
    experiment_id: str
    definition_sha256: str
    opened_utc: str


@dataclass
class HoldoutLock:
    path: Path
    registry: Registry

    @staticmethod
    def _seal(body: Mapping[str, Any]) -> str:
        return canonical_sha256({k: v for k, v in body.items() if k != "seal_sha256"})

    def create(
        self, experiment_id: str, definition: Mapping[str, Any], protocol_sha256: str
    ) -> dict[str, Any]:
        if self.path.exists():
            raise GovernanceError("a lock file already exists (holdouts are defined once)")
        reg = self.registry.current_sha256(experiment_id)
        if reg != protocol_sha256:
            raise RegistrationMismatchError("the protocol hash is not the registered one")
        body: dict[str, Any] = {
            "experiment_id": experiment_id,
            "definition": dict(definition),
            "definition_sha256": canonical_sha256(dict(definition)),
            "protocol_sha256": protocol_sha256,
            "created_utc": _now(),
            "state": "locked",
            "events": [],
        }
        body["seal_sha256"] = self._seal(body)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(canonical_json(body) + "\n", encoding="utf-8")
        self.registry.log(
            "holdout_lock",
            experiment_id,
            {"definition_sha256": body["definition_sha256"], "seal_sha256": body["seal_sha256"]},
        )
        return body

    def read(self) -> dict[str, Any]:
        body: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
        if self._seal(body) != body.get("seal_sha256"):
            raise TamperError("the lock file does not match its seal")
        if canonical_sha256(body["definition"]) != body["definition_sha256"]:
            raise TamperError("the holdout definition was changed")
        locks = [
            e
            for e in self.registry.verify()
            if e["kind"] == "holdout_lock" and e["experiment_id"] == body["experiment_id"]
        ]
        if not locks or locks[-1]["data"]["definition_sha256"] != body["definition_sha256"]:
            raise TamperError("the holdout definition differs from the registered lock")
        opened = self.registry.holdout_opened(body["experiment_id"])
        if opened and body["state"] != "opened":
            raise TamperError("the registry records an opening the lock file does not show")
        return body

    def _write(self, body: dict[str, Any]) -> None:
        body["seal_sha256"] = self._seal(body)
        self.path.write_text(canonical_json(body) + "\n", encoding="utf-8")

    def open(self, protocol_sha256: str, actor: str) -> HoldoutKey:
        body = self.read()
        eid = body["experiment_id"]
        if body["state"] != "locked":
            body["events"].append({"utc": _now(), "event": "denied_reopen", "actor": actor})
            self._write(body)
            self.registry.log("holdout_denied", eid, {"actor": actor, "reason": "reopen"})
            raise HoldoutReuseError(f"the holdout of {eid} was already opened")
        if protocol_sha256 != body["protocol_sha256"]:
            body["events"].append({"utc": _now(), "event": "denied_protocol", "actor": actor})
            self._write(body)
            self.registry.log("holdout_denied", eid, {"actor": actor, "reason": "protocol"})
            raise RegistrationMismatchError("protocol hash differs from the frozen protocol")
        self.registry.check_unchanged(
            Preregistration(self.registry_content(eid))
        )  # registration itself intact
        opened = _now()
        body["state"] = "opened"
        body["events"].append({"utc": opened, "event": "opened", "actor": actor})
        self._write(body)
        self.registry.log(
            "holdout_open",
            eid,
            {
                "actor": actor,
                "protocol_sha256": protocol_sha256,
                "definition_sha256": body["definition_sha256"],
            },
        )
        return HoldoutKey(eid, body["definition_sha256"], opened)

    def registry_content(self, experiment_id: str) -> dict[str, Any]:
        cur: dict[str, Any] | None = None
        for e in self.registry.verify():
            if e["experiment_id"] == experiment_id and e["kind"] in ("register", "amend"):
                cur = e["data"]["content"]
        if cur is None:
            raise GovernanceError("not registered")
        return cur


@dataclass
class HoldoutGuard:
    """Serves development rows; holdout rows only with the key of the single opening."""

    dates: Any  # array of row dates
    holdout_dates: Sequence[Any]
    lock: HoldoutLock
    _served_holdout: int = field(default=0, init=False)

    def development_mask(self) -> np.ndarray:
        return ~np.isin(np.asarray(self.dates), np.asarray(self.holdout_dates))

    def holdout_mask(self, key: HoldoutKey | None) -> np.ndarray:
        body = self.lock.read()
        if (
            key is None
            or body["state"] != "opened"
            or key.definition_sha256 != body["definition_sha256"]
            or key.experiment_id != body["experiment_id"]
        ):
            self.lock.registry.log(
                "holdout_denied", body["experiment_id"], {"reason": "access without a valid key"}
            )
            raise HoldoutAccessError("holdout rows need the key from the single opening")
        self._served_holdout += 1
        if self._served_holdout > 1:
            self.lock.registry.log(
                "holdout_denied", body["experiment_id"], {"reason": "repeated evaluation"}
            )
            raise HoldoutReuseError("the holdout has already been served once")
        return np.isin(np.asarray(self.dates), np.asarray(self.holdout_dates))
