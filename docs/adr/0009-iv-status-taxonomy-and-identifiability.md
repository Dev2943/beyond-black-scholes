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

**Amendment (Phase 1C corrective patch, audit findings 2 and 5).**

1. **Deterministic prices** (T = 0, or S = 0 with T > 0):
   - The quote is first compared with the unique deterministic value: the intrinsic value, or
     0 / K e^{−rT}.
   - It is consistent if it matches within ε|price| + 2ε(S + K) or 2ε·K e^{−rT} (plus the
     subnormal floor).
   - A mismatch is `PRICE_OUT_OF_BOUNDS`.
   - Only a consistent quote is `NOT_IDENTIFIABLE`, with interval [0, ∞) of kinds
     (ZERO, INFINITY). `deterministic_price` carries the value.
2. **Interval endpoints have meanings** (`BoundKind`):
   - `ZERO` and `INFINITY` are mathematical no-arbitrage boundaries.
   - `SEARCH_CAP` (the value reported is σ_max, never ∞) and `SEARCH_FLOOR` are limits of the
     finite search.
   - `UNRESOLVED`: that edge's own inversion did not converge.
   - `FINITE`: an ordinary endpoint.

   This fixes three places where a search cap was returned as σ = ∞: the precision-interval
   edge, a band edge that hit BRACKET_EXHAUSTED, and the lower edge of an upper-bound solution.
3. **Four questions reported separately**, as `IVResult` fields:
   - `converged`;
   - `numerically_identifiable`;
   - `economically_identifiable`: True if the band maps to a finite interval, False if it spans
     ZERO..INFINITY, None if it is partly bounded or no band was given;
   - mathematical boundary vs search limit: via the `BoundKind` endpoints.

   `status` remains the single summary.
4. **New status `OUT_OF_DOMAIN`** (ADR-0010). Carry and moneyness violations previously returned
   INVALID_INPUT.

All new fields have defaults, so existing calls and attribute access are unchanged (backward
compatible).
