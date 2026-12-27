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

Review 2 (finding 1) hardening: holdout consumption is PERSISTED in the hash-chained registry
(a ``holdout_served`` entry is written before any row is returned), so a new guard object or a
new process cannot serve the holdout again; the guard takes the holdout dates from the
registered lock definition (never from the caller) and checks the caller's dataset fingerprint
against it; the key carries a random nonce whose hash is recorded at opening; opening requires
the CURRENT registered protocol (an amendment invalidates locks made under the old one), and an
experiment can be opened at most once across all lock files.

Limits (stated, not hidden). These are controls on the evaluation INTERFACE, not access control:

* anyone with the data files can read holdout rows directly, without this module;
* local files can be rewritten consistently (lock, registry, every hash); the external anchor
  is git: registrations and lock files are committed and pushed before opening, so history
  shows a rewrite;
* deleting the registry file loses the record; ``verify`` cannot detect a file that is gone.

What the module guarantees is detection of accidental access, repeated evaluation through the
interface (across objects and processes), mismatched data or protocol, and inconsistent edits.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import secrets
import tomllib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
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
    "atomic_write_text",
    "dataset_fingerprint",
    "exclusive_file_lock",
]


def _fsync_dir(d: Path) -> None:
    fd = os.open(d, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write_text(path: Path, text: str, *, exclusive: bool = False) -> None:
    """Write ``text`` crash-safely: a temporary file in the same folder, flushed and fsynced,
    then moved into place, and the folder fsynced. An interruption leaves either the old file
    or the new one, never a partial file. With ``exclusive``, refuse (FileExistsError) when
    ``path`` already exists, atomically (a hard link never replaces a file)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, text.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    try:
        if exclusive:
            os.link(tmp, path)  # fails if path exists: no check-then-write race
        else:
            os.replace(tmp, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
    _fsync_dir(path.parent)


@contextlib.contextmanager
def exclusive_file_lock(path: Path, *, wait: bool = True, shared: bool = False) -> Iterator[None]:
    """An operating-system advisory lock (``flock``) on ``path``, released when the block
    ends or the process dies (so a crash never leaves it held). With ``wait`` False, raise
    BlockingIOError at once when another process holds it; with ``shared``, a reader's lock
    (many readers, no writer)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        fcntl.flock(fd, mode | (0 if wait else fcntl.LOCK_NB))
        yield
    finally:
        os.close(fd)  # closing the descriptor releases the lock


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
        # PR #12 audit B: ids are unique (a set comparison alone hid duplicates)
        for what, xs in (("hypothesis", [h.get("id") for h in hyps]),
                         ("benchmark", [b_["id"] for b_ in c["benchmarks"]]),
                         ("metric", [m["id"] for m in c["metrics"]]),
                         ("Holm family", list(c["inference"].get("holm_family", [])))):  # fmt: skip
            dup = sorted({x for x in xs if xs.count(x) > 1})
            if dup:
                errs.append(f"duplicate {what} id(s) {dup}")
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
        text = self.path.read_text(encoding="utf-8")
        if text and not text.endswith("\n"):
            # every complete entry ends with a newline (written in one fsynced append): a
            # missing one is an interrupted write. Refused, never repaired silently.
            raise TamperError(
                "the registry's last entry is incomplete (an interrupted write); nothing is "
                "recorded until it is resolved by hand against the published anchor hashes"
            )
        out = []
        for i, x in enumerate(text.splitlines()):
            if not x.strip():
                continue
            try:
                out.append(json.loads(x))
            except json.JSONDecodeError as e:
                raise TamperError(f"registry line {i + 1} is not a complete entry") from e
        return out

    @property
    def lock_path(self) -> Path:
        return self.path.with_name(self.path.name + ".lock")

    def verify(self) -> list[dict[str, Any]]:
        """Every entry, after checking the chain. Read under a shared lock, so a reader never
        sees an append in progress (which would look like a torn line)."""
        if not self.path.exists():
            return []
        try:
            lock = exclusive_file_lock(self.lock_path, shared=True)
            lock.__enter__()
        except OSError:  # a read-only location: read without the lock
            return self._verify()
        try:
            return self._verify()
        finally:
            lock.__exit__(None, None, None)

    def _verify(self) -> list[dict[str, Any]]:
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
        """Append one entry. Read, chain and write happen under an exclusive operating-system
        lock (``<registry>.lock``), so concurrent writers serialise instead of forking the
        chain; the entry is written in one append and fsynced before returning."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with exclusive_file_lock(self.lock_path):
            entries = self._verify()  # already under the exclusive lock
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
            line = (canonical_json(body) + "\n").encode("utf-8")
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                if os.write(fd, line) != len(line):
                    raise OSError("short write to the registry")
                os.fsync(fd)
            finally:
                os.close(fd)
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
    nonce: str = ""  # random; only its SHA-256 is recorded in the registry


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
        missing = {"dates", "dataset_fingerprint"} - set(definition)
        if missing:
            raise GovernanceError(f"holdout definition needs {sorted(missing)}")
        if not list(definition["dates"]):
            raise GovernanceError("holdout definition has no dates")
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
        try:  # atomic and no-clobber: two concurrent creations cannot both succeed
            atomic_write_text(self.path, canonical_json(body) + "\n", exclusive=True)
        except FileExistsError as e:
            raise GovernanceError("a lock file already exists (holdouts are defined once)") from e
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
        opened = any(
            e["kind"] == "holdout_open"
            and e["experiment_id"] == body["experiment_id"]
            and e["data"]["definition_sha256"] == body["definition_sha256"]
            for e in self.registry.verify()
        )  # an opening of THIS lock's definition
        if opened and body["state"] != "opened":
            raise TamperError("the registry records an opening the lock file does not show")
        return body

    def _write(self, body: dict[str, Any]) -> None:
        body["seal_sha256"] = self._seal(body)
        atomic_write_text(self.path, canonical_json(body) + "\n")  # crash-safe replace

    def open(self, protocol_sha256: str, actor: str) -> HoldoutKey:
        body = self.read()
        eid = body["experiment_id"]
        if body["state"] != "locked":
            body["events"].append({"utc": _now(), "event": "denied_reopen", "actor": actor})
            self._write(body)
            self.registry.log("holdout_denied", eid, {"actor": actor, "reason": "reopen"})
            raise HoldoutReuseError(f"the holdout of {eid} was already opened")
        if self.registry.holdout_opened(eid):  # opened through another lock file
            self.registry.log("holdout_denied", eid, {"actor": actor, "reason": "reopen"})
            raise HoldoutReuseError(f"the holdout of {eid} was already opened (another lock)")
        current = self.registry.current_sha256(eid)
        if protocol_sha256 != body["protocol_sha256"] or protocol_sha256 != current:
            why = (
                "protocol hash differs from the frozen protocol"
                if protocol_sha256 != body["protocol_sha256"]
                else "the registration was amended after this lock was made"
            )
            body["events"].append({"utc": _now(), "event": "denied_protocol", "actor": actor})
            self._write(body)
            self.registry.log("holdout_denied", eid, {"actor": actor, "reason": why})
            raise RegistrationMismatchError(why)
        opened = _now()
        nonce = secrets.token_hex(16)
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
                "nonce_sha256": hashlib.sha256(nonce.encode()).hexdigest(),
            },
        )
        return HoldoutKey(eid, body["definition_sha256"], opened, nonce)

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
    """Serves development rows freely; holdout rows once per experiment, ever, and only with the
    key of the single opening and the registered dataset.

    ``dates`` are the row dates of the caller's dataset and ``dataset_fingerprint`` its
    :func:`dataset_fingerprint`; the holdout dates come from the registered lock definition."""

    dates: Any
    dataset_fingerprint: str
    lock: HoldoutLock

    def _definition(self) -> dict[str, Any]:
        body = self.lock.read()
        if self.dataset_fingerprint != body["definition"]["dataset_fingerprint"]:
            self.lock.registry.log(
                "holdout_denied",
                body["experiment_id"],
                {"reason": "dataset fingerprint differs from the definition"},
            )
            raise HoldoutAccessError("the dataset is not the one the holdout was defined on")
        return body

    def _holdout(self, body: Mapping[str, Any]) -> np.ndarray:
        return np.isin(np.asarray(self.dates), np.asarray(body["definition"]["dates"]))

    def development_mask(self) -> np.ndarray:
        return ~self._holdout(self._definition())

    def holdout_mask(self, key: HoldoutKey | None) -> np.ndarray:
        body = self._definition()
        eid = body["experiment_id"]
        reg = self.lock.registry
        opens = [
            e for e in reg.verify() if e["kind"] == "holdout_open" and e["experiment_id"] == eid
        ]
        valid = (
            key is not None
            and body["state"] == "opened"
            and len(opens) == 1
            and key.experiment_id == eid
            and key.definition_sha256 == body["definition_sha256"]
            and opens[0]["data"]["definition_sha256"] == body["definition_sha256"]
            and hashlib.sha256(key.nonce.encode()).hexdigest()
            == opens[0]["data"].get("nonce_sha256")
            and opens[0]["data"]["protocol_sha256"] == reg.current_sha256(eid)
        )
        if not valid:
            reg.log("holdout_denied", eid, {"reason": "access without a valid key"})
            raise HoldoutAccessError("holdout rows need the key from the single opening")
        if any(e["kind"] == "holdout_served" and e["experiment_id"] == eid for e in reg.verify()):
            reg.log("holdout_denied", eid, {"reason": "repeated evaluation"})
            raise HoldoutReuseError("the holdout has already been served once")
        mask = self._holdout(body)
        reg.log(
            "holdout_served",
            eid,
            {
                "definition_sha256": body["definition_sha256"],
                "dataset_fingerprint": self.dataset_fingerprint,
                "rows": int(mask.sum()),
            },
        )
        return mask
