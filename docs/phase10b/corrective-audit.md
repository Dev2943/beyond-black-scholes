# Phase 10B corrective audit: findings F1–F5 on PR #19 (a0c677c)

An independent review of the holdout implementation raised five findings. Each was
reproduced on a0c677c before it was fixed. Each fix has regression tests. Every
reproduction and test uses synthetic or stub fixtures only. **No real holdout file was
read, the holdout is still sealed, and no model, threshold, eligibility rule or existing
registration was changed.**

All five changes were made **before any registration, freeze or opening**. The holdout
protocol is now `HOLDOUT-10B-v2`. Version 1 was never registered.

The reproductions were run as a script outside the repository, against a0c677c and then the corrected code. Each is encoded as a regression test (listed per finding below). The output of
both runs is quoted below.

## F1. The zero-curve unit was not bound: confirmed

**Reproduced.** `_pre_binding` and `registration_content` did not mention the unit.
`execute --zero-unit decimal` would have passed every check before the opening. The
supporting-input fingerprint, which does depend on the unit, is computed only after the
opening, so nothing compared it with the registration.

**Fixed.**

- The protocol records `[conventions] zero_curve_unit = "percent"`, the owner-confirmed
  OptionMetrics unit.
- `registration_content` refuses a binding without that unit, or with another one.
- The CLI refuses any `--zero-unit` other than `percent` before doing anything else.
- The unit is part of the binding. The opening and every resume compare the binding with
  the registered one, so a different unit is refused before the opening and before a
  resume.
- **Independent check before the opening:** the development supporting inputs are rebuilt
  with the bound unit, from development data only. Their hash must equal the VALID
  development runs' `inputs_sha256`, which is frozen into the registration. A decimal
  reading of the percent curve changes every rate, so it is caught before any holdout
  row is read.

**Tests (`test_phase10b_corrective.py`):**
- `test_f1_the_registration_needs_the_protocol_unit` (no unit; decimal);
- `test_f1_the_cli_refuses_another_unit_before_anything`;
- `test_f1_resuming_with_another_unit_is_refused`;
- `test_f1_before_opening_a_different_unit_shows_in_the_development_inputs`.

## F2. The power rule did not match the protocol: confirmed, and worse than described

**Reproduced.** `effective_n` estimates n × variance / long-run variance. When the loss
difference is negatively autocorrelated, the long-run variance is small, and the estimate
has no upper bound.

- On an MA(1) series with θ = −0.9 over 415 dates (about the holdout's count), the
  estimate is **9,506 effective dates**.
- Only **83** non-overlapping dates exist at h = 5.
- `classify_hb1` therefore marked h = 5 as *powered*. The protocol had promised that every
  h = 5 comparison would be underpowered.
- Separately, the "SUPPORTED" rule required only that h = 5 not be rejected in the other
  direction. That let a non-rejection at h = 5 read as part of the support.

**Fixed (registered in protocol v2).**

- **Power count:** `n_power = min(estimated effective dates, non-overlapping dates)`, where
  the non-overlapping dates are `floor(n_dates / ceil(h / origin_step))`.
- **Powered:** `n_power ≥ 250`, and the MDE (two-sided, first Holm step, power 0.8) is
  within the economic threshold. This is the development criterion's MDE condition.
- The rule (`power_of`) is applied to **every** HB1, HB2 and sensitivity test. HB4
  descriptive conditions also use it.
- **HB1 is decided per horizon.** Each horizon is SUPPORTED (Holm-rejected, frozen IV
  better), CONTRADICTED (Holm-rejected, worse) or INCONCLUSIVE (no rejection, or
  untestable).
- **Per style:** CONTRADICTED if any horizon is. Otherwise SUPPORTED at exactly the
  supported horizons, otherwise INCONCLUSIVE.
- Each horizon carries its power flag. The summary reads, for example, "h = 1: supported;
  h = 5: inconclusive (underpowered)". A non-rejection is never evidence of superiority or
  of equality.

**Effect on Phase 10A.** The development selection used the uncapped estimate. A stricter
power count can only remove passes, and no candidate passed, so **the negative 10A finding
cannot change**. No re-run is needed. `report_10a.py` now reports both rules side by side
for every development test, and counts where they differ. The 10A report will state that
count from the owner's aggregate file.

**Tests:**
- `test_f2_estimated_effective_dates_cannot_exceed_non_overlapping_dates`;
- `test_f2_power_also_needs_the_minimum_detectable_difference`;
- `test_f2_an_inconclusive_h5_is_never_evidence_of_superiority`;
- `test_f2_style_outcomes` (4 cases);
- `test_every_test_has_the_registered_power_classification`.

## F3. The promised secondary analyses were missing: confirmed

**Reproduced.** The protocol listed point accuracy, the transaction-cost component,
availability, cost and the SPY dividend sensitivity. `evaluate_holdout` and
`shareable_summary` computed none of them.

**Also found:** Phase 10A registered "losses beyond the half-spread" (S4) but output only
the share of medians inside the quote.

**Fixed.** `secondary_analyses` now produces the following, per horizon (S1–S4 also per
style). They are descriptive, as in Phase 10A, and none enters HB1 or any selection.

| analysis | content |
|---|---|
| S1 | calibration of every probabilistic method: 50/80/95% coverage, 80% width, PIT deciles |
| S2 | availability: every status per method |
| S3 | point accuracy: MAE and RMSE of the median per half-spread, and the matched difference against point persistence |
| S4 | medians inside [bid, ask]; mean loss beyond one half-spread, and its share |
| S5 | fit seconds and forecast milliseconds |
| S6 | SPY dividend sensitivity: the Phase 10A rule (`run_sensitivity`) on SPY dividends lost inside the holdout, with the development's **frozen** declaration lead |

S6 has its own Holm family per horizon, over the American HB1 and HB2 members. If no
dividend is lost, S6 is reported as *not applicable, with the reason*. It is never dropped.

- The run is VALID only if every analysis ran (`secondary_analyses_complete`) and, when
  dividends are lost, the sensitivity ran (`sensitivity_as_registered`).
- `report_10a.py` computes the 10A S4 losses from the recorded rows. Nothing is re-run,
  and the result is labelled as computed after the run.

**Tests (`test_phase10b_prep.py`):**
- `test_every_promised_secondary_analysis_is_reported`;
- `test_the_dividend_sensitivity_is_a_separate_family`;
- `test_a_sensitivity_without_lost_dividends_is_reported_not_dropped`;
- `test_f4_sensitivity_lost_dividends_are_taken_from_inside_the_holdout_only`.

## F4. The holdout loader skipped development safeguards: confirmed

**Reproduced.** The holdout `_load` did not follow `scripts/real/research.py`:

- **the estimated index dividend yield was not applied.** Development does
  `replace(proto, index_yield=inp.yields)` before every market. Without it, European index
  options would have been observed under a different convention;
- the calendar preflight was not run;
- the market's expiry exclusions were not checked against the preflight.

**Fixed.** `_load` now follows the development pipeline step for step:

1. the inputs;
2. the index-yield estimate;
3. the panel;
4. the calendar preflight, whose detail stays private in the execution folder; a "stop"
   halts before any observation;
5. the market;
6. a check that the market excluded exactly the preflight's rows;
7. a check that the market's holdout sessions equal the plan's.

**Checks before the opening** (manifests and development data only, at `draft` and again at
`execute` and `resume`):

- the plan's last month against the protocol's expectation. A difference must be
  acknowledged at draft (`--coverage-differs`), and the manifests decide;
- the development panel and protocol hashes, and the rebuilt development inputs, against
  the VALID runs';
- the binding against the registered one.

**Tests:**
- `test_f4_the_holdout_loader_follows_the_development_pipeline` (call order; index yield at
  the panel and the market; exclusion mismatch; session mismatch);
- `test_f4_a_stopping_preflight_stops_before_any_observation`.

## F5. Execution was not atomic or process-exclusive: confirmed, and serious

**Reproduced.**

- **Four concurrent writers** broke the registry chain after one entry. Every writer then
  failed with `TamperError`.
- **Two simultaneous `start`s:** one opened the holdout, and the registry chain was
  **broken at the opening**. The governance record of the single opening would have been
  destroyed.
- The lock file was rewritten in place, so an interrupted write could leave it corrupt.
- A torn registry line raised a raw `JSONDecodeError`.

**Fixed.**

- **Registry.**
  - Appends run under an exclusive operating-system lock (`flock` on `<registry>.lock`),
    are written in one append and fsynced.
  - Reads take a shared lock, so a reader never sees a half-written entry.
  - A missing final newline or an unparsable line raises `TamperError` with an explicit
    "interrupted write" message. It is refused, never repaired silently.
  - The record format is unchanged, so existing registries, Phase 10A's included, still
    verify.
- **Lock and execution files.** They are written to a temporary file, fsynced and
  renamed, and the folder is fsynced too. The lock is created by hard link, which is
  atomic and never overwrites: two creations cannot both succeed.
- **One process at a time.**
  - Every lifecycle step (freeze, approve, abandon, start, resume, close, record) takes
    `HoldoutMutex`, an exclusive, non-blocking `flock` on `<registry>.holdout.lock`.
  - `execute` and `resume` hold it for the whole execution. A second process is refused
    at once with `HoldoutBusyError`, and nothing is done.
  - The operating system releases the lock if its holder dies.
- **Crash windows.** `start` logs the opening, writes the execution record atomically,
  then logs the start. A crash in between leaves an opened period with no execution. It
  can never be resumed or reopened, and `close` records it as INCOMPLETE. `close` also
  covers a crash between the lock file's update and its registry entry.
- **The migration digest** now also excludes `governance.py`. The value was recomputed on
  the 8596ba7 tree and equals this branch's (`4b6329ba…`), so the observation code is
  still byte-identical to the development code. To recompute it:
  ```bash
  git worktree add /tmp/t8596 8596ba7
  uv run --no-sync python -c "import sys; sys.path.insert(0,'src'); from pathlib import Path; \
  from amopt.validation.obs_cache import MIGRATE_FROM, code_sha256_except; \
  s=next(iter(MIGRATE_FROM.values())); print(code_sha256_except(Path('/tmp/t8596'), s.changed))"
  git worktree remove /tmp/t8596
  ```

**Tests:**
- `test_f5_concurrent_registry_appends_keep_the_chain` (4 processes × 25 entries: 100
  entries, intact chain);
- `test_f5_two_processes_cannot_both_open_the_holdout`;
- `test_f5_no_resume_close_or_record_while_an_execution_holds_the_lock` (then resume after
  the holder is killed);
- `test_f5_a_completed_execution_cannot_be_resumed`;
- `test_f5_a_torn_registry_line_is_refused_and_nothing_opens`;
- `test_f5_an_interrupted_lock_write_leaves_the_previous_lock`;
- `test_f5_a_crash_between_opening_and_start_can_only_be_closed`;
- `test_f5_the_lock_is_released_when_its_holder_dies`.

**Limits of these controls.** They protect the **supported workflow**: the CLI and the
library on one machine. They are not a security barrier. Anyone with access to the local
files can read the raw holdout data directly, or edit the registry. The hash chain and the
public `anchor` hashes make such an edit *detectable*, not impossible. Advisory locks also
bind only processes that use them. The protocol's integrity rests on the owner following
the documented procedure.

## Reproduction output

Before (a0c677c):

```text
F1  _pre_binding mentions the unit: False | registration_content binds a unit: False
F2  n_dates 415, non-overlapping at h=5: 83, estimated effective dates: 9506
    classify_hb1: {'outcome': 'SUPPORTED', 'underpowered': {'h1': False, 'h5': False}}
F3  sensitivity, availability, point accuracy, inside share, cost: absent from both
F4  index yield applied: False | calendar preflight: False | exclusion check: False
F5a lines 2, distinct seq 1, child errors [TamperError x4]; chain broken at entry 1
F5b child: OPENED | child: TamperError registry chain broken at entry 6
F5c lock write atomic: False
F5d torn line: JSONDecodeError
```

After (corrected):

```text
F1  _pre_binding mentions the unit: True | registration_content binds a unit: True
F2  by_horizon h5: INCONCLUSIVE; underpowered h5: True
    reading: "h = 1: supported (underpowered); h = 5: inconclusive (underpowered)"
F4  index yield applied: True | calendar preflight: True | exclusion check: True
F5a lines 100, distinct seq 100, child errors []; chain intact
F5b child: OPENED | child: HoldoutBusyError; holdout_open 1, execution_started 1
F5c lock write atomic: True
F5d torn line: TamperError "the registry's last entry is incomplete (an interrupted write)"
```

In the F2 "after" line, h = 1 also reads as underpowered because the reproduction's stub
test carried no power fields. Real tests get them from `power_of`. The F3 reproduction was
a source-text search, so the behaviour is established by the tests listed under F3.

## S6. The sensitivity threshold used the unfiltered rows: confirmed

**Defect.** `evaluate_holdout` classified the power of each S6 (SPY dividend sensitivity)
test with `_matched_benchmark_mean(runs[H]["rows"], ...)`, the mean over **all** rows. The
sensitivity test itself runs on the rows that remain after the lost-dividend windows are
excluded. When the exclusion removes rows, the economic threshold
(max(0.25, 0.10 × benchmark matched mean)) then came from a different sample than the test.

**Reproduction (synthetic, before the fix).** Seven SPY rows with a large benchmark loss
fall inside a lost-dividend window:

```text
S6 power uses the unfiltered rows: True
excluded SPY rows: 7
benchmark mean unfiltered 20.500, filtered 10.000
economic threshold used 2.050, should be 1.000
```

After the fix the same script prints `S6 power uses the unfiltered rows: False`.

**Fixed (S6 only).**
- `sensitivity_kept_rows(rows, spec, days, H)` applies the sensitivity analysis's own
  exclusion (`excluded_origins`, the same row filter as `run_sensitivity`).
- `classify_sensitivity_power` computes each test's benchmark mean from those kept,
  genuinely matched rows (`_matched_benchmark_mean`, unchanged), then applies the unchanged
  `power_of` rule. The weighting and the threshold rule are unchanged.
- The primary HB1/HB2 classification, the thresholds and the registered criteria are
  unchanged.

**Tests (`test_phase10b_corrective.py`):**
- `test_s6_threshold_uses_the_filtered_matched_rows`: exclusion changes the mean (20.5 to
  10.0) and the threshold (2.05 to 1.0);
- `test_s6_threshold_is_unchanged_when_no_row_is_removed`;
- `test_s6_filter_is_the_sensitivity_analysis_own_filter`: the kept rows equal
  `run_sensitivity`'s kept rows.

All figures above are synthetic.
