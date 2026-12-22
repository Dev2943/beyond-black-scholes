# Phase 2V — research validation framework

All Phase 2V data is **synthetic**. Nothing here is market data, and no forecasting model was
built, tuned or trained. The framework exists so that, once real data is available, results
can be evaluated without leakage, without pseudo-replication and without repeated use of a
holdout.

The source specification is the handover. Part 4 gives the protocol (§1 items 6–9), the
point-in-time rules (§3) and power (§3 item 4); Part 5 gives the validation module
(`validation/{splits,leakage,metrics,tests,power,scoring,holdout,reports}`). The handover's
leakage tests L1–L9 are implemented as written.

## A. Chronological evaluation (`amopt.validation.splits`)

| feature | implementation |
|---|---|
| expanding / rolling walk-forward | `SplitConfig(scheme=..., rolling_window=...)`, `walk_forward(n, cfg)` |
| forecast horizon | `horizon` h (trading days); the label window of origin i is [i, i + h] |
| purging | a training origin is kept only if i + h < a, where a is the fold's first test origin |
| embargo | in addition, kept only if i + h < a − e. The default is e = h; e < h is refused unless `allow_short_embargo=True` |
| nested selection | `nested_walk_forward(n, outer, inner)`: inner folds are built only from the outer fold's training origins |
| training-only preprocessing | `TrainOnlyScaler`, `fit_on_train(transform, X, row_dates, fold)` |
| final holdout | `holdout_partition`: the last `holdout` dates are reserved. Development targets are realised before holdout start − e. The holdout never appears in any fold. Access is locked (section E) |

Evidence:

- Hypothesis property tests over random configurations (`tests/property/test_splits.py`) check
  that:
  - every training origin precedes every test origin;
  - no training label window reaches the test block minus the embargo;
  - test targets lie inside development;
  - the holdout is untouched;
  - rolling windows are bounded;
  - inner folds stay inside outer training sets.
- Adversarial configurations are refused: a short embargo, or a rolling scheme without a
  window.
- At fold level, a training-only scaler equals a fit on data truncated at the cut-off, while a
  full-sample fit differs.
- The fold layout for the example registration is in `data/splits_governance_demo.txt`:
  750 dates, 19 folds, about 126 non-overlapping 5-day windows.

## B. Point-in-time data and leakage (`amopt.data.pit`, `amopt.validation.leakage`)

**Five timestamps.** Every `PITRecord` carries `event_ts`, `published_ts`, `ingested_ts`,
`revised_ts` (with `supersedes_id`) and `effective_ts`. Availability is `published_ts`, or
`revised_ts` for a correction.

- A correction is invisible until it is issued. After that it replaces the original.
- `ingested_ts` never affects visibility. Bulk history is ingested "today", so availability is
  reconstructed from publication time.
- Unknown-vintage records are refused unless explicitly allowed, and the view is then flagged.
- Open interest is available from the next trading day's open (`open_interest_record`).
- Dividends are either announced or forecast (flagged). Forecasts are hidden unless enabled.
- An announced corporate action is visible as *information*. Its *adjustment* is applicable
  only once effective (`PITView.applicable_adjustments`).
- Every access through a view is logged.

**L1–L9** (`leakage_suite(pipeline, store, origin, ...)`) audit what a pipeline *used* (its
access log, applied adjustments, calibration window, preprocessing parameters and feature
provenance), not only what it returned:

| control | rule (handover Part 4 §3) | how it is checked |
|---|---|---|
| L1 | delete rows with published_ts > t: outputs identical | rerun on `store.without_future(t)` |
| L2 | perturb future rows: outputs unchanged | rerun on `store.perturbed_future(t, noise)` |
| L3 | oi_date < trade date for any open interest used | audit of used `open_interest` records |
| L4 | only announced dividends, unless forecasts are enabled | audit of used dividend records |
| L5 | no adjusted contract or action with effective_ts or published_ts > t | used records must be available by t; applied adjustments must be effective by t |
| L6 | transforms fitted on training data only | preprocessing parameters equal those of a rerun on truncated data |
| L7 | no target column in the feature matrix | by name and provenance, and by value (an affine copy of the target) |
| L8 | the calibration sample ends at least the embargo before the origin | the reported calibration window |
| L9 | vendor IV/Greeks excluded unless flagged as diagnostic | feature provenance (never allowed); diagnostics only with the flag; unattributed columns fail |

**Adversarial demonstration** (`amopt.validation.pit_synthetic`, `scripts/phase2v/leakage_study.py`).

- The synthetic dataset contains: a vendor correction issued three days late, next-open open
  interest, vendor IV and delta, an announced dividend, a forecast dividend, two 2-for-1
  splits announced 20 trading days before they take effect, and realised targets published at
  t + h.
- The clean pipeline passes all nine controls at 24 runs (2 seeds × 12 origins). The origins
  cover both sides of the correction, the gap between each split's announcement and effective
  date, and dividend declarations.
- 13 injected leaks were tested, each with designated controls. Ground truth marks a leak as
  *active* at an origin when it changes what the pipeline produces or reads a record the clean
  view cannot see. **Every active leak is detected by a designated control at every active
  origin, with no false alarms** (`data/leakage_matrix.txt`).

| leak | designated | detected / active / runs |
|---|---|---|
| future closes in the volatility window (honest-looking window reported) | L1, L2 | 24/24/24 |
| correction used before its revision was published | L5 | 2/2/24 |
| same-day open interest | L3 | 24/24/24 |
| forecast dividends without the flag | L4 | 24/24/24 |
| dividend declared after the origin | L4 | 16/16/24 |
| announced split adjusted before it was effective | L5 | 4/4/24 |
| split not yet announced | L5 | 22/22/24 |
| scaler fitted on the full sample | L6 | 24/24/24 |
| target column (by name) | L7 | 24/24/24 |
| target values under an innocent name | L7 | 24/24/24 |
| calibration window without embargo | L8 | 24/24/24 |
| vendor IV as a feature | L9 | 24/24/24 |
| vendor IV as a diagnostic without the flag | L9 | 24/24/24 |

- Finding (v1 of this study, kept as `data/leakage_matrix_v1.*`): the first ground-truth run
  flagged the "early revision" fixture as active but undetected at 18 origins. The cause was
  the *fixture*, not the suite. After the correction had legitimately been published, the
  fixture added it a second time. A duplicated record is corruption, not information from the
  future. The fixture now injects only the intended leak.

## C. Forecast evaluation metrics (`amopt.validation.metrics`)

- **Point metrics**: MAE, RMSE, median AE and bias.
- **Per-quote pricing errors**: dollar; relative, with a floor on |y|; and spread-normalised,
  e / max(half-spread, floor), the handover's residual convention.
- **Bid–ask-aware**: the share of forecasts inside [bid, ask] and the distance outside the
  quote in dollars and half-spreads. Crossed quotes are refused.
- **Implied-volatility errors**: only for pairs where both inversions succeed. The
  identifiable share is reported, so unidentifiable quotes are counted, not silently dropped.
- **Probabilistic**:
  - pinball loss, which is minimised by the quantile (tested);
  - CRPS from a predictive sample (energy form and the "fair" unbiased variant) and the
    Gaussian closed form, checked against each other and against two registered reference
    values, each reproduced by mpmath and by quadrature of the CRPS definition;
  - central-interval coverage, sharpness (mean width) and the Gneiting–Raftery interval score.
- **Separation of tracks**: every result carries an `EvaluationTrack` (theoretical pricing,
  calibration fit, held-out pricing, future forecast), a `PriceProvenance` (observed market,
  synthetic, synthetic counterfactual) and an exercise style.
  - `combine` refuses to pool different tracks or provenances, so calibration fit can never be
    reported as forecasting accuracy, and synthetic counterfactual prices are never reported
    as observed prices.
  - European and American results can be pooled only as "mixed", and only within a track and
    provenance. That keeps the future European–American comparison possible without any
    forecasting model existing yet.

## D. Statistical inference

See `inference.md`.

## E. Experiment governance (`amopt.validation.governance`)

- **Pre-registration**: `configs/phase2v/preregistration_template.toml`, with a filled
  synthetic example in `example_registration.toml`.
  - Required: primary and secondary hypotheses, benchmarks, metrics with matching losses,
    split design, inference settings (α, Holm family, HAC kernel and lag, bootstrap block,
    replications and seed), economic threshold (marked provisional), success and failure
    criteria, holdout definition, dataset fingerprint, seeds, evaluation track, price
    provenance and exercise styles.
  - `validate()` rejects blank or placeholder fields, a Holm family that is not exactly the
    primary hypotheses, an embargo below h, a HAC lag below h − 1, an unjustified Bartlett
    kernel, a bootstrap block below max(3h, 5), and a synthetic forecasting experiment without
    a disclaimer.
- **Immutable manifests**: `amopt.core.manifest` (Phase 0) refuses to overwrite. Datasets are
  fingerprinted by `dataset_fingerprint`, which hashes names, dtypes, shapes and bytes, and is
  independent of column order. Random streams are named and seeded (`amopt.core.seeds`).
- **Registry**: append-only JSON lines in a SHA-256 hash chain.
  - Any edit, deletion or reordering of an entry raises `TamperError`.
  - `check_unchanged` detects a registered experiment whose content changed.
  - Amendments need a reason and are refused once the holdout is open.
- **Holdout lock**: defined once against the registered protocol hash, and opened once.
  - A second opening, an opening with another protocol, a widened definition (even re-sealed),
    and a lock reset to "never opened" (even re-sealed) are all refused or detected. Every
    refusal is logged in the registry.
  - `HoldoutGuard` serves development rows freely and holdout rows only with the key of the
    single opening, and only once.
  - Demonstration: `data/splits_governance_demo.txt`. Tests:
    `tests/integration/test_governance.py`.
- **Stated limit**: local files cannot stop someone who rewrites the lock, the registry and
  every hash consistently. The external anchor against that is committing registrations and
  lock files to git before the holdout is opened.

## Review 2 corrections (review of PR #5 at 313e6cb)

Each finding was reproduced on the audited code before it was changed, and each has regression
tests.

1. **Holdout** (`governance.py`).
   - Consumption is persisted: a `holdout_served` registry entry is written before rows are
     returned, so a new `HoldoutGuard`, or a process restart, cannot serve the holdout again.
   - The guard takes the holdout dates from the registered definition and checks the dataset
     fingerprint against it; the reviewer's `[0, 1]` request is impossible.
   - The key carries a nonce whose hash is recorded at opening, so forged keys are refused.
   - Opening requires the *current* registered protocol, so an amendment leaves no older lock
     eligible, and an experiment opens at most once across all lock files.
   - Limits, stated in the module: these are controls on the evaluation interface, not access
     control. Direct reads of data files, consistent rewrites of every local file, or deletion
     of the registry are outside them; git is the external anchor.
2. **L6** (`leakage.py`).
   - The check requires the eligible training fold (`training_eligible`, for example
     `eligible_from_fold(fold, dates, kinds)`). Every declared fit record must be eligible, and
     a refit by the pipeline on a store holding only eligible training records must reproduce
     every preprocessing and calibration parameter.
   - The synthetic pipeline now fits on its walk-forward fold. Three new leaks use data already
     published at the origin but outside the fold: a scaler on published evaluation data, a
     calibration running into the evaluation block, and a misdeclared fit. All three are caught
     by L6 only; L1 and L2 cannot see them. 16 leaks in all; detection is complete and there
     are no false alarms (`data/leakage_matrix.txt`; the previous matrix is kept as
     `leakage_matrix_v2.*`).
3. **Metrics pooling** (`metrics.py`).
   - Results carry sufficient statistics, so MAE, RMSE and bias pool exactly (reviewer case:
     7.0710678118654755).
   - The median pools only from observation-level errors and is refused otherwise.
   - IV pools on identifiable counts and is refused for American contracts.
   - `paired_errors` evaluates competing forecasts on matched rows and refuses missing
     predictions, or with `missing="intersect"` reports coverage. `point_metrics` refuses
     non-finite values.
4. **Bounds** (PR #4): the American call upper bound is now S·max(1, e^{−qT}).
