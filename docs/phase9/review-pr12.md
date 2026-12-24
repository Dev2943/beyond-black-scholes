# PR #12 audit corrections (Phase 9): findings, reproductions, fixes

Audit received 2026-12-23 ("Phase 9 Corrective Review and Phase 10 Preparation", §3),
against PR #12 at fc35d1f (CI run 51444495366). Every finding was reproduced on a clean
fc35d1f checkout before any fix: script `review-pr12/repro_script.txt`, output
`review-pr12/reproduction-on-fc35d1f.txt`. Regression tests are in
`tests/integration/test_pr12_review.py` unless stated otherwise.

**Nothing here touched real data.** No WRDS connection, credentials or licensed data.

## Summary

| | finding | reproduced on fc35d1f | fix |
|---|---|---|---|
| A1 | empty `leakage_origins` gave VALID | yes: status VALID with an ML method configured | at least 2 distinct origins inside the evaluation period, checked before evaluation; VALID only if every mandatory check RAN and PASSED |
| A2 | missing diagnostics defaulted to success | yes: no correlation or training-end diagnostics, all_pass True | `ml_audit` fails every control whose evidence is absent (`missing:<key>`) |
| A3 | a future feature passed the audit | yes: a training feature equal to the spot at s + h passed (correlation 0.195) | runtime guards: feature computation for origin s reads only days ≤ s (observations and an origin-truncated `History`); training reads are guarded at the cutoff and recorded; draw reads are recorded; lookahead becomes an explicit failure |
| A4 | audits used reconstructed demonstration fits | yes (by inspection) | `evaluate` audits every evaluated fold (`fold_audit`) |
| A5 | optional volume / OI unguarded | yes: built with no as-of check | disabled: `origin_features` refuses them; the audit requires none |
| B1 | duplicate or missing hypotheses accepted | yes: P41 twice, P42 missing passed `validate()` | duplicate ids rejected; `runtime_spec.validate_runtime` maps every primary hypothesis to exactly one structured comparison |
| B2 | no binding to code, lock, seeds, vintage | yes: `RunSpec` had none | `[runtime]` binds `code_sha256`, `lock_sha256`, `dataset_vintage`, seeds, input fingerprints; `check_binding` refuses any difference |
| C1 | documented `"observed"` rejected by the validator | yes (at validation and registration) | the drafts and docs use `observed_market`; a test checks the workflow doc |
| C2 | Phase 8 / 9 registry and report paths disagree | yes | one workflow: `scripts/real/research.py`, `artifacts/real/registry.jsonl`, `data/wrds/reports/{local,shareable}/<experiment>/` |
| C3 | smoke docs vs methods fitted | yes: doc said G methods, none fitted | smoke fits every implemented method (protocol-v2, G and ML) |
| C4 | no complete registration templates | — | `real_registration.draft` writes validated H1/H5 drafts; `register` and `authorize` commands |
| D1 | entry point's own dividend rules | yes: kept 3 of 4 rows the adapter excludes | supporting inputs through `optionmetrics.normalize_*` (`real_inputs`) |
| D2 | negative close as `abs(close)` | yes | adapter rule: bid/ask mid only when low/high carry them, else no spot |
| D3 | adjusted contracts could enter | yes | `contract_exclusion`: adjusted, non-standard multiplier, exercise mismatch (counted) |
| D4 | exercise style never checked | yes (by inspection) | as D3 |
| E1 | partial bounds described as model-free | yes | documented as partial (origin-known), conditional on the frozen curve, not arbitrage enforcement; `partial_put_bound` tested under negative rates |

## A. Runtime evidence, not declarations

The leak in A3 is the important case. The leaked feature read day s + h, which lies inside
the training window (s + h ≤ cutoff). L1/L2, which delete or perturb data after the cutoff,
cannot see it, and neither could a correlation threshold (0.195). Only runtime knowledge of
which day each feature computation read can. Now:

- `arch_ml._AtOrBefore`: the accessor a feature computation for origin s receives. Any day
  after s raises `LookaheadError`, and the latest day read is cached with the features.
  Features also receive `History(data, s)`, so spot, rate and dividend reads after s raise
  too. `feature_max_offset` (≤ 0) is a fit diagnostic.
- `forecast_eval.GuardedObs`: the training observations of every fit. Any day after the
  cutoff raises, and `fit_max_obs_day` is recorded for every method.
- `_forecast_origin`: every method's latest read at draw time is recorded
  (`max_obs_read_minus_origin`). A lookahead is an ERROR status and is counted, never a
  crash and never silent.
- `ml_audit`:
  - L7 needs the access evidence; correlation is supplementary (≥ 0.999 still flags an
    affine copy of the target);
  - L8 needs both the declared training end and the recorded reads;
  - L9 needs every feature in the registry with a derived source;
  - L3 needs the optional features absent.

**Effect on forecasts: none.** On a synthetic market, a clean fc35d1f checkout and the
corrected code give bit-identical forecasts and statuses for persistence_dist, frozen_iv and
all nine ML methods at two origins (22 of 22). The guards only refuse what never happened
in the registered runs.

## B. Registration-to-runtime consistency

`amopt.validation.runtime_spec`:
- `validate_runtime` checks a registration's `[runtime]` section against its hypotheses:
  - one comparison per primary hypothesis, and no comparison without one;
  - the benchmark method agrees with the hypothesis's benchmark id;
  - methods are supported and configured;
  - no duplicates;
  - styles allowed by `exercise_styles`; horizons equal to the splits;
  - n_draws ≥ 50.
- `check_binding` compares code, lock, vintage, seeds and inputs with what the run
  actually uses.

Real runs and the Phase 9 replication read their comparisons from the registration. The
registered family is kept whole: an untestable comparison stays in it with p = 1.

**EXP-9-SYN (preserved).** Its registrations predate `[runtime]`. Their comparisons were
defined in code (`PAIRS`), and the hypothesis statements are generated from the same loop
(`make_configs.py`). The generator still reproduces the registered files byte for byte, so
the code and registration agree, but nothing enforced it. The replication enforces it.

## C. One real-data workflow

`docs/real-data/workflow.md` replaces the Phase 8 and Phase 9 instructions (both pages now
carry a superseded banner, and the old script exits with a pointer). Every real
registration is generated, validated, registered, then authorized by the owner. Evaluation
refuses anything else.

## D. Conventions through the validated adapters

`amopt.forecasting.real_inputs.supporting_inputs` reads the downloaded parts through
`normalize_security_prices`, `normalize_distributions`, `normalize_zero_curve` and
`normalize_vendor_analytics`. Corrected:
- dividends without a declaration date are now excluded (the approved rule); the Phase 8
  convention "known from the ex-date" is withdrawn;
- approx-flagged and non-USD dividends are excluded;
- special cash dividends are kept;
- a negative close is no longer read as `abs(close)`;
- the curve unit is explicit.

`real_data.contract_exclusion` applies the contract conventions in the panel. Persistent
identity, retrieval of targets by identity, settlement and availability timestamps were
already corrected in PR #11 and remain tested.

## E. Partial bounds

Phase 9 specification §2.1 now distinguishes partial bounds (non-negativity; a put's upper
bound under the frozen origin curve, above K for European puts when r < 0) from the full
scenario-dependent bounds, which are not imposed. `partial_put_bound` is tested at r < 0
and r > 0; the constrained variant is tested under a negative rate. No registered result
was clipped or re-tuned.

## Effect on the registered Phase 9 experiments

- **Forecasts and scores:** unchanged (A: bit-identical; B and C: configuration; D: real
  data only; E: wording). The EXP-9-SYN results and conclusion stand.
- **Audit outputs:** changed. EXP-9-SYN's ML audit was the separately reconstructed
  origin audit. Its pass is weaker evidence than the corrected per-fold runtime audit.
- **Prospective replication EXP-9-SYN-R1** (seed 31; same design, hypotheses, thresholds
  and benchmarks), registered before its markets existed, with `[runtime]` bound to the
  corrected code and lock. Results: `data/r1/` and the verification report.
