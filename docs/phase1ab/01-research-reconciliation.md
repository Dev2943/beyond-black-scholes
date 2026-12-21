# Phase 1A/1B: research reconciliation

**Inputs read in full (prose; exploded equations reconstructed from context):**
the handover's 00 README, 01 master prompt, 02 consolidated review, 03 Phase 0 status;
originals 00 (Trading Lab context), 01 (project context), 02 (Perplexity Part 1),
03 (Part 2, models), 04 (Part 2 addendum), 05 (Part 3, forecasting), 06 (Part 4, data and
validation), 07 (Part 5, blueprint) and 08 (UMass library search).

**Reading rule.** A later correction supersedes the earlier text it corrects. Where Perplexity,
ChatGPT and my Phase 0 work disagree, I either derive the answer, check it numerically, or record
it as open. I don't pick a side because one document is more recent or more confident.

---

## 1. Requirements traceability matrix

How to read the IDs:
- **REQ-*:** a requirement.
- **Src:** where the requirement comes from.
  - M: the master prompt (01).
  - R: the review (02).
  - P1–P5: Perplexity parts. P2a is the Part 2 addendum.
  - PH0: my Phase 0.
- **Phase:** the amopt phase that owns the requirement.
- **Status:**
  - *done-1AB:* implemented and verified in this phase.
  - *spec:* specified for a later phase.
  - *blocked:* waiting on a prerequisite that is named in the row.
  - *n/a-1AB:* out of scope for this phase, as the instructions say.

The full verification evidence is in `docs/phase1ab/verification-report.md`.

### 1.1 European pricing (Phase 1A)

| ID | Requirement | Src | Module / test | Status |
|---|---|---|---|---|
| REQ-E01 | Call/put BSM with continuous yield q | M, P2, PH0 R1 | `pricing/bsm.py::bsm_price`; `tests/reference/test_bsm_reference.py` | done-1AB |
| REQ-E02 | Scalar and NumPy-broadcast evaluation, identical results | M, P5 §3.2 | `bsm_price` (broadcasting); `test_bsm_properties.py::test_scalar_matches_vector` | done-1AB |
| REQ-E03 | Analytic Δ, Γ, vega, Θ, ρ with explicit conventions and units | M, PH0 bug 3 | `bsm_greeks`; ADR-0007 | done-1AB |
| REQ-E04 | σ = 0 gives the discounted deterministic payoff; T = 0 gives intrinsic value | M, R, P2a (corrects P2) | `bsm_price` regimes; `test_bsm_unit.py` | done-1AB |
| REQ-E05 | Zero and negative r and q | M, R | domain check allows any finite r and q; property tests | done-1AB |
| REQ-E06 | High volatility | M | tested up to σ = 10 against mpmath | done-1AB |
| REQ-E07 | Structured validation and diagnostics, not bare exceptions | M | `PriceResult.status`, `InputIssue` flags, per-Greek `GreekStatus` | done-1AB |
| REQ-E08 | Undefined Greeks are distinguished from Greeks that are exactly zero | M, R | NaN plus `GreekStatus.UNDEFINED` at kinks; `EXACT_LIMIT` for true zeros | done-1AB |
| REQ-E09 | Cancellation, normal tails, small premiums, parity transforms, overflow and underflow | M | OTM-side evaluation with a scaled tail; `04-numerical-stability.md` | done-1AB |
| REQ-E10 | QuantLib comparison under identical assumptions | M, P5 D15, ADR-0003 | `scripts/phase1ab/accuracy_report.py` (quantlib section); `02-quantlib-comparison.md` | done-1AB |
| REQ-E11 | All five Greeks checked by finite differences with step-size sweeps | M, PH0 bug 3 | `scripts/phase1ab/greeks_fd_sweep.py`; `03-greeks-verification.md` | done-1AB |
| REQ-E12 | Properties: parity, bounds, strike monotonicity and convexity, spot and vol monotonicity, dividend sensitivity | M, P2 | `tests/property/test_bsm_properties.py` | done-1AB |
| REQ-E13 | Error statistics (max, median, p95, p99) with conditioning-aware tolerances and floors | M | comparison scripts; tolerance policy in §4 of the stability report | done-1AB |
| REQ-E14 | Homogeneity V(λS, λK) = λV | PH0 R1 | property test | done-1AB |
| REQ-E15 | Pricing imports only core, NumPy and SciPy | P5 D17, ADR-0002 | `tests/integration/test_layering.py` | done-1AB |

### 1.2 Implied volatility (Phase 1B)

| ID | Requirement | Src | Module / test | Status |
|---|---|---|---|---|
| REQ-I01 | Compare Brent, bisection and safeguarded Newton; choose a bracketed default | M | `pricing/iv.py` (all three); `scripts/phase1ab/iv_solver_study.py`; ADR-0008 | done-1AB |
| REQ-I02 | Structured result: estimate, status, residual, iterations, vega, bracket, diagnostics, reason, interval | M, P5 §3.2 (`IVResult(iv, interval, status)`) | `IVResult` (a superset of P5's) | done-1AB |
| REQ-I03 | Seven statuses, refined only with justification | M | `IVStatus`; ADR-0009 | done-1AB |
| REQ-I04 | A small price residual alone never counts as success | M | acceptance needs a σ-space bracket width *and* a residual consistent with float64 price precision | done-1AB |
| REQ-I05 | A tiny premium is not automatically non-identifiable | M | identifiability judged by d(price)/dσ relative to price precision, not by the premium's size | done-1AB |
| REQ-I06 | Stable time-value / OTM transform | M, PH0 R2 | the solver inverts the OTM-equivalent price via parity; log-price objective in the tails | done-1AB |
| REQ-I07 | Bid/ask uncertainty interval | M, P2 | `implied_vol(..., price_lower, price_upper)` | done-1AB |
| REQ-I08 | Reproduce the old pricer's bug without modifying it; regression table | M, R, PH0 bug 1 | `scripts/phase1ab/iv_regression.py` (old code imported read-only); `05-iv-regression.md` | done-1AB |
| REQ-I09 | Broad synthetic recovery grid, including ill-conditioned cases | M | `iv_regression.py` grid; `tests/property/test_iv_properties.py` | done-1AB |
| REQ-I10 | American-quote IV is model-dependent (exercise and dividend model) | PH0 R2, P2 §4, R | recorded; Phase 1C+ ADR | spec |

### 1.3 Benchmarks and verification infrastructure

| ID | Requirement | Src | Where | Status |
|---|---|---|---|---|
| REQ-B01 | Reproduce Merton 11.661674787503742 from stated inputs; document truncation; report any discrepancy | M, R | `scripts/phase1ab/merton_benchmark.py`; register revision 2 | done-1AB |
| REQ-B02 | Don't claim QuantLib or MC verification unless it was run | M | register `reproductions` list only what was run | done-1AB |
| REQ-B03 | Benchmark change control (lock, history, revision) | PH0, M | `benchmarks/register.*`, `test_benchmark_register.py` | done-1AB |
| REQ-B04 | Z1–Z5 deterministic American cases | P3 §1.1, R | register as provisional in Phase 1C; formulas derived in `06-crr-spec.md` | spec |
| REQ-B05 | Part 2 American and Heston values (6.0903, 6.9729, 8.65276, 10.3942) | P2, P2a | not registered until reproduced in their own phases | spec |

### 1.4 Quality and process

| ID | Requirement | Src | Where | Status |
|---|---|---|---|---|
| REQ-Q01 | Strict mypy, ruff, pytest, Hypothesis, uv lock | M, PH0 | `make check` | done-1AB |
| REQ-Q02 | Python 3.12 and 3.13 | M | `uv run --python 3.13` | done-1AB (see report) |
| REQ-Q03 | No loosened tolerances, removed tests or changed benchmark values to make tests pass | M | failed experiments listed in the verification report | done-1AB |
| REQ-Q04 | Performance: scalar latency; batches of 100, 1k, 10k and 100k; IV iteration distributions; hardware recorded | M | `scripts/phase1ab/perf.py`; `07-performance.md` | done-1AB |
| REQ-Q05 | No C++ or Numba without profiling evidence | M, P5 | not used | done-1AB |
| REQ-Q06 | float64 only, no fast-math, BLAS threads recorded | P5 §2 | manifests and the performance report | done-1AB |

### 1.5 Later phases: specified, not implemented

| ID | Requirement | Src | Phase (reconciled §3) | Status |
|---|---|---|---|---|
| REQ-L01 | CRR with American exercise, p ∈ (0, 1) check | P2, P5 Ph1 | 1C | spec (`06-crr-spec.md`) |
| REQ-L02 | Leisen-Reimer | P2, P5 D2 | 1D | blocked: Peizer-Pratt constants (B-2) |
| REQ-L03 | FD PDE, Rannacher, PSOR / policy iteration, LCP residual | P2, P2a, R | 1D | blocked: B-3, B-4 |
| REQ-L04 | Discrete cash dividends, jump condition, floor convention (D5) | P3 §1.5, R | 1D | blocked: dividend ADR |
| REQ-L05 | BAW (approximation benchmark only) | P2, P5 Ph1 | 1D | spec |
| REQ-L06 | Validation harness (splits, L1–L9, DM, bootstrap, Holm, power, holdout lock) before any tuning | P5 D14, P4 | 2V | spec |
| REQ-L07 | Point-in-time store with five timestamps | P5 §3.1, R | 4 | partly built (two clocks in Phase 0); five-clock extension is spec |
| REQ-L08 | SVI/SSVI with Gatheral-Jacquier constraints; de-Americanisation as hypothesis H-ARCH-1 | P2a, P3, R | 5 | spec |
| REQ-L09 | Heston, Merton, Bates (European first), local vol; H-DYN study | P2, P4 §3 | 6 | spec |
| REQ-L10 | Forecast benchmarks under identical scenarios; Architecture G; ML only after G | P3, P4, P5 | 7–9 | spec |
| REQ-L11 | Five separate acceptance tracks; provisional 10% threshold | P4, P5 D16/D18 | 10 | spec |
| REQ-L12 | Trading Lab: export only; options accounting stays in amopt | M, P5 D19, PH0 | 11 | spec |
| REQ-L13 | Dashboard and report | P5 Ph12 | 12 | n/a-1AB |

---

## 2. Conflicts, inconsistencies and how each was resolved

| # | Conflict | Sources | Resolution | Evidence |
|---|---|---|---|---|
| C1 | At σ → 0, P2 said "use intrinsic"; P2a and the review say the discounted deterministic payoff | P2 vs P2a, R | **Discounted deterministic payoff** (European). At σ = 0, S_T = S e^{(r−q)T} is deterministic, so V = e^{−rT}(S e^{(r−q)T} − K)⁺ = (S e^{−qT} − K e^{−rT})⁺. Intrinsic value is only the T → 0 limit. | derivation; unit tests at σ = 0 and the σ = 1e-8 continuity test |
| C2 | P2's American call (q = 3%) 8.6523 was below the European 8.6525 | P2 vs P2a | That's under-convergence, not arbitrage. P2a revised it to ≈ 8.652756. **Not registered** until amopt's own CRR (1C) and QuantLib reproduce it. | — |
| C3 | P2: deterministic American stopping is "0 or T" | P2 vs P3 §1.1 | Withdrawn by P3. An interior τ* = ln(rK/(qS))/(r−q) exists when admissible. Z1–Z5 are carried into the 1C spec. | Z1–Z5 re-derived (closed form + grid search) in `06-crr-spec.md`; they match P3 and the review |
| C4 | Breeden-Litzenberger discount factor inverted in P2 | P2 vs P3 §1.2 | Correct form: q_T(K) = e^{rT} ∂²C/∂K². Phase 5 concern. | derivation |
| C5 | Leisen-Reimer: P2 wrote the inversion formula "from memory"; with q it uses u = e^{(r−q)Δt} p′/p | P2, P5 unresolved list | Structure is consistent with B-309 when the drift r becomes r−q. Constants are still unverified, so LR stays **blocked** (1D). | PH0 R4 |
| C6 | Roadmap: the master prompt says "13-phase"; P1 has phases 0–8; P5 has 0–12 with the validation harness moved to Phase 3; amopt's Phase 0 roadmap had 0–12 with no early validation harness and models before data | P1, P5, PH0 | **Adopt P5's dependency principle**: the harness precedes all tuning (D14). Keep the master prompt's 1A/1B/1C/1D split of P5's oversized Phase 1. The reconciled roadmap is in `docs/roadmap.md`. | — |
| C7 | Package names: P5 uses `marketdata`, `surface` and `forecast`; amopt uses `data`, `volsurface` and `forecasting` | P5 §3 vs ADR-0002 | **Keep amopt's names.** The master prompt says not to rebuild infrastructure. The mapping is recorded in ADR-0002's addendum. Boundaries are the same, and validation can read everything in both. | layering test unchanged |
| C8 | Config: P5 hashes YAML configs; amopt uses TOML | P5 §2 vs ADR-0005 | Keep TOML: it's in the standard library (`tomllib`), so it adds no dependency. Hashing uses canonical JSON of the parsed config, so the format is irrelevant to the hash. | — |
| C9 | Pricer interface: P5 has `Pricer.price(contract, state, cfg) -> PriceResult`; 1A provides array functions | P5 §3.2 | Array functions are the numerical kernel. A contract-level `Pricer` protocol arrives in 1C, when there are two engines to put behind it (a 1A interface with one implementation would be guesswork). `IVResult` already carries P5's `iv`, `interval` and `status` fields. | — |
| C10 | P5 Phase 1 verification command `python -m amopt.bench.ref_compare --suite z1-z5` | P5 | Z1–Z5 are American cases. They belong to 1C. 1A/1B use `scripts/phase1ab/*`. | — |
| C11 | Tolerances: P2 suggests 1e-10 between closed forms; Phase 0 used 1e-12 absolute | P2, PH0 | Neither is right for every input. The **conditioning-aware** policy is in §4 of `04-numerical-stability.md`: tolerance = max(abs_floor, c·ε·condition scale). Register values keep their recorded tolerances (not loosened). | — |
| C12 | IV method: PH0 R2 targeted Jäckel's algorithm; the master prompt asks for a Brent/bisection/Newton comparison with a bracketed default | PH0, M | Do what the master prompt asks. Jäckel stays the reference *target* for a later speed-up, behind profiling evidence (P5 and M principle). | ADR-0008 |
| C13 | Merton benchmark 11.6617: P2's MC gave 11.6595 ± 0.0117 (2M paths); the review reports the analytic value 11.661674787503742 | P2, R | Reproduced by two 50-digit methods: 11.661674787503717. The candidate agrees to 14 digits (+2.4e-14). P2's MC is 0.19 SE away, so it's consistent. | `merton_benchmark.py`; `09-benchmark-register.md` |
| C14 | WRDS timing: P4 says "graduation is this month"; graduation is Dec 2026 and today is 21 Dec 2026 | P4, project context | **Time-critical, not a code issue.** Access may lapse at graduation. Flagged to Dev in the final report (blocker B-7). | — |
| C15 | The PTL "source archive" was never seen by Perplexity (gate G5) | P4, P5 | Closed on amopt's side: the Phase 0 audit read the full Lab source (766/766 tests). Integration itself stays out of scope. | `docs/phase0/02-ptl-audit.md` |

**Not a conflict, but recorded:** P2's suggested BAW tolerance (~0.03) is a statement about BAW's
approximation error, not a numerical tolerance. It must never be used to accept a numerical method.

---

## 3. Missing or unavailable documents

| # | Missing item | Why it matters | Action |
|---|---|---|---|
| M1 | Perplexity's own benchmark code (P2 and P3 values were "my own Python") | Their numbers can't be audited, only reproduced | Every P2/P3 value stays `provisional` until amopt reproduces it by ≥ 2 methods |
| M2 | Leisen & Reimer (1996), published version | Peizer-Pratt constants | UMass library request (Dev) before 1D |
| M3 | Rannacher (1984) text; the "Waterloo group's guidance" cited by P2a has **no citation at all** | Start-up step count | Find a verifiable source (e.g. the published papers of that group) or derive by numerical order study |
| M4 | Merton (1976) original text | Formula is `V-META`, not `V-SRC` | A public scan exists. The 1AB benchmark is reproduced numerically by 3 methods, which is enough for a numerical benchmark but not for a citation claim |
| M5 | Andersen and COS sources; Bjerksund-Stensland 2002 | P5 Phase 6 prerequisites | Not needed before Phase 6 |
| M6 | UMass answer on OptionMetrics for MSBA, and retention after graduation | Real-data phases | **Dev**, urgent (C14) |
| M7 | Vendor data dictionaries or sample files | P4 purchase gate | Before any purchase decision; nothing is bought |
| M8 | ChatGPT never saw `amopt-phase0.zip` (README) | Its 8.8/10 is a review of a summary, not of the code | Ship `amopt-phase1ab.zip` with the report so the next review is of the artefact |

---

## 4. Disputed claims checked independently in this phase

| Claim | Who | Check | Result |
|---|---|---|---|
| κ = e^{μ+δ²/2} − 1 = −0.08492568644084764 | R | float64 and 50-digit mpmath | confirmed (report §5) |
| Merton call = 11.661674787503742 | R | series (float64 and mpmath), Lewis Fourier integral (mpmath), QuantLib BatesEngine in the Merton limit (JumpDiffusionEngine not exposed in the Python bindings), Monte Carlo | 50-digit value 11.661674787503717; the candidate is off by 2.4e-14 (`09-benchmark-register.md`) |
| σ → 0 European limit = discounted payoff | P2a, R | derivation, plus a numerical limit from σ = 1e-8 | confirmed |
| Old pricer's IV fails for premiums < ~1e-8 | PH0 | re-run against the untouched repo | reproduced (`05-iv-regression.md`) |
| Old pricer's theta docstring sign is wrong | PH0, R | re-read; FD check of the new theta under the stated convention | the new convention is documented and FD-verified |
