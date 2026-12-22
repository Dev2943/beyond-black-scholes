# ADR-0023: American implied volatility and de-Americanization

**Status:** proposed (Phase 5, awaiting review). **Date:** 2026-12-22.

## Context

Listed SPY and other equity and ETF options are American. Surface methods (SVI, SSVI, the
static-arbitrage theory) are European. The usual industry practice converts American quotes
to "European-equivalent" volatilities, often without saying so and often by using a
European formula on the American price directly.

## Decisions

1. **American IV is inverted with a named American engine** (FD by default).
   `american_implied_vol` refuses European contracts. No step substitutes a European formula,
   because the S5 study measured the bias that substitution causes.
2. **Inversion outcomes are statuses, not numbers.**
   - Model-free bounds give PRICE_OUT_OF_BOUNDS.
   - The flat exercise region gives NOT_IDENTIFIABLE, with the consistent σ interval.
   - Too much engine error relative to vega also gives NOT_IDENTIFIABLE.
   - The bid and ask edges keep their BoundKind.
3. **De-Americanization is a hypothesis (H-ARCH-1), not a transformation.**
   - Every output records the engine.
   - The European-equivalent price comes from the European twin on the same engine (BSM for
     BAW). It is labelled a model counterfactual (`SurfaceSnapshot.exercise_style ==
     "american"` and `early_exercise_treatment = "deamericanized:<engine>"`).
   - It is never compared with an observed European price as if it were one.
4. **OTM quotes only for surfaces.** This avoids the flat region and keeps the EEP small. ITM
   results are reported in the study, not used for fitting.
5. **Engine error enters the calibration weight.** The weight is
   tol = half-spread + σ_engine.

## Consequences

- The constant-σ assumption behind de-Americanization is tested on synthetic misspecification
  (deterministic σ(t)). Whether it holds on real SPY quotes is an open empirical question for
  the real-data run.
- An FD inversion costs a median of 35 engine calls per quote (S1), which is acceptable at daily
  frequency for a few hundred quotes per underlying.
