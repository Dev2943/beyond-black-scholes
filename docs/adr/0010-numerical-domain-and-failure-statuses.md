# ADR-0010: Supported numerical domain and structured numerical failures

**Status:** Accepted (Phase 1C corrective patch) · **Date:** 2026-12-21

**Context.** The independent audit of commit 5eab433 found three inputs that returned NaN or
infinity with OK or ANALYTIC statuses (finding 3):
- σ√T = ∞;
- σ = 1e-320, where gamma ≈ 4e317;
- S = K = 1e308 with r = q = −1, where S e^{−qT} = ∞.

The Phase 1C domain sweep then found three kernel defects at the domain's edges
(kernel-derivation.md §5).

**Decision.**
1. **Supported domain.** Inputs must be finite and valid, and also satisfy:
   - |rT|, |qT| and |ln(S/K)| ≤ 700;
   - ln(S e^{−qT}) and ln(K e^{−rT}) ≤ ln(1e300);
   - σ√T ≤ 1e150.

   Inside this domain every exponential in the closed forms is finite. Prices are bounded by
   1e300, which leaves headroom for Greeks that multiply by T or σ.
2. **Statuses.** Valid inputs outside the domain get `Regime.OUT_OF_DOMAIN` and
   `PriceStatus.OUT_OF_DOMAIN` / `GreekStatus.OUT_OF_DOMAIN`. The `InputIssue` flags name which
   limit failed: `CARRY_`, `MONEYNESS_`, `TOTAL_VOL_` or `SCALE_OUT_OF_RANGE`. Invalid inputs
   (negative S, non-finite values, …) keep `INVALID_INPUT`.
   **Behaviour change:** carry and moneyness violations used to be `INVALID_INPUT`. The tests
   were updated deliberately and the change is recorded here.
3. **A Greek whose true value exceeds float64 range** is ±∞ with `GreekStatus.OVERFLOW`.
4. **Final guard.** Any non-finite price or Greek that would otherwise carry OK, ANALYTIC,
   EXACT_LIMIT or UNDERFLOW becomes `NUMERICAL_FAILURE`. None has been observed on a
   4,000-point log-uniform sweep spanning 600 decades of every input.
5. **IV uses the same domain**, via the new `IVStatus.OUT_OF_DOMAIN`. It also requires
   σ_max √T ≤ 1e150.

**Consequences.**
- \+ A caller can rely on this rule: a status of OK means the number is finite.
- \+ The domain is documented and tested at its edges.
- − Some mathematically meaningful inputs, such as S = 1e305, get a structured refusal instead
  of an answer. That is the trade-off for not needing arbitrary precision.
