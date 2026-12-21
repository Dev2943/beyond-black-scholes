# Five-Greeks verification report (Phase 1A)

**Conventions under test (ADR-0007):**
- Δ = ∂V/∂S and Γ = ∂²V/∂S²;
- vega = ∂V/∂σ per 1.00 of σ;
- Θ = ∂V/∂t = −∂V/∂T per year;
- ρ = ∂V/∂r per 1.00 of r.

The old `bsm-pricer` had finite-difference tests for delta, gamma and vega only, and a theta
docstring with the opposite sign (Phase 0 audit). All five are covered here.

There are four independent checks:

| # | Check | Independent of the analytic derivation? | Where |
|---|---|---|---|
| G1 | 80-digit mpmath **finite differences of the price**, h = 1e-20 | **Yes.** It uses only the price formula | `tests/reference/test_greeks_fd.py`; `scripts/phase1ab/greeks_fd_sweep.py` |
| G2 | float64 step-size sweep on amopt's own price | Yes | `greeks_fd_sweep.py` → `data/greeks_fd_sweep.csv` |
| G3 | 60-digit analytic Greeks | No (same formulas) | `accuracy_report.py`; `test_bsm_reference.py::test_greeks_vs_mpmath` |
| G4 | QuantLib Greeks | Yes (independent code) | comparison report §3 |

## G1: high-precision finite differences (all five Greeks, calls and puts)

The test covers 8 points:
- ATM 1y with q = 2%;
- ITM call 6m;
- OTM 3m;
- 1 week;
- 10y with q > r;
- σ = 200%;
- negative r and q;
- deep-OTM wing, K/S = 1.6.

Each point is run as a call and a put, giving 16 cases. Worst relative difference between amopt's
analytic Greek and the 80-digit central difference:

| delta | gamma | vega | theta | rho |
|---|---|---|---|---|
| 1.3e-15 | 1.2e-15 | 1.4e-15 | 6.0e-15 | 7.1e-16 |

The FD truncation error is O(h²) ≈ 1e-40, so these numbers are amopt's float64 rounding. A sign
error in theta or a units slip in vega or rho would show up as an error of order 1 (or 100, or
10⁴). **The conventions are verified.**

## G2: float64 step-size sweep

Relative steps run from 10⁻¹ to 10⁻¹². Central differences are used. Theta is the difference in
T with the sign flipped.

Theory: the best error of a first-derivative central difference is about ε^{2/3} ≈ 3.7e-11. For a
second difference it is about ε^{1/2} ≈ 1.5e-8.

| Greek | worst-case best error over 16 cases | typical best step | theory |
|---|---|---|---|
| delta | 2.2e-10 | 1e-6 | 3.7e-11 |
| gamma | 6.8e-8 | 1e-4 | 1.5e-8 |
| vega | 1.2e-9 | 1e-5 | 3.7e-11 |
| theta | 8.0e-10 | 1e-5 | 3.7e-11 |
| rho | 9.2e-11 | 1e-6 | 3.7e-11 |

Each curve has the expected V shape: truncation dominates for large steps and rounding for small
ones (full curves in the CSV). The worst cases are 3 to 30× above theory:
- **theta on the 10y point:** the T-derivative mixes three terms of different signs;
- **vega at σ = 200%:** the price is close to its upper bound.

This is a check on the curve shape and the minimum. It is not the acceptance criterion. G1 is the
one that pins correctness.

## G3: analytic vs 60-digit analytic, by grid

| Grid | delta max | gamma max | vega max | theta max | rho max |
|---|---|---|---|---|---|
| standard (2,000 pts, \|ln K/S\| ≤ 1) | 3.4e-13 | 6.2e-13 | 6.2e-13 | 3.2e-13 | 4.0e-13 |
| extreme (2,000 pts, \|ln K/S\| ≤ 3, T ≥ 1e-4, σ ≥ 1e-3) | 5.8e-13 | 5.7e-13 | 5.7e-13 | 5.8e-13 | 5.2e-13 |

**Is 5e-13 good or bad?** On the extreme grid each error was compared with the Greek's own
inherent float64 sensitivity: the largest change in the 60-digit Greek when all six inputs are
perturbed by ±1 ulp (6 random sign patterns).

| ratio error / inherent sensitivity | delta | gamma | vega | theta | rho |
|---|---|---|---|---|---|
| median | 0.14 | 0.12 | 0.12 | 0.12 | 0.14 |
| p99 | 0.75 | 0.80 | 0.92 | 0.78 | 0.84 |
| max | 1.08 | 1.20 | 1.25 | 3.35 | 1.95 |

So the Greek errors are at the level that rounding the inputs alone would cause. The worst theta
ratio is 3.4, meaning theta loses at most about 2 bits beyond that floor.

## Degenerate points (unit tests)

`tests/unit/test_bsm_unit.py` checks every case in mathematics.md §3.1:
- at expiry: undefined at the kink, exact elsewhere, and the one-sided theta at σ = 0;
- at zero vol: the F = K kink (searched over neighbouring ulps), and theta defined when r = q;
- vega's one-sided derivative at σ = 0, which matches σ = 1e-8 to 1e-7 relative;
- the zero-spot limits;
- underflowed Greeks flagged `UNDERFLOW` rather than reported as zero.
