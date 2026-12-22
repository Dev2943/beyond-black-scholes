"""Validate the downloaded OptionMetrics sample (no WRDS connection needed).

    uv run --no-sync python scripts/wrds/optionmetrics_pull.py validate --zero-unit percent

This file is kept for references from earlier documents; the validation itself lives in
``amopt.data.adapters.optionmetrics_acquire.validate_sample`` (tested offline). It writes
data/wrds/reports/local/sample_diagnostics.json (row-level, keep private) and
data/wrds/reports/shareable/sample_summary.{json,md} (aggregate counts only, scanned for
identifiers before it is written), and exits 1 unless every required check passes.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.argv = [sys.argv[0], "validate", *sys.argv[1:]]
    runpy.run_path(str(Path(__file__).with_name("optionmetrics_pull.py")), run_name="__main__")
