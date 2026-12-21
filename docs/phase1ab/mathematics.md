# Phase 1A/1B: mathematical derivations

Notation:
- S is the spot, K the strike and T the time to expiry in years.
- r and q are the continuously compounded rate and dividend yield; both may be any sign.
- σ ≥ 0 is the volatility.
- F = S e^{(r−q)T} is the forward and x = ln(F/K) the log forward-moneyness.
- s = σ√T is the total volatility.
- D_r = e^{−rT} and D_q = e^{−qT} are the two discount factors.
- N is the standard normal CDF and φ its density.

Every formula below is implemented in `src/amopt/pricing/` and checked numerically. The section
cross-references give the tests and reports.

---

## 1. European price (register R1)

d1 = x/s + s/2, d2 = d1 − s,

C = S D_q N(d1) − K D_r N(d2),   P = K D_r N(−d2) − S D_q N(−d1).

**Status:** `V-NUM`.
- Agrees with 60-digit mpmath to ≤ 2.3 ε·cond on 3,400 points.
- Agrees with QuantLib's analytic engine (Phase 0) to ≤ 1.4e-14.
- The analytic Greeks match high-precision finite differences of the price (§4).

### 1.1 Normalised out-of-the-money form

Write C = D_r √(FK) · b_C(x, s), where

b_C(x, s) = e^{x/2} N(x/s + s/2) − e^{−x/2} N(x/s − s/2).

The put satisfies b_P(x, s) = b_C(−x, s): swap F and K and use N(−z) = 1 − N(z). So **one
function**, evaluated at x_e = −|x| ≤ 0, gives the out-of-the-money option for any input. Write
it b(x_e, s). The in-the-money option is that OTM price plus the forward intrinsic value, by
put-call parity:

C − P = S D_q − K D_r = K D_r (e^x − 1) = K D_r expm1(x).

The expm1 form is used when |x| ≤ 1, where S D_q − K D_r would cancel.

Bounds: 0 < b(x_e, s) < e^{x_e/2}. The upper bound is the σ → ∞ limit, where the OTM call tends
to min(S D_q, K D_r).

### 1.2 The cancellation-free kernel

**The cancellation problem.** Use the scaled complementary error function
erfcx(z) = e^{z²} erfc(z) and N(z) = ½ erfc(−z/√2). Define a = −d1/√2 and h = s/√2, so that
−d2/√2 = a + h. Then

e^{x/2} N(d1) = ½ e^{x/2 − a²} erfcx(a),   e^{−x/2} N(d2) = ½ e^{−x/2 − (a+h)²} erfcx(a + h).

The identity d1² − d2² = 2x gives x/2 − a² = −x/2 − (a+h)² = −x²/(2s²) − s²/8. Hence

**b = ½ · exp(−x²/(2s²) − s²/8) · D(a, h),   D(a, h) = erfcx(a) − erfcx(a + h).**   (K1)

The Gaussian factor is formed in log space, so b no longer underflows early. The difference D
still cancels when erfcx(a + h) ≈ erfcx(a), which happens when:
- the option is deep OTM (a large): the relative loss is ≈ h/a;
- the total volatility is tiny near the money (h small).

Both cases lose log₁₀(1/(1 − ratio)) digits, where ratio = erfcx(a+h)/erfcx(a).

**An integral with a positive integrand.** Take erfcx(z) = (2/√π)∫₀^∞ e^{−u² − 2zu} du for any
real z (complete the square). Then

D(a, h) = (2/√π) ∫₀^∞ e^{−u² − 2au} (1 − e^{−2hu}) du.   (K2)

For h > 0 the integrand is non-negative everywhere, so no cancellation is possible.
1 − e^{−2hu} is evaluated as −expm1(−2hu).

**Evaluation.**
- If erfcx(a+h) ≤ ½ erfcx(a), the loss in (K1) is at most one bit, and (K1) is used directly.
  - For a ≥ 0 it uses the erfcx form.
  - For a < 0 it uses the equivalent erfc form ½[e^{x/2} erfc(a) − e^{−x/2} erfc(a+h)]. This
    avoids the large exponents of the erfcx form when s is large.
- Otherwise (K2) is evaluated by 48-point Gauss-Legendre quadrature:
  - for a ≥ 1, in w = 2au on [0, 45]. The integrand is e^{−w} e^{−w²/(4a²)} (1 − e^{−hw/a})/(2a).
    Truncation costs ≈ 46 e^{−45} relative, about 1e-18.
  - for a < 1, in u on [0, 9.5]. Here a ≥ −h/2, because x_e ≤ 0, and the cancellation region
    needs h ≲ 0.7, so the integrand is smooth. Truncation is below e^{−90}.

**Measured accuracy.** On 6,000 points with ln b down to −1.0e6, against 50-digit mpmath, the
error of the computed b is:
- at most about 2ε|ln b| from rounding of the exponent −x²/(2s²). This part is unavoidable
  once x and s are rounded;
- plus at most 9.4ε. Per regime, the excess over 2ε|ln b| is 1.6ε (erfcx), 0.6ε (erfc),
  5.4ε (w-quadrature) and 9.4ε (u-quadrature).

The quadrature node count and switch points were chosen by a convergence study:
- 32 nodes leave 1.4e-9 in the w-regime;
- 48 nodes give ≤ 2e-15;
- 64 nodes give 1e-14, because summing more terms adds more rounding.

Raising the switch ratio from ½ to 0.9 speeds up near-money pricing by 45% and still stays
within the error budget used by the IV engine. ½ was kept, for accuracy first; see the
performance report.

**Independence check.** (K1) and (K2) are my own derivation. I have not checked them against a
publication. Jäckel's "Let's be rational" uses related normalised forms but different
expansions. They are verified numerically, not by citation, so their status is `V-NUM`.

## 2. Degenerate regimes

| Regime | Condition | Price | Why |
|---|---|---|---|
| Expiry | T = 0 | (S−K)⁺, (K−S)⁺ | definition of the payoff |
| Zero spot | S = 0, T > 0 | call 0, put K D_r | GBM is absorbed at 0 |
| Zero total vol | s = 0, T > 0 | (S D_q − K D_r)⁺, (K D_r − S D_q)⁺ | S_T = S e^{(r−q)T} is deterministic, so V = D_r (F − K)⁺ = (S D_q − K D_r)⁺ |

The zero-vol line is **not** intrinsic value (S−K)⁺ unless r = q = 0. This is correction C1
of the reconciliation. Perplexity Part 2 had it wrong, and its addendum and the review corrected
it. As σ → 0 the price converges to this limit: exponentially fast away from F = K, and as
O(σ) at F = K, where V ≈ S D_q σ√T/√(2π). Tested in
`test_small_vol_converges_to_zero_vol_limit`.

## 3. Greeks and conventions (ADR-0007)

In the interior, with T > 0, σ > 0 and S > 0:

| Greek | Definition and unit | Call | Put |
|---|---|---|---|
| Δ | ∂V/∂S | D_q N(d1) | −D_q N(−d1) |
| Γ | ∂²V/∂S² | D_q φ(d1)/(S s) | same |
| vega | ∂V/∂σ, per 1.00 of σ | S D_q φ(d1) √T | same |
| Θ | ∂V/∂t = −∂V/∂T, per year | −S D_q φ(d1) σ/(2√T) − rK D_r N(d2) + qS D_q N(d1) | −S D_q φ(d1) σ/(2√T) + rK D_r N(−d2) − qS D_q N(−d1) |
| ρ | ∂V/∂r, per 1.00 of r | K T D_r N(d2) | −K T D_r N(−d2) |

Per-day theta is Θ/365 under ACT/365F. Vega per vol point is vega/100. Rho per basis point is
ρ/10⁴.

Each formula uses the N(±d) that is a tail probability for its own option. So no Greek is
formed as 1 − N(·), which is why amopt keeps relative accuracy in the tails and QuantLib does
not (comparison report §3).

### 3.1 Degenerate points: zero, one-sided, or undefined

At T = 0:
- **Away from S = K:**
  - Δ = ±1 or 0 and Γ = 0. These are exact.
  - vega = ρ = 0 exactly, because V(T=0) depends on neither σ nor r.
  - Θ is the right limit of −∂V/∂T as T → 0⁺: (qS − rK) for an ITM call, (rK − qS) for an ITM
    put, and 0 for OTM.
- **At S = K:**
  - Δ and Γ are *undefined*, because of the kink.
  - With σ > 0, Θ diverges like −Sσ/(2√(2πT)), so it is reported as undefined.
  - With σ = 0, V(T) = S (e^{−qT} − e^{−rT})⁺ for the call, whose right derivative is
    S (r−q)⁺. So Θ = −S (r−q)⁺, which is defined.

At s = 0 (T > 0):
- Away from F = K, all five Greeks are the derivatives of the deterministic payoff. vega is 0
  here: V(σ) − V(0) = O(e^{−c/σ²}).
- **At F = K**, write g(·) = S D_q − K D_r. Then:
  - ∂g/∂S = D_q > 0 and ∂g/∂r = T K D_r > 0, so Δ, Γ and ρ are undefined (kinks).
  - ∂g/∂T = S D_q (r − q), so Θ is defined (= 0) only when r = q.
  - vega has a finite right derivative S D_q √T/√(2π). It is reported as a one-sided limit
    (`EXACT_LIMIT`). Test: matches σ = 1e-8 to 1e-7.
- "At F = K" in float64 means |x| ≤ 4ε(1 + |ln(S/K)| + |(r−q)T|), the rounding bound of x.
  Inside that band, the sign of the true x cannot be resolved. A guessed one-sided value would
  be right or wrong by chance, so these Greeks are reported as undefined.

At S = 0 (T > 0), the one-sided limits are:
- call: Δ = Γ = vega = Θ = ρ = 0;
- put: Δ = −D_q, Θ = rK D_r, ρ = −KT D_r, Γ = vega = 0.

Statuses distinguish four cases:
- `EXACT_LIMIT`: a value that is truly 0 or a one-sided limit;
- `UNDEFINED`: NaN, from a kink or a divergence;
- `UNDERFLOW`: a value that is mathematically non-zero but below 2.2e-308;
- `ANALYTIC`: the interior formula.

## 4. Verification of the Greek formulas independent of their derivation

The mpmath reference Greeks use the same formulas, so they would share a sign or unit error.
The independent check is a **central finite difference of the 80-digit mpmath price** with
h = 1e-20: truncation is O(h²), about 1e-40, and rounding about 1e-60. On 16 cases (8 points,
call and put), every Greek agrees with amopt's analytic value to ≤ 6.0e-15 relative. That pins
theta's sign (−∂V/∂T), vega per 1.00, and rho per 1.00. Details are in
`03-greeks-verification.md`.

## 5. Implied volatility (ADR-0008, ADR-0009)

**Transform.**
1. Given a quote V*, take the OTM equivalent V*_otm = V* − (intrinsic forward value of that
   option). The subtraction applies only to ITM quotes.
2. Normalise: b* = V*_otm / (D_r √(FK)).
3. Solve ln b(x_e, e^u) = ln b* for u = ln s.

This works in ln b because premiums near 1e-300 keep their full relative precision there. It
works in u because the map u ↦ ln b is smooth and strictly increasing: its derivative is the
elasticity e(s) = s ∂_s b / b > 0, with ∂_s b = φ(x/s) e^{−s²/8}. That is the normalised vega:
from ∂b/∂s = e^{x/2} φ(d1) and the identity in §1.2.

**Bracket.** The upper end is u_hi = ln(σ_max √T). The lower end comes from the tail
asymptotics ln b ≈ −x²/(2s²):

u_lo = ln|x| − ½ ln(2(2L + 50)), with L = −ln b*.

At x = 0 it is ln b* + ln √(2π) − ln 4 instead. The lower end is then expanded until
f(u_lo) < 0 is verified and finite.

**Precision propagation, and why a small residual is not enough.** The target b* is known only
to a relative precision ρ, made of four parts:
- **ρ_price:** the quote's own precision (default ε). It includes a floor of 2 × 5e-324 for
  subnormal prices, which carry fewer than 53 significant bits.
- **parity rounding:** 2ε(S D_q + K D_r) / V*_otm when an ITM quote was converted. This is the
  term that makes deep-ITM IV unidentifiable when the time value is below the rounding of the
  intrinsic value.
- **ρ_eval:** 32ε + 4ε|ln b|, the kernel's error bound, with a 2× margin over the measured worst
  case.
- **ρ_x:** the effect of rounding in x, (∂ ln b/∂x) · 2ε(1 + |ln(S/K)| + |(r−q)T|), with
  ∂ ln b/∂x = ½ + e^{−x/2} N(d2) / b. It is computed in log space.

To first order, σ is then known to the relative accuracy ρ/e + tol(u). When that exceeds 10⁻³,
the endpoints are found exactly by solving ln b = ln b* + ln(1 ± ρ).

**Acceptance (SUCCESS)** needs all of the following:
- (i) the bracket width in u is ≤ 4ε max(1, |u|);
- (ii) the residual satisfies |ln b(û) − ln b*| ≤ ρ + 2e·tol(u) + 8ε. The root is only resolved
  to tol(u), which moves ln b by e·tol(u);
- (iii) the relative uncertainty is ≤ `max_rel_uncertainty`, default 10⁻⁴;
- (iv) when a bid/ask band is given, it does not span both no-arbitrage bounds.

A tiny but exact premium is identifiable, because in the tail e ≈ x²/s² is large, so
ρ/e is tiny. A deep-ITM quote whose time value is lost in rounding is not, because ρ_parity ≫ 1.
A small price residual on its own satisfies only (ii).

## 6. Merton (1976) benchmark (register R9; research script, not a module)

Jumps multiply S by J, with ln J ~ N(μ_J, δ²) and κ = E[J − 1] = e^{μ_J + δ²/2} − 1. The
risk-neutral drift of ln S is r − q − λκ − σ²/2.

Given N = n jumps, ln S_T is normal with forward F_n = S e^{(r−q−λκ)T}(1+κ)^n and total variance
v_n = σ²T + nδ². So

C = Σ_n e^{−λT}(λT)^n/n! · D_r [F_n N(d1,n) − K N(d2,n)].

Since D_r F_n e^{−λT}(λT)^n = S D_q e^{−λ'T}(λ'T)^n with λ' = λ(1+κ), this is the same as the
textbook λ' form.

**Truncation bound.** Each conditional call is ≤ D_r F_n, so the remainder after N terms is
≤ S D_q · P(Poisson(λ'T) ≥ N). That is 3.2e-101 at N = 60.

**Lewis (2001) Fourier form, used as a second method.** Let X = ln(S_T/F), with characteristic
function φ_X(u) = exp(T[−iu(σ²/2 + λκ) − σ²u²/2 + λ(e^{iuμ_J − δ²u²/2} − 1)]). Then

C = S D_q − (√(SK) e^{−(r+q)T/2}/π) ∫₀^∞ Re[e^{iuk} φ_X(u − i/2)] / (u² + ¼) du,   k = ln(F/K).

The formula and its sign convention were taken from memory. They were checked before use: with
λ = 0 it reproduces the BSM closed form for K = 80, 100 and 125, where the closed form and the
Lewis integral agree to the closed form's float64 accuracy.

## 7. Phase 0 inconsistencies resolved here

- The old theta docstring described ∂V/∂T while the code returned ∂V/∂t. amopt states
  Θ = ∂V/∂t and verifies it against a finite difference in T with the sign flipped.
- The old project had no finite-difference tests for theta and rho. amopt has them for all
  five Greeks, at both float64 and 80-digit precision.
