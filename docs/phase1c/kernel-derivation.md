# The normalised OTM kernel: derivation, error analysis and domain

This resolves audit finding 6. It replaces the informal account in
`docs/phase1ab/mathematics.md` §1.2. Each claim below is labelled:
- **[proved]**: derived here in full;
- **[bounded]**: rigorous bound, with any numerically checked step named;
- **[measured]**: tested only.

## 1. Statement

For x ≤ 0 and s > 0, define the normalised OTM call

b(x, s) = e^{x/2} N(x/s + s/2) − e^{−x/2} N(x/s − s/2).

The undiscounted OTM price is √(FK)·b(−|x|, s); see mathematics.md §1.1.

Let a = −(x/s + s/2)/√2 and h = s/√2. Then x ≤ 0 implies a ≥ −h/2.

## 2. Identities [proved]

**(I1) Integral form of erfcx.** For every real z,
erfcx(z) := e^{z²} erfc(z) = (2/√π) ∫₀^∞ e^{−t² − 2zt} dt.

*Proof.* erfc(z) = (2/√π)∫_z^∞ e^{−v²} dv. Substitute v = z + t with t ∈ [0, ∞). Then
e^{z²} e^{−(z+t)²} = e^{−t² − 2zt}. The integrand is positive and dominated by e^{−t²+2|z|t},
which is integrable, so the substitution is valid for all real z. ∎

**(I2) Gaussian factorisation.** b = ½ exp(−x²/(2s²) − s²/8) · D(a, h), with
D(a, h) = erfcx(a) − erfcx(a + h).

*Proof.* Use N(y) = ½ erfc(−y/√2) = ½ e^{−y²/2} erfcx(−y/√2), and put d1 = x/s + s/2,
d2 = d1 − s, so that −d1/√2 = a and −d2/√2 = a + h.
- e^{x/2} N(d1) = ½ exp(x/2 − d1²/2) erfcx(a), and d1²/2 = x²/(2s²) + x/2 + s²/8.
- e^{−x/2} N(d2) = ½ exp(−x/2 − d2²/2) erfcx(a+h), and d2²/2 = x²/(2s²) − x/2 + s²/8.

Both exponents equal −x²/(2s²) − s²/8. ∎

**(I3) Positive-integrand form.** By (I1) and linearity of the integral (both integrals
converge),

D(a, h) = (2/√π) ∫₀^∞ e^{−t² − 2at} (1 − e^{−2ht}) dt.

For h > 0 the integrand is strictly positive on (0, ∞). So D > 0 and b > 0, and the evaluation
involves no subtraction of nearly equal quantities. ∎

**(I4) Scaled forms used in code.** Write ρ(z) = (1 − e^{−z})/z for z > 0, with ρ(0) = 1.
- **u-form:** D = (4h/√π) ∫₀^∞ e^{−u² − 2au} u ρ(2hu) du.
- **w-form (a > 0):** substitute w = 2at. Then D = (h/(√π a²)) ∫₀^∞ e^{−w − w²/(4a²)} w ρ(hw/a) dw.

In both forms the factor h and the factor a are taken out analytically. The code adds
ln h = ln s − ½ ln 2 in log space, so subnormal s causes no loss of significant bits. ∎

**(I5) erfc form for a < 0.**
b = ½ e^{x/2} [erfc(a) − e^{−x} erfc(a + h)],
which follows directly from the definitions. ∎

The code takes ln b = ln ½ + x/2 + ln[·]. In this regime the bracket is ≥ ½ erfc(a) > 0, because
the regime is entered only when erfcx(a+h) ≤ ½ erfcx(a). The identity (a+h)² − a² = −x makes
e^{−x}erfc(a+h)/erfc(a) equal to that same ratio.

**On sources.** I did not find this exact decomposition in a source I could read. The audit
asked for an independent derivation rather than an indefinite search, so (I1)–(I5) are proved
here from the definitions of erfc and N. The only external fact used is the definition of erfc.
Jäckel's "Let's be rational" uses a related normalisation but different evaluation formulas.

## 3. Evaluation and error analysis

**Regime choice.** The difference in (I2) is used directly when erfcx(a+h) ≤ ½ erfcx(a). In that
case the subtraction loses at most one bit [proved: the relative condition number of
p − q with q ≤ p/2 is ≤ 3].

Otherwise (I4) is evaluated by 48-point Gauss-Legendre quadrature:
- **w-regime** (a ≥ 1): w ∈ [0, 45];
- **u-regime** (a < 1): u ∈ [0, 9.5].

**Regime geometry** [bounded, with one numerically checked step]. A grid scan
(a ∈ [1, 1e12] × h/a ∈ [0, 5], and a ∈ [−1.5, 1) × h ∈ (0, 3], at grid resolutions of 2.5e-4
and 1e-3) shows:
- in the w-regime, h/a ≤ 1.47;
- in the u-regime, h ≤ 1.46 and a ≥ −0.31.

The Phase 1A/1B text said "h ≲ 0.7"; that was too small and is corrected here. The scan is the
numerically checked step. An analytic version would use the standard bounds
2/(√π(z+√(z²+2))) < erfcx(z) ≤ 2/(√π(z+√(z²+4/π))), z ≥ 0, which I have not carried through.

**Truncation of the infinite range** [bounded]. Use ρ ≤ 1.
- **u-regime:** the discarded tail is
  ∫_{9.5}^∞ e^{−u²−2au} u du ≤ e^{−9.5² + 2·0.31·9.5}/(2(9.5 − 0.31)) < 1e-37.
  On [0, 1] the integrand is ≥ e^{−1−2a} u ρ(2h) ≥ e^{−3} u ρ(2.92), and ρ(2.92) > 0.32.
  So the integral is ≥ 0.008, and the relative truncation is < 2e-35.
- **w-regime:** the tail is ≤ ∫_{45}^∞ w e^{−w} dw = 46 e^{−45} ≈ 1.3e-18. On [0, 1] the
  integrand is ≥ e^{−1.25} w ρ(1.47), and ρ(1.47) > 0.52. So the integral is ≥ 0.074, and the
  relative truncation is < 1.8e-17 (below ε/10).

**Series for ρ** [proved]. ρ(z) = Σ_{k≥0} (−z)^k/(k+1)! is alternating with decreasing terms for
z < 1. Truncating after z²/6 therefore leaves an error ≤ z³/24 ≤ 4.2e-17 for z < 1e-5.

**Quadrature discretisation error** [measured, *not* bounded]. The integrands are entire, so
Gauss-Legendre converges geometrically. I have **not** derived a uniform bound, for example via
the Bernstein-ellipse theorem with explicit bounds on the integrand in the complex plane.

What is established is a measured error, not a proven uniform bound:

| Evidence | Result |
|---|---|
| Node-count study (Phase 1A/1B) | 32 nodes leave 1.4e-9 in the w-regime; 48 nodes give ≤ 2e-15 |
| Phase 1C domain sweep, about 3,000 points with adaptive-precision mpmath references | excess over 2ε\|ln b\| ≤ 9.6ε in every regime |

## 4. Supported numerical domain (ADR-0010)

The kernel is called with x = −|ln(S/K) + (r−q)T| ∈ [−2100, 0] and s ∈ (0, 1e150]. These limits
follow from the pricer's input domain (§5).

| Region | Behaviour | Evidence |
|---|---|---|
| s ≤ 1e6 and \|x\|/s ≤ 1e6 | error ≤ 32ε + 4ε\|ln b\| (measured max: 9.6ε + 2ε\|ln b\|) | `tests/reference/test_kernel_domain.py`, adaptive-precision mpmath |
| s > 1e6 | ln b = x/2 to ≤ 0.5ε max(1, \|x\|). True b = e^{x/2}(1 − O(e^{−s²/8})) | same test file, asymptotic check |
| \|x\|/s > 1e6 | ln b matches its leading asymptotic −x²/2s² − s²/8 + ln(h/(2√π a²)) within the first omitted terms (3/(2a²) + h/a) | same; max ratio to the bound 0.50 |
| (x/s)² > 1.8e308 | ln b = −∞, meaning b < exp(−8.9e307) | same |
| subnormal s (< 2.2e-308) | relative accuracy limited by s's own significant bits; no further loss inside the kernel | domain sweep |

Measured over 200,000 log-uniform points spanning the whole domain: no NaN and no +∞.

**Outside the domain** (s = ∞ or not finite, |x| > 2100): the kernel is not called. The
public pricer returns `OUT_OF_DOMAIN` before reaching it. Called directly with s = ∞, the
kernel returns NaN; that is documented as a precondition, not supported behaviour.

## 5. Defects found by the Phase 1C domain sweep and fixed

| # | Region | Defect | Fix |
|---|---|---|---|
| K-1 | s ≳ 1e55, x < −1419 | NaN: e^{−x/2} = ∞ multiplied by erfc(a+h) = 0 | (I5) evaluated in log space |
| K-2 | s ≳ 1e6, x < −1490 | ln b = −∞ where the true value is about −884: e^{x/2} underflowed | e^{x/2} moved outside the bracket |
| K-3 | s subnormal or h·u subnormal | relative error up to 3e-5: the integrand itself was subnormal | factor ρ(z) and take ln h = ln s − ½ ln 2 |

Phase 1A/1B's validation sampled s ≥ 1e-6, |x| ≤ 60 and x/s ≤ 1e3 in the kernel study, so it did
not reach these regions. None of them affects the Phase 1A/1B accuracy tables: the regression
and accuracy grids were re-run after the fix and are reported in the Phase 1C verification
report.
