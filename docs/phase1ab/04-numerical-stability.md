# Numerical stability and edge-case report (Phase 1A/1B)

Raw data: `data/accuracy_report.json`, produced by `scripts/phase1ab/accuracy_report.py`.

## 1. Failure mechanisms investigated

| Mechanism | Where it bites | Treatment in amopt | Evidence |
|---|---|---|---|
| Catastrophic cancellation, OTM | F N(d1) − K N(d2) for small premiums; loses log₁₀(\|d1\|/s) digits | Normalised OTM kernel (K1). Positive-integrand quadrature (K2) when the erfcx ratio is > ½ | §2: max relative error 5.7e-13 vs 5.8e-10 for the textbook formula |
| Cancellation, ITM | the same difference near its upper value | OTM price plus parity; K e^{−rT} expm1(x) for \|x\| ≤ 1 | conditioning-scaled error ≤ 2.3 (§2) |
| Near-ATM, tiny σ√T | N(d1) − N(d2) ≈ s φ | u-quadrature regime of (K2) | kernel study: u-regime excess ≤ 9.4ε |
| Normal-tail accuracy | ndtr is relatively accurate; 1 − N is not | each Greek uses its own tail N(±d), never 1 − N | QuantLib comparison §3 |
| Underflow | premiums < 2.2e-308 | log-space assembly; `PriceStatus.UNDERFLOW` | flags correct on all 602 underflowing points |
| Overflow | e^{−rT}, S/K, exp of large exponents | domain \|rT\|, \|qT\|, \|ln S/K\| ≤ 700 (else `INVALID_INPUT`); ln S − ln K fallback | unit tests |
| ln(S/K) rounding | S ≈ K | log1p((S−K)/K); S − K is exact by Sterbenz's lemma | — |
| Near-zero T, near-zero σ | d1 = x/s overflows or is 0/0 | explicit EXPIRY and ZERO_VOL regimes; x/s → ±∞ handled by ndtr(±∞) | unit tests; σ → 0 continuity test |
| Kinks | T = 0 with S = K; s = 0 with F = K | Greeks `UNDEFINED`; side unresolvable within the rounding of x → `UNDEFINED` | unit tests |
| Subnormal prices in IV | relative precision < 53 bits | absolute floor of 2 × 5e-324 in the precision model | Hypothesis stress-test finding F2 (§5) |
| Elasticity overflow in IV | s·∂b/∂s / b with b, s ≈ 1e-311 | formed in log space | Hypothesis finding F1 (§5) |

## 2. Price accuracy against 60-digit mpmath

`cond` = |V| + Σᵢ |xᵢ ∂V/∂xᵢ|: the first-order change in V when every input is perturbed by one
unit of relative rounding. An error ≤ a few ε·cond means the routine is as accurate as the
inputs allow.

| Grid (2,000 seeded points each) | Metric | amopt max | amopt p99 | textbook max | textbook p99 |
|---|---|---|---|---|---|
| standard: \|ln K/S\| ≤ 1, T ∈ [0.01, 10], σ ∈ [0.05, 1.6] | relative error | 2.8e-13 | 1.1e-13 | 4.5e-10 | 1.0e-10 |
| | err / (ε·cond) | 2.32 | 1.43 | 267 | 112 |
| extreme: \|ln K/S\| ≤ 3, T ∈ [1e-4, 20], σ ∈ [1e-3, 5] | relative error | 5.7e-13 | 1.2e-13 | 5.8e-10 | 1.1e-10 |
| | err / (ε·cond) | 1.88 | 0.99 | 247 | 121 |

The 563 extreme-grid points and 39 standard-grid points whose true price is below 2.2e-308 all
carry `UNDERFLOW`. No representable price was flagged, and no underflowed price went unflagged.

The textbook *absolute* error is similar to amopt's: both are ~ε·(S+K). The difference is in
relative terms and only in the tails, which is exactly where implied volatility needs it.

## 3. Kernel accuracy by regime

6,000 points, ln b ∈ [−1.0e6, −0.15], against 50-digit mpmath.

| Regime | n | max relative error of b | max excess over 2ε\|ln b\| (in ε) |
|---|---|---|---|
| direct erfcx (ratio ≤ ½, a ≥ 0) | 529 | 5.7e-14 | 1.6 |
| direct erfc (ratio ≤ ½, a < 0) | 159 | 1.8e-15 | 0.6 |
| quadrature w (a ≥ 1) | 2,776 | 2.3e-10 * | 5.4 |
| quadrature u (a < 1) | 2,536 | 3.6e-15 | 9.4 |

\* Points with ln b down to −10⁶, where the 2ε|ln b| exponent rounding alone is 4e-10. The
excess column shows the algorithm adds at most 9.4ε. The IV engine budgets 32ε + 4ε|ln b|
(a 2× margin on both parts).

## 4. Tolerance policy

The policy is conditioning-aware, with no silent floors.

1. **Prices:** |err| ≤ C·ε·cond with C = 16. The measured max is 2.3, so the margin is 7×.
   - There is no absolute floor.
   - A true price below 2.2e-308 must carry `UNDERFLOW` instead of passing a tolerance.
2. **Greeks vs mpmath:** |err| ≤ 4096·ε·|G|. The measured max is 5.8e-13 ≈ 2,600ε.
   - The large constant is justified by §G3 of the Greeks report: errors equal the
     inherent 1-ulp input sensitivity, which grows like d1².
   - There is no floor; Greeks below 2.2e-308 must carry `UNDERFLOW` or be analytic zeros.
3. **Properties** (parity, bounds, monotonicity, convexity, homogeneity): the tolerance is
   c·ε·(S e^{−qT} + K e^{−rT}). The scale is stated per test, with c ∈ {16, 32, 64}.
4. **QuantLib:** C·ε·cond + 4ε·(S e^{−qT} + K e^{−rT}). The second term is QuantLib's own measured
   textbook error (≤ 1.8, §2 of the comparison report).
5. **Benchmark register:** each entry carries its own tolerance and written justification.
   No tolerance was loosened in this phase.

## 5. Failures found during development, and their resolutions

Nothing was hidden by loosening a tolerance or deleting a test.

| # | Found by | Symptom | Root cause | Fix |
|---|---|---|---|---|
| F1 | Hypothesis, ci profile | `OverflowError` in IV for q = 2.2e-311 (x subnormal) | elasticity s·exp(log vega − log b) overflowed | log-space elasticity, vega and tail terms |
| F2 | Hypothesis, dev profile, 1,000 examples | IV reported SUCCESS with error 2.0e-8 against a claimed uncertainty of 3e-15 (K/S = e^{3.69}, price ≈ 1e-317) | **a false SUCCESS**: subnormal price precision was modelled as ε relative | absolute floor of 2 × 5e-324 in the precision model. This is the class of error the "never falsely report success" requirement targets; the stress run caught it |
| F3 | Hypothesis, dev profile | scalar and vector price differ by 1.27 ulp for the same input | NumPy's SIMD exp/log loops give position-dependent rounding (same input at positions 0 and 4 of a length-6 array) | test changed from bitwise to a few-ulp bound scaled by the tail factor, and documented. **This is not a loosening of a correctness tolerance:** a bitwise claim was false and was withdrawn |
| F4 | property test | Newton reported NON_CONVERGENCE where Brent and bisection succeeded | residual check ignored that the root is resolved only to tol(u) | residual allowance + 2·elasticity·tol(u) |
| F5 | IV unit test | bid/ask interval came back as (0, ∞) | band-edge inversion passed `max_rel_uncertainty = inf` into the finiteness validation | validation accepts inf for that setting |
| F6 | unit test | σ = 0 kink Greeks were never undefined, because x == 0 is measure-zero in float64 | the kink test compared x exactly to 0 | kink = \|x\| within its rounding bound |
| F7 | QuantLib test | difference of 4e33 in units of ε·cond | QuantLib's own error in deep tails (negative prices) | the test scores both libraries against mpmath; the tolerance includes QuantLib's measured error |
| F8 | kernel study | the 2ε\|ln b\| error budget was used to 98.5% | exponent rounding coefficient set too tight | coefficient raised to 4ε, for a 2× margin |

Hypothesis stress run: profile `dev` (1,000 examples per test), seeds 12345, 1, 2, 3 and 4.
All 20 property tests pass after F1–F3.

## 6. Determinism notes

- The same array in the same layout gives identical results run to run. ADR-0005 holds on this
  platform.
- The **same input at a different position in an array** can differ by about 1 ulp (F3).
  Downstream hashing of results (manifests) must therefore hash inputs and code, not
  floating-point outputs, or compare outputs to tolerance.
- BLAS: `OPENBLAS_NUM_THREADS=1` in this workspace. The quadrature uses a 48-element `@` per row.
  A different BLAS or thread count may change summation order at the ulp level.
