# Phase 6 audit resolution (review of PR #8 at 5b26894)

The independent review raised five findings and asked for four decisions to be applied. Each
finding was **reproduced on the unfixed commit before any change**:
`tests/unit/test_phase6_audit.py` was written against the old interfaces and run on 5b26894
(14 failed, 3 passed; the 3 that passed are sanity checks). The test output and a numerical
probe are kept verbatim in `docs/phase6/audit/reproduction-on-5b26894.txt` and
`docs/phase6/audit/probe_5b26894.py.txt`. The results published at 5b26894 are kept in
`docs/phase6/data/pre-audit-5b26894/`; no result was deleted.

## Finding 1: calibration failure handling (confirmed)

**Defect.** `calibrate` read `cos_price(...).value` without checking `ok`, and computed the
IV RMSE with `nanmean`, so failed inversions dropped out of the mean. The study script's
held-out RMSE had the same `nanmean`. `synthetic_quotes` skipped truth points whose IV could not
be inverted, without saying so.

**Reproduced.**
- With one quote's COS price forced to fail (finite value, `ok` False), 5b26894 returned
  `success=True`.
- With one IV inversion forced to fail, it returned `success=True` and a finite RMSE.
- A truth price below intrinsic value was silently dropped.

**Fix** (`amopt.models.calibrate`):
- During the search, a parameter vector with any failed COS price gets the penalty residual
  and is counted (`failed_evaluations`).
- At the optimum, every quote's price must be OK and every IV inversion must succeed.
  Otherwise `success` is False, `iv_rmse` is NaN and `failures` lists the reasons.
  `optimizer_success` keeps the optimiser's own flag separately.
- `iv_errors()` applies the same rule to any other set of points. The study script uses it
  for every held-out RMSE.
- `synthetic_quotes` raises on a failed truth inversion unless the caller passes a `skipped`
  list, which collects the reasons. The noise draw is now taken for every grid point, so a
  skip cannot shift the noise of later points. With no skips the noise sequence is unchanged.
- The study scripts read every price through `_v()`, which raises on a result that is not OK.

## Finding 2: Fourier pricing safeguards (confirmed)

**Defect.** COS checked only the refinement error and finiteness. Gil-Pelaez checked only
finiteness: not its quadrature error, not the truncation of the integral at u = 400, and not
the no-arbitrage bounds. Neither checked the characteristic function, and S = inf was
accepted.

**Reproduced (5b26894).**

| case | 5b26894 result | correct value |
|---|---|---|
| Gil-Pelaez put, σ = 0.01, T = 1 day (\|φ(400)\| ≈ 0.98) | **−0.000562, ok=True** | 0.017028 |
| COS call on a non-martingale φ (compensator missing) | **2.6534, ok=True** | 7.7333 (BSM) |
| COS with S = inf or r = NaN | NaN with ok False, but no input error | ValueError |

**Fix** (`amopt.pricing.fourier`, all documented in the module docstring):
- **Inputs:** finite S, K, T, r, q, with S, K, T > 0. Anything else raises ValueError.
- **Characteristic function:** φ(0) = 1, and the martingale condition φ(−i) = e^{(r−q)T}
  holds to a relative 1e-8.
- **COS:** the cumulants must be finite with c2 > 0, and the refinement error must be within
  tolerance.
- **Gil-Pelaez:**
  - the quadrature must converge (scipy's own flag), and its error estimate must be within
    tolerance;
  - the truncation tail is bounded explicitly, and the upper limit is doubled up to
    `max_upper = 1e5` until the bound is below `tol`. The case above now integrates to
    u = 12,800 and returns 0.0170282209 (error 2e-13);
- **No-arbitrage bounds:** both pricers check them, with a slack equal to the larger of the
  method's error estimate and `tol`. A value outside the bounds is returned **unchanged**
  with `ok` False. Nothing is clipped.

## Finding 3: finite-difference protections (confirmed)

**Defect.** `amopt.models.fd1d` lacked the Phase 1D safeguards:
- there was no M-matrix test;
- the central convection term broke the Peclet condition without detection;
- the jump fixed point ran exactly 3 sweeps with no convergence test;
- the LCP result was returned as `np.maximum(V, g)`, a silent clip, with no acceptance test;
- there was no bounds check.

**Reproduced (5b26894).**

| case | 5b26894 | correct |
|---|---|---|
| European put, σ = 0.01, r = 0.2, nx = 51 (Peclet broken) | **−0.0551, ok=True** | 0.0000 |
| Merton put, λ = 5, T = 5, nt = 8 (3 sweeps) | **31.896, ok=True** | 33.685 (series) |
| same at the default nt = 400 | 33.68635 (3 sweeps) vs 33.68650 (50 sweeps) | |

**Fix.** These are the Phase 1D standards (ADR-0013) carried over, each recorded in the
result's `diagnostics`:
1. **M-matrix test.** Every implicit matrix must have non-positive off-diagonals, a positive
   diagonal and strict diagonal dominance on every interior row. Convection is central where
   the cell Peclet condition holds and upwind at the nodes where it fails (the default
   `convection="auto"`; the count of upwinded nodes is reported). `"central"` refuses a grid
   that breaks the condition.
2. **Jump fixed point.** The contraction bound ρ = kθλ / min_i(a_ii − Σ|a_ij|) must be below 1.
   The iteration stops only when the a-posteriori bound on the remaining error,
   ρ/(1−ρ) · max|ΔV|, is at most 1e-12 · max(1, |V|). If that doesn't happen within 200
   sweeps, the solve fails with a reason. The λ = 5, nt = 8 case now converges and gives
   33.685 (error 4e-4, all from time discretisation).
3. **LCP acceptance.** Policy iteration uses the Phase 1D tie rule. The final iterate must
   pass the scaled primal, dual and complementarity acceptance test on every interior row.
   The result is never clipped.
4. **Bounds.** The value at S0 must satisfy the model-free bounds, including the
   dividend-adjusted call lower bound and the American intrinsic and upper bounds. `nx` must
   be odd so that S0 is a grid node and the value is not interpolated.
5. **Finite inputs** are required, and a local volatility that is not finite and positive on
   the grid is a typed failure.

The Crank-Nicolson explicit-half monotonicity is reported, not required, as in Phase 1D.

## Finding 4: LSM selection bias (confirmed)

**Defect.** `lsm_price` returned `max(pricing-set estimate, payoff now)`. That lets the
independent evaluation sample choose the exercise-now decision, which biases the estimate
upwards: E[max(X, c)] ≥ max(E[X], c).

**Reproduced.** The training paths crash, so continuing is optimal. On pricing paths that
stay flat, 5b26894 returned the payoff now, 10.0, where the training policy's value on those
paths is 10e^{-0.05} = 9.512.

**Fix** (`amopt.pricing.lsm`):
- **The whole policy comes from the training paths,** including the t = 0 decision, which
  compares the payoff now with the in-sample training estimate. The pricing set only values
  that policy.
- **Fields:** `exercise_at_zero` is reported. `bound_kind = "estimated_lower_bound"` marks
  the estimate as low-biased in expectation but not a guaranteed bound.
  `lower_confidence_95` = value − 1.645 SE is labelled a one-sided *statistical* lower bound
  of the policy value, not a numerical bound.
- **Start check:** training and pricing paths must start from the same spot.
- **Dual upper bound:** none. It is postponed (owner decision) and remains listed as a
  limitation.

## Finding 5: missing baseline comparison (confirmed)

**Defect.** Specification section 0.3 requires a pre-registered held-out pricing study
against BSM with the SSVI/SVI surface and the nearest simpler dynamic model. It was not run:
EXP-6-SYN-004 compared models only with each other.

**Fix.** EXP-6-SYN-005 (`configs/phase6/EXP-6-SYN-005.toml`) was registered
(sha256 `de71c145…`) before its code was written:
- **Benchmarks:** BSM with a constrained SSVI surface, BSM with penalised SVI slices
  (Lemma 5.1 interpolation in maturity), and the nearest simpler dynamic model: BSM-flat for
  Merton and Heston, and Heston and Merton for Bates.
- **Held-out sets:** expiries T = 0.75 and 1.5, the midpoint strikes, and extrapolation to
  T = 3.
- **Promotion rule:** at least 10% and 0.1 vol point better on held-out expiries on a truth
  generated by another model, not worse on held-out strikes, and median calibration cost of
  30 s or less.

Results: `docs/phase6/studies.md` (S5) and the verification report.

## Decisions applied

- **Own 2D Heston ADI FD:** postponed to an enhancement phase (owner approval). QuantLib's
  FdHeston and FdBates engines remain the named external reference for American Heston and
  Bates (R-6-03).
- **LSM dual upper bound:** postponed (owner approval). The limitation is documented in
  `lsm.py`, the risk register and the report (R-6-02).
- **Discrete cash dividends** are implemented under every Phase 6 model (ADR-0014 model A,
  spot drop):
  - `fd1d` takes `dividends`: the jump condition V(S, t_d−) = V(S − D, t_d+) with PCHIP in x,
    limited liability, exercise cum-dividend, and dividend-aware boundaries and bounds;
  - every Monte Carlo simulator drops the spot at ex-dates, which must be recording times,
    and the column at an ex-date holds the cum-dividend price;
  - `european_mc` refuses the S_T control-variate mean on dividend paths;
  - `amopt.models.american.ModelEngine` routes every contract to an engine that models it.
    The Fourier engines still refuse cash dividends, so no engine ignores them.

  Validation:
  - `fd1d` agrees with the Phase 1D dividend engine within 1.25e-4 (12 European and American
    puts and calls);
  - the Merton PIDE agrees with exact spot-drop Monte Carlo within 1 SE;
  - Heston Monte Carlo and LSM bracket QuantLib's FdHestonVanillaEngine with the same
    dividends (European within 0.8 SE);
  - zero dividends reproduce the no-dividend price exactly;
  - a dividend creates an American call early-exercise premium.
- **Unread primary literature** is an open source-verification task (`docs/phase6/sources.md`,
  "Open verification tasks"). No production-level claim rests on an unread source.
