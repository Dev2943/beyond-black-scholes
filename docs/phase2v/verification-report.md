# Phase 2V verification report — research validation framework

Branch `phase-2v`, stacked on `phase-2` (PR #4, which carries the Phase 2 corrective patch). The
two are kept separate, as instructed.

**Everything in Phase 2V is synthetic.** No market data was used, purchased or fabricated. No
forecasting model was built, tuned or trained, and no empirical predictability is claimed.

## 1. Targeted Phase 2 corrective patch

This lives in PR #4 (commits c946430 and fb9d61c); details are in
`docs/phase2/verification-report.md` (addendum) and ADR-0018.

- **Bounds**: capped-dividend screening and model bounds, European/American, with upper
  bounds. Injected and natural violations are separated. The reviewer's reproduction now
  screens VALID.
- **Failed engines** never become truth or references.
- **NOT_CONVERGED is retained.** Where exercise is provably never optimal, the no-exercise
  identity prices the contract, with provenance.
- **`time_grid="auto"`**: graded for American contracts without cash dividends at ≥ 200 steps.
- **Baseline** revision 3. No engine value changed.
- **CI**: runs 50989080291 (push) and 50989088768 (pull request) on fb9d61c, Python 3.12.3 and
  3.13.14. Each job ran 686 default, 81 reference and 25 benchmark tests. Verified in the logs.

## 2. Validation framework (`framework.md`, ADR-0019)

| part | modules |
|---|---|
| A. chronological evaluation | `validation/splits.py` (expanding/rolling, horizon, purge, embargo ≥ h, nested, training-only preprocessing, reserved holdout) |
| B. point-in-time data and leakage | `data/pit.py` (five timestamps, revisions, vintage, open-interest rule, announced vs forecast dividends, announced vs applicable corporate actions, access log); `validation/leakage.py` (L1–L9); `validation/pit_synthetic.py` (dataset, clean pipeline, 13 leaks) |
| C. metrics | `validation/metrics.py` (MAE/RMSE/median AE/bias; dollar, relative and spread-normalised errors; bid–ask-aware; IV where identifiable; pinball; CRPS sample and Gaussian; coverage, sharpness, interval score; evaluation tracks and price provenance enforced) |
| D. inference | `validation/inference.py` (date-level aggregation, DM-HAC with HLN, date-block bootstrap, Holm, MDE/required N, simulated power) |
| E. governance | `validation/governance.py` (pre-registration + validator, hash-chained registry, holdout lock, guard, dataset fingerprints); `core/manifest.py` and `core/seeds.py` (Phase 0) |

## 3. L1–L9 leakage suite

The definitions are the handover's, verbatim in intent.

- The clean pipeline passes all nine controls at 24 runs (2 seeds × 12 origins).
- 13 injected leaks, each with designated controls.
- **Every active leak is detected at every origin where it is active, with no false alarms.**
  Output: `data/leakage_matrix.txt`.
- A fixture defect found by the ground-truth audit (v1, kept) was fixed in the fixture, not in
  the suite.
- The matrix covers:
  - all five timestamps;
  - deletion (L1) and perturbation (L2) of future rows;
  - open-interest availability;
  - announced vs forecast dividends, and a dividend declared after the origin;
  - an announced corporate action used as information, versus one adjusted too early or not
    yet announced;
  - training-only preprocessing;
  - target contamination, by name and as a renamed copy;
  - the calibration embargo;
  - vendor IV as a feature, and as a diagnostic without the flag.

## 4. Statistical validation and power (`inference.md`, ADR-0020)

- **v1 (predefined, the handover's minimums)**: **FAIL**.
  - DM-HAC size is 0.091 and the bootstrap 0.100 at h = 5, with T = 500.
  - Naive contract-level tests reject a true null 60–90% of the time; ignoring overlap gives
    37–66%.
- **v2 (post hoc, predefined rule, new seed)**: selected the truncated kernel at lag h − 1 and
  blocks of 3h.
- **v3 (confirmation, fresh seed)**:
  - size 0.055 / 0.055 at h = 5: **PASS**;
  - power at the MDE 0.79–0.81: **PASS**, matching theory;
  - Holm FWER 0.061 against a 0.0597 bound: **marginal FAIL**;
  - CI coverage 0.926;
  - h = 20: DM 0.067, bootstrap 0.10.
- The library and validator defaults now equal the confirmed policy.

## 5. Holdout protection tests

`tests/integration/test_governance.py` (14 tests) plus `data/splits_governance_demo.txt`.

- **Detected or refused**:
  - opening once (a second opening is refused);
  - opening with an unregistered protocol;
  - holdout rows without the key;
  - repeated evaluation;
  - a widened holdout definition, even when re-sealed;
  - a lock reset to "never opened", even when re-sealed;
  - registry edits, deletions and reordering;
  - a changed registration;
  - amendments after opening.
- Every refusal is logged in the registry.

## 6. Experiment registration templates

- `configs/phase2v/preregistration_template.toml`: the blank template fails validation until
  every field is filled.
- `configs/phase2v/example_registration.toml`: a filled synthetic example that validates, with
  two primary hypotheses (European and American), one secondary, an explicit synthetic
  disclaimer and a provisional economic threshold.

## 7. Roadmap and ADRs

- `docs/roadmap.md`: Phase 2V marked done (awaiting review). A new section makes the
  **European–American comparative research** an explicit requirement of Phases 7, 8, 10 and
  12: actual vs predicted, exercise style, early-exercise premiums, horizon, moneyness and
  maturity, dividends, uncertainty, benchmarks, and the observed-vs-counterfactual provenance
  rule.
- ADR-0019 (framework) and ADR-0020 (inference defaults). ADR-0018 is the Phase 2 patch.

## 8. Risks and benchmark registers

- `docs/phase2v/risk-register.md`: R-2V-01 to R-2V-10.
- `benchmarks/register.toml`: two CRPS reference values, each reproduced by mpmath and by
  quadrature of the definition, with an evaluation test. No pricing benchmark value changed.

## 9. Reproducible commands and actual outputs

```bash
uv sync --locked --all-groups
uv run --no-sync ruff check . && uv run --no-sync ruff format --check . && uv run --no-sync mypy
uv run --no-sync pytest                    # 764 passed, 34 deselected (local, Python 3.12.3)
uv run --no-sync pytest -m reference       # 81 passed
uv run --no-sync pytest -m benchmark       # 27 passed
uv run --no-sync python -I scripts/phase2v/leakage_study.py            # data/leakage_matrix.txt
uv run --no-sync python -I scripts/phase2v/splits_governance_demo.py   # data/splits_governance_demo.txt
uv run --no-sync python -I scripts/phase2v/inference_study.py          # v1: data/inference_study.txt
uv run --no-sync python -I scripts/phase2v/inference_policy_v2.py      # v2: data/inference_policy_v2.txt
uv run --no-sync python -I scripts/phase2v/inference_study.py configs/phase2v/inference_confirm_v3.toml
```

Each inference run takes about 50 s; the leakage study about 30 s. The outputs quoted in this
report are the committed files in `docs/phase2v/data/`.

## 10. GitHub Actions runs

The run IDs for the final `phase-2v` commit, for both Python versions and with the logs
checked, are recorded in the PR description. This avoids a further commit only to record them.

## 11. Verdict: **CONDITIONAL PASS**

- **Delivered**:
  - every Phase 2V component, A–E;
  - L1–L9 with complete detection of every active injected leak;
  - holdout protection and tamper detection;
  - pre-registration;
  - nominal size and power at h ≤ 5 under the confirmed policy;
  - the European–American requirement in the roadmap;
  - the data-requirements plan.
- **Conditions**:
  1. R-2V-01: Holm FWER of 0.061 at T = 500, a marginal fail.
  2. R-2V-02 and R-2V-03: 20-day-horizon inference and bootstrap coverage need a longer sample.
  3. R-2V-04: the size study rests on one data-generating process and must be repeated on real
     development differentials before any claim.
  4. Data access (B-7) is still pending.
- No tolerance or acceptance criterion was weakened. The failing predefined v1 result is
  reported as a failure, and the policy change was confirmed on a fresh seed.

## 12. Proposed next phase: empirical data and research (not started)

**Phase 3E — empirical data foundation.** This is subject to approval and to data access.

1. **Data route decision.** If WRDS/OptionMetrics is confirmed, run the purchase-free gate
   check on its data dictionary. Otherwise start forward collection (route A) at once and
   evaluate one vendor sample file (route B). No purchase without approval.
2. **Point-in-time ingestion** into `PITStore`:
   - adapters for the chosen source with publication-time rules per field;
   - licence register entries;
   - fingerprints and manifests;
   - no licensed bytes in git.
3. **Data quality and filters**: quote screens using `bounds.screening_bounds` (capped
   dividends), crossed and stale quotes, synchronisation checks, and the missing-target share
   by moneyness and tenor.
4. **First empirical studies**, which are not forecasting:
   - historical calibration and held-out pricing on SPY (American), with SPX/XSP (European)
     as the control, reported on separate evaluation tracks;
   - the observed spread distribution, to calibrate the provisional 10% economic threshold;
   - development-period loss-differential LRV, to set N by `required_dates`.
5. **Re-validate inference on the real development differentials** (R-2V-04) before
   registering any forecasting experiment.
6. **Register the first European–American forecasting experiment**, with frozen-IV and sticky
   benchmarks only, using the template. The forecasting models themselves remain a later,
   separately approved phase.

## Addendum: review 2 corrections (PR #5 at 313e6cb, PR #4 at fb9d61c)

- **Finding 4** (bounds, PR #4, commit 2598181): the American call upper bound is now
  S·max(1, e^{−qT}), unchanged for q ≥ 0. Regression tests cover the reproduction and
  negative-carry calls and puts against FD American prices.
- **Findings 1–3** (PR #5): see `framework.md`, "Review 2 corrections". Each finding was
  reproduced first; each has regression tests:
  - `tests/integration/test_governance.py`: 20 tests;
  - `tests/unit/test_l6_training_fold.py`: 6 tests;
  - `tests/unit/test_metrics_inference.py`: exact pooling, median refusal, IV counts, American
    IV refusal, matched comparisons.
- **Inference decisions** (`inference.md`, "Review 2 decisions"):
  - the Holm FWER of 0.061 [0.051, 0.072] is not accepted as a validated 5% procedure;
  - the lag is h − 1 at every horizon;
  - 1- and 5-day horizons are primary, and 20-day inference is provisional;
  - bootstrap coverage of 0.926 [0.908, 0.942] is an acknowledged limitation.
- **Leakage matrix** (rerun): 16 leaks, complete detection, no false alarms.
- **CI**: the run IDs are in the PR #5 description.
