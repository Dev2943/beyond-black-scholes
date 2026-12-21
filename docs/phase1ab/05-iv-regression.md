# Implied-volatility regression and recovery report (Phase 1B)

**Scripts:** `scripts/phase1ab/iv_regression.py` (old vs new) and
`scripts/phase1ab/iv_solver_study.py` (Brent vs bisection vs Newton).
**Data:** `data/iv_regression_cases.csv`, `data/iv_recovery_grid.csv`,
`data/iv_regression_summary.json` and `data/iv_solver_study.json`.

## 1. Old project: imported read-only

The old pricer was used exactly as it is:
- Old pricer: `Dev2943/bsm-pricer` at commit `5e4a74b418ff5d2d8110e05b01ffa9d0165b0a53`,
  imported from its working tree with `sys.dont_write_bytecode = True`.
- The SHA-256 of all 8 `.py` files was taken before and after the run. The hashes were identical,
  and the script aborts if they are not. `git status` in that repo was clean afterwards.
- All prices are 60-digit mpmath values rounded once to float64, with q = 0 because the old model
  has no dividend yield. The true σ is therefore exact.

## 2. Regression table

Columns:
- **Old Newton** and **Old bisection:** what `implied_vol_newton` and `implied_vol_bisection`
  return with their default settings.
- **Recovery error:** |σ̂ − σ| / σ for the new solver.
- **Uncertainty:** the new solver's reported relative σ-uncertainty, from price precision alone.
- **Vega:** the true vega.

S = 100 throughout. The other inputs are in the CSV.

| Case | True σ | Price | Old Newton | Old bisection | New estimate | New status | Recovery error (rel) | Reported uncertainty (rel) | Residual | Vega |
|---|---|---|---|---|---|---|---|---|---|---|
| P0 bug: premium 3.0e-9 | 0.5 | 3.0238e-09 | 0.2 | 0.312594 | 0.5 | SUCCESS | 0.0e+00 | 3.3e-15 | 2.9e-24 | 2.381e-07 |
| P0 bug: premium 7.0e-12 | 0.5 | 6.9936e-12 | 0.2 | 0.312594 | 0.5 | SUCCESS | 0.0e+00 | 3.1e-15 | 5.7e-27 | 7.156e-10 |
| P0 bug: premium 2.4e-13 | 0.3 | 2.4298e-13 | 0.2 | 0.312594 | 0.3 | SUCCESS | 0.0e+00 | 3.7e-15 | 1.2e-27 | 4.558e-11 |
| tiny premium 2e-26 | 0.2 | 2.0629e-26 | 0.2 | 0.312594 | 0.2 | SUCCESS | 1.4e-16 | 4.7e-15 | -1.2e-40 | 1.170e-23 |
| tiny premium 1e-157 | 0.3 | 1.1051e-157 | 0.2 | 1.25008 | 0.3 | SUCCESS | 0.0e+00 | 3.5e-15 | -6.6e-171 | 2.639e-154 |
| deep OTM put | 0.25 | 7.5279e-14 | 0.2 | 0.312594 | 0.25 | SUCCESS | 2.2e-16 | 3.4e-15 | -1.0e-27 | 1.732e-11 |
| ATM 1y | 0.2 | 1.0451e+01 | 0.2 | 0.2 | 0.2 | SUCCESS | 1.8e-15 | 2.3e-14 | 0.0e+00 | 3.752e+01 |
| deep ITM call, TV visible | 0.3 | 3.4395e+01 | 0.3 | 0.3 | 0.3 | SUCCESS | 1.9e-16 | 2.6e-14 | 0.0e+00 | 1.284e+01 |
| deep ITM call, TV lost | 0.2 | 9.0488e+01 | 0.2 | raises RuntimeError | 0 | BOUNDARY_SOLUTION | — | — | — | 1.102e-29 |
| near expiry 1h | 0.4 | 1.4530e-03 | 0.4 | 0.4 | 0.4 | SUCCESS | 2.8e-16 | 4.6e-14 | -4.6e-18 | 2.858e-02 |
| near expiry 1min, OTM | 0.3 | 3.1868e-36 | 0.2 | 0.625088 | 0.3 | SUCCESS | 3.7e-16 | 9.6e-14 | -1.3e-49 | 1.575e-33 |
| low vol 0.5% | 0.005 | 1.0942e-06 | 0.00500082 | 0.00500179 | 0.005 | SUCCESS | 6.9e-16 | 3.6e-14 | -9.5e-21 | 4.438e-03 |
| high vol 300% | 3 | 8.6639e+01 | 3 | 3 | 3 | SUCCESS | 7.4e-16 | 1.9e-14 | 0.0e+00 | 1.295e+01 |
| high vol 600% long-dated | 6 | 1.0000e+02 | 4.12099 | raises ValueError | inf | BOUNDARY_SOLUTION | — | — | — | 3.611e-18 |
| negative rate put | 0.15 | 6.8664e+00 | 0.15 | 0.15 | 0.15 | SUCCESS | 2.4e-15 | 1.2e-14 | 0.0e+00 | 5.463e+01 |
| near lower bound (vol 1e-4) | 0.0001 | 1.4389e+01 | 0.028094 | 0.0196309 | 0 | BOUNDARY_SOLUTION | — | — | — | 0.000e+00 |

**Reading the table.**
- **The Phase 0 bug is reproduced.** For every premium below about 1e-8, the old Newton returns
  its initial guess of 0.2. The old bisection returns about 0.3126, the first midpoint, because
  its stopping rule is an absolute price error below 1e-8. Both report these as answers.
- **The new solver recovers all of these to ≤ 3.7e-16 relative.** That includes premiums of
  1e-157 and 3e-36 (a one-minute expiry).
- **Three cases are unidentifiable by construction, and the new solver says so:**
  - **deep ITM, time value lost:** the true time value is about 1e-30, below the 1e-14 rounding of
    the 90.49 intrinsic value. The old Newton returns 0.2 (its guess) and the old bisection raises.
  - **σ = 600% over 10 years:** the price equals S = 100 to float64 precision, i.e. the upper
    bound. The old Newton returns 4.12, silently wrong.
  - **σ = 1e-4 deep ITM:** the time value is about e^{-10⁶}. The old solvers return 0.028 and
    0.0196, silently wrong.

## 3. Broad recovery grid

The grid is 792 points:
- 11 log-moneyness values in [−3, 3];
- 6 tenors, from 1 day to 10 years;
- 6 volatilities, from 1% to 300%;
- call and put;
- r = 3%, q = 0.

Most of the boundary points are ill-conditioned on purpose.

| | Count |
|---|---|
| SUCCESS | 522 |
| BOUNDARY_SOLUTION | 263 (93 of them have a true price that rounds to 0.0) |
| NOT_IDENTIFIABLE | 7 (relative σ-uncertainty 1.8e-4 to 1.7e-2, all deep ITM) |
| **False SUCCESS** (error > 2 × reported uncertainty + 4 ulp) | **0** |
| Recovery error among SUCCESS: median / p95 / p99 / max | 6.7e-16 / 9.3e-11 / 9.9e-7 / 2.5e-6 |
| Old Newton: silently wrong by > 1e-6 relative | **418** (raised 0) |
| Old bisection: silently wrong by > 1e-6 / raised | **251** / 181 |

The SUCCESS errors near 1e-6 are deep-ITM quotes whose time value is only partly resolved. Each
one is inside its own reported uncertainty, which is below the 1e-4 SUCCESS threshold.

**"Never falsely reports success" is also checked as a property** (`tests/property/test_iv_properties.py`):
- SUCCESS ⇒ |σ̂ − σ| ≤ 2 × uncertainty × σ + 4 ulp, with uncertainty ≤ 1e-4;
- checked on amopt-generated prices, 200 examples in CI;
- checked on correctly rounded mpmath prices, 150 examples;
- stress-tested with 1,000 examples × 5 seeds.

That stress run found one false success (F2 in the stability report: subnormal prices). The bug
was fixed before this report was written.

## 4. Solver comparison and default choice

The study uses 6,000 seeded cases:
- ln K/S ∈ [−3, 3], T ∈ [1e-5, 30], σ ∈ [0.3%, 630%];
- r ∈ [−2%, 10%], q ∈ [0, 6%].

The three methods share the transform, the bracket and the acceptance rules. **They returned
identical statuses on every case.**

| Regime (by \|x\|/s) | n | Brent iterations med / p95 / max | Bisection med / max | Newton med / p95 / max | Brent µs med / p95 | Newton µs med / p95 |
|---|---|---|---|---|---|---|
| near money (< 1) | 390 | 9 / 12 / 15 | 53 / 54 | 6 / 7 / 39 | 90 / 136 | 74 / 111 |
| wing (1–5) | 740 | 10 / 11 / 13 | 52 / 53 | 7 / 30 / 56 | 122 / 159 | 98 / 298 |
| deep tail (≥ 5) | 3,425 | 10 / 11 / 12 | 51 / 53 | 8 / 48 / 56 | 129 / 178 | 112 / 503 |
| huge total vol (s > 3) | 314 | 14 / 34 / 53 | 52 / 54 | 9 / 37 / 72 | 67 / 105 | 57 / 121 |
| tiny total vol (s < 1e-3) | 1,131 | 10 / 11 / 11 | 50 / 50 | 7.5 / 8 / 8 | 134 / 142 | 122 / 129 |

Recovery errors among SUCCESS were identical to the reported precision for all three methods
(max 7e-6 in the deep tail, from partly resolved deep-ITM time value).

**Default: Brent** (ADR-0008).
- It is bracketed, needs no derivative, and is guaranteed to converge.
- Its iteration count has a light tail: p95 ≤ 12 outside the huge-vol regime.
- Safeguarded Newton has the best median (6–8 iterations) but a heavy tail:
  - p95 = 30–48 in the wings and tails, where the safeguard falls back to bisection;
  - its p95 latency is 1.9–2.8× Brent's.
- Bisection is about 4× slower and has no accuracy advantage.
- Newton and bisection stay selectable via `method=` and are tested by the same property suite.
