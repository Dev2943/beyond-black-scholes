"""Phase 10A data readiness (LOCAL ONLY): estimate reconciliation and data quality.

    uv run --no-sync python scripts/real/readiness.py estimate-check
    uv run --no-sync python scripts/real/readiness.py quality
    uv run --no-sync python scripts/real/readiness.py coverage

``estimate-check``: the acquisition's estimate.json belongs to the approved specification and
totals 80,628,011 rows (the owner's records). Run it with
``optionmetrics_pull.py reconcile --mode full``, which compares the downloaded rows per part
with that estimate.

``quality``: the bounded-memory quality and coverage report of the normalized quotes.
Holdout months (2024-2025) are listed, never opened. The private report goes to
``data/wrds/reports/local/quality/``, and a counts-only summary (checked by
``assert_shareable``) to ``data/wrds/reports/shareable/quality/``.

``coverage``: the months that genuinely contain quotes, from the verified acquisition and
normalization manifests only (no quote file is opened; empty partitions are not coverage).
It stops unless the two manifests agree on every month. The counts-only record goes to
``data/wrds/reports/shareable/coverage/``.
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
from amopt.data.readiness import (  # noqa: E402
    CoverageError,
    check_estimate,
    quality_report,
    shareable,
    verified_coverage,
)

OUT = ROOT / "data" / "wrds"
PROTOCOL = ROOT / "configs" / "real" / "protocol.toml"


def _reconcile(rep: dict[str, object], hold: object) -> dict[str, object]:
    """The quality report's sessions without quotes against the coverage manifests: every
    one should be an early-close session (excluded by the approved rule)."""
    try:
        cov = verified_coverage(OUT)
    except CoverageError as e:
        return {"coverage": f"unavailable: {str(e)[:80]}"}
    before = f"{hold}"[:7]
    early = len(rep["sessions_without_quotes_early_close"])  # type: ignore[arg-type]
    other = len(rep["sessions_without_quotes_unexplained"])  # type: ignore[arg-type]
    return {
        "development_sessions_without_quotes": early + other,
        "early_close_by_quality_report": early,
        "early_close_by_coverage_manifests": cov.sessions_excluded_by_rule(before=before),
        "unexplained": other,
        "agrees": other == 0 and early == cov.sessions_excluded_by_rule(before=before),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("step", choices=["estimate-check", "quality", "coverage"])
    a = ap.parse_args(argv)
    if a.step == "estimate-check":
        rep = check_estimate(OUT)
        print(json.dumps(rep, indent=1))
        if rep["status"] != "MATCH":
            sys.exit("STOP: the estimate does not match the owner's records")
        return
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    if a.step == "coverage":
        try:
            cov = verified_coverage(OUT)
        except CoverageError as e:
            sys.exit(f"STOP: {e}")
        rec = cov.record() | {"fingerprint": cov.fingerprint()}
        acq.assert_shareable(rec)
        sh = OUT / "reports" / "shareable" / "coverage"
        sh.mkdir(parents=True, exist_ok=True)
        (sh / f"{stamp}.json").write_text(json.dumps(rec, indent=1))
        print(json.dumps(rec, indent=1))
        print(f"coverage: {cov.first_month} to {cov.last_month} ({len(cov.covered)} months "
              f"with quotes; empty: {', '.join(cov.empty) or 'none'})")  # fmt: skip
        print(f"sessions: {rec['xnys_sessions']} XNYS sessions, {rec['downloaded_dates']} "
              f"downloaded dates; {rec['early_close_sessions_excluded_by_rule']} early-close "
              "sessions have no quotes by the approved rule; short months: "
              f"{', '.join(cov.short_months()) or 'none'} (counts cannot prove every session "
              "has quotes: `quality` checks that on the development months)")  # fmt: skip
        return
    hold = tomllib.loads(PROTOCOL.read_text())["splits"]["holdout_start"]
    rep = quality_report(OUT / "normalized", holdout_start=hold)
    loc = OUT / "reports" / "local" / "quality"
    sh = OUT / "reports" / "shareable" / "quality"
    loc.mkdir(parents=True, exist_ok=True)
    sh.mkdir(parents=True, exist_ok=True)
    (loc / f"{stamp}.json").write_text(json.dumps(rep, indent=1, default=str))
    s = shareable(rep)
    s["reconciliation"] = _reconcile(rep, hold)
    acq.assert_shareable(json.loads(json.dumps(s, default=str)))
    (sh / f"{stamp}.json").write_text(json.dumps(s, indent=1, default=str))
    print(json.dumps(s, indent=1, default=str)[:4000])
    r = s["reconciliation"]
    if "unexplained" in r:
        print(f"sessions without quotes: {r['development_sessions_without_quotes']} = "
              f"{r['early_close_by_quality_report']} early-close (excluded by the approved rule) + "
              f"{r['unexplained']} unexplained; coverage manifests: "
              f"{r['early_close_by_coverage_manifests']} early-close")  # fmt: skip
        if not r["agrees"]:
            sys.exit("STOP: sessions without quotes are not all explained: send me the shareable "
                     "quality report")  # fmt: skip


if __name__ == "__main__":
    main()
