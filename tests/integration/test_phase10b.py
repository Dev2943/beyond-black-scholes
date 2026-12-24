"""Phase 10B: the locked final-holdout workflow, end to end on SYNTHETIC fixtures only."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from amopt.forecasting import arch_ml
from amopt.validation.governance import (
    GovernanceError,
    HoldoutAccessError,
    HoldoutGuard,
    HoldoutReuseError,
    Preregistration,
    RegistrationMismatchError,
    Registry,
    TamperError,
    dataset_fingerprint,
)
from amopt.validation.holdout_workflow import (
    FREEZE_FIELDS,
    HoldoutRetuneError,
    LockedHoldout,
    build_freeze,
)

ROOT = Path(__file__).resolve().parents[2]
SELECTED = ("frozen_iv", "ml_resid_ridge")


@pytest.fixture
def setup(tmp_path: Path) -> dict[str, Any]:
    """A synthetic dataset with a 250-day holdout, and the holdout experiment's registration
    carrying the freeze hash (built from the CURRENT code)."""
    days = np.arange(1000)
    spot = np.cumsum(np.random.default_rng(1).normal(size=1000)) + 100
    fp = dataset_fingerprint({"day": days, "spot": spot})
    base = (
        (ROOT / "configs/phase9/EXP-9-SYN-R1-H1.toml")
        .read_text()
        .replace('experiment_id = "EXP-9-SYN-R1-H1"', 'experiment_id = "EXP-10B-SYN-HOLDOUT"')
    )
    reg_path = tmp_path / "holdout.toml"
    reg_path.write_text(base)
    manifest = build_freeze(selected_models=SELECTED, registration=reg_path,
                            protocol=ROOT / "configs/real/protocol.toml", root=ROOT)  # fmt: skip
    from amopt.core.hashing import canonical_sha256

    reg_path.write_text(base + f'\n[freeze]\nfreeze_sha256 = "{canonical_sha256(manifest)}"\n')
    registry = Registry(tmp_path / "registry.jsonl")
    registry.register(Preregistration.from_toml(reg_path))
    lh = LockedHoldout(tmp_path / "holdout.lock", registry, reg_path)
    lh.freeze(manifest, dates=list(days[750:]), dataset_fingerprint=fp)
    guard = HoldoutGuard(list(days), fp, lh.lock)
    return {"lh": lh, "registry": registry, "guard": guard, "manifest": manifest,
            "reg_path": reg_path, "days": days}  # fmt: skip


def _current(setup: dict[str, Any]) -> dict[str, Any]:
    return build_freeze(selected_models=SELECTED, registration=setup["reg_path"],
                        protocol=ROOT / "configs/real/protocol.toml", root=ROOT)  # fmt: skip


def test_the_manifest_freezes_every_required_field(setup: dict[str, Any]) -> None:
    m = setup["manifest"]
    assert set(FREEZE_FIELDS) <= set(m)
    assert m["selected_models"] == sorted(SELECTED)
    assert "ml_resid_ridge" in m["hyperparameters"]["models"]
    assert "GBDT_PARAMS" in m["hyperparameters"]["ml_constants"]


def test_holdout_rows_are_inaccessible_before_opening(setup: dict[str, Any]) -> None:
    g = setup["guard"]
    dev = g.development_mask()
    assert dev.sum() == 750
    with pytest.raises(HoldoutAccessError):
        g.holdout_mask(None)


def test_opening_needs_the_owners_approval(setup: dict[str, Any]) -> None:
    with pytest.raises(GovernanceError, match="approval"):
        setup["lh"].open(actor="tester", current=_current(setup))
    kinds = [e["kind"] for e in setup["registry"].verify()]
    assert "holdout_denied" in kinds


def test_retuning_after_the_freeze_is_refused(setup: dict[str, Any], monkeypatch: Any) -> None:
    lh = setup["lh"]
    lh.approve(by="Dev Golakiya", statement="I approve opening this synthetic holdout")
    monkeypatch.setattr(arch_ml, "GBDT_PARAMS", arch_ml.GBDT_PARAMS | {"n_trees": 301})
    with pytest.raises(HoldoutRetuneError, match="hyperparameters"):
        lh.open(actor="tester", current=_current(setup))
    monkeypatch.undo()
    changed = _current(setup) | {"features": [{"name": "a_new_feature"}]}
    with pytest.raises(HoldoutRetuneError, match="features"):
        lh.open(actor="tester", current=changed)
    assert setup["lh"].lock.read()["state"] == "locked"  # still closed


def test_a_protocol_change_after_the_freeze_is_refused(setup: dict[str, Any]) -> None:
    lh, reg = setup["lh"], setup["registry"]
    lh.approve(by="Dev Golakiya", statement="I approve opening this synthetic holdout")
    p = setup["reg_path"]
    p.write_text(p.read_text().replace("alpha = 0.05", "alpha = 0.10"))
    reg.amend(Preregistration.from_toml(p), "a protocol change after the freeze (must be refused)")
    with pytest.raises((RegistrationMismatchError, HoldoutRetuneError)):
        LockedHoldout(lh.lock.path, reg, p).open(actor="tester", current=_current(setup))


def test_open_once_read_once_evaluate_once(setup: dict[str, Any]) -> None:
    lh, g = setup["lh"], setup["guard"]
    lh.approve(by="Dev Golakiya", statement="I approve opening this synthetic holdout")
    key = lh.open(actor="tester", current=_current(setup))
    mask = g.holdout_mask(key)
    assert mask.sum() == 250
    with pytest.raises(HoldoutReuseError):
        g.holdout_mask(key)  # rows are served once
    with pytest.raises(HoldoutReuseError):
        lh.open(actor="tester", current=_current(setup))  # opened once
    lh.record_result(key, {"status": "VALID", "note": "synthetic"})
    with pytest.raises(HoldoutReuseError, match="single evaluation"):
        lh.record_result(key, {"status": "VALID"})


def test_a_tampered_lock_file_is_detected(setup: dict[str, Any]) -> None:
    path = setup["lh"].lock.path
    body = json.loads(path.read_text())
    body["definition"]["dates"] = body["definition"]["dates"][:-10]
    path.write_text(json.dumps(body))
    with pytest.raises(TamperError):
        setup["lh"].lock.read()


def test_the_development_workflow_never_reads_holdout_months(tmp_path: Path) -> None:
    from datetime import date

    from amopt.data.readiness import quality_report
    from amopt.forecasting.real_data import RealProtocol

    p = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
    assert p.sealed("2024-01")
    assert p.sealed("2025-12")
    assert not p.sealed("2023-12")
    (tmp_path / "option_quotes").mkdir()
    (tmp_path / "option_quotes" / "2024-03.parquet").write_bytes(
        b"not parquet: opening it would fail"
    )
    rep = quality_report(tmp_path, holdout_start=date(2024, 1, 1))
    assert rep["months_sealed_not_opened"] == ["2024-03"]


def test_the_partial_2025_holdout_is_derived_from_the_verified_manifests(
    tmp_path: Path, owner_layout: Callable[..., None], forbid_holdout_reads: list[str]
) -> None:
    """The owner's data covers 2015-01 to 2025-08 in 132 partitions (the last four empty): the
    holdout is 2024-01 to 2025-08 (20 months). Coverage comes from the verified manifests;
    the quote files themselves are never opened (PR #13 review F1)."""
    from datetime import date

    from amopt.forecasting.real_data import RealProtocol, holdout_months, holdout_sessions

    p = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
    owner_layout(tmp_path)
    hm = holdout_months(tmp_path / "normalized", p)
    assert hm[0] == "2024-01"
    assert hm[-1] == "2025-08"
    assert len(hm) == 20
    s = holdout_sessions(tmp_path / "normalized", p)
    assert s[0] == date(2024, 1, 2)
    assert s[-1] == date(2025, 8, 29)
    assert all(d >= date(2024, 1, 1) for d in s)
    assert forbid_holdout_reads == []
