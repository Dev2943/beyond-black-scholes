"""Phase 2V-A/E demonstration: the folds implied by the example registration, adversarial split
configurations, and the registration -> lock -> open -> reuse/tamper sequence (SYNTHETIC).
Output: docs/phase2v/data/splits_governance_demo.txt.
    uv run --no-sync python -I scripts/phase2v/splits_governance_demo.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.validation.governance import (  # noqa: E402
    GovernanceError,
    HoldoutGuard,
    HoldoutLock,
    Preregistration,
    Registry,
    TamperError,
    dataset_fingerprint,
)
from amopt.validation.splits import (  # noqa: E402
    SplitConfig,
    holdout_partition,
    nested_walk_forward,
    walk_forward,
)

N = 750  # ~3 years of trading dates


def main() -> None:
    L: list[str] = []
    p = Preregistration.from_toml(ROOT / "configs" / "phase2v" / "example_registration.toml")
    sp = p.content["splits"]
    cfg = SplitConfig(
        horizon=sp["horizon"],
        initial_window=sp["initial_window"],
        test_size=sp["test_size"],
        embargo=sp["embargo"],
        holdout=sp["holdout"],
    )
    folds = walk_forward(N, cfg)
    dev, hold = holdout_partition(N, cfg)
    L.append(
        f"example registration, N = {N}: {len(folds)} folds; development origins "
        f"{dev.start}..{dev.stop - 1}; holdout origins {hold.start}..{hold.stop - 1}"
    )
    for f in (folds[0], folds[1], folds[-1]):
        L.append(
            f"  fold {f.index}: train {f.train[0]}..{f.train[-1]} ({len(f.train)}), "
            f"purged {len(f.purged)}, embargoed {len(f.embargoed)}, test "
            f"{f.test[0]}..{f.test[-1]}"
        )
    nonover = (N - cfg.holdout) // cfg.horizon
    L.append(f"  non-overlapping {cfg.horizon}-day windows in development: about {nonover}")
    nested = nested_walk_forward(
        N, cfg, SplitConfig(horizon=5, initial_window=120, test_size=20, embargo=5)
    )
    L.append(
        f"  nested: outer fold 0 has {len(nested[0][1])} inner folds, last outer fold "
        f"{len(nested[-1][1])}"
    )
    L.append("adversarial split configurations:")
    for kw in (
        {"horizon": 20, "initial_window": 100, "test_size": 20, "embargo": 5},
        {"horizon": 5, "initial_window": 100, "test_size": 20, "scheme": "rolling"},
    ):
        try:
            SplitConfig(**kw)  # type: ignore[arg-type]
            L.append(f"  {kw}: accepted (UNEXPECTED)")
        except ValueError as e:
            L.append(f"  {kw}: refused - {e}")
    L.append("governance sequence (temporary registry):")
    with tempfile.TemporaryDirectory() as tmp:
        reg = Registry(Path(tmp) / "registry.jsonl")
        content = dict(p.content)
        dates = np.arange(N)
        content["data"] = dict(content["data"]) | {
            "fingerprint": dataset_fingerprint({"dates": dates})
        }
        pr = Preregistration(content)
        reg.register(pr)
        L.append(f"  registered {pr.experiment_id} sha256 {pr.sha256[:16]}")
        lock = HoldoutLock(Path(tmp) / "holdout.lock.json", reg)
        lock.create(
            pr.experiment_id,
            {
                "dates": list(range(dev.stop, N)),
                "dataset_fingerprint": content["data"]["fingerprint"],
            },
            pr.sha256,
        )
        guard = HoldoutGuard(dates, content["data"]["fingerprint"], lock)
        for label, fn in (
            ("holdout rows before opening", lambda: guard.holdout_mask(None)),
            ("open with a different protocol", lambda: lock.open("f" * 64, "analyst")),
        ):
            try:
                fn()
                L.append(f"  {label}: allowed (UNEXPECTED)")
            except GovernanceError as e:
                L.append(f"  {label}: refused - {type(e).__name__}")
        key = lock.open(pr.sha256, "analyst")
        L.append(f"  open with the registered protocol: OK at {key.opened_utc[:19]}")
        L.append(f"  holdout rows served once: {int(guard.holdout_mask(key).sum())}")
        for label, fn in (
            ("second evaluation", lambda: guard.holdout_mask(key)),
            (
                "second evaluation from a NEW guard object",
                lambda: HoldoutGuard(dates, content["data"]["fingerprint"], lock).holdout_mask(key),
            ),
            ("second opening", lambda: lock.open(pr.sha256, "analyst")),
        ):
            try:
                fn()
                L.append(f"  {label}: allowed (UNEXPECTED)")
            except GovernanceError as e:
                L.append(f"  {label}: refused - {type(e).__name__}")
        body = json.loads(lock.path.read_text())
        body["state"], body["events"] = "locked", []
        body["seal_sha256"] = HoldoutLock._seal(body)
        lock.path.write_text(json.dumps(body))
        try:
            lock.read()
            L.append("  re-sealed 'never opened' lock: accepted (UNEXPECTED)")
        except TamperError as e:
            L.append(f"  re-sealed 'never opened' lock: detected - {e}")
        L.append("  registry events: " + ", ".join(e["kind"] for e in reg.verify()))
    out = ROOT / "docs" / "phase2v" / "data"
    out.mkdir(parents=True, exist_ok=True)
    (out / "splits_governance_demo.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
