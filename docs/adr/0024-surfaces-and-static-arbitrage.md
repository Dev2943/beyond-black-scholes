# ADR-0024: Volatility surfaces, static arbitrage and calibration

**Status:** proposed (Phase 5, awaiting review). **Date:** 2026-12-22.

## Context

Phase 5 needs per-expiry smiles and full surfaces that later dynamic phases can consume. They
must keep European and American (de-Americanized) surfaces apart, and must not confuse a
finite-grid check with a no-arbitrage guarantee.

## Decisions

1. **Coordinates.** Forward log-moneyness k = ln(K/F) and total variance w = σ²T, with F from
   the dividend-adjusted forward (Phase 4 parity groups for European roots).
2. **Smiles.** Raw SVI (Gatheral–Jacquier eq. 3.1) is fitted two ways:
   - free;
   - penalised: wing bound b(1+|ρ|) ≤ 2, g ≥ 1e-4 on a 401-point grid, and crossedness
     against the previous slice; warm-started from the free fit.

   Flat and quadratic smiles are the benchmarks.
3. **Surfaces.** SSVI with the modified power-law φ. The constrained fit puts the Corollary 4.1
   / Remark 4.4 guarantee (η(1+|ρ|) ≤ 2, γ ≤ ½, θ increasing) in the parametrisation, so the
   guarantee is analytic. Heston-like and power-law φ are available and report the θ range
   their guarantee covers.
4. **Two kinds of arbitrage statement.**
   - *Guarantees*: SSVI analytic conditions, or SVI's exact wing conditions plus g on a grid.
     The latter is stated as grid-checked.
   - *Diagnostics*: the butterfly, calendar and price-space checks on a grid, always labelled
     "finite-grid diagnostic, not a proof".
5. **Maturity interpolation.**
   - Lemma 5.1 price-space interpolation (OTM form) is the arbitrage-free default between
     slice fits.
   - SSVI θ(t) interpolation is used when a whole surface is fitted.
   - Extrapolation is refused beyond ±0.25 in k outside the quoted range and beyond 25% past
     the last expiry.
   - The study measured Lemma 5.1's wing inaccuracy across wide maturity gaps, and that
     inaccuracy is documented.
6. **Representation.** `SurfaceSnapshot` (schema `amopt.surface.v1`) records the underlying,
   root, AM/PM settlement, exercise style, as-of time, provenance, who calculated it, the
   early-exercise treatment, per-slice parameters, k range, grid violations, fit error and
   calendar crossedness. It refuses inconsistent combinations, for example a European
   surface with a de-Americanization treatment.
7. **Calibration is not forecasting.** Calibration results go only to the `calibration_fit`
   and `held_out_pricing` evaluation tracks.

## Consequences

- A penalised SVI slice takes a median of 0.14–0.22 s and at most 3.3 s, which is fine for daily surfaces and slow for
  intraday.
- A projection step (fitting free, then projecting onto the constrained set) was not
  implemented separately: the penalised and constrained fits are the projection. The trade-off
  is reported as the fit cost of the constraint.
