"""Render a protocol-v2 experiment (Phase 7 R2, Phase 8) from its data directory to Markdown.

    uv run --no-sync python scripts/report_v2.py DATA_DIR OUT.md "TITLE"

DATA_DIR holds <dgp>.json per synthetic world, inference.json and meta.json, as written by
scripts/phase7/experiments.py --r2 or scripts/phase8/experiments.py.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

DGPS = ("sv", "sticky_strike")
STATUS = ("genuine", "fallback", "missing_input", "numerical", "abstain", "error", "not_fitted")


def f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "\u2013"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, int):
        return f"{x:,}"
    if isinstance(x, float):
        if not math.isfinite(x):
            return "\u2013"
        if x != 0 and (abs(x) < 1e-3 or abs(x) >= 1e5):
            return f"{x:.2g}"
        return f"{x:.{nd}f}"
    return str(x)


def table(head: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(f(c) for c in r) + " |" for r in rows]
    return out


def main() -> None:
    data, out, title = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    meta = json.loads((data / "meta.json").read_text())
    inf = json.loads((data / "inference.json").read_text())
    res = {d: json.loads((data / f"{d}.json").read_text()) for d in DGPS}
    horizons = sorted(next(iter(res.values()))["by_horizon"], key=int)
    regs = ", ".join(f"{k} `{v[:12]}`" for k, v in meta["registrations"].items())
    fps = ", ".join(f"{k} `{v[:12]}`" for k, v in meta["fingerprints"].items())
    L = [
        f"# {title} (SYNTHETIC)",
        "",
        "> **Synthetic markets only.** These tables show whether the methods and the evaluation "
        "discriminate between known dynamics; they say nothing about real-market forecasting "
        "performance. Protocol v2: fixed universe, per-target statuses, matched genuine targets "
        "in every test, Holm over the whole registered family.",
        "",
        f"Registrations (sha256): {regs}. Market seed {meta.get('market_seed')}; fingerprints: "
        f"{fps}. Python {meta['python']}, numpy {meta['numpy']}.",
        "",
        "## Leakage checks",
        "",
    ]
    rows = []
    for d in DGPS:
        for H in horizons:
            lk = res[d]["by_horizon"][H]["leakage"]
            for k, v in lk.items():
                if ":detail" in k:
                    for c, det in v.items():
                        rows.append(
                            [
                                d,
                                H,
                                k.split(":")[0],
                                c,
                                det["pass"],
                                ", ".join(det.get("untestable", [])) or "\u2013",
                                ", ".join(det.get("differs", [])) or "\u2013",
                            ]
                        )
    L += [*table(["DGP", "h", "origin", "check", "pass", "untestable", "differs"], rows), ""]
    for H in horizons:
        L += [
            f"## Horizon {H}" + (" (provisional)" if H == "20" else ""),
            "",
            "Primary family (CRPS per half-spread, candidate minus benchmark; negative = "
            "candidate better; matched genuine targets; Holm over the whole family):",
            "",
        ]
        rows = [
            [
                t["dgp"],
                t["candidate"],
                t["benchmark"],
                t.get("n_targets"),
                t.get("n_dates"),
                t.get("n_eff_dates"),
                t.get("mean_diff"),
                t.get("p"),
                t.get("p_holm"),
                t.get("reject_holm"),
                t.get("note", ""),
            ]
            for t in inf[H]
        ]
        L += [
            *table(
                [
                    "DGP",
                    "candidate",
                    "benchmark",
                    "targets",
                    "dates",
                    "eff. dates",
                    "mean diff",
                    "p",
                    "p (Holm)",
                    "reject",
                    "note",
                ],
                rows,
            ),
            "",
        ]
        for style in ("european", "american"):  # S7 (replications after the PR #11 review)
            fam = inf.get(f"{H}:{style}")
            if not fam:
                continue
            L += [
                f"Secondary S7, **{style}** targets only (the same comparisons; Holm within "
                "this style's family):",
                "",
                *table(
                    [
                        "DGP",
                        "candidate",
                        "benchmark",
                        "targets",
                        "eff. dates",
                        "mean diff",
                        "p",
                        "p (Holm)",
                        "reject",
                    ],
                    [
                        [
                            t["dgp"],
                            t["candidate"],
                            t["benchmark"],
                            t.get("n_targets"),
                            t.get("n_eff_dates"),
                            t.get("mean_diff"),
                            t.get("p"),
                            t.get("p_holm"),
                            t.get("reject_holm"),
                        ]
                        for t in fam
                    ],
                ),
                "",
            ]
        for d in DGPS:
            b = res[d]["by_horizon"][H]
            s = b["summary"]
            L += [
                f"### DGP `{d}`, h = {H}: {s['n_eligible']:,} eligible targets, "
                f"{s['n_common']:,} common; {b['folds']} folds",
                "",
                "Availability:",
                "",
            ]
            rows = []
            for m in s["methods"]:
                a = s["availability"][m]
                rows.append([m, a["eligible"], *(a[k] for k in STATUS), a["coverage_genuine"]])
            L += [*table(["method", "eligible", *STATUS, "coverage (genuine)"], rows), ""]
            L += [
                "Performance on each method's own genuine forecasts (point losses for every "
                "method; probabilistic ones only for distributions):",
                "",
            ]
            rows = []
            for m in s["methods"]:
                v = s["own_genuine"].get(m)
                if v:
                    rows.append(
                        [
                            m,
                            v["n"],
                            v.get("crps_hs"),
                            v["mae_hs"],
                            v["rmse_hs"],
                            v["inside_bid_ask"],
                            v.get("coverage50"),
                            v.get("coverage80"),
                            v.get("coverage95"),
                            v.get("width80_hs"),
                        ]
                    )
            L += [
                *table(
                    [
                        "method",
                        "n",
                        "CRPS/hs",
                        "MAE/hs",
                        "RMSE/hs",
                        "inside quote",
                        "cov 50",
                        "cov 80",
                        "cov 95",
                        "width 80/hs",
                    ],
                    rows,
                ),
                "",
            ]
            if s["common"]:
                rows = [
                    [m, v["n"], v.get("crps_hs"), v["mae_hs"], v["rmse_hs"]]
                    for m, v in s["common"].items()
                ]
                L += [
                    "Common sample (every method genuine):",
                    "",
                    *table(["method", "n", "CRPS/hs", "MAE/hs", "RMSE/hs"], rows),
                    "",
                ]
            if s["with_fallback"]:
                rows = [
                    [m, v["n"], v["fallback_share"], v.get("crps_hs"), v["mae_hs"]]
                    for m, v in s["with_fallback"].items()
                ]
                L += [
                    "With fallbacks included (never evidence for the model):",
                    "",
                    *table(["method", "n", "fallback share", "CRPS/hs", "MAE/hs"], rows),
                    "",
                ]
            pit = [
                [m, *v["pit_deciles"]] for m, v in s["own_genuine"].items() if "pit_deciles" in v
            ]
            L += [
                "PIT deciles (counts; uniform = calibrated):",
                "",
                *table(["method", *[f"{10 * i}-{10 * i + 10}%" for i in range(10)]], pit),
                "",
            ]
            st = s["strata_common"]
            ms = [m for m in s["methods"] if m != "persistence"]
            rows = [[k, st[k][ms[0]]["n"], *(st[k][m].get("crps_hs") for m in ms)] for k in st]
            L += [
                "CRPS/hs by stratum on the common sample:",
                "",
                *table(["stratum", "n", *ms], rows),
                "",
            ]
            fms = {
                k.split(":")[0]: v for k, v in b["numerical"].items() if k.endswith("forecast_ms")
            }
            fit = {k.split(":")[0]: v for k, v in b["cost_s"].items() if k.endswith("fit_s")}
            rows = [[m, fit.get(m), fms.get(m)] for m in s["methods"]]
            rows.append(["(shared) training panel", b["cost_s"].get("panel:fit_s"), None])
            rows.append(["(shared) American tables", None, b["numerical"].get("tables:build_ms")])
            L += [
                "Cost (fit seconds over all folds; forecast milliseconds over all origins; "
                "calibrations and per-day states are cached across horizons, so a one-off cost "
                "appears in the first horizon only):",
                "",
                *table(["method", "fit s", "forecast ms"], rows),
                "",
            ]
            for key, label in (
                ("secondary_point_tests", "Secondary: point losses (absolute error of the median)"),
                ("secondary_with_fallback_tests", "Secondary: with fallbacks"),
                ("secondary_model_uncertainty_tests", "Secondary: parameter and model uncertainty"),
                ("ablation_tests", "Secondary S2: ablations"),
                ("vs_strongest_g_tests", "Secondary S3: against the strongest G method"),
                ("point_tests", "Secondary S4: point losses (absolute error of the median)"),
            ):
                if key in b:
                    rows = [
                        [
                            t["candidate"],
                            t["benchmark"],
                            t.get("n_targets"),
                            t.get("mean_diff"),
                            t.get("p"),
                            t.get("note", ""),
                        ]
                        for t in b[key]
                    ]
                    L += [
                        f"{label}, DGP `{d}` (not in the family; unadjusted p):",
                        "",
                        *table(
                            ["candidate", "benchmark", "targets", "mean diff", "p", "note"], rows
                        ),
                        "",
                    ]
    L += ["## Early-exercise premium (synthetic counterfactuals; never targets)", ""]
    for d in DGPS:
        e = res[d].get("eep")
        if not e:
            continue
        rows = [[k, v["n"], v["median"], v["p90"]] for k, v in e["premium_in_half_spreads"].items()]
        L += [f"DGP `{d}`:", "", *table(["group", "n", "median /hs", "p90 /hs"], rows), ""]
    out.write_text("\n".join(L) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
