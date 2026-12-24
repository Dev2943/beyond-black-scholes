# ruff: noqa: E501  (registration text is written verbatim, one statement per line)
"""Write configs/phase9/EXP-9-SYN-H{1,5,20}.toml (run once, before registration).

python scripts/phase9/make_configs.py .
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
#: ``--replication R1``: EXP-9-SYN-R1-H*.toml (seed 31, PR #12 audit): the same design plus
#: a [runtime] section (structured comparisons; code, lock, seed and vintage binding)
REPL = sys.argv[sys.argv.index("--replication") + 1] if "--replication" in sys.argv else ""
SEED = 31 if REPL == "R1" else 29
DGPS = ("sv", "sticky_strike")
CANDIDATES = ("ml_direct_ridge", "ml_direct_quad", "ml_direct_gbdt", "ml_resid_ridge",
              "ml_resid_gbdt", "ml_state_ridge", "ml_ens")  # fmt: skip
BENCH = (("persistence_dist", "B2"), ("frozen_iv", "B1"), ("garch", "B7"))


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def config(H: int) -> str:
    step = 5 if H == 20 else 1
    L = [
        "# Phase 9: machine-learning and hybrid forecasts against the strongest simple benchmarks.",
        *(
            [
                "# Replication R1 after the PR #12 audit: same design, hypotheses, thresholds and",
                "# benchmarks as EXP-9-SYN-H* (preserved unchanged); needed because the ML audit now runs",
                "# on every evaluated fold with runtime access evidence. Forecasts are unchanged",
                "# (docs/phase9/review-pr12.md).",
            ]
            if REPL
            else []
        ),
        f"# SYNTHETIC markets only (seed {SEED}). Registered BEFORE any seed-{SEED} market or result existed.",
        "# Protocol v2 (docs/phase7/review-pr10.md); specification docs/phase9/specification.md.",
        "# Run: scripts/phase9/experiments.py",
        f'experiment_id = "EXP-9-SYN{"-" + REPL if REPL else ""}-H{H}"',
        f'title = "Machine-learning and hybrid option-price forecasts (direct, residual on frozen IV, '
        f"state then repricing, ensemble) against probabilistic persistence, frozen IV and GARCH for "
        f'European and American options at {H} trading days, two synthetic P-worlds"',
        'evaluation_track = "future_forecast"',
        'price_provenance = "synthetic"',
        'exercise_styles = ["european", "american"]',
        'synthetic_disclaimer = "Synthetic data-generating processes with known dynamics. Results '
        "show whether the methods and the evaluation discriminate; they say nothing about real-market "
        'forecasting performance, and no real-market superiority is claimed."',
        "success_criteria = [",
        '  "VALIDITY: the universe is fixed before any method runs; every method has a status for '
        "every eligible target; the L1, L2 and L6 leakage checks pass for EVERY configured method, "
        "and the ML audit (L3, L4, L5, L7, L8, L9) passes for every ML method, at every checked "
        'origin (untestable is a failure); no origin or target lies in the sealed holdout",',
        '  "each primary hypothesis is reported with its two-sided Diebold-Mariano p-value, matched '
        "sample size, dates, effective dates and Holm-adjusted p-value whatever the outcome; an "
        'untestable member stays in the family with p = 1",',
        "]",
        "failure_criteria = [",
        '  "INVALID: any leakage check or ML audit fails or is untestable, or any target enters the '
        'holdout (the results are then withdrawn, not reinterpreted)",',
        '  "a method that cannot be fitted on a fold is reported as not fitted there, never replaced '
        'by a tuned variant",',
        "]",
        "",
    ]
    family = []
    comps: list[tuple[str, str, str, str]] = []
    k = 0
    for d in DGPS:
        for c in CANDIDATES:
            for b, bid in BENCH:
                k += 1
                hid = f"P{k:02d}-{d}"
                family.append(hid)
                comps.append((hid, c, b, d))
                L += [
                    "[[hypotheses]]",
                    f"id = {q(hid)}",
                    'kind = "primary"',
                    f"statement = {q(f'DGP {d}, h = {H}: {c} and {b} have equal expected CRPS per half-spread on the targets where BOTH forecasts are genuine (two-sided)')}",
                    'metric = "M1"',
                    f"benchmark = {q(bid)}",
                    'test = "diebold_mariano"',
                    'direction = "two-sided"',
                    "",
                ]
    secondary = {
        "S1": "the primary comparisons repeated separately on European and on American targets (matched genuine targets, two-sided DM, Holm within each style's family)",
        "S2": "ablations by DM on CRPS (matched genuine targets): ml_direct_gbdt_noscale vs ml_direct_gbdt (value of the scale model); ml_direct_gbdt_c vs ml_direct_gbdt (the registered non-negativity and put-bound projection); ml_direct_quad vs ml_direct_ridge and ml_direct_gbdt vs ml_direct_ridge (nonlinearity); ml_ens vs ml_direct_ridge and vs ml_direct_gbdt (pooling); ml_resid_gbdt vs ml_resid_ridge",
        "S3": "each primary candidate against g_lsc_boot, the strongest Phase 8 architecture-G method (lowest own-genuine CRPS per half-spread among the G methods with full coverage in EXP-8-SYN)",
        "S4": "point accuracy of every candidate against point persistence by DM on the absolute error of the median per half-spread",
        "S5": "calibration: PIT deciles, 50/80/95% coverage and 80% width with sample sizes, on own genuine forecasts and on the common sample",
        "S6": "availability per method and status; numerical failures; for direct price methods the share of draws outside the model-free bounds (below zero; a put above its known upper bound), never clipped except in the registered constrained variant",
        "S7": "cost: fit seconds per fold and forecast milliseconds per origin per method",
        "S8": "interpretability: the ten largest standardized ridge coefficients or GBDT split counts, ensemble weights and selected penalties per fold (last fold reported)",
        "S9": "the registered promotion rule: an ML method is promoted on synthetic data only if it beats persistence_dist, frozen_iv AND garch (Holm-rejected, negative mean difference) at h = 1 AND h = 5 in BOTH worlds; its genuine coverage is at least 95% of frozen_iv's; its 80% interval coverage lies in [0.75, 0.85] in both worlds; numerical and error statuses are at most 1% of eligible targets; and its forecast time per origin is at most 20 times frozen_iv's. Promotion on synthetic data is necessary, never sufficient, for any real-data claim",
    }
    if REPL:  # PR #12 audit E: the bounds are partial, not model-free
        secondary["S6"] = secondary["S6"].replace(
            "the model-free bounds (below zero; a put above its known upper bound)",
            "the PARTIAL bounds known at the origin (below zero; a put above its upper bound "
            "under the frozen origin curve; the scenario-dependent bounds are not imposed)",
        )
    for sid, st in secondary.items():
        L += ["[[hypotheses]]", f"id = {q(sid)}", 'kind = "secondary"', f"statement = {q(st)}",
              'metric = "M2"' if sid not in ("S1", "S2", "S3") else 'metric = "M1"',
              'benchmark = "B1"',
              'test = "diebold_mariano"' if sid in ("S1", "S2", "S3", "S4") else 'test = "descriptive"',
              'direction = "two-sided"' if sid in ("S1", "S2", "S3", "S4") else 'direction = "less"',
              ""]  # fmt: skip
    L += [
        "[[benchmarks]]",
        'id = "B1"',
        'description = "frozen implied volatility with time decay (protocol v2: own implied volatility, every training window of returns)"',
        "",
        "[[benchmarks]]",
        'id = "B2"',
        'description = "probabilistic persistence: today\'s mid plus training h-day mid changes in half-spreads by style, moneyness and maturity bucket (protocol v2)"',
        "",
        "[[benchmarks]]",
        'id = "B7"',
        'description = "garch, the strongest validated Phase 7/8 method: lowest mean own-genuine CRPS per half-spread in EXP-8-SYN (seed 17) at h = 1 and 5 over both worlds among methods with genuine coverage >= 95% of frozen_iv (10.016; next sticky_strike 10.287; strongest G method g_lsc_boot 10.381), fixed before any Phase 9 market existed"',
        "",
        "[[metrics]]",
        'id = "M1"',
        'loss = "crps"',
        'normalisation = "half_spread"',
        'aggregation = "date_level_mean"',
        "",
        "[[metrics]]",
        'id = "M2"',
        'loss = "absolute_error"',
        'normalisation = "half_spread"',
        'aggregation = "mean"',
        "",
        "[splits]",
        'scheme = "expanding walk-forward"',
        f"horizon = {H}",
        "initial_window = 250",
        "test_size = 21",
        f"embargo = {H}",
        "holdout = 250",
        f"origin_step = {step}",
        "",
        "[inference]",
        "alpha = 0.05",
        "holm_family = [" + ", ".join(q(x) for x in family) + "]",
        f"hac_lag = {H - 1}",  # >= h - 1 (governance; as Phase 8)
        'hac_kernel = "rectangular"',
        f"bootstrap_block = {max(3 * H, 5)}",  # >= max(3h, 5) (Phase 2V-D)
        "bootstrap_reps = 0",
        "bootstrap_seed = 0",
        "power_target = 0.0",
        "economic_threshold = 0.0",
        'economic_threshold_status = "provisional: no economic threshold is used on synthetic data (statistical tests only, Holm-adjusted)"',
        "",
        "[holdout]",
        'definition = "the last 250 trading days of each synthetic market: generated, sealed, never an origin or a target; not opened in Phase 9"',
        "",
        "[data]",
        f'dataset = "synthetic-9-markets-seed-{SEED}"',
        'fingerprint = "computed by scripts/phase9/experiments.py and written to docs/phase9/data/meta.json"',
        'vintage = "known (generated)"',
        "",
        "[seeds]",
        *(
            ["root = 20261225", "markets = 29", "draws = 200"]
            if not REPL
            else [f"markets = {SEED}", "draws_rng = 20261223"]
        ),
        "",
    ]
    if REPL:
        sys.path.insert(0, str(ROOT / "src"))
        from amopt.validation.runtime_spec import code_sha256, lock_sha256

        methods = ["persistence", "persistence_dist", "frozen_iv", "garch", "g_lsc_boot",
                   "ml_direct_ridge", "ml_direct_quad", "ml_direct_gbdt", "ml_direct_gbdt_c",
                   "ml_direct_gbdt_noscale", "ml_resid_ridge", "ml_resid_gbdt", "ml_state_ridge",
                   "ml_ens"]  # fmt: skip
        L += ["[runtime]", f'code_sha256 = "{code_sha256(ROOT)}"', f'lock_sha256 = "{lock_sha256(ROOT)}"',
              f'dataset_vintage = "generated: seed {SEED}"', "methods = [" + ", ".join(q(m) for m in methods) + "]",
              f"horizons = [{H}]", 'styles = ["all", "european", "american"]', "n_draws = 200",
              'benchmark_methods = { B1 = "frozen_iv", B2 = "persistence_dist", B7 = "garch" }', ""]  # fmt: skip
        for hid, c, b, d in comps:
            L += ["[[runtime.comparisons]]", f"hypothesis = {q(hid)}", f"candidate = {q(c)}",
                  f"benchmark = {q(b)}", f"world = {q(d)}", 'style = "all"', ""]  # fmt: skip
    return "\n".join(L)


out = ROOT / "configs" / "phase9"
out.mkdir(parents=True, exist_ok=True)
for H in (1, 5, 20):
    name = f"EXP-9-SYN{'-' + REPL if REPL else ''}-H{H}.toml"
    (out / name).write_text(config(H))
    print("wrote", out / name)
