# Phase 6 implementation specification: dynamic models (NOT IMPLEMENTED)

**Status:** proposed, awaiting your approval. Nothing here is implemented. Phase 6 can run on
synthetic data while WRDS licensing and acquisition are finalized.

**Order of priority:**
1. numerical correctness;
2. measurable incremental value over what Phases 1–5 already provide;
3. the number of models, last.

A model that cannot be priced, simulated and calibrated reproducibly, within stated
tolerances against independent references, is not added.

## 0. Principles

1. **European before American.** Every model is first priced for European options with an
   independent second method and a QuantLib reference where one exists. Only then is the
   American extension built and validated.
2. **Risk-neutral pricing (Q) and real-world forecasting (P) are different objects.**
   - Phase 6 builds Q-dynamics for pricing and calibration only.
   - A calibrated Q-parameter set is never used as a forecast of the underlying or of future
     option prices. Its drift is the carry, not an expected return, and its variance-process
     parameters include risk premia.
   - Forecasting dynamics (P) and their link to Q (market prices of risk) belong to
     Phases 7–8. Their outputs go to the `future_forecast` evaluation track, which Phase 6
     never writes to.
   - Phase 6 results belong to `theoretical_pricing`, `calibration_fit` and
     `held_out_pricing` only.
3. **Incremental value is measured, not assumed.**
   - A model is kept only if a pre-registered held-out pricing study shows it beats simpler
     benchmarks on synthetic data from a different model, by a stated margin, at an accepted
     cost. The benchmarks are BSM with the Phase 5 SSVI/SVI surface, and the nearest simpler
     dynamic model.
   - Failing that, the model is reported and not promoted.
   - No claim that a more complex model forecasts better is made in Phase 6.
4. **Sources are read before implementation.** None of the papers below has been read in this
   project yet. Each formula is implemented only after the original is read. The page or
   equation number goes in the code docstring and the math spec, and any benchmark value is
   quoted with its table.
5. **Existing standards carry over:**
   - typed statuses instead of NaNs;
   - conditioning-aware tolerances;
   - QuantLib as a reference, not truth;
   - registered experiments;
   - no silent tolerance changes;
   - remote CI on Python 3.12 and 3.13.

## 1. Sources to read (with what each is needed for)

| source | needed for |
|---|---|
| Heston (1993), *Review of Financial Studies* 6(2), 327–343 | model, characteristic function |
| Albrecher, Mayer, Schoutens, Tistaert (2007), "The little Heston trap", *Wilmott Magazine*, Jan., 83–92 | the branch-cut-safe form of the characteristic function |
| Fang and Oosterlee (2008), *SIAM J. Scientific Computing* 31(2), 826–848 | COS pricing: truncation range, number of terms, error bounds |
| Lewis (2000), *Option Valuation under Stochastic Volatility* (book), or Carr and Madan (1999), *J. Computational Finance* 2(4) | a second, independent Fourier pricer for cross-checks |
| Merton (1976), *J. Financial Economics* 3(1–2), 125–144 | jump-diffusion series (already used as a synthetic truth in Phase 5; checked there against parity, the λ = 0 limit and Monte Carlo) |
| Bates (1996), *Review of Financial Studies* 9(1), 69–107 | Heston plus lognormal jumps |
| Dupire (1994), "Pricing with a smile", *Risk* 7(1), 18–20; Gatheral (2006), *The Volatility Surface* (book), local variance in total-variance form | local volatility from an arbitrage-free surface |
| Andersen (2008), *J. Computational Finance* 11(3), 1–42 | QE scheme for Heston Monte Carlo |
| Lord, Koekkoek, van Dijk (2010), *Quantitative Finance* 10(2), 177–194 | full-truncation Euler, bias comparison |
| Broadie and Kaya (2006), *Operations Research* 54(2), 217–231 | exact Heston simulation (an optional bias reference) |
| Glasserman (2004), *Monte Carlo Methods in Financial Engineering* (book) | variance reduction, standard errors, LSM bias |
| Longstaff and Schwartz (2001), *Review of Financial Studies* 14(1), 113–147 | least-squares Monte Carlo for American options |
| Andersen and Broadie (2004), *Management Science* 50(9), 1222–1234 | dual upper bound for LSM (optional) |
| In 't Hout and Foulon (2010), *Int. J. Numerical Analysis and Modeling* 7(2), 303–320 | ADI finite differences for Heston (the American reference under stochastic volatility) |

QuantLib 1.40 engines are to be confirmed in the installed bindings before use:
`AnalyticHestonEngine`, `COSHestonEngine`, `FdHestonVanillaEngine`, `BatesEngine`,
`JumpDiffusionEngine`, `MCEuropeanHestonEngine`, `MCAmericanEngine`, and
`FdBlackScholesVanillaEngine` with a local-volatility surface.

## 2. Architecture

- **A new subsystem `amopt.models`** holds model definitions: parameters and their domains,
  characteristic functions, and path simulators.
  - Its layering is {core, pricing}. `calibration` gains `models` and `validation` gains
    `models`. The layering test is extended first.
- **Parameters are frozen dataclasses with validated domains**, for example Heston:
  v0 > 0, κ > 0, θ > 0, σ > 0, |ρ| < 1. Each records whether the Feller condition 2κθ ≥ σ²
  holds. Feller is not required for pricing, but it changes the Monte Carlo boundary
  behaviour and is reported.
- **Every model declares its measure** (`measure = "Q"`). A P-measure type is defined in
  Phase 7, and the type system prevents passing Q-parameters to a forecasting routine.
- **Pricers keep the existing `Pricer` protocol** (`price(VanillaContract, MarketState) ->
  ContractPrice`, typed statuses), so every model plugs into the Phase 2 harness, the
  Phase 5 American-IV inversion and the comparative framework.
- **Engines and where they go:**
  - Fourier (COS, plus one independent integral form): `amopt.pricing.fourier`;
  - Monte Carlo (path generation, estimators, standard errors, LSM): `amopt.pricing.mc`;
  - 2D finite differences (Heston, ADI, LCP for American): `amopt.pricing.fd2d`;
  - the 1D local-volatility PDE reuses the Phase 1D FD engine with σ(S, t).

## 3. Models, in order, with acceptance

### 3.1 Merton jump diffusion (first: cheap, closed form, already a synthetic truth)

- **European.**
  - Series formula (Poisson mixture of BSM); truncation chosen by a tail bound, not a fixed
    count.
  - Independent check by COS on the characteristic function, and by QuantLib
    `JumpDiffusionEngine`.
  - Acceptance: series vs COS ≤ 1e-10 relative on a predefined grid, and vs QuantLib within
    its documented accuracy.
- **American.**
  - LSM on simulated jump paths, plus a PIDE finite-difference scheme if the source reading
    supports a stable discretisation. Otherwise LSM with a dual bound only.
- **Identification.** λ (intensity) and δ (jump-size dispersion) trade off at short
  maturities.
  - Report the Jacobian condition number and profile scans of the objective in (λ, δ).
  - Report parameter stability across noise draws.

### 3.2 Heston stochastic volatility

- **European.**
  - Characteristic function in the Albrecher et al. form, with no branch-cut
    discontinuities; tested by continuity over long maturities.
  - COS pricing, with the truncation range from cumulants and N terms increased until the
    change is below a stated tolerance.
  - A second pricer: Lewis or Carr–Madan integral, with adaptive quadrature.
  - QuantLib `AnalyticHestonEngine` and `COSHestonEngine`.
  - Acceptance: the two own pricers agree ≤ 1e-9 absolute per unit spot on the predefined
    grid; QuantLib agrees within the larger of the two methods' stated error bounds.
  - Stress cases are reported, not hidden: long T, |ρ| near 1, small σ, Feller violated.
- **Monte Carlo.**
  - Full-truncation Euler and QE.
  - Discretisation bias measured against the COS price at 4 or more step sizes, with
    weak-order estimates and statistical error as standard errors.
  - Bias and standard error are reported separately, never merged.
  - Variance reduction: antithetic variates; a control variate (the BSM price under the same
    Brownian driver, or the COS price of a correlated payoff); common random numbers for
    Greeks.
  - Seeded PCG64, reproducible bit for bit.
- **American.**
  - Reference: 2D ADI finite differences with the LCP handled as in Phase 1D (policy
    iteration or operator splitting, read from the source first).
  - Then LSM:
    - basis functions in (S, v), with the choice registered;
    - an independent second path set for the pricing pass (so the estimate is low-biased);
    - optional dual upper bound;
    - acceptance: the LSM interval brackets the FD price on the predefined grid.
- **Calibration.**
  - The Phase 5 objective: IV-space residuals weighted by bid-ask and engine error.
  - Bounded parameters, multi-start.
  - Identification diagnostics: Jacobian condition, κ–θ and σ–ρ correlations, profile scans.
  - Stability across noise draws and across adjacent synthetic days.
  - Runtime and failure rates.
  - Synthetic recovery first: data generated by Heston itself. Then misspecification:
    Heston calibrated to Merton and Bates truths.

### 3.3 Bates (Heston plus Merton jumps), only if 3.1 and 3.2 pass

- **European.**
  - Characteristic function: the Heston one times the jump factor.
  - COS, with the second Fourier pricer as an independent check.
  - QuantLib `BatesEngine`.
- **Identification** is expected to be weak: jump parameters against vol-of-vol at short
  maturities.
  - Promotion needs a held-out pricing improvement over both Heston and Merton on synthetic
    data from a non-Bates truth.
  - Otherwise Bates is reported as not identifiable at the data available, and postponed.

### 3.4 Local volatility (needs the Phase 5 arbitrage-free surface)

- **Input.** Local variance comes from the total-variance surface w(k, T), using Gatheral's
  form of Dupire's formula. The inputs are:
  - a constrained SSVI surface (analytic guarantee), or Lemma 5.1-interpolated slices;
  - analytic or smoothed derivatives.
- **Denominator.** The formula's denominator must stay positive. A non-positive value is a
  typed failure that names the (k, T) where it occurs, never a clipped value.
- **Pricing.** The 1D FD engine with σ(S, t), for European and American options.
- **Acceptance.**
  - Consistency: local-volatility FD prices reproduce the input surface's European prices
    within the FD error, plus a stated surface-derivative error budget, on the quoted range.
  - Sensitivity of the local surface to quote noise is reported. Local volatility amplifies
    noise in ∂²w/∂k².
- **Role.** A pricing and consistency tool. Its known dynamics problem, unrealistic smile
  dynamics, is documented. It is never presented as a forecasting model.

## 4. Monte Carlo standards (all models)

- Every estimate carries:
  - n paths, n steps, the seed;
  - the standard error and a 95% interval;
  - a bias estimate where an analytic or high-accuracy reference exists.
- Convergence plots or tables are produced by a registered study, not by hand.
- Stopping rules are fixed in advance: a target standard error or a path budget.
- Greeks use common random numbers or pathwise / likelihood-ratio estimators. Each is
  validated against analytic or Fourier Greeks.

## 5. American early exercise, all models

| model | reference | second method | acceptance |
|---|---|---|---|
| BSM (validation of LSM itself) | Phase 1D FD / LR (verified to ~1e-7) | LSM | the LSM interval contains the FD price on the predefined grid |
| Merton | LSM plus dual bound (PIDE FD if adopted) | the other | the intervals overlap; the gap is reported |
| Heston | 2D ADI FD with LCP | LSM | as above |
| Bates | LSM (2D PIDE FD optional) | (none, if no second method is stable) | a lower and upper bound only; no point claim |
| local vol | 1D FD (Phase 1D) | LSM | the FD price is inside the LSM interval |

Discrete cash dividends are handled under each model as in ADR-0014 (FD) or by the spot drop
on paths (LSM). De-Americanization (Phase 5) is re-run under each model, which measures its
model dependence directly.

## 6. Calibration standards (all models)

- Synthetic recovery comes first, with known parameters, noise levels as in Phase 5, sparse
  and illiquid variants.
- Then misspecification: each model calibrated to data from the others.
- **Reported:**
  - in-sample and held-out IV RMSE (strikes and expiries);
  - share inside bid-ask;
  - parameter standard deviation across draws;
  - the identification diagnostics;
  - runtime;
  - failure rate, with typed failure reasons.
- Regularization, such as a penalty to the previous day's parameters, is allowed only if
  registered. Its effect on stability and on fit is reported together.

## 7. Phase 6 deliverables and acceptance (proposed)

1. Sources read, with notes in `docs/phase6/sources.md`.
2. `amopt.models` with Merton and Heston (European), Fourier and MC engines, and tests:
   unit, property, reference (QuantLib), benchmark register entries.
3. Monte Carlo bias and variance study (registered): Heston FT-Euler vs QE vs COS.
4. American:
   - LSM validated on BSM first;
   - Heston 2D FD and LSM.
5. Calibration studies for Merton and Heston (registered, synthetic): recovery,
   misspecification, identification, stability, cost.
6. Bates, then local volatility, each gated on the result of the step before.
7. ADRs (models subsystem, Q/P separation, MC standards), math spec, risk register, and a
   verification report with a verdict.
8. Remote CI on Python 3.12 and 3.13. Stop for review.

**Explicitly out of scope:**
- forecasting (Phases 7–8);
- real-data calibration (until WRDS is authorized and the sample passes);
- any frontend.
