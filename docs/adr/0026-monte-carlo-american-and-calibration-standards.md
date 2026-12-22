# ADR-0026: Monte Carlo, early exercise and calibration standards (Phase 6)

**Status:** proposed (Phase 6, awaiting review). **Date:** 2026-12-23.

## Decisions

1. **Monte Carlo results carry everything needed to reproduce and judge them.**
   - Each result records the path count, step count, seed (PCG64) and scheme, and gives the
     standard error from antithetic pair averages.
   - Bias is measured against an independent price (COS or series) and reported separately
     from the standard error, never merged.
   - Schemes: exact (Merton), full-truncation Euler and QE (Heston/Bates), log-Euler (local
     volatility).
   - The S_T control variate is optional and its variance-reduction factor is reported.
2. **American prices always use two methods**, each with stated bias:

   | model | reference | second method |
   |---|---|---|
   | BSM | Phase 1D FD | LSM (checked against the Longstaff–Schwartz Table 1 LSM column) |
   | Merton | own 1D PIDE FD | LSM |
   | Heston, Bates | QuantLib FD | LSM |
   | local vol | own 1D FD | LSM |

   - LSM fits the exercise rule on one path set and prices on an independent set. That makes it
     a low-biased Bermudan estimate, accepted when European < LSM < reference + 3 SE.
   - No dual upper bound is computed in Phase 6.
   - No own 2D Heston FD was built: this deviates from the Phase 6 specification, and the
     reference role is filled by QuantLib's FD (R-6-03).
3. **Calibration standards.**
   - Fits are vega-scaled, band-weighted and bounded, from deterministic multi-starts.
   - Each fit reports the optimiser message, the Jacobian condition number, parameter
     correlations, parameters at bounds, IV RMSE after inversion and runtime.
   - Synthetic recovery comes first, then misspecification and held-out expiries.
   - No regularisation is applied.
4. **Local volatility is a pricing and consistency tool.**
   - It must reprice its input surface within the FD error.
   - It fails, with the point named, where the surface admits no local volatility.
   - It is never presented as a forecasting model.
