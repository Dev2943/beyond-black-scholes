# Phase 10 statistical acceptance and model-selection protocol

Fixed **before** any real-data evaluation. It binds every real-data development experiment
(`REAL-10A-DEV-H*`) and the final-holdout experiment. It is applied mechanically by
`amopt.validation.model_selection.select`. Negative findings are acceptable and are
reported as findings. No model is promoted without the evidence below.

## 1. Five separate acceptance tracks (roadmap REQ-L11)

The roadmap requires five separate acceptance tracks. Its source documents (P4, P5
D16/D18) are not in the repository, so the mapping below is this protocol's reconciliation.
It uses the evaluation tracks the governance code enforces (`evaluation_track`).

| # | track | question | evidence | status |
|---|---|---|---|---|
| 1 | `theoretical_pricing` | does an engine compute its model's price correctly? | references, convergence and Greeks (Phases 1–6) | accepted per engine |
| 2 | `calibration_fit` | does a calibrated model fit today's quotes? | in-sample fit (Phases 5–6) | reported; never evidence of forecasting skill |
| 3 | `held_out_pricing` | does it price contemporaneous quotes held out of the fit? | held-out pricing (Phases 5–6) | reported |
| 4 | `future_forecast`, European | does a method predict the FUTURE mid at t + h for European contracts better than simple benchmarks? | this protocol | nothing accepted yet |
| 5 | `future_forecast`, American | the same for American contracts | this protocol | nothing accepted yet |

A track's acceptance never carries over to another.

A good fit to historical option prices is not a forecasting result. A small calibration
error, a close model price to today's mid, or a high in-sample R² counts for nothing here.
Only out-of-sample forecasts of t + h mids, made with information at t, are scored.

## 2. What is compared

- **Benchmarks:** probabilistic persistence (B1) and frozen implied volatility (B2), under
  protocol v2. Point persistence enters the point-loss analyses only.
- **Candidates (priorities of the Phase 10 approval):**
  - GARCH, historical joint simulation, sticky strike, sticky moneyness;
  - the strongest applicable Architecture G method (g_lsc_boot; g_heston abstains on
    American contracts and was mostly NUMERICAL after the PR #11 corrections);
  - the Phase 9 residual models (ml_resid_ridge, ml_resid_gbdt) and the ridge direct
    baseline.

  The other implemented models remain available, and adding them needs a new registration.
- **Styles:** European (SPX/SPXW; XSP supported) and American (SPY) are tested separately.
  A result in one style says nothing about the other.
- **Horizons:** 1 and 5 trading days are primary; 20 is provisional, reported only, and never
  selects.
- **Fixed universes and matched comparisons:** the target universe is fixed before any
  method runs. A method's missing forecasts are reported as availability, never imputed.
- **Genuine predictions only (PR #13 F2):** a FALLBACK forecast is the method declining to
  predict and substituting something simpler. It is counted and reported
  (`fallback_share`), but it never counts as the method's own prediction in a primary
  criterion: the tests, availability, calibration, stability, the economic improvement
  and the ranking. Including fallbacks is a secondary view only.
- **Matched observations and date-level weighting (PR #13 F3):** every comparison between
  methods uses the SAME targets for each method compared: those where all of them made a
  genuine forecast. That covers each DM test, the economic improvement, the better
  benchmark, the stability years and the ranking of passing candidates. Losses are
  weighted alike everywhere:
  - equal weight per underlying within a date (SPX, XSP and SPY are separate chains);
  - then equal weight per date.

  So a method cannot gain by forecasting an easier subset of contracts, or by having more
  contracts on some dates. A method's mean over its own targets (`own_crps_hs`) is
  descriptive only.

## 3. Statistical inference

- Two-sided Diebold–Mariano tests on CRPS per half-spread. Losses are aggregated per origin
  date, with a rectangular HAC kernel at lag h − 1.
- Holm over the whole registered family per horizon: candidates × benchmarks × styles, 32
  by default. An untestable member stays in the family with p = 1.
- **Known calibration limits (Phase 2V, kept in every report):**
  - Holm's familywise error was 6.1% against a nominal 5% in the Phase 2V size study;
  - the DM test's size was about 0.07 at h = 1 with overlapping targets.

  The tests are slightly liberal, so a p-value near the threshold is weak evidence. This is
  one reason selection also requires the economic threshold (§4) and stability (§5).

## 4. Power, sample size, and statistical versus economic significance

- **Sample size:** a comparison counts only if it has at least **250 effective dates**
  (non-overlapping origin dates at the horizon) for the style. The 2015–2023 period with a
  756-session initial window gives about 1,500 origin dates at h = 1 and about 300 effective
  dates at h = 5.
- **Power:** for each comparison the minimum detectable effect is

      MDE = (z_{1 − α/(2m)} + z_{0.8}) · se,

  with se the DM standard error of the mean difference, α = 0.05 and m the family size
  (the strictest Holm step). If the MDE exceeds the economic threshold, the comparison is
  **underpowered**: a non-rejection is not evidence of equality, and nothing is selected on
  it. The report shows the MDE for every comparison.
- **Economic relevance:** an improvement over the better benchmark must reach the
  economic threshold: **at least 10% of that benchmark's CRPS** (the roadmap's provisional
  10% threshold, REQ-L11) **and at least 0.25 half-spreads**, whichever is larger. Below it,
  a statistically detectable improvement is not economically meaningful and selects
  nothing. Each experiment registers the threshold (`economic_threshold = 0.10`, relative,
  with the absolute floor stated). The 10% remains provisional: Phase 2V proposed
  calibrating it on the observed spread distribution, and the quality report gives that
  distribution. Any change needs a new registration before evaluation.
- The **MDE** is compared with the same effective threshold.

## 5. Reliability, availability, predictive intervals, stability, cost

| criterion | requirement (each style, h = 1 and h = 5) |
|---|---|
| availability | GENUINE forecasts (fallbacks excluded) on at least 95% as many targets as frozen IV's genuine forecasts |
| numerical reliability | NUMERICAL and ERROR statuses on at most 1% of eligible targets; the recorded lookahead counter is zero |
| predictive intervals | on genuine forecasts: 80% coverage in [0.75, 0.85]; every PIT decile share in [0.05, 0.15] |
| stability | the matched date-level improvement over the better benchmark has the same sign in at least 2/3 of the calendar years evaluated |
| cost | recorded forecast time at most 20× frozen IV's |

**Evidence is required (PR #13 F4).** Every measurement a criterion needs must be present
in the governed run:
- the test statistics (mean difference, statistic, effective dates, Holm decision);
- the eligible rows for the style;
- the counters every evaluated method records: `forecast_ms` and an explicit `lookahead`
  count, zero included.

A run without the counters is INVALID (`selection_evidence_recorded`). In selection, a
missing measurement FAILS the criterion it supports and is listed under
`missing_evidence`; it never passes by default.

**The runs must belong together (PR #13 F6).** Selection accepts an h = 1 and an h = 5 run
only if each is:
- the registry's recorded VALID result of its experiment's current registration;
- authorized for exactly that registration (sha256) before it ran;
- evaluated at the horizon it is given for.

The two runs must also share code, lock, dataset vintage, inputs and every registered
setting except the per-horizon ones (`real_research.check_selection_runs`).

## 6. Selection rule

A candidate is **selected for a style** only if, at h = 1 AND h = 5:
1. it is Holm-rejected with a negative difference against BOTH benchmarks;
2. those comparisons are powered (§4);
3. the improvement reaches the economic threshold (the larger of 10% of the better benchmark's CRPS and 0.25 half-spreads);
4. every §5 criterion holds.

If several pass, they are ranked on the targets common to ALL of them and both benchmarks,
with the date-level weighting of §2. The order is the lowest matched CRPS at h = 1, then
at h = 5, with ties going to the simpler model. If fewer than 250 dates are common to all
of them at either horizon, they cannot be ranked on matched observations: nothing is
selected, and the report says so. **If none passes, the platform uses the better benchmark for that style, and
the negative finding is reported.** The selection report keeps every condition and value
for every candidate.

## 7. Transaction-cost-aware analysis (a separate component)

All losses are in half-spreads of the target's quote, so a forecast error inside the
quote is economically small by construction. The reports add:
- the share of forecast medians inside [bid, ask];
- the losses beyond the half-spread.

No trading strategy or P&L is claimed. A strategy study would be a separate registered
experiment, with its own costs and capacity assumptions, and does not enter model
selection.

## 8. After selection: the locked holdout (Phase 10B)

The selected models and every setting that decides a result are frozen. The manifest
covers models, hyperparameters, features, preprocessing, conventions, sample rules, tests,
the evaluation protocol, code and lock. The 2024–2025 holdout opens **once**, only with the
owner's separate explicit approval, and is evaluated **once**, under the same criteria. A
holdout failure is reported; it is never followed by retuning on the holdout.
