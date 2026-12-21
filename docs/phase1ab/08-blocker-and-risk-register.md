# Updated blocker and risk register (after Phase 1A/1B)

This supersedes the status columns of `docs/phase0/08-risk-register.md`. That file is kept as
the Phase 0 record.

## Blockers

| ID | Blocker | Blocks | Status after 1A/1B | Owner and next action |
|---|---|---|---|---|
| B-1 | Perplexity and ChatGPT research not provided | roadmap reconciliation, Merton | **Resolved.** Handover read in full; reconciliation in `01-research-reconciliation.md`; Merton reproduced | — |
| B-2 | Leisen-Reimer Peizer-Pratt constants unverified; P2's formula was "written from memory" | Phase 1D (LR) | Open | Dev: request Leisen & Reimer (1996), *Appl. Math. Finance* 3(4), through the UMass library |
| B-3 | PSOR convergence theory assumes symmetry; the BS operator is not symmetric | Phase 1D (PDE) | Open | Claude: find the non-symmetric M-matrix result, or use policy iteration / Brennan-Schwartz with a cited proof |
| B-4 | Rannacher start-up step count unverified; P2a's "Waterloo group" reference has **no citation** | Phase 1D | Open, and worse: the cited source is not identifiable | Claude: locate a verifiable publication, or measure order by experiment and label it as such |
| B-5 | Discrete-dividend model choice (floor, capped, escrowed, proportional; P3 §1.5 / D5) | Phase 1D, surfaces | Open | ADR before 1D. P3's "floor with interpolation" is a proposal, not a decision |
| B-6 | GitHub repo `beyond-black-scholes` does not exist; CI has never run remotely | remote CI, review | Open | **Dev:** authorise creation (private) and push; see the verification report §J |
| B-7 | WRDS / OptionMetrics access for MSBA unconfirmed; **graduation is Dec 2026** | real-data phases 4, 5, 7, 8, 10 | Open and **time-critical** (C14) | **Dev, this week:** ask UMass Libraries / Isenberg about (i) OptionMetrics entitlement for MSBA, (ii) which IvyDB tables, (iii) access and retention after graduation |
| B-8 | Merton benchmark had no inputs | Phase 1B benchmark | **Resolved.** Revision 2, `independently_reproduced` | — |
| B-9 | Bjerksund-Stensland 2002, Andersen and COS sources unread | Phase 6 | Open, not urgent | before Phase 6 |

## Risks (changes from Phase 0)

| # | Risk | Change |
|---|---|---|
| 1 | Research documents missing | Closed (B-1) |
| 2–5 | LR, PSOR, Rannacher, dividends | Unchanged; now B-2 to B-5 |
| 13 | Public bsm-pricer README claims every Greek is FD-checked | Unchanged; the old project is untouched as instructed. amopt now does check all five |
| 14 | Public bsm-pricer IV small-premium bug | Unchanged in the old repo. Quantified: 418 of 792 grid points silently wrong (Newton). Fixing it there needs your approval |
| 15 | Cross-platform numerical reproducibility | **Sharpened:** NumPy SIMD position-dependence (1.27 ulp) found; ADR-0005 amended |
| 16 | No remote CI | B-6 |
| 18 (new) | QuantLib's tail Greeks have large relative errors (up to 1e+265) and it returns negative deep-OTM prices | Use QuantLib only on well-conditioned grids, and always score it against mpmath, not as ground truth |
| 19 (new) | The kernel identities (K1) and (K2) are my own derivation, not checked against a publication | Verified numerically (V-NUM) on 6,000 points vs 50-digit mpmath. Recorded as R11 in the math register |
| 20 (new) | The 1e-4 identifiability threshold is a policy choice | Documented in ADR-0009; callers can change it; uncertainty is always reported |
| 21 (new) | Scalar API latency (about 150 µs) could tempt a premature native rewrite | Rule: profile first; current profile in the performance report |
