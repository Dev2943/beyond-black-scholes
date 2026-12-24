"""Phase 10A model-selection report (LOCAL ONLY) from two VALID governed runs.

    uv run --no-sync python scripts/real/select.py \
        --h1 data/wrds/reports/local/REAL-10A-DEV-H1/<stamp> \
        --h5 data/wrds/reports/local/REAL-10A-DEV-H5/<stamp>

Applies docs/phase10/acceptance-protocol.md (``amopt.validation.model_selection.select``)
separately for European and American contracts. The full report (every condition, value
and MDE) goes to ``data/wrds/reports/local/selection/``. A shareable summary (per style:
the selected method or the benchmark, and each candidate's pass/fail per condition,
without row-level data) goes to ``data/wrds/reports/shareable/selection/``.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.calendar import TradingCalendar  # noqa: E402
from amopt.validation.model_selection import select  # noqa: E402
from amopt.validation.real_registration import CANDIDATES  # noqa: E402

OUT = ROOT / "data" / "wrds"


def _load(run_dir: Path) -> dict[str, Any]:
    r: dict[str, Any] = json.loads((run_dir / "results.json").read_text())
    if r.get("status") != "VALID":
        sys.exit(f"STOP: {run_dir} is not a VALID run ({r.get('status')})")
    return r


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--h1", type=Path, required=True)
    ap.add_argument("--h5", type=Path, required=True)
    ap.add_argument("--start", type=date.fromisoformat, default=date(2015, 1, 2))
    a = ap.parse_args(argv)
    runs = {1: _load(a.h1), 5: _load(a.h5)}
    sessions = list(TradingCalendar().sessions(a.start, date(2023, 12, 29)))
    rep = select(runs, candidates=CANDIDATES, year_of=lambda t: sessions[t].year)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for sub in ("local", "shareable"):
        (OUT / "reports" / sub / "selection").mkdir(parents=True, exist_ok=True)
    (OUT / "reports" / "local" / "selection" / f"{stamp}.json").write_text(
        json.dumps(rep, indent=1, default=str)
    )
    share = {
        st: {"platform_forecast": v["platform_forecast"], "finding": v["finding"],
             "candidates": {c: {"pass": cv["pass"],
                                **{h: {k: x for k, x in hv.items() if isinstance(x, bool)}
                                   for h, hv in cv["conditions"].items()}}
                            for c, cv in v["candidates"].items()}}
        for st, v in rep["styles"].items()
    }  # fmt: skip
    acq.assert_shareable(json.loads(json.dumps(share, default=str)))
    (OUT / "reports" / "shareable" / "selection" / f"{stamp}.json").write_text(
        json.dumps(share, indent=1)
    )
    print(json.dumps(share, indent=1))


if __name__ == "__main__":
    main()
