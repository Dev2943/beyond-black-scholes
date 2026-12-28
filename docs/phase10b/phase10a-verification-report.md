# Phase 10A development-period verification report (aggregate-only)

**Finding: no advanced candidate satisfied the complete registered promotion criteria, for
either exercise style. Frozen implied volatility stays the platform's benchmark fallback
for both.**

This negative finding is reported as such. Nothing was changed to avoid it, and nothing
was retuned after it: no model, threshold, eligibility rule or registration. Some
candidates did beat frozen IV in individual, statistically significant comparisons at
h = 1 (§3.4). Those wins are reported, but they are not a promotion: promotion needs every
registered condition at both horizons, and no candidate met them.

**Evidence.** Every number below comes from the owner's aggregate file
`data/wrds/reports/shareable/report-10a/20261227T210107Z.json`, produced locally by
`scripts/real/report_10a.py`. The file passes `assert_shareable`. Percentages, ratios and
counts were computed from it here by script, and every claim in the owner's summary was
recomputed independently (§9). Nothing is estimated, recalled or invented.

The file was made by the version of `report_10a.py` from before the corrective audit. It
therefore lacks two additions in the merged version:
- the point and transaction-cost losses (S3/S4);
- the side-by-side power rules.

The power comparison is recomputed here from the file's own date counts (§3.8). S3/S4 are
listed as not yet reported (§8).

**What these numbers are not.** CRPS per half-spread is a scoring rule for a forecast
distribution of option prices, expressed in units of the quoted half-spread. A lower CRPS
means a sharper, better-placed forecast distribution. A CRPS reduction is **not** a trading
return, **not** a percentage pricing accuracy, and **not** a guarantee of future
performance. These are historical, development-period results; the holdout is sealed.

## 1. Status

| item | value |
|---|---|
| downloaded records | 80,628,011 |
| normalized quotes | 78,294,164 |
| coverage | January 2015 to August 2025 |
| development period | 2015 to 2023 (2015-01-02 to 2023-12-29) |
| research panel | 6,768,856 rows |
| observation cache | 2,264 sessions, 392 MiB; sessions 755 and 1509 recomputed and verified identical |
| REAL-10A-DEV2-H1 | **VALID**: every mandatory check ran and passed (leakage at every registered origin, ML origin and fold audits, complete inference family, selection evidence, verified observations, sensitivity as registered) |
| REAL-10A-DEV2-H5 | **VALID**: the same checks ran and passed |
| evaluation observations (eligible targets, both styles) | **80,062** at h = 1 (40,036 European + 40,026 American); **32,137** at h = 5 (15,161 + 16,976) |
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

## 3. Results

### 3.1 Evaluation sample

- **Eligible and matched targets.** European: 40,036 eligible at h = 1 and 15,161 at h = 5.
  Every method has a genuine forecast for every one of them, so the matched sample equals
  the eligible sample. American: 40,026 eligible at h = 1 and 16,976 at h = 5. The h = 5
  sample matches in full. **At American h = 1, three targets are not genuine for three
  methods**, so the all-methods matched sample is **40,023**:
  - frozen IV, ml_resid_ridge and ml_resid_gbdt each have 40,023 genuine forecasts of
    40,026, with no fallback and no numerical or error status. Their status is
    `missing_input`. The report rounds shares to six decimals, so a numerical or error
    share of 3/40,026 would show as 7.5e-05, not 0.0.
  - In the code, frozen IV marks a target `missing_input` when the contract's own implied
    volatility at the origin is not identifiable (`methods._base_iv`). The two residual ML
    models scale that same origin implied volatility, so they need it too
    (`arch_ml`: `ok = isfinite(iv0) & (iv0 > 0)`).
  - The all-methods matched count is 40,023 = 40,026 − 3, so the three methods miss
    **the same three targets**.
  - Each comparison is matched pairwise. Tests that involve frozen IV or a residual ML model
    use 40,023 targets. The other American h = 1 tests use 40,026. Missing input is not a
    fallback and not a numerical failure, so these three count against neither the
    availability nor the reliability criterion beyond their 0.0075%.
- **Empty origins** (origins with no eligible target): 12 at h = 1 and 248 at h = 5, over 24
  folds. No fold was untestable.
- **Unquoted targets:** 668 at h = 1 and 956 at h = 5 were excluded because the target
  contract had no quote at t + h.
- **Fit failures:** 0. **Lookahead counters:** 0 for every method at both horizons.
- The folds, empty origins, unquoted targets and counters are run-level figures, covering
  both styles together. The report repeats the same values under each style.

### 3.2 The two benchmarks

On the all-methods matched targets, frozen IV has a lower mean CRPS than probabilistic
persistence in every style and horizon:

| style | h | persistence | frozen IV | reduction relative to persistence |
|---|---|---|---|---|
| European | 1 | 43.17 | 38.68 | **10.41%** |
| European | 5 | 148.01 | 80.77 | **45.43%** |
| American | 1 | 76.52 | 70.78 | **7.50%** |
| American | 5 | 165.24 | 103.21 | **37.54%** |

These are **descriptive**. Phase 10A registered candidate-versus-benchmark tests only. It
did not register a frozen-IV-versus-persistence test, so no p-value is attached here. That
comparison is exactly the pre-registered primary hypothesis (HB1) of the sealed Phase 10B
holdout. The reductions are in CRPS units, not in price accuracy or returns.

### 3.3 Candidates against frozen IV: matched CRPS

**T1. Matched CRPS per half-spread (all-methods matched targets; lower is better)**

| method | European h = 1 | European h = 5 | American h = 1 | American h = 5 |
|---|---|---|---|---|
| persistence_dist | 43.17 (+11.63%) | 148.01 (+83.25%) | 76.52 (+8.10%) | 165.24 (+60.10%) |
| frozen_iv | 38.68 | 80.77 | 70.78 | 103.21 |
| garch | 41.79 (+8.05%) | 86.49 (+7.08%) | 85.52 (+20.82%) | 112.78 (+9.27%) |
| historical_joint | 42.10 (+8.84%) | 88.89 (+10.05%) | 85.69 (+21.06%) | 114.81 (+11.23%) |
| sticky_strike | 41.92 (+8.39%) | 82.48 (+2.11%) | 85.58 (+20.91%) | 107.11 (+3.78%) |
| sticky_moneyness | 42.47 (+9.81%) | 85.22 (+5.50%) | 86.61 (+22.37%) | 109.53 (+6.12%) |
| g_lsc_boot | 38.36 (-0.82%) | 85.70 (+6.10%) | 71.09 (+0.43%) | 115.38 (+11.79%) |
| ml_resid_ridge | 37.96 (-1.85%) | 89.30 (+10.56%) | 69.52 (-1.79%) | 114.19 (+10.64%) |
| ml_resid_gbdt | 37.93 (-1.94%) | 90.50 (+12.04%) | 69.44 (-1.89%) | 112.73 (+9.23%) |
| ml_direct_ridge | 38.97 (+0.76%) | 111.06 (+37.50%) | 70.87 (+0.13%) | 145.80 (+41.26%) |
| matched targets | 40,036 | 15,161 | 40,023 | 16,976 |

Percentages are relative to frozen IV on the same matched targets (negative = lower CRPS than frozen IV).

- **Lowest h = 1 CRPS:** ml_resid_gbdt has the lowest matched h = 1 CRPS in both styles. It
  is 1.94% below frozen IV for European (37.93 against 38.68) and 1.89% for American
  (69.44 against 70.78). ml_resid_ridge is close behind (−1.85% and −1.79%). g_lsc_boot is
  below frozen IV for European only (−0.82%).
- **h = 5:** all eight advanced candidates have a higher CRPS than frozen IV in both
  styles, from +2.11% (sticky_strike, European) to +41.26% (ml_direct_ridge, American).
  All 16 of those differences are Holm-significant (§3.4).

### 3.4 Individual significant improvements are not promotion

**T2. Every registered comparison against frozen IV (Diebold–Mariano, Holm over 32 per horizon)**

| candidate | style | h | mean CRPS difference (half-spreads) | Holm p | decision | improvement needed (economic threshold) |
|---|---|---|---|---|---|---|
| garch | european | 1 | +3.112 | < 1e-6 | worse (significant) | 3.868 |
| historical_joint | european | 1 | +3.420 | < 1e-6 | worse (significant) | 3.868 |
| sticky_strike | european | 1 | +3.246 | < 1e-6 | worse (significant) | 3.868 |
| sticky_moneyness | european | 1 | +3.794 | < 1e-6 | worse (significant) | 3.868 |
| g_lsc_boot | european | 1 | -0.317 | 0.033 | better (significant) | 3.868 |
| ml_resid_ridge | european | 1 | -0.715 | 7e-06 | better (significant) | 3.868 |
| ml_resid_gbdt | european | 1 | -0.752 | 4e-06 | better (significant) | 3.868 |
| ml_direct_ridge | european | 1 | +0.294 | 0.8 | not significant | 3.868 |
| garch | european | 5 | +5.720 | < 1e-6 | worse (significant) | 8.077 |
| historical_joint | european | 5 | +8.116 | < 1e-6 | worse (significant) | 8.077 |
| sticky_strike | european | 5 | +1.703 | 2e-06 | worse (significant) | 8.077 |
| sticky_moneyness | european | 5 | +4.443 | < 1e-6 | worse (significant) | 8.077 |
| g_lsc_boot | european | 5 | +4.930 | < 1e-6 | worse (significant) | 8.077 |
| ml_resid_ridge | european | 5 | +8.527 | < 1e-6 | worse (significant) | 8.077 |
| ml_resid_gbdt | european | 5 | +9.724 | < 1e-6 | worse (significant) | 8.077 |
| ml_direct_ridge | european | 5 | +30.289 | < 1e-6 | worse (significant) | 8.077 |
| garch | american | 1 | +14.736 | < 1e-6 | worse (significant) | 7.078 |
| historical_joint | american | 1 | +14.905 | < 1e-6 | worse (significant) | 7.078 |
| sticky_strike | american | 1 | +14.800 | < 1e-6 | worse (significant) | 7.078 |
| sticky_moneyness | american | 1 | +15.831 | < 1e-6 | worse (significant) | 7.078 |
| g_lsc_boot | american | 1 | +0.306 | 0.48 | not significant | 7.078 |
| ml_resid_ridge | american | 1 | -1.264 | 9.4e-05 | better (significant) | 7.078 |
| ml_resid_gbdt | american | 1 | -1.340 | 3e-06 | better (significant) | 7.078 |
| ml_direct_ridge | american | 1 | +0.093 | 0.87 | not significant | 7.078 |
| garch | american | 5 | +9.564 | < 1e-6 | worse (significant) | 10.321 |
| historical_joint | american | 5 | +11.593 | < 1e-6 | worse (significant) | 10.321 |
| sticky_strike | american | 5 | +3.901 | < 1e-6 | worse (significant) | 10.321 |
| sticky_moneyness | american | 5 | +6.318 | < 1e-6 | worse (significant) | 10.321 |
| g_lsc_boot | american | 5 | +12.167 | < 1e-6 | worse (significant) | 10.321 |
| ml_resid_ridge | american | 5 | +10.980 | < 1e-6 | worse (significant) | 10.321 |
| ml_resid_gbdt | american | 5 | +9.523 | < 1e-6 | worse (significant) | 10.321 |
| ml_direct_ridge | american | 5 | +42.585 | < 1e-6 | worse (significant) | 10.321 |

Holm p shown as "< 1e-6" is 0 at the report's six-decimal rounding.

**Five comparisons are statistically significant improvements over frozen IV, all at
h = 1:**

| candidate | style | improvement | Holm p |
|---|---|---|---|
| g_lsc_boot | European | 0.317 half-spreads (0.82%) | 0.033 |
| ml_resid_ridge | European | 0.715 (1.85%) | 7e-06 |
| ml_resid_gbdt | European | 0.752 (1.94%) | 4e-06 |
| ml_resid_ridge | American | 1.264 (1.79%) | 9.4e-05 |
| ml_resid_gbdt | American | 1.340 (1.89%) | 3e-06 |

These are genuine results of the registered tests, and they stay on the record. They do
**not** establish overall superiority, for three reasons:

1. **The same models are significantly worse than frozen IV at h = 5.** Each of them is
   worse in both styles, by 4.93 to 12.17 half-spreads.
2. **Every improvement is a small fraction of the registered economic threshold.** The
   threshold is 10% of frozen IV's CRPS: 3.87 half-spreads for European h = 1 and 7.08 for
   American h = 1. The largest improvement, 1.94%, is under a fifth of it.
3. **Every candidate also fails calibration** in those comparisons (§3.7).

**Against probabilistic persistence:**

| style | h | candidates significantly better | not significant | significantly worse |
|---|---|---|---|---|
| European | 1 | 6 | historical_joint, sticky_moneyness | 0 |
| European | 5 | 8 | 0 | 0 |
| American | 1 | 4 | 0 | 4: garch, historical_joint, sticky_strike, sticky_moneyness, each by 9.0 to 10.1 half-spreads |
| American | 5 | 8 | 0 | 0 |

Beating persistence is necessary but not sufficient, because promotion needs both
benchmarks beaten.

### 3.5 Why each candidate failed promotion

**T3. Promotion conditions by candidate (✓ met, ✗ failed), per style and horizon**

| candidate | style, h | beats P | beats F | powered P | powered F | economic | avail. | reliab. | calib. | stability | cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| garch | EU, 1 | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| garch | EU, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| garch | AM, 1 | ✗ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| garch | AM, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| historical_joint | EU, 1 | ✗ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| historical_joint | EU, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| historical_joint | AM, 1 | ✗ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| historical_joint | AM, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| sticky_strike | EU, 1 | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| sticky_strike | EU, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| sticky_strike | AM, 1 | ✗ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| sticky_strike | AM, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| sticky_moneyness | EU, 1 | ✗ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| sticky_moneyness | EU, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| sticky_moneyness | AM, 1 | ✗ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| sticky_moneyness | AM, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| g_lsc_boot | EU, 1 | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ |
| g_lsc_boot | EU, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| g_lsc_boot | AM, 1 | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | ✗ | ✓ |
| g_lsc_boot | AM, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| ml_resid_ridge | EU, 1 | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ |
| ml_resid_ridge | EU, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| ml_resid_ridge | AM, 1 | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ |
| ml_resid_ridge | AM, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| ml_resid_gbdt | EU, 1 | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ |
| ml_resid_gbdt | EU, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| ml_resid_gbdt | AM, 1 | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ |
| ml_resid_gbdt | AM, 5 | ✓ | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ |
| ml_direct_ridge | EU, 1 | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ |
| ml_direct_ridge | EU, 5 | ✓ | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ | ✗ | ✓ |
| ml_direct_ridge | AM, 1 | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ |
| ml_direct_ridge | AM, 5 | ✓ | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ | ✗ | ✓ |

P = probabilistic persistence, F = frozen IV. "beats" = Holm-rejected with lower CRPS. No row has every condition met.

- **All 32 candidate × style × horizon combinations fail the economic criterion.** The
  improvement over the better benchmark (frozen IV in every case) never reaches the
  threshold. The five positive improvements are those in §3.4, at 0.82–1.94% against the
  10% required. Every other improvement is negative.
- **garch, historical_joint, sticky_strike, sticky_moneyness:** significantly worse than
  frozen IV at both horizons in both styles. At American h = 1 they are also significantly
  worse than persistence. Calibration fails everywhere.
- **g_lsc_boot:**
  - European h = 1: significantly better than frozen IV (−0.82%), but not economically
    and not calibrated (coverage 0.745).
  - American h = 1: not significantly different (+0.43%). Calibration is met there
    (coverage 0.772) but stability is not (3 of 6 years).
  - h = 5: significantly worse than frozen IV in both styles.
- **ml_resid_ridge, ml_resid_gbdt:** the strongest h = 1 candidates. Both are
  significantly better than frozen IV in both styles and stable (4–5 of 6 years). They
  fail the economic criterion (under 2% against 10%) and calibration (coverage
  0.733–0.738). At h = 5 they are significantly worse than frozen IV, by 9.2–12.0%.
- **ml_direct_ridge:**
  - h = 1: not significantly different from frozen IV (+0.76% and +0.13%).
  - h = 5: much worse (+37.5% and +41.3%), although calibrated there.
  - Underpowered against frozen IV at h = 5 (MDE 14.4 and 18.5 half-spreads against
    thresholds of 8.1 and 10.3).
- **Met everywhere:** availability, numerical reliability and cost. Every candidate has a
  genuine forecast for at least 95% of frozen IV's targets, no numerical or error share,
  and forecasting time within 20 times frozen IV's.

### 3.6 Statistical against economic significance

At h = 1 the comparisons are **well powered**. The MDE against frozen IV is 0.46–1.40
half-spreads (European) and 0.87–3.45 (American), well below the economic thresholds of
3.87 and 7.08 (§3.8). So the h = 1 failures of the economic criterion do not come from too
little data. The detectable differences are small, and the real ones are small too. A
1.9% CRPS reduction can be detected reliably and is real at this sample size. It is still
below the 10% that the protocol registered as economically meaningful.

### 3.7 Calibration, and the benchmark's own limitation

**T4. 80% interval coverage (registered range 0.75–0.85) and PIT deciles outside [0.05, 0.15]**

| method | European h = 1 | European h = 5 | American h = 1 | American h = 5 |
|---|---|---|---|---|
| persistence_dist | 0.498; deciles 1,4,5,6,7,10 | 0.420; deciles 1,4,5,6,7,10 | 0.588; deciles 1,6,10 | 0.568; deciles 1,5,6,7,10 |
| frozen_iv | 0.719 | 0.738; deciles 10 | 0.717 | 0.715; deciles 10 |
| garch | 0.689; deciles 1 | 0.745 | 0.661; deciles 1 | 0.719; deciles 1 |
| historical_joint | 0.701; deciles 1,2 | 0.698; deciles 10 | 0.707; deciles 1 | 0.690; deciles 10 |
| sticky_strike | 0.671; deciles 1,2 | 0.726; deciles 10 | 0.640; deciles 1 | 0.702; deciles 10 |
| sticky_moneyness | 0.647; deciles 1 | 0.666; deciles 1,10 | 0.617; deciles 1 | 0.626; deciles 1,10 |
| g_lsc_boot | 0.745 | 0.737; deciles 10 | 0.772 | 0.723; deciles 10 |
| ml_resid_ridge | 0.734 | 0.726; deciles 10 | 0.738 | 0.711; deciles 10 |
| ml_resid_gbdt | 0.735 | 0.720; deciles 10 | 0.737 | 0.717; deciles 10 |
| ml_direct_ridge | 0.741 | 0.777 | 0.745 | 0.782 |

**Frozen IV's 80% intervals are under-dispersed, and frozen IV itself fails the registered
calibration range.** Its 80% coverage is:

| style | h = 1 | h = 5 |
|---|---|---|
| European | **71.9%** | **73.8%** |
| American | **71.7%** | **71.5%** |

So the range is **71.5–73.8%**, below the registered minimum of 75%. At h = 5 its top PIT
decile is also too heavy (0.167 European, 0.181 American, against a maximum of 0.15). More
outcomes fall above its upper quantiles than it predicts.

This is disclosed as a limitation of the deployed configuration. Frozen IV is the platform's
benchmark fallback because no candidate met the promotion criteria. It was never selected
for calibration, and calibration is a promotion condition for candidates, not a property of
the benchmark. The platform must show these coverage figures beside every frozen-IV band
(`docs/research-integration-design.md` §4) and must not present its bands as calibrated.

Only three candidate combinations meet the calibration criterion:
- ml_direct_ridge, European h = 5 (coverage 0.777);
- ml_direct_ridge, American h = 5 (0.782);
- g_lsc_boot, American h = 1 (0.772).

Each of them fails other conditions. Probabilistic persistence is the least calibrated
method: coverage 0.42–0.59.

### 3.8 Power, especially at h = 5

**T5. Power at each horizon: effective and non-overlapping dates, minimum detectable effects**

| style, h | dates | non-overlapping dates | estimated effective dates (range over 16 tests) | MDE vs persistence | MDE vs frozen IV | economic threshold |
|---|---|---|---|---|---|---|
| european, 1 | 1,483 | 1,483 | 1483–1483 | 1.26–1.72 | 0.46–1.40 | 3.87 |
| european, 5 | 1,108 | 221 | 222–784 | 16.85–21.00 | 1.39–14.44 | 8.08 |
| american, 1 | 1,483 | 1,483 | 1483–1483 | 1.90–4.07 | 0.87–3.45 | 7.08 |
| american, 5 | 1,245 | 249 | 232–697 | 15.48–18.11 | 2.47–18.48 | 10.32 |

- **h = 1:** with lag 0 the estimated effective dates equal the dates (1,483). Every MDE is
  within its economic threshold, so every h = 1 comparison is powered under both rules.
- **h = 5 against persistence:** every comparison is underpowered under the development
  rule. The MDE is 15.5–21.0 half-spreads, 1.5 to 2.6 times the threshold (8.1 European,
  10.3 American), even though the estimated effective dates are 269–335.
- **h = 5 against frozen IV:**
  - the development rule (estimated effective dates ≥ 250 and MDE ≤ threshold) counted 7 of
    8 comparisons per style as powered;
  - the estimated effective dates there (365–784) are up to 3.5 times the non-overlapping
    dates (221 European, 249 American). That is the estimator behaviour found in corrective
    audit F2;
  - under the capped rule registered for the holdout, **these 14 comparisons are
    underpowered**: the non-overlapping counts 221 and 249 are below 250 (the American
    count misses by one date). ml_direct_ridge is underpowered under both rules (MDE
    14.4 and 18.5).
- **Consequence:** under the capped rule, **no h = 5 comparison in Phase 10A is powered**.
  This changes no conclusion. The 14 comparisons concerned are all ones where the candidate
  is significantly worse than frozen IV. A Holm rejection is valid evidence regardless of
  power: power governs how to read a non-rejection, and whether a pass could be trusted.
  No candidate passed, and a stricter power count can only remove passes, so the negative
  finding stands and nothing is re-run.

### 3.9 SPY dividend sensitivity: no additional robustness evidence

The registered analysis repeats the 16 American comparisons without SPY rows at origins
within E − L − H ≤ t ≤ E of each lost ex-date E. Results:

| h | origin sessions excluded | evaluated rows removed | rows kept |
|---|---|---|---|
| 1 | 364 | **0** | 80,062 |
| 5 | 368 | **0** | 32,137 |

Every sensitivity test has the same targets, mean difference and statistic as the
corresponding primary test, and the same Holm decision. Only the Holm-adjusted p-values
differ, because the sensitivity family has 16 members rather than 32.

**Why no row was removed.** The excluded origins are the union of the three windows
[max(0, E − L − H), E] (`sensitivity.excluded_origins`). Evaluated origins begin at session
756, the first session of 2018. That is the end of the 756-session initial window
(`[splits]` in `configs/real/protocol.toml`).

**Correction.** An earlier version of this section inferred, from the 4-session growth
between h = 1 and h = 5, that the three windows overlap into one contiguous span. That
inference was wrong: the windows are **not** contiguous. A window clipped at the first
development session, or one whose lower end falls inside another window, gains no sessions
as H grows, so the growth does not imply contiguity.

The owner's private local check (counts and yes/no answers only) confirmed the following.
Every excluded session precedes session 756. No evaluated origin and no evaluated SPY row
lies inside any window. So **all three lost ex-dates lie in 2015–2017, inside the initial
training window.** The row label used by the exclusion is the protocol's underlying key `SPY`
(`forecast_eval` rows: `"u": c.underlying`), so a label mismatch is not the cause.

**What this means:**
- The analysis was correctly computed. It cannot show anything, because no evaluated
  forecast falls near a lost dividend, and the primary results already exclude no data
  that matters for it.
- It provides **no additional robustness evidence**. In particular, it does not test the
  remaining channel, the **training data**. The three unadjusted ex-day returns from
  2015–2017 (about 0.45% each) stay in the history used by GARCH, historical joint and the
  ML features. Option observations in those years used projected rather than declared
  amounts for the missing dividends. Readiness assessed both effects as small and local
  (`docs/phase10/memory-hotfix-10a.md`), but no Phase 10A analysis measures them.
- The placement of the windows was confirmed by the owner's private local check, which
  printed counts and yes/no answers only (§8).

### 3.10 Availability, numerical behaviour and cost

- No fallback, no numerical status and no error status for any method at either horizon.
  The only non-genuine forecasts are the three `missing_input` targets of §3.1.
- Forecasting time, in milliseconds summed over each run with both styles together, at
  h = 1 and h = 5:

  | method | h = 1 | h = 5 |
  |---|---|---|
  | frozen IV | 4,826 | 2,124 |
  | ml_resid_ridge, the slowest | 18,723 | 8,962 |

  Every candidate is within the registered 20× of frozen IV. Fit time is not in this file.

## 4. Platform implications

1. The platform's forecast path stays **frozen IV, labelled as a benchmark fallback**. It
   is never called a promoted, validated or "best" model, and never described as unbeaten:
   individual comparisons beat it at h = 1 (§3.4).
2. **The frozen-IV bands carry the calibration limitation:** 80% bands that covered
   71.5–73.8% in development, with a heavy upper tail at h = 5.
3. No candidate is shown as a real-market forecaster. Candidates stay research methods,
   available on synthetic data only, and labelled "not promoted" wherever they appear.
4. No real-market number, WRDS data or private artefact enters the platform until the
   owner separately approves a specific aggregate release.

## 5. Corrective-audit notes that bear on Phase 10A

Recorded before these numbers arrived, and now resolved against them:

- **Power count (F2):** 14 h = 5 comparisons against frozen IV change from powered to
  underpowered under the capped rule (§3.8). No conclusion changes.
- **Losses beyond the half-spread (F3):** registered for 10A (S4), and still not reported.
  The merged `report_10a.py` computes them from the recorded rows (§8).
- **Individual comparisons:** reported in §3.4, beside the conditions they failed.

## 6. What is preserved

- The registered promotion criteria and the negative finding are unchanged.
- No model was retuned using these results.
- Every experiment record is kept, including the withdrawn original H5.
- The Phase 10B protocol was registered before these numbers were known. Its thresholds and
  hypotheses are frozen in `configs/real/holdout-protocol.toml` (v2, merged in 77a8702).
  It is not changed by this report.

## 7. Known test calibration (Phase 2V, kept in every report)

The tests run slightly liberal: Holm's familywise error was 6.1% against a nominal 5%, and
the DM test's size was about 0.07 at h = 1. The one marginal improvement (g_lsc_boot,
European h = 1, Holm p 0.033) should be read with that in mind. The other four
improvements and every h = 5 rejection have Holm p below 1e-4.

## 8. Optional local confirmations (aggregates only)

**(a) The dividend-window overlap (§3.9).** This prints session indices and counts, never
dates:

```bash
cd ~/beyond-black-scholes-wrds
uv run --no-sync python - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "src")
from amopt.data.calendar import TradingCalendar
from amopt.forecasting.real_data import RealProtocol
from amopt.validation.governance import Registry
from amopt.validation.sensitivity import excluded_origins
p = RealProtocol.from_toml(Path("configs/real/protocol.toml"))
days = list(TradingCalendar().sessions(p.start, p.validation_end))
ents = Registry(Path("artifacts/real/registry.jsonl")).verify()
for eid, H in (("REAL-10A-DEV2-H1", 1), ("REAL-10A-DEV2-H5", 5)):
    c = [e["data"]["content"] for e in ents
         if e["experiment_id"] == eid and e["kind"] in ("register", "amend")][-1]
    spec = c["sensitivity"]["spy_dividends"]
    drop = set(excluded_origins(spec, days, H))
    run = sorted(Path("data/wrds/reports/local", eid).glob("*/results.json"))[-1]
    rows = json.loads(run.read_text())["rows"]
    spy = [r["t"] for r in rows if r.get("u") == "SPY"]
    print(eid, "| lost:", len(spec["lost_ex_dates"]), "| L:", spec["declaration_lead_sessions"],
          "| excluded span:", min(drop), "-", max(drop), len(drop),
          "| first evaluated origin:", min(r["t"] for r in rows),
          "| SPY rows:", len(spy), "| SPY rows inside the span:", sum(t in drop for t in spy))
PY
```

The expected output is excluded sessions that all end before the first evaluated origin (at or
after 756), and 0 SPY rows inside them. (Confirmed: the owner ran an equivalent counts-only
check; the excluded sessions are not contiguous, and all precede session 756.) If `results.json` is not in the newest folder, point `run` at the VALID
run's folder.

**(b) S3/S4 losses beyond the half-spread, and both power rules.** Run the merged
`report_10a.py` (`docs/phase10b/mac-commands.md` §1) on `main` and send the new file.

## 9. Independent verification of the owner's summary

Every figure in the owner's summary was recomputed from the file:

| claim | verified value |
|---|---|
| both runs VALID, with all mandatory checks run and passed | confirmed |
| 80,062 and 32,137 evaluation observations | confirmed: eligible targets of both styles, equal to the sensitivity's rows kept |
| frozen IV reduces matched CRPS relative to persistence | 10.41% and 45.43% European; 7.50% and 37.54% American |
| ml_resid_gbdt has the lowest h = 1 CRPS in both styles, about 1.9% below frozen IV | 1.94% European, 1.89% American |
| all eight advanced models are worse than frozen IV at h = 5 | confirmed in both styles; all 16 differences are Holm-significant |
| all 32 combinations fail the economic criterion | confirmed |
| frozen IV 80% coverage about 71.5–73.8%, below 75% | 71.48–73.80%, plus a heavy top PIT decile at h = 5 |
| sensitivity: 364 and 368 origins excluded, 0 rows removed | confirmed; explained in §3.9 |
| three non-genuine American h = 1 forecasts | 3 `missing_input` targets shared by frozen IV and both residual ML models; matched 40,023 of 40,026 eligible |
