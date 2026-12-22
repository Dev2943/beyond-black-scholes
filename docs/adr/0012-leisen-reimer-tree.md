# ADR-0012: Leisen-Reimer tree (Phase 1D-A)

Status: accepted (Phase 1D), pending user approval
Date: 2026-12-21

## Context

Phase 1C delivered CRR, whose European convergence oscillates and whose American values are hard
to extrapolate. Blocker B-2 was the unverified Peizer-Pratt constants.

## Decision

1. `amopt.pricing.lattice.lr.LREngine` implements Leisen & Reimer's tree with equations
   (24:1)–(24:4) of the 1995 working paper and the Peizer-Pratt method-2 inversion, in the form
   verified against QuantLib 1.40's source and numerically (literature.md, L-LR-1/3/4). Blocker
   B-2 is resolved for the working paper and an independent implementation. Verification
   against the 1996 journal version stays open (L-LR-2).
2. **Odd n is required.** An even n raises `ValueError` at configuration time. It is never
   silently changed (QuantLib 1.40 silently uses n + 1).
3. The LR engine shares `_tree.TreeSpec` / `induct` / `tree_greeks` with CRR. Node prices come
   from log-factors and probabilities from stable tails. Saturated probabilities return
   `INVALID_LATTICE`.
4. Theta comes from calendar-time repricing, because ud ≠ 1. Delta and gamma come from the actual
   node spots, which is QuantLib's formula.
5. No Richardson option is built in. The American error is monotone first order, so
   (N V_N − n V_n)/(N − n) is applied by callers (benchmark, studies), not by the engine.
6. Cash dividends are rejected (`UNSUPPORTED`; ADR-0014).

## Consequences

- European LR is the engine of choice for lattice European prices: second order, no oscillation.
- For American options LR is first order. Its value lies in monotone, extrapolable convergence,
  not in a higher order.
