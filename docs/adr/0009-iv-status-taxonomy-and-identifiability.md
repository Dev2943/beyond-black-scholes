# ADR-0009: IV status taxonomy and identifiability rule

**Status:** Accepted (Phase 1B) · **Date:** 2026-12-21

**Context.**
- "A small absolute pricing residual alone must never be sufficient."
- "A tiny premium is not automatically non-identifiable."
- Bid/ask uncertainty and economic non-identifiability must be represented.

**Decision.**
1. **Statuses (the master prompt's seven, unrefined):**
   - SUCCESS;
   - INVALID_INPUT;
   - PRICE_OUT_OF_BOUNDS;
   - BOUNDARY_SOLUTION: the price is within its precision of a no-arbitrage bound, so iv is 0 or
     ∞ and the precision interval is open on that side;
   - NOT_IDENTIFIABLE: the root exists but σ is too uncertain, or T = 0, S = 0, or the bid/ask
     band spans both bounds. iv is NaN and `root` is kept for inspection;
   - BRACKET_EXHAUSTED: σ would exceed `sigma_max`, or no finite lower bracket exists;
   - NON_CONVERGENCE: max_iter was reached, or the residual is inconsistent with the price
     precision.

   No refinement was needed. The economic case is a reason string under NOT_IDENTIFIABLE, and
   the bid/ask interval is a separate field.
2. **Precision model:**
   - the quote's relative precision (default ε), with an absolute subnormal floor;
   - parity rounding;
   - the kernel error bound 32ε + 4ε|ln b|;
   - the rounding of x.

   All are propagated to σ through the elasticity, exactly when the first-order result exceeds
   10⁻³.
3. **SUCCESS needs all four:**
   - (i) bracket convergence;
   - (ii) a residual within that precision, plus elasticity·tol(u);
   - (iii) relative σ-uncertainty ≤ `max_rel_uncertainty` (default 1e-4);
   - (iv) no band that spans both bounds.
4. **Verification invariant:** SUCCESS ⇒ |σ̂ − σ| ≤ 2·uncertainty·σ + 4 ulp. It is tested on
   mpmath-rounded prices and stress-tested (1,000 examples × 5 seeds).

**Consequences.**
- \+ Measured false successes: 0 on 792 grid points, 16 regression cases and all property runs,
  after fix F2.
- − The 1e-4 default is a policy choice. Callers with looser needs can raise it, and the reported
  uncertainty lets them judge.
