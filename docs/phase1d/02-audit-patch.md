# Phase 1D audit patch (review of PR #3 at 132106c)

Every finding was reproduced on 132106c before the fix. Regression tests are in
`tests/unit/test_fd_audit_patch.py` (47 tests) and `tests/benchmark/test_register_evaluation.py`.

## 1. Calendar-time theta with cash dividends

**Reproduction:** European call, S = K = 100, T = 1, r = 5%, σ = 20%, D = 8 at t = 0.5.
- Old reported theta: −5.43174.
- Old method: the bump moved T but kept the ex-date fixed relative to valuation. That is an
  **expiry sensitivity** (dV/dT = +5.43168 by quadrature), not theta.

**Independent reference.** `tests/unit/_model_a.py` prices European options under model A by
nested fixed-node quadrature over the shock to each ex-date, with BSM after the last one.
- Gauss-Hermite with 160 nodes.
- Composite Gauss-Legendre with a breakpoint at the kink when the last ex-date is within
  0.1 y of expiry.
- Validated against adaptive quadrature to ≤ 4e-15.
- Calendar theta (valuation shifted with expiry and ex-dates fixed): **−6.21712**, which
  confirms the audit.

**Fix (`FDEngine._greeks`, `_shifted`).**
- V(t + s) prices maturity T − s with ex-dates t_i − s, so each τ_i = T − t_i is unchanged.
- **Central difference** when no bump crosses an event.
- The backward bump never crosses one. If the forward bump crosses an ex-date (t_i ≤ h), the
  second-order **one-sided backward** formula (3V(t) − 4V(t−h) + V(t−2h))/(2h) is used. At fixed
  S, V jumps at an ex-date, so the two-sided derivative is undefined there.
- A bump crossing expiry is reported `unavailable` (impossible with h < T/2).
- `greek_availability["theta"]` names the formula used.
- The old quantity is kept as the diagnostic `expiry_sensitivity_dV_dT`.
- Bumped repricings now freeze the steps per segment (`Solution.counts`). Re-rounding them
  would inject a discretisation jump of about 1e-6/h into every bumped Greek.

**Two further defects found while validating near-ex-date cases**, both fixed with the
measurements below:

| Change | Before | After |
|---|---|---|
| Jump interpolation: linear → cubic spline (not-a-knot) in ln S | Theta within a few steps of an ex-date was erratic in N: t_d = 1.5e-4 gave −6.4885, −6.4888, −6.5078 at N = 1000, 2000, 4000 vs −6.49366. Linear interpolation of smooth data has wrong second differences wherever the interpolation offset wraps, and L_h V feeds theta | Price errors follow the no-dividend scheme's clean O(h²) pattern (−2.4e-4, −6.0e-5, −1.5e-5); theta converges |
| At least 8 steps per segment when there are ex-dates | With an ex-date within one step of valuation, the error was stuck at ~1.3e-4 (one-step segment) | All near-ex-date cases converge (≤ 3.4e-5 at N = 2000) |

**Measured theta errors** (N = M = 2000, against the quadrature): ≤ 3.5e-5 for all 8 cases.
- The cases cover calls and puts; one and two dividends; r = 5%, 3% and −1%; ex-dates at
  5e-5 (one-sided), 1.5e-4, 0.3/0.8, 0.5 and 0.999.
- The order is second (1.0e-4 → 2.5e-5).

**American calendar theta** agrees with the independent operator theta −(L_h V)_spot to
≤ 3.3e-5 in all 8 cases. Without dividends theta is unchanged (benchmark put −0.47361).

## 2. Negative European PDE prices

**Reproduction:** European put, S = 85, K = 100, r = 20%, σ = 0.001, 100×100, central
convection. The result was −0.02847686 with status OK. The Péclet condition fails, so A has a
positive off-diagonal, but the M-matrix check was enforced for American contracts only.

**Fix.**
- The sufficient M-matrix check (Z-pattern, positive diagonal, strict dominance, margin 1 + θkr)
  now applies to **every** contract. For European pricing it is what makes the implicit solve
  positivity-preserving. The case now returns `INVALID_GRID` ("Péclet condition fails"). With
  `auto` it switches to upwind and returns a non-negative price.
- The CN explicit part I + (1 − θ)kL_h is a non-negative matrix iff its diagonal is ≥ 0 (its
  off-diagonals are, under the Z-pattern). This is reported as `cn_explicit_monotone`, with
  `cn_explicit_diag_min`. Plain CN at the usual k/h² violates it, so it is a diagnostic, not a
  failure.
- **Output guard.** A non-finite price, or one below −1024 ε max(S, K), returns
  `NUMERICAL_FAILURE` with the unclipped value and the reason (including "CN explicit part not
  monotone" when relevant). The diagnostics also report `min_grid_value` and
  `negative_grid_nodes`. Nothing is clipped.

## 3. Degenerate numerical inputs

| Input | Before | After |
|---|---|---|
| ATM call, σ = 1e-200 | ZeroDivisionError (σ² and h² both underflow: 0/0 in α) | `INVALID_GRID`: "domain collapses in float64 (σ√T = 1e-200 is too small for a grid)" |
| log_step = 1e-320 | OverflowError (floor of ±inf node index) | `INVALID_GRID`: "log step 1e-320 below the float64 resolution 1.11e-14 of the grid" |
| log_step = 1e-9 | about 1e9 nodes allocated | `INVALID_GRID` before allocation |
| log_step = 1e300 | — | `INVALID_GRID` (grid outside float64 range) |

Validated **before any arithmetic or allocation**:
- domain width > 0;
- log step positive, finite and ≥ 8 ε max(1, |x|) (nodes distinguishable);
- node count ≤ 2·10⁶;
- strike-alignment cell count;
- time step positive and finite;
- nodes × levels ≤ 2·10¹⁰ (CPU budget);
- operator coefficients finite (α = ½(σ/h)², the ratio formed first);
- dividend levels inside (0, T);
- frozen schedule consistent with the dividends;
- bumped σ and T positive and finite.

LAPACK failures (`LinAlgError`) return `NUMERICAL_FAILURE`.

## 4. Policy-iteration termination

**The stopping rules** are unchanged: an unchanged policy, or an iterate stationary to rounding.
Neither is sufficient on its own any more.

**Independent acceptance test** on the final iterate, componentwise and scaling-aware, with
tol_i = 64 ε ((|A||x|)_i + |b_i| + |c_i|):
- primal feasibility: x − c ≥ −tol;
- dual feasibility: A x − b ≥ −tol;
- complementarity: |min(A x − b, x − c)| ≤ tol.

**Why 64 ε.** It is the rounding bound of the residual of a backward-stable tridiagonal solve
of a diagonally dominant system. It is looser than the 16 ε policy tie, so an unchanged policy
always passes, while a stationary stop has to earn it.

**On failure** the step is not accepted: `NOT_CONVERGED`, with
`lcp_acceptance_failures` > 0. The diagnostics report `lcp_primal_violation_max`,
`lcp_dual_violation_max` and `lcp_scaled_residual_max` (each in units of tol; ≤ 1 means
accepted).

**Regression cases:**
- poor conditioning (σ = 3 on 3,000 cells);
- low volatility (σ = 2%, upwind);
- negative rates with a double continuation region;
- fine grid (8,229 nodes);
- deep ITM, short maturity.

All are accepted with every measure ≤ 1. A corrupted linear solve (relative error 1e-6) is
correctly rejected as `NOT_CONVERGED`.

## Step 2: sources

See literature.md (updated).
- **Barone-Adesi & Whaley (1987):** the full text could not be fetched in this session. The
  provided URL is refused by the session's fetch policy, and searches find only citations and
  secondary restatements. **BAW is not implemented** (blocker B-11 remains).
- **Longstaff & Schwartz (2001):** the full text could not be fetched. The reviewer's
  transcription of Table 1 (S = 36, σ = 0.20, T = 1: FD 4.478, LSM 4.472, s.e. 0.010,
  50 exercise dates per year) is registered as a **separate discrete-exercise benchmark**
  (`bermudan-put-S36-K40-T1-r6-s20-50ex`, 4.478 ± 5e-4).
  - It is reproduced by two amopt lattices with exercise restricted to the 50 dates: CRR
    4.477813 and LR 4.477811.
  - Its source is flagged as a transcription not yet checked against the paper.
  - The continuous-exercise benchmark (4.486674) is unchanged.
- **Forsyth & Vetzal (2002):** obtained (Waterloo preprint, revised 18 May 2001). Recorded:
  - the timestep selector (Section 10, eq. 10.1; the extraction is partly scrambled, and its
    structure is noted as a reconstruction);
  - the observed orders (Tables 8.1, 11.1);
  - the O((Δτ)^{3/2}) explanation (Section 9);
  - the M-matrix and timestep conditions (Theorem 6.1, (4.15), (4.16)).

  This is used only in Phase 2C, after approval.
- **Leisen-Reimer 1996 journal version:** still **not obtained**. Its check remains pending
  (L-LR-2).

## Second review (a152fc9): remaining fixes

**1. Strike-alignment overflow.** Reproduced: S = 101, K = 100, log_step = 1e-320 raised
`OverflowError` in `round(dist / h)` before the spacing check ran. The resolution check now
runs on the target step and the cell ratio is checked for finiteness before rounding, so the
case returns `INVALID_GRID`. A log step of 1e-12 (1e10 alignment cells) is also rejected.

**2. Negative values: rounding artifacts vs material instability.**
- **Rounding bound** for grid values, prices and premiums: 1024 ε max(S, K). Grid values are
  O(max(S, K)) and come out of O(M) solves with O(ε) relative error each.
- **Prices:**
  - x ≥ 0: OK.
  - −bound ≤ x < 0: new status **`ROUNDING_NEGATIVE`**. This is not a valid price; the
    unclipped value is reported, and the true value is ≥ 0 and below resolution.
  - x < −bound: `NUMERICAL_FAILURE`.
- **Early-exercise premium** (American − European on the same grid, ≥ 0 by the M-matrix
  comparison principle): classified in `early_exercise_premium_class`. A rounding-level
  negative premium (e.g. −8.45e-19) is recorded as `negative_rounding`. A material negative
  premium makes the whole result `NUMERICAL_FAILURE`.
- **Grid nodes:** `negative_grid_nodes_rounding` and `negative_grid_nodes` (material) are
  counted separately, with `min_grid_value`.
- **Dividend-jump interpolation:** `dividend_jump_min_value` and
  `dividend_jump_negative_nodes_{rounding,material}`, plus a `warnings` entry when material.
- **Measured** in a 576-case sweep (S 30–150, D 2–60, ex-dates 0.05–0.95, σ 0.1/0.4,
  N 150/600, calls and puts, European and American):
  - no final price or premium was negative;
  - 2 final grids had rounding-level negatives (−1.6e-51, −1.7e-59);
  - in 128 cases the cubic spline undershot to as low as **−5.1e-5** right after the jump, in
    deep-OTM regions where V ≈ 0. That is **material interpolation instability**, not
    rounding: the spline overshoots near a corner of the post-jump data. It is recorded, not
    clipped. Which interpolation to use is decided in Phase 2 by measurement (cubic vs
    shape-preserving vs linear).
