# ADR-0016: PDE time grids and dividend-jump interpolation (Phase 2)

Status: accepted (Phase 2), pending user approval
Date: 2026-12-21

## Decision 1: dividend-jump interpolation is PCHIP (amends ADR-0014 item 6)

- The measured comparison is in `docs/phase2/dividend-interpolation.md`
  (config `configs/phase2/dividend_interpolation.toml` v2).
- Selection rule, fixed before the run: positivity and monotonicity are hard constraints; then
  worst European theta at N = 2000, with price within 2× of the best.
- Cubic not-a-knot violated both hard constraints on the stress set: 6/96 negative post-jump
  values (min −5.09e-5) and 25 monotonicity violations. Linear has 25× worse theta and the
  largest convexity defects. PCHIP passes both hard constraints, with prices and Greeks within
  1.1× of cubic.
- Cubic and linear stay selectable (`FDConfig.dividend_interpolation`). Negative values are
  classified, never clipped (audit patch, review 2).

## Decision 2: time grids

- `FDConfig.time_grid` ∈ {uniform (default), graded (τ ∝ m²), adaptive (Forsyth–Vetzal eq. 10.1)}.
- The default stays **uniform** in Phase 2, so Phase 1 results are reproduced bit for bit.
- Evidence (`docs/phase2/time-stepping.md`):
  - graded reaches price error 1e-5 in 46–106 steps; uniform CN-R4 does not within 800 and
    converges at order ≈ 1.25;
  - adaptive meets the second-order criterion only on the Forsyth–Vetzal case;
  - adaptive needs dt0 refined together with dnorm;
  - with cash dividends, adaptive is second order but with a ~14× larger constant.
- **Recommendation for Phase 2V**: make graded the default. This is deferred for approval
  because it changes reported Phase 1 numbers at fixed step counts.
- Adaptive is opt-in. Rannacher BE steps are applied at the start of every segment. Adaptive
  steps land exactly on ex-dates. For r < 0 the step is capped at 0.9/|r| (M-matrix).

## Decision 3: early-exercise boundary reporting

- Boundaries are reported as raw nodes plus a sub-grid estimate plus an uncertainty (√(V − g)
  extrapolation within two cells), and the raw nodes are always kept. At ex-dates the critical
  spot is the root of the unconstrained jump value.
- Both choices were made by measurement against independent references (`docs/phase2/boundary.md`).
