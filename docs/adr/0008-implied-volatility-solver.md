# ADR-0008: Implied-volatility formulation and default solver

**Status:** Accepted (Phase 1B) · **Date:** 2026-12-21

**Context.**
- The old solvers stopped on an absolute price error below 1e-8, so they returned their initial
  guess for small premiums.
- The master prompt asks for Brent, bisection and safeguarded Newton to be compared, with a
  bracketed default.
- Phase 0's register R2 targeted Jäckel's algorithm.

**Decision.**
1. **Formulation:**
   - convert the quote to the OTM-equivalent price by parity;
   - normalise by e^{−rT}√(FK);
   - solve ln b(x_e, e^u) = ln b* in u = ln(σ√T).

   ln b keeps relative precision down to 1e-308. ln s makes the map close to linear, with
   positive derivative equal to the elasticity.
2. **Shared machinery for all three solvers:**
   - the bracket comes from tail asymptotics and is verified by sign;
   - the stopping rule is a bracket width in u of ≤ 4ε max(1, |u|);
   - the acceptance rules are those of ADR-0009.

   Bisection, Brent (zeroin) and safeguarded Newton are all in-house, so their iteration counts
   and final brackets are comparable.
3. **Default: Brent.**

   | | Brent | Safeguarded Newton | Bisection |
   |---|---|---|---|
   | Iterations p95 (6,000 cases; s > 3 excluded) | ≤ 12 | 30–48 in wings and tails | about 52 |
   | Iterations p95 at s > 3 | 34 | — | — |
   | Median iterations | — | 6–8 | — |
   | p95 latency vs Brent | — | 1.9–2.8× | about 4× slower overall |

   Statuses were identical across all three methods. The others remain selectable.
4. **Jäckel's rational method** stays a documented candidate for a future speed-up. It needs
   profiling evidence first (C12).

**Consequences.**
- \+ IV is bracketed and guaranteed on every identifiable input.
- \+ Premiums of 1e-157 invert to ≤ 4e-16.
- − About 120 µs per inversion in Python.
- − The OTM transform cannot recover time value that the quote's own rounding has destroyed.
  That is reported, not hidden (ADR-0009).
