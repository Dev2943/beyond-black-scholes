"""Shared test configuration.

Tests are categorised by directory; the matching marker is applied
automatically so `-m unit`, `-m property`, etc. select by category.
"""

from __future__ import annotations

from pathlib import Path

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
