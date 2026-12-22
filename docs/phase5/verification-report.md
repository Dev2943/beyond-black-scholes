# Phase 5 verification report: volatility surfaces and calibration

**Verdict: CONDITIONAL PASS** (unchanged after the corrective review below).

Every Phase 5 component (5A–5F) is implemented, tested and studied on synthetic data with known
parameters, and the three pre-registered primary hypotheses pass. The verdict is conditional
for three reasons:

1. **No real option data has been processed.** The WRDS account is approved, but no query has
   run. Acquisition runs on your machine; the steps are in `docs/phase5/optionmetrics.md`.
2. **The OptionMetrics adapter follows the IvyDB reference manual, not the WRDS data
   dictionary** (it needs a login and was not read). It has not seen a real WRDS response.
3. Several findings limit how the methods should be used. They are reported below, not
   tuned away:
   - de-Americanization error under misspecification;
   - Lemma 5.1 wing error across wide maturity gaps;
   - constrained SSVI on a jump smile;
   - three capped SVI fits.

Nothing here is evidence about markets, and nothing claims forecasting performance. Calibration
results belong only to the `calibration_fit` and `held_out_pricing` tracks.

Branch `phase-5`, stacked on `phase-4` (PR #6). The Phase 4 review-3 fix (parity grouping) is
a separate commit on `phase-4` (f72ec3a), as you asked.

## Data actually used

| kind | what | committed? |
|---|---|---|
| **Observed market data** | **none** | – |
| Vendor data (OptionMetrics) | **none downloaded** | – |
| Synthetic | SSVI and Merton smiles, FD/tree American prices, variance-time trees (`scripts/phase5/studies.py`, root seed 20261222) | summaries and per-case rows in `docs/phase5/data/` |

## Deliverables

| # | deliverable | where |
|---|---|---|
| 1 | Phase 4 grouping patch and tests (separate commit, PR #6) | `validation/comparative.py` `ParityGroup`; `tests/integration/test_phase4_parity_groups.py` (7 tests, mixed SPX/SPXW/XSP); R-4-13 |
| 2 | OptionMetrics instructions and adapter | `docs/phase5/optionmetrics.md`; `data/adapters/optionmetrics.py`, `optionmetrics_sql.py`; `scripts/wrds/`; ADR-0022; 15 tests |
| 3 | American IV | `pricing/american_iv.py`; `tests/unit/test_phase5_american_iv.py`; QuantLib reference test |
| 4 | De-Americanization | `calibration/deamericanize.py`; study S2; ADR-0023 |
| 5 | SVI/SSVI calibration | `volsurface/svi.py`, `ssvi.py`; `calibration/objectives.py`, `svi_fit.py`; studies S3, S4 |
| 6 | Static-arbitrage validation | `volsurface/arbitrage.py`; exact wing and analytic guarantees; S3 counts |
| 7 | Reproducible studies | `scripts/phase5/studies.py` → `docs/phase5/data/*.json`; `scripts/phase5/report.py` → `docs/phase5/studies.md`; registrations `configs/phase5/EXP-5-SYN-00{1,2,3}.toml` |
| 8 | ADRs, math spec, risk register | ADR-0022/0023/0024; `docs/phase5/math-spec.md`; `docs/phase5/risk-register.md` (R-5-01 … R-5-20) |
| 9 | CI run IDs | below |
| 10 | This report | – |

Also: `volsurface/interpolate.py` (Lemma 5.1 in OTM form, refusing extrapolation);
`volsurface/snapshot.py` (`SurfaceSnapshot`, one per exercise style); and
`validation/synthetic_surfaces.py` (Merton truth) together with
`validation/american_truth.py` (variance-time tree).

## Results (synthetic; full tables in `docs/phase5/studies.md`)

**Pre-registration.** The three registrations were written and registered in the hash-chained
registry before any study ran. Each run checks that they are unchanged: sha256 `dc7ead00bef9`,
`7cdb76253c57` and `95c025cad468`. They were not amended.

| registration | hypothesis | result |
|---|---|---|
| EXP-5-SYN-001 H1 | American IV round trip ≤ 1e-6 | **PASS**: max 2.4e-8 over 111 SUCCESS inversions |
| EXP-5-SYN-001 H2 | correct specification: \|European-equivalent error\| ≤ 3 × engine error + 1e-3 | **PASS**: worst ratio 0.16 over 17 cases |
| EXP-5-SYN-001 H3 (exploratory) | misspecified σ(t): error > 10% of EEP | **supported**: up to 97% of the EEP |
| EXP-5-SYN-002 H1 | penalised SVI beats the quadratic benchmark in sample | **PASS** on both truths at every noise level |
| EXP-5-SYN-002 H2 | no grid butterfly violations for penalised SVI and constrained SSVI | **PASS**: 0 of 110 such fits (88 SVI slices, 22 SSVI surfaces) |
| EXP-5-SYN-002 H3 (exploratory) | the constraints cost fit | **supported**: small for SVI; large for SSVI on Merton |
| EXP-5-SYN-003 H1 | penalised SVI beats quadratic on held-out strikes | **PASS**: 0.17 vs 0.33 vol points (Merton), 0.09 vs 0.65 (SSVI) |
| EXP-5-SYN-003 H2 (exploratory) | Lemma 5.1 held-out expiry within 2× in-sample error | **not supported** (see below) |

**A. American IV.**
- 120 cases: 111 SUCCESS, 7 NOT_IDENTIFIABLE and 2 BOUNDARY_SOLUTION.
  - The NOT_IDENTIFIABLE cases are deep ITM puts at intrinsic value; each reports its interval
    of consistent σ, which contains the true σ.
- The FD200-vs-FD400 truth error fell inside twice the reported σ uncertainty in every
  SUCCESS case.
- Median cost: 35 engine evaluations.
- QuantLib reference (four cases):
  - FD and LR inversions of QuantLib's 800×800 FD price recover σ within the propagated
    engine error.
  - QuantLib's own `impliedVolatility` reprices with its default-grid FD engine, not the one
    set on the option, so its IV is off by up to 2.1e-4. This was measured and recorded, not
    treated as truth.

**B. De-Americanization (H-ARCH-1).**
- **Correct specification:** the European-equivalent price is within 0.003 of the true
  European price in every case. Factors: dividends (none, 2% yield, cash 1 or 2), T from 0.1
  to 1, K/S from 0.8 to 1.2, r from 0 to 8%, σ from 0.15 to 0.5, and put or call.
- **Misspecification:** σ(t) rising from 0.15 to 0.35 or falling from 0.35 to 0.15, with the
  same total variance. The error is −76% to −97% of the true EEP for rising σ and +34% to +47%
  for falling σ.
- **The central finding:** de-Americanization is model-dependent in exactly the place it is
  used. Its outputs are labelled model counterfactuals.
- **Engine choice:** FD, LR and CRR agree to about 2e-3. BAW misses by up to 0.077
  (0.71 vol points).

**C/D/E. Surfaces, arbitrage and calibration.**
- **Recovery:** on the SSVI truth, constrained SSVI recovers ρ, η and γ with
  sd(ρ) = 0.0014–0.0029 across noise draws. Penalised SVI is exact without noise.
- **On the Merton truth (misspecified for both):**
  - truth RMSE: penalised SVI 0.16 vol points; free SSVI 0.23; constrained SSVI 1.43;
    quadratic 0.35; flat 4.1;
  - the SSVI guarantee binds (γ ≤ ½). Free SSVI fits γ ≈ 0.93, which is outside the
    guaranteed region in every fit, yet shows no grid violations.
- **Arbitrage, before and after:**
  - Free SVI: no butterfly grid violations here, but calendar crossings up to 0.025 in total
    variance.
  - Penalised SVI: zero butterfly and zero calendar grid violations, at a fit cost below
    0.02 vol points.
  - Quadratic smiles: butterfly violations in 11 of 44 Merton fits.
- **Sparse and illiquid quotes:**
  - With 5 strikes per slice, penalised SVI degrades from 0.17 to 0.31 vol points (Merton).
  - With ×5 wing spreads and 10% outliers, free SVI produced butterfly violations in 6 of 40
    fits; penalised SVI in none.
- **Runtime and failures:** penalised SVI takes a median of 0.14–0.22 s per slice and at most
  3.3 s. 3 of 44 Merton fits (1 at noise 1, 2 at noise 2) reached the evaluation cap and are counted as failures.

**Held-out expiry.**
- Lemma 5.1 interpolation from T = 0.25 to 1.0 misses T = 0.5 by about 2.7 vol points RMSE,
  even from the exact truth slices. It is arbitrage-free but averages prices, and that
  overweights the wider slice in the wings.
- SSVI's θ interpolation does far better: 0.19 vol points on the SSVI truth and 1.4 on
  Merton.
- This is a property of the method across wide gaps (R-5-09). Real chains have weekly
  expiries.

**F. European and American surfaces.**
- The SPX-like European surface is built directly. The SPY-like American surface is built from
  de-Americanized OTM quotes and names its treatment in the `SurfaceSnapshot`.
- On the sticky-strike construction, de-Americanized Black IV matches the true European
  Black IV to 5.7e-5 (OTM).
- **The substitutions the code refuses:**
  - BSM on spot, ignoring the dividend: errors up to 4.2 vol points (OTM) and 38 (ITM);
  - Black on the correct forward, ignoring only early exercise: up to 1.8 vol points (OTM)
    and 35 (ITM).
- The American inverter refuses European contracts (the control).

## Defects found by the studies and fixed

The first full study run exposed the three defects below. Each fix came with a regression test
before the reported run, and no registration changed (also in the header of `studies.md`).

1. **Calendar penalty.** The penalised SVI calendar penalty was a scalar and left crossings up
   to 7e-4. It now has one residual per grid point.
2. **American inverter floor.** `american_implied_vol` returned NON_CONVERGENCE when LR was an
   invalid lattice at σ = 1e-3. The floor is now raised to the engine's first valid σ and
   reported.
3. **Script bug.** The study script ignored q in one Black IV. It now uses the exact forward.

Also fixed during development, before the first complete run: the penalised SVI multi-start
had skipped its default start.

## Gate results (local, before push)

| gate | result |
|---|---|
| ruff check / format check | clean |
| mypy --strict (src, tests; 128 files) | clean |
| pytest default | 959 passed (Phase 4: 882); the default run includes the reference tests |
| pytest -m reference | 85 passed (81) |
| pytest -m benchmark | 27 passed (27); benchmark values unchanged |
| layering test | passes (`volsurface` imports only `pricing`; `calibration` only `pricing` and `volsurface`) |
| Phase 2 regression baseline | unchanged (in the default suite) |

No tolerance was loosened and no test was removed. One de-Americanization test tolerance was
set to 1e-4 when the test was written, because the root's xtol is 1e-7; the justification is in
the test.

CI: see the addendum below, which records the remote runs.

## Preserved Phase 2V limitations

- The Holm FWER of 0.061 is still not accepted as validated.
- Phase 5's hypotheses are descriptive thresholds, so no inferential test is used.
- The Bartlett and block-length rules are unchanged.

## What needs you

1. **Run the WRDS steps on your machine** (`docs/phase5/optionmetrics.md`): `discover`,
   `secids`, `estimate`, `sample`, `validate`. Then send me the two generated reports. They
   are aggregates and contain no rows.
2. **Confirm three things:**
   - the SPY, SPX and XSP secids;
   - XSP coverage and its AM/PM flags;
   - the zero-curve unit.
3. **Give your graduation date** for `retain_until`, and **say whether** derived aggregates
   (summary statistics, fitted-parameter series) may be committed to this public repository.
   Until then, nothing derived from WRDS is committed.
4. **Merge PRs #4, #5 and #6 in order** (instructions in each PR). This PR stacks on #6.
5. **Review Phase 5.** I have stopped here and will not begin Phase 6 without your approval.

## Addendum: remote CI (genuine GitHub Actions runs on commit 9b3f0ff)

| run | event | Python 3.12.3 | Python 3.13.14 |
|---|---|---|---|
| 51171134500 | push (`phase-5`) | 959 default, 85 reference, 27 benchmark passed | 959 / 85 / 27 passed |
| 51171173384 | pull_request (#7) | 959 / 85 / 27 passed | 959 / 85 / 27 passed |

The job logs were read for these counts and for the interpreter assertion ("expected Python
3.1x; running 3.1x.y"). This addendum is a documentation-only commit on top of 9b3f0ff.

## Corrective review (2026-12-22, after PRs #4–#6 were merged)

**Repository.**
- `main` was merged into `phase-5` with a merge commit (b5edf47). No history was rewritten,
  and the content was unchanged.
- PR #7 now targets `main` and is **not merged**.
- Every defect below was reproduced on the old code first. The outputs are in
  `docs/phase5/review/reproductions.md`, and each defect is pinned by a regression test.

**OptionMetrics adapter** (your WRDS discovery output):
- **Option_Info** is security-level (`secid, div_convention, exercise_style,
  am_set_flag`). It joins on `secid` with checked cardinality: missing or ambiguous rows are
  excluded and counted. `optionid` stays the persistent id, from Option_Price.
- **Distribution** uses `record_date`; `seq_num` keeps distributions on one ex-date apart.
- **Settlement** comes from each series' `am_settlement`, never defaulted:
  - SPX AM, SPXW PM, SPY PM;
  - XSP AM or PM by series (listed both ways historically);
  - `am_set_flag` is never used to classify a series.
- **Symbol checks.** Each symbol's expiry, right and strike (×1000) must match the fields.
- **Exclusions.** Null or unknown flags, duplicates, negative prices and missing contract
  sizes are excluded with reasons.

**Acquisition.**
- The discovery manifest must be successful and current, and covers every annual table.
- Secids are checked against the lookup.
- Every query is filtered, and its scope is documented.
- Sample and full use one plan.
- The estimate covers the full request.
- Acquisition needs a licence authorization, and the full download a specification-bound
  approval.
- Downloads are hashed, resumable and verified.
- Reports are split into local and shareable.
- Validation is strict.
- 12 failure-injection tests run against a fake WRDS.

**Point in time.**
- **Availability.** IvyDB rows are available from the next session's open, not at their 15:59
  observation. A 15:59 origin sees neither that day's quotes nor its 16:00 close (tested).
- **Vintage.** Rows carry `vintage_known=False` (corrected WRDS vintage) and are hidden unless
  a study opts in.
- **Open interest** is never available before its row. The Phase 4 OI test fixture was
  corrected for this stricter rule, and the rule is documented.
- **Leakage suite.** Phase 2V L1–L9 was rerun: 40 tests passed, every injected leak detected.

**Numerical review.**
- **American IV:** crossed, NaN or negative bid and ask give no interval, with the reason
  recorded. A failed error engine gives NOT_IDENTIFIABLE, not a silent zero engine error.
- **SSVI** parameter domains are validated per φ family. Previously η = −1 was accepted and
  reported as arbitrage-free.
- **Slice surfaces** are validated when built: equal or decreasing ATM variance, negative or NaN
  slices, and crossing slices are refused.
- **Underflowed OTM prices** raise NotIdentifiableError instead of returning w = 0. A Phase 5
  test had pinned the zero; it now expects the refusal.
- **Calibration points** are validated. Underdetermined fits are refused: a two-quote SVI had
  been reported as a success. Every fit reports the optimiser message.
- **Price kinds.** A slice holds one maturity and one price kind (`european` or
  `deamericanized`).
- **Model dependence.** De-Americanized results state the model they depend on.

**Phase 5 studies after the fixes.**
- The full rerun reproduced every reported number exactly. A comparison of all five output
  files showed zero differences outside timing fields.
- The committed study outputs are therefore unchanged.

**Gates (local).**

| suite | result |
|---|---|
| ruff, ruff format, mypy --strict | clean (132 files) |
| default | 996 passed, up from 959 |
| reference | 85 passed |
| property | 36 passed |
| benchmark | 27 passed, values unchanged |

Remote CI is recorded in the next addendum.

**Not done, and why.**
- No WRDS rows were downloaded or processed: that step runs on your machine (commands in
  `docs/phase5/optionmetrics.md`).
- The acquisition controls have only been tested against a fake WRDS.
- No list of "previously outstanding independent audit findings" was attached to this request,
  so the review covered the items you listed. If ChatGPT's audit has further findings, send them
  and they will be reproduced first in the same way.

**Failed or unmet acceptance criteria.**
- The real-data acceptance for Phase 5 is not met: no sample has been validated.
- The exploratory EXP-5-SYN-003 H2 is still not supported (the Lemma 5.1 wing error,
  R-5-09).
- No code acceptance criterion fails.


## Addendum: remote CI for the corrective review (commit 7678569)

| run | event | Python 3.12.3 | Python 3.13.14 |
|---|---|---|---|
| [51188664753](https://github.com/Dev2943/beyond-black-scholes/actions/runs/51188664753) | push (`phase-5`) | 996 default, 85 reference, 27 benchmark passed; ruff and mypy clean | same |
| [51188674533](https://github.com/Dev2943/beyond-black-scholes/actions/runs/51188674533) | pull_request (#7, base `main`) | same | same |

The counts and the interpreter assertion lines ("expected Python 3.1x; running 3.1x.y") were
read from the job logs. Property tests run inside the default suite in CI. This addendum is a
documentation-only commit on top of 7678569.

## Second review (2026-12-22): four findings on PR #7

You confirmed two things: the corrected discovery validated all 60 required tables for
2015–2025, and the WRDS terms allow local academic research and publication of derived research
results. ChatGPT reported four remaining findings. Each is fixed and has a regression test in
`tests/integration/test_optionmetrics_acquisition.py`.

| # | finding | fix | test |
|---|---|---|---|
| 1 | the full approval was bound to the estimate only | `approve` and `full` require the specification, its estimate, the **current** discovery manifest and a **PASS** validation record. The record stores the sample manifest's hash, and the sample must still verify. A failed validation deletes any earlier record | `test_approval_requires_a_passing_sample_validation`, `test_approval_follows_the_current_discovery_and_the_validated_sample`, `test_full_acquisition_is_bound_to_the_reviewed_specification` |
| 2 | validation could pass when the screen rejected every quote | FAIL when a ticker has normalized quotes but none accepted by the quality screen; accepted counts are in the shareable summary | `test_validation_fails_when_the_screen_rejects_every_quote` |
| 3 | the authorization statement named "the subset described in estimate.json" before that file existed | the statement is generic (local research downloads), and the specification is approved separately, after estimate and validation | `test_the_authorization_is_generic_and_precedes_any_specification` |
| 4 | the personal authorization edited the tracked public register | it is written to the git-ignored `data/wrds/authorization.json` (name, date, statement hash, retention deadline). The register records only the dataset terms you confirmed: `acquire_local`, `research`, `publish_aggregates`; never `redistribute` or `commit_to_git` | `test_personal_authorization_is_local_and_the_register_is_not_edited`, `test_the_repository_register_records_dataset_terms_only` |

The retention deadline is still pending, and the full download refuses until it is set.
The remote CI for this commit is recorded in the PR.

