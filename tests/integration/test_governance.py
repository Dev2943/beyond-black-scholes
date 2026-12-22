"""Experiment governance and holdout protection (Phase 2V-E): registration, tamper detection,
amendment rules, the single-use holdout and its guard."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from amopt.validation.governance import (
    GovernanceError,
    HoldoutAccessError,
    HoldoutGuard,
    HoldoutLock,
    HoldoutReuseError,
    Preregistration,
    RegistrationMismatchError,
    Registry,
    TamperError,
    dataset_fingerprint,
)

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "configs" / "phase2v" / "example_registration.toml"
DEFINITION = {"dates": [380, 499], "dataset_fingerprint": "abc"}


def _setup(tmp_path: Path) -> tuple[Registry, Preregistration, HoldoutLock]:
    reg = Registry(tmp_path / "registry.jsonl")
    p = Preregistration.from_toml(EXAMPLE)
    reg.register(p)
    lock = HoldoutLock(tmp_path / "holdout.lock.json", reg)
    lock.create(p.experiment_id, DEFINITION, p.sha256)
    return reg, p, lock


def _rewrite(path: Path, fn) -> None:  # type: ignore[no-untyped-def]
    lines = path.read_text().splitlines()
    path.write_text("\n".join(fn(lines)) + "\n")


def test_template_must_be_filled_and_example_validates() -> None:
    assert Preregistration.from_toml(EXAMPLE).validate() == []
    tmpl = Preregistration.from_toml(ROOT / "configs" / "phase2v" / "preregistration_template.toml")
    assert tmpl.validate()


def test_incomplete_registrations_are_rejected(tmp_path: Path) -> None:
    c = dict(Preregistration.from_toml(EXAMPLE).content)
    bad = [
        {k: v for k, v in c.items() if k != "failure_criteria"},
        c | {"inference": dict(c["inference"]) | {"holm_family": ["H1"]}},
        c | {"inference": dict(c["inference"]) | {"hac_lag": 1}},
        c | {"splits": dict(c["splits"]) | {"embargo": 2}},
        c | {"synthetic_disclaimer": ""},
        c | {"exercise_styles": ["bermudan"]},
        c | {"inference": dict(c["inference"]) | {"bootstrap_block": 5}},  # < 3h (2V-D)
        c | {"inference": dict(c["inference"]) | {"hac_kernel": "bartlett"}},  # unjustified
    ]
    reg = Registry(tmp_path / "r.jsonl")
    for b in bad:
        with pytest.raises(GovernanceError):
            reg.register(Preregistration(b))


def test_registration_is_immutable_and_changes_are_detected(tmp_path: Path) -> None:
    reg, p, _ = _setup(tmp_path)
    reg.check_unchanged(p)
    edited = Preregistration(dict(p.content) | {"title": "changed after the fact"})
    with pytest.raises(RegistrationMismatchError):
        reg.check_unchanged(edited)
    with pytest.raises(GovernanceError, match="already registered"):
        reg.register(p)


@pytest.mark.parametrize("attack", ["edit", "delete", "reorder"])
def test_registry_tampering_is_detected(tmp_path: Path, attack: str) -> None:
    reg, p, _ = _setup(tmp_path)
    reg.log("note", p.experiment_id, {"x": 1})

    def edit(lines: list[str]) -> list[str]:
        e = json.loads(lines[0])
        e["data"]["content"]["title"] = "quietly changed"
        return [json.dumps(e), *lines[1:]]

    fn = {"edit": edit, "delete": lambda ls: ls[1:], "reorder": lambda ls: [ls[1], ls[0], *ls[2:]]}
    _rewrite(reg.path, fn[attack])
    with pytest.raises(TamperError):
        reg.verify()


def test_amendment_allowed_before_holdout_only(tmp_path: Path) -> None:
    reg, p, lock = _setup(tmp_path)
    new = Preregistration(dict(p.content) | {"title": p.content["title"] + " (amended)"})
    with pytest.raises(GovernanceError, match="reason"):
        reg.amend(new, " ")
    reg.amend(new, "clarified the title before any holdout access")
    assert reg.current_sha256(p.experiment_id) == new.sha256
    # the lock was created against the old protocol: opening with it fails, with the new succeeds
    with pytest.raises(RegistrationMismatchError):
        lock.open(new.sha256, "dev")
    lock2 = HoldoutLock(tmp_path / "lock2.json", reg)
    lock2.create(p.experiment_id, DEFINITION | {"note": "v2"}, new.sha256)
    lock2.open(new.sha256, "dev")
    with pytest.raises(GovernanceError, match="frozen"):
        reg.amend(new, "too late")


def test_holdout_opens_once_and_reuse_is_logged(tmp_path: Path) -> None:
    reg, p, lock = _setup(tmp_path)
    key = lock.open(p.sha256, "dev")
    assert key.definition_sha256 == lock.read()["definition_sha256"]
    with pytest.raises(HoldoutReuseError):
        lock.open(p.sha256, "dev")
    kinds = [e["kind"] for e in reg.verify()]
    assert kinds == ["register", "holdout_lock", "holdout_open", "holdout_denied"]
    events = [e["event"] for e in lock.read()["events"]]
    assert events == ["opened", "denied_reopen"]


def test_wrong_protocol_is_refused(tmp_path: Path) -> None:
    _, _, lock = _setup(tmp_path)
    with pytest.raises(RegistrationMismatchError):
        lock.open("0" * 64, "dev")


@pytest.mark.parametrize("attack", ["definition", "state_reset", "seal"])
def test_lock_tampering_is_detected(tmp_path: Path, attack: str) -> None:
    _reg, p, lock = _setup(tmp_path)
    if attack == "state_reset":
        lock.open(p.sha256, "dev")
    body = json.loads(lock.path.read_text())
    if attack == "definition":  # widen the holdout, re-seal consistently
        body["definition"]["dates"] = [300, 499]
        body["seal_sha256"] = HoldoutLock._seal(body)
    elif attack == "state_reset":  # pretend it was never opened, re-seal consistently
        body["state"], body["events"] = "locked", []
        body["seal_sha256"] = HoldoutLock._seal(body)
    else:
        body["created_utc"] = "1999-01-01"
    lock.path.write_text(json.dumps(body))
    with pytest.raises(TamperError):
        lock.read()


def test_guard_serves_holdout_only_with_the_key_and_once(tmp_path: Path) -> None:
    reg, p, lock = _setup(tmp_path)
    dates = np.arange(500)
    guard = HoldoutGuard(dates, list(range(380, 500)), lock)
    assert guard.development_mask().sum() == 380
    with pytest.raises(HoldoutAccessError):
        guard.holdout_mask(None)  # not opened, no key
    key = lock.open(p.sha256, "dev")
    assert guard.holdout_mask(key).sum() == 120
    with pytest.raises(HoldoutReuseError):
        guard.holdout_mask(key)  # repeated evaluation
    assert [e["kind"] for e in reg.verify()].count("holdout_denied") == 2


def test_dataset_fingerprint_detects_any_change() -> None:
    a = {"price": np.array([1.0, 2.0]), "date": np.array([1, 2])}
    f = dataset_fingerprint(a)
    assert dataset_fingerprint({"date": a["date"], "price": a["price"]}) == f  # order-free
    assert dataset_fingerprint(a | {"price": np.array([1.0, 2.0000001])}) != f
    assert dataset_fingerprint(a | {"price": np.array([1.0, 2.0], dtype=np.float32)}) != f
