# Risk and unresolved-issues register after Phase 1D

This supersedes the status columns of docs/phase1c/03-risk-register.md.

## Blockers

| ID | Blocker | Status after 1D | Next action |
|---|---|---|---|
| B-2 | Leisen-Reimer Peizer-Pratt constants | **Resolved** for the working paper (tree, odd n) and an independent implementation (QuantLib 1.40 source), plus a numerical O(n⁻²) inversion check. The 1996 journal version has **not been read** (L-LR-2) | Dev: UMass library copy of Applied Math. Finance 3(4):319–346, to close L-LR-2 |
| B-3 | PSOR convergence for a non-symmetric operator | **Closed by design**: policy iteration needs only an M-matrix, which is checked numerically. PSOR is not implemented | Only if PSOR is ever needed |
| B-4 | Rannacher step count | **Resolved** for European payoffs: Giles & Carter (2006) give four half-steps, and the measurements agree. For American options the effect is measured only (time order about 1–1.3) | — |
| B-5 | Discrete-dividend model choice | **Resolved**: ADR-0014 (model A, jump condition, FD only) | — |
| B-7 | WRDS / OptionMetrics access | Open, **time-critical** (graduation Dec 2026) | Dev |
| B-10 | American put benchmark promotion | **Resolved**: register revision 3, independently reproduced, 4.486674 ± 5e-6 | — |
| B-11 | BAW approximation benchmark | **Still blocked**: the full text was not fetchable in this session (URL refused, no open copy found). Not implemented | Dev: attach the PDF to the chat, then verify the formulas and implement it as a labelled approximation |
| B-12 | Longstaff & Schwartz (2001) Table 1 | **Partly resolved**: registered separately as the 50-date Bermudan benchmark, 4.478 ± 5e-4, reproduced by amopt CRR and LR lattices (4.47781). The transcription is not yet checked against the paper | Dev: attach the PDF |

## Risks and issues

| # | Issue | Status |
|---|---|---|
| 23 | QuantLib binomial American put < its European put (r = −1%, q = −0.5%) | **Source cause identified**: QuantLib 1.40 skips the terminal payoff of its American lattice whenever (T/n)·n rounds below T (exact `now <= stoppingTimes_[1]` comparison). Not specific to negative rates. Reproduced independently to 2.6e-11. Described as an observed QuantLib behaviour; **not reported upstream**. amopt is unaffected. References use only exact-grid step counts |
| 27 | American theta: lattice vs QuantLib FD gap of about 1e-3 | **Closed**: QuantLib FD theta is a 0.99-day forward difference (source). The instantaneous theta −0.47361 is agreed by PDE (two estimates), LR and QuantLib central differences |
| 28 (new) | Policy iteration cycled in float64 (an exact tie rule at rounding-level residuals) | **Fixed**: rounding-bound tie rule plus a stationary stop; regression test on 8,229 nodes |
| 29 (new) | American FD time order is only about 1–1.3 (CN with any start-up) | Observed, not hidden. Extrapolations use observed orders. A remedy (variable time steps, cf. Forsyth & Vetzal, or a time change) is a Phase 2 candidate, after its sources are verified |
| 30 (new) | CN Greeks for American options oscillate when k/h² is large | Observed (M ≤ 400 at h = 8.2e-4). Use BE or finer k for Greeks; documented |
| 31 (new) | LR theta by repricing needs a larger bump than 1e-4 T at moderate n for American options | Observed; documented in theta-discrepancy.md. The default bump is kept, and the PDE is the theta reference |
| 32 (new) | Rannacher restart after ex-dates shows no measurable benefit | Kept as the default; recorded as a finding, not a justification |
| 33 (new) | Dividend boundary values use escrow-adjusted BSM (a model-B formula) at the far ends | Boundary approximation only (ADR-0014 item 7). It is exact in the linear and worthless limits; the domain study shows no sensitivity |
| 34 (new) | Cash dividends unsupported in the lattices | By design (ADR-0014): explicit `UNSUPPORTED` |
| 35 (new) | QuantLib tree drift is a numerically differentiated forward (error 1.2e-12) | Reference tests feed QuantLib's drift to amopt, so the two get identical inputs |
| 15, 18, 19, 22, 24–26 | carried from Phase 1C | unchanged |
| 36 (audit patch) | Dividend theta was an expiry sensitivity | **Fixed**: calendar theta, one-sided at ex-date crossings; regression against independent quadrature |
| 37 (audit patch) | European PDE accepted a non-M-matrix operator and a negative price | **Fixed**: M-matrix check for all contracts; output guard; CN monotonicity diagnostics |
| 38 (audit patch) | ZeroDivision / Overflow on degenerate grids | **Fixed**: validation before arithmetic or allocation |
| 39 (audit patch) | PI stationary stop without a residual test | **Fixed**: scaled primal, dual and complementarity acceptance |
| 40 (audit patch) | Linear dividend interpolation made near-ex-date theta erratic | **Fixed**: cubic-spline jump plus at least 8 steps per segment (measured) |
| 41 (new) | The cubic spline can overshoot slightly where V ≈ 0 | Covered by the output guard and `negative_grid_nodes`; none observed in tests |
