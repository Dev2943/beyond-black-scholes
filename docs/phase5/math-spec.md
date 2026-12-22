# Phase 5 mathematical specification

Sources read for this phase: Gatheral and Jacquier, "Arbitrage-free SVI volatility surfaces"
(arXiv:1204.0646, read 2026-12-22 through ar5iv). Equation, lemma and theorem numbers below
are theirs. Merton (1976) is used only for the synthetic jump-diffusion truth. Where a
statement is derived here rather than taken from the paper, it says so, and the tests check it
numerically.

Notation: the forward is F_T, the discount factor is D_T, forward log-moneyness is
k = ln(K/F_T), total implied variance is w(k, T) = σ_BS(k, T)² T, and θ_T = w(0, T).

## 1. American implied volatility (`amopt.pricing.american_iv`)

**Price function.** For a fixed engine E (FD, CRR, LR or BAW), contract and market state,
P_E(σ) is the engine's American price at volatility σ. The American implied volatility is the
root of P_E(σ) = P_obs on [σ_min, σ_max] = [1e-3, 5]. No European formula is used at any
point. A European contract is refused with an error, which is the 5A ban on silent
substitution.

**Model-free bounds.** The American price must satisfy
- lower bound: max(intrinsic, European lower bound);
- upper bound: S for calls, K for puts.

With cash dividends, the European lower bound uses S − PV(D). A price outside these bounds
returns PRICE_OUT_OF_BOUNDS and no root.

**Flat region (non-identifiability).** Deep in the exercise region P_E(σ) equals intrinsic
value over an interval [σ_min, σ*]. A price within `price_tol` of intrinsic has a whole
interval of σ consistent with it. The result is NOT_IDENTIFIABLE, and
`identifiable_interval = [0, σ*]` records the interval; it is never reported as a point.

**Engine validity floor.** Some engines are invalid at σ_min; for example, a lattice's
branch probabilities leave [0, 1] when the drift dominates. The floor is then doubled until
the engine is valid, and `diagnostics["sigma_floor_effective"]` reports the new floor.

**Root finding.** The bracket is checked first: if P_E(σ_min) > P_obs or P_E(σ_max) < P_obs,
the result is BRACKET_EXHAUSTED (above P_E(σ_max)) or BOUNDARY_SOLUTION (below P_E(σ_min), reported at the floor). Brent's method is then run with
xtol = 1e-7 and rtol = 1e-15, which is the smallest rtol SciPy accepts.

**Conditioning and engine error.**
- Vega comes from a central difference at the root: ν = ∂P_E/∂σ.
- An optional second engine E′ gives the engine error ε = |P_E′(σ̂) − P_E(σ̂)|.
- First order, this gives the σ uncertainty δσ = ε/ν.
- If δσ/σ̂ > `max_rel_uncertainty` (1e-2), the result is NOT_IDENTIFIABLE. The engine cannot
  tell the root apart from its neighbours.

**Bid-ask interval.** The bid and the ask are inverted separately. Each edge keeps its
BoundKind: a root, the floor σ_min (price at or below the lower bound), or no finite edge.

## 2. De-Americanization (`amopt.calibration.deamericanize`), hypothesis H-ARCH-1

Given an American quote P_obs and engine E:
1. σ̂ = American IV (§1).
2. The American model price P_E^A(σ̂) reproduces P_obs to the root tolerance.
3. The European-equivalent price is P_E^E(σ̂), from the European twin on the same engine
   (BSM for BAW, which has no European mode).
4. The model early-exercise premium is EEP = P_E^A(σ̂) − P_E^E(σ̂).
5. The forward is F = (S e^{−qT} − PV(D)) e^{rT}, D = e^{−rT}.
6. The Black IV is the Black (1976) IV of P_E^E(σ̂) on (F, D), so k = ln(K/F) and w = σ_B² T.

**The hypothesis.** The European-equivalent price is a model counterfactual: it is never an
observed European price. H-ARCH-1 says it equals the price the same underlying would have
under European exercise. That holds when the constant-σ model used for the inversion is the
generating model, up to engine error. It fails by an amount the study measures when the
generating model differs, for example deterministic σ(t) with the same total variance.

**Cash dividends.** Under the spot-drop dividend model the European price is not the BSM price
on S − PV(D). This is why §2 inverts the FD European twin on the exact forward rather than
assuming the escrowed model. The Black IV of a correctly specified European-equivalent price
is therefore not σ when there are cash dividends. The study compares it with the Black IV of
the true European price.

**OTM selection.** Surfaces are built from OTM quotes only: puts with K < F and calls with
K ≥ F. The EEP there is small, and ITM puts can sit in the flat region of §1.

## 3. Raw SVI (`amopt.volsurface.svi`)

**Raw SVI (eq. 3.1).** w(k) = a + b { ρ (k − m) + √((k − m)² + σ²) }. It requires b ≥ 0,
|ρ| < 1, σ > 0, and a + b σ √(1 − ρ²) ≥ 0 (min w ≥ 0).

**Butterfly function (eq. 2.1).**

g(k) = (1 − k w′/(2w))² − (w′²/4)(1/w + 1/4) + w″/2.

**Lemma 2.2.** A slice is free of butterfly arbitrage iff g ≥ 0 everywhere and
d₊(k) = −k/√w + √w/2 → −∞ as k → +∞.

**Wings (derived here).**
- As k → ±∞, w ≈ b(1 ± ρ)|k|.
- Write s = b(1 + ρ) for the right-wing slope. Then d₊ ≈ √k (−1/√s + √s/2), which tends to
  −∞ iff s < 2. So the second condition of Lemma 2.2 holds iff b(1 + ρ) < 2.
- Lee's moment formula bounds both wing slopes by 2, so b(1 + |ρ|) ≤ 2 is necessary.
- `RawSVI.wing_slopes` and `butterfly_report` check both conditions exactly; only g is
  checked on a grid.

**SVI-JW (eq. 3.5).** The parametrisation is reproduced. The paper's Vogt example, raw
(−0.0410, 0.1331, 0.3060, 0.3586, 0.4153), gives JW (0.01742625, −0.1752111, 0.6997381,
1.316798, 0.0116249) to the digits printed in the paper. Its butterfly arbitrage (g < 0 near
k ≈ 0.6–1.0) is detected.

## 4. SSVI (`amopt.volsurface.ssvi`)

**SSVI (eq. 4.1).**

w(k, θ) = (θ/2) { 1 + ρ φ(θ) k + √((φ(θ) k + ρ)² + 1 − ρ²) }.

**Corollary 4.1.** The surface is free of static arbitrage if all four conditions hold:
1. θ_t is nondecreasing;
2. 0 ≤ ∂_θ(θφ) ≤ (1 + √(1 − ρ²)) φ/ρ² (Theorem 4.1: necessary and sufficient for no calendar
   arbitrage);
3. θφ(1 + |ρ|) < 4;
4. θφ²(1 + |ρ|) ≤ 4.

Conditions 3 and 4 come from Theorem 4.2 and are sufficient for no butterfly arbitrage.
Lemma 4.2 shows condition 3 with ≤ is necessary.

Derivations for each φ family (the module docstring has the same text). Everything here is
derived and then checked numerically in `tests/unit/test_phase5_surfaces.py`.

**Heston-like φ (Example 4.1).** φ = h(u)/u, where u = λθ and h(u) = 1 − (1 − e^{−u})/u.
- θφ = h(u)/λ increases to 1/λ. So condition 3 holds for all θ iff λ ≥ (1 + |ρ|)/4, matching
  Remark 4.5.
- θφ² = h(u)²/(λu). Let M = sup_u h(u)²/u ≈ 0.1614 (computed numerically). Condition 4 holds
  for all θ iff λ ≥ M(1 + |ρ|)/4.
- Since M < 1, condition 3 binds.

**Power law (Example 4.2).** φ = η θ^{−γ}, with γ ∈ (0, 1).
- Condition 2 holds with ratio 1 − γ.
- Condition 3 holds for θ < (4/(η(1 + |ρ|)))^{1/(1−γ)}.
- Condition 4 is bounded above when γ < ½, holds on all of θ > 0 iff η²(1 + |ρ|) ≤ 4 when
  γ = ½, and is bounded below when γ > ½.
- So the guarantee covers a bounded θ range, and the code reports that range.

**Modified power law (Remark 4.4, eq. 4.5).** φ = η/(θ^γ (1 + θ)^{1−γ}). The paper states
η(1 + |ρ|) ≤ 2 is sufficient. Checked here for γ ∈ (0, ½]:
- θφ = η(θ/(1 + θ))^{1−γ} < η, so condition 3 holds.
- θφ² = η² θ^{1−2γ}(1 + θ)^{−(2−2γ)}:
  - for γ = ½ this is η²/(1 + θ) ≤ η²;
  - for γ < ½ its maximum is at θ* = 1 − 2γ and stays below η².
- So θφ²(1 + |ρ|) ≤ η(η(1 + |ρ|)) ≤ 2η ≤ 4/(1 + |ρ|) ≤ 4, and condition 4 holds.
- ∂_θ(θφ) = (1 − γ)φ/(1 + θ) ∈ [0, φ], and φ ≤ (1 + √(1 − ρ²))φ/ρ², so condition 2 holds.
- For γ > ½, θφ² → ∞ as θ → 0, so the guarantee is not applied. The constrained fit
  restricts γ ≤ ½.

**Constrained fit (`fit_ssvi`, constrained=True).** The parametrisation makes the guarantee
hold by construction:
- θ_i = Σ_{j ≤ i} e^{x_j}, which is increasing (condition 1);
- ρ = 0.999 tanh x;
- η = 2/(1 + |ρ|) · sigmoid(x);
- γ = ½ sigmoid(x);
- for the Heston family, λ = (1 + |ρ|)/4 + e^x.

**Theorem 4.3** (adding a nondecreasing α_t keeps the surface arbitrage-free) is not used for
fitting in this phase.

## 5. Finite-grid checks (`amopt.volsurface.arbitrage`)

- **Butterfly:** g(k) on a grid, from central differences of the fitted w.
- **Calendar:** w_{i+1}(k) − w_i(k) ≥ 0 on a grid.
- **Crossedness:** the grid version of Definition 5.1, max_k max(0, w_i − w_{i+1}).
- **Price space:** strike monotonicity and convexity of one expiry's prices on non-uniform
  strikes. This applies to American prices too: an American price is convex in K because it
  is homogeneous of degree one in (S, K) and convex in S. The study uses it as a screen, not
  a proof.

Every grid result carries the note "finite-grid diagnostic, not a proof". A guarantee is
claimed only from §3's exact wing conditions together with g on a grid, or from §4's analytic
conditions.

## 6. Maturity interpolation (`amopt.volsurface.interpolate`, Lemma 5.1)

Between fitted slices t₁ < t < t₂, at fixed k, Lemma 5.1 interpolates prices with weights
α = (√θ₂ − √θ_t)/(√θ₂ − √θ₁), where θ_t is linear in t between θ₁ and θ₂.
- Before the first slice, t₀ = 0 with intrinsic value.
- After the last slice, w(k, t) = w_n(k) + θ_t − θ_n, with θ_t continuing at the last slope
  (Section 5.1); at most 25% beyond t_n.
- k is limited to the quoted range ± 0.25. Outside it the code raises `ExtrapolationError`
  instead of returning a number.

**Interpolating OTM prices (derived here).** In normalised units (price / (F D)), call and put
satisfy c(k, w) − p(k, w) = 1 − e^k at every w. A convex combination of calls with weights
(α, 1 − α) is therefore the same combination of puts plus 1 − e^k. Inverting either gives the
same w. The code interpolates and inverts OTM prices because an ITM call's time value falls
below double precision long before an OTM put's.

**Measured limit.** The method is free of arbitrage, but its accuracy is limited.
- With exact SSVI slices at T = 0.25 and 1.0, interpolation at T = 0.5 stays between its
  neighbours and is accurate at the money. It overstates wing variance by several vol points.
- The cause: deep-OTM prices are convex in w, so averaging prices overweights the larger-w
  slice.
- The test `test_lemma_5_1_is_arbitrage_free_but_inaccurate_in_wings_across_a_wide_gap`
  records this. The held-out-expiry study compares it with SSVI's own θ interpolation.

## 7. Calibration objective (`amopt.calibration.objectives`, `svi_fit`)

**Residuals.** Each quote contributes (σ_model(k) − σ_mid)/tol, where tol =
max(½(σ_ask − σ_bid) + σ_engine, floor):
- σ_engine is the de-Americanization engine uncertainty (§1), zero for European quotes;
- floor = 1e-3, so a zero-spread quote cannot dominate.

A missing bid IV (a bid at or below the lower bound) uses the mid for that edge.

**Raw SVI.**
- `free`: bounded least squares (trust-region reflective), with six starts.
- `penalised`: starts from the free fit plus two default starts, and adds three penalties:
  - the wing bound b(1 + |ρ|) ≤ 2;
  - one grid residual per point, 1e5 · min(g − 1e-4, 0), on 401 points over [−1.5, 1.5];
  - with a previous slice, one calendar residual per grid point,
    1e5 · min(w − w_prev − 1e-6, 0).
- The 1e-4 margin covers dips between grid nodes. The reported check uses 3001 points.

**Benchmarks.**
- Flat: one w per slice.
- Quadratic: w = c₀ + c₁k + c₂k², by weighted least squares in IV.

**Metrics.**
- IV RMSE against the mids;
- the share inside the bid-ask IV band;
- for synthetic truths, RMSE against the noiseless truth on a 41-point grid inside the quoted
  range ("truth RMSE");
- wing RMSE on the 0.25 beyond the last quoted k.

## 8. Synthetic truths (`amopt.validation`)

- **SSVI truth:** modified power law, ρ = −0.6, η = 1.2, γ = 0.4, θ = (0.004, 0.01, 0.021,
  0.044) at T = (0.1, 0.25, 0.5, 1.0). Its guarantee holds: η(1 + |ρ|) = 1.92 ≤ 2.
- **Merton (1976) jump diffusion:** σ = 0.15, λ = 0.6, μ_J = −0.12, δ = 0.10. The price is the
  Poisson(λ′) mixture of BS prices at (r_n, σ_n).
  - It is checked against put-call parity, the λ = 0 Black-Scholes limit, and an independent
    400k-path Monte Carlo during development (all five strikes within MC error).
  - Its smile is not SVI or SSVI.
- **Variance-time tree (`american_truth`):** a binomial tree with equal variance per step, for
  deterministic σ(t). It is the truth for the misspecification study.
- **Quotes:** mid = truth IV + U(−1, 1) · half-spread · noise, with half-spread = 0.002 +
  0.004|k|. Sparse and illiquid variants change the strike count, widen the wing spreads (×5)
  and add ±3 half-spread outliers to 10% of quotes.

All of this is synthetic. None of it is market data, and none of it supports a claim about
forecasting.
