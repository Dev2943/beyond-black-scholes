# Phase 1A/1B verification report

**Project:** Beyond Black-Scholes: American Options Pricing, Volatility Modeling & Predictive
Research Engine. The package is `amopt` and the intended repo is `beyond-black-scholes` (not
created yet; see J).

**Date:** 2026-12-21 · **Scope:** Phase 1A (European BSM) and Phase 1B (implied volatility), plus
the Merton benchmark script. **Nothing beyond that scope was implemented.**

**Recommendation:** **CONDITIONAL PASS** (section M).

Labels used throughout:
- **[V]** verified by a command whose output is recorded here;
- **[A]** assumption;
- **[U]** untested capability;
- **[O]** open mathematical issue.

---

## A. Executive summary

- **[V] European BSM with continuous dividend yield:**
  - scalar or NumPy-broadcast prices;
  - five analytic Greeks with explicit units;
  - five regimes: invalid, expiry, zero spot, zero vol (discounted deterministic payoff), normal;
  - per-element status codes that separate undefined, exactly-zero and underflowed Greeks.
- **[V] Accuracy against 60-digit mpmath on 4,000 seeded points:**
  - price error ≤ 2.3 ε·cond, where cond is the change caused by 1-ulp input perturbations;
  - relative error ≤ 5.7e-13. The textbook formula reaches 5.8e-10;
  - Greek errors are at the level of their own 1-ulp input sensitivity (median ratio 0.12,
    p99 ≤ 0.92).
- **[V] All five Greeks agree with 80-digit finite differences of the price to ≤ 6.0e-15.** This
  pins the conventions: theta = ∂V/∂t per year, vega and rho per 1.00.
- **[V] QuantLib 1.40, 1,000 points, identical assumptions.** Prices agree at the float64 rounding
  level. QuantLib itself returned 42 negative deep-OTM prices, and its put-tail Greeks have
  unbounded relative errors. amopt has neither problem.
- **[V] IV engine:**
  - three in-house solvers with identical statuses on 6,000 cases;
  - Brent is the default;
  - the seven statuses and the identifiability rule are in ADR-0009.
- **[V] Phase 0 bug reproduced in the old pricer without modifying it** (file hashes checked):
  - the old Newton returns its 0.2 guess for every premium below about 1e-8;
  - on a 792-point grid the old Newton is silently wrong (> 1e-6) on 418 points, and the old
    bisection on 251.
  - **The new engine has 0 false SUCCESS reports** on that grid, on the regression table and in
    every property run.
- **[V] Merton benchmark reproduced by two independent 50-digit methods:** 11.661674787503717.
  The candidate 11.661674787503742 is off by 2.4e-14: 14 correct digits, not correctly rounded.
  Register revision 2, `independently_reproduced`.
- **[V] Quality gate:**
  - 140 tests;
  - ruff, ruff-format and mypy --strict are clean;
  - `make check` exits 0 on Python 3.12.3;
  - the same suite passes on Python 3.13.18 with the identical lock.

## B. Research reconciliation

Full text: `01-research-reconciliation.md`.

- **Read in full:** all 13 handover documents. Equations arrive one character per line, so they
  were reconstructed from context.
- **Traceability matrix:** 49 requirements mapped to a phase, module and test:
  - European pricing E01–E15;
  - IV I01–I10;
  - benchmarks B01–B05;
  - quality Q01–Q06;
  - later phases L01–L13.

**Conflicts resolved (15).** The main ones:

| # | Conflict | Resolution |
|---|---|---|
| C1 | σ → 0 limit: intrinsic value vs discounted payoff | **Discounted payoff**, derived |
| C2 | American call reported below the European call | under-convergence; not registered |
| C3 | Deterministic stopping "0 or T" | withdrawn by its own author; Z1–Z5 re-derived |
| C5 | Leisen-Reimer written from memory | stays blocked |
| C6 | Roadmap length and order | adopt Part 5's dependency principle (validation harness before tuning) with the 1A/1B/1C/1D split |
| C7, C8 | Package names; TOML vs YAML | keep amopt's choices, with a mapping |
| C11 | Universal tolerances | replaced by conditioning-aware ones |
| C12 | Jäckel's method vs the master prompt's solver comparison | follow the master prompt |
| C13 | Merton MC differs from the analytic value | consistent at 0.19 SE |
| C14 | WRDS deadline | **graduation is this month; access is time-critical** |
| C15 | Trading Lab gate G5 | closed by the Phase 0 audit |

**Missing documents (8):**
- Perplexity's benchmark code;
- Leisen-Reimer (1996);
- Rannacher (1984), plus the uncited "Waterloo group" reference;
- the Merton (1976) text;
- the Andersen, COS and Bjerksund-Stensland papers;
- the UMass access answer;
- vendor data dictionaries;
- ChatGPT never saw the Phase 0 archive.

**Registers updated:**
- blockers and risks: `08-blocker-and-risk-register.md`;
- math: `docs/phase0/03-math-register.md` §update, with new entries R11 and R12;
- benchmarks: `09-benchmark-register.md`;
- decisions: ADRs 0007–0009 and the addenda to 0002 and 0005;
- roadmap: `docs/roadmap.md`.

## C. Mathematical implementation and design decisions

Full derivations: `mathematics.md`.

1. **Normalised OTM kernel.** b(x, s) = e^{x/2}N(d1) − e^{−x/2}N(d2) at x = −|x|. The ITM side
   comes from parity, using K e^{−rT} expm1(x) near the money.
2. **Cancellation-free identities.**
   - (K1): b = ½ e^{−x²/2s² − s²/8}[erfcx(a) − erfcx(a+h)], with a = −d1/√2 and h = s/√2.
   - (K2): the difference equals the positive integral (2/√π)∫₀^∞ e^{−u²−2au}(1 − e^{−2hu}) du.
     It is evaluated by 48-point Gauss-Legendre quadrature only when erfcx(a+h) > ½ erfcx(a).
   - **[A] These are my own derivations, not checked against a publication.** They are
     verified numerically (`V-NUM`) on 6,000 points down to ln b = −10⁶: the excess error is
     ≤ 9.4ε over the unavoidable 2ε|ln b|.
3. **Greek conventions and degenerate points** (ADR-0007):
   - one-sided limits are reported as `EXACT_LIMIT` (for example, vega at σ = 0 when F = K);
   - kinks are reported as `UNDEFINED`, including the case where the kink's side is unresolvable
     within the rounding of x;
   - Greeks below 2.2e-308 are reported as `UNDERFLOW`.
4. **IV formulation** (ADR-0008): solve ln b = ln b* in u = ln(σ√T), with a verified sign-change
   bracket.
5. **Identifiability** (ADR-0009):
   - the quote's precision is propagated to σ through the elasticity d ln b/d ln s;
   - the precision includes quote rounding, a subnormal floor, parity rounding, the kernel error
     budget and the rounding of x;
   - SUCCESS needs convergence + a consistent residual + relative uncertainty ≤ 1e-4 + no bid/ask
     band spanning both bounds.
6. **Domain:** |rT|, |qT| and |ln S/K| ≤ 700; elements outside it get `INVALID_INPUT`.
   **[A]** This is a design limit of float64, not a mathematical one.

## D. Files created or modified

**New source:**
- `src/amopt/pricing/_kernel.py`: the kernel, in vector and scalar form;
- `src/amopt/pricing/bsm.py`: prices, Greeks, regimes and statuses;
- `src/amopt/pricing/iv.py`: the IV engine with three solvers;
- `src/amopt/validation/mpref.py`: the mpmath oracle and the condition scale.

**New tests:**
- `tests/unit/test_bsm_unit.py` (30 tests);
- `tests/unit/test_iv_unit.py` (39);
- `tests/property/test_bsm_properties.py` (10);
- `tests/property/test_iv_properties.py` (7);
- `tests/reference/test_bsm_reference.py` (3);
- `tests/reference/test_greeks_fd.py` (10).

**Modified tests:** `tests/benchmark/test_register_evaluation.py`. The BSM evaluator is now
limited to BSM entries, and a Merton series evaluator was added. No expected value changed.

**Scripts** (`scripts/phase1ab/`):
- `accuracy_report.py`;
- `greeks_fd_sweep.py`;
- `iv_regression.py`;
- `iv_solver_study.py`;
- `merton_benchmark.py`;
- `perf.py`.

**Configuration and benchmarks:**
- `benchmarks/register.toml` and `register.lock.json`: Merton revision 2;
- `pyproject.toml`: ruff ignores N815 (math-style field names), and N813/N816 in `scripts/` only;
- `Makefile`: a `studies` target;
- `README.md`.

**Documentation:**
- `docs/phase1ab/`: reports 01–09, `mathematics.md`, this report, and `data/` with 6 JSON and
  3 CSV result files;
- ADRs 0007, 0008 and 0009; addenda to 0002 and 0005;
- `docs/roadmap.md`, rewritten;
- `docs/phase0/03-math-register.md`, with an appended update.

**Untouched:**
- the old `bsm-pricer`: 8 `.py` hashes identical before and after, `git status` clean;
- the Predictive Trading Lab and its C++ engine;
- no data was purchased.

## E. Commands and actual results

The `UV_NATIVE_TLS` deprecation warning from uv is filtered out of the logs below.

| Command | Result |
|---|---|
| `make check` (Python 3.12.3) | exit 0; ruff "All checks passed!"; 71 files formatted; mypy "no issues found in 33 source files"; pytest 136 passed + 4 benchmark deselected; `-m reference` 20 passed; `-m benchmark` 4 passed |
| Python 3.13.18 venv from the same `uv.lock` | ruff, format and mypy clean; 136 passed; reference 20 passed; benchmark 4 passed |
| Test categories | unit 81, property 20, integration 15, reference 20, benchmark 4 = 140 |
| Hypothesis stress: `pytest tests/property --hypothesis-profile=dev --hypothesis-seed={12345,1,2,3,4}` | 20/20 passed on each seed, after fixes F1–F3 |
| `scripts/phase1ab/iv_regression.py` | 0 false SUCCESS; old-project hashes unchanged |
| `scripts/phase1ab/merton_benchmark.py` | see section B of the benchmark register; runtime 1.1 s |
| Clean unpack of `amopt-phase1ab.zip`, then `uv sync --locked --all-groups && make check` | exit 0; 136 + 20 + 4 passed. The first attempt excluded `.git` and 6 git-ignore integration tests failed (exit 128, "not a git repository"). The archive now includes the repo's `.git`, which has no commits: Phase 0 files staged, Phase 1A/1B files untracked |
| `scripts/lock_benchmarks.py` | "locked 5 entries". Before re-locking, `test_register_matches_lock_file` failed as designed |

**Failed experiments and their resolutions** (stability report §5, F1–F8):
- F1: overflow in the IV elasticity;
- **F2: a false SUCCESS on a subnormal price.** The stress run caught it and the precision model
  was fixed;
- F3: the scalar-vs-vector bitwise claim was false because of NumPy SIMD rounding. The claim was
  withdrawn and documented;
- F4: the Newton residual check;
- F5: the bid/ask validation bug;
- F6: kink detection;
- F7: QuantLib's own tail error;
- F8: the kernel error budget had too little margin.

No tolerance was loosened to make a test pass. The only bound that changed is F3, where a false
bitwise claim was replaced by a stated ulp bound. No test was removed, and no expected benchmark
value was changed.

## F. QuantLib comparison

Full report: `02-quantlib-comparison.md`. The setup was `AnalyticEuropeanEngine`, Actual/365F,
T = days/365, on 1,000 points including negative r and q.

| | Price error, units of ε(Se^{−qT}+Ke^{−rT}): max / p99 / median | Greek relative error vs mpmath: max (delta, gamma, vega, theta, rho) |
|---|---|---|
| amopt | 2.25 / 1.49 / 0.15 | 2.5e-13, 3.1e-13, 3.1e-13, 5.9e-13, 2.9e-13 |
| QuantLib | 1.77 / 0.92 / 0.15 | 7.6e+265, 1.7e-10, 1.7e-10, 1.1e+265, 1.9e+265 (deep-OTM puts: about 1e-16 returned where the truth is about 1e-400) |

## G. Greek verification

Full report: `03-greeks-verification.md`.

- **G1, 80-digit FD of the price, 16 cases:** max relative error ≤ 1.3e-15 (Δ), 1.2e-15 (Γ),
  1.4e-15 (vega), 6.0e-15 (Θ) and 7.1e-16 (ρ).
- **G2, float64 step sweeps:** V-shaped error curves with best errors 2e-10 to 7e-8, within 3–30×
  of the theoretical optimum.
- **G3, 4,000 points vs mpmath analytic:** max 5.8e-13; error/inherent-sensitivity median 0.12,
  max 3.35 (theta).
- **G4, QuantLib:** agrees where QuantLib is accurate.

## H. IV recovery and regression

Full report: `05-iv-regression.md`.

- **Regression table (16 cases):**
  - old Newton: 0.2 for all six premiums below 1e-8 (truths 0.5, 0.5, 0.3, 0.2, 0.3, 0.25), and
    0.2 for 3e-36;
  - old bisection: 0.3126 or 1.25 for the same cases;
  - new solver: all recovered to ≤ 3.7e-16;
  - three unidentifiable cases are correctly reported as BOUNDARY_SOLUTION. In those cases the
    old solvers return 0.2, 4.12, 0.028 or 0.0196, or raise.
- **Grid (792 points):** 522 SUCCESS, 263 BOUNDARY_SOLUTION and 7 NOT_IDENTIFIABLE. **False
  SUCCESS: 0.** SUCCESS error median 6.7e-16, max 2.5e-6, always inside the reported uncertainty.
- **Solvers (6,000 cases):** identical statuses across all three.
  - Brent: median 9–10 iterations, p95 ≤ 12 (34 for s > 3);
  - Newton: median 6–8, p95 up to 48;
  - bisection: about 52.

## I. Performance

Full report: `07-performance.md`. Hardware: Xeon @ 2.1 GHz, 2 vCPU, single thread.

| Measurement | Result |
|---|---|
| Scalar price / Greeks | 179 / 143 µs, dominated by NumPy dispatch |
| Batches of 100 / 1k / 10k / 100k, price | 0.37 / 1.2 / 1.56 / 1.48 M options/s |
| Same batches, all five Greeks | 0.64 / 3.9 / 6.4 / 6.4 M/s |
| Textbook baseline | 9–25 M/s; the robust kernel costs about 14× |
| IV, Brent | median 123 µs, p95 210 µs |
| IV, Newton | median 125 µs, p95 452 µs |
| IV, bisection | median 476 µs |
| Quadrature switch 0.5 vs 0.9 | 0.9 gives +45% throughput at about 3× more of the error budget; 0.5 kept |

No native code. **[A]** No production-grade claim is made.

## J. Remaining bugs, limitations and blockers

Open items:
1. **[O] The kernel identities (K1) and (K2) are unchecked against literature.** They are
   numerically verified only.
2. **[O] The Lewis (2001) formula was written from memory.** It was validated numerically on
   BSM and Merton, but its citation is unverified.
3. **[U] American-quote IV is out of scope.** Inverting an American price needs an exercise and
   dividend model (REQ-I10, Phase 1C+).
4. **[U] No real market data was used**, and no empirical claim of any kind is made.
5. **[A] The 1e-4 identifiability threshold is a policy choice.**
6. **[A] Domain limit:** exponents up to 700.
7. **Scalar latency of about 150 µs.**
8. **Not bitwise position-invariant.** About 1 ulp of variation from NumPy SIMD (ADR-0005
   addendum).
9. **QuantLib's `JumpDiffusionEngine` is not available in its Python bindings**, so the QuantLib
   check of Merton is a Bates limit only.

Blockers:
- B-2, B-3, B-4 and B-5 block Phase 1D (`08-blocker-and-risk-register.md`).
- **B-6: the GitHub repo `beyond-black-scholes` was not created.** It needs Dev's authorisation.
  Everything here is a local repo with staged-but-uncommitted Phase 0 files and untracked
  Phase 1A/1B files.
- **B-7: WRDS access must be confirmed before graduation (this month).**

## K. Acceptance checklist

| Requirement | Status |
|---|---|
| Read the complete research; traceability matrix; conflicts; missing documents; registers | ✅ |
| BSM call/put with q, scalar + vectorised | ✅ |
| Five Greeks with conventions and units | ✅ |
| Stable deep ITM/OTM, near-expiry and expiry evaluation | ✅ |
| Discounted payoff at σ = 0; intrinsic value at T = 0 | ✅ |
| Zero and negative rates; high volatility | ✅ |
| Structured validation and diagnostics | ✅ |
| Undefined vs zero Greeks | ✅ |
| Cancellation, tails, small premiums, parity transforms, overflow and underflow investigated | ✅ |
| Analytical / QuantLib / FD (all five, step sweeps) / properties / extremes | ✅ |
| Error statistics max / median / p95 / p99, conditioning-aware | ✅ |
| Brent vs bisection vs Newton compared; bracketed default justified | ✅ |
| IV edge cases (tiny premium, bounds, low vega, high IV, non-convergence, bid/ask, economic) | ✅ |
| "Residual alone never sufficient"; "tiny premium not automatically unidentifiable" | ✅ |
| Structured IVResult with all requested fields | ✅ |
| Seven statuses | ✅ |
| Old bug reproduced without modifying the old project | ✅ |
| Regression table with all requested columns; never a false SUCCESS | ✅ |
| Broad recovery grid, including ill-conditioned cases | ✅ |
| Merton: reproduced, conventions, truncation, discrepancy reported, register updated | ✅ |
| No unperformed QuantLib or MC claims | ✅ (JumpDiffusionEngine unavailable, stated) |
| Strict mypy, ruff, pytest, Hypothesis, uv lock, benchmark controls, boundaries | ✅ |
| Python 3.12 and 3.13 | ✅ (3.13 locally; remote CI not run, B-6) |
| No loosened tolerances, removed tests or changed benchmark values | ✅ (F3 explained) |
| Performance: latency, batches 100–100k, IV distributions, hardware, method | ✅ |
| No C++ or Numba | ✅ |
| Integration architecture respected; no integration implemented | ✅ |
| Synthetic data only; nothing fabricated | ✅ |
| Out-of-scope items not implemented; CRR specification only | ✅ |
| `amopt-phase1ab.zip` | ✅ |
| GitHub repository | ❌ (authorisation needed, B-6) |

## L. Recommended Phase 1C scope

As specified in `06-crr-spec.md`:
- a CRR lattice for European and American options, with the p ∈ (0, 1) validity status;
- lattice Greeks and early-exercise boundary extraction;
- a contract-level `Pricer` protocol (resolves C9);
- Z1–Z5 registered as provisional and promoted once reproduced;
- order-of-convergence fits, not single-n comparisons;
- the American put benchmark worked toward, but promoted only after a second amopt method (1D).

**Not in 1C:** LR, PDE/PSOR/Rannacher, discrete dividends, BAW. Those wait for B-2 to B-5.

## M. Verdict: **CONDITIONAL PASS**

**PASS on every technical criterion of Phase 1A/1B**, by the evidence above.

The conditions are process items, not defects:
1. **B-6:** the repository has not been created or pushed, so CI has never run remotely.
2. **The two numerically verified identities** (R11 kernel, R12 Lewis) still need a literature
   check before they are cited anywhere public.

**Phase 1C will not start without your approval.**
