# Phase 10A development-period verification report (aggregate-only)

**Finding: no advanced model met the registered promotion criteria, for either exercise
style. Frozen implied volatility stays the platform's benchmark fallback for both.** A
negative result is a valid scientific outcome. It is reported as one, and nothing was
changed to avoid it: no model, threshold, eligibility rule or registration.

This report contains only what the owner has reported (§1) and what the registered design
fixes in advance (§2–§3). **Every numerical result is marked PENDING.** Those numbers live
in the private run directories on the owner's Mac. They are produced in aggregate-only
form by `scripts/real/report_10a.py` (§5) and will be filled in from that file only. None
is estimated, recalled or invented here.

## 1. Status (reported by the owner)

| item | value |
|---|---|
| downloaded records | 80,628,011 |
| normalized quotes | 78,294,164 |
| coverage | January 2015 to August 2025 |
| development period | 2015 to 2023 (2015-01-02 to 2023-12-29) |
| research panel | 6,768,856 rows |
| observation cache | 2,264 sessions, 392 MiB; sessions 755 and 1509 recomputed and verified identical |
| REAL-10A-DEV2-H1 | **VALID** |
| REAL-10A-DEV2-H5 | **VALID** |
| promotion | **none**: frozen IV remains the benchmark fallback for European and American |
| holdout | January 2024 to August 2025, **sealed and unopened** |

**Experiment records preserved.** The original H5 run (REAL-10A-DEV-H5 on 8596ba7) was
INVALID. Its `ml_fold_audit` failed falsely with `no_targets_at_origin` in folds 20, 21 and
23 (`docs/phase10/h5-fold-audit.md`). It was **withdrawn, not deleted**: the registry keeps
its registration, result and withdrawal entries, and no performance number from it was
examined. The re-run pair DEV2 used one code version, lock, vintage, input set and
protocol, as `check_selection_runs` requires.

## 2. What was compared (registered before evaluation)

- **Benchmarks:**
  - probabilistic persistence (B1);
  - frozen IV (B2).

  Point persistence enters the point-loss analyses only.
- **Candidates (8):**
  - GARCH;
  - historical joint simulation;
  - sticky strike;
  - sticky moneyness;
  - g_lsc_boot;
  - ml_resid_ridge;
  - ml_resid_gbdt;
  - the ridge direct baseline.
- **Styles:** European (SPX/SPXW) and American (SPY), always separately.
- **Horizons:** h = 1 and h = 5.
- **Loss:** CRPS per half-spread. It is scored on matched genuine targets, weighting
  underlyings equally within a date and dates equally.
- **Test:** two-sided Diebold–Mariano with a rectangular HAC kernel at lag h − 1.
- **Holm:** over the 32-member family per horizon (candidates × benchmarks × styles).
- **Walk-forward:** a 756-session expanding window, 63-session test blocks, an embargo of
  h, and a refit every fold.
- **Validity:** leakage checks L1, L2 and L6 at two registered origins; the ML audit of
  every fold; selection evidence counters for every method.

## 3. Required analyses: what each will show, and its status

| analysis | content (fixed by the protocol) | status |
|---|---|---|
| H1 vs H5 comparative performance | matched CRPS per half-spread of every method; every DM test, with mean difference, statistic, p, Holm p, targets, dates, effective dates | PENDING (§5 output, `styles.*.horizons`) |
| American vs European | everything above per style; a result in one style says nothing about the other | PENDING |
| statistical vs economic significance | per candidate: improvement over the better benchmark against the economic threshold, max(10% of that benchmark's CRPS, 0.25 half-spreads), next to the Holm decision | PENDING (`candidates.*.by_horizon`) |
| frozen IV, persistence, GARCH | the two benchmarks and GARCH side by side, on the all-methods matched sample and in their own DM tests | PENDING |
| interval calibration | 80% coverage and PIT deciles on genuine forecasts, against [0.75, 0.85] and [0.05, 0.15] | PENDING (`per_method`) |
| availability, numerical failures, fallbacks | genuine, fallback, NUMERICAL/ERROR shares per method and style; lookahead and forecast-time counters | PENDING (`per_method`, `counters`) |
| empty forecast origins | origins with no eligible target, untestable folds, unquoted targets excluded | PENDING (`empty_origins`, `untestable_folds`, `excluded_target_not_quoted`) |
| statistical power | the MDE of every comparison against the economic threshold; at least 250 effective dates required | design: about 1,500 origin dates at h = 1 and about 300 effective dates at h = 5, so h = 5 is near the floor. Measured values PENDING |
| SPY dividend sensitivity | the same tests without the SPY rows around the three dividends lost to the declaration rule, as a separate Holm family; never used for selection | PENDING (`spy_dividend_sensitivity`) |
| genuine individual improvements | every Holm-rejected comparison where a candidate beat a benchmark, with its economic size and power, even though the candidate failed promotion | PENDING (`styles.*.horizons.*.tests`) |
| why each model failed promotion | per candidate, style and horizon: which of the registered conditions failed (Holm rejection against both benchmarks, power, economic threshold, availability, numerical reliability, intervals, stability, cost, evidence) | PENDING (`candidates.*.failed_conditions`). Only the overall outcome, no passing candidate, is known |

**Known test calibration (Phase 2V, kept in every report).** The tests run slightly
liberal:

- Holm's familywise error was 6.1% against a nominal 5%;
- the DM test's size was about 0.07 at h = 1 with overlapping targets.

A p-value near 0.05 is therefore weak evidence. This is one reason selection also needs the
economic threshold and stability.

## 3a. Corrective-audit notes that bear on Phase 10A (2026-12-27)

These are recorded before the numbers arrive, so that they cannot be shaped by them.

- **Power count (F2).** The development selection's power condition used the estimated
  effective number of dates. That estimate is not bounded by the data: a negatively
  autocorrelated loss difference can exceed the number of dates many times over. The
  holdout caps it by the non-overlapping dates.
  - A stricter power count can only turn "powered" into "underpowered", and so can only
    remove passes. No candidate passed, so **the negative finding cannot change**, and no
    re-run is needed.
  - `report_10a.py` reports both rules for every test and counts where they differ. That
    count will be stated here.
  - At h = 5 the development period has about 300 non-overlapping dates, close to the 250
    floor. A comparison with less than full availability may fall below it under the
    capped rule.
- **Losses beyond the half-spread (F3).** Phase 10A registered them (S4), but its run output
  gave only the share of medians inside the quote. `report_10a.py` computes them from the
  recorded rows, without re-running anything. They are labelled here as computed after the
  run.
- **Individual comparisons.** "No advanced model met the registered promotion criteria"
  does **not** mean that no candidate ever beat frozen IV or persistence in an individual
  test. Promotion needs every condition at both horizons. Any individual Holm-significant
  improvement will be reported here as a genuine comparison result, next to the
  conditions it failed.

## 4. Platform implications (these follow from the outcome alone)

1. The platform's forecast path is **frozen IV, labelled as a benchmark**. It is never
   called a promoted, validated or "best" model.
2. No candidate (GARCH, ML residual models, Architecture G, sticky rules) is shown as a
   real-market forecaster. They stay research methods, available on synthetic data only.
3. Every forecast display keeps three labels: the benchmark label, the uncertainty band
   with its calibration caveat, and the "development period only; holdout sealed"
   limitation. Phase 10B will not change this automatically (protocol §7).
4. The platform imports no real-market number, WRDS data or private artefact until the
   owner separately approves a specific aggregate for publication.

## 5. Command to produce the missing numbers (aggregates only)

On the owner's Mac (`docs/phase10b/mac-commands.md` §1):

```bash
cd ~/beyond-black-scholes-wrds
uv run --no-sync python scripts/real/report_10a.py \
    --h1 data/wrds/reports/local/REAL-10A-DEV2-H1/<stamp-of-the-VALID-h1-run> \
    --h5 data/wrds/reports/local/REAL-10A-DEV2-H5/<stamp-of-the-VALID-h5-run>
```

The command:

- re-checks that both runs are the registry's VALID, authorized results and belong
  together;
- re-applies the registered selection, exactly as `select_models.py` does;
- writes `data/wrds/reports/shareable/report-10a/<stamp>.json`.

That file holds tests, criteria, counts, calibration and power only, and is checked by
`assert_shareable`: no row, target date, price or identifier. Sending it is enough to
replace every PENDING above. If the command stops with `STOP`, send the printed lines.
