# ADR-0011: Contract-level pricing interface and the CRR lattice design

**Status:** Accepted (Phase 1C) · **Date:** 2026-12-21

**Context.** Phase 1A/1B left the Pricer interface from Perplexity Part 5 for later
(reconciliation C9) until a second engine existed. Phase 1C adds that second engine, a CRR
lattice for European and American exercise.

**Decision.**
1. **Objects.**
   - `VanillaContract` (right, exercise, strike, maturity in years, multiplier) and
     `MarketState` (spot, rate, dividend yield, volatility) are frozen dataclasses.
   - Invariants (finite values, K > 0, T ≥ 0, σ ≥ 0, S ≥ 0) raise `ValueError` at
     construction: they are programming errors.
   - Numerical-domain problems are *statuses* at pricing time (ADR-0010).
2. **Protocol.**
   - `Pricer.price(contract, state) -> ContractPrice`. Engine configuration is fixed at
     construction (`CRREngine(CRRConfig(...))`), so `price` is pure. That replaces Part 5's
     `price(contract, state, cfg)`.
   - `ContractPrice` holds the value, a `PricingStatus`, the engine name, an optional `GreekSet`
     with its method string, and read-only diagnostics.
   - The `bsm_*` and `implied_vol*` functions are unchanged; this layer wraps them.
3. **CRR probability.** The paper's martingale probability p = (e^{(r−q)Δt} − d)/(u − d) in
   expm1 form is the default. `Probability.LOG_DRIFT` reproduces QuantLib's "crr"
   (crr-math.md §5) and exists only for like-for-like validation.
4. **Never clip.** An inadmissible lattice is `INVALID_LATTICE` with `min_admissible_steps` in
   the diagnostics.
5. **σ = 0 and S = 0 on an American contract** return the *discrete-date* deterministic value
   for the configured n. The continuous-time value is in the diagnostics. The two are not
   conflated.
6. **Exercise classification:** strict exercise, tie, or zero payoff, with tolerance
   64ε·max(|c|, g). Ties never count as early exercise.
7. **Richardson extrapolation is optional, off by default, and never replaces the price.** It
   improved only 11 of 36 studied cases.
8. **Lattice Greeks:**
   - Δ, Γ and Θ come from levels 1–2;
   - vega and ρ come from central bump-and-reprice;
   - the method string is recorded with them.

**Consequences.**
- \+ One interface for future engines (LR, PDE in Phase 1D).
- \+ Statuses are explicit everywhere.
- \+ The lattice machinery is validated against QuantLib to 1e-9.
- − Python-level loops: O(n²) time, with n = 10⁴ taking about 0.4 s.
- − Lattice Greeks carry discretisation error, measured in the studies report.
