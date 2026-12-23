"""Phase 7 leakage RECHECK after the comparator fix (SYNTHETIC ONLY).

    UV_SYSTEM_CERTS=1 uv run --no-sync python -I scripts/phase7/leakage_recheck.py

The registered run (docs/phase7/data/{sv,sticky_strike}.json) reported L1/L2 FAIL for DGP `sv`
at origin 600. The diagnosis (docs/phase7/leakage-diagnosis.md) traced it to the check: forecasts
were compared with ``np.array_equal``, under which NaN != NaN. This script regenerates both
markets from the registered seed, confirms each is the market of the registered run (by its
fingerprint), and reruns ONLY the leakage checks with the corrected comparator, at the
registered origins and horizons. It writes docs/phase7/data/leakage_recheck.json and leaves the
original result files, which keep their FAIL records, untouched. Nothing else is recomputed.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts" / "phase7"))

from experiments import HORIZONS, _fingerprint  # noqa: E402

from amopt.validation import forecast_eval as fe  # noqa: E402
from amopt.validation.synthetic_market import DGPS, generate  # noqa: E402

OUT = ROOT / "docs" / "phase7" / "data"


def run(dgp: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    mk, tables = generate(dgp, n_days=1250, holdout=250, seed=7)
    original = json.loads((OUT / f"{dgp}.json").read_text())
    fp = _fingerprint(mk)
    if fp != original["fingerprint"]:
        raise SystemExit(f"{dgp}: regenerated market differs from the registered run")
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    out: dict[str, Any] = {"dgp": dgp, "fingerprint": fp, "by_horizon": {}}
    for H, step in HORIZONS.items():
        cfg = fe.EvalConfig(horizon=H, n_draws=200, origin_step=step)
        out["by_horizon"][str(H)] = {
            "original": original["by_horizon"][str(H)]["leakage"],
            "recheck": fe.leakage_checks(mk, tables, obs, cfg, [600, 900]),
        }
        print(f"[{dgp}] h={H}: {out['by_horizon'][str(H)]['recheck']}", flush=True)
    out["seconds"] = round(time.perf_counter() - t0, 1)
    return out


def main() -> None:
    with mp.get_context("fork").Pool(len(DGPS)) as pool:
        res = pool.map(run, DGPS)
    doc = {
        "note": "Leakage checks only, rerun with the NaN-aware comparator; the registered "
        "results and their FAIL records are unchanged in sv.json / sticky_strike.json.",
        "comparator": "same_forecast: np.array_equal(equal_nan=True) with equal shapes",
        "results": {r["dgp"]: r for r in res},
        "all_pass": all(v["recheck"]["all_pass"] for r in res for v in r["by_horizon"].values()),
    }
    (OUT / "leakage_recheck.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    print("ALL PASS" if doc["all_pass"] else "RECHECK FAILS", flush=True)


if __name__ == "__main__":
    main()
