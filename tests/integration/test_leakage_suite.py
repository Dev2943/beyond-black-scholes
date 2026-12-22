"""L1-L9 leakage suite on the synthetic PIT dataset (Phase 2V-B).

Every deliberately injected leak must be detected by its designated control, and the clean
pipeline must pass every control at origins that exercise each rule (before and after a vendor
correction, between a split's announcement and its effective date, after it, around dividend
declarations and ex-dates)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from amopt.validation.leakage import CHECKS, leakage_suite
from amopt.validation.pit_synthetic import LEAKS, TradingPipeline, make_dataset

pytestmark = pytest.mark.integration

DATA = make_dataset(seed=3)
ORIGINS = (25, 35, 42, 45, 55, 65, 85, 100, 145, 165, 175, 195)
EMB = timedelta(days=7)


def _suite(p: TradingPipeline, i: int):  # type: ignore[no-untyped-def]
    return leakage_suite(
        p,
        DATA.store,
        DATA.origin(i),
        embargo=EMB,
        target_values=DATA.targets(i),
        seed=i,
        training_eligible=p.eligible(DATA.origin(i)),
    )


@pytest.mark.parametrize("i", ORIGINS)
def test_clean_pipeline_passes_all_nine(i: int) -> None:
    rep = _suite(TradingPipeline(DATA), i)
    assert [r.check for r in rep.results] == list(CHECKS)
    assert rep.passed, [(r.check, r.detail) for r in rep.results if not r.passed]


@pytest.mark.parametrize("leak", sorted(LEAKS))
def test_every_injected_leak_is_detected(leak: str) -> None:
    detected: set[str] = set()
    for i in ORIGINS:
        detected |= set(_suite(TradingPipeline(DATA, leak), i).failed())
    missing = set(LEAKS[leak]) - detected
    assert not missing, f"{leak}: designated controls {sorted(missing)} did not fire"


def test_each_control_is_exercised_by_some_leak() -> None:
    assert set().union(*LEAKS.values()) == set(CHECKS)


def test_forecast_dividends_pass_when_explicitly_enabled() -> None:
    cfg = dict(TradingPipeline(DATA).config) | {"allow_forecast_dividends": True}
    p = TradingPipeline(DATA, None, config=cfg)
    for i in (35, 100):
        assert _suite(p, i).passed


def test_vendor_fields_allowed_only_as_flagged_diagnostics() -> None:
    cfg = dict(TradingPipeline(DATA).config) | {"vendor_fields_diagnostic": True}
    assert _suite(TradingPipeline(DATA, None, config=cfg), 100).passed  # diagnostic, flag set
    feature = _suite(TradingPipeline(DATA, "vendor_iv_feature", config=cfg), 100)
    assert "L9" in feature.failed()  # a feature is never allowed, flag or not


def test_announced_split_is_information_not_an_adjustment() -> None:
    """Between announcement (day 60) and effective date (day 80): the clean pipeline sees the
    announcement as a feature but applies no adjustment; applying it early fails L5."""
    clean = TradingPipeline(DATA).run(DATA.store, DATA.origin(65))
    assert clean.features["split_announced"][0] == 1.0
    assert clean.applied_adjustments == []
    early = _suite(TradingPipeline(DATA, "early_split_adjustment"), 65)
    assert early.failed() == ["L5"]
    after = TradingPipeline(DATA).run(DATA.store, DATA.origin(85))
    assert after.applied_adjustments == ["ca-split-1"]


def test_revision_respected() -> None:
    """Close 40 is corrected on day 43: origin 42 must use the original, origin 45 the fix."""
    for i, want in ((42, "close-40"), (45, "close-40-rev")):
        out = TradingPipeline(DATA).run(DATA.store, DATA.origin(i))
        ids = set(out.used_records)
        assert want in ids
        assert ({"close-40", "close-40-rev"} - {want}).isdisjoint(ids)


def test_suite_is_deterministic() -> None:
    a = _suite(TradingPipeline(DATA, "full_sample_scaler"), 100)
    b = _suite(TradingPipeline(DATA, "full_sample_scaler"), 100)
    assert [replace(r) for r in a.results] == [replace(r) for r in b.results]
