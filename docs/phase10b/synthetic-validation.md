# Phase 10B: synthetic validation of the holdout workflow

**Scope.** Every check here runs on **synthetic** markets and a **fake WRDS fixture** only.
No real holdout file, real result or credential was read. These tests show that the
workflow behaves as the protocol says. They say **nothing** about real-market forecasting
accuracy. The synthetic HB1/HB2 numbers are produced and checked for structure only, and
never reported as findings.

**Fixtures:**

- `synthetic_market.generate("sticky_strike", n_days=160, holdout=40, seed=11)`, used as the
  holdout's full history (`holdout_start = n_days`), with the last 40 sessions as the
  holdout;
- methods: persistence, persistence_dist, frozen_iv, garch, ml_resid_ridge;
- candidates: garch, ml_resid_ridge;
- a development selection with `benchmark:frozen_iv` for both styles, as in the real 10A
  outcome;
- for the real-data path: the OptionMetrics fake database of the acquisition tests, with a
  protocol whose holdout starts 2023-07-01.

## What each test establishes (`tests/integration/test_phase10b_prep.py`)

### Chronology

| test | establishes |
|---|---|
| `holdout_folds_start_at_the_holdout_and_end_at_the_coverage_boundary` | test blocks begin at the first holdout session. Every target t + h lies inside the sample. Training precedes each block, with purge and embargo |
| `a_holdout_evaluation_needs_the_full_history` | a market still cut at the development end is refused |

### Frozen selection

| test | establishes |
|---|---|
| `a_benchmark_fallback_is_never_a_promoted_model` | the frozen selection labels frozen IV a benchmark fallback with `promoted = false` and lists the failed candidates |
| `the_registration_is_complete_and_round_trips` | the registration validates. It contains the plan, the deployed configuration, the protocol hash, the leakage origins and the development settings copied unchanged. It survives a TOML round trip |
| `the_manifest_rebuilt_from_the_final_registration_equals_the_frozen_one` | what `execute` rebuilds from the registered file equals the frozen manifest |

### Execution

| test | establishes |
|---|---|
| `the_execution_evaluates_both_horizons_once` | the run is VALID. Both horizons are evaluated inside the holdout only. HB1 has 4 members (family size 4) and HB2 has 8 per horizon. Both horizons are flagged underpowered |
| `the_holdout_never_promotes` | `promotion_from_holdout` is "none". HB4 is descriptive |
| `the_shareable_summary_passes_the_shareable_check` / `..._has_aggregates_only` | the summary passes `assert_shareable` and holds no row or target date |

### One opening

| test | establishes |
|---|---|
| `a_second_execution_is_refused` | after a result, the same period cannot be executed again |
| `a_new_experiment_id_cannot_reopen_the_period` | a new ID over the same period is refused |
| `an_overlapping_period_with_another_vintage_cannot_reopen_it` | another vintage over the same months is refused |
| `the_registry_records_every_step` | every step is in the hash chain: period lock, freeze, approval, opening, start, result |
| `opening_needs_the_owners_approval` | there is no start without a recorded approval that names the holdout |
| `retuning_after_the_freeze_refuses_the_opening` | a changed hyperparameter refuses the start |
| `a_different_data_period_is_refused` | a plan with other months refuses the start |
| `an_unopened_lock_can_be_abandoned_and_replaced` | before opening, abandoning is logged and the file kept. The replacement is again under the seal |

### Failures preserved

| test | establishes |
|---|---|
| `a_crashed_execution_resumes_only_unchanged` | a crash is logged. Resume works only under the identical manifest and binding, otherwise it is refused and logged. The execution then closes as INCOMPLETE |
| `an_invalid_result_is_recorded_without_numbers` | an INVALID summary carries no performance number |
| `resumed_folds_are_identical` | resumed fold checkpoints reproduce the uninterrupted results exactly |

### Real-data path (fake WRDS)

| test | establishes |
|---|---|
| `sealed_months_open_only_within_the_single_opening` | the development panel never opens 2023-07. `unsealed_protocol` refuses no access, a look-alike access, a frozen-but-unopened lock and another period's access, before any sealed month is read. With the live access, the **unchanged** loaders process 2023-07 and end at its last session (`holdout_start == n_days`). After the result, the access is closed |

### Scripts

| test | establishes |
|---|---|
| `the_10a_aggregate_report_is_shareable` | `report_10a.py`'s aggregates pass `assert_shareable` |
| `the_holdout_cli_guards_and_never_loads_without_the_opening` | every CLI step is present with its required arguments. The loader refuses before reading anything without the opening |

## Pipeline identity with development

`tests/integration/test_h5_governance.py::test_the_8596ba7_entry_and_its_unchanged_files`
passes on this branch. Every code file outside the declared ones is byte-identical to the
code of the development runs, and no declared file is in `forecasting/`, `pricing/` or
`data/`. Phase 10B adds only new files and an opt-in fold path in `forecast_eval`.

## Results

Recorded in the PR description from the actual runs (local and CI). They are not restated
here.
