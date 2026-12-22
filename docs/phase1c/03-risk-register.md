# Risk and unresolved-issues register after Phase 1C

This supersedes the status columns of `docs/phase1ab/08-blocker-and-risk-register.md`.

## Blockers

| ID | Blocker | Status after 1C | Next action |
|---|---|---|---|
| B-2 | Leisen-Reimer Peizer-Pratt constants unverified | Open; blocks 1D LR | Dev: UMass library request for Leisen & Reimer (1996) |
| B-3 | PSOR convergence theory for a non-symmetric operator | Open; blocks 1D PDE | locate the non-symmetric M-matrix result, or use policy iteration |
| B-4 | Rannacher step count; "Waterloo group" uncited | Open | find a verifiable source, or measure the order empirically |
| B-5 | Discrete-dividend model choice | Open | ADR before 1D |
| B-6 | GitHub repo and remote CI | **Resolved**: public repo, CI asserts the interpreter in both jobs | — |
| B-7 | WRDS / OptionMetrics access (graduation Dec 2026) | Open, **time-critical** | Dev |
| B-10 (new) | American put benchmark promotion needs a second amopt method | Open; 1D | LR or PDE in Phase 1D |

## Risks and issues

| # | Issue | Status |
|---|---|---|
| 15 | Cross-platform reproducibility | NumPy SIMD position-dependence documented (ADR-0005). CI now genuinely runs 3.12.3 and 3.13.14 |
| 16 | **CI ran 3.12 in both matrix jobs until this patch** (audit finding 1) | **Fixed**; the interpreter is asserted before and after the tests |
| 18 | QuantLib's tail Greeks and negative deep-OTM prices | Unchanged; QuantLib is always scored against mpmath |
| 19 | Kernel identity not from literature | Proved independently; quadrature error measured, not bounded |
| 22 (new) | QuantLib "crr" uses a log-drift probability, not the paper's | Documented; `Probability.LOG_DRIFT` gives like-for-like comparison |
| 23 (new) | QuantLib's binomial American put < its European put at r = −1%, q = −0.5% | Documented (U-3). QuantLib FD and amopt agree; not investigated in QuantLib's source |
| 24 (new) | CRR convergence rate is not a reliable single number (0.49–1.48 observed) | Raw odd/even errors are reported; odd/even averaging recommended; no forced band |
| 25 (new) | Richardson often worsens CRR (25 of 36 cases) | Off by default; diagnostic only |
| 26 (new) | Lattice σ-monotonicity is only *observed* | Asserted as observed; T-monotonicity at fixed n is violated (documented counterexample) |
| 27 (new) | American Θ: lattice and QuantLib FD differ by ~1e-3 relative, not shrinking with n | Neither is claimed beyond ~1e-3; needs an independent Θ reference in 1D |
| 28 (new) | Boundary resolved only to node spacing; sawtooth across parity | Documented; per-parity monotone test |
| 29 (new) | Repo is public | No credentials or licensed data committed. Visibility is changed only with Dev's approval |
