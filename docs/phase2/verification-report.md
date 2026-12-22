# Phase 2 verification report — numerical validation

Branch `phase-2` (from `main` at 1ed5ca7, where PR #3 / Phase 1D was merged).

All Phase 2 inputs and outputs are **synthetic numerical cases**. No market data was used,
purchased or fabricated, and no forecasting performance is claimed. Phase 2V was **not
started**.

## 1. Audit-correction results (Phase 1D patch, review 2, before merging PR #3)

- **Strike-alignment overflow** (European call, S = 101, K = 100, `FDConfig(log_step=1e-320)`).
  `build_grid` now checks that the log step exceeds the float64 resolution of the domain, and
  that the alignment ratio is finite and ≤ MAX_GRID_NODES, *before* `round()`. The case
  returns INVALID_GRID. Regression tests cover 1e-320 and 1e-12.
- **Negative premiums and grid values** are classified, never clipped.
  - `classify_sign(x, bound)` with bound = 1024 ε max(S, K) separates `negative_rounding`
    from `negative_material`.
  - A price that is negative within rounding returns **ROUNDING_NEGATIVE**, a new status that
    is never OK. A material negative price returns NUMERICAL_FAILURE. An early-exercise premium
    that is materially negative returns NUMERICAL_FAILURE ("American below European").
  - Dividend-jump undershoot and final-grid negatives are counted separately, as rounding or
    material, in the diagnostics. The 576-case sweep found cubic undershoot down to −5.09e-5
    (material) and final-grid negatives at the −1.6e-51 level (rounding).
- **Genuine remote CI** on a557904:
  - runs [50965117703](https://github.com/Dev2943/beyond-black-scholes/actions/runs/50965117703)
    (push) and [50965125298](https://github.com/Dev2943/beyond-black-scholes/actions/runs/50965125298)
    (pull request);
  - the logs assert Python 3.12.3 and 3.13.14 before and after the test steps;
  - 412 default, 81 reference and 11 benchmark tests passed in each job.
- PR #3 was then merged at 1ed5ca7, as approved.

## 2. Source verification and remaining blockers (`sources.md`)

- **BAW 1987** (PDF supplied by the user). The formulas were verified page by page and
  implemented as a labelled approximation (ADR-0015). All 95 printed quadratic-approximation
  cells are reproduced within 0.005. One illegible European cell is excluded and documented.
- **Longstaff–Schwartz 2001** (PDF supplied by the user). Section 3 (p. 126) and Table 1
  (p. 127) were read.
  - The 50-date Bermudan entry was revised to revision 2: sources only, value unchanged.
  - All 20 rows were reproduced under a predefined protocol: 15 within rounding, 5 not
    (σ = 0.4, T = 2: printed FD values above two agreeing lattices by 1.2–5.8e-3). Those 5 are
    registered as *provisional* with their values unchanged (S-3, R-2-06).
  - The discrete-exercise benchmarks stay separate from the continuous American benchmark.
- **Forsyth–Vetzal 2002** was re-read. Eq. (10.1) and the refinement recipe are confirmed, and
  our adaptive ladder reproduces their Table 11.1 step counts (18/33/63/122/239) exactly.
- **Remaining blockers**:
  - Leisen–Reimer 1996 journal version: not read; non-blocking.
  - Integral-equation papers (L-IE): not obtained; non-blocking.
  - WRDS (B-7): needed only from Phase 4.

## 3. Validation architecture (ADR-0017, `harness.md` §1)

- **Harness**:
  - declared capabilities, checked against each engine's own statuses: 0 mismatches in 1056
    engine–case pairs;
  - references with method family and uncertainty; scoring only against another family, with
    self-consistency flagged and excluded;
  - scale-aware tolerances;
  - discretisation, model-approximation and floating-point errors reported separately;
  - runtime and peak traced memory, report-only.
- **Generator**: seeded; risk-neutral pricing only; labelled synthetic; truths with
  provenance; labelled defects.
- **Regression baselines**: pricing, Greeks, accuracy, work counters, `uv.lock` and the
  synthetic-chain hash (floats rounded to 1e-9 absolute). The first CI run showed that a
  significant-digit hash is machine-dependent (R-2-11); the fix went in as baseline
  revision 2, with the reason recorded. Mutation-checked: a shift of 1e-8 in a value, a relative change of
  1e-6 in a gamma and one extra lattice step are all caught.
- **Configs**: versioned, committed before each run, with hashes in every output.

## 4. Benchmark and convergence tables

| study | result |
|---|---|
| Harness, 176 cases, finest level (`harness.md` §3) | Pass rates: CRR 139/168, LR 166/168, FD uniform 167/172, FD graded 166/171; closed form 83/83 within 64 ε × condition scale |
| Observed price order (median of the last two ladder steps) | CRR 0.99 / 0.99; LR 2.00 European / 0.96 American; FD 2.00 / 2.00 (joint space-time refinement, space error dominant) |
| Benchmark register | 30 entries. 25 benchmark tests pass: 11 earlier ones plus 14 newly reproduced LS rows |
| Dividend-jump interpolation (`dividend-interpolation.md`) | PCHIP chosen by the predefined rule. Cubic fails positivity (6/96 stress cases, min −5.1e-5) and monotonicity (25); linear has 25× worse worst-case Θ |

## 5. Pricing and Greek error distributions

Finest-level |price error| (median / p90 / p99 / max):

| engine | median | p90 | p99 | max |
|---|---|---|---|---|
| CRR | 3.1e-4 | 1.9e-3 | 4.8e-3 | 7.7e-3 |
| LR | 1.5e-7 | 1.4e-4 | 5.1e-3 | 1.3e-2 |
| FD | 5.2e-5 | ≈2.7e-4 | 1.5e-2 | 3.9e-2 |

- **Every failure is listed** in `data/harness_summary.md`. All FD failures have T = 10 and
  σ√T ≥ 1.4: a fixed node count over a wide domain, converging at second order (R-2-01).
- **FD Greeks**: delta max 1.7e-4, gamma max 1.7e-5, theta max 7.6e-3, all pass. The lattices
  fail gamma and theta on one deep ITM American put near the boundary (R-2-08).
- **Early-exercise premium**: median error 2e-8 for FD and 4–8e-6 for lattices. The maximum,
  1.6e-2, is at T = 10.
- **BAW model approximation error** is reported separately: median 4.4e-3; max 0.14 within
  T ≤ 1; 2.5 at T = 10, σ = 0.9.
- **Distributions**: `figures/price_error_distribution.svg`;
  `figures/convergence_{median,max}_*.svg`.

## 6. Exercise-boundary analysis (`boundary.md`)

- **Independent reference**: the early-exercise-premium integral equation for the put (new,
  `amopt.validation.boundary_ie`). It converges to ≤ 2.4e-5.
- **PDE sub-grid boundary**:
  - √(V − g) extrapolation within two cells, chosen by measurement: median error 4× smaller
    than nodal, and first order in h;
  - against the integral equation: m = 512 within 5e-4 – 2e-3; m = 128 within 3.8e-3;
  - coverage of the stated uncertainty: 5/5 against the integral equation, 15/15 overall.
- **CRR and LR boundaries** are cell-quantised: within about 1.3 cells.
- **Double continuation** (r < q < 0): the interval tends to [K, K r/q]. It is checked against
  a finer grid of the same method only (R-2-05).
- **Ex-dates**: the root of the unconstrained jump value converges to the exact cum-dividend
  critical price, with error 3.5e-6 at 4000 steps, against a nodal error of 8.5e-2.

## 7. Variable time-step evaluation (`time-stepping.md`)

- **Uniform CN-R4** (time error isolated on a fixed fine space grid): order ≈ 1.25 in all four
  cases. **No second-order claim.**
- **Graded** (τ ∝ m²): reaches 1e-5 in 46–106 steps, where uniform needs more than 800. Its
  orders are erratic, so no order is claimed.
- **Adaptive (Forsyth–Vetzal)**: meets the predefined second-order criterion on the
  Forsyth–Vetzal case only. It needs dt0 refined together with dnorm (T-4). With cash
  dividends it is second order but with a ~14× larger constant (T-5).
- The reference error of the predefined uniform 40k-step reference (up to 6.5e-7) was measured
  post hoc, and both scorings are published.
- **Decision**: the default stays uniform. Graded is recommended as the Phase 2V default,
  subject to approval.

## 8. Generator specification (`synthetic-generator.md`)

- Scope, truth table, quote process, defect labels and hashes are specified there.
- **Measured**:
  - defect frequencies match nominal (χ² p = 0.87, 4000 quotes);
  - the screen recovers every detectable label;
  - staleness is mostly undetectable from a single quote: 3 of 64 stale quotes caught via the
    bound;
  - truth uncertainty ≤ 7.2e-4;
  - no American truth below its European truth;
  - truth inside the spread for 540/540 valid quotes.

## 9. Performance and memory (report-only, 2-core container)

| engine | median s / call at finest level | peak traced memory |
|---|---|---|
| CRR / LR | 0.013 (1600 steps) | 0.16 MiB |
| FD uniform / graded | 0.13 / 0.10 (1600 × 1600) | 6.7 / 7.1 MiB |
| BAW | 1.4e-3 | — |
| closed form | 3.4e-4 | 0.02 MiB |

- Time to 1e-5 for the American PDE: graded 0.04–0.05 s; adaptive 0.09–0.21 s.
- No runtime threshold is enforced anywhere. The regression suite gates deterministic work
  counters instead.

## 10. Actual test outputs and CI links

Local, Python 3.12.3:
- ruff and format checks clean;
- mypy --strict clean (64 files);
- **655** default tests passed (32 deselected);
- **81** reference tests passed;
- **25** benchmark tests passed.

Remote CI for this branch: GitHub Actions on Python 3.12 and 3.13, for push and
pull-request events. The run links for the final commit, and the interpreter versions printed
in their logs, are recorded in the pull-request description. The description is edited after
the runs finish, so that this report does not need a further commit.

## 11. Updated risk register and roadmap

`docs/phase2/risk-register.md` has R-2-01 … R-2-10 plus the carried-over blockers.
`docs/roadmap.md` now shows Phase 1D done and Phase 2 done, awaiting review.

## 12. Verdict: **CONDITIONAL PASS**

- **Delivered**: every component of the Phase 2 specification (A–F), plus the interpolation
  comparison. Predefined protocols were used for every study, and no tolerance, benchmark value
  or failing test was changed to obtain a pass.
- **Conditions**:
  1. A decision on R-2-02 (the policy-iteration tie rule; no false success occurs today).
  2. A decision on R-2-03 (the graded default).
  3. Acknowledgement of the remaining limitations:
     - R-2-01: FD node sizing for σ√T ≥ 1.4;
     - R-2-05: no independent reference for double-continuation boundaries;
     - R-2-06: five provisional LS rows;
     - the predefined 1e-3 target is missed by CRR in 17% of cases at 1600 steps, as expected
       for a first-order oscillating method.

## 13. Recommended Phase 2V scope (not started)

- **The roadmap's Phase 2V**, on synthetic data only:
  - walk-forward split machinery;
  - leakage test suite L1–L9;
  - HAC Diebold–Mariano;
  - block bootstrap;
  - Holm correction;
  - power analysis;
  - holdout lock.
- **Numerical carry-overs** that 2V should close first:
  - R-2-03: decide the graded default and regenerate the baselines with a reason;
  - R-2-01: FD grid sizing by log step;
  - R-2-02: the policy-iteration tie decision;
  - R-2-06: an independent Bermudan PDE as a third method for the provisional LS rows;
  - R-2-05: an independent reference for two-boundary exercise regions.
- **Out of scope until approved**: data ingestion, surface calibration, stochastic volatility,
  forecasting models, ML and Trading Lab integration.

## Addendum: corrective patch after review of e91bf96

- **Quote screening bounds** (ADR-0018 §1).
  - Bounds are re-derived for capped dividends (paid = min(D, S⁻)) with q and cash dividends
    together, and kept as screening (model-free given the payment rule) versus model-implied
    (exact under model A).
  - European and American bounds are handled separately; upper bounds are added.
  - Injected and natural violations are distinguished.
  - The reviewer's reproduction regenerates the same truth (13.967998642292422), bid 13.85 and
    ask 14.17, and now screens VALID (screening lower bound 0, model lower bound 13.53).
  - Regression cases cover the reproduction, large dividends, low spot, multiple dividends,
    q plus cash, negative rates and σ-independence (`tests/unit/test_phase2_patch.py`).
- **Failed engines** are never used as truth or references (ADR-0018 §2). Monkeypatched-failure
  tests cover the generator and the harness.
- **NOT_CONVERGED** is retained. The no-exercise identity is used with provenance (ADR-0018 §3).
- **Default time grid**: "auto" → graded for American contracts without cash dividends at ≥ 200
  steps (ADR-0018 §4). Explicit uniform reproduces pre-patch values to 1e-12
  relative (last-bit differences across interpreters, R-2-11).
- **Baselines**: revision 3, with the reason recorded. All 106 engine values are unchanged; work
  counters changed for identity cases. No benchmark register value changed.
- **Not re-run**: the 176-case harness study ran before the patch and was not repeated. It names
  its grids explicitly. The identity changes only the no-exercise American cases, whose values
  are reproduced exactly in the baselines.
- **Local gate**: 686 default, 81 reference and 25 benchmark tests pass; ruff and mypy --strict
  clean.
- **CI**: run IDs are in the PR #4 description.
