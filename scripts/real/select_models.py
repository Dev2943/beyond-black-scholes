"""Phase 10A model-selection report (LOCAL ONLY) from two VALID governed runs.

    uv run --no-sync python scripts/real/select_models.py \
        --h1 data/wrds/reports/local/REAL-10A-DEV-H1/<stamp> \
        --h5 data/wrds/reports/local/REAL-10A-DEV-H5/<stamp>

Run it from the clone. The run directories may be relative (to the current directory) or
absolute. Before anything is selected, ``real_research.check_selection_runs`` checks that the
two runs belong together. Each must be the registry's recorded, VALID, authorized run of its
current registration, at the horizon it is given for, with its selection evidence. The two
must share code, lock, dataset vintage, inputs and registered protocol settings. Otherwise
it stops and lists every problem.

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
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.calendar import TradingCalendar  # noqa: E402
from amopt.forecasting.real_data import RealProtocol  # noqa: E402
from amopt.validation.model_selection import select  # noqa: E402
from amopt.validation.real_registration import CANDIDATES  # noqa: E402
from amopt.validation.real_research import check_selection_runs  # noqa: E402

OUT = ROOT / "data" / "wrds"
REG = ROOT / "artifacts" / "real" / "registry.jsonl"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--h1", type=Path, required=True)
    ap.add_argument("--h5", type=Path, required=True)
    a = ap.parse_args(argv)
    runs: dict[int, Any] = check_selection_runs(
        {1: a.h1, 5: a.h5}, registry=REG, out_local=OUT / "reports" / "local"
    )
    # day index t is the t-th XNYS session from the protocol's start (RealMarket.days)
    proto = RealProtocol.from_toml(ROOT / "configs" / "real" / "protocol.toml")
    sessions = list(TradingCalendar().sessions(proto.start, proto.validation_end))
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
