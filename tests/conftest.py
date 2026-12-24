"""Shared test configuration.

Tests are categorised by directory; the matching marker is applied
automatically so `-m unit`, `-m property`, etc. select by category.
"""

from __future__ import annotations

import builtins
import io
import json
import os
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest
from hypothesis import HealthCheck, settings

ROOT = Path(__file__).resolve().parents[1]

# Hypothesis: derandomised in CI so a failure reproduces exactly; examples are
# printed on failure. Locally, `--hypothesis-profile=dev` explores more.
settings.register_profile(
    "ci",
    derandomize=True,
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile("dev", max_examples=1000, deadline=None)
settings.load_profile("ci")

_CATEGORY = {"unit", "property", "integration", "reference", "benchmark"}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        parts = Path(str(item.fspath)).relative_to(ROOT / "tests").parts
        if parts and parts[0] in _CATEGORY:
            item.add_marker(getattr(pytest.mark, parts[0]))


@pytest.fixture
def repo_root() -> Path:
    return ROOT


# ------------------------------------- real-data layout fixtures (PR #13 review F1)
_HOLDOUT_FILE = re.compile(r"option_quotes[/\\\\]20(2[4-9])-\d\d\.parquet")


def write_owner_layout(out: Path, *, last: tuple[int, int] = (2025, 8)) -> None:
    """The owner's normalized layout: 132 partitions 2015-01..2025-12, months after ``last``
    EMPTY, with matching acquisition and normalization manifests. The files hold garbage."""
    from amopt.data.calendar import TradingCalendar

    cal = TradingCalendar()
    q = out / "normalized" / "option_quotes"
    q.mkdir(parents=True)
    months: dict[str, Any] = {}
    parts: dict[str, Any] = {}
    for y in range(2015, 2026):
        for m in range(1, 13):
            label = f"{y}-{m:02d}"
            fd = os.open(q / f"{label}.parquet", os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
            os.write(fd, b"not parquet: must never be opened")  # os-level: not the guarded open
            os.close(fd)
            end = date.fromordinal(date(y + (m == 12), m % 12 + 1, 1).toordinal() - 1)
            n = len(cal.sessions(date(y, m, 1), end)) if (y, m) <= last else 0
            sha = f"{label}-sha"
            parts[f"option_price/{label}"] = {"rows": 1000 * n, "sha256": sha}
            months[label] = {
                "dependencies": {"inputs": {f"option_price/{label}": sha}},
                "rows_in": 1000 * n,
                "quotes": 990 * n,
                "trade_dates": n,
            }
    (out / "normalized" / "manifest.json").write_text(json.dumps({"months": months}))
    (out / "full").mkdir()
    (out / "full" / "manifest.json").write_text(json.dumps({"parts": parts}))


@pytest.fixture
def owner_layout() -> Callable[..., None]:
    return write_owner_layout


@pytest.fixture
def forbid_holdout_reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every attempt to open a 2024+ quote partition (Python or pyarrow) raises and is logged.
    Needed because tests may run as root, where file permissions do not stop a read."""
    attempts: list[str] = []

    def guard(fn: Callable[..., Any]) -> Callable[..., Any]:
        def wrapped(path: Any, *a: Any, **k: Any) -> Any:
            if _HOLDOUT_FILE.search(str(path)):
                attempts.append(str(path))
                raise PermissionError(f"holdout file opened: {path}")
            return fn(path, *a, **k)

        return wrapped

    monkeypatch.setattr(builtins, "open", guard(builtins.open))
    monkeypatch.setattr(io, "open", guard(io.open))
    for name in ("ParquetFile", "read_table", "read_metadata", "read_schema"):
        monkeypatch.setattr(pq, name, guard(getattr(pq, name)))
    return attempts
