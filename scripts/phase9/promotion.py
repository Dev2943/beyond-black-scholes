"""Apply the registered promotion rule S9 (configs/phase9/EXP-9-SYN-H*.toml) to the results.

    uv run --no-sync python scripts/phase9/promotion.py [DATA_DIR]

DATA_DIR defaults to docs/phase9/data; the R1 replication uses docs/phase9/data/r1.

A candidate is promoted on synthetic data only if ALL hold:
1. it beats persistence_dist, frozen_iv AND garch (Holm-rejected, negative mean CRPS
   difference) at h = 1 AND h = 5 in BOTH worlds (primary family);
2. its genuine coverage is at least 95% of frozen_iv's (each world and horizon);
3. its 80% interval coverage on own genuine forecasts lies in [0.75, 0.85] (both worlds,
   h = 1 and 5);
4. numerical and error statuses are at most 1% of eligible targets;
5. its forecast time per origin is at most 20 times frozen_iv's.

Writes docs/phase9/data/promotion.json: every condition per candidate, pass or fail.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "phase9"))
DATA = ROOT / "docs" / "phase9" / "data"
DGPS = ("sv", "sticky_strike")
BENCH = ("persistence_dist", "frozen_iv", "garch")
CANDIDATES = ("ml_direct_ridge", "ml_direct_quad", "ml_direct_gbdt", "ml_resid_ridge",
              "ml_resid_gbdt", "ml_state_ridge", "ml_ens")  # fmt: skip


def main(data: Path = DATA) -> None:
    inf = json.loads((data / "inference.json").read_text())
    res = {d: json.loads((data / f"{d}.json").read_text()) for d in DGPS}
    out: dict[str, Any] = {}
    for c in CANDIDATES:
        cond: dict[str, Any] = {"beats": {}, "coverage_vs_frozen": {}, "cov80": {},
                                "bad_status_share": {}, "time_vs_frozen": {}}  # fmt: skip
        for H in ("1", "5"):
            for d in DGPS:
                for b in BENCH:
                    t = next(x for x in inf[H] if x["dgp"] == d and x["candidate"] == c
                             and x["benchmark"] == b)  # fmt: skip
                    md = t.get("mean_diff")
                    cond["beats"][f"{d}|h{H}|{b}"] = bool(
                        t.get("reject_holm") and md is not None and md < 0
                    )
                bh = res[d]["by_horizon"][H]
                av = bh["summary"]["availability"]
                og = bh["summary"]["own_genuine"].get(c, {})
                cond["coverage_vs_frozen"][f"{d}|h{H}"] = av[c]["genuine"] / max(
                    av["frozen_iv"]["genuine"], 1
                )
                cond["cov80"][f"{d}|h{H}"] = og.get("coverage80")
                cond["bad_status_share"][f"{d}|h{H}"] = (av[c]["numerical"] + av[c]["error"]) / max(
                    av[c]["eligible"], 1
                )
                ms = bh["numerical"]
                cond["time_vs_frozen"][f"{d}|h{H}"] = ms.get(f"{c}:forecast_ms", 0) / max(
                    ms.get("frozen_iv:forecast_ms", 1), 1
                )
        ok = {
            "beats_all_benchmarks": all(cond["beats"].values()),
            "coverage_vs_frozen": all(v >= 0.95 for v in cond["coverage_vs_frozen"].values()),
            "cov80_in_range": all(
                v is not None and 0.75 <= v <= 0.85 for v in cond["cov80"].values()
            ),
            "bad_status_share": all(v <= 0.01 for v in cond["bad_status_share"].values()),
            "time_vs_frozen": all(v <= 20.0 for v in cond["time_vs_frozen"].values()),
        }
        out[c] = {"conditions": ok, "promoted": all(ok.values()), "detail": cond}
    (data / "promotion.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    for c, v in out.items():
        n = sum(v["detail"]["beats"].values())
        print(f"{c:18s} promoted={v['promoted']}  beats {n}/12  {v['conditions']}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DATA)
