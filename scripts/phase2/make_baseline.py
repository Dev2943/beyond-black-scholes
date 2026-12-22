"""Create or regenerate the Phase 2 regression baseline (change-controlled).

    uv run --no-sync python -I scripts/phase2/make_baseline.py --reason "why"
        [--allow-accuracy-regression]

Rules (amopt.validation.regression):
- revision += 1 and a history line (date, reason, what changed) on every write;
- if an entry's error against its independent reference grows beyond ACCURACY_SLACK x the
  stored error, the script stops unless --allow-accuracy-regression is given; allowed
  regressions are listed in the history line;
- references are recomputed here (expensive) and stored, so CI only re-prices the engines.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import scipy  # noqa: E402

import amopt  # noqa: E402
from amopt.core.hashing import canonical_sha256  # noqa: E402
from amopt.validation.regression import (  # noqa: E402
    ACCURACY_SLACK,
    REL_PRICE,
    compute_entry,
    regression_cases,
    rounded_chain_hash,
    uv_lock_sha256,
)
from amopt.validation.synthetic import ScenarioSpec, generate_chain  # noqa: E402

PATH = ROOT / "benchmarks" / "baselines" / "phase2.json"
CHAIN_SPEC = {
    "seed": 2026,
    "fd_space_steps": 200,
    "fd_time_steps": 200,
    "lr_steps": [201, 401],
    "strikes_rel": [0.9, 1.0, 1.1],
    "expiries": [0.5],
}


def case_set_hash() -> str:
    return canonical_sha256(
        [
            [bc.engine, bc.level, bc.case.case_id, repr(bc.case.contract), repr(bc.case.state)]
            for bc in regression_cases()
        ]
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reason", required=True)
    ap.add_argument("--allow-accuracy-regression", action="store_true")
    a = ap.parse_args()
    old = json.loads(PATH.read_text()) if PATH.exists() else None
    entries = {}
    for bc in regression_cases():
        e = compute_entry(bc, with_reference=True)
        entries[e["id"]] = e
    regress = []
    changed = []
    if old:
        for k, e in entries.items():
            o = old["entries"].get(k)
            if o is None:
                changed.append(f"added {k}")
                continue
            if o["value"] != e["value"] or o["status"] != e["status"]:
                changed.append(k)
            oe, ne = (
                o.get("reference", {}).get("abs_error"),
                e.get("reference", {}).get("abs_error"),
            )
            if (
                oe is not None
                and ne is not None
                and ne > ACCURACY_SLACK * oe + REL_PRICE * max(1.0, abs(o["value"]))
            ):
                regress.append({"id": k, "old_error": oe, "new_error": ne})
        changed += [f"removed {k}" for k in old["entries"] if k not in entries]
    if regress and not a.allow_accuracy_regression:
        for r in regress:
            print("ACCURACY REGRESSION", r)
        raise SystemExit("refusing to write: accuracy regressed (use --allow-accuracy-regression)")
    spec = ScenarioSpec(
        **{k: tuple(v) if isinstance(v, list) else v for k, v in CHAIN_SPEC.items()}
    )  # type: ignore[arg-type]
    ch = generate_chain(spec)
    rev = (old["revision"] + 1) if old else 1
    hist = (old["history"] if old else []) + [
        {
            "revision": rev,
            "date": dt.date.today().isoformat(),
            "reason": a.reason,
            "changed_entries": len(changed),
            "accuracy_regressions_allowed": regress,
        }
    ]
    out = {
        "revision": rev,
        "history": hist,
        "label": "SYNTHETIC regression cases; not market data",
        "manifest": {
            "case_set_sha256": case_set_hash(),
            "uv_lock_sha256": uv_lock_sha256(ROOT),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "amopt": amopt.__version__,
            "tolerances": {"REL_PRICE": REL_PRICE, "ACCURACY_SLACK": ACCURACY_SLACK},
        },
        "chain": {
            "spec": CHAIN_SPEC,
            "rounded_hash": rounded_chain_hash(ch.records()),
            "exact_hash": ch.manifest["quotes_sha256"],
        },
        "entries": entries,
    }
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(
        f"wrote revision {rev}: {len(entries)} entries, {len(changed)} changed, "
        f"{len(regress)} accuracy regressions"
    )


if __name__ == "__main__":
    main()
