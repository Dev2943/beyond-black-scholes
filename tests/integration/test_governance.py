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
    HoldoutKey,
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
DATES = np.arange(500)
FP = dataset_fingerprint({"dates": DATES})
DEFINITION = {"dates": list(range(380, 500)), "dataset_fingerprint": FP}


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
    guard = HoldoutGuard(DATES, FP, lock)
    assert guard.development_mask().sum() == 380
    with pytest.raises(HoldoutAccessError):
        guard.holdout_mask(None)  # not opened, no key
    key = lock.open(p.sha256, "dev")
    assert guard.holdout_mask(key).sum() == 120
    with pytest.raises(HoldoutReuseError):
        guard.holdout_mask(key)  # repeated evaluation
    kinds = [e["kind"] for e in reg.verify()]
    assert kinds.count("holdout_denied") == 2
    assert kinds.count("holdout_served") == 1


# ------------------------------------------------------- review 2, finding 1 (regressions)
def _small(tmp_path: Path) -> tuple[Registry, Preregistration, HoldoutLock, str]:
    reg = Registry(tmp_path / "registry.jsonl")
    p = Preregistration.from_toml(EXAMPLE)
    reg.register(p)
    fp = dataset_fingerprint({"dates": np.arange(6)})
    lock = HoldoutLock(tmp_path / "lock.json", reg)
    lock.create(p.experiment_id, {"dates": [3, 4], "dataset_fingerprint": fp}, p.sha256)
    return reg, p, lock, fp


def test_reviewer_reproduction_new_guard_cannot_reserve(tmp_path: Path) -> None:
    """Lock dates [3, 4]; open once; serve via a guard; a NEW guard with the same key must be
    refused (consumption is persisted, not held in the object)."""
    _, p, lock, fp = _small(tmp_path)
    key = lock.open(p.sha256, "dev")
    assert HoldoutGuard(np.arange(6), fp, lock).holdout_mask(key).tolist() == [
        False,
        False,
        False,
        True,
        True,
        False,
    ]
    with pytest.raises(HoldoutReuseError):
        HoldoutGuard(np.arange(6), fp, lock).holdout_mask(key)


def test_consumption_survives_process_restart(tmp_path: Path) -> None:
    _, p, lock, fp = _small(tmp_path)
    key = lock.open(p.sha256, "dev")
    HoldoutGuard(np.arange(6), fp, lock).holdout_mask(key)
    # a "restart": every object rebuilt from the files on disk
    reg2 = Registry(tmp_path / "registry.jsonl")
    lock2 = HoldoutLock(tmp_path / "lock.json", reg2)
    with pytest.raises(HoldoutReuseError):
        HoldoutGuard(np.arange(6), fp, lock2).holdout_mask(key)


def test_guard_cannot_choose_its_own_holdout_dates(tmp_path: Path) -> None:
    """The reviewer's second request (dates [0, 1]) is impossible: the guard takes the dates from
    the registered definition, and the dataset must match its fingerprint."""
    _, p, lock, _ = _small(tmp_path)
    key = lock.open(p.sha256, "dev")
    other = np.array([0, 1, 2, 3, 4, 6])  # a different dataset
    with pytest.raises(HoldoutAccessError):
        HoldoutGuard(other, dataset_fingerprint({"dates": other}), lock).holdout_mask(key)
    with pytest.raises(HoldoutAccessError):
        HoldoutGuard(np.arange(6), "0" * 64, lock).holdout_mask(key)


def test_forged_key_is_refused(tmp_path: Path) -> None:
    _, p, lock, fp = _small(tmp_path)
    key = lock.open(p.sha256, "dev")
    forged = HoldoutKey(key.experiment_id, key.definition_sha256, key.opened_utc, "f" * 32)
    with pytest.raises(HoldoutAccessError):
        HoldoutGuard(np.arange(6), fp, lock).holdout_mask(forged)


def test_amendment_invalidates_the_old_lock(tmp_path: Path) -> None:
    """A lock made under the old protocol cannot be opened after an amendment, with either hash;
    and once any lock of the experiment is opened, no other lock can be opened."""
    reg, p, lock, fp = _small(tmp_path)
    new = Preregistration(dict(p.content) | {"title": p.content["title"] + " (amended)"})
    reg.amend(new, "clarified before access")
    with pytest.raises(RegistrationMismatchError, match="amended"):
        lock.open(p.sha256, "dev")  # old protocol: no longer the registered one
    with pytest.raises(RegistrationMismatchError):
        lock.open(new.sha256, "dev")  # the lock is bound to the old protocol
    lock2 = HoldoutLock(tmp_path / "lock2.json", reg)
    lock2.create(p.experiment_id, {"dates": [3, 4], "dataset_fingerprint": fp}, new.sha256)
    lock2.open(new.sha256, "dev")
    lock3 = HoldoutLock(tmp_path / "lock3.json", reg)
    lock3.create(p.experiment_id, {"dates": [5], "dataset_fingerprint": fp}, new.sha256)
    with pytest.raises(HoldoutReuseError):
        lock3.open(new.sha256, "dev")  # the experiment was already opened via lock2


def test_definition_must_name_dates_and_dataset(tmp_path: Path) -> None:
    reg = Registry(tmp_path / "r.jsonl")
    p = Preregistration.from_toml(EXAMPLE)
    reg.register(p)
    with pytest.raises(GovernanceError, match="dataset_fingerprint"):
        HoldoutLock(tmp_path / "l.json", reg).create(p.experiment_id, {"dates": [1]}, p.sha256)


def test_dataset_fingerprint_detects_any_change() -> None:
    a = {"price": np.array([1.0, 2.0]), "date": np.array([1, 2])}
    f = dataset_fingerprint(a)
    assert dataset_fingerprint({"date": a["date"], "price": a["price"]}) == f  # order-free
    assert dataset_fingerprint(a | {"price": np.array([1.0, 2.0000001])}) != f
    assert dataset_fingerprint(a | {"price": np.array([1.0, 2.0], dtype=np.float32)}) != f
