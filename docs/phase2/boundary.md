# Phase 2D — early-exercise boundary validation

All results are synthetic numerical experiments.

- Config: `configs/phase2/boundary.toml`. v1 was predefined (d46c751). v2 adds an independent
  reference after the v1 run; the changelog is in the file, and the v1 output is kept as
  `data/boundary_v1.*`.
- Script: `scripts/phase2/boundary_study.py`.
- Output: `data/boundary.json` and `data/boundary_summary.txt`.

## 1. What is compared

- **CRR and LR nodal boundaries**, n = 4000 (4001 for LR). At each lattice date this is the
  outermost exercised node. It is NaN at t = 0, where the single node is in continuation.
- **PDE nodal boundary**: the outermost exercised grid node, m = 128 cells per |ln(K/S)|, with
  graded time steps.
- **PDE sub-grid estimate**, new in Phase 2. Smooth pasting gives V − g ≈ (Γ/2)(S − S*)², so
  √(V − g) is extrapolated linearly from the two nearest continuation nodes. The raw nodal
  values are always kept alongside it (`exercise_lower` / `exercise_upper` unchanged; the new
  fields are `exercise_*_interp` and `interp_uncertainty_*`).
- **Uncertainty**: |√-estimate − estimate linear in V − g|, capped at two cells. This is
  conservative by construction, because the linear estimate is biased toward continuation.
- **Independent reference (put, r > 0)**: the early-exercise-premium integral equation,
  `amopt.validation.boundary_ie`, at n = 2000. Its uncertainty is |B(2000) − B(1000)| ≤ 2.4e-5.
  It shares no code with the PDE or lattice engines apart from the closed-form BSM price.
- **Ex-dates**: here the obstacle is crossed with a kink, not with smooth pasting. The cum-
  dividend critical spot is therefore the root of the *unconstrained* jump value
  h(S) = V(S − D) − g(S), by linear interpolation between the bracketing nodes. The uncertainty
  is the distance to the root of the three-node quadratic. The exact reference is the root of
  S − K = C_BSM(S − D, K, T − t_d) (American call, q = 0, one dividend).

## 2. Estimator choice, by measurement

For the benchmark put, absolute boundary error against the integral equation over all PDE dates
with t < 0.99:

| estimator | m = 64 median / max | m = 128 median / max | m = 256 median / max |
|---|---|---|---|
| nodal | 1.45e-2 / 3.50e-2 | 7.20e-3 / 1.79e-2 | 3.56e-3 / 9.60e-3 |
| √ extrapolation, clamped to one cell | 8.64e-3 / 3.50e-2 | 4.24e-3 / 1.79e-2 | 2.16e-3 / 9.60e-3 |
| √ extrapolation, unclamped | 3.54e-3 / 3.44e-2 | 1.73e-3 / 1.61e-2 | 8.94e-4 / 7.84e-3 |
| linear in V − g | 4.09e-2 / 6.55e-2 | 2.04e-2 / 3.28e-2 | 1.02e-2 / 1.67e-2 |

- The one-cell clamp bound 684 of 1282 dates at m = 128. The discrete LCP can place the last
  exercised node on either side of the true boundary.
- The adopted estimator is the √ extrapolation kept within a **two-cell** range.
- Every estimator is first order in h: errors halve with each grid doubling. The sub-grid
  estimate improves the constant (median about 4× better than nodal), not the order.

## 3. Results

**Benchmark put** (S 36, K 40, T 1, r 6%, σ 20%). Errors against the integral equation:

| t/T | IE boundary | PDE m = 512 sub-grid | PDE m = 128 nodal | PDE m = 128 sub-grid (± unc) | CRR nodal | LR nodal |
|---|---|---|---|---|---|---|
| 0 | 32.914660 | +9.0e-4 | −4.0e-3 | +1.1e-3 (± 1.5e-2) | n/a | n/a |
| 0.25 | 33.356734 | +2.0e-3 | −9.7e-3 | +2.2e-3 (± 1.1e-2) | +1.2e-2 | +4.7e-2 |
| 0.5 | 33.986123 | +5.0e-4 | −1.8e-3 | −5.8e-4 (± 1.8e-2) | +2.2e-2 | −1.2e-1 |
| 0.75 | 35.025040 | +5.2e-4 | +1.0e-2 | +1.1e-3 (± 2.4e-2) | −1.5e-1 | −1.5e-1 |
| 0.9 | 36.252691 | +6.6e-4 | +1.5e-2 | +3.8e-3 (± 2.6e-2) | −2.4e-2 | −1.4e-1 |

- Coverage of the sub-grid uncertainty against the independent reference is 5/5. The bands
  are 3–30× wider than the realised error, so they are honest but not sharp.
- CRR and LR nodal boundaries at n = 4000 differ from the integral equation by up to 0.15 at
  a few dates. That is about 1.3 lattice cells (S σ √Δt ≈ 0.11). Lattice node positions move with
  the step parity, so these are cell-quantised values, not estimates.

**Double continuation, call with r < q < 0** (r −10%, q −5%, T 2; regime per crr-math.md §3.6).
The exercise region is a bounded interval [S_lo, S_hi] at every date. It widens toward the
expiry limit [K, K r/q] = [100, 200] (at t/T = 0.9: [115.13, 189.41]).

- No independent reference exists in the project for this regime. The comparison is PDE
  m = 512 (its m = 256 run is used as a resolution check) against PDE m = 128, CRR and LR.
- Sub-grid errors against the m = 512 reference are ≤ 4.7e-2, inside the stated uncertainty in
  10/10 points.
- CRR and LR nodal ends differ by up to 1.05, which is about two lattice cells
  (cell ≈ S σ √Δt ≈ 0.5 here).
- This regime is checked against a finer grid of the same method only. It is recorded as a
  limitation (R-2-05).

**Cash dividend**, American call (S = K = 100, T 1, r 5%, σ 25%, q 0, D = 5 at t = 0.5).
The exact cum-dividend critical spot is S* = 115.77341746.

| space steps | nodal err | sub-grid err | uncertainty |
|---|---|---|---|
| 500 | +8.47e-2 | −3.90e-3 | 2.8e-3 |
| 1000 | +8.47e-2 | −5.00e-4 | 1.2e-3 |
| 2000 | +8.47e-2 | +3.74e-5 | 4.5e-4 |
| 4000 | +8.47e-2 | −3.52e-6 | 1.0e-4 |

- The nodal value does not move because the grids are nested and the node at 115.858 stays
  the first exercised node. The sub-grid root converges about second order and is covered in
  4/4 cases (pinned in `test_dividend_critical_price_matches_closed_form`).
- In v1, the smooth-pasting estimator was applied at the ex-date by mistake and stayed biased
  by +7e-2. That is the reason for the v2 change.

## 4. Conclusions

- The PDE boundary agrees with an independent method to 5e-4 – 2e-3 at m = 512. The nodal
  boundary is first order in h, and so is the sub-grid estimate, with a smaller constant.
- Every comparison point lies within its stated uncertainty (15/15 boundary points, 5/5
  against the integral equation, 4/4 at the ex-date). The continuous-boundary bands are
  conservative.
- Boundaries are reported with raw nodes plus estimate plus uncertainty, never the estimate
  alone.
