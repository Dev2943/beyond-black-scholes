# Phase 7 verification report: forecasting benchmarks under P (SYNTHETIC)

**Verdict: CONDITIONAL PASS** (conditions in §9).

> **Update after the external review of PR #10 (§11).** The evaluation was corrected to
> protocol v2: fixed universe; per-target statuses; matched genuine targets; fallbacks
> separated; a fair probabilistic persistence benchmark; full-state leakage checks; a Holm
> family that keeps untestable members. A prospectively registered replication (seed 13)
> passed every leakage check. §5–§6 are protocol-v1 results. They are kept unchanged, but
> their baselines were scored on samples chosen by the other methods' failures (R-7-22).
> §11 supersedes their reading.

Phase 7 delivers the forecasting framework under P, for European and American options:
- one repricing engine shared by every method;
- ten methods;
- registered walk-forward evaluation with leakage checks and a sealed holdout.

It runs on two synthetic worlds only. The registered run's `sv` results are **withdrawn**: a
registered leakage check failed. That failure was traced to a defect in the check, not to a
leak, but the registration does not allow the results to be reinstated (§3). The prospectively
registered replication (seed 11) passes every check for both worlds. Its main findings:
1. **Frozen IV beats persistence** by a wide margin in both worlds, at every horizon, in every
   valid run.
2. **The framework discriminates in the expected direction.** In the sticky-strike world,
   sticky-strike beats frozen IV at h = 5 and h = 20 in both seeds.
3. **In the stochastic-volatility world, no smile rule beats frozen IV.** Sticky-strike,
   sticky-moneyness, historical joint simulation, PCA and VAR are significantly *worse* at
   h = 1. HAR-RV is the only method that is better at h = 1 (Holm p 0.035).
4. **Most small effects do not replicate across seeds** (§6). They are read as
   seed-dependent, not as findings.

> **Synthetic markets only.** Every number in this report comes from two simulated P-worlds.
> The results show whether the methods and the evaluation can tell dynamics apart. They say
> nothing about real-market forecasting performance, and no real-market superiority is
> claimed. No WRDS data was accessed or used in Phase 7.

**Branch:** `phase-7`, cut from main at 4fe08ae (the merged Phase 6 corrections). It is kept
separate from the data-pipeline work in PR #9.

## 1. Deliverables

| # | deliverable | where |
|---|---|---|
| 1 | Mathematical specification and source status | `specification.md` (methods, repricing, DGPs, metrics, governance); `sources.md` S7-1..S7-9 (seven not read: open verification tasks) |
| 2 | Implementation and tests | `amopt.forecasting` (`measures`, `surface`, `american_table`, `timeseries`, `engine`, `methods`); `amopt.validation.synthetic_market`, `forecast_eval`; `tests/unit/test_phase7_forecasting.py`, `tests/integration/test_phase7_evaluation.py` |
| 3 | Registered protocols | `configs/phase7/EXP-7-SYN-H{1,5,20}.toml` (registered 2026-12-23 02:33:54 UTC, before any result); replication `EXP-7-SYN-R1-H{1,5,20}.toml` (registered 04:03:44 UTC, before its markets existed); hash chain copied to `docs/phase7/registry.jsonl` |
| 4 | Reproducible synthetic experiments | `scripts/phase7/experiments.py` (and `--replication`), `scripts/phase7/leakage_recheck.py`, `scripts/phase7/report.py`; market fingerprints in `data/meta.json` and `data/replication/meta.json` |
| 5 | Comparative tables | `studies.md` (registered run, `sv` withdrawn), `replication-studies.md` |
| 6 | Limitations | §8 |
| 7 | Risk register and roadmap | `risk-register.md` R-7-01..R-7-20; `docs/roadmap.md` Phase 7 row |
| 8 | CI | §10 |
| 9 | Phase 7 PR | §10 (open, not merged) |
| 10 | This report | — |

## 2. What was built

- **P/Q separation.** Every method is a P-measure scenario generator for (spot, implied
  volatility). `measures.require_p` refuses Q objects, so no Phase 6 risk-neutral model can be
  passed off as a forecast (ADR-0027).
- **One repricing engine.** Every method's scenarios are priced by the same code at the
  target date:
  - European contracts: Black-Scholes with the index's continuous yield;
  - American contracts: dividend-aware tables. Each table has an fd1d grid per σ node
    (8 log-spaced nodes in [0.05, 1.2]) centred on the strike, so it carries no information
    from after the origin, and uses the dividend schedule known at the origin.
  - Table error against a fine FD reference: max 0.0105, p90 0.0064. Median 0.020–0.022
    half-spreads on the EEP study's American mids.
- **The same information for every method.** History is a point-in-time view that raises
  `LookaheadError`. Every method sees the same:
  - targets, origins and horizons;
  - random streams (the generator is seeded by (seed, h, t));
  - dividend rule: declared amounts exact; undeclared scheduled ex-dates at the last
    declared amount.
- **Methods:**
  - persistence (today's mid);
  - frozen IV (today's own IV, reprices time decay and spot);
  - sticky-strike, sticky-moneyness, sticky-delta;
  - historical joint simulation (bootstrapped joint windows of return and grid change);
  - GARCH(1,1) QMLE with filtered historical simulation;
  - PCA of log-IV grid changes with AR(1) scores;
  - VAR on (return, PC scores) where BIC and stability justify it;
  - HAR-RV: log, direct h-step. It refuses any realized-volatility input whose provenance is
    not `intraday`; the synthetic markets simulate 78 intraday steps a day, and no intraday
    observation is fabricated for real data.
- **Evaluation:**
  - walk-forward with purge and embargo (21 days);
  - the last 250 days of each market sealed as the holdout: generated, never an origin or a
    target, and not opened;
  - metrics on common targets only: CRPS, MAE and RMSE per half-spread, 80% and 95%
    coverage, point inside bid-ask; strata by style, call/put, ex-dividend in horizon and
    maturity;
  - two-sided Diebold-Mariano tests with the HLN correction, rectangular HAC lag
    ⌈h/step⌉ − 1, and Holm over the 18-hypothesis family of each horizon;
  - leakage checks L1 (future deleted), L2 (future perturbed) and L6 (training-only fit).
    A deliberately leaky method is detected in the integration test.

## 3. The registered run (seed 7) and the leakage failure

The registered run completed. It reported **L1 and L2 FAIL for DGP `sv` at origin 600**, at
every horizon. All other checks passed, including every check for DGP `sticky_strike`.

- **Cause** (`leakage-diagnosis.md`): a defect in the check, not a leak. Forecasts were
  compared with `np.array_equal`, under which NaN ≠ NaN. On day 600 the ETF surface could not
  be fitted, so PCA and VAR had NaN ETF draws. Their forecasts on the full and truncated
  markets were identical, NaN positions included, with zero difference between finite
  entries.
- **Fix:** a NaN-aware comparator, with a regression test that it still rejects any
  difference.
- **Recheck:** the leakage checks alone were rerun on the regenerated markets, whose
  fingerprints match the registered run. They pass everywhere (`data/leakage_recheck.json`).
- **Consequence, as registered:** the failure criterion reads *"INVALID: any leakage check
  fails … (the results are then withdrawn, not reinterpreted)"*. **The `sv` results of
  EXP-7-SYN-H1/H5/H20 are therefore withdrawn.** The determination is logged in the registry
  (status entries, seq 9–11). Their tables stay in `studies.md`, labelled, for the record
  only. The recheck shows the check is now correct; it does not reinstate them.
- **Valid `sv` evidence** comes only from the replication EXP-7-SYN-R1. It was registered
  before its markets were generated. Its design is identical; only the market seed (11) and
  the corrected comparator differ (§6).

## 4. Findings about the design itself

1. **Sticky-delta is identical to sticky-moneyness in this implementation.** Both rules index
   the surface by m = ln(K/S)/√τ, and sticky-delta keeps today's d1 for the scenario:
   d1′ = −m′/σ′ + ½σ′√τ′, with σ′ = σ_t(m*, τ′) and d1_t(m*) evaluated on the same surface at
   the same τ′. Equating the two d1 values with σ′ = σ_t(m*, τ′) gives −m′/σ′ = −m*/σ′, so
   m* = m′ for every draw. The implementation's inner iteration returns m′ in one step from
   its start.
   - The tables agree to the last printed digit. The few "non-convergences" counted for
     sticky-delta (for example 33 extra at `sv`, h = 1) leave every number unchanged.
   - Hypothesis P4 therefore repeats P3. It stays in the family as registered, which makes
     Holm slightly conservative (R-7-20).
   - A real difference needs a different definition, for example delta on forward
     moneyness, or today's maturity in d1. That is a matter for a future registration.
2. **DGP A was mis-described.** The specification called the `sv` world "sticky-moneyness by
   construction". It is not: the Heston variance state moves with returns (ρ = −0.7), so the
   smile at fixed K/S moves after a spot move. Sticky-moneyness is in fact worse than frozen IV
   there. The specification, risk register (R-7-02) and ADR-0027 are corrected with dated
   notes. No registered hypothesis depended on the wording.
3. **Surface-fit failures were undercounted, and the fallback was mislabelled** (R-7-19).
   Days on which the two-expiry ETF surface could not be fitted were not counted: 32 of days
   0–625 in seed-7 `sv`, against 6 counted. On those days the surface rules used frozen IV for
   the ETF, which the counters filed under `numerical`, and PCA/VAR produced no ETF forecast.
   Comparisons on such days are partly frozen against frozen, which biases differences
   towards zero. A counter now records them; the replication reports it.
4. **Table clamping.** Scenario volatilities or spots outside an American table's range are
   clamped, and the clamping is counted. At h = 5 this affects roughly 0.6% (sticky-strike,
   DGP `sticky_strike`) to 2.5% (historical joint, `sv`) of American target-draws. These are
   approximate shares, because the denominator uses common-target counts. It is a numerical approximation
   shared by every method that produces such draws.

## 5. Valid results of the registered run: DGP `sticky_strike` (seed 7)

CRPS per half-spread on common targets; mean difference = candidate − benchmark (negative:
candidate better); Holm over the 18-hypothesis family.

| h | comparison | mean diff | p (Holm) | reject at 5% |
|---|---|---|---|---|
| 1 | frozen IV − persistence | −1.989 | 5.9e-130 | yes |
| 1 | historical joint − frozen | −0.038 | 0.004 | yes |
| 1 | sticky-moneyness (= sticky-delta) − frozen | +0.027 | < 1e-300 | yes (worse) |
| 1 | sticky-strike, GARCH, PCA, VAR, HAR − frozen | −0.001..+0.068 | ≥ 0.058 | no |
| 5 | frozen IV − persistence | −7.582 | 1.9e-54 | yes |
| 5 | sticky-strike − frozen | −0.021 | 0.020 | yes |
| 5 | sticky-moneyness (= sticky-delta) − frozen | +0.048 | 0.0015 | yes (worse) |
| 5 | the others − frozen | | 1 | no |
| 20 (provisional) | frozen IV − persistence | −35.6 | 8.5e-18 | yes |
| 20 (provisional) | sticky-strike − frozen | −0.441 | 1.1e-09 | yes |
| 20 (provisional) | the others − frozen | | ≥ 0.15 | no |

Reading:
- Frozen IV beats persistence by a wide margin at every horizon. Repricing time decay and
  spot at an unchanged IV matters far more than any smile rule.
- In the world that is sticky-strike between resets, sticky-strike is the only rule that
  beats frozen IV at h = 5 and h = 20, and sticky-moneyness is significantly worse. The
  framework discriminates in the direction the DGP implies.
- The effects of the smile rules are small (hundredths of a half-spread at h ≤ 5) next to the
  persistence gap.

## 6. Replication EXP-7-SYN-R1 (seed 11, registered before its markets existed)

All L1, L2 and L6 checks pass for both DGPs at origins 600 and 900 and at every horizon. No
fit failed. Full tables are in `replication-studies.md`. Observation found ETF surface-fit
failures (the newly counted `no_surface_fit`) on 56 days in each market (5.6% of the
observed days). On those days the surface rules use frozen IV for the ETF (§4.3).

Mean CRPS difference per half-spread (candidate − frozen IV; first row: frozen IV −
persistence) and Holm-adjusted p; **bold** = rejected at 5%:

| comparison | `sv` h = 1 | `sv` h = 5 | `sv` h = 20 (prov.) | `sticky_strike` h = 1 | `sticky_strike` h = 5 | `sticky_strike` h = 20 (prov.) |
|---|---|---|---|---|---|---|
| frozen IV − persistence | **−1.776** (1e-137) | **−6.181** (5e-48) | **−26.17** (6e-16) | **−1.718** (5e-120) | **−6.255** (1e-34) | **−24.33** (4e-11) |
| sticky-strike | **+0.064** (≈0) | **+0.044** (6e-4) | −0.173 (0.69) | +0.007 (0.051) | **−0.032** (5e-5) | **−0.309** (8e-8) |
| sticky-moneyness = sticky-delta | **+0.145** (≈0) | **+0.248** (≈0) | +0.276 (0.84) | **+0.023** (3e-15) | +0.017 (0.52) | **−0.206** (5e-4) |
| historical joint | **+0.053** (1.5e-4) | **+0.136** (0.005) | **+0.809** (7e-4) | −0.003 (0.83) | **−0.126** (0.016) | −0.058 (0.84) |
| GARCH | +0.037 (0.27) | −0.192 (0.44) | **−1.268** (0.020) | −0.047 (0.061) | **−0.402** (0.013) | **−1.698** (0.005) |
| PCA | **+0.150** (4e-13) | +0.217 (0.099) | +0.673 (0.43) | **+0.073** (0.002) | −0.049 (0.52) | +0.919 (0.84) |
| VAR | **+0.215** (≈0) | **+0.378** (0.004) | +0.689 (0.69) | **+0.119** (1e-5) | +0.151 (0.52) | +1.469 (0.63) |
| HAR-RV | **−0.089** (0.035) | −0.455 (0.11) | −1.322 (0.84) | **−0.116** (2e-6) | **−0.508** (0.001) | −1.454 (0.51) |

("≈0" means the p-value is below double precision.)

**What replicates** across the two valid `sticky_strike` runs (seed 7 in §5, seed 11 here):
- frozen IV beats persistence, everywhere;
- sticky-strike beats frozen IV at h = 5 and h = 20;
- sticky-moneyness is worse than frozen IV at h = 1.

**What does not replicate:**
- the seed-7 advantage of historical joint simulation at h = 1 (seed 11: −0.003, p 0.83);
- seed 11's advantages of HAR-RV at h = 1 and 5, and of GARCH at h = 5. In seed 7 these
  were not significant;
- the significance of sticky-moneyness at h = 5 (seed 7 worse, seed 11 not significant)
  and at h = 20 (better in both seeds, significant only in seed 11);
- historical joint at h = 5 and GARCH at h = 20 (better in both seeds, significant only in
  seed 11).

Rejections that appear in one seed only are reported as found, but they are not findings. With
about 745 dates, effects of a few hundredths of a half-spread become significant, and a
different realised path of the same DGP can reverse them.

For `sv` there is a single valid run, so no `sv` finding has been replicated yet. It shows
that sticky rules and the grid-dynamics models (PCA, VAR, historical joint) add error at
short horizons when the smile moves with a leverage-driven variance state. The
volatility-forecast scalings (GARCH, HAR-RV) are neutral to better.

## 7. Early-exercise premium and dividends

Both legs are FD under matched inputs (nx 201, nt 80); full tables in `studies.md`. The
premium is reported in half-spreads, and synthetic counterfactual Europeans are kept
separate from listed prices.

- **Calls on the dividend-paying ETF:**
  - zero when no dividend falls before expiry;
  - median 0.09–0.55 half-spreads, p90 up to 1.06, when one does.
- **ETF puts:** median 0.01–0.28, p90 up to 0.92.
- **Counterfactual American values on the European index:**
  - calls: about zero (≤ 5e-11). With a continuous yield of 1.5%, early exercise of a call
    is optimal only far in the money, and these strikes are near the money and short-dated;
  - puts: median 0.07–0.25, p90 up to 1.07. These are synthetic counterfactuals, not
    tradeable prices.
- **Table error** of the American mids: median 0.02 half-spreads, p90 0.07–0.09. That is well
  below the premium wherever the premium is material.

## 8. Limitations

1. **Synthetic only.** Two DGPs, one parameter set each. Results on real options are
   unknown. The WRDS sample has five days and is not a forecasting sample.
2. **The registered `sv` results are withdrawn** (§3). Valid `sv` evidence comes from one
   replication seed.
3. **Inference limits carried over from Phase 2V:**
   - the Holm FWER was measured at 6.1%, not validated at 5%;
   - DM size is 0.068 at h = 1;
   - h = 20 is provisional: every 5th origin, about 169 dates;
   - with 18 hypotheses and about 745 dates (h = 1, 5), very small mean differences become
     significant;
     significance is not economic relevance (no economic threshold is used).
4. **Redundant hypothesis.** P4 repeats P3 (§4.1).
5. **Fallback days** (§4.3) bias some comparisons towards zero. This is stronger in `sv`,
   whose ETF surface fails more often.
6. **American repricing** uses interpolated tables (§4.4 clamping; table error above). Every
   method shares it, but absolute American errors include it.
7. **Pre-registration disclosure (R-7-17).** Engineering runs on a separate market (DGP
   `sticky_strike`, seed 3, 420 days, h = 5) printed six methods' CRPS summaries before the
   registration (21:12–21:32 local time; registry 21:33). The registered family is every
   method against the same two benchmarks, two-sided, with no thresholds, so nothing in it
   could be selected from those numbers.
8. **Sources:** seven of nine are not read (`sources.md`). The implementations are checked by
   recovery on simulated data, not against the papers.
9. **No dual bound or 2D Heston FD** (Phase 6 postponements). Phase 7 does not depend on them.

10. **Protocol-v1 baselines** (§5–§6) were scored on targets selected by other methods'
    availability. Protocol v2 (§11) corrects this for the new evidence only.
11. **Interval calibration:** intervals are too narrow in the `sticky_strike` world (R2).

## 9. Why CONDITIONAL

- everything is synthetic;
- the registered `sv` results are withdrawn, and their replacement rests on a single
  replication seed;
- three design findings (§4.1–4.3) should be addressed in the next registration rather than
  patched into this one;
- seven sources are unread.

A PASS would need registered evaluation on real data under the same protocol, which is
outside Phase 7 and waits for the owner's approval of the next phase.

## 10. CI and PR

- **PR #10** (`phase-7` → `main`): open, **not merged**. Phase 8 has not started.
- **CI on a476760.** Both runs succeeded. Each job ran on Python 3.12.3 and 3.13.14, and
  each log shows:
  - mypy: "no issues found in 158 source files";
  - pytest: 1135 passed (default), 107 passed (`-m reference`), 27 passed (`-m benchmark`).

  | event | run ID |
  |---|---|
  | push | 51256773550 |
  | pull_request | 51256823979 |

- The local gate gave the same counts before pushing.

**After the PR #10 review corrections (3871747):**
- local gate: 1183 passed (default), 107 (`-m reference`), 27 (`-m benchmark`); ruff, format
  and mypy --strict clean on 166 files;
- CI: push 51311297177, pull request 51311303209. Both succeeded on Python 3.12.3 and 3.13.14
  with the same counts, read from the job logs.

## 11. Corrections after the external review of PR #10, and EXP-7-SYN-R2 (protocol v2)

The findings, their reproduction on a80eecf, the fixes, the 15 adversarial and regression
tests, and the full R2 results are in `review-pr10.md`; the tables are in `r2-studies.md`.
In brief:

- **Validity:** every L1/L2/L6 check passed for every configured method at every origin and
  horizon in both worlds; nothing was untestable, nothing failed to fit.
- **Robust across seeds 7, 11 and 13 and both protocols:** frozen IV beats persistence. Under
  v2 the comparison is with a fair probabilistic persistence benchmark fitted on training
  data only.
- **`sv` world:** no surface rule beats frozen IV on matched genuine targets at h = 1 or 5.
  Sticky-strike, sticky-moneyness, historical joint, PCA and VAR are significantly worse.
- **`sticky_strike` world:** historical joint simulation beats frozen IV at h = 1 and 5;
  sticky-strike does at h = 1 and h = 20.
- **Calibration:** intervals are too narrow in the `sticky_strike` world for every method.
- **Strongest validated Phase 7 benchmark** by the pre-registered rule: **garch** (the lowest
  mean CRPS on its own genuine sample over both worlds at h = 1 and 5). It is carried into
  Phase 8. On matched targets it is not significantly better than frozen IV anywhere.
- **Records:** R2's first execution crashed while writing outputs (a `git stash -u` during
  the run removed its output directory). It was rerun unchanged and reproduced the same
  counts; the crashed log is kept.
