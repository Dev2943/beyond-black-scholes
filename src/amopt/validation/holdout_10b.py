"""Phase 10B: the one-time final-holdout evaluation (2024-01 to the end of the data).

Builds on ``holdout_workflow.LockedHoldout`` (freeze, approve, open once) and adds what a
real, one-time evaluation needs (docs/phase10b/holdout-protocol.md):

* **The holdout PERIOD is sealed, not just an experiment.** ``HoldoutPlan`` is derived from the
  verified manifests only (no quote file opened) and its ``period_id`` binds the period's
  start, end, months, the vintage and the manifest entries of every holdout month. Every
  holdout event in the registry carries the period id, and ``assert_period_unopened`` refuses
  a lock, an opening or an execution for a period that ANY experiment has already opened,
  started or reported. A new experiment identifier, a new lock file or a new guard therefore
  cannot reopen it.
* **One execution, both horizons.** The single opening evaluates h = 1 and h = 5 in one
  execution, and records one result.
* **Restarts are continuations, never reopenings.** ``start`` logs
  ``holdout_execution_started`` before any holdout row is read. A crashed execution can be
  RESUMED only with the identical freeze manifest and binding (checkpointed folds are reused
  bit for bit). Anything else can only be closed with ``record_incomplete``, which records an
  INCOMPLETE result; nothing is ever evaluated twice.
* **Failed runs are preserved.** INVALID and INCOMPLETE results are recorded like VALID ones,
  with the checks that failed, and are final.
* **No retrospective selection.** The deployed configuration is the development selection,
  frozen from the governed selection report. When no candidate passed, it is the better
  benchmark, recorded as ``benchmark_fallback`` and never as a promoted model. A candidate
  that would pass the criteria on the holdout is reported as such, and that does NOT promote
  it: the holdout result has no "selected" field.
* **One process at a time, crash-safe.** Every lifecycle step (freeze, approve, abandon,
  start, resume, close, record) runs under an exclusive operating-system lock on the registry
  (:class:`HoldoutMutex`); ``execute`` holds it for the whole execution, so a second process
  cannot open, resume or record the same holdout concurrently. Registry appends are locked
  and fsynced, lock files and execution records are replaced atomically, and a torn registry
  line is refused rather than repaired. These controls protect the SUPPORTED workflow; they
  are not a security barrier against someone reading the local files by hand.
* **Bound execution.** The freeze manifest covers models, settings, code, lock, protocol and
  the development selection. The binding adds the vintage and the holdout months' manifest
  fingerprint, and, once open, the holdout panel and inputs. Any difference refuses the
  opening (``HoldoutRetuneError``) or the resumption.

Everything here is validated on SYNTHETIC fixtures (tests/integration/test_phase10b_prep.py).
The real holdout opens only after the owner's separate explicit approval.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
import secrets
import tomllib
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from amopt.core.hashing import canonical_sha256
from amopt.validation.governance import (
    GovernanceError,
    HoldoutReuseError,
    Preregistration,
    Registry,
    atomic_write_text,
)
from amopt.validation.holdout_workflow import FREEZE_FIELDS, LockedHoldout

__all__ = [
    "HOLDOUT_EXPERIMENT_KINDS",
    "MIN_EFF_DATES",
    "ZERO_CURVE_UNIT",
    "HoldoutAccess",
    "HoldoutBusyError",
    "HoldoutMutex",
    "HoldoutPeriodError",
    "HoldoutPlan",
    "SealedHoldout",
    "assert_period_unopened",
    "classify_hb1",
    "classify_sensitivity_power",
    "frozen_selection",
    "holdout_family",
    "leakage_origins",
    "period_state",
    "plan_from_manifests",
    "power_of",
    "secondary_analyses",
    "sensitivity_kept_rows",
    "sensitivity_spec",
    "unsealed_protocol",
]

#: registry kinds that mean the period's outcomes were (or may have been) read
OPENED_KINDS = ("holdout_open", "holdout_served", "holdout_execution_started", "holdout_result")
HOLDOUT_EXPERIMENT_KINDS = (
    "holdout_period_lock",
    "holdout_freeze",
    "holdout_approval",
    *OPENED_KINDS,
    "holdout_execution_resumed",
    "holdout_execution_failed",
    "holdout_abandoned",
    "holdout_denied",
)
MIN_EFF_DATES = 250  # acceptance protocol §4: comparisons with fewer effective dates select nothing
#: the owner-confirmed OptionMetrics zero-curve unit (Phase 10A sample check), bound into every
#: holdout registration and binding; any other unit is refused before opening or resuming
ZERO_CURVE_UNIT = "percent"
HORIZONS = (1, 5)
STYLES = ("european", "american")
BENCHMARKS = ("persistence_dist", "frozen_iv")


class HoldoutPeriodError(GovernanceError):
    """The holdout period was already opened, started or reported, or is locked elsewhere."""


class HoldoutBusyError(GovernanceError):
    """Another process holds the holdout lifecycle lock (an execution or a concurrent step)."""


_HELD: dict[str, list[int]] = {}  # lock path -> [descriptor, depth], this process only


class HoldoutMutex:
    """Process-exclusive lock over every holdout lifecycle step on one registry
    (``<registry>.holdout.lock``, ``flock``). Re-entrant within a process, so ``execute`` can
    hold it for the whole execution while the steps it calls take it again. Another process
    is refused at once (:class:`HoldoutBusyError`), never queued: two openings or two
    evaluations of the same holdout cannot run concurrently. The operating system releases it
    when the holding process ends, so a crash never leaves it held."""

    def __init__(self, registry: Registry) -> None:
        self.path = registry.path.with_name(registry.path.name + ".holdout.lock")

    def __enter__(self) -> HoldoutMutex:
        key = str(self.path.resolve())
        if key in _HELD:
            _HELD[key][1] += 1
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            os.close(fd)
            raise HoldoutBusyError(
                "another process is running a holdout step on this registry (an execution in "
                "progress or a concurrent command); nothing was done"
            ) from e
        _HELD[key] = [fd, 1]
        return self

    def __exit__(self, *exc: object) -> None:
        key = str(self.path.resolve())
        held = _HELD[key]
        held[1] -= 1
        if held[1] == 0:
            del _HELD[key]
            os.close(held[0])  # releases the lock


# ---------------------------------------------------------------------------- the plan
@dataclass(frozen=True)
class HoldoutPlan:
    """The holdout period, from the verified manifests (no quote file opened).

    ``end`` is the last XNYS session of the last month that contains quotes: the actual
    coverage boundary (August 2025 for the owner's data), never an assumed date."""

    start: date
    end: date
    sessions: tuple[str, ...]
    months: tuple[str, ...]
    vintage_sha256: str
    months_fingerprint: str
    development_end: date
    short_months: tuple[str, ...] = ()

    @property
    def period_id(self) -> str:
        return canonical_sha256(
            {
                "start": self.start.isoformat(),
                "end": self.end.isoformat(),
                "months": list(self.months),
                "vintage": self.vintage_sha256,
                "months_fingerprint": self.months_fingerprint,
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "period_id": self.period_id,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "n_sessions": len(self.sessions),
            "months": list(self.months),
            "vintage_sha256": self.vintage_sha256,
            "months_fingerprint": self.months_fingerprint,
            "development_end": self.development_end.isoformat(),
            "short_months": list(self.short_months),
        }


def plan_from_manifests(
    out: Path, protocol: Any, *, mode: str = "full", cal: Any = None
) -> HoldoutPlan:
    """The holdout plan of ``out`` (``data/wrds``): months, sessions and the fingerprint of
    the holdout months' manifest entries (normalized and acquisition), from the manifests
    alone. Raises if the manifests do not establish the coverage."""
    from amopt.data.calendar import TradingCalendar
    from amopt.data.readiness import verified_coverage
    from amopt.forecasting.real_data import holdout_months, holdout_sessions

    cal = cal or TradingCalendar()
    cov = verified_coverage(out, mode=mode, calendar=cal)
    months = holdout_months(out / "normalized", protocol, mode=mode)
    if not months:
        raise GovernanceError("the verified manifests show no holdout month with quotes")
    sess = holdout_sessions(out / "normalized", protocol, cal, mode=mode)
    norm = json.loads((out / "normalized" / "manifest.json").read_text())["months"]
    parts = json.loads((out / mode / "manifest.json").read_text()).get("parts") or {}
    years = {m[:4] for m in months}
    held_parts = {
        k: v
        for k, v in sorted(parts.items())
        if any(m in k for m in months) or any(k.endswith(f"/{y}") for y in years)
    }
    fp = canonical_sha256({"normalized": {m: norm[m] for m in months}, "acquisition": held_parts})
    short = tuple(
        m
        for m in months
        if cov.trade_dates.get(m, 0) < cov.sessions.get(m, 0) - cov.early_close.get(m, 0)
    )
    return HoldoutPlan(
        start=sess[0],
        end=sess[-1],
        sessions=tuple(d.isoformat() for d in sess),
        months=tuple(months),
        vintage_sha256=cov.acquisition_manifest_sha256,
        months_fingerprint=fp,
        development_end=protocol.validation_end,
        short_months=short,
    )


def leakage_origins(plan: HoldoutPlan, *, H: int = 5) -> list[str]:
    """Two registered leakage-audit origins inside the holdout, from the calendar alone: the
    63rd and the 252nd holdout session (about a quarter and a year in), each with its target
    inside the period."""
    s = plan.sessions
    out = [s[i] for i in (62, 251) if i + H < len(s)]
    if len(out) < 2:
        out = [s[len(s) // 3], s[2 * len(s) // 3]]
    return out


# ---------------------------------------------------------------------------- the seal
#: LockedHoldout's own events, linked to a period through the experiment's period lock
LOCK_KINDS = (
    "holdout_lock",
    "holdout_freeze",
    "holdout_approval",
    "holdout_open",
    "holdout_served",
    "holdout_denied",
    "holdout_result",
)


def _overlaps(a: Mapping[str, Any], plan: HoldoutPlan) -> bool:
    try:
        lo, hi = date.fromisoformat(str(a["start"])), date.fromisoformat(str(a["end"]))
    except (KeyError, ValueError):
        return False
    return lo <= plan.end and plan.start <= hi


def _period_entries(registry: Registry, plan: HoldoutPlan) -> list[dict[str, Any]]:
    """Every registry entry about this period or any OVERLAPPING one, whatever the experiment:
    entries tagged with an overlapping period, and the lock events of every experiment that
    locked an overlapping period. A changed vintage or month list makes a new period id, but
    its dates still overlap, so it cannot reopen the holdout either."""
    ents = registry.verify()
    pids = {
        e["data"]["period_id"]
        for e in ents
        if e["kind"] == "holdout_period_lock" and _overlaps(e["data"].get("plan", {}), plan)
    } | {plan.period_id}
    eids = {
        e["experiment_id"]
        for e in ents
        if e["kind"] == "holdout_period_lock" and e["data"].get("period_id") in pids
    }
    return [
        e
        for e in ents
        if (isinstance(e.get("data"), Mapping) and e["data"].get("period_id") in pids)
        or (e["experiment_id"] in eids and e["kind"] in LOCK_KINDS)
    ]


def period_state(registry: Registry, plan: HoldoutPlan) -> dict[str, Any]:
    """The period's history in the registry, across every experiment identifier."""
    ents = _period_entries(registry, plan)
    kinds = [e["kind"] for e in ents]
    locks = [e for e in ents if e["kind"] == "holdout_period_lock"]
    abandoned = {e["experiment_id"] for e in ents if e["kind"] == "holdout_abandoned"}
    active = [e["experiment_id"] for e in locks if e["experiment_id"] not in abandoned]
    results = [e for e in ents if e["kind"] == "holdout_result"]
    started = [e for e in ents if e["kind"] == "holdout_execution_started"]
    state = (
        "reported"
        if results
        else "executing"
        if started
        else "opened"
        if "holdout_open" in kinds
        else "approved"
        if any(e["kind"] == "holdout_approval" and e["experiment_id"] in active for e in ents)
        else "locked"
        if active
        else "sealed"
    )
    return {
        "period_id": plan.period_id,
        "state": state,
        "active_lock": active[-1] if active else None,
        "experiments": sorted({e["experiment_id"] for e in ents}),
        "events": [
            {
                "seq": e["seq"],
                "kind": e["kind"],
                "experiment_id": e["experiment_id"],
                "utc": e["utc"],
                "entry_sha256": e["entry_sha256"],
            }
            for e in ents
        ],
        "result_status": results[-1]["data"].get("status") if results else None,
    }


def assert_period_unopened(
    registry: Registry, plan: HoldoutPlan, experiment_id: str, *, locking: bool = False
) -> None:
    """Refuse when the PERIOD (whatever the experiment id) was opened, started or reported;
    when locking, also refuse while another experiment holds an active lock on it."""
    ents = _period_entries(registry, plan)
    used = [e for e in ents if e["kind"] in OPENED_KINDS]
    if used:
        e = used[0]
        raise HoldoutPeriodError(
            f"the holdout period {plan.period_id[:12]} was already {e['kind'].split('_', 1)[1]} "
            f"by {e['experiment_id']} (registry entry {e['seq']}): it is evaluated once, ever"
        )
    if locking:
        st = period_state(registry, plan)
        if st["active_lock"] and st["active_lock"] != experiment_id:
            raise HoldoutPeriodError(
                f"the holdout period is locked by {st['active_lock']}; abandon that lock "
                "(before any opening) to lock it under another registration"
            )


# ---------------------------------------------------------------------------- access
@dataclass
class HoldoutAccess:
    """Proof of the single opening, for the data loaders. ``check`` re-reads the lock and the
    registry every time: an access is valid only for the period's one execution, while no
    result has been recorded."""

    experiment_id: str
    period_id: str
    nonce: str
    definition_sha256: str
    registry: Registry
    lock_path: Path
    exec_dir: Path

    def check(self) -> None:
        from amopt.validation.governance import HoldoutLock

        body = HoldoutLock(self.lock_path, self.registry).read()
        ents = self.registry.verify()
        opens = [
            e
            for e in ents
            if e["kind"] == "holdout_open" and e["experiment_id"] == self.experiment_id
        ]
        import hashlib

        ok = (
            body["state"] == "opened"
            and len(opens) == 1
            and body["definition_sha256"] == self.definition_sha256
            and opens[0]["data"]["nonce_sha256"] == hashlib.sha256(self.nonce.encode()).hexdigest()
            and any(
                e["kind"] == "holdout_execution_started"
                and e["data"].get("period_id") == self.period_id
                for e in ents
            )
        )
        if not ok:
            raise GovernanceError("holdout data needs the access of the period's single opening")
        if any(
            e["kind"] == "holdout_result" and e["data"].get("period_id") == self.period_id
            for e in ents
        ):
            raise HoldoutReuseError("the holdout result is recorded: its data is closed")


def unsealed_protocol(protocol: Any, plan: HoldoutPlan, access: Any) -> Any:
    """The development protocol with its development period extended through the holdout
    (``validation_end`` = the plan's last session, ``holdout_start`` = the first day of the
    following month), for the UNCHANGED development loaders (``prepare_panel``,
    ``RealMarket.from_panel``), so the holdout runs exactly the development pipeline.

    Returned only inside the period's single opening: ``access`` must be the live
    :class:`HoldoutAccess` of this plan's period (re-checked against the lock and the
    registry on every call). Months after the plan stay sealed. The protocol FILE and its hash
    are unchanged; this view exists in memory only."""
    from dataclasses import replace

    if not isinstance(access, HoldoutAccess):
        raise GovernanceError("the holdout needs the access of the period's single opening")
    access.check()
    if access.period_id != plan.period_id:
        raise GovernanceError("this access belongs to another holdout period")
    if plan.start < protocol.holdout_start or plan.development_end != protocol.validation_end:
        raise GovernanceError("the plan does not follow this protocol's development period")
    y, m = (plan.end.year + 1, 1) if plan.end.month == 12 else (plan.end.year, plan.end.month + 1)
    return replace(protocol, validation_end=plan.end, holdout_start=date(y, m, 1))


# ---------------------------------------------------------------------------- lifecycle
class SealedHoldout:
    """Freeze, approve, start (opens once), resume (same execution only), record once."""

    def __init__(
        self, lock_path: Path, registry: Registry, registration: Path, plan: HoldoutPlan
    ) -> None:
        self.lh = LockedHoldout(lock_path, registry, registration)
        self.registry, self.plan, self.lock_path = registry, plan, lock_path
        self.eid = self.lh.eid
        self.mutex = HoldoutMutex(registry)
        reg_plan = self.lh.prereg.content.get("holdout", {}).get("period_id")
        if reg_plan != plan.period_id:
            raise GovernanceError(
                "the registration's [holdout].period_id is not this plan's period: the data's "
                "coverage, vintage or holdout months differ from the registered ones"
            )

    def _log(self, kind: str, data: Mapping[str, Any]) -> dict[str, Any]:
        return self.registry.log(kind, self.eid, {"period_id": self.plan.period_id, **data})

    def freeze(self, manifest: Mapping[str, Any]) -> dict[str, Any]:
        with self.mutex:
            assert_period_unopened(self.registry, self.plan, self.eid, locking=True)
            if period_state(self.registry, self.plan)["active_lock"] != self.eid:
                # the period lock comes first: a crash after it leaves a lock to complete or
                # abandon
                self._log(
                    "holdout_period_lock",
                    {
                        "freeze_sha256": canonical_sha256(dict(manifest)),
                        "plan": self.plan.to_dict(),
                    },
                )
            return self.lh.freeze(
                manifest,
                dates=list(self.plan.sessions),
                dataset_fingerprint=self.plan.months_fingerprint,
            )

    def approve(self, *, by: str, statement: str) -> dict[str, Any]:
        with self.mutex:
            assert_period_unopened(self.registry, self.plan, self.eid)
            if "holdout" not in statement.lower():
                raise GovernanceError("the approval statement must name the holdout explicitly")
            return self.lh.approve(by=by, statement=statement)

    def abandon(self, *, by: str, reason: str) -> dict[str, Any]:
        """Retire this lock BEFORE any opening (for example, to re-freeze after a code fix);
        the record stays, and the period can then be locked under a new registration."""
        with self.mutex:
            assert_period_unopened(self.registry, self.plan, self.eid)
            if not by.strip() or len(reason.strip()) < 20:
                raise GovernanceError("abandoning a lock needs a name and a reason (>= 20 chars)")
            e = self._log("holdout_abandoned", {"by": by, "reason": reason})
            if self.lock_path.exists():
                os.replace(self.lock_path, self.lock_path.with_suffix(".abandoned"))
            return e

    def start(
        self,
        *,
        actor: str,
        current_manifest: Mapping[str, Any],
        binding: Mapping[str, Any],
        exec_dir: Path,
    ) -> HoldoutAccess:
        """The single opening: refused unless approved, unchanged since the freeze, and the
        period never opened by any experiment. Logged before any holdout row is read.

        Under the lifecycle lock. Order, so that every crash leaves a closable state: the
        opening is logged (``holdout_open``); the execution record (with its nonce) is written
        atomically; then ``holdout_execution_started`` is logged. A crash before the last step
        leaves an opened period with no execution: it cannot be resumed and is closed as
        INCOMPLETE (``record_incomplete``)."""
        import hashlib

        with self.mutex:
            assert_period_unopened(self.registry, self.plan, self.eid)
            if period_state(self.registry, self.plan)["active_lock"] != self.eid:
                raise HoldoutPeriodError("this registration does not hold the period's active lock")
            if exec_dir.exists():
                raise GovernanceError(f"the execution directory {exec_dir.name} already exists")
            key = self.lh.open(actor=actor, current=current_manifest)
            bsha = canonical_sha256(dict(binding))
            fsha = canonical_sha256(dict(current_manifest))
            exec_dir.mkdir(parents=True, exist_ok=False)
            atomic_write_text(
                exec_dir / "execution.json",
                json.dumps(
                    {
                        "experiment_id": self.eid,
                        "period_id": self.plan.period_id,
                        "nonce": key.nonce,
                        "definition_sha256": key.definition_sha256,
                        "binding": dict(binding),
                        "freeze_sha256": fsha,
                    },
                    default=str,
                ),
                exclusive=True,
            )
            self._log(
                "holdout_execution_started",
                {
                    "actor": actor,
                    "binding_sha256": bsha,
                    "freeze_sha256": fsha,
                    "nonce_sha256": hashlib.sha256(key.nonce.encode()).hexdigest(),
                    "exec_dir": exec_dir.name,
                },
            )
            return HoldoutAccess(
                self.eid,
                self.plan.period_id,
                key.nonce,
                key.definition_sha256,
                self.registry,
                self.lock_path,
                exec_dir,
            )

    def resume(
        self,
        *,
        exec_dir: Path,
        current_manifest: Mapping[str, Any],
        binding: Mapping[str, Any],
        actor: str,
    ) -> HoldoutAccess:
        """Continue the SAME execution after an interruption. Refused when a result exists,
        when another process holds the lifecycle lock (it is still running), or when the
        manifest or binding differ from the started execution's."""
        import hashlib

        with self.mutex:
            return self._resume(exec_dir, current_manifest, binding, actor, hashlib)

    def _resume(
        self,
        exec_dir: Path,
        current_manifest: Mapping[str, Any],
        binding: Mapping[str, Any],
        actor: str,
        hashlib: Any,
    ) -> HoldoutAccess:
        st = period_state(self.registry, self.plan)
        if st["state"] == "reported":
            raise HoldoutReuseError("the holdout result is recorded: nothing to resume")
        if st["state"] != "executing":
            raise GovernanceError("no started execution to resume (close it as INCOMPLETE)")
        started = [
            e
            for e in _period_entries(self.registry, self.plan)
            if e["kind"] == "holdout_execution_started"
        ][-1]
        rec = exec_dir / "execution.json"
        if exec_dir.name != started["data"].get("exec_dir") or not rec.exists():
            self._log("holdout_denied", {"actor": actor, "reason": "resume: not the execution"})
            raise GovernanceError(
                "the execution cannot be resumed: this is not the started execution's directory"
                " (record it as INCOMPLETE instead)"
            )
        ex = json.loads(rec.read_text())
        why = []
        if ex["experiment_id"] != self.eid or ex["period_id"] != self.plan.period_id:
            why.append("another experiment or period")
        if hashlib.sha256(ex["nonce"].encode()).hexdigest() != started["data"]["nonce_sha256"]:
            why.append("not the started execution's directory")
        if canonical_sha256(dict(current_manifest)) != started["data"]["freeze_sha256"]:
            why.append("the freeze manifest changed (code, models, settings or protocol)")
        if canonical_sha256(dict(binding)) != started["data"]["binding_sha256"]:
            why.append("the binding changed (vintage, holdout data or inputs)")
        if why:
            self._log("holdout_denied", {"actor": actor, "reason": "resume: " + "; ".join(why)})
            raise GovernanceError(
                "the execution cannot be resumed: "
                + "; ".join(why)
                + " (record it as INCOMPLETE instead)"
            )
        self._log("holdout_execution_resumed", {"actor": actor, "exec_dir": exec_dir.name})
        return HoldoutAccess(
            self.eid,
            self.plan.period_id,
            ex["nonce"],
            ex["definition_sha256"],
            self.registry,
            self.lock_path,
            exec_dir,
        )

    def record_result(
        self, access: HoldoutAccess, *, status: str, summary: Mapping[str, Any]
    ) -> dict[str, Any]:
        if status not in ("VALID", "INVALID"):
            raise ValueError("an executed holdout is VALID or INVALID")
        with self.mutex:  # serialised: a second result is refused by access.check
            access.check()
            return self._log("holdout_result", {"status": status, "summary": dict(summary)})

    def record_failure(self, access: HoldoutAccess, error: str) -> dict[str, Any]:
        """A crash during the execution (kept; the execution may be resumed, or closed with
        ``record_incomplete``)."""
        with self.mutex:
            return self._log("holdout_execution_failed", {"error": error[:500]})

    def _lock_file_opened(self) -> bool:
        try:  # the raw state only: a crash between the lock write and its registry entry
            return bool(json.loads(self.lock_path.read_text()).get("state") == "opened")
        except (FileNotFoundError, json.JSONDecodeError):
            return False

    def record_incomplete(self, *, by: str, reason: str) -> dict[str, Any]:
        """Close an execution that will not finish: an INCOMPLETE result, final. Covers a
        started execution, and an opening interrupted before its execution started (the
        opening logged, or only the lock file marked opened)."""
        with self.mutex:
            st = period_state(self.registry, self.plan)
            closable = st["state"] in ("executing", "opened") or (
                st["state"] in ("locked", "approved") and self._lock_file_opened()
            )
            if not closable:
                raise GovernanceError(f"nothing to close: the period is {st['state']}")
            if not by.strip() or len(reason.strip()) < 20:
                raise GovernanceError(
                    "closing an execution needs a name and a reason (>= 20 chars)"
                )
            return self._log(
                "holdout_result",
                {"status": "INCOMPLETE", "by": by, "reason": reason, "summary": {}},
            )


# ---------------------------------------------------------------------------- selection
def frozen_selection(
    report: Mapping[str, Any], *, report_sha256: str, development_runs: Mapping[str, Any]
) -> dict[str, Any]:
    """The development selection, frozen (``model_selection.select``'s local report). A style
    whose ``selected`` is None deploys its better benchmark as a ``benchmark_fallback``: it
    is labelled a benchmark, never a promoted model."""
    out: dict[str, Any] = {
        "report_sha256": report_sha256,
        "development_runs": dict(development_runs),
        "styles": {},
    }
    for style in STYLES:
        v = (report.get("styles") or {}).get(style)
        if v is None:
            raise GovernanceError(f"the selection report has no {style} decision")
        sel, pf = v.get("selected"), str(v.get("platform_forecast", ""))
        if sel:
            out["styles"][style] = {
                "deployed": sel,
                "kind": "promoted_model",
                "promoted": True,
                "finding": v.get("finding"),
            }
        else:
            if not pf.startswith("benchmark:") or pf.split(":", 1)[1] not in BENCHMARKS:
                raise GovernanceError(
                    f"{style}: no selection and no benchmark fallback in the report"
                )
            out["styles"][style] = {
                "deployed": pf.split(":", 1)[1],
                "kind": "benchmark_fallback",
                "promoted": False,
                "finding": v.get("finding"),
                "failed_candidates": sorted(
                    c for c, cv in (v.get("candidates") or {}).items() if not cv.get("pass")
                ),
            }
    return out


# ---------------------------------------------------------------------------- hypotheses
def holdout_family(selection: Mapping[str, Any], candidates: Sequence[str]) -> list[dict[str, Any]]:
    """The registered holdout hypotheses (docs/phase10b/holdout-protocol.md §3).

    * HB1 (primary, Holm over its 4 members): per style and horizon, the DEPLOYED configuration
      against the other benchmark (for a benchmark fallback, frozen IV against probabilistic
      persistence), two-sided DM on CRPS per half-spread over matched genuine targets.
    * HB2 (secondary, Holm per horizon over its members, like the development family):
      every development candidate against both benchmarks, per style: does the negative
      finding replicate out of sample? Never selects.
    HB3 (calibration and reliability of the deployed configuration) and HB4 (the selection
    criteria re-applied, descriptively) are criteria, not tests, and are computed by
    ``evaluate_holdout``."""
    fam: list[dict[str, Any]] = []
    for H in HORIZONS:
        for style in STYLES:
            dep = selection["styles"][style]["deployed"]
            other = [b for b in BENCHMARKS if b != dep] or ["persistence_dist"]
            fam.append(
                {
                    "id": f"HB1-{style}-h{H}",
                    "kind": "primary",
                    "family": "HB1",
                    "horizon": H,
                    "style": style,
                    "candidate": dep,
                    "benchmark": other[0],
                }
            )
    for H in HORIZONS:
        for style in STYLES:
            for c in candidates:
                for b in BENCHMARKS:
                    fam.append(
                        {
                            "id": f"HB2-{c}-{b}-{style}-h{H}",
                            "kind": "secondary",
                            "family": f"HB2-h{H}",
                            "horizon": H,
                            "style": style,
                            "candidate": c,
                            "benchmark": b,
                        }
                    )
    return fam


POWER_RULE = (
    "powered iff min(estimated effective dates, non-overlapping dates = floor(n_dates / "
    "ceil(h / origin_step))) >= 250 and the MDE (first Holm step, power 0.8) <= the economic "
    "threshold; a non-rejection never shows equality or superiority"
)
#: the shareable summary's label of the rule (aggregate reports carry labels, not free text)
POWER_RULE_LABEL = "min(est. effective, non-overlapping dates) >= 250 and MDE <= economic threshold"


def _matched_benchmark_mean(
    rows: Sequence[Mapping[str, Any]], cand: str, bench: str, style: str
) -> float:
    """The benchmark's date-level mean CRPS per half-spread on the pair's matched targets
    (both genuine, as ``dm_family`` matches them): the base of the economic threshold."""
    from amopt.forecasting.methods import GENUINE
    from amopt.validation.forecast_eval import chain_codes
    from amopt.validation.inference import date_level

    rs = [
        r
        for r in rows
        if r["style"] == style
        and r["status"].get(cand) == GENUINE
        and r["status"].get(bench) == GENUINE
        and "crps" in r.get(cand, {})
        and "crps" in r.get(bench, {})
    ]
    if not rs:
        return math.nan
    _, dl = date_level(
        np.array([r["t"] for r in rs]),
        np.array([r[bench]["crps"] for r in rs]),
        chain_codes([r["u"] for r in rs]),
    )
    return float(np.mean(dl))


def power_of(
    test: Mapping[str, Any],
    *,
    H: int,
    origin_step: int,
    family_size: int,
    benchmark_mean: float,
) -> dict[str, Any]:
    """The registered power classification of one comparison (protocol v2, F2).

    The estimated effective number of dates (``n_eff_dates``: n times the variance over the
    long-run variance) is NOT bounded by the data: with a negatively autocorrelated loss
    difference it can exceed the number of dates many times over. The power count is
    therefore the smaller of that estimate and the NOMINAL number of non-overlapping dates
    (one origin in every ceil(h / origin_step)). A comparison is powered when that count
    reaches the registered minimum AND its minimum detectable difference (two-sided, first
    Holm step of its family, power 0.8) is within the economic threshold, max(0.25
    half-spreads, 10% of the benchmark's matched CRPS). Untestable comparisons are not
    powered."""
    from amopt.validation import model_selection as ms

    cr = ms.Criteria()
    h_eff = math.ceil(H / origin_step)
    n_dates = int(test.get("n_dates") or 0)
    nominal = n_dates // h_eff
    ne = test.get("n_eff_dates")
    est = float(ne) if isinstance(ne, int | float) and math.isfinite(ne) else math.nan
    n_power = float(min(est, nominal)) if math.isfinite(est) else 0.0
    md, stat = test.get("mean_diff"), test.get("stat")
    se = (
        abs(md / stat)
        if isinstance(md, int | float) and isinstance(stat, int | float) and stat != 0
        else math.inf
    )
    m_ = ms.mde(se, alpha=cr.alpha, family_size=max(int(family_size), 1), power=cr.power)
    econ = (
        max(cr.economic_threshold, cr.economic_relative * benchmark_mean)
        if math.isfinite(benchmark_mean)
        else math.inf
    )
    testable = math.isfinite(float(test.get("p", math.nan)))
    return {
        "n_nonoverlapping_dates": nominal,
        "n_power_dates": n_power,
        "mde": m_,
        "economic_threshold": econ,
        "powered": bool(testable and n_power >= cr.min_eff_dates and m_ <= econ),
    }


def _result_of(t: Mapping[str, Any] | None) -> str:
    """Per comparison: SUPPORTED (Holm-rejected, the deployed configuration better),
    CONTRADICTED (Holm-rejected, worse), otherwise INCONCLUSIVE (including untestable)."""
    if t is None or t.get("untestable") or not t.get("reject_holm"):
        return "INCONCLUSIVE"
    md = t.get("mean_diff") or 0.0
    return "SUPPORTED" if md < 0 else "CONTRADICTED" if md > 0 else "INCONCLUSIVE"


def classify_hb1(tests: Sequence[Mapping[str, Any]], style: str) -> dict[str, Any]:
    """Pre-registered HB1 outcome per style (protocol v2 §6), PER HORIZON first:

    * each horizon is SUPPORTED, CONTRADICTED or INCONCLUSIVE on its own Holm decision;
      a non-rejection is INCONCLUSIVE, never evidence of superiority or of equality;
    * the style is CONTRADICTED if any horizon is, otherwise SUPPORTED at exactly the
      horizons that are (``supported_horizons``), otherwise INCONCLUSIVE;
    * every horizon carries its power classification (:func:`power_of`); a rejection in an
      underpowered comparison is reported as such (its effect size is likely overstated).

    So "supported at h = 1; h = 5 inconclusive (underpowered)" can never read as support at
    h = 5."""
    by = {t["horizon"]: t for t in tests if t.get("style") == style and t.get("family") == "HB1"}
    per: dict[str, Any] = {}
    for H in HORIZONS:
        t = by.get(H)
        per[f"h{H}"] = {
            "result": _result_of(t),
            "powered": bool(t and t.get("powered")),
            "n_power_dates": None if t is None else t.get("n_power_dates"),
            "n_nonoverlapping_dates": None if t is None else t.get("n_nonoverlapping_dates"),
        }
    sup = [H for H in HORIZONS if per[f"h{H}"]["result"] == "SUPPORTED"]
    con = [H for H in HORIZONS if per[f"h{H}"]["result"] == "CONTRADICTED"]
    inc = [H for H in HORIZONS if per[f"h{H}"]["result"] == "INCONCLUSIVE"]
    outcome = "CONTRADICTED" if con else "SUPPORTED" if sup else "INCONCLUSIVE"
    parts = [
        f"h = {H}: {per[f'h{H}']['result'].lower()}"
        + ("" if per[f"h{H}"]["powered"] else " (underpowered)")
        for H in HORIZONS
    ]
    return {
        "outcome": outcome,
        "supported_horizons": sup,
        "contradicted_horizons": con,
        "inconclusive_horizons": inc,
        "by_horizon": per,
        "underpowered": {f"h{H}": not per[f"h{H}"]["powered"] for H in HORIZONS},
        "reading": "; ".join(parts),
    }


# ---------------------------------------------------------------------------- evaluation
@dataclass
class HoldoutEvalConfig:
    n_draws: int
    initial_window: int
    test_size: int
    origin_step: int
    seed: int
    methods: tuple[str, ...]
    candidates: tuple[str, ...]
    leakage_origins: tuple[int, ...]
    alpha: float = 0.05
    extra: dict[str, Any] = field(default_factory=dict)


def evaluate_holdout(
    market: Any,
    tables: Any,
    obs: Mapping[int, Any],
    first_origin: int,
    cfg: HoldoutEvalConfig,
    selection: Mapping[str, Any],
    *,
    year_of: Callable[[int], int],
    checkpoint: Path | None = None,
    run_key: str = "",
    progress: Callable[[str], None] | None = None,
    sensitivity: Mapping[str, Any] | None = None,
    days: Sequence[date] | None = None,
) -> dict[str, Any]:
    """Both horizons on the holdout, under the development settings, then the registered
    hypotheses, criteria and secondary analyses. Returns the local results (row level) and
    the status checks. ``sensitivity``: the SPY dividend sensitivity specification built by
    the registered rule from the opened inputs (None or no lost ex-date: not applicable);
    ``days``: the market's sessions (needed for it)."""
    from amopt.forecasting.arch_ml import ML_METHODS
    from amopt.validation import forecast_eval as fe
    from amopt.validation import model_selection as ms
    from amopt.validation.ml_audit import ml_audit
    from amopt.validation.real_research import FOLD_GAP, MIN_LEAKAGE_ORIGINS, SELECTION_COUNTERS

    if market.holdout_start != market.n_days:
        raise ValueError("the holdout market must hold the full history (holdout_start = n_days)")
    runs: dict[int, dict[str, Any]] = {}
    fam = holdout_family(selection, cfg.candidates)
    all_tests: list[dict[str, Any]] = []
    checks_ran: dict[str, bool] = {}
    checks_passed: dict[str, bool] = {}
    beyond_end: dict[str, int] = {}
    for H in HORIZONS:
        ec = fe.EvalConfig(
            horizon=H,
            n_draws=cfg.n_draws,
            initial_window=cfg.initial_window,
            test_size=cfg.test_size,
            origin_step=cfg.origin_step,
            methods=cfg.methods,
            seed=cfg.seed,
            first_origin=first_origin,
        )
        if progress:
            progress(f"holdout h={H}: walk-forward from origin {first_origin} to the end")
        res = fe.evaluate(
            market,
            tables,
            obs,
            ec,
            progress=progress,
            checkpoint=None if checkpoint is None else checkpoint / f"h{H}",
            run_key=run_key,
        )
        origins = sorted({int(r["t"]) for r in res["rows"]})
        if origins and origins[0] < first_origin:
            raise AssertionError("an origin precedes the holdout")
        beyond_end[f"h{H}"] = H  # the last H sessions have no realisable target (coverage end)
        leak = fe.leakage_checks(
            market, tables, obs, ec, list(cfg.leakage_origins), progress=progress
        )
        ml = [m for m in cfg.methods if m in ML_METHODS]
        audit: dict[str, Any] = {}
        for t in cfg.leakage_origins if ml else ():
            cut = t - H - FOLD_GAP
            _, failed, diag, _ = fe._fit_all(market, obs, ml, cut, H)
            listed = [
                market.contracts[int(obs[t].cids[i])].listed for i in fe.universe(market, obs, t, H)
            ]
            audit[str(t)] = ml_audit(
                diag, methods=ml, cut=cut, origin=t, H=H, listed=listed, failed=failed
            )
        fold = res.get("fold_audit", {})
        tests: list[dict[str, Any]] = []
        for h in [x for x in fam if x["horizon"] == H]:
            got = fe.dm_family(
                res,
                [(h["candidate"], h["benchmark"])],
                H,
                origin_step=cfg.origin_step,
                style=h["style"],
            )
            tests += [
                dict(x, hypothesis=h["id"], family=h["family"], horizon=H, style=h["style"])
                for x in got
            ]
        num = res.get("numerical") or {}
        absent = [
            f"{m}:{k}"
            for m in cfg.methods
            for k in SELECTION_COUNTERS
            if not isinstance(num.get(f"{m}:{k}"), int | float)
        ]
        checks_ran |= {
            f"h{H}:leakage_at_every_origin": len(cfg.leakage_origins) >= MIN_LEAKAGE_ORIGINS
            and all(f"{t}:detail" in leak for t in cfg.leakage_origins),
            f"h{H}:ml_origin_audit": (not ml) or len(audit) == len(cfg.leakage_origins),
            f"h{H}:ml_fold_audit": (not ml)
            or (
                fold.get("folds_audited") == res.get("folds")
                and all(isinstance(x.get("l5"), Mapping) for x in fold.get("folds") or [])
            ),
            f"h{H}:selection_evidence_recorded": isinstance(res.get("rows"), list) and not absent,
            f"h{H}:targets_within_coverage": res.get("max_target_day", -1) < market.n_days,
        }
        checks_passed |= {
            f"h{H}:leakage": bool(leak.get("all_pass")),
            f"h{H}:ml_origin_audit": all(a["all_pass"] for a in audit.values()),
            f"h{H}:ml_fold_audit": (not ml) or bool(fold.get("all_pass")),
        }
        runs[H] = {
            "status": "VALID",
            "horizon": H,
            "rows": res["rows"],
            "tests": [],
            "numerical": dict(num),
            "folds": res.get("folds"),
            "excluded_target_not_quoted": res.get("excluded_target_not_quoted"),
            "fit_failures": res.get("fit_failures"),
            "cost_s": res.get("cost_s"),
            "fold_audit": fold,
            "leakage": leak,
            "ml_audit": audit,
            "origins": len(origins),
            "empty_origins": fold.get("empty_origins"),
        }
        all_tests += tests
    # Holm: HB1 over its 4 members; HB2 per horizon over its members (as in development)
    groups: dict[str, list[dict[str, Any]]] = {}
    for test in all_tests:
        groups.setdefault(test["family"], []).append(test)
    for g in groups.values():
        fe.holm_adjust(g, alpha=cfg.alpha)
    # the registered power classification of EVERY test (protocol v2 §6, F2)
    for x in all_tests:
        x |= power_of(
            x,
            H=x["horizon"],
            origin_step=cfg.origin_step,
            family_size=int(x.get("family_size") or len(groups[x["family"]])),
            benchmark_mean=_matched_benchmark_mean(
                runs[x["horizon"]]["rows"], x["candidate"], x["benchmark"], x["style"]
            ),
        )
    for H in HORIZONS:
        runs[H]["tests"] = [x for x in all_tests if x["family"] == f"HB2-h{H}"]
    checks_ran["inference_families_complete"] = len(all_tests) == len(fam)
    secondary = secondary_analyses(
        runs,
        cfg.methods,
        origin_step=cfg.origin_step,
        tests=all_tests,
        sensitivity=sensitivity,
        days=days,
        alpha=cfg.alpha,
    )
    for H in HORIZONS:  # the sensitivity tests get the same power classification
        sv = secondary[f"h{H}"]["S6_spy_dividend_sensitivity"]
        if sv.get("tests"):
            classify_sensitivity_power(
                sv["tests"],
                sensitivity_kept_rows(runs[H]["rows"], sensitivity or {}, days or [], H),
                H=H,
                origin_step=cfg.origin_step,
            )
    need = ("S1_calibration", "S2_availability", "S3_point_accuracy", "S4_transaction_cost")
    checks_ran["secondary_analyses_complete"] = all(
        all(k in secondary[f"h{H}"][st] for k in need)
        and "S5_cost" in secondary[f"h{H}"]
        and "S6_spy_dividend_sensitivity" in secondary[f"h{H}"]
        for H in HORIZONS
        for st in STYLES
    )
    lost = bool(sensitivity and sensitivity.get("lost_ex_dates"))
    checks_ran["sensitivity_as_registered"] = (not lost) or all(
        secondary[f"h{H}"]["S6_spy_dividend_sensitivity"].get("applicable")
        and secondary[f"h{H}"]["S6_spy_dividend_sensitivity"].get("tests")
        for H in HORIZONS
    )
    status = "VALID" if all(checks_ran.values()) and all(checks_passed.values()) else "INVALID"
    hb1 = {s: classify_hb1(all_tests, s) for s in STYLES}
    # HB3: the deployed configuration's calibration and reliability, per style and horizon
    cr = ms.Criteria()
    hb3: dict[str, Any] = {}
    for style in STYLES:
        dep = selection["styles"][style]["deployed"]
        for H in HORIZONS:
            st = ms.style_stats(runs[H]["rows"], dep, style)
            look = (runs[H]["numerical"] or {}).get(f"{dep}:lookahead")
            cov, dec = st["coverage80"], st["pit_deciles"]
            hb3[f"{style}-h{H}"] = {
                "deployed": dep,
                "eligible": st["eligible"],
                "genuine": st["genuine"],
                "coverage80": cov,
                "pit_deciles": dec,
                "calibration_ok": bool(
                    math.isfinite(cov)
                    and cr.cov80[0] <= cov <= cr.cov80[1]
                    and dec
                    and all(cr.pit_decile[0] <= x <= cr.pit_decile[1] for x in dec)
                ),
                "bad_status_share": st["bad_status_share"],
                "reliability_ok": bool(
                    st["eligible"] > 0
                    and st["bad_status_share"] <= cr.bad_status_share
                    and look == 0
                ),
            }
    # HB4: the development criteria re-applied on the holdout, DESCRIPTIVELY (never selects)
    hb4 = None
    if status == "VALID":
        rep = ms.select(runs, candidates=cfg.candidates, year_of=year_of)

        def holdout_powered(c: str, style: str, h: str, b: str) -> bool:
            return any(
                t["candidate"] == c
                and t["benchmark"] == b
                and t["style"] == style
                and f"h{t['horizon']}" == h
                and t.get("powered")
                for t in all_tests
                if t["family"].startswith("HB2")
            )

        def conds(c: str, style: str, cv: Mapping[str, Any]) -> dict[str, Any]:
            out_c: dict[str, Any] = {}
            for h, hv in cv["conditions"].items():
                d = {k: x for k, x in hv.items() if isinstance(x, bool)}
                for b in BENCHMARKS:  # the holdout power rule replaces the estimated-dates one
                    if f"powered_vs_{b}" in d:
                        d[f"powered_vs_{b}"] = holdout_powered(c, style, h, b)
                out_c[h] = d
            return out_c

        hb4 = {
            s: {
                "note": "descriptive only: nothing is promoted on holdout evidence; power by "
                "the holdout rule",
                "would_pass": sorted(
                    c
                    for c, cv in v["candidates"].items()
                    if all(all(d.values()) for d in conds(c, s, cv).values())
                ),
                "candidates": {
                    c: {
                        "pass": all(all(d.values()) for d in conds(c, s, cv).values()),
                        **conds(c, s, cv),
                    }
                    for c, cv in v["candidates"].items()
                },
            }
            for s, v in rep["styles"].items()
        }
    return {
        "status": status,
        "checks_ran": checks_ran,
        "checks_passed": checks_passed,
        "tests": all_tests,
        "hb1": hb1,
        "hb3": hb3,
        "hb4_descriptive": hb4,
        "secondary": secondary,
        "power_rule": POWER_RULE,
        "runs": runs,
        "coverage_boundary": {
            "last_session_index": market.n_days - 1,
            "origins_without_target": beyond_end,
        },
        "selection": dict(selection),
    }


def _beyond(v: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The transaction-cost component (acceptance protocol §7): the absolute error of the
    median beyond one half-spread, in half-spreads (zero when the median is within a
    half-spread of the mid), its mean and the share of targets with any."""
    ex = np.array([max(float(x["ae"]) - 1.0, 0.0) for x in v])
    return {
        "loss_beyond_half_spread_hs": float(ex.mean()) if ex.size else math.nan,
        "share_beyond_half_spread": float((ex > 0).mean()) if ex.size else math.nan,
    }


def secondary_analyses(
    runs: Mapping[int, Mapping[str, Any]],
    methods: Sequence[str],
    *,
    origin_step: int,
    tests: Sequence[Mapping[str, Any]],
    sensitivity: Mapping[str, Any] | None,
    days: Sequence[date] | None,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """The pre-registered secondary analyses (protocol §1; Phase 10A S1-S5 and the SPY
    dividend sensitivity), per horizon and style. Descriptive, like Phase 10A's S1-S5; the
    sensitivity analysis has its own Holm family. None of them enters HB1 or any selection.

    * S1 calibration: 50/80/95% coverage, 80% width and PIT deciles, own genuine forecasts;
    * S2 availability: every status per method over the eligible targets;
    * S3 point accuracy: mean absolute error of the median per half-spread, own genuine, and
      the matched difference against point persistence (descriptive, as in Phase 10A S3);
    * S4 transaction-cost component: medians inside [bid, ask], losses beyond the half-spread;
    * S5 cost: fit seconds and forecast milliseconds as recorded by the evaluation;
    * S6 SPY dividend sensitivity: :func:`amopt.validation.sensitivity.run_sensitivity` on the
      American HB1 and HB2 comparisons, Holm within the analysis per horizon; or the reason it
      does not apply (no SPY dividend lost inside the holdout)."""
    from amopt.forecasting.methods import GENUINE
    from amopt.validation import forecast_eval as fe
    from amopt.validation.sensitivity import run_sensitivity

    point = "persistence"
    out: dict[str, Any] = {}
    for H, run in runs.items():
        rows = run["rows"]
        hv: dict[str, Any] = {}
        for style in STYLES:
            rs = [r for r in rows if r["style"] == style]
            cal, pt, tc = {}, {}, {}
            for m in methods:
                own = [r[m] for r in rs if r["status"].get(m) == GENUINE and m in r]
                if not own:
                    continue
                met = fe._metrics(own, m in fe.POINT_METHODS)
                if m not in fe.POINT_METHODS:
                    cal[m] = {
                        k: met[k]
                        for k in (
                            "n",
                            "coverage50",
                            "coverage80",
                            "coverage95",
                            "width80_hs",
                            "pit_deciles",
                        )
                    }
                both = [
                    r
                    for r in rs
                    if r["status"].get(m) == GENUINE and r["status"].get(point) == GENUINE
                ]
                pt[m] = {
                    "n": met["n"],
                    "mae_hs": met["mae_hs"],
                    "rmse_hs": met["rmse_hs"],
                    "matched_vs_point_persistence": {
                        "n": len(both),
                        "mae_diff_hs": float(np.mean([r[m]["ae"] - r[point]["ae"] for r in both]))
                        if both and m != point
                        else None,
                    },
                }
                tc[m] = {"n": met["n"], "inside_bid_ask": met["inside_bid_ask"], **_beyond(own)}
            hv[style] = {
                "S1_calibration": cal,
                "S2_availability": fe.availability({"rows": rs}, methods),
                "S3_point_accuracy": pt,
                "S4_transaction_cost": tc,
            }
        num = run.get("numerical") or {}
        hv["S5_cost"] = {
            "seconds": dict(run.get("cost_s") or {}),
            "forecast_ms": {m: num.get(f"{m}:forecast_ms") for m in methods},
        }
        if sensitivity is None or not sensitivity.get("lost_ex_dates"):
            hv["S6_spy_dividend_sensitivity"] = {
                "applicable": False,
                "reason": "no SPY dividend was lost to the declaration rule inside the holdout",
            }
        else:
            if days is None:
                raise ValueError("the dividend sensitivity needs the market's days")
            pairs = [
                (t["hypothesis"], t["candidate"], t["benchmark"])
                for t in tests
                if t["horizon"] == H and t["style"] == sensitivity["style"]
            ]
            sens = run_sensitivity(run, sensitivity, pairs, days=days, H=H, origin_step=origin_step)
            hv["S6_spy_dividend_sensitivity"] = {"applicable": True, **sens}
        out[f"h{H}"] = hv
    return out


SHARE_TEST_KEYS = (
    "hypothesis",
    "family",
    "candidate",
    "benchmark",
    "style",
    "horizon",
    "n_targets",
    "n_dates",
    "n_eff_dates",
    "mean_diff",
    "p",
    "p_holm",
    "reject_holm",
    "untestable",
    "family_size",
    "n_nonoverlapping_dates",
    "n_power_dates",
    "mde",
    "economic_threshold",
    "powered",
)


def sensitivity_kept_rows(
    rows: Sequence[Mapping[str, Any]], spec: Mapping[str, Any], days: Sequence[date], H: int
) -> list[Mapping[str, Any]]:
    """The rows an S6 comparison is computed on: ``run_sensitivity``'s own filter (the
    underlying's rows at the excluded origins removed), unchanged."""
    from amopt.validation.sensitivity import excluded_origins

    drop = excluded_origins(spec, days, H)
    u = spec["underlying"]
    return [r for r in rows if not (r.get("u") == u and r["t"] in drop)]


def classify_sensitivity_power(
    tests: list[dict[str, Any]],
    kept: Sequence[Mapping[str, Any]],
    *,
    H: int,
    origin_step: int,
) -> None:
    """The registered power classification of the S6 tests, in place. The economic threshold's
    benchmark mean comes from the SAME filtered, genuinely matched rows as the sensitivity
    comparison (``kept``), with the registered date-level weighting; the primary tests keep
    theirs from the unfiltered rows."""
    for x in tests:
        x |= power_of(
            x,
            H=H,
            origin_step=origin_step,
            family_size=int(x.get("family_size") or len(tests)),
            benchmark_mean=_matched_benchmark_mean(
                kept, x["candidate"], x["benchmark"], x["style"]
            ),
        )


def _share_secondary(sec: Mapping[str, Any]) -> dict[str, Any]:
    """The secondary analyses, aggregates only (the sensitivity's tests reduced to the
    shareable keys; no excluded date is shown)."""
    out: dict[str, Any] = {}
    for h, hv in sec.items():
        d = dict(hv)
        sv = dict(d["S6_spy_dividend_sensitivity"])
        if sv.get("applicable"):
            sv = {
                k: sv[k]
                for k in (
                    "applicable",
                    "id",
                    "kind",
                    "underlying",
                    "excluded_origin_sessions",
                    "excluded_rows",
                    "rows_kept",
                )
            } | {"tests": [{k: t.get(k) for k in SHARE_TEST_KEYS} for t in sv["tests"]]}
        d["S6_spy_dividend_sensitivity"] = sv
        out[h] = d
    return out


def shareable_summary(
    experiment_id: str, plan: HoldoutPlan, result: Mapping[str, Any]
) -> dict[str, Any]:
    """Aggregates only. INVALID results carry no performance number."""
    out: dict[str, Any] = {
        "experiment_id": experiment_id,
        "status": result["status"],
        "period": {k: v for k, v in plan.to_dict().items() if k not in ("months_fingerprint",)},
        "checks_ran": result["checks_ran"],
        "checks_passed": result["checks_passed"],
        "deployed": {
            s: {k: v for k, v in d.items() if k in ("deployed", "kind", "promoted")}
            for s, d in result["selection"]["styles"].items()
        },
        "promotion_from_holdout": "none: the holdout never promotes a model (protocol §1)",
    }
    if result["status"] != "VALID":
        out["note"] = "INVALID: a mandatory check did not run or failed; no result is reported"
        return out
    out |= {
        "tests": [{k: t.get(k) for k in SHARE_TEST_KEYS} for t in result["tests"]],
        "hb1": result["hb1"],
        "hb3": result["hb3"],
        "hb4_descriptive": result["hb4_descriptive"],
        "power_rule": POWER_RULE_LABEL,
        "secondary": _share_secondary(result["secondary"]),
        "coverage_boundary": result["coverage_boundary"],
        "per_horizon": {
            f"h{H}": {
                k: r.get(k)
                for k in ("folds", "origins", "empty_origins", "excluded_target_not_quoted")
            }
            for H, r in result["runs"].items()
        },
    }
    return out


# ---------------------------------------------------------------------------- registration
def _tv(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int | float):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, list | tuple):
        return "[" + ", ".join(_tv(x) for x in v) + "]"
    raise TypeError(type(v))


def _table(prefix: str, d: Mapping[str, Any], out: list[str]) -> None:
    scalars = {
        k: v
        for k, v in d.items()
        if not isinstance(v, Mapping)
        and not (isinstance(v, list) and v and isinstance(v[0], Mapping))
    }
    if prefix:
        out.append(f"\n[{prefix}]")
    out += [f"{k} = {_tv(v)}" for k, v in scalars.items()]
    for k, v in d.items():
        if isinstance(v, Mapping):
            _table(f"{prefix}.{k}" if prefix else k, v, out)
        elif isinstance(v, list) and v and isinstance(v[0], Mapping):
            for item in v:
                out.append(f"\n[[{prefix + '.' if prefix else ''}{k}]]")
                out += [f"{kk} = {_tv(vv)}" for kk, vv in item.items()]


def toml_dumps(d: Mapping[str, Any]) -> str:
    out: list[str] = []
    _table("", d, out)
    text = "\n".join(out) + "\n"
    if tomllib.loads(text) != json.loads(json.dumps(d)):  # round trip (dates as strings)
        raise ValueError("the registration does not round-trip through TOML")
    return text


def registration_content(
    *,
    experiment_id: str,
    plan: HoldoutPlan,
    selection: Mapping[str, Any],
    development: Mapping[str, Any],
    candidates: Sequence[str],
    binding: Mapping[str, Any],
    protocol: Mapping[str, Any],
    development_inputs: Mapping[str, Any],
    sensitivity_lead: int,
) -> dict[str, Any]:
    """The holdout registration: the holdout protocol's hypotheses and rules, bound to the
    plan, the frozen development selection and the development settings (``development``:
    the H1 registration's content, from which the settings are copied unchanged).

    ``binding`` must carry the protocol's zero-curve unit (F1). ``development_inputs``: the
    VALID development runs' input hashes (panel, supporting inputs, protocol), checked again
    before the opening. ``sensitivity_lead``: the development registration's SPY declaration
    lead in sessions, the window of the holdout's dividend sensitivity rule (frozen here)."""
    rt = development["runtime"]
    real = rt.get("real", {})
    missing = [c for c in candidates if c not in rt["methods"]]
    if missing:
        raise GovernanceError(f"candidates not in the development methods: {missing}")
    unit = (protocol.get("conventions") or {}).get("zero_curve_unit")
    if unit != ZERO_CURVE_UNIT or binding.get("zero_curve_unit") != unit:
        raise GovernanceError(
            f"the zero-curve unit must be bound as {ZERO_CURVE_UNIT!r} (protocol {unit!r}, "
            f"binding {binding.get('zero_curve_unit')!r})"
        )
    need_in = ("panel_sha256", "inputs_sha256", "protocol_sha256")
    if any(not development_inputs.get(k) for k in need_in):
        raise GovernanceError(f"the development input hashes need {list(need_in)}")
    if int(sensitivity_lead) < 0:
        raise GovernanceError("the dividend sensitivity lead must be >= 0 sessions")
    fam = holdout_family(selection, candidates)
    hyps = [
        {
            "id": h["id"],
            "kind": h["kind"],
            "statement": (
                f"{h['style']}, h = {h['horizon']}: {h['candidate']} and "
                f"{h['benchmark']} have equal expected CRPS per half-spread on the "
                "matched genuine targets of the holdout (two-sided)"
            ),
            "metric": "M1",
            "benchmark": "B1" if h["benchmark"] == "persistence_dist" else "B2",
            "test": "diebold_mariano",
            "direction": "two-sided",
        }
        for h in fam
    ]
    origins = leakage_origins(plan)
    content: dict[str, Any] = {
        "experiment_id": experiment_id,
        "title": (
            "Phase 10B final holdout: the frozen development configuration (benchmark "
            "fallback where nothing was promoted) against the registered benchmarks, and "
            "the replication of the development finding, 2024-01 to the end of the data"
        ),
        "evaluation_track": "future_forecast",
        "price_provenance": "observed_market",
        "exercise_styles": list(STYLES),
        "success_criteria": protocol["reporting"]["success_criteria"],
        "failure_criteria": protocol["reporting"]["failure_criteria"],
        "seeds": {"draws": int((development.get("seeds") or {}).get("draws", 0))},
        "data": {
            "dataset": f"OptionMetrics IvyDB US, vintage {plan.vintage_sha256[:16]}, "
            f"holdout {plan.start} to {plan.end} ({len(plan.months)} months)"
        },
        "splits": {
            "horizon": max(HORIZONS),
            "embargo": max(HORIZONS),
            "initial_window": int(real.get("initial_window", 756)),
            "test_size": int(real.get("test_size", 63)),
        },
        "inference": {
            "holm_family": [h["id"] for h in fam if h["kind"] == "primary"],
            "hac_kernel": "rectangular",
            "hac_lag": max(HORIZONS) - 1,
            "hac_lag_rule": "h - 1 per horizon",
            "bootstrap_block": max(3 * max(HORIZONS), 5),
            "alpha": 0.05,
            "secondary_holm": "per horizon over the HB2 members",
        },
        "benchmarks": [
            {
                "id": "B1",
                "method": "persistence_dist",
                "description": "probabilistic persistence (protocol v2)",
            },
            {
                "id": "B2",
                "method": "frozen_iv",
                "description": "frozen implied volatility (protocol v2)",
            },
        ],
        "metrics": [{"id": "M1", "description": "CRPS per half-spread of the target's quote"}],
        "hypotheses": hyps,
        "holdout": {
            **plan.to_dict(),
            "horizons": list(HORIZONS),
            "leakage_origins": origins,
            "protocol_id": protocol["protocol_id"],
            "protocol_sha256": canonical_sha256(dict(protocol)),
            "min_effective_dates": MIN_EFF_DATES,
            "deployed": {s: dict(v) for s, v in selection["styles"].items()},
            "selection_report_sha256": selection["report_sha256"],
            "development_runs": dict(selection["development_runs"]),
            "development_inputs": {k: str(development_inputs[k]) for k in need_in},
            "zero_curve_unit": unit,
            "power_rule": POWER_RULE,
            "sensitivity": {
                "id": "SENS-HB-SPY-DIV",
                "underlying": "SPY",
                "style": "american",
                "declaration_lead_sessions": int(sensitivity_lead),
                "rule": "the Phase 10A rule (amopt.validation.sensitivity) on the SPY dividends "
                "lost inside the holdout, with this frozen lead",
                "family": "Holm per horizon over the american HB1 and HB2 members",
            },
        },
        # the development settings, copied unchanged; the binding is the holdout's own
        "runtime": {
            "methods": list(rt["methods"]),
            "styles": list(rt.get("styles", STYLES)),
            "n_draws": int(rt["n_draws"]),
            "benchmark_methods": dict(rt.get("benchmark_methods", {})),
            "horizons": list(HORIZONS),
            "candidates": list(candidates),
            "initial_window": int(real.get("initial_window", 756)),
            "test_size": int(real.get("test_size", 63)),
            "origin_step": int(real.get("origin_step", 1)),
            "seed_draws": int((development.get("seeds") or {}).get("draws", 0)),
            "development_experiment": str(development["experiment_id"]),
            "development_registration_sha256": canonical_sha256(dict(development)),
            "code_sha256": str(binding.get("code", "")),
            "lock_sha256": str(binding.get("lock", "")),
            "binding": dict(binding),
        },
    }
    problems = Preregistration(content).validate()
    if problems:
        raise GovernanceError("the holdout registration is invalid: " + "; ".join(problems))
    return content


def sensitivity_spec(
    content: Mapping[str, Any], lost: Iterable[tuple[str, date]], plan: HoldoutPlan
) -> dict[str, Any]:
    """The holdout's SPY dividend sensitivity specification, by the registered rule: the
    underlying's dividends lost to the declaration rule (``lost``: (underlying, ex-date), from
    the opened inputs) with an ex-date inside the holdout, and the development's frozen
    declaration lead. A lost ex-date before the holdout cannot touch a holdout origin (the
    excluded span ends at the ex-date). ``lost_ex_dates`` empty: not applicable."""
    from amopt.validation.sensitivity import KIND

    sec = content["holdout"]["sensitivity"]
    ex = sorted(d for u, d in lost if u == sec["underlying"] and plan.start <= d <= plan.end)
    return {
        "id": sec["id"],
        "kind": KIND,
        "underlying": sec["underlying"],
        "style": sec["style"],
        "lost_ex_dates": [d.isoformat() for d in ex],
        "declaration_lead_sessions": int(sec["declaration_lead_sessions"]),
        "statement": "Retrospective (uses the knowledge that these dividends are missing); "
        "reported beside the primary results; never used for selection",
    }


def with_freeze(content: Mapping[str, Any], manifest: Mapping[str, Any]) -> dict[str, Any]:
    missing = [k for k in FREEZE_FIELDS if k not in manifest]
    if missing:
        raise GovernanceError(f"the freeze manifest lacks {missing}")
    return {**dict(content), "freeze": {"freeze_sha256": canonical_sha256(dict(manifest))}}


def years_of(days: Iterable[date]) -> Callable[[int], int]:
    ys = np.array([d.year for d in days])
    return lambda t: int(ys[t])


def new_exec_dir(root: Path, experiment_id: str) -> Path:
    from datetime import UTC, datetime

    return (
        root
        / experiment_id
        / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + secrets.token_hex(3))
    )


def eval_config_of(content: Mapping[str, Any], market_days: Sequence[str]) -> HoldoutEvalConfig:
    """The evaluation settings of a holdout registration; leakage origins as day indices."""
    rt, ho = content["runtime"], content["holdout"]
    idx = {d: i for i, d in enumerate(market_days)}
    missing = [d for d in ho["leakage_origins"] if d not in idx]
    if missing:
        raise GovernanceError(f"leakage origins not in the market: {missing}")
    return HoldoutEvalConfig(
        n_draws=int(rt["n_draws"]),
        initial_window=int(rt["initial_window"]),
        test_size=int(rt["test_size"]),
        origin_step=int(rt["origin_step"]),
        seed=int(rt["seed_draws"]),
        methods=tuple(rt["methods"]),
        candidates=tuple(rt["candidates"]),
        leakage_origins=tuple(idx[d] for d in ho["leakage_origins"]),
    )
