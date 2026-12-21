"""Immutable experiment manifests.

A manifest is written once, before results are interpreted, and records what
is needed to explain a result later: configuration hash, root seed, input data
hashes, code version and environment. Writing refuses to overwrite an existing
file (immutability is enforced by the writer, not by convention).
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from amopt.core.hashing import canonical_json, canonical_sha256, file_sha256

__all__ = ["ExperimentManifest", "build_manifest", "write_manifest"]

# Packages whose versions affect numerical results; recorded in every manifest.
TRACKED_PACKAGES = ("amopt", "numpy", "scipy", "QuantLib")


@dataclass(frozen=True)
class ExperimentManifest:
    experiment_id: str
    created_utc: str
    config_sha256: str
    root_seed: int
    git_commit: str | None
    git_dirty: bool | None
    python: str
    platform: str
    packages: dict[str, str | None]
    inputs: dict[str, str] = field(default_factory=dict)  # relative path -> sha256
    config: dict[str, Any] = field(default_factory=dict)


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], capture_output=True, text=True, check=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip()


def _version(pkg: str) -> str | None:
    try:
        return metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return None


def build_manifest(
    experiment_id: str,
    config: dict[str, Any],
    root_seed: int,
    inputs: list[Path] | None = None,
    base_dir: Path | None = None,
) -> ExperimentManifest:
    """Collect a manifest for ``config`` and the given input files."""
    if not experiment_id or "/" in experiment_id:
        raise ValueError("experiment_id must be non-empty and contain no '/'")
    base = base_dir or Path.cwd()
    hashed = {
        str(Path(p).resolve().relative_to(base.resolve())): file_sha256(p) for p in inputs or []
    }
    status = _git("status", "--porcelain")
    return ExperimentManifest(
        experiment_id=experiment_id,
        created_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        config_sha256=canonical_sha256(config),
        root_seed=root_seed,
        git_commit=_git("rev-parse", "HEAD"),
        git_dirty=None if status is None else bool(status),
        python=sys.version.split()[0],
        platform=f"{platform.system()}-{platform.machine()}",
        packages={p: _version(p) for p in TRACKED_PACKAGES},
        inputs=hashed,
        config=json.loads(canonical_json(config)),
    )


def write_manifest(manifest: ExperimentManifest, directory: Path) -> Path:
    """Write ``<directory>/<experiment_id>.manifest.json``; never overwrite."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{manifest.experiment_id}.manifest.json"
    with path.open("x", encoding="utf-8") as fh:  # "x": fail if it exists
        fh.write(json.dumps(asdict(manifest), indent=2, sort_keys=True) + "\n")
    return path
