# Phase 6 mathematical specification

All dynamics are under the pricing measure Q, with constant r and continuous yield q. X = ln(S_T/S_0).
Every characteristic function includes the carry (r − q)T. Sources are listed in `sources.md`.

## 1. Models

**Merton.**
- Dynamics: dS/S = (r − q − λm)dt + σ dW + (e^J − 1)dN, with J ~ N(μJ, δ²) and m = e^{μJ + δ²/2} − 1.
- Characteristic function:
  φ(u) = exp(iu(r − q − λm − σ²/2)T − σ²u²T/2 + λT(e^{iuμJ − δ²u²/2} − 1)).
- Series price: Σn Pois(n; λ′T) BS(S, K, T, rn, q, σn), with
  - λ′ = λ(1 + m);
  - σn² = σ² + nδ²/T;
  - rn = r − λm + n ln(1 + m)/T.
- Truncation: the series stops when the Poisson tail P(N ≥ n) < 1e-16 (scipy `pdtrc`).
  - Summing the weights instead loses the tail to rounding, measured in development.
  - Far terms that leave BSM's numerical domain are dropped only if their bound (call ≤ S e^{−qT},
    put ≤ K e^{−rn T}) times the weight is below 1e-15 · max(S, K). Otherwise the series fails.

**Heston.**
- Dynamics: dv = κ(θ − v)dt + ξ√v dW2, d⟨W1, W2⟩ = ρ dt.
- Characteristic function in Albrecher et al.'s φ2 form, with b = κ − ρξiu,
  d = √(b² + ξ²(iu + u²)) taking Re d ≥ 0, and g = (b − d)/(b + d):
  - ln φ = iu(r − q)T + (θκ/ξ²)[(b − d)T − 2 ln((1 − g e^{−dT})/(1 − g))] + (v0/ξ²)(b − d)(1 − e^{−dT})/(1 − g e^{−dT}).
- The Feller condition 2κθ ≥ ξ² is reported, not required.

**Bates.**
- φ_Bates(u) = φ_Heston(u) · exp(λT(e^{iuμJ − δ²u²/2} − 1) − iuλmT).
- Nesting: Bates reduces to Heston when λ = 0, and tends to Merton as ξ → 0 with v0 = θ = σ².

**Measure.** Every model has `measure = "Q"`, and constructing one with any other measure
raises an error.

## 2. European pricing

**COS** (Fang–Oosterlee eq. 19):
- Formula: v ≈ e^{−rT} Σ′_{k<N} Re{φ(kπ/(b−a)) e^{ikπ(x−a)/(b−a)}} V_k, with x = ln(S0/K).
- Payoff coefficients for the put: V_k = 2K(−χk(a, 0) + ψk(a, 0))/(b − a).
- Calls come from put-call parity.
- Range: [a, b] = x + c1 ± L√(c2 + √|c4|), with L = 12. The cumulants come from finite
  differences of ln φ at u = 0.
- Error estimate: |P(N, L) − P(2N, 1.5L)| with N = 512. The result is OK only if this is at most
  max(tol, tol·|P|), where tol = 1e-8.

**Gil-Pelaez.**
- Call price: C = S e^{−qT} P1 − K e^{−rT} P2, with Pj = ½ + (1/π) ∫0^∞ Re[e^{−iu ln(K/S)} fj(u)/(iu)] du.
- Integrands: f2 = φ and f1(u) = φ(u − i)/φ(−i).
- Integration: scipy `quad` on (0, 400].
- This shares no code with COS beyond the characteristic function.

## 3. Monte Carlo

**Schemes.** These are in `amopt.models.mc`:
- Merton: exact simulation;
- Heston: full-truncation Euler, and QE (Andersen; ψc = 1.5, γ1 = γ2 = ½, no martingale
  correction);
- Bates: QE plus Merton jumps with compensator −λm dt;
- local volatility: log-Euler.

**Statistics.**
- Antithetics negate the normals and use 1 − U for the uniforms. Standard errors come from the
  pair averages.
- Control variate: S_T, with E[S_T] = S0 e^{(r−q)T}. The coefficient is estimated, which
  introduces an O(1/n) bias that is negligible at the path counts used. The variance-reduction
  factor is reported.
- Bias is measured against COS. Bias and standard error are reported separately, never merged.

## 4. American exercise

**LSM** (`amopt.pricing.lsm`):
- Regression is on in-the-money paths only.
- Basis: the Laguerre basis of Longstaff and Schwartz for one-factor models. For stochastic
  volatility it is a polynomial in (S/K, v): 1, x, x², x³, v, v², xv.
- The exercise rule is fitted on one path set and applied to an independent one, which gives a
  low-biased Bermudan estimate. Immediate exercise is compared at t = 0.
- No dual upper bound is computed.

**1D PIDE / local-volatility FD** (`amopt.models.fd1d`):
- Grid: x = ln S, uniform, with nx = 1201 by default.
- Time stepping: Crank–Nicolson with four implicit quarter-steps at the start (Rannacher).
- Jump integral: 24-node Gauss–Hermite quadrature with linear interpolation. It gets the same θ
  weighting as the diffusion, and its implicit part is resolved by 3 fixed-point sweeps.
  - With an explicit jump term the error was first order in time (1.8e-3 at nt = 400 for an
    ATM 1-year Merton put).
  - With the sweeps the time error falls below the space error: 2.4e-4 at nx = 801 and 5e-5 at
    nx = 1601.
- Boundaries: Dirichlet, with discounted intrinsic values, floored at the payoff for American
  contracts.
- American exercise: policy iteration solves min(AV − b, V − g) = 0 exactly on the tridiagonal
  system.

**References for American prices:**

| model | reference | second method |
|---|---|---|
| BSM | Phase 1D FD | LSM; Longstaff–Schwartz Table 1 |
| Merton | own PIDE FD | LSM |
| Heston, Bates | QuantLib FD | LSM |
| local vol | own FD | LSM |

## 5. Local volatility

**Derivation of the total-variance form.**
- Notation: C(K, T) is the call price, F = S0 e^{(r−q)T}, k = ln(K/F), and w(k, T) is the
  total implied variance.
- Dupire's price form: σL² = 2(C_T + (r − q)K C_K + qC)/(K² C_KK).
- Write C = e^{−qT} S0 c(k, w), where c is the normalised Black call, and change variables to
  (k, w).
- Two results follow:
  - the numerator becomes ∂_T w times the Black vega factor;
  - K²C_KK becomes the same factor times g(k).
- Here g(k) = (1 − k w_k/(2w))² − (w_k²/4)(1/w + ¼) + w_kk/2, Gatheral–Jacquier eq. 2.1.
- Hence σL²(k, T) = ∂_T w / g(k).

**Verification.** The test `test_local_variance_matches_the_price_form` checks this against
finite differences of the price form on the SSVI surface: relative differences are at most
2.1e-3, within the finite-difference error.

**For SSVI:**
- w_k and w_kk are analytic.
- ∂_T w = (∂w/∂θ) θ′(t), with θ(t) linear between the fitted maturities and from 0 at t = 0.
- g ≤ 0 or ∂_T w < 0 raises `LocalVolError`, naming the point.

## 6. Calibration

**Objective.**
- Residuals are r_i = (P_model − P_mid)/(vega_i · tol_i). This is the first-order price-space
  image of the Phase 5 band-weighted IV residual.
- Model prices come from COS with N = 256 and tol = 1e-6.
- The optimiser is bounded trust-region least squares, run from deterministic starts.

**Reported.**
- The optimiser message and evaluation count.
- The IV RMSE after full inversion of the fitted prices.
- The Jacobian condition number and the parameter correlations from (JᵀJ)^{−1}.
- Which parameters ended at a bound.

**Inputs.** Only European quotes are accepted; de-Americanized points are refused.
Calibration targets Q prices on the `calibration_fit` and `held_out_pricing` tracks and is never
a forecast.
