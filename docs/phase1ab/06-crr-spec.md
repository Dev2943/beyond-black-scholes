# Phase 1C specification: Cox-Ross-Rubinstein lattice (future work, NOT implemented)

This document specifies the CRR lattice for the next phase. No code for it exists. The
specification is for review before Phase 1C is approved.

## 1. Scope

- **In scope:** European and American calls and puts on the CRR lattice, with continuous yield q
  and r, q of any sign.
- **Out of scope for 1C:**
  - Leisen-Reimer: blocked until the Peizer-Pratt constants are verified (B-2);
  - discrete cash dividends: these need the dividend-model ADR (B-5);
  - PDE, PSOR, Rannacher and BAW.

## 2. Mathematics (register R3, to be checked against Cox, Ross & Rubinstein 1979)

| Quantity | Definition |
|---|---|
| Time step | Δt = T/n |
| Up and down factors | u = e^{σ√Δt}, d = 1/u |
| Risk-neutral probability | p = (e^{(r−q)Δt} − d)/(u − d) |
| Discount per step | e^{−rΔt} |
| Nodes | S_{i,j} = S u^{j} d^{i−j}, j = 0..i |
| European value | V_{i,j} = e^{−rΔt}[p V_{i+1,j+1} + (1−p) V_{i+1,j}] |
| American value | V_{i,j} = max(g(S_{i,j}), continuation) with g = (S−K)⁺ or (K−S)⁺ |

**Validity condition:** p ∈ (0, 1), i.e. σ√Δt > |(r−q)Δt|. If this fails, the lattice must
return a structured `INVALID_LATTICE` status with the smallest admissible n. It must not
silently clip p.

**Degenerate inputs:** reuse the Phase 1A regimes.
- At T = 0, return intrinsic value.
- At σ = 0, return the deterministic American value (§4). The lattice is not defined there
  (u = d).

## 3. Numerical design

- Backward induction should be vectorised over j, with O(n) memory and O(n²) time. Log-space
  node values avoid overflow for n ≥ 10⁴.
- Greeks from the lattice:
  - Δ and Γ from the first two time levels (the standard CRR estimators);
  - Θ from the step-2 central node, stating the convention −∂V/∂T per year;
  - vega and ρ by bumping and re-pricing, with step sweeps as in the Phase 1A Greeks report.
- Richardson extrapolation is optional: use n and 2n with odd/even handling, and report the
  observed order, not an assumed one.
- Early-exercise boundary: extract S*(t) per level as the largest (put) or smallest (call)
  exercise node.

## 4. Acceptance tests (must exist before any 1C claim)

| # | Test | Expected |
|---|---|---|
| L1 | European CRR → Phase 1A BSM as n grows | error O(1/n) with odd/even oscillation. Fit the order on n ∈ {50 … 6,400}; the order must be within [0.8, 1.2] |
| L2 | American ≥ European and ≥ intrinsic at every node | property test |
| L3 | American call, q ≤ 0, r ≥ 0, no dividends | equals the European call to lattice accuracy |
| L4 | p ∉ (0, 1) | `INVALID_LATTICE` with the smallest admissible n |
| L5 | Zero-vol limit: compare as σ → 0⁺ with the deterministic stopping values below | convergence as σ → 0 |
| L6 | Put-call symmetry for American options, C(S, K, r, q) = P(K, S, q, r) | to lattice accuracy |
| L7 | Register benchmark `american-put-S36-K40-T1-r6-s20` (provisional 4.4866) | amopt CRR + Richardson agreeing with QuantLib FD within the measured convergence error. Only then can it be promoted, and only if a second amopt method (1D) also agrees |
| L8 | Monotone in S, K and σ; convex in K | property tests |

Deterministic American values for L5 (σ = 0). Each is the maximum over τ ∈ [0, T] of the
discounted payoff, with the stationary point τ* = ln(rK/(qS))/(r−q) checked when admissible:

| ID | Contract | τ* | Value |
|---|---|---|---|
| Z1 | call S=120, K=100, r=5%, q=4%, T=10 | 4.082199452 | 20.3843174400 |
| Z2 | put S=90, K=100, r=4%, q=5%, T=15 | 11.778303566 | 12.4859015394 |
| Z3 | put S=90, K=100, r=5%, q=4%, T=10 | 0 (immediate) | 10.0000000000 |
| Z4 | call S=120, K=100, r=4%, q=5%, T=10 | 0 (immediate) | 20.0000000000 |
| Z5 | call S=120, K=100, r=5%, q=0, T=10 | T (hold) | 59.3469340287 |

These were computed in closed form and confirmed by a 200,001-point grid search in τ. They match
Perplexity Part 3 and the consolidated review to all digits quoted. They are **not yet in the
register**; Phase 1C adds them as provisional and promotes them once the lattice reproduces them.

## 5. Interfaces (resolves reconciliation C9)

Phase 1C introduces the contract-level protocol from Perplexity Part 5, because there are then
two engines to put behind it:

```python
class Pricer(Protocol):
    def price(
        self, contract: VanillaContract, state: MarketState, cfg: EngineConfig
    ) -> PriceResult: ...
```

`VanillaContract` holds the right, the exercise style, K, the expiry and the multiplier.
`MarketState` holds S, r, q and σ. These are frozen dataclasses with explicit units.

## 6. Risks

- **Oscillation:** CRR error oscillates with n, so a single n is not evidence. Fit over a sweep.
- **Run time:** n = 10⁴ is O(10⁸) operations, about 1 s in NumPy on this machine (estimate,
  not measured). Long sweeps are marked `slow`.
