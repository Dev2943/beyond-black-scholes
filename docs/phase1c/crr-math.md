# Phase 1C: CRR lattice mathematics and source verification

Labels:
- **[source]**: checked against the original paper;
- **[proved]**: derived here;
- **[measured]**: established numerically only.

## 1. Source verification: Cox, Ross & Rubinstein (1979)

**Read:** the working-paper version "Option Pricing: A Simplified Approach", March 1979, revised
July 1979. Its title page states it was published under the same title in *J. Financial
Economics* 7(3):229–263, September 1979. I read the public PDF hosted at u.osu.edu (Schroeder
course files). The journal typeset version itself was not read.

| Item | Paper | amopt | Status |
|---|---|---|---|
| Up and down factors | u = e^{σ√(t/n)}, d = e^{−σ√(t/n)} = 1/u (sections 5–6) | same | [source] |
| Risk-neutral probability | p = (r̂ − d)/(u − d), with r̂ = r^{t/n} one plus the per-period rate (sections 3, 5) | p = (e^{(r−q)Δt} − d)/(u − d) | [source] for q = 0; §2 for q ≠ 0 |
| No-arbitrage condition | u > r̂ > d (section 3) | `INVALID_LATTICE` when violated; never clipped | [source] |
| American recursion | value = continuation unless below the immediate payoff, then the payoff (section 6, put) | max(g, c) at every node | [source] |
| Dividends | **proportional payout δ on ex-dividend dates only** (section 6). The paper notes other policies need more complex enumeration | continuous yield q (not in the paper) | **difference recorded** |
| Interest rate sign | the paper assumes r > 1 (positive interest) | any sign allowed; admissibility handles it | extension |
| Limit argument | q_p = ½ + ½(μ/σ)√(t/n) used for convergence of the *physical* distribution (section 5) | not used for pricing | — |

## 2. Continuous dividend yield [proved]

Under the risk-neutral measure with yield q, a share bought at t and held to t + Δt, with
dividends reinvested, returns e^{rΔt}. Its price therefore grows in expectation by e^{(r−q)Δt}.
Matching that on one binomial step,

p u + (1 − p) d = e^{(r−q)Δt}  ⇒  p = (e^{(r−q)Δt} − d)/(u − d),

and values are discounted at e^{−rΔt}. With q = 0 this is the paper's p with r̂ = e^{rΔt}.

**Admissibility** [proved]: p ∈ (0, 1) ⇔ d < e^{(r−q)Δt} < u ⇔ |r−q|Δt < σ√Δt. Equivalently
n > (r−q)²T/σ², so

n_min = ⌊(r−q)²T/σ²⌋ + 1.

The code checks this closed form against the actual floating-point probabilities and adjusts it
if needed (`min_admissible_steps`). It is verified tight by unit tests: n_min is admissible and
n_min − 1 is not.

**Stable evaluation.** p = (expm1(g) − expm1(−a)) / (expm1(a) − expm1(−a)) and
1 − p = (expm1(a) − expm1(g)) / (expm1(a) − expm1(−a)), with g = (r−q)Δt and a = σ√Δt. Each
is formed from its own numerator. For a = 1e-7 the naive form loses about 7 digits; this one is
accurate to 1e-14 (unit test).

## 3. Properties that hold exactly on every admissible lattice [proved]

Let L be one backward step: (L V)_j = e^{−rΔt}(p V_{j+1} + (1−p) V_j), and let the American step
be max(g, L V). L is linear with non-negative weights.

1. **American ≥ European and ≥ intrinsic:** max(g, c) ≥ c and ≥ g at every node, by induction.
2. **Monotone in S, convex in K, homogeneous of degree 1:** the payoff has each property.
   L preserves monotonicity and convexity because it has positive weights and acts on the same
   node set. max of two convex (or monotone) functions is convex (or monotone). Scaling S and K
   by λ scales every node and payoff by λ.
3. **No early exercise of a call when q ≤ 0 and r ≥ 0:** if V_{i+1} ≥ (S_{i+1} − K)⁺, then
   c ≥ e^{−rΔt}(E[S_{i+1}] − K) = S e^{−qΔt} − K e^{−rΔt} ≥ S − K. So max(g, c) = c.
4. **American put-call symmetry** C(S, K, r, q) = P(K, S, q, r) (proof sketch, plus measurement):
   - Let p′ be the probability of the swapped lattice. Using ud = 1,
     1 − p′ = (u − e^{(q−r)Δt})/(u − d) = p u e^{−(r−q)Δt}.
   - So the swapped lattice is the original one viewed under the stock numeraire: node weights
     p u e^{−(r−q)Δt} and (1−p) d e^{−(r−q)Δt}.
   - Dividing every call value by S at its node maps the call recursion onto the swapped put
     recursion.
   - Measured agreement: ≤ 1e-13 relative on 300 random cases; property test bound 1e-11.
5. **Maturity monotone at fixed Δt:** extending the lattice by m steps of the same Δt adds
   exercise dates and keeps all existing ones, so the value cannot fall.

**Not guaranteed on a finite lattice** [measured]:
- **Monotone in σ:** the node grid moves with σ. No violation was found in 700 random cases with
  bumps down to 0.05%. It is asserted only as an "observed" property.
- **Monotone in T at fixed n:** Δt changes with T. **Counterexample found by Hypothesis:** a
  20-step American call (q = σ = 9.375%, r = 0, S = K = 100) is worth 0.0035 less at T = 2.0625
  than at T = 2. It is kept as a documented regression test. The continuous-model property holds;
  the fixed-n lattice does not inherit it.
- **Boundary monotone in time:** odd and even dates carry interleaved node grids, so the extracted
  boundary is a sawtooth. It is monotone within each parity (unit test), not across consecutive
  dates.

## 4. Deterministic (σ = 0) American stopping [proved]

The path is S_t = S e^{(r−q)t}. Exercise at τ is worth f(τ) = (±h(τ))⁺, with
h(τ) = S e^{−qτ} − K e^{−rτ}.

h′(τ) = 0 ⇔ e^{(q−r)τ} = qS/(rK). The left side is strictly monotone for r ≠ q, so there is at
most one stationary point:

τ* = ln(rK/(qS))/(r − q),

defined when r ≠ q, rq ≠ 0 and qS/(rK) > 0. A continuous function on [0, T] attains its maximum
at an endpoint or at an interior stationary point. Since (·)⁺ is monotone, max f lies in
{0, T, τ*}.

This independently confirms the review's formulation. The five cases Z1–Z5 match the handover's
figures to all digits quoted and a 200,001-point grid search to 1e-10. Z1 is rational:
25 × 0.96⁵ = 20.38431744.

**Continuous vs lattice dates.** An n-step lattice can only exercise at τ_i = iT/n, so its
σ → 0 limit is the **discrete-date** value max_i f(τ_i) ≤ the continuous value.
- Z1 with n = 10: 20.38417937 at τ = 4, against 20.38431744 at τ* = 4.0822.
- With n = 2000: 20.38431734, a gap of 1e-7.

The engine returns the discrete-date value at σ = 0 and reports the continuous one in
`diagnostics`.

**σ → 0 needs admissibility** [measured]. With r − q = 1% and T = 10, n = 10 is admissible only
for σ > 0.01. n = 2000 stays admissible down to σ = 7e-4 and converges toward the discrete-date
value: 20.3847 at σ = 0.001.

## 5. QuantLib's "crr" uses a different probability [measured]

QuantLib 1.40's `BinomialVanillaEngine(process, "crr", n)` matches, to ≤ 5e-11 for every n tested
(101, 500, 1000), a CRR tree with

p = ½ + ½ (r − q − σ²/2) √Δt / σ.

That probability matches the *log-drift* of the GBM to first order, not the martingale condition
pu + (1−p)d = e^{(r−q)Δt}. It differs from the paper's p by O(Δt), which moves prices by O(1/n):
1.3e-4 at n = 101 on the benchmark put.

amopt's default is the paper's exact probability. `Probability.LOG_DRIFT` exists only so the
lattice machinery can be compared with QuantLib under identical assumptions. I infer the formula
from matching outputs; I did not read QuantLib's C++ source.

## 6. Lattice Greeks

- **Δ, Γ:** finite differences across the level-1 and level-2 nodes.
- **Θ:** (V_{2,1} − V_{0,0})/(2Δt). The centre node at level 2 has spot S, so this is dV/dt at
  fixed S, the ADR-0007 convention.
- **vega and ρ:** central bump-and-reprice on the same n, with σ ± 1e-4σ and r ± 1e-5.

These are discretisation estimators. Their accuracy is measured in §J of the verification report,
not claimed.

## 7. Unresolved issues

- **U-1:** the journal typeset version of CRR (1979) was not read, only the revised working
  paper, which says it was published under the same title.
- **U-2:** QuantLib's "crr" probability is inferred from output matching, not from source.
- **U-3:** QuantLib's binomial American put with r = −1% and q = −0.5% prices below its own
  European put (n = 500: 1.426250 vs 1.430018). QuantLib's FD engine and amopt agree that
  American = European there. Cause not investigated.
- **U-4:** no uniform convergence-rate theorem is claimed. Observed rates range from 0.49 to
  1.48, depending on strike alignment and parity (studies report).
