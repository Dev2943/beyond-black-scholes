"""Regression baselines (Phase 2F): pricing, Greek, accuracy, work-counter, dependency and
determinism regressions against benchmarks/baselines/phase2.json. See
amopt.validation.regression for the rules. A failure here means: something changed. If the
change is intended, regenerate with scripts/phase2/make_baseline.py --reason "..." (which
records it); never edit the stored values by hand."""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path
from typing import Any

import pytest

from amopt.validation.regression import (
    ACCURACY_SLACK,
    REL_GREEK,
    REL_PRICE,
    compute_entry,
    regression_cases,
    rounded_chain_hash,
    uv_lock_sha256,
)
from amopt.validation.synthetic import ScenarioSpec, generate_chain

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
BASE: dict[str, Any] = json.loads((ROOT / "benchmarks" / "baselines" / "phase2.json").read_text())
CASES = regression_cases()


def _mb() -> Any:
    spec = importlib.util.spec_from_file_location(
        "make_baseline", ROOT / "scripts" / "phase2" / "make_baseline.py"
    )
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_case_set_unchanged() -> None:
    assert _mb().case_set_hash() == BASE["manifest"]["case_set_sha256"], (
        "regression case set changed: regenerate the baseline with a reason"
    )
    assert len(BASE["entries"]) == len(CASES)


def test_dependencies_unchanged() -> None:
    assert uv_lock_sha256(ROOT) == BASE["manifest"]["uv_lock_sha256"], (
        "uv.lock changed: re-run the suite, then regenerate the baseline with a reason"
    )


def test_history_consistent() -> None:
    assert BASE["history"][-1]["revision"] == BASE["revision"]
    assert [h["revision"] for h in BASE["history"]] == list(range(1, BASE["revision"] + 1))
    assert "not market data" in BASE["label"]


@pytest.mark.parametrize("bc", CASES, ids=[f"{b.engine}:{b.case.case_id}" for b in CASES])
def test_engine_regression(bc) -> None:  # type: ignore[no-untyped-def]
    new = compute_entry(bc, with_reference=False)
    old = BASE["entries"][new["id"]]
    assert new["status"] == old["status"]
    if old["status"] != "OK":
        return
    scale = max(1.0, abs(old["value"]))
    assert abs(new["value"] - old["value"]) <= REL_PRICE * scale, "pricing regression"
    for g, v in old["greeks"].items():
        assert abs(new["greeks"][g] - v) <= REL_GREEK * max(1.0, abs(v)), f"{g} regression"
    assert new["work"] == old["work"], "work-counter (performance) regression"
    ref = old.get("reference")
    if ref is not None:
        err = abs(new["value"] - ref["value"])
        assert err <= ACCURACY_SLACK * ref["abs_error"] + REL_PRICE * scale, "accuracy regression"


def test_synthetic_chain_deterministic() -> None:
    kw: dict[str, Any] = {k: tuple(v) if isinstance(v, list) else v
                          for k, v in BASE["chain"]["spec"].items()}  # fmt: skip
    spec = ScenarioSpec(**kw)
    ch = generate_chain(spec)
    assert rounded_chain_hash(ch.records()) == BASE["chain"]["rounded_hash"]


def test_tolerances_recorded() -> None:
    t = BASE["manifest"]["tolerances"]
    assert t["REL_PRICE"] == REL_PRICE
    assert t["ACCURACY_SLACK"] == ACCURACY_SLACK
    assert math.isfinite(REL_GREEK)
