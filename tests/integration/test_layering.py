"""Static architecture checks: subsystem import boundaries (ADR-0002) and
repository hygiene (no proprietary data or secrets tracked by git)."""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "amopt"

# subsystem -> amopt subsystems it may import (core is always allowed)
ALLOWED: dict[str, set[str]] = {
    "core": set(),
    "data": set(),
    "pricing": set(),
    "volsurface": {"pricing"},
    "calibration": {"pricing", "volsurface"},
    # Phase 6: Q-measure models; they use the calibration data types, never the reverse
    "models": {"pricing", "volsurface", "calibration"},
    "forecasting": {"data", "pricing", "volsurface", "calibration", "models"},
    "validation": {"data", "pricing", "volsurface", "calibration", "forecasting", "models"},
    "integration": {
        "data",
        "pricing",
        "volsurface",
        "calibration",
        "forecasting",
        "validation",
        "models",
    },
}
# third-party modules pricing must never touch (vendors, references, I/O, web)
PRICING_FORBIDDEN = {
    "QuantLib",
    "pandas",
    "polars",
    "duckdb",
    "requests",
    "httpx",
    "fastapi",
    "yfinance",
    "wrds",
}


def _imports(py: Path) -> set[str]:
    tree = ast.parse(py.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


@pytest.mark.parametrize("subsystem", sorted(ALLOWED))
def test_subsystem_imports_respect_boundaries(subsystem: str) -> None:
    bad = []
    for py in (SRC / subsystem).rglob("*.py"):
        for mod in _imports(py):
            parts = mod.split(".")
            if parts[0] == "amopt" and len(parts) > 1:
                target = parts[1]
                if target not in {"core", subsystem} and target not in ALLOWED[subsystem]:
                    bad.append(f"{py.relative_to(SRC)} imports {mod}")
            if subsystem == "pricing" and parts[0] in PRICING_FORBIDDEN:
                bad.append(f"{py.relative_to(SRC)} imports forbidden {mod}")
    assert not bad, "\n".join(bad)


def test_allowed_graph_is_acyclic() -> None:
    state: dict[str, int] = {}

    def visit(n: str) -> None:
        state[n] = 1
        for m in ALLOWED[n]:
            assert state.get(m) != 1, f"cycle through {n} -> {m}"
            if m not in state:
                visit(m)
        state[n] = 2

    for n in ALLOWED:
        if n not in state:
            visit(n)


@pytest.mark.parametrize(
    "path",
    [
        "data/raw/optionmetrics/opprcd2024.parquet",
        "data/vendor/x.csv",
        ".env",
        "secrets/wrds.pgpass",
        "artifacts/run-1/out.parquet",
        "data/cache/q.duckdb",
    ],
)
def test_proprietary_and_secret_paths_are_git_ignored(path: str) -> None:
    root = SRC.parents[1]
    res = subprocess.run(["git", "check-ignore", "-q", path], cwd=root, check=False)
    assert res.returncode == 0, f"{path} is not git-ignored"
