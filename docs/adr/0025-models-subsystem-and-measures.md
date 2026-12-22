# ADR-0025: The `models` subsystem, and Q-pricing kept apart from P-forecasting

**Status:** proposed (Phase 6, awaiting review). **Date:** 2026-12-23.

## Context

Phase 6 adds the Merton, Heston and Bates models and local volatility. The product will later
show theoretical fair values next to genuine forecasts. The two must never be confused, and
the layering must stay acyclic.

## Decisions

1. **New subsystem `amopt.models`.** It holds parameters, characteristic functions, path
   simulators, the 1D PIDE / local-volatility FD, SSVI local volatility, and calibration.
   - Its layering is {pricing, volsurface, calibration}.
   - forecasting, validation and integration may import it; pricing and calibration may not.
   - Generic numerics (COS and Gil-Pelaez Fourier pricing, LSM) live in `amopt.pricing` and
     know nothing about any model.
2. **Every model is a Q object.** Each has `measure = "Q"`, and any other value raises. Its
   drift is the carry. Calibrated parameters are risk-neutral and include risk premia, so they
   are **not** forecasts.
   - Phase 7–8 will define P-measure dynamics and the Q–P link (market prices of risk).
   - Forecasting code must refuse Q objects.
   - Phase 6 results go only to the `theoretical_pricing`, `calibration_fit` and
     `held_out_pricing` tracks.
3. **Engines follow the `Pricer` protocol.** They return typed statuses.
   - Fourier engines refuse American contracts and cash dividends; they never ignore them.
   - `MarketState.volatility` is ignored by model engines, and this is recorded in the
     diagnostics.
4. **QuantLib stays a reference only.** It is used by tests and study scripts, never by
   `amopt.pricing` or `amopt.models`.

## Consequences

- The platform can label every number by what it is: observed price, model fair value under
  Q, de-Americanized counterfactual, or (later) forecast under P.
- Adding a model needs the same evidence as here: a second independent method, a reference
  library where one exists, and a registered study.
