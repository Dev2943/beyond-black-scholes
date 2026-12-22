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

**Amendment (Phase 1C corrective patch, audit finding 4).** At σ√T = 0 the kink F = K is
classified three ways (mathematics.md §3.1; tests in `test_bsm_unit.py` and
`test_bsm_properties.py`):
- **true kink:** S == K and r == q. For float inputs ln(S/K) is transcendental unless S = K, so
  F = K cannot hold any other way. Status `UNDEFINED`.
- **side unresolved:** |x| is within its rounding bound 2ε(2|ln S/K| + |(r−q)T| + |x|/2) (+ε
  away from the money). Status `UNRESOLVED_KINK`, value NaN.
- **side resolved:** exact one-sided values with `EXACT_LIMIT`.

The previous rule treated every |x| ≤ 4ε(1 + …) as a kink. That flagged resolvable cases such as
S = 100.00000000000001, K = 100, r = q = 0 as undefined, and reported a guessed vega of 39.9
where the true one-sided vega is 0.

Validation: 20,000 random near-kink cases (±40 ulps) had 0 wrong sides against 60-digit
arithmetic. 11% were unresolved, all with true |x| < 1e-14.

New statuses from ADR-0010: `OUT_OF_DOMAIN`, `OVERFLOW`, `NUMERICAL_FAILURE`.
