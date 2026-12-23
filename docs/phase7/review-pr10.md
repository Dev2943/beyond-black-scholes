# Phase 7: corrections after the external review of PR #10 (at a80eecf)

Each finding was reproduced on a80eecf before it was fixed. The probe and its output are kept
as `review-pr10/probe_a80eecf.py.txt` and `review-pr10/reproduction-on-a80eecf.txt`. The
regression tests are in `tests/integration/test_pr10_review.py` (15 tests); the existing Phase 7
tests were updated to the new semantics. No existing record was changed:
- the registered seed-7 run (its `sv` results withdrawn), the seed-11 replication and every
  registry entry are kept as they were;
- their tables stay in `studies.md` and `replication-studies.md`;
- they were computed under **protocol v1** and reproduce at their own commits (EXP-7-SYN-H* at
  953e702, EXP-7-SYN-R1-H* at a80eecf).

The corrected evaluation is **protocol v2**. Its evidence comes only from a new replication
registered before its markets existed (EXP-7-SYN-R2-H1/H5/H20, seed 13; §6).

## A. Leakage checks

| | v1 (a80eecf) | v2 |
|---|---|---|
| method sets | not compared; a method that failed in both runs was simply absent and the check **passed** (reproduced: `all_pass = True` with a method that cannot be fitted) | the fitted set and the fit-failure messages must match; a configured method forecast in neither run is **untestable**, and the check fails |
| target identities | not compared | the (contract, origin, horizon) list must match |
| availability and failures | not compared | per-target statuses and the failure counters must match |
| values | NaN-aware since the Phase 7 fix | unchanged (NaN positions must coincide) |
| training information and fitted state | L6 compared the diagnostics dictionaries only | a sha256 fingerprint of everything each fitted method holds (training windows, parameters, residuals, the training panel, diagnostics) must match in L1, L2 and L6 |

**Adversarial regression tests.** Each of the following must fail the check; the honest method
beside it must still pass:
- a method that cannot be fitted in either run (untestable);
- a method that fits only when the future exists;
- one whose fitted state stores the future while its forecasts are identical;
- one whose NaN pattern depends on the future;
- one whose fallback labels depend on the future;
- a universe that depends on the future.

## B. Availability and selection bias

**v1:** every method, the baselines included, was scored only on the targets that **every**
method forecast. The failures of PCA and VAR therefore chose the sample of persistence and
frozen IV: seed-7 `sv`, h = 1, kept 44,353 of 44,866 targets.

**v2:**
- **The universe is fixed before any method runs:** contracts quoted two-sided at t, expiring
  after t + h, with the target quoted two-sided at t + h. The universe no longer requires the
  contract's own IV.
- **Every method has a status for every eligible target:** genuine, fallback, missing input,
  numerical, abstain, error, not fitted.
- **Availability reported per method:** eligible, attempted, successful (= genuine), each
  failure kind, coverage (genuine; genuine or fallback).
- **Performance reported three ways:** on each method's own genuine forecasts; with its
  fallbacks; and on the common sample. Every DM test uses matched targets on which BOTH methods
  are genuine.

## C. Fallbacks

**v1:** when a day had no fitted surface, the sticky rules (and the methods built on
sticky-moneyness) silently used frozen IV and reported the result as their own forecast. The
only trace was a count under the misleading key `numerical` (reproduced: 740 such target-draws
at one origin, and no per-target label).

**v2:**
- **Labels:** such a target is labelled **fallback**. Where frozen IV itself is unavailable,
  the target is **missing input**. PCA and VAR have no fallback, because today's grid is their
  state: their target is missing input.
- **Evidence:** primary tests use genuine forecasts only. The "with fallback" view is a
  secondary test, and a fallback is never evidence for the surface model.

## D. Fair baselines

- **Frozen IV no longer depends on surface estimation.** In v1 its bootstrap windows required a
  complete surface grid at both ends for every underlying, although it never reads a surface.
  Reproduced: one day without a surface removed two of its training windows.
  - Under v2's `returns_only` policy, the frozen and sticky rules, GARCH and HAR-RV use every
    window of training returns.
  - Historical joint simulation, PCA and VAR, which do read the grid at the windows, still need
    complete grids.
- **Persistence is a point forecast.** In v1 its "CRPS" was its absolute error, compared with
  full predictive distributions. In v2 it appears in the point-loss columns only (absolute
  error of the median, squared error of the mean, share inside the bid-ask quote).
- **Probabilistic persistence (`persistence_dist`)** is the CRPS benchmark of frozen IV:
  - today's mid plus h-day changes of **training** mids, measured in half-spreads;
  - grouped by exercise style, moneyness and maturity (pooled below 30 changes), floored at
    zero;
  - training only means origins s with s + h ≤ the fit cutoff. A test confirms that perturbing
    everything after the cutoff leaves its fitted state unchanged.

## E. Statistics

- **The Holm family is preserved.** A test that cannot be computed keeps its place with p = 1.
  Reproduced in v1: `[0.01, 0.02, NaN]` was adjusted as a family of two.
- **Calibration:**
  - PIT deciles and empirical 50/80/95% coverage per probabilistic method, with sample sizes;
  - mean 80% interval width in half-spreads.
- **Sample sizes** are reported per test: matched targets, dates, and the effective number of
  dates, n·var / long-run variance at the DM lag.
- **Sticky-delta is not a separate hypothesis in v2.** It equals sticky-moneyness in this
  parametrisation (proof in the verification report, §4.1), so v2 drops it. The registered
  v1 results keep it as registered, with the redundancy disclosed. A genuinely distinct
  sticky-delta rule (delta on forward moneyness, or with today's maturity) is a Phase 8 item.
- **Records are preserved.** The withdrawn experiment and every earlier record are unchanged.
  The new replication was registered before its markets existed, and no failed experiment is
  reinterpreted.

## 6. Replication under protocol v2 (EXP-7-SYN-R2)

**Registration and records.** Registered 2026-12-23 08:10:43 UTC (registry seq 15–17), before
any seed-13 market existed. The first execution computed everything, then crashed while
writing its outputs: a `git stash -u` during the run had removed its still-empty output
directory, so no result reached disk. Its log, which shows only the leakage pass/fail lines and
target counts, is kept in `r2-records/first-execution-crashed-at-write.log`. The run was
repeated with the code and registration unchanged; it is deterministic and reproduced the
same counts. Results: `data/r2/`; tables: `r2-studies.md`.

**Validity.** Every L1, L2 and L6 check passed, for every configured method, at origins 600
and 900, at h = 1, 5 and 20, in both worlds. No method was untestable, none failed to fit,
and no target entered the holdout.

**Availability, `sv` at h = 1** (46,001 eligible targets; the other cells are in
`r2-studies.md`):
- frozen IV: genuine on 42,801; missing input on 3,200 (own IV not identifiable);
- sticky rules, historical joint, GARCH and HAR-RV: genuine on 45,227, fallback on 496,
  missing input on 278;
- PCA and VAR: genuine on 45,227, missing input on 774 (no surface state).

**Primary results** (matched genuine targets; CRPS per half-spread; Holm over the
16-member family; negative = candidate better):

| comparison | `sv` h = 1 | `sv` h = 5 | `sticky_strike` h = 1 | `sticky_strike` h = 5 |
|---|---|---|---|---|
| frozen IV − probabilistic persistence | **−0.150** (4e-13) | **−0.628** (1e-5) | **−0.139** (2e-12) | **−0.587** (1e-4) |
| sticky-strike − frozen | **+0.085** (≈0) | **+0.046** (5e-7) | **−0.006** (0.041) | −0.011 (0.82) |
| sticky-moneyness − frozen | **+0.175** (≈0) | **+0.292** (≈0) | **+0.018** (2e-8) | +0.046 (0.071) |
| historical joint − frozen | **+0.118** (5e-9) | **+0.366** (3e-10) | **−0.069** (0.005) | **−0.295** (0.002) |
| GARCH − frozen | **+0.080** (0.005) | −0.080 (0.82) | −0.048 (0.21) | −0.275 (0.067) |
| PCA − frozen | **+0.187** (≈0) | **+0.380** (5e-4) | +0.004 (0.89) | −0.489 (0.071) |
| VAR − frozen | **+0.270** (≈0) | **+0.679** (2e-4) | +0.025 (0.74) | −0.273 (0.56) |
| HAR-RV − frozen | −0.054 (0.21) | +0.132 (0.82) | −0.063 (0.069) | −0.272 (0.11) |

At h = 20 (provisional):
- frozen IV beats probabilistic persistence in `sv` (Holm 0.0085);
- sticky-strike beats frozen IV in `sticky_strike` (−0.267, Holm 0.001);
- nothing else is rejected.

**Effective numbers of dates:** 748 at h = 1, about 150–500 at h = 5 and about 40–115 at
h = 20, against 748, 740 and 169 test dates.

**Secondary results:**
- **Point losses:** frozen IV and probabilistic persistence both beat point persistence on
  the absolute error of the median, in both worlds and at both horizons (p < 1e-10).
- **With fallbacks** (never evidence): every sign is unchanged. HAR-RV against frozen IV in
  `sv` at h = 1 moves to −0.069 (unadjusted p 0.015; its primary test has Holm 0.21).
- **Calibration:**
  - in `sv` at h = 1, the 95% intervals cover 88–94%;
  - in `sticky_strike` they are too narrow for every method: 95% intervals cover 82–93%,
    and 80% intervals 63–73% at h = 5;
  - the PIT deciles are not uniform (tables in `r2-studies.md`).
  - Probabilistic persistence is among the best calibrated, yet it loses to frozen IV on
    matched targets everywhere (P1).

**What protocol v2 changes in the reading:**
1. Frozen IV beats a FAIR probabilistic persistence benchmark everywhere at h = 1 and 5. The
   v1 finding survives without the point-mass handicap.
2. In the `sv` world no surface rule beats frozen IV on matched genuine targets; most are
   significantly worse. HAR-RV's v1 advantage (seed 11) is not significant here.
3. In the `sticky_strike` world, historical joint simulation beats frozen IV at h = 1 and 5.
   Sticky-strike does so at h = 1 (barely) and h = 20, but not at h = 5, unlike both v1 seeds.

Effects of a few hundredths of a half-spread still change between seeds and protocols.
