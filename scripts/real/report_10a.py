"""Phase 10A development-period verification report: AGGREGATES ONLY (LOCAL ONLY to run; the
output is shareable). It reads the two VALID REAL-10A-DEV2 runs, re-applies the registered
selection (exactly as select_models.py does) and writes every aggregate the verification
report needs, per exercise style and horizon:

- comparative performance: matched CRPS per half-spread of every method (date-level
  weighting), and every registered DM test (mean difference, p, Holm p, effective dates);
- statistical versus economic significance: the improvement over the better benchmark
  against the economic threshold, the MDE against the threshold (power);
- benchmarks: frozen IV, probabilistic persistence and GARCH side by side;
- calibration: 80% coverage and PIT deciles on genuine forecasts;
- availability, fallbacks, numerical failures, lookahead counters and fit failures (counts);
- empty forecast origins, excluded unquoted targets, folds and origins;
- the SPY dividend sensitivity family (aggregate tests only);
- every candidate's pass/fail per selection condition, and the platform consequence;
- power under BOTH rules per test: the development rule (estimated effective dates) and the
  holdout rule (capped by the non-overlapping dates, corrective audit F2), and how many differ;
- S3/S4 from the recorded rows: absolute error of the median and losses beyond one
  half-spread (registered in 10A; its run output gave only the inside-the-quote share).

    uv run --no-sync python scripts/real/report_10a.py \\
        --h1 data/wrds/reports/local/REAL-10A-DEV2-H1/<stamp> \\
        --h5 data/wrds/reports/local/REAL-10A-DEV2-H5/<stamp>

Output: data/wrds/reports/shareable/report-10a/<stamp>.json, checked by assert_shareable (no
row, date of a target, price or identifier). Send that file; nothing else.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.calendar import TradingCalendar  # noqa: E402
from amopt.forecasting.methods import GENUINE  # noqa: E402
from amopt.forecasting.real_data import RealProtocol  # noqa: E402
from amopt.validation import holdout_10b as hb  # noqa: E402
from amopt.validation import model_selection as ms  # noqa: E402
from amopt.validation.real_registration import CANDIDATES  # noqa: E402
from amopt.validation.real_research import check_selection_runs  # noqa: E402

OUT = ROOT / "data" / "wrds"
REG = ROOT / "artifacts" / "real" / "registry.jsonl"
STYLES = ("european", "american")
TEST_KEYS = (
    "hypothesis",
    "candidate",
    "benchmark",
    "style",
    "n_targets",
    "n_dates",
    "n_eff_dates",
    "mean_diff",
    "stat",
    "p",
    "p_holm",
    "reject_holm",
    "untestable",
)


def _f(x: Any) -> Any:
    """Round floats; NaN and infinity become None (JSON)."""
    if isinstance(x, float):
        return round(x, 6) if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _f(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_f(v) for v in x]
    return x


def horizon_report(
    run: dict[str, Any], style: str, methods: list[str], cr: ms.Criteria
) -> dict[str, Any]:
    rows = run["rows"]
    stats = {m: ms.style_stats(rows, m, style) for m in methods}
    _, loss, n = ms.matched_date_losses(rows, [m for m in methods if m != "persistence"], style)
    matched = {m: float(np.mean(v)) if v.size else math.nan for m, v in loss.items()}
    fam = len(run["tests"])
    H = int(run.get("horizon") or 1)
    tests = []
    for t in run["tests"]:
        if t.get("style") != style:
            continue
        # the development rule (estimated effective dates) beside the holdout rule (capped by
        # the non-overlapping dates; corrective audit F2), on the same test
        pw = hb.power_of(
            t,
            H=H,
            origin_step=int(t.get("origin_step") or 1),
            family_size=fam,
            benchmark_mean=hb._matched_benchmark_mean(rows, t["candidate"], t["benchmark"], style),
        )
        ne = t.get("n_eff_dates")
        dev_rule = bool(
            isinstance(ne, int | float)
            and ne >= cr.min_eff_dates
            and pw["mde"] <= pw["economic_threshold"]
        )
        tests.append(
            {
                **{k: t.get(k) for k in TEST_KEYS},
                **pw,
                "powered_development_rule": dev_rule,
                "power_rules_differ": dev_rule != pw["powered"],
            }
        )
    num = run.get("numerical") or {}
    counters = {k: v for k, v in num.items() if k.endswith((":lookahead", ":forecast_ms"))}
    fold = run.get("fold_audit") or {}
    return {
        "matched_targets_all_methods": n,
        "matched_crps_hs_all_methods": matched,
        "per_method": {
            m: {
                k: stats[m][k]
                for k in (
                    "eligible",
                    "genuine",
                    "fallback",
                    "fallback_share",
                    "bad_status_share",
                    "own_crps_hs",
                    "coverage80",
                    "coverage80_n",
                    "pit_deciles",
                )
            }
            for m in methods
        },
        "tests": tests,
        "family_size": fam,
        "power_rules_differ": sum(t["power_rules_differ"] for t in tests),
        # S3/S4 from the recorded rows (Phase 10A registered them; its run output gave only
        # the inside-the-quote share): absolute error of the median, and losses beyond one
        # half-spread, own genuine forecasts; computed here, after the run, not re-run
        "point_and_cost": {
            m: {
                "mae_hs": float(np.mean([r[m]["ae"] for r in own])),
                "inside_bid_ask": float(np.mean([r[m]["inside"] for r in own])),
                **hb._beyond([r[m] for r in own]),
            }
            for m in methods
            if (
                own := [
                    r
                    for r in rows
                    if r["style"] == style and r["status"].get(m) == GENUINE and m in r
                ]
            )
        },
        "counters": counters,
        "folds": run.get("folds"),
        "empty_origins": fold.get("empty_origins"),
        "untestable_folds": len(fold.get("untestable_folds") or []),
        "excluded_target_not_quoted": run.get("excluded_target_not_quoted"),
        "fit_failures": len(run.get("fit_failures") or {}),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--h1", type=Path, required=True)
    ap.add_argument("--h5", type=Path, required=True)
    a = ap.parse_args(argv)
    runs = check_selection_runs(
        {1: a.h1, 5: a.h5}, registry=REG, out_local=OUT / "reports" / "local"
    )
    proto = RealProtocol.from_toml(ROOT / "configs" / "real" / "protocol.toml")
    sessions = list(TradingCalendar().sessions(proto.start, proto.validation_end))
    cr = ms.Criteria()
    rep = ms.select(runs, candidates=CANDIDATES, year_of=lambda t: sessions[t].year)
    methods = list(runs[1]["methods"])
    out: dict[str, Any] = {
        "experiments": {f"h{H}": runs[H]["experiment_id"] for H in runs},
        "status": {f"h{H}": runs[H]["status"] for H in runs},
        "checks_ran": {f"h{H}": runs[H].get("checks_ran") for H in runs},
        "checks_passed": {f"h{H}": runs[H].get("checks_passed") for H in runs},
        "criteria": {k: v for k, v in cr.__dict__.items() if k != "complexity"},
        "styles": {},
    }
    for style in STYLES:
        sel = rep["styles"][style]
        cands = {}
        for c, cv in sel["candidates"].items():
            per = {}
            for h, hv in cv["conditions"].items():
                per[h] = {
                    **{k: x for k, x in hv.items() if isinstance(x, bool)},
                    **{
                        k: hv.get(k)
                        for k in (
                            "better_benchmark",
                            "economic_threshold",
                            "improvement_over_best_benchmark",
                            "mde_vs_persistence_dist",
                            "mde_vs_frozen_iv",
                            "matched_targets",
                            "matched_dates",
                            "stability_share",
                            "stability_years",
                        )
                    },
                    "missing_evidence": len(hv.get("missing_evidence") or []),
                }
            failed = sorted({k for hv in per.values() for k, x in hv.items() if x is False})
            cands[c] = {"pass": cv["pass"], "failed_conditions": failed, "by_horizon": per}
        out["styles"][style] = {
            "platform_forecast": sel["platform_forecast"],
            "finding": sel["finding"],
            "passing": sel["passing"],
            "candidates": cands,
            "horizons": {f"h{H}": horizon_report(runs[H], style, methods, cr) for H in runs},
        }
    sens = {f"h{H}": runs[H].get("sensitivity") for H in runs}
    out["spy_dividend_sensitivity"] = {
        h: None
        if s is None
        else {
            **{k: s.get(k) for k in ("excluded_origin_sessions", "excluded_rows", "rows_kept")},
            "tests": [{k: t.get(k) for k in TEST_KEYS} for t in s.get("tests", [])],
        }
        for h, s in sens.items()
    }
    out = _f(out)
    acq.assert_shareable(json.loads(json.dumps(out, default=str)))
    d = OUT / "reports" / "shareable" / "report-10a"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    p.write_text(json.dumps(out, indent=1))
    print(f"aggregate report (shareable): {p.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
