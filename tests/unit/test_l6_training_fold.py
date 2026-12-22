"""Review 2, finding 2: L6 must check the eligible TRAINING FOLD, not truncation at the origin.

Reviewer reproduction: training observations [1, 2] and an evaluation observation 100 that is
already published at the forecast origin. Correct training mean 1.5; a leaked fit gives
34.333...; the Phase 2V L6 (rerun on data truncated at the origin) passed it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from amopt.data.pit import PITRecord, PITStore
from amopt.validation.leakage import PipelineOutput, leakage_suite

pytestmark = pytest.mark.unit

D0 = datetime(2025, 1, 6, 21, tzinfo=UTC)
DAYS = [D0 + timedelta(days=k) for k in range(4)]
ING = datetime(2026, 12, 22, tzinfo=UTC)
VALUES = {0: 1.0, 1: 2.0, 2: 100.0}  # dates 0, 1: training; date 2: evaluation (published)
STORE = PITStore(PITRecord(f"x-{k}", "underlying_close", "SYN", DAYS[k], DAYS[k], ING, DAYS[k],
                           {"close": v}) for k, v in VALUES.items())  # fmt: skip
ORIGIN = DAYS[3]
TRAIN = {DAYS[0].date(), DAYS[1].date()}


def eligible(r: PITRecord) -> bool:
    return r.kind != "underlying_close" or r.event_ts.date() in TRAIN


@dataclass
class MeanPipeline:
    mode: str  # "clean" | "leaky" | "misdeclared"
    config: Mapping[str, Any] = field(default_factory=dict)

    def run(self, store: PITStore, origin: datetime) -> PipelineOutput:
        view = store.view(origin)
        recs = view.records("underlying_close")
        use = recs if self.mode != "clean" else [r for r in recs if r.event_ts.date() in TRAIN]
        mean = float(np.mean([float(r.payload["close"]) for r in use]))
        declared = (
            use if self.mode != "misdeclared" else [r for r in recs if r.event_ts.date() in TRAIN]
        )
        return PipelineOutput(
            features={"z": np.array([0.0])},
            outputs=np.array([mean]),
            used_records=list(view.accessed),
            feature_provenance={"z": {"underlying_close"}},
            preprocessing_params={"mean": np.array([mean])},
            fit_records={"mean": [r.record_id for r in declared]},
        )

    def fit_transforms(self, store: PITStore, origin: datetime) -> dict[str, NDArray[np.float64]]:
        return self.run(store, origin).preprocessing_params


def _l6(p: MeanPipeline, **kw: Any):  # type: ignore[no-untyped-def]
    return leakage_suite(p, STORE, ORIGIN, embargo=timedelta(0), checks=["L6"], **kw).results[0]


def test_reproduction_values() -> None:
    assert MeanPipeline("clean").run(STORE, ORIGIN).outputs[0] == 1.5
    assert MeanPipeline("leaky").run(STORE, ORIGIN).outputs[0] == pytest.approx(34.333333333)


def test_old_truncation_check_would_pass_the_leak() -> None:
    """Documents the defect: the leaky fit equals a refit on data truncated at the origin."""
    p = MeanPipeline("leaky")
    a = p.run(STORE, ORIGIN).preprocessing_params["mean"]
    b = p.run(STORE.without_future(ORIGIN), ORIGIN).preprocessing_params["mean"]
    assert np.array_equal(a, b)


def test_l6_fails_a_fit_on_published_evaluation_data() -> None:
    r = _l6(MeanPipeline("leaky"), training_eligible=eligible)
    assert not r.passed
    assert "outside the training fold" in r.detail


def test_l6_fails_a_misdeclared_fit_by_refitting() -> None:
    r = _l6(MeanPipeline("misdeclared"), training_eligible=eligible)
    assert not r.passed
    assert "refit on the training fold" in r.detail


def test_l6_passes_a_training_fold_fit() -> None:
    assert _l6(MeanPipeline("clean"), training_eligible=eligible).passed


def test_l6_refuses_without_a_fold() -> None:
    r = _l6(MeanPipeline("clean"))
    assert not r.passed
    assert "training fold is required" in r.detail
