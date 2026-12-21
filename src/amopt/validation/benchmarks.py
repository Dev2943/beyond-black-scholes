"""Numerical benchmark register: loading, validation and change control.

The register (``benchmarks/register.toml``) holds reference values that tests
may compare against. Each entry has a status:

* ``provisional``: a candidate value (e.g. from a research document or a single
  method). Tests may REPORT against it but must not treat it as truth.
* ``independently_reproduced``: reproduced by at least two different methods
  (e.g. closed form at high precision + QuantLib) within the stated tolerance.
* ``rejected``: shown to be wrong or ill-specified; kept for the record.

Change control: ``benchmarks/register.lock.json`` stores, per entry, the
revision number and a hash of the fields that define it (inputs, value,
tolerance, status). Any edit to those fields fails the integrity test until
the lock is regenerated AND a history line is added, so a reference value or
tolerance can never change silently (Task 0.6).
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from amopt.core.hashing import canonical_sha256

__all__ = ["Benchmark", "load_register", "lock_payload", "validate_register"]

STATUSES = ("provisional", "independently_reproduced", "rejected")


@dataclass(frozen=True)
class Benchmark:
    id: str
    model: str
    quantity: str
    inputs: dict[str, Any]
    value: float | None
    status: str
    tolerance_abs: float | None
    tolerance_justification: str
    sources: tuple[str, ...]
    reproductions: tuple[dict[str, Any], ...]
    history: tuple[dict[str, Any], ...]
    revision: int
    rejection_reason: str | None
    notes: str

    def fingerprint(self) -> str:
        return canonical_sha256(
            {
                "inputs": self.inputs,
                "value": self.value,
                "tolerance_abs": self.tolerance_abs,
                "status": self.status,
            }
        )


def load_register(path: Path) -> list[Benchmark]:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    out = []
    for b in raw.get("benchmark", []):
        out.append(
            Benchmark(
                id=b["id"],
                model=b["model"],
                quantity=b["quantity"],
                inputs=dict(b["inputs"]),
                value=b.get("value"),
                status=b["status"],
                tolerance_abs=b.get("tolerance_abs"),
                tolerance_justification=b.get("tolerance_justification", ""),
                sources=tuple(b.get("sources", [])),
                reproductions=tuple(b.get("reproductions", [])),
                history=tuple(b.get("history", [])),
                revision=int(b["revision"]),
                rejection_reason=b.get("rejection_reason"),
                notes=b.get("notes", ""),
            )
        )
    return out


def validate_register(entries: list[Benchmark]) -> list[str]:
    """Return a list of problems (empty if the register is internally consistent)."""
    problems: list[str] = []
    seen: set[str] = set()
    for b in entries:
        p = f"{b.id}:"
        if b.id in seen:
            problems.append(f"{p} duplicate id")
        seen.add(b.id)
        if b.status not in STATUSES:
            problems.append(f"{p} unknown status {b.status!r}")
        if (
            not b.history
            or b.history[-1].get("revision") != b.revision
            or len(b.history) != b.revision
        ):
            problems.append(
                f"{p} revision {b.revision} must equal the number of history lines and the last one"
            )
        if b.status == "rejected" and not b.rejection_reason:
            problems.append(f"{p} rejected entries need rejection_reason")
        if b.value is not None and b.status != "rejected":
            if b.tolerance_abs is None or not b.tolerance_abs > 0:
                problems.append(f"{p} a value needs a positive tolerance_abs")
            if not b.tolerance_justification.strip():
                problems.append(f"{p} tolerance needs a justification")
        if b.status == "independently_reproduced":
            methods = {r.get("method") for r in b.reproductions}
            if len(methods) < 2:
                problems.append(f"{p} independently_reproduced needs >=2 distinct methods")
            if b.value is None or b.tolerance_abs is None:
                problems.append(f"{p} independently_reproduced needs value and tolerance")
            else:
                for r in b.reproductions:
                    if abs(float(r["value"]) - b.value) > b.tolerance_abs:
                        problems.append(
                            f"{p} reproduction {r.get('method')} differs by more than tolerance"
                        )
    return problems


def lock_payload(entries: list[Benchmark]) -> dict[str, dict[str, Any]]:
    return {b.id: {"revision": b.revision, "sha256": b.fingerprint()} for b in entries}


def check_lock(entries: list[Benchmark], lock_path: Path) -> list[str]:
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    now = lock_payload(entries)
    problems = []
    for bid in sorted(set(lock) | set(now)):
        if bid not in lock:
            problems.append(f"{bid}: not in lock file (new entries must be locked)")
        elif bid not in now:
            problems.append(f"{bid}: removed from register (mark it rejected instead)")
        elif lock[bid] != now[bid]:
            problems.append(
                f"{bid}: changed without a lock update + history line ({lock[bid]} -> {now[bid]})"
            )
    return problems
