"""Phase 10A data readiness (LOCAL ONLY): estimate reconciliation and data quality.

    uv run --no-sync python scripts/real/readiness.py estimate-check
    uv run --no-sync python scripts/real/readiness.py quality

``estimate-check``: the acquisition's estimate.json belongs to the approved specification and
totals 80,628,011 rows (the owner's records). Run it with
``optionmetrics_pull.py reconcile --mode full``, which compares the downloaded rows per part
with that estimate.

``quality``: the bounded-memory quality and coverage report of the normalized quotes.
Holdout months (2024-2025) are listed, never opened. The private report goes to
``data/wrds/reports/local/quality/``, and a counts-only summary (checked by
``assert_shareable``) to ``data/wrds/reports/shareable/quality/``.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.readiness import check_estimate, quality_report, shareable  # noqa: E402

OUT = ROOT / "data" / "wrds"
PROTOCOL = ROOT / "configs" / "real" / "protocol.toml"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("step", choices=["estimate-check", "quality"])
    a = ap.parse_args(argv)
    if a.step == "estimate-check":
        rep = check_estimate(OUT)
        print(json.dumps(rep, indent=1))
        if rep["status"] != "MATCH":
            sys.exit("STOP: the estimate does not match the owner's records")
        return
    hold = tomllib.loads(PROTOCOL.read_text())["splits"]["holdout_start"]
    rep = quality_report(OUT / "normalized", holdout_start=hold)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    loc = OUT / "reports" / "local" / "quality"
    sh = OUT / "reports" / "shareable" / "quality"
    loc.mkdir(parents=True, exist_ok=True)
    sh.mkdir(parents=True, exist_ok=True)
    (loc / f"{stamp}.json").write_text(json.dumps(rep, indent=1, default=str))
    s = shareable(rep)
    acq.assert_shareable(json.loads(json.dumps(s, default=str)))
    (sh / f"{stamp}.json").write_text(json.dumps(s, indent=1, default=str))
    print(json.dumps(s, indent=1, default=str)[:4000])


if __name__ == "__main__":
    main()
