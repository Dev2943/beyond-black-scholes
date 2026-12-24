# Phase 9 verification report: ML and hybrid forecasts against simple benchmarks (SYNTHETIC)

**Verdict: CONDITIONAL PASS. The framework is valid, and no ML or hybrid method is
promoted.**
- Every leakage check and every ML audit passed.
- The registered experiments ran exactly as registered.
- No candidate meets the registered promotion rule (S9).

That is a finding, not a failure of the phase.

> **Synthetic markets only.** Two simulated P-worlds; nothing here is market data and no
> real-market superiority is claimed. No WRDS data was accessed and no credentials were
> used.

**Branch:** `phase-9`, from main at d3bc5e5 (PR #11 merged under the owner's conditions).
The PR #12 corrective review (§8) was completed and approved for merging once its gates
passed. Phase 10 preparation is on a separate branch.

## 1. Deliverables (approval §10)

| # | deliverable | where |
|---|---|---|
| 1 | Phase 8 corrective patch and conditional merge | PR #11 merged at d3bc5e5; `docs/phase8/review-pr11.md`, `docs/phase8/verification-report.md` §10–§11 |
| 2 | Mathematical and experimental specification | `specification.md` (reconciled with roadmap row 9 and REQ-L10) |
| 3 | Source-verification register | `sources.md` (S9-1 verified bibliographically; the rest are open tasks; no claim rests on them) |
| 4 | Synthetic implementation | `amopt.forecasting.learners`, `features`, `arch_ml` (nine methods); `amopt.validation.ml_audit`; the evaluator's direct-price path; `real_research` with the ML audit |
| 5 | Registered comparisons | `configs/phase9/EXP-9-SYN-H{1,5,20}.toml`, registered 19:20:36–19:21:00 UTC on 2026-12-23, before any seed-29 market existed (`registry.jsonl`) |
| 6 | Reproducible evaluations and limitations | `scripts/phase9/experiments.py`, `scripts/phase9/promotion.py`, `data/`, `studies.md`; §5 below |
| 7 | Local WRDS workflow | `real-data.md`: the dry run, estimates, real smoke test, registered workflow, aggregate-only outputs |
| 8 | Tests and genuine CI | `tests/integration/test_phase9.py` (11); §7 |
| 9 | Roadmap and risk register | `docs/roadmap.md` row 9; `risk-register.md` R-9-01..R-9-13 |
| 10 | Open PR and this report | §7 |

## 2. Validity

- **Leakage:** L1 (future deleted), L2 (future perturbed) and L6 (training-only fit) passed
  for all 14 configured methods at origins 600 and 900, at h = 1, 5 and 20, in both
  worlds, with no method untestable.
- **ML audit:** L3, L4, L5, L7, L8 and L9 passed for all nine ML methods at the same origins.
- **Wrapped markets:** the tests also pass L1/L2/L6 for the ML methods on a market with a
  day-varying rate and a realized dividend calendar (the PR #11 review wrappers).
- **Fits:** no ML fit failed on any fold, and no origin or target entered the sealed holdout.
- **Order of work:**
  1. the code was committed (b161dc4) before registration;
  2. the dry run (seed 98) ran after registration and printed no performance number;
  3. the benchmarks were fixed from EXP-8-SYN before any Phase 9 market existed.
- **One registration problem, caught by the governance check:** the first H5/H20 files used
  the h = 1 HAC lag and bootstrap block. Registration refused them. They were corrected to
  h − 1 and max(3h, 5) (as in Phase 8) and registered before any market existed; H1 was
  unaffected.

## 3. Primary results (CRPS per half-spread, candidate minus benchmark; negative = candidate better; Holm over 42 per horizon)

**h = 1:**
- Holm-rejected improvements exist only against **probabilistic persistence**:
  - `sv`: ml_resid_ridge −0.137, ml_ens −0.134, ml_resid_gbdt −0.123, ml_direct_quad −0.114;
  - `sticky_strike`: ml_resid_ridge −0.191, ml_resid_gbdt −0.183.
- **No candidate beats frozen IV or GARCH anywhere.** The residual models come closest:
  - `sv`: +0.008 against frozen IV and −0.022 against GARCH, neither significant;
  - `sticky_strike`: +0.009 against frozen IV, not significant.
- In `sticky_strike`, the direct, state and pooled models are significantly WORSE than all
  three benchmarks (+0.17 to +0.63).

**h = 5:**
- The residual models beat probabilistic persistence in `sv` (−0.74 and −0.78, Holm).
  Every comparison against frozen IV or GARCH is positive, many of them significant (direct
  models +1.1 to +1.4 in `sv`, about +9 to +11 in `sticky_strike`).

**h = 20 (provisional):** every candidate is worse; only a few differences are significant.

**Promotion rule S9 (`data/promotion.json`):** no candidate qualifies. The best, the two
residual models, beat 3 of the 12 required comparisons, all against persistence.

## 4. Reading

- **Repricing through the validated engines matters more than the learner.**
  - Frozen IV plus a learned implied-volatility change, repriced by the engines, is well
    calibrated (80% coverage 0.78–0.81) and close to frozen IV, but not better.
  - Learning the price change directly discards the spot-delta structure that the engines
    supply. In `sticky_strike` this costs a great deal.
- **Calibration:** the direct models are under-dispersed at h = 5 (80% coverage 0.69–0.73)
  and fail S9 on calibration as well. The state model's coverage is 0.75–0.80.
- **Constraints (S6):** unconstrained direct draws violate the partial (origin-known) bounds in 1.6–1.8%
  of draws at h = 1 and 4.7–8.7% at h = 5 (counted, not clipped). The registered
  projection (`ml_direct_gbdt_c`) improves CRPS slightly (−0.02 to −0.12, Holm-rejected at
  h = 1 in both worlds and at h = 5 in `sv`), so where a direct model is shown at all, a
  labelled projection is better than none.
- **Ablations (S2):**
  - modelling the scale helps: without it, `sv` at h = 1 is +0.27 worse (Holm);
  - pooling helps against its own members (ml_ens against ridge and GBDT, −0.025 to −0.21
    where significant);
  - nonlinearity adds little: GBDT against ridge is significant only in `sticky_strike` at
    h = 1 (−0.05), and residual GBDT against residual ridge is never significant.
- **Neural networks:** the condition recorded in the specification (§4) is not met:
  flexible learners show little structure beyond ridge, and no ridge-based model beats the
  benchmarks. A network is not justified by this evidence.
- **Interpretability (S8):** the residual GBDT's main splits are the 5-day change of the
  surface level, realized volatility (5, 21, 63 days) and the own IV, which is consistent
  with volatility mean reversion. The direct ridge model's largest coefficients are on the
  call flag, the 1-day surface change, delta and the relative spread.
- **Against the strongest G method (S3):** where significant, the candidates are worse than
  g_lsc_boot.

## 5. Limitations

1. Synthetic only: two worlds and one seed (29). Promotion on synthetic data would have been
   necessary, never sufficient.
2. The feature set, learners and hyperparameters are fixed. Other choices could do better;
   testing them needs new registrations (R-9-02).
3. The location-scale residual pool assumes exchangeability within the inner validation
   block. Under serial dependence, coverage is an empirical property, not a guarantee
   (R-9-03).
4. Volume and open interest are absent from the synthetic markets and are not fabricated.
   Their value can only be tested on real data.
5. Sources S9-2..S9-8 are unread (`sources.md`).
6. Inference limits from Phase 2V apply (Holm FWER 6.1%; DM size about 0.07 at h = 1);
   h = 20 is provisional.
7. Real-data compute figures are estimates until the real smoke step measures them.

## 6. Cost (dry run and registered run)

- **Total run:** about 87 minutes per world, of which market generation took 40 minutes.
  Evaluation took 14–18 minutes per primary horizon, with leakage checks and audits.
- **Peak memory:** 1.46–1.49 GiB per world process.
- **ML fits:** seconds per fold; per-method fit and forecast times are in `studies.md`.
  Every candidate's forecast time is within 20× frozen IV's.

## 7. CI and PR

- **Local gate:** ruff, format and mypy --strict clean (177 files); 1213 passed (default),
  107 (`-m reference`), 27 (`-m benchmark`).
- **CI:** recorded in the PR once the runs finish (Python 3.12 and 3.13).
- **PR #12** (`phase-9` → `main`): merged under the owner's conditional approval once the §8 gates passed.

## 8. PR #12 corrective review (owner's approval of 2026-12-23)

The external audit of PR #12 at fc35d1f raised findings A to E. Every finding was
**reproduced on fc35d1f before it was corrected**. The reproduction is in
`review-pr12/reproduction-on-fc35d1f.txt`; the findings and fixes are in `review-pr12.md`.
Each finding has a targeted regression test in `tests/integration/test_pr12_review.py`.

| | finding | correction |
|---|---|---|
| A | the leakage and ML audit could pass with nothing checked (empty origins, missing diagnostics, names taken as evidence) | strict audit: missing diagnostics fail. Point-in-time reads are verified at runtime: training reads are guarded (`GuardedObs`), feature reads are bounded (`_AtOrBefore`) and draws record their latest read. Correlation is supplementary only. Every evaluated fold is audited. Optional volume and open-interest features raise an error |
| B | registrations and the runtime could disagree | the `[runtime]` section and `validate_runtime` / `check_binding`: hypotheses, pairs, styles, horizons, inference settings, code, lock, seeds, vintage and input fingerprints must agree. Duplicates are rejected. Untestable members stay in the family. VALID requires every mandatory check to have run and passed |
| C | workflow inconsistencies | `price_provenance = "observed_market"`; one real-data entry point (`scripts/real/research.py`) and one report layout; smoke documentation matches the fitted methods; validated registration drafts; an explicit owner authorization entry before any real evaluation |
| D | real-data conventions | the validated adapters are reused for spots, dividends, the zero curve and index yields. Adjusted contracts, non-100 multipliers and exercise mismatches are excluded and counted |
| E | bounds | the partial put bound is K for American and K·exp(−rτ) for European, tested with negative rates. It is described as partial and never as arbitrage enforcement. There is no clipping outside the registered constrained variant |

**Unchanged outputs:** on the original seed, the corrected code reproduces the ML forecasts
and statuses bit-identically (22 of 22 method–origin pairs checked). The original EXP-9
registrations are regenerated byte-identically.

**One diagnostic note:** the summed "latest read minus origin" diagnostic in these outputs
is a sum of non-positive values, so only its sign is informative. The audit relies only on
the sign. Phase 10 merges the diagnostic by maximum.

**Prospective replication EXP-9-SYN-R1** (seed 31; `studies-r1.md`, `data/r1/`):
- registered before any seed-31 market existed;
- VALID at every horizon in both worlds (all leakage checks and ML audits passed, every
  evaluated fold audited);
- **no candidate promoted.**

Against the original seed:
- no ML candidate is Holm-significantly better than frozen IV or GARCH in any world or
  horizon, in either run;
- every candidate win is against probabilistic persistence (8 in the original, 7 in R1);
- the residual models win against persistence at h = 1 in both worlds in both runs;
- pair-level verdicts agree on 49 of 84 primary pairs, so individual verdicts depend on the
  seed and only the overall conclusion replicates.

**Phase 9's conclusions stand:** no ML model qualifies, and none was added or tuned to
change that.

**Gates (final head of `phase-9`):**
- local: ruff, format and mypy --strict clean (181 files); 1246 passed (default), 107
  (`-m reference`), 27 (`-m benchmark`);
- CI on Python 3.12 and 3.13: recorded in PR #12 from the job logs.
