# ADR-0007: BSM conventions, degenerate regimes and Greek statuses

**Status:** Accepted (Phase 1A) · **Date:** 2026-12-21

**Context.**
- The old `bsm-pricer` documented theta with the opposite sign to the one it computed.
- Perplexity Part 2 originally used intrinsic value as the σ → 0 limit (wrong when r or q ≠ 0).
- The master prompt requires undefined Greeks to be distinguished from Greeks that are truly zero.

**Decision.**
1. **Units and conventions:**
   - vega per 1.00 of σ;
   - rho per 1.00 of r;
   - theta = ∂V/∂t = −∂V/∂T per year.

   Per-day, per-vol-point and per-basis-point figures are the caller's division. These are the
   QuantLib `AnalyticEuropeanEngine` conventions, and the comparison report verifies they match.
2. **Regimes**, evaluated in this precedence order:
   - `INVALID`: NaN plus an `InputIssue` bit-flag. Elements never raise or contaminate their
     neighbours.
   - `EXPIRY`: intrinsic value.
   - `ZERO_SPOT`.
   - `ZERO_VOL`: the discounted deterministic payoff (S e^{−qT} − K e^{−rT})⁺.
   - `NORMAL`.
3. **Greek statuses:**
   - `ANALYTIC`;
   - `EXACT_LIMIT`: a true zero or a one-sided limit;
   - `UNDEFINED`: NaN, for a kink or a divergence;
   - `UNDERFLOW`: mathematically non-zero but below 2.2e-308;
   - `INVALID_INPUT`.

   At a zero-vol kink whose side cannot be resolved within the rounding of x, the Greek is
   `UNDEFINED` rather than a guess.
4. **Supported domain:**
   - S ≥ 0, K > 0, T ≥ 0, σ ≥ 0, and any finite r and q;
   - |rT|, |qT| and |ln S/K| ≤ 700, so every exponential stays finite.
5. **Numerics:** the price is assembled from the normalised OTM kernel plus put-call parity
   (mathematics.md §1). Each Greek uses its own tail N(±d) and never 1 − N.

**Consequences.**
- \+ Every value a caller sees has a stated meaning.
- \+ The convention errors found in Phase 0 cannot recur silently: high-precision FD tests pin
  all five Greeks.
- − Callers must check statuses before treating NaN as a bug.
- − Scalar calls carry NumPy overhead, about 150 µs.
