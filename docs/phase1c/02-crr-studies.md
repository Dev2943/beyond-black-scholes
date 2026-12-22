# Phase 1C: CRR convergence, extrapolation, boundary, Greeks and performance

**Source:** `scripts/phase1c/crr_studies.py`. Raw data is in `data/crr_studies.json` (runtime
87 s). Every number below is copied from that file.

**References:**
- European cases: the Phase 1A closed form, accurate to ≤ 2.3ε·cond.
- American cases: QuantLib's FD engine (an independent method) extrapolated as
  2V(8000²) − V(4000²). Its own uncertainty is |that − (2V(4000²) − V(2000²))|, at most 7.7e-6.

## 1. Convergence: raw errors, odd and even step counts

### European raw errors (CRR minus BSM), by parity

| Case | Parity | n = 25 … 6400 (error × n) | Observed rate | Sign changes |
|---|---|---|---|---|
| ATM call q=2% | even | 1.85, -1.94, -1.94, -1.94, -1.94, -1.94, -1.94, -1.94, -1.94 | 1.00 | 1 |
| ATM call q=2% | odd | -1.93, 1.85, 1.85, 1.85, 1.85, 1.85, 1.85, 1.85, 1.85 | 1.00 | 1 |
| OTM put K=90 | even | -1.32, -0.48, -1.22, 0.30, -1.02, 1.13, -0.66, -0.15, -0.02 | 1.47 | 4 |
| OTM put K=90 | odd | 1.20, 1.06, 1.19, 0.69, 1.17, -0.78, 1.12, 0.98, 0.92 | 1.03 | 2 |
| ITM call K=80, 2y | even | 0.56, -0.19, 2.28, 1.58, 1.25, 2.50, 2.59, -0.58, -2.21 | 0.77 | 3 |
| ITM call K=80, 2y | odd | 1.90, 2.19, -0.36, 0.87, 1.05, -1.80, -2.55, 2.26, 2.57 | 0.86 | 4 |

### American raw errors against the QuantLib FD Richardson reference

| Case | Reference (± its own spread) | Parity | Errors at n = 25 … 6400 (±1) | Rate fitted on n ≥ 200 |
|---|---|---|---|---|
| benchmark put S36 K40 | 4.48667442 (± 4.8e-07) | even | -2.1e-03, -2.2e-03, 1.4e-03, 4.3e-04, 2.7e-04, 2.6e-04, 1.2e-04, -3.9e-05, -2.0e-05 | 0.90 |
| benchmark put S36 K40 | 4.48667442 (± 4.8e-07) | odd | 9.3e-03, 4.8e-03, -5.6e-05, 6.2e-04, -1.7e-05, -2.8e-04, -1.2e-04, 6.2e-05, 3.1e-05 | 0.49 |
| benchmark put S36 K40 | | odd/even average | 3.6e-03, 1.3e-03, 6.6e-04, 5.2e-04, 1.2e-04, -6.6e-06, 1.1e-07, 1.2e-05, 5.7e-06 | — |
| call q=3% | 10.55075307 (± 4.6e-06) | even | 9.4e-02, -4.8e-02, -2.4e-02, -1.2e-02, -6.0e-03, -3.0e-03, -1.5e-03, -7.5e-04, -3.7e-04 | 1.00 |
| call q=3% | 10.55075307 (± 4.6e-06) | odd | -9.2e-02, 4.6e-02, 2.3e-02, 1.2e-02, 5.8e-03, 2.9e-03, 1.5e-03, 7.3e-04, 3.7e-04 | 1.00 |
| call q=3% | | odd/even average | 8.9e-04, -1.0e-03, -4.4e-04, -2.0e-04, -9.2e-05, -4.4e-05, -2.1e-05, -9.6e-06, -4.0e-06 | — |
| call q=6% 3y OTM | 13.77290915 (± 7.7e-06) | even | 4.6e-02, -5.3e-02, 4.1e-02, -3.8e-03, -8.6e-03, 2.5e-03, -2.0e-03, 1.3e-03, -4.3e-04 | 0.69 |
| call q=6% 3y OTM | 13.77290915 (± 7.7e-06) | odd | 9.3e-02, 8.1e-02, -3.5e-02, 1.9e-02, 1.0e-02, 3.0e-03, 2.6e-03, -1.0e-03, 6.6e-04 | 0.98 |
| call q=6% 3y OTM | | odd/even average | 7.0e-02, 1.4e-02, 3.1e-03, 7.6e-03, 9.0e-04, 2.7e-03, 3.1e-04, 1.3e-04, 1.1e-04 | — |

**What the numbers say:**
- **ATM European:** textbook first order inside each parity. Error × n settles at −1.944 for even
  n and +1.846 for odd n, with opposite signs.
- **Away from the money, strike alignment dominates** (§2). Fitted "rates" run from 0.77 to 1.48,
  and error × n changes sign up to 4 times. A single fitted order would mislead, so none was
  forced into a band. This follows the audit, which corrected the Phase 1C spec's [0.8, 1.2]
  criterion.
- **American cases:** per-parity rates are 0.49–1.00. The **odd/even average** cancels most of
  the oscillation. For the benchmark put its error is 1.1e-7 to 1.2e-5 for n ≥ 1600, against
  2e-5 to 1.2e-4 for either parity alone.

## 2. Strike alignment

For the OTM put (K = 90) and every n from 400 to 800, I recorded where K falls between terminal
nodes (the fractional node index) against error × n.

| Measure | Value |
|---|---|
| corr(\|frac − ½\|, error × n) | **−0.97** |
| mean error × n, strike within 0.05 of a node | −1.17 |
| mean error × n, strike half-way between nodes | +1.18 |
| range of error × n | [−1.42, +1.19] |

The sign and size of the O(1/n) term are set almost entirely by strike placement. This is the
known reason CRR errors look erratic.

## 3. Richardson extrapolation: measured, not assumed

R = 2V(2n) − V(n). Across 36 cases (6 options × n ∈ {100, 101, 400, 401, 1600, 1601}), R beat
V(2n) **11 times and lost 25 times**.

- It works when n and 2n share an error constant: even n at the money. Examples: ATM call, n =
  1600, 6.1e-4 → 4.8e-8; call q = 3%, n = 400, 3.0e-3 → 6.1e-7.
- For odd n, 2n is even, so the two error constants differ in sign and R roughly doubles the
  error.
- Off the money, alignment noise makes it unreliable in both parities.

`CRRConfig(richardson=True)` therefore stays **off by default**. Its result is reported in
diagnostics only, never substituted for the price.

## 4. Zero-volatility limit and deterministic stopping

Z1: S = 120, K = 100, T = 10, r = 5%, q = 4%. The continuous-time optimum is 20.38431744 at
τ* = 4.082199.

| σ | n_min | CRR n = 10 | CRR n = 2000 |
|---|---|---|---|
| 0.2 | 1 | 33.5011 | 33.4803 |
| 0.05 | 1 | 21.4653 | 21.5341 |
| 0.02 | 3 | 20.5841 | 20.6640 |
| 0.01 | 11 | INVALID_LATTICE | 20.4668 |
| 0.005 | 41 | INVALID_LATTICE | 20.4048 |
| 0.002 | 251 | INVALID_LATTICE | 20.3872 |
| 0.001 | 1001 | INVALID_LATTICE | 20.3847 |
| σ = 0 (deterministic, lattice dates) | — | 20.38417937 (τ = 4.0) | 20.38431734 (τ = 4.08) |

The CRR values decrease toward the **discrete-date** deterministic value as σ → 0, but only
while the lattice stays admissible. A fixed small n cannot be used to test the limit when the
carry is nonzero, as the audit warned. The discrete-date value sits below the continuous one by:
- 1.4e-4 at n = 10;
- 1.0e-7 at n = 2000.

## 5. Early-exercise boundary

Critical spot at fixed fractions of T, by parity (even, odd):

| Option | n | t = 0.25T | 0.5T | 0.75T | 0.95T | 0.999T | Expiry limit |
|---|---|---|---|---|---|---|---|
| put S36 K40 r6% | 500 | 32.92 / 33.22 | 34.12 / 33.82 | 34.73 / 35.05 | 36.65 / 36.98 | 38.67 / 39.02 | 40 |
| put S36 K40 r6% | 1000 | 33.37 / 33.16 | 33.79 / 34.01 | 35.10 / 34.88 | 36.92 / 36.69 | 39.33 / 39.58 | 40 |
| put S36 K40 r6% | 2000 | 33.22 / 33.36 | 33.82 / 33.97 | 35.05 / 34.89 | 36.98 / 36.81 | 39.37 / 39.19 | 40 |
| put S36 K40 r6% | 4000 | 33.37 / 33.26 | 34.01 / 33.90 | 34.88 / 34.99 | 36.92 / 37.04 | 39.33 / 39.21 | 40 |
| call q=6% r=4% | 500 | 149.55 / 151.57 | 141.74 / 143.65 | 134.33 / 132.54 | 117.47 / 115.90 | 102.72 / 101.35 | 100 |
| call q=6% r=4% | 1000 | 148.95 / 150.37 | 143.40 / 142.05 | 132.92 / 131.67 | 116.39 / 117.50 | 101.92 / 100.95 | 100 |
| call q=6% r=4% | 2000 | 149.55 / 150.56 | 141.74 / 142.69 | 132.54 / 133.44 | 117.47 / 116.68 | 101.35 / 102.03 | 100 |
| call q=6% r=4% | 4000 | 148.95 / 149.66 | 142.05 / 142.73 | 132.92 / 132.29 | 116.39 / 116.94 | 101.92 / 102.40 | 100 |

**Observations:**
- **No disconnected exercise regions** at any of these dates (`disconnected_dates = 0`), and
  **no ties**: for these r ≠ 0 cases every exercised node beats continuation by more than
  64ε·|value|.
- **Ties do occur when they should.** With r = q = 0, a deep-ITM put's continuation equals its
  payoff exactly: 30,650 tie nodes, 0 strict exercises, premium 4e-14. They are reported as ties,
  not as early exercise (unit test).
- **The boundary is resolved only to the node spacing** (about S·σ√Δt, 0.11 at n = 4000 for the
  put), so it does not converge monotonically in n. It tends to the theoretical expiry limits: K
  for the put with q = 0, and K·max(1, r/q) = K for this call.
- **There is no exercised node at t = 0.** The root is above the put boundary (below it for the
  call), so `critical_spot` is NaN there by design.

## 6. Greeks

Lattice Greeks against references, as relative differences.

**European (vs the analytic Greeks):** the errors shrink roughly as 1/n.

| Case | n | Δ | Γ | vega | Θ | ρ |
|---|---|---|---|---|---|---|
| ATM call q=2% | 500 | -4.0e-05 | 1.7e-03 | -5.0e-04 | -1.3e-03 | -1.7e-05 |
| ATM call q=2% | 2000 | -1.0e-05 | 4.1e-04 | -1.3e-04 | -3.2e-04 | -4.2e-06 |
| ATM call q=2% | 8000 | -2.5e-06 | 1.0e-04 | -3.1e-05 | -8.0e-05 | -1.0e-06 |
| OTM put K=90 | 500 | -1.2e-04 | 6.4e-04 | 9.1e-03 | -7.4e-04 | -1.8e-04 |
| OTM put K=90 | 2000 | -2.9e-05 | 1.7e-04 | -4.5e-03 | -1.9e-04 | -4.4e-05 |
| OTM put K=90 | 8000 | -8.1e-06 | 4.0e-05 | 2.1e-03 | -4.6e-05 | -1.2e-05 |
| ITM call K=80, 2y | 500 | 7.2e-05 | 1.0e-03 | 1.8e-02 | -9.4e-04 | 7.5e-05 |
| ITM call K=80, 2y | 2000 | 6.0e-06 | 2.1e-04 | 6.2e-03 | -1.9e-04 | -1.7e-05 |
| ITM call K=80, 2y | 8000 | -1.2e-06 | 4.4e-05 | 2.8e-04 | -3.7e-05 | -1.2e-05 |

vega converges slowest away from the money (up to 1.8e-2 at n = 500). The bump-and-reprice
difference picks up the strike-alignment oscillation of §2.

**American (vs QuantLib FD 4000², with vega and ρ by bumping the FD price):**

| Case | n | Δ | Γ | Θ | vega | ρ |
|---|---|---|---|---|---|---|
| benchmark put S36 K40 | 2000 | -5.2e-05 | 1.1e-04 | 7.5e-04 | 3.2e-03 | -5.3e-05 |
| benchmark put S36 K40 | 8000 | -1.8e-05 | 1.8e-05 | 9.0e-04 | 4.0e-04 | 1.5e-04 |
| call q=3% | 2000 | -3.5e-06 | 4.0e-04 | 3.3e-04 | -1.3e-04 | 1.2e-05 |
| call q=3% | 8000 | -1.1e-06 | 1.0e-04 | 6.2e-04 | -3.1e-05 | -3.0e-07 |
| call q=6% 3y OTM | 2000 | 1.0e-04 | 1.2e-04 | 1.4e-04 | 2.2e-03 | -5.4e-05 |
| call q=6% 3y OTM | 8000 | 4.2e-05 | 3.0e-05 | 3.3e-04 | -2.4e-04 | -4.1e-05 |

Neither reference is exact. FD's Θ comes from its own time grid. The ~1e-3 Θ differences that
do **not** shrink from n = 2000 to 8000 therefore set the precision of *both* estimates for
American theta. Neither is claimed beyond about 1e-3 relative.

## 7. Performance and memory (American put, exact p)

Environment:
- Intel Xeon @ 2.1 GHz, 2 vCPU, `OPENBLAS_NUM_THREADS=1`;
- Python 3.12.3, NumPy 2.5.5, SciPy 1.18.1, QuantLib 1.40.

Method: median of 5 runs (n ≤ 2000) or 3 runs, after one warm-up; tracemalloc peak for one run.

| n | Price (s) | + European twin | + boundary | + Greeks (5 lattices) | Peak memory with boundary |
|---|---|---|---|---|---|
| 100 | 0.0013 | 0.0015 | 0.0025 | 0.0062 | 20 KiB |
| 500 | 0.0060 | 0.0075 | 0.0129 | 0.0304 | 49 KiB |
| 1000 | 0.0134 | 0.0165 | 0.0289 | 0.0671 | 95 KiB |
| 2000 | 0.0307 | 0.0388 | 0.0683 | 0.1572 | 187 KiB |
| 4000 | 0.0862 | 0.1142 | 0.1731 | 0.4241 | 371 KiB |
| 8000 | 0.2540 | 0.3159 | 0.5209 | 1.2774 | 738 KiB |
| 16000 | 0.8352 | 1.0593 | 1.6836 | 4.1346 | 1472 KiB |

**Fitted exponents for n ≥ 1000:** time ∝ n^1.50 and memory ∝ n^0.99.
- **Memory is O(n), as designed:** one value vector plus four per-date boundary arrays.
- **Time** is asymptotically O(n²). It fits n^1.5 over this range because the fixed per-step
  NumPy overhead (~10 µs for each of n steps) is still a large part of the cost at
  n ≤ 16,000. Expect the exponent to approach 2 as n grows.

No Numba or C++. The benchmark put at n = 10,001 prices in about 0.4 s, which is not a
bottleneck for any Phase 1C use.
