"""Phase 2V-B: L1-L9 detection matrix on the synthetic PIT dataset (SYNTHETIC).
Clean pipeline + 13 injected leaks x 2 dataset seeds x 12 origins.
Output: docs/phase2v/data/leakage_matrix.json and leakage_matrix.txt.
    uv run --no-sync python -I scripts/phase2v/leakage_study.py
"""

from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.validation.leakage import CHECKS, leakage_suite  # noqa: E402
from amopt.validation.pit_synthetic import LEAKS, TradingPipeline, make_dataset  # noqa: E402

ORIGINS = (25, 35, 42, 45, 55, 65, 85, 100, 145, 165, 175, 195)


def main() -> None:
    rows, lines = {}, []
    lines.append(
        "| pipeline | designated | fired (any origin, any seed) | origins with a firing "
        "designated check | verdict |"
    )
    lines.append("|---|---|---|---|---|")
    for leak in [None, *LEAKS]:
        fired: set[str] = set()
        hit_origins = 0
        total = 0
        for seed in (0, 1):
            d = make_dataset(seed=seed)
            for i in ORIGINS:
                rep = leakage_suite(
                    TradingPipeline(d, leak),
                    d.store,
                    d.origin(i),
                    embargo=timedelta(days=7),
                    target_values=d.targets(i),
                    seed=i,
                )
                f = set(rep.failed())
                fired |= f
                total += 1
                hit_origins += bool(f & set(LEAKS.get(leak, ())))
        need = set(LEAKS.get(leak, ()))
        ok = (not fired) if leak is None else need <= fired
        name = leak or "clean"
        rows[name] = {
            "designated": sorted(need),
            "fired": sorted(fired),
            "origins_detected": hit_origins,
            "runs": total,
            "ok": ok,
        }
        lines.append(
            f"| {name} | {', '.join(sorted(need)) or '-'} | {', '.join(sorted(fired)) or 'none'} "
            f"| {hit_origins if leak else '-'}/{total} | {'PASS' if ok else 'FAIL'} |"
        )
    allok = all(r["ok"] for r in rows.values())
    lines.append(
        f"\nall {len(LEAKS)} injected leaks detected by their designated controls and the "
        f"clean pipeline passes all of {', '.join(CHECKS)} at {len(ORIGINS) * 2} runs: "
        f"{'PASS' if allok else 'FAIL'}"
    )
    out = ROOT / "docs" / "phase2v" / "data"
    out.mkdir(parents=True, exist_ok=True)
    (out / "leakage_matrix.json").write_text(json.dumps(rows, indent=1))
    (out / "leakage_matrix.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
