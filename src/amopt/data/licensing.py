"""Dataset licence controls.

Every dataset the project touches must be registered in ``data/licences.toml``
with its licence terms. Code asks :func:`require_use` before reading a
dataset for a purpose; unregistered datasets and unpermitted purposes raise.

This is a guard rail, not legal advice: the registry records what the licence
says so the code cannot silently drift from it (e.g. publishing figures
derived from a dataset whose licence forbids redistribution).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

__all__ = ["DatasetLicence", "LicenceError", "Purpose", "load_registry", "require_use"]


class Purpose(StrEnum):
    RESEARCH = "research"  # private analysis
    #: downloading licensed rows to approved local storage (git-ignored), e.g. a WRDS pull
    ACQUIRE_LOCAL = "acquire_local"
    PUBLISH_AGGREGATES = "publish_aggregates"  # charts/statistics in public write-ups
    REDISTRIBUTE = "redistribute"  # sharing raw or row-level data
    COMMIT_TO_GIT = "commit_to_git"  # storing the data in the repository


class LicenceError(PermissionError):
    pass


@dataclass(frozen=True)
class DatasetLicence:
    dataset_id: str
    branch: str  # "A" synthetic/forward-collected, "B" WRDS/OptionMetrics, "C" paid vendor
    source: str
    licence: str
    permitted: frozenset[Purpose]
    retain_until: date | None
    status: str  # "available" | "pending" | "not_approved"
    #: what the rows are: "observed" market data, "sample" (format only) or "synthetic".
    #: The Parquet store refuses rows whose provenance differs (Phase 4).
    provenance: str | None = None
    notes: str = ""


def load_registry(path: Path) -> dict[str, DatasetLicence]:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    out: dict[str, DatasetLicence] = {}
    for ds_id, d in raw.get("dataset", {}).items():
        if d["branch"] not in {"A", "B", "C"}:
            raise ValueError(f"{ds_id}: branch must be A, B or C")
        if d["status"] not in {"available", "pending", "not_approved"}:
            raise ValueError(f"{ds_id}: unknown status {d['status']!r}")
        prov = d.get("provenance")
        if prov is not None and prov not in {"observed", "sample", "synthetic"}:
            raise ValueError(f"{ds_id}: unknown provenance {prov!r}")
        out[ds_id] = DatasetLicence(
            dataset_id=ds_id,
            branch=d["branch"],
            source=d["source"],
            licence=d["licence"],
            permitted=frozenset(Purpose(p) for p in d.get("permitted", [])),
            retain_until=d.get("retain_until"),
            status=d["status"],
            provenance=prov,
            notes=d.get("notes", ""),
        )
    return out


def require_use(
    registry: dict[str, DatasetLicence],
    dataset_id: str,
    purpose: Purpose,
    today: date | None = None,
) -> DatasetLicence:
    """Return the licence if ``purpose`` is permitted today, else raise LicenceError."""
    lic = registry.get(dataset_id)
    if lic is None:
        raise LicenceError(f"dataset {dataset_id!r} is not registered in data/licences.toml")
    if lic.status != "available":
        raise LicenceError(f"dataset {dataset_id!r} is {lic.status}, not available")
    if purpose not in lic.permitted:
        raise LicenceError(f"{purpose.value!r} is not permitted for {dataset_id!r} ({lic.licence})")
    if lic.retain_until is not None and (today or date.today()) > lic.retain_until:
        raise LicenceError(f"retention for {dataset_id!r} ended on {lic.retain_until.isoformat()}")
    return lic
