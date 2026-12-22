# Phase 5 corrective review: defects reproduced before fixing

Everything below was produced **on the code at PR #7 head 5cb9ebd** (before any correction), with
hand-written rows and synthetic inputs only. The WRDS column lists used for D1 and D2 are the
schema metadata printed by your `discover` run (no data rows). Each defect is now pinned by a
regression test that fails on the old code and passes on the corrected code.

## OptionMetrics adapter (scratch script, output verbatim)

```text
D1 option_info mapping vs WRDS: ['optionid']
D2 distribution mapping vs WRDS: ['record_d']
D3 null am_settlement on SPXW -> classified as ['PM'] excluded {}
D4 null ss_flag -> treated as standard: 1 {}
D5 symbol strike 4000 vs strike_price 4100 accepted: [4100.0]
D6 symbol C vs cp_flag P accepted: ['P']
D7 duplicate (optionid, date) with conflicting bids: 2 quotes kept
D8 two distributions on one ex-date -> ids ['SPY-2023-03-17-1', 'SPY-2023-03-17-1']
```

| id | defect | fix | regression test |
|---|---|---|---|
| D1 | `option_info` was mapped as keyed by `optionid`; WRDS `opinfd` is security-level (`secid, div_convention, exercise_style, am_set_flag`) | Option_Info joined on `secid`, cardinality checked (missing / ambiguous excluded); `optionid` kept from Option_Price | `test_mappings_match_the_users_wrds_schema`, `test_option_info_is_security_level_with_checked_cardinality` |
| D2 | `distribution.record_date` mapped to `record_d` | mapped to `record_date`; `seq_num`, `adj_factor`, `frequency`, `approx_flag` added | same as D1; `test_several_distributions_on_one_ex_date_keep_distinct_ids` |
| D3 | a null `am_settlement` was classified PM | per-series flag must be 0 or 1 and one of the root's listed settlements | `test_settlement_comes_from_the_series_and_is_never_defaulted` |
| D4 | a null `ss_flag` was read as standard | `ss_flag`, `cp_flag`, `contract_size`, `optionid` never defaulted | `test_flags_and_fields_are_never_defaulted` |
| D5/D6 | the symbol's strike and right were not compared with `strike_price` / `cp_flag` | symbol expiry, right and strike (x1000) must agree with the fields | `test_symbol_must_agree_with_its_fields` |
| D7 | two rows for one (optionid, date) were both kept | both excluded | `test_duplicate_optionid_date_rows_are_excluded` |
| D8 | two distributions on one ex-date shared one id | id includes `seq_num` | `test_several_distributions_on_one_ex_date_keep_distinct_ids` |

## Point-in-time availability (scratch script, output verbatim)

```text
P1 vendor row published_ts == observation time: True 2023-03-15 19:59:00+00:00
P2 OM row vintage_known: True (corrected WRDS vintage is not a historical vintage)
P3 OI available 2023-03-15 13:30:00+00:00 < row published 2023-03-16 13:30:00+00:00 : True
P4 OI / vendor_iv records inherit vintage_known=False: True True
```

| id | defect | fix | regression test |
|---|---|---|---|
| P1 | an IvyDB quote was available at its 15:59 observation time | `vendor_release`: available from the next session's open (observation time kept as `quote_ts`) | `test_vendor_rows_are_not_available_at_their_observation_time` |
| P2 | WRDS rows claimed a known vintage | `vintage_known=False` on every IvyDB row; the PIT view hides them unless a study opts in | same |
| P3 | open interest became available before the row carrying it | OI available at max(next open after oi_date, row availability) | same; `test_open_interest_available_from_the_next_session_open_across_a_holiday` (fixture corrected, rule documented) |
| P4 | OI and vendor-IV records did not inherit the row's vintage | they do | same |

## Acquisition pipeline (found by reading `scripts/wrds/optionmetrics_pull.py` at 5cb9ebd)

| defect | fix | regression test (`tests/integration/test_optionmetrics_acquisition.py`) |
|---|---|---|
| `discover` wrote `tables.json` before validating, and left it after a failure | only a clean run writes `discovery.json`; a failed run deletes stale manifests | `test_discovery_checks_every_annual_table_and_leaves_nothing_on_failure` |
| only the latest annual table of each dataset was described | every table the research years need is described; year coverage checked | same |
| later steps accepted any `tables.json` | manifest must be ok, match the column mapping, cover the years and be under 30 days old | `test_discovery_manifest_must_be_current` |
| `secids.json` was accepted unchecked | each secid must appear among the looked-up Security_Name candidates for its ticker | `test_secids_must_come_from_the_lookup` |
| `option_info` was queried without its date-free scope documented; `secids` used `SELECT *` | every query filtered by secid (except the market-wide zero curve), by date where dated, mapped columns only; scope documented per dataset | `test_every_query_is_filtered_and_scoped` |
| `sample` pulled no Security_Name and `full` pulled no Option_Info | one plan generator for both modes | `test_sample_and_full_share_dependencies_and_filters` |
| `estimate` counted option rows only | every part of the full request, auxiliary tables included, plus coverage per secid and year | `test_full_acquisition_is_bound_to_the_reviewed_specification` |
| `full` skipped any existing file, verified nothing, and could leave half-written files | temporary file + read-back + sha256 + rename; per-part manifest; resumable; unknown, stale or corrupted files refused | `test_download_is_verified_resumable_and_never_duplicated` |
| an empty `APPROVED_FULL` file approved the full download | approval binds the specification hash and the estimate file's hash | `test_full_acquisition_is_bound_to_the_reviewed_specification` |
| no licence check before downloading | `acquire_local` must be permitted in `data/licences.toml` (and `retain_until` set for full) | `test_acquisition_requires_documented_authorization` |
| one report mixed row-level issues (`issues_sample`, `dividend_issues`) with aggregates | `reports/local/` (row level) vs `reports/shareable/` (aggregates, scanned for identifiers) | `test_shareable_reports_refuse_identifiers`, `test_validation_passes_only_when_everything_required_is_present` |
| missing sample files or zero normalized quotes still produced a report | validation FAILS on missing / unverified files, zero quotes or underlying rows per ticker, unresolved Option_Info, unconfirmed zero-curve unit | `test_validation_fails_on_zero_rows_or_missing_files` |

## Numerical review (probe script, output verbatim)

```text
A1 bid > ask -> ('SUCCESS', (0.21809175618195206, 0.18189678238371906))
A2 NaN bid -> ('SUCCESS', (nan, 0.2036192076200275))
A3 negative bid -> ('SUCCESS', (0.0, 0.2036192076200275))
A4 error engine fails: SUCCESS engine_error nan sigma_unc 3.619665314685839e-10 diag {}
A5 T=1e-6 -> SUCCESS
A6 price NaN -> INVALID_INPUT
A7 price at upper bound K -> BRACKET_EXHAUSTED
S1 RawSVI(nan, 0.1, -0.3, 0, 0.2) -> RAISES ValueError SVI parameters must be finite
S1 RawSVI(0.01, -0.1, -0.3, 0, 0.2) -> RAISES ValueError need b >= 0, |rho| < 1, sigma > 0
S1 RawSVI(0.01, 0.1, 1.0, 0, 0.2) -> RAISES ValueError need b >= 0, |rho| < 1, sigma > 0
S1 RawSVI(0.01, 0.1, -0.3, 0, 0.0) -> RAISES ValueError need b >= 0, |rho| < 1, sigma > 0
S1 RawSVI(0.01, 0.1, -0.3, inf, 0.2) -> RAISES ValueError SVI parameters must be finite
S2 SSVI {'theta': (0.02, 0.01)} -> (False, False)
S2 SSVI {'theta': (0.01, nan)} -> (False, False)
S2 SSVI {'theta': (0.0, 0.01)} -> RAISES ValueError theta must be > 0
S2 SSVI {'rho': 1.0} -> RAISES ValueError |rho| < 1 required
S2 SSVI {'eta': -1.0} -> (True, True)
S2 SSVI {'gamma': 0.0} -> (False, True)
S2 SSVI {'gamma': 1.2} -> (False, True)
S2 SSVI {'t': (0.5, 0.25)} -> RAISES ValueError maturities must be strictly increasing
G1 power-law guarantee False (0.0, 4.060006794602314) max theta 30.0
G2 decreasing theta: guarantee.free = False calendar_monotone = False
I1 equal ATM variance build -> True
I1b equal ATM variance query -> RAISES ValueError ATM total variance must increase between slices for Lemma 5.1
I2 decreasing theta build -> True
I3 negative w slice build -> True
I3b NaN slice query -> RAISES ValueError The function value at x=1e-16 is NaN; solver cannot continue.
I4 tiny w deep OTM inversion -> [9.999999999999861e-05, 0.00010000000000007223, 0.0]
I5 OTM price below double precision -> (3.1495652845250222e-83, 0.0010000000000000018)
I6 interpolate where both slices underflow -> [0.00099754]
C1 crossed bid/ask IV -> 0.001
C2 NaN mid -> 0.009999999999999995
C3 T<=0 -> 0.0
C4 NaN quote in a fit -> RAISES ValueError Initial guess is outside of provided bounds
C5 two-point slice -> (True, {'a': 0.004894859007956797, 'b': 0.29879589322052086, 'rho': -0.8010584447349861, 'm': -0.27968816165008503, 'sigma': 0.08206380877597826})
C6 slice with mixed maturities -> [-0.2        -0.13333333 -0.06666667  0.        ]
C7 mixed observed / de-Americanized points in one slice -> False
```

| probe | finding | fix | regression test (`tests/unit/test_phase5_numerical_review.py`) |
|---|---|---|---|
| A1-A3 | crossed, NaN or negative bid/ask gave an inverted, NaN or zero interval with SUCCESS | no interval; the reason is recorded in `notes`; the mid inversion is unaffected | `test_invalid_bid_ask_edges_give_no_interval` |
| A4 | a failed error engine left engine error NaN but sigma uncertainty 3.6e-10 and SUCCESS | NOT_IDENTIFIABLE, uncertainty NaN, `numerically_identifiable=None`, root kept | `test_a_failed_error_engine_is_not_zero_engine_error` |
| S2 | SSVI accepted eta <= 0 (and reported a guarantee for eta = -1), gamma outside (0, 1), NaN theta | parameter domains validated per phi family | `test_ssvi_parameter_domains_are_validated` |
| I1-I3 | slice surfaces accepted equal or decreasing ATM variance, negative or NaN slices until queried | validated at construction on a grid; crossing slices refused | `test_slice_surfaces_are_validated_when_built` |
| I4 | an OTM price that underflowed to 0 was inverted to w = 0 | NotIdentifiableError | `test_an_underflowed_otm_price_is_not_inverted_to_zero_variance` (and the Phase 5 test that had pinned the zero now expects the refusal) |
| C1-C4 | calibration points accepted crossed IV bands, NaN mids, T <= 0; a NaN reached the optimiser | validated when built | `test_calibration_points_are_validated`, `test_engine_uncertainty_must_be_finite` |
| C5 | a two-quote raw SVI fit (five parameters) was reported as a success | refused below 5 quotes (quadratic 3, SSVI parameters + 1); every fit reports the optimiser message | `test_underdetermined_fits_are_refused_not_reported_as_success` |
| C6-C7 | a slice could mix maturities, and observed European with de-Americanized points | one maturity and one `price_kind` per slice; SSVI refuses mixed kinds | `test_slices_hold_one_maturity_and_one_price_kind` |

Checked and found correct (no change): A5 (T = 1e-6 inverts), A6 (NaN price is INVALID_INPUT),
A7 (a put priced at K is BRACKET_EXHAUSTED), S1 (raw SVI parameter checks), G1 (a power-law
guarantee is refused when a fitted theta leaves its range), G2 (decreasing theta has no
guarantee), I5 (a 3e-83 OTM price is still invertible), I6.
