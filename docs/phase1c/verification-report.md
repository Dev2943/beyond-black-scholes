# Phase 1C verification report

**Scope:**
- the corrective patch for the independent audit of commit 5eab433 (Step 1);
- the CRR European and American lattice (Phase 1C).

Nothing beyond the scope was implemented: no LR, PDE, PSOR, Rannacher, discrete dividends,
stochastic volatility, Fourier pricing, calibration, forecasting, data ingestion or dashboards.

**Branch** `phase-1c` · **PR** #2 · **Date** 2026-12-21

Labels: **[V]** verified by a recorded command, **[A]** assumption, **[U]** untested, **[O]**
open issue.

## A. Executive summary

**Step 1 (audit corrections).** **[V]** All six findings were reproduced on the unchanged code,
then fixed.
- **The audit was right about CI.** My Phase 1A/1B claim that remote CI passed on Python 3.13 was
  wrong; it rested on job names. Both jobs now assert their interpreter, and logs show 3.12.3 and
  3.13.14 genuinely running.
- **My own full-domain kernel sweep found three edge defects beyond the audit's cases.** All are
  fixed: a NaN, a spurious −∞, and lost precision for subnormal σ√T.
- All Phase 1A/1B studies were regenerated on the final kernel. Headline results are unchanged.

**Step 2 (Phase 1C).** **[V]**
- **Architecture:** immutable `VanillaContract` / `MarketState` objects, a `Pricer` protocol,
  `ContractPrice` with structured statuses, a `BSMEngine` wrapper, and the CRR engine.
- **CRR engine:**
  - the paper's exact martingale probability in expm1 form;
  - invalid lattices reported with the minimum admissible n, never clipped;
  - O(n) memory, with a measured exponent of 0.99;
  - early-exercise premium and boundary;
  - exercise classified as strict, tie or zero payoff;
  - lattice Greeks, and optional Richardson.
- **CRR source:** verified against the 1979 paper (revised working paper). The continuous dividend
  yield is my own derivation, because the paper only handles proportional ex-date dividends.
- **QuantLib:** its "crr" engine uses a different (log-drift) probability. With that probability
  selected, amopt matches QuantLib to ≤ 1e-9. Against QuantLib's FD engine, with each method's
  convergence treated, the two agree to 2.6e-6 – 7.6e-5.
- **Benchmarks:** the American put benchmark is reproduced at 4.48668 (registered 4.4866 ± 2e-4)
  and **stays provisional**, as the promotion rule requires. Z1–Z5 are registered as
  independently reproduced.

**Verdict: CONDITIONAL PASS** (section P).

## B. Resolution of independent audit findings

Full detail is in `01-audit-resolution.md`.

| # | Finding | Reproduced | Fix | Evidence |
|---|---|---|---|---|
| 1 | CI ran 3.12 in both jobs | yes: job log shows 3.13.14 at sync, then 3.12.3 in every step | `UV_PYTHON` at job level, `--no-sync`, `assert_python.py` before and after | runs 50873142940 and 50939949907: each job prints the expected interpreter, and pytest reports 3.12.3 / 3.13.14 |
| 2 | Deterministic IV misclassified | yes, all 3 inputs | compare with the unique deterministic price first | 14 regression tests; audit inputs → PRICE_OUT_OF_BOUNDS |
| 3 | NaN/inf with OK/ANALYTIC | yes, all 3 inputs | numerical domain (ADR-0010), OUT_OF_DOMAIN, OVERFLOW, NUMERICAL_FAILURE guard | 4,000-point sweep over 600 decades: no non-finite value is OK |
| 4 | Zero-vol kink: uncertain classified as exact | yes; vega 39.89 "exact" where the truth is 0 | true kink (S == K, r == q) vs `UNRESOLVED_KINK` vs resolved, with a derived rounding bound | 20,000 near-kink cases: 0 wrong sides vs 60-digit arithmetic |
| 5 | Search cap mistaken for σ = ∞ | yes, in 3 code paths | `BoundKind` on every endpoint; `converged` / `numerically_identifiable` / `economically_identifiable` fields | 6 regression tests; fields backward compatible |
| 6 | Kernel derivation and domain | — | proof of (I1)–(I5); truncation bounds; domain table; **3 defects found and fixed** | adaptive-precision sweep: max excess 9.6ε; 200,000 points with no NaN or +∞ |

## C. Mathematical specification and source verification

Full detail: `crr-math.md` and `kernel-derivation.md`. Math register updated (R3, R11, R13, R14).

- **CRR (1979):** u, d, p, the no-arbitrage condition and the American recursion are
  **[V-SRC]**, checked against the revised working paper of July 1979.
  - **[O] U-1:** the journal typeset version was not read.
  - The paper handles dividends **only as a proportional payout on ex-dates**.
  - Continuous yield: p = (e^{(r−q)Δt} − d)/(u − d) is **derived** (§2), not sourced.
  - Admissibility: n > (r−q)²T/σ² is derived and verified tight.
- **Deterministic stopping:** **[proved]** independently. There is at most one stationary point,
  so the optimum lies in {0, T, τ*}.
  - Continuous-time and lattice-date problems are distinguished.
  - Z1–Z5 match the handover to all quoted digits and a grid search to 1e-10. Z1 = 25 × 0.96⁵
    exactly.
- **Lattice-exact properties:** **[proved]**, with the put-call symmetry as a proof sketch.
  Covered: domination, monotone in S, convex in K, homogeneity, no early call exercise for q ≤ 0
  and r ≥ 0, put-call symmetry (via 1 − p′ = p u e^{−(r−q)Δt}), and maturity monotone at fixed Δt.
- **Not lattice properties:**
  - σ-monotonicity is **observed only**;
  - maturity monotonicity at fixed n is **false**: Hypothesis found a counterexample, kept as a
    documented test.

## D. Architecture and implementation decisions

ADR-0010 and ADR-0011, plus amendments to ADR-0007 and ADR-0009.
- `Pricer.price(contract, state)` with configuration fixed at construction, a pure function.
  This replaces Part 5's `cfg` argument.
- Contract invariants raise `ValueError` at construction. Numerical problems are statuses.
- The `bsm_*` and `implied_vol*` APIs are unchanged; new fields and statuses are additive.
- `Probability.EXACT` is the default. `LOG_DRIFT` exists only for comparison with QuantLib.
- σ = 0 and S = 0 American prices use the **discrete-date** deterministic value; the continuous
  one is in the diagnostics.
- Ties use the tolerance 64ε·max(|c|, g) and never count as early exercise.
- Richardson is off by default and diagnostic only.

## E. Files created and modified

**New source:**
- `pricing/contracts.py`, `pricing/engines.py`, `pricing/deterministic.py`;
- `pricing/lattice/__init__.py`, `pricing/lattice/crr.py`;
- `scripts/assert_python.py`, `scripts/phase1c/crr_studies.py`.

**Modified source:**
- `pricing/bsm.py`: domain, statuses, kink rule;
- `pricing/iv.py`: deterministic validation, BoundKind, flags, OUT_OF_DOMAIN;
- `pricing/_kernel.py`: rescaled quadrature, log-space erfc branch, a single large rounding;
- `.github/workflows/ci.yml`, `Makefile`.

**Tests:**
- new: `test_crr_unit.py` (33), `test_crr_properties.py` (9), `test_crr_quantlib.py` (17),
  `test_kernel_domain.py` (4);
- extended: `test_bsm_unit.py` (+6 audit tests), `test_iv_unit.py` (+20),
  `test_bsm_properties.py` (+1), `test_register_evaluation.py` (+5 Z cases).

**Changed tests (deliberate):**
- Carry and moneyness cases moved from INVALID_INPUT to OUT_OF_DOMAIN.
- The zero-vol kink test was rewritten to the exact-arithmetic criterion.
- Two Phase 1C tests whose constants I had guessed were rewritten to measured ones: an O(1/n)
  constant and boundary monotonicity, now per parity.

No tolerance was loosened to hide a defect. No test was removed. No benchmark value was changed.

**Registers and docs:**
- `benchmarks/register.toml` / `.lock.json`: Z1–Z5 new; American put revision 2;
- `docs/phase1c/` (6 documents + data); ADRs 0010 and 0011;
- math register update, roadmap, README.

## F. Commands executed and actual results

| Command | Result |
|---|---|
| Local `ruff check .`, `ruff format --check .`, `mypy` (strict) | all clean, 42 source files |
| Local `pytest` / `-m reference` / `-m benchmark` (Python 3.12.3) | 226 / 41 / 9 passed |
| Remote CI run 50939949907 (PR) and 50939911959 (push), commit b3f6d20 | both jobs succeed. Interpreter assertion shows `3.12.3` and `3.13.14`; pytest 226 + 41 + 9 in each |
| Hypothesis stress (`--hypothesis-profile=dev`, seeds 1–3 and 12345) | all property tests pass, except one genuine counterexample (T-monotonicity at fixed n), now a documented test |
| `make studies` (Phase 1A/1B, regenerated on the final kernel) | exit 0; 0 false IV successes; old Newton silently wrong on 418/792; old repo hashes unchanged |
| `scripts/phase1c/crr_studies.py` | exit 0, 87 s |
| `scripts/lock_benchmarks.py` | the register test failed before re-locking (as designed); "locked 10 entries" |
| `git status` in `bsm-pricer` and `predictive-trading-lab` | clean |

**Failed experiments and fixes, in order:**
1. Kernel rescaling introduced five roundings at the |ln b| scale; reordered.
2. My Richardson-free FD comparison failed because QuantLib FD at 2000² is about 5e-4
   unconverged; replaced by convergence-aware estimates.
3. A negative-rate QuantLib binomial mismatch: QuantLib's own American < European (U-3).
4. Two guessed test constants (item listed in E).
5. A `mypy` typing issue, fixed with `VanillaContract.of`.

## G. QuantLib and independent benchmark comparisons

| Comparison | Result |
|---|---|
| amopt `LOG_DRIFT` vs QuantLib `BinomialVanillaEngine("crr")`, 4 cases × n ∈ {101, 500, 1000}, European and American | ≤ 1e-9 (test); 3.5e-12 – 4.8e-11 measured |
| amopt exact p vs QuantLib "crr" | differs by O(1/n): 1.3e-4 at n = 101. Different probability (U-2) |
| amopt CRR odd/even average (n = 10000/10001) vs QuantLib FD Richardson 2V(4000²) − V(2000²) | 6.9e-6, 2.6e-6, 4.6e-6, 7.6e-5 on the four American cases |
| European CRR vs amopt BSM | first order. ATM error × n → −1.944 (even), +1.846 (odd) |
| **American put benchmark** (S36 K40 T1 r6% σ20%) | amopt CRR n = 10001: 4.48667185. Odd/even average: 4.48668182. QuantLib FD Richardson (8000²/4000²): 4.48667442 ± 4.8e-7. **All within 4.4866 ± 2e-4. Stays provisional** (needs a second amopt method, Phase 1D). QuantLib LR n = 10001 (4.4866275) sits 4.7e-5 below both; not investigated |
| Z1–Z5 deterministic | closed form = grid search = handover values |
| **QuantLib anomaly (U-3)** | r = −1%, q = −0.5% American put: QuantLib binomial American 1.426250 < its European 1.430018 (n = 500). QuantLib FD: American = European = 1.429481. amopt: American = European |

## H. CRR convergence and extrapolation studies

Full detail: `02-crr-studies.md` §§1–3.
- **Raw odd/even errors** are reported for 3 European and 3 American cases, n = 25 … 6401.
- **Observed rates:**
  - 0.99–1.01 at the money (European);
  - 0.77–1.48 away from the money;
  - 0.49–1.00 for American.
- **No rate was forced into a band.**
- **Strike alignment explains the erratic behaviour:** corr(|frac − ½|, error × n) = −0.97.
  Strike on a node gives error × n ≈ −1.17; strike between nodes gives +1.18.
- **Richardson** 2V(2n) − V(n) improved only 11 of 36 cases. It helps for even n at the money
  (6.1e-4 → 4.8e-8) and hurts for odd n, where the parities' constants differ.
- **The odd/even average** is the reliable cheap improvement for American options: 1.1e-7 –
  1.2e-5 for n ≥ 1600 on the benchmark put.

## I. Early-exercise boundary and deterministic stopping

Full detail: `02-crr-studies.md` §§4–5.
- **Boundary shape:** a sawtooth across consecutive dates, because odd and even dates carry
  interleaved node grids. It is monotone within each parity.
- **Resolution:** only to the node spacing (about 0.11 at n = 4000).
- **Expiry limits:** it tends to K (put, q = 0) and K·max(1, r/q) (call).
- **Regions:** no disconnected exercise regions.
- **Ties:** with r = q = 0 there are 30,650 tie nodes and 0 strict exercises, and the premium is
  4e-14. They are not reported as early exercise.
- **Continuous vs discrete dates:** Z1 is 20.38431744 in continuous time, against 20.38417937 on
  10 dates and 20.38431734 on 2001 dates.
- **σ → 0:** possible only on admissible lattices. n = 10 fails for σ ≤ 0.01; n = 2000 works down
  to σ = 0.001 and converges toward the discrete-date value.

## J. Greeks validation

Full detail: `02-crr-studies.md` §6.

- **European, against the analytic Greeks**, relative errors at n = 8000:
  - Δ ≤ 8e-6;
  - Γ ≤ 1e-4;
  - Θ ≤ 8e-5;
  - ρ ≤ 1.2e-5;
  - vega ≤ 2.1e-3, the slowest, because bump-and-reprice picks up strike-alignment noise.
- **American, against QuantLib FD 4000²** (vega and ρ by bumping the FD price), at n = 8000:
  - Δ ≤ 4e-5;
  - Γ ≤ 1e-4;
  - vega ≤ 4e-4;
  - ρ ≤ 1.5e-4;
  - **Θ differs by about 1e-3 and does not shrink with n.** Neither estimate is claimed beyond
    about 1e-3 relative **[O]**.

## K. Performance and memory measurements

**Environment:** Xeon @ 2.1 GHz, 2 vCPU, 1 BLAS thread; Python 3.12.3, NumPy 2.5.5, SciPy 1.18.1,
QuantLib 1.40. Median of 3–5 runs after a warm-up; tracemalloc peak.

| n | Price | + boundary | + Greeks (5 lattices) | Peak memory |
|---|---|---|---|---|
| 1,000 | 0.013 s | 0.029 s | 0.067 s | 95 KiB |
| 4,000 | 0.086 s | 0.173 s | 0.424 s | 371 KiB |
| 16,000 | 0.835 s | 1.684 s | 4.135 s | 1.44 MiB |

- **Memory:** ∝ n^0.99 — O(n), as designed.
- **Time:** ∝ n^1.50 over this range. Per-step overhead still matters here; the method is
  asymptotically O(n²).
- **No native code.** Nothing measured is a bottleneck.

## L. Limitations and unresolved issues

- **[O] U-1:** the CRR journal version was not read.
- **[O] U-2:** QuantLib's probability formula is inferred from matching outputs.
- **[O] U-3:** QuantLib binomial American < its European at negative rates; not investigated.
- **[O] U-4:** no convergence-rate theorem is claimed.
- **[O] American Θ is uncertain at about 1e-3.**
- **[O]** The Gauss-Legendre error is measured, not bounded. The regime geometry is a numerically
  checked step.
- **[A]** The numerical domain limits (700, 1e300, 1e150) are design choices.
- **[A]** The 1e-4 IV identifiability threshold.
- **[U]** American Greeks at extreme inputs; lattice Greeks with q < 0 and r < 0 combined beyond
  the tested cases.
- **Benchmark promotion** of the American put waits for Phase 1D.
- **WRDS access is pending (B-7, time-critical).** Everything here uses synthetic data only.
- **The repo is public.** No credentials or licensed data are committed (checked with
  `git ls-files`).

## M. GitHub branch, pull request, commit and CI links

- Repository: https://github.com/Dev2943/beyond-black-scholes (public; visibility not changed).
- Branch: `phase-1c` · Pull request: https://github.com/Dev2943/beyond-black-scholes/pull/2

Commits:
- c165626: corrective patch;
- ee072ca: kernel rounding and regenerated studies;
- 2383f5f: Phase 1C engine;
- b3f6d20: studies, register and docs;
- plus this report's commit.

CI:
- https://github.com/Dev2943/beyond-black-scholes/actions/runs/50873142940 (patch);
- https://github.com/Dev2943/beyond-black-scholes/actions/runs/50939949907 (PR, b3f6d20). Jobs:
  - 3.12: https://github.com/Dev2943/beyond-black-scholes/actions/runs/50939949907/job/157253266619
  - 3.13: https://github.com/Dev2943/beyond-black-scholes/actions/runs/50939949907/job/157253267020
- The report commit triggers one more run on the PR.

## N. Acceptance checklist

| Requirement | Status |
|---|---|
| Step 1: CI matrix fixed, interpreter asserted, both jobs remote, versions reported | ✅ |
| Step 1: deterministic IV validation + regression tests | ✅ |
| Step 1: overflow / status handling + documented domain | ✅ |
| Step 1: zero-vol kink vs rounding uncertainty | ✅ |
| Step 1: IV uncertainty semantics (five notions separated) | ✅ |
| Step 1: kernel derivation; proven identity vs measured bound; domain; fallbacks | ✅ |
| Step 1 passes before Step 2 (remote CI on c165626) | ✅ |
| CRR verified against the 1979 paper; deterministic stopping derived; register updated | ✅ (journal version not read: U-1) |
| Contract objects, Pricer protocol, statuses, engine config; old APIs backward compatible | ✅ |
| European and American CRR, stable p, O(n) memory, invalid-lattice detection, min steps | ✅ |
| Zero maturity, zero vol, EEP, boundary, lattice Greeks, optional Richardson | ✅ |
| Never clip; ties vs genuine exercise vs zero payoff | ✅ |
| Odd/even raw errors, observed rates, strike alignment, no forced band, Richardson tested | ✅ |
| Admissible zero-vol limit; continuous vs discrete-date stopping | ✅ |
| Against BSM, high precision, QuantLib binomial (matching), QuantLib FD, Z1–Z5 | ✅ |
| American put near 4.4866 reproduced; promotion rules followed (left provisional) | ✅ |
| Property tests, labelled lattice-exact vs observed | ✅ |
| Performance and memory at multiple n, environment and method recorded | ✅ |
| Python 3.12 and 3.13, locally and remotely | ✅ |
| No new dependencies, no Numba/C++/GPU | ✅ |
| Dedicated branch and PR; strict checks; lock; registers; ADRs; roadmap; README | ✅ |
| Original Black-Scholes repo and Trading Lab unchanged | ✅ |
| No out-of-scope work | ✅ |

## O. Recommended Phase 1D scope

Phase 1D should only start once its blockers are cleared.

**Requires B-2 to B-5 resolved first:**
1. Leisen-Reimer with the Peizer-Pratt constants verified from the 1996 paper. This is the second
   amopt American method needed to promote the American put.
2. American FD PDE: θ-scheme in log S, with policy iteration or Brennan-Schwartz for the LCP. Use
   PSOR only with a cited convergence result for the non-symmetric operator. Rannacher start-up
   only with a verified source, or a measured order labelled as such.
3. Discrete cash dividends, after the dividend-model ADR.

**Can start immediately:**
4. An independent American Θ reference, to resolve the 1e-3 disagreement.
5. Optional: a short report on QuantLib U-3.

Out of scope for 1D: BAW beyond an approximation benchmark, and everything in Phases 2+.

## P. Final decision: **CONDITIONAL PASS**

**PASS on every Step 1 and Phase 1C criterion**, by the evidence above.

The conditions are open issues, not defects in delivered code:
1. American Θ is reliable only to about 1e-3, pending an independent reference.
2. U-1 to U-3 are documented but unresolved.
3. The American put benchmark stays provisional by rule until Phase 1D.

I have stopped here. Phase 1D will not start without your approval.
