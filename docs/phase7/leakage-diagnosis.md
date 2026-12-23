# Phase 7 leakage-check failure: diagnosis and consequences (SYNTHETIC)

## What was reported

The registered run (registrations EXP-7-SYN-H1/H5/H20, market seed 7) reported, for DGP `sv`
only:

| origin | L1 (future deleted) | L2 (future perturbed) | L6 (training-only fit) |
|---|---|---|---|
| 600 | **FAIL** at h = 1, 5, 20 | **FAIL** at h = 1, 5, 20 | pass |
| 900 | pass | pass | pass |

DGP `sticky_strike` passed every check at both origins and every horizon. The records are kept
unchanged in `docs/phase7/data/sv.json` and `sticky_strike.json`.

## What the registration says

Every registration lists the failure criterion *"INVALID: any leakage check fails or any target
enters the holdout (the results are then withdrawn, not reinterpreted)"*. That criterion was
met for DGP `sv`. **The registered `sv` results are therefore INVALID and withdrawn.** The
determination is logged in the hash-chained registry (`status` entries, seq 9–11,
`INVALID_FOR_DGP_SV`). The `sv` tables remain in `studies.md` for the record, labelled as
withdrawn; they are not evidence for anything. The `sticky_strike` results are unaffected:
their checks passed, and the Holm adjustment over the 18-hypothesis family is unchanged (the
p-values of the `sv` members still count in the family, which can only make the
`sticky_strike` adjustments conservative).

## Diagnosis

Defects were reproduced before being fixed. The script and its output are kept as
`docs/phase7/leakage/diag600.py.txt` and `diag600-output.txt`.

1. The same `sv` market (seed 7, the same draws), quoted only up to day 625, was regenerated.
   At origin 600 and h = 1, every method was forecast on the market and on its truncation at
   day 600 (the L1 construction), and the two were compared method by method.
2. For eight methods the arrays are identical under `np.array_equal`. For **PCA** and **VAR**
   `np.array_equal` returns **False**, while `np.array_equal(..., equal_nan=True)` returns
   **True**. Each contains 400 NaN entries, and the largest difference between finite
   entries is exactly 0. The observed IVs on days 0–600 are identical, NaN positions included.
3. Cause of the NaNs (`docs/phase7/leakage/nan_source.py.txt`): on day 600 the ETF surface
   could not be fitted, because fewer than two of its two expiries had three usable IVs. All
   21 nodes of the day-600 ETF grid are therefore NaN. PCA and VAR use that grid as their
   state, so their ETF draws at origin 600 are NaN. Origin 900 has an ETF surface, which is why
   it passed. DGP `sticky_strike` has no such day at either origin.
4. The check compared forecasts with plain `np.array_equal`, under which NaN ≠ NaN.
   **Identical forecasts were reported as a leak.** No forecast differed.

So the failure was a defect in the check, not a leak. That does not reinstate the registered
`sv` results (see above).

## Fix

- `forecast_eval.same_forecast`: equal shapes and `np.array_equal(..., equal_nan=True)`. NaN
  positions must coincide. `_same_diag` compares the L6 diagnostics NaN-aware and
  recursively.
- Regression test `test_the_leakage_comparator_treats_identical_nans_as_equal_and_nothing_else`.
  It confirms the old comparison rejects identical NaN arrays, and that the new one still
  rejects a 1e-15 change, a NaN in a new position, and a different shape. The existing test
  that a deliberately leaky method is detected still passes.

## Recheck (leakage checks only)

`scripts/phase7/leakage_recheck.py` regenerates both seed-7 markets and confirms that each
fingerprint equals the registered run's. It then reruns only the L1, L2 and L6 checks, at the
registered origins (600, 900) and horizons, with the corrected comparator. Output:
`docs/phase7/data/leakage_recheck.json`, which holds the registered and rechecked outcome
side by side; the table is rendered in `studies.md`. A first recheck on the diagnosis market
(origin 600, `sv`) is kept as `docs/phase7/leakage/recheck-sv-origin600-diagnosis-market.json`.

The recheck shows the check is now correct. It is not a substitute for a valid registered run.

## Replication (registered prospectively)

To obtain valid `sv` evidence without reinterpreting withdrawn results, a replication was
registered before any of its markets existed: EXP-7-SYN-R1-H1/H5/H20 (registry seq 6–8,
2026-12-23 04:03:44 UTC). Design, hypotheses, Holm family, metrics and origins are the same as
the original. Only two things differ: the market seed (11 instead of 7) and the corrected
comparator. Both DGPs are rerun, so the replication also tests whether the `sticky_strike`
findings survive fresh data. Results: `docs/phase7/data/replication/` and the verification
report.

## Related findings from the same investigation

- **R-7-19.** Observation counted a day as "no_surface" only when fewer than six usable IVs
  existed. Days on which `fit_surface` returned nothing were not counted. In the seed-7 `sv`
  market, 32 of days 0–625 had no ETF surface, but only 6 were counted. On such days the
  surface rules used frozen IV for that underlying. That fallback was recorded under the
  misleading key `numerical`. PCA and VAR produced no ETF forecast, so the target left the
  common set. A counter (`no_surface_fit`) was added. It changes counts only, and the
  replication reports it.
