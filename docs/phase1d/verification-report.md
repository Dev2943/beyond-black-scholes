# Phase 1D verification report

## Addendum: audit patch (review of 132106c)

Details are in `02-audit-patch.md`; every finding was reproduced first. **[V]**

1. **Dividend theta** was an expiry sensitivity. It is now calendar-time theta: the valuation
   date moves with the calendar expiry and ex-dates fixed, one-sided at ex-date crossings.
   - European errors vs independent quadrature are ≤ 3.5e-5 (8 cases).
   - American theta agrees with the operator theta to ≤ 3.3e-5.
   - Found while validating and fixed with measurements: linear → cubic-spline jump
     interpolation, and at least 8 steps per segment.
2. **The M-matrix check now covers European pricing.** The audit's negative price is now
   `INVALID_GRID`. An output guard rules out OK for non-finite or negative prices, and CN
   monotonicity diagnostics are reported.
3. **Degenerate grids** (σ = 1e-200, log step 1e-320 / 1e-9 / 1e300) return `INVALID_GRID`.
   All validation happens before arithmetic or allocation.
4. **Policy-iteration termination** now requires a scaled primal, dual and complementarity
   acceptance test. Regression cases cover poor conditioning, low vol, negative rates and fine
   grids.
5. **Sources:**
   - BAW and Longstaff-Schwartz full texts were **not obtainable** here, so BAW is not
     implemented.
   - Longstaff-Schwartz Table 1 is registered separately as a 50-date Bermudan benchmark,
     4.478 ± 5e-4. Two amopt lattices reproduce it at 4.47781. The transcription is not yet
     checked against the paper.
   - Forsyth & Vetzal was obtained (Phase 2C input).
   - The Leisen-Reimer journal check is still pending.

The rest of this report is the original Phase 1D report (132106c). Where the patch changed a
dividend result, convergence-report.md §6 has been regenerated.


**Scope:**
- the corrective patch for the Phase 1C audit (Step 1);
- Phase 1D: Leisen-Reimer, the finite-difference PDE with policy iteration, and discrete cash
  dividends.

Not implemented: BAW (blocked on its source), stochastic volatility, forecasting, market data,
calibration, ML, trading integration, dashboards. All data are synthetic.

**Branch** `phase-1d` · **PR** #3 · **Date** 2026-12-21

Labels: **[V]** verified by a recorded command or test, **[A]** assumption, **[O]** open.

## 1. Audit resolution

Detail is in `01-audit-resolution.md`. All five findings were reproduced on a951b11 and fixed.
Commit 020c062 passed remote CI (run 50949214799, 3.12.3 and 3.13.14 asserted in the logs)
*before* any Phase 1D work began. **[V]**

- **Min steps:** LOG_DRIFT uses σ², not σ⁴. The requirement is a bounded closed form, verified
  at n₀ ± 3. Low-vol and high-carry regressions pass in under 0.05 s.
- **Exceptions:** OverflowError and ZeroDivisionError are replaced by `OUT_OF_DOMAIN` and
  `INFEASIBLE_STEPS`, checked before any exponential.
- **Auxiliary lattices** (2n, Greek bumps, European twin) are validated independently. A
  failure never invalidates the base price.
- **Negative rates:** the call's 361 "disconnected" dates are a bounded exercise interval
  (Battauz et al.'s double continuation region) and are classified as such.
- **Greeks on 2-step lattices** are available; unavailability is reported per Greek.

## 2. Literature verification

The full table is in `literature.md`.

| Topic | Verified against | Status |
|---|---|---|
| LR tree (24:1)–(24:4), odd n | 1995 working paper SFB 303 B-309, p. 14 and footnote 7 | V-SRC |
| Peizer-Pratt method 2 | QuantLib 1.40 source (the working-paper formula is garbled in extraction); the inversion property is O(n⁻²) numerically | V-IMPL + V-NUM |
| LR journal version (AMF 3(4) 1996) | **not obtained** | PENDING |
| Policy iteration (assumptions, finite termination, N + 1 bound) | Reisinger & Witte, arXiv:1012.4976 v4 = SIAM J. Fin. Math. 3(1) 2012 | V-SRC |
| Rannacher (four half-steps, European) | Giles & Carter, J. Comput. Finance 9(4) 2006 (author PDF) | V-SRC |
| Double continuation region | Battauz, De Donno & Sbuelz, Mgmt Sci 61(5) 2015 | V-SRC (statements) |
| QuantLib behaviours (terminal date, FD theta, dividends, tree drift) | QuantLib 1.40 source, tag commit 06edddbd | V-IMPL |
| BAW; Longstaff-Schwartz Table 1 | not obtained | PENDING (B-11, B-12) |

## 3. Mathematical specifications

- `lr-math.md`: the tree, stable Peizer-Pratt evaluation, Greeks, measured convergence.
- `pde-math.md`:
  - equation and grid; central, upwind and auto convection;
  - θ-scheme and Rannacher;
  - boundaries;
  - the LCP, the M-matrix check (margin 1 + θkr) and policy iteration with the floating-point
    tie rule;
  - boundary extraction and Greeks.
- `ADR-0014`: derivation of the dividend jump condition and the conventions.
- `docs/phase1c/crr-math.md`: the CRR corrections.

## 4. Architecture

- `pricing/lattice/_tree.py` is the shared tree core. On top of it sit `crr.py` (amended) and
  `lr.py` (new).
- `pricing/fd/bsm_pde.py` (new) contains:
  - `build_grid`, `operator`, `check_m_matrix`;
  - `solve`, which marches in time, runs the LCP and applies dividend jumps;
  - `FDEngine`.
- `contracts.py` gains:
  - `CashDividend` and `MarketState.cash_dividends`;
  - the statuses `INVALID_GRID` and `NOT_CONVERGED`.
- Engines that cannot model cash dividends return `UNSUPPORTED`.
- Layering tests pass: `pricing` imports numpy and scipy only, and no QuantLib.
- ADR-0012 (LR), ADR-0013 (FD and policy iteration), ADR-0014 (dividends). **[V]**

## 5. Benchmarks

**American put S36 K40 T1 r6% σ20% promoted to `independently_reproduced`** in register
revision 3: value 4.486674 ± 5e-6. History line added and re-locked. **[V]**

| Method | Estimate |
|---|---|
| amopt PDE (space and time extrapolated separately) | 4.486674368 |
| amopt LR (first-order Richardson, 25601/51201) | 4.486674560 |
| QuantLib FD Richardson (8000/4000) | 4.486674423 |
| amopt CRR odd/even average, 40000 (unextrapolated) | 4.486676587 |

- The three extrapolated estimates differ by at most 1.9e-7.
- `pytest -m benchmark` reproduces the entry with LR and PDE at CI cost.
- Superseded points are kept in the entry's notes.
- No other benchmark was changed. No tolerance was loosened.

## 6. Convergence and stability

Full tables are in `convergence-report.md`. **[V]**

- **European PDE:**
  - BE: order 1.
  - CN R0: erratic (Γ error 2.5 at M = 25).
  - CN R2: order 2 for V, Δ, Θ, but Γ erratic.
  - CN R4: clean order 2 for V, Δ, Γ, Θ.
  - Space: order 2.00.
  - Domain: insensitive from domain_sd = 3.
- **American PDE:**
  - space order about 2;
  - time order about 1 for BE and 1.0–1.3 for CN with any start-up (not second order;
    observed only);
  - CN Δ and Γ oscillate when k/h² is large.
- **LR:**
  - European order 2 in all 9 moneyness/maturity regimes, 10²–10⁴ times more accurate than
    CRR;
  - American first order and monotone in all 9 regimes. Second order is not claimed.
- **Dividends:** European and American call order about 2, American put about 1.3. The
  Rannacher restart after ex-dates has no measurable effect (recorded).

## 7. LCP convergence and residuals

- **Iterations:** policy iteration needs 1.0–2.1 linear solves per time step on average and at
  most 38 per step on 16,000+ nodes. Corollary 2.3's bound is N + 1.
- **Residuals:** the complementarity residual is ≤ 2e-16 relative in every study run.
- **M-matrix:**
  - margin 1.00001–1.0004 in the studies;
  - a failing operator is reported as `INVALID_GRID`, tested for r < 0 with θk|r| ≥ 1 and for
    a central-difference Péclet failure;
  - `auto` switches to upwind.
- **Defect found and fixed:** the exact tie rule cycled at rounding level on 8,229 nodes. The
  fix is a rounding-bound tie rule plus a stationary stop, with a regression test. **[V]**

## 8. Theta discrepancy

Resolved (`theta-discrepancy.md`). **[V]**

- QuantLib's FD theta is a 0.99-day one-sided calendar difference (source, `Fdm1DimSolver`).
  For a European put it converges to the BSM 0.99-day forward difference (−0.0053742), not to
  the analytic theta (−0.0050582).
- The American instantaneous theta, **−0.47361**, is agreed by:
  - PDE calendar repricing and the PDE operator;
  - LR extrapolation;
  - QuantLib's own central differences.
- amopt's 0.99-day forward difference reproduces QuantLib's −0.47402.
- Phase 1C risk 27 is closed.

## 9. Dividend model decision

**ADR-0014.**
- **Model A:** spot drop; GBM between ex-dates.
- **Jump condition:** V(S, t_d−) = max(g(S), V(S − D, t_d+)).
- **S ≤ D:** limited liability, the stock is absorbed at 0.
- **Implementation:** ex-dates are exact grid levels; linear interpolation in ln S; escrow-adjusted
  boundary values.
- **Lattices** reject cash dividends rather than mix in escrowed conventions.
- **Verification:**
  - Monte Carlo of model A within 3 SE;
  - QuantLib's Spot model within 1.6e-5 after Richardson;
  - ex-date at 0⁺, D → 0, parity;
  - exercise of the American call only at t_d−;
  - huge-dividend limits;
  - the other engines refuse dividends.

All verification is model-consistent only; there is no market fit (WRDS pending). **[V]**

## 10. Performance

Single core, American put. **[V]** (convergence report §4)

| Engine | Time | Error | Peak memory |
|---|---|---|---|
| LR n = 16001 | ≈ 1.3 s | −2.8e-5 | 1.7 MB |
| CRR n = 16000 | 0.7–0.9 s | +1.0e-5 | — |
| PDE, 8,229 nodes × 2560 steps | ≈ 1.2–1.4 s | −5.2e-6 | 11 MB |

- Fixed during development: vectorising the boundary BSM values cut PDE time 5×.
- No Numba, C++ or new dependencies.

## 11. Tests and CI

**Local:** ruff and format clean; mypy --strict clean (51 files); 359 default; 81 reference; 10
benchmark; 30 property (dev profile). Phase 1C had 241 / 41 / 9, and every Phase 1C test is
preserved.

**Remote CI** on the PR head commit c284620:
https://github.com/Dev2943/beyond-black-scholes/actions/runs/50956457797

| Job | Interpreter (from the log, before and after) | Default | Reference | Benchmark |
|---|---|---|---|---|
| checks (3.12) | `expected Python 3.12; running 3.12.3` | 359 passed | 81 passed | 10 passed |
| checks (3.13) | `expected Python 3.13; running 3.13.14` | 359 passed | 81 passed | 10 passed |

Step 1 commit: run 50949214799, also green with both interpreters asserted. The commit adding
this report triggers a further run on the same branch.

## 12. Limitations

- **LR journal version not read.** The constants rest on QuantLib and the numerical check.
- **American time order** is about 1–1.3 in the PDE. No variable time-stepping.
- **Boundary resolution:** the exercise boundary is nodal only.
- **Rannacher restart** after ex-dates has no measured benefit.
- **LR theta** by repricing needs n ≳ 12801 and h_T ≈ 1e-3 T for American options.
- **Cash dividends** are FD only, with model A only. With σ = 0 or S = 0 they return
  `UNSUPPORTED`.
- **QuantLib terminal-date behaviour** has not been reported upstream; it is described as an
  observed QuantLib 1.40 behaviour.
- **Not implemented:** BAW and PSOR.

## 13. Roadmap and risk register

- `docs/roadmap.md`: 1D is marked done and awaiting review.
- `risk-register.md`:
  - B-2, B-3, B-4, B-5 and B-10 resolved;
  - new B-11 (BAW source) and B-12 (Longstaff-Schwartz table);
  - risks 23 and 27 closed;
  - new risks 28–35.

## 14. Verdict

**CONDITIONAL PASS.**

- **Every component whose sources were available is implemented and verified:**
  - LR;
  - the PDE with policy iteration;
  - discrete dividends;
  - the audit patch;
  - the benchmark promotion;
  - the theta resolution.
- **Conditions:**
  - the LR journal-version check (L-LR-2);
  - BAW, blocked on its source;
  - the American time order recorded as about first order rather than higher;
  - the Longstaff-Schwartz literature value still unchecked.

## 15. Recommended Phase 2 scope

Per the roadmap, Phase 2 is numerical validation.

1. **A convergence-regression harness:** stored study outputs with drift alerts, so a
   refactor cannot silently change an order or a constant.
2. **A synthetic market generator** (BSM and model-A dividends) with reproducible seeds, for the
   later validation harness (2V).
3. **American time accuracy:** variable or square-root time stepping, *after* its sources
   (Forsyth & Vetzal 2002; the arXiv:1210.5487 time change) are read and verified.
4. **Sub-grid interpolation of the exercise boundary**, and a cross-method boundary comparison
   (PDE vs LR vs CRR).
5. **Close L-LR-2 and B-11/B-12** through library access, then implement BAW as an
   approximation benchmark only.
6. **Unchanged:** no stochastic volatility, data or forecasting until Phase 2 is approved.
