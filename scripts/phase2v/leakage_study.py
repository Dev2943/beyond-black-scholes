"""Phase 2V-B: L1-L9 detection matrix on the synthetic PIT dataset (SYNTHETIC).

Clean pipeline + 13 injected leaks x 2 dataset seeds x 12 origins. Ground truth per (leak,
origin): the leak is ACTIVE if it changes what the pipeline produces (features, outputs,
diagnostics, calibration window, applied adjustments) or reads a record the clean view cannot
see. Acceptance: the clean pipeline passes all nine controls everywhere, and every active leak
is detected by at least one of its designated controls.
Output: docs/phase2v/data/leakage_matrix.json and leakage_matrix.txt.
    uv run --no-sync python -I scripts/phase2v/leakage_study.py
"""

from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.validation.leakage import CHECKS, PipelineOutput, leakage_suite  # noqa: E402
from amopt.validation.pit_synthetic import LEAKS, TradingPipeline, make_dataset  # noqa: E402

ORIGINS = (25, 35, 42, 45, 55, 65, 85, 100, 145, 165, 175, 195)
EMB = timedelta(days=7)


def differs(out: PipelineOutput, clean: PipelineOutput, visible: set[str]) -> bool:
    if set(out.features) != set(clean.features) or set(out.diagnostics) != set(clean.diagnostics):
        return True
    if any(
        not np.array_equal(out.features[k], clean.features[k], equal_nan=True)
        for k in clean.features
    ):
        return True
    if not np.array_equal(out.outputs, clean.outputs, equal_nan=True):
        return True
    return bool(
        set(out.used_records) - visible
        or out.applied_adjustments != clean.applied_adjustments
        or out.calibration_window != clean.calibration_window
    )


def main() -> None:
    data = {seed: make_dataset(seed=seed) for seed in (0, 1)}
    clean = {
        (s, i): TradingPipeline(d).run(d.store, d.origin(i))
        for s, d in data.items()
        for i in ORIGINS
    }
    visible = {
        (s, i): {r.record_id for r in d.store.view(d.origin(i)).records()}
        for s, d in data.items()
        for i in ORIGINS
    }
    rows: dict[str, dict[str, object]] = {}
    missed: list[str] = []
    false_alarm: list[str] = []
    lines = [
        "| pipeline | designated | fired (any origin) | designated fired / leak active / "
        "runs | verdict |",
        "|---|---|---|---|---|",
    ]
    for leak in [None, *LEAKS]:
        need = set(LEAKS.get(leak, ())) if leak else set()
        fired: set[str] = set()
        n_hit = n_active = n_runs = 0
        for s, d in data.items():
            for i in ORIGINS:
                p = TradingPipeline(d, leak)
                f = set(
                    leakage_suite(
                        p,
                        d.store,
                        d.origin(i),
                        embargo=EMB,
                        target_values=d.targets(i),
                        seed=i,
                        training_eligible=p.eligible(d.origin(i)),
                    ).failed()
                )
                fired |= f
                n_runs += 1
                if leak is None:
                    if f:
                        false_alarm.append(f"clean@seed{s}/origin{i}: {sorted(f)}")
                    continue
                hit = bool(f & need)
                n_hit += hit
                if differs(p.run(d.store, d.origin(i)), clean[(s, i)], visible[(s, i)]):
                    n_active += 1
                    if not hit:
                        missed.append(f"{leak}@seed{s}/origin{i}")
                elif f:
                    false_alarm.append(f"{leak}@seed{s}/origin{i} (inactive): {sorted(f)}")
        ok = (not fired) if leak is None else (need <= fired)
        name = leak or "clean"
        rows[name] = {
            "designated": sorted(need),
            "fired": sorted(fired),
            "detected": n_hit,
            "active": n_active,
            "runs": n_runs,
            "ok": ok,
        }
        counts = f"{n_hit}/{n_active}/{n_runs}" if leak else f"-/-/{n_runs}"
        lines.append(
            f"| {name} | {', '.join(sorted(need)) or '-'} | "
            f"{', '.join(sorted(fired)) or 'none'} | {counts} | "
            f"{'PASS' if ok else 'FAIL'} |"
        )
    allok = all(bool(r["ok"]) for r in rows.values()) and not missed
    lines += [
        "",
        f"active leaks missed by their designated controls: {missed or 'none'}",
        f"controls firing where nothing leaked (false alarms): {false_alarm or 'none'}",
        f"verdict: {len(LEAKS)} injected leaks; clean pipeline passes {', '.join(CHECKS)} at "
        f"{len(ORIGINS) * 2} runs; every active leak detected: {'PASS' if allok else 'FAIL'}",
    ]
    out = ROOT / "docs" / "phase2v" / "data"
    out.mkdir(parents=True, exist_ok=True)
    (out / "leakage_matrix.json").write_text(
        json.dumps(
            {
                "rows": rows,
                "missed": missed,
                "false_alarms": false_alarm,
                "label": "SYNTHETIC point-in-time data",
            },
            indent=1,
        )
    )
    (out / "leakage_matrix.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
