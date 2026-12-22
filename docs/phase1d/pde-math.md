# Finite-difference BSM PDE: specification (math register R5–R8)

Code: `src/amopt/pricing/fd/bsm_pde.py`. Sources are in literature.md: L-PI-1 for policy
iteration, L-RN-1 for Rannacher. The model with dividends is in ADR-0014.

## 1. Equation and grid

The equation is in reversed time τ = T − t and log spot x = ln S, with constant r, q, σ:

    V_τ = ½σ² V_xx + μ V_x − r V,   μ = r − q − ½σ²,   V(x, 0) = g(eˣ)

- **Uniform x-grid** with the spot on a node, j = 0 ↔ x₀ = ln S.
- **Domain:** [min(ln S, ln K) − L, max(ln S, ln K) + L], with L = domain_sd · σ√T + |μ|T
  (default domain_sd = 8). With cash dividends the lower end also covers ln(S − ΣD) − L.
- **Strike on a node** when |ln(S/K)| ≥ h/2: h = |ln(S/K)|/m, with m = round(|ln S/K| / h_target).
  Otherwise the strike cell's payoff is its exact cell average,
  (1/h) ∫ (eˣ − K)⁺ dx over that cell (or the put analogue). Second-order convergence is
  measured in this case (test_off_node_strike_uses_cell_average). It is a choice, not a cited
  method.
- **Limits:** at most 2·10⁶ nodes and |x| ≤ 700 at both ends; otherwise `INVALID_GRID`.

## 2. Space discretisation

With α = ½σ²/h² and β = μ/(2h), the operator is

    (L_h V)_j = l V_{j−1} + c V_j + u V_{j+1}

- **central:** l = α − β, c = −2α − r, u = α + β (second order);
- **upwind** (first order in the convection term): for μ ≥ 0, l = α, c = −2α − μ/h − r,
  u = α + μ/h, and the mirror image for μ < 0;
- **auto** (default): central iff α ≥ |β|, which is the Péclet condition σ² ≥ |μ| h. Under it
  both off-diagonals of L_h are ≥ 0. Upwind otherwise.

## 3. Time discretisation

θ-scheme: (I − θkL_h) V^{m+1} = (I + (1 − θ)kL_h) V^m, plus the Dirichlet boundary terms.

- **BE:** θ = 1.
- **CN:** θ = ½, with Rannacher start-up: the first R = half/2 CN steps are replaced by 2R BE
  half-steps (half ∈ {0, 2, 4}, default 4).
  - Giles & Carter (L-RN-1) show that R = 2 (four half-steps) is the minimum for second-order V,
    Δ, Γ with kinked European data.
  - R = 1 is compared here empirically.
  - With cash dividends the start-up restarts after every ex-date.
- **Tridiagonal solves:** LAPACK `dgtsv` (scipy).

## 4. Boundary conditions

The Dirichlet values at both ends are, for every time level:
- the BSM European value (escrow-adjusted when cash dividends remain, ADR-0014 item 7);
- for American contracts, max(·, intrinsic).

The domain study shows a change of ≤ 3e-14 (American put) and none at all (European ATM put)
from domain_sd = 3 to 10 (convergence report §2).

## 5. American options: the LCP and policy iteration

At every (sub)step:

    A x ≥ b,  x ≥ c,  (A x − b)ᵢ (x − c)ᵢ = 0
    A = I − θkL_h (interior),  b = explicit part + boundary terms,  c = g(S_j)

**Convergence assumption, checked rather than assumed.** Reisinger & Witte's Theorem 2.2
(monotone iterates, finite termination) and Corollary 2.3 (at most N + 1 iterations with the tie
rule) assume A is an M-matrix. amopt checks a sufficient condition for every distinct (k, θ):
- A is a Z-matrix: off-diagonals −θk l ≤ 0 and −θk u ≤ 0, which holds under central differences
  with Péclet, and always under upwind;
- a_ii > 0;
- strict diagonal dominance: a_ii − |a_i,i−1| − |a_i,i+1| > 0.

For central or upwind differences the dominance margin is exactly **1 + θ k r**. With r ≥ 0 it
always holds. With r < 0 it needs θ k |r| < 1, a real restriction for large negative rates on
coarse time grids.

If the check fails, the price is **`INVALID_GRID`** with the reason, and nothing is patched.
Since the audit patch this holds for **European as well as American** contracts: for European
pricing the M-matrix property is what makes the implicit solve positivity-preserving. The CN
explicit part is monotone iff 1 + (1 − θ)k c ≥ 0; this is reported (`cn_explicit_monotone`),
not enforced. An output guard turns any non-finite or materially negative price
(< −1024 ε max(S, K)) into `NUMERICAL_FAILURE`, unclipped. Each policy matrix replaces some rows of A by identity rows, which keeps it a strictly
diagonally dominant Z-matrix, so every policy system is a nonsingular M-matrix, as the theorem's
proof needs.

**Algorithm** (RW Algorithm 2.1):
1. Start from the warm start x⁰ = max(V_prev, c).
2. Set φᵢ = continuation iff (Ax − b)ᵢ ≤ (x − c)ᵢ, so a tie goes to continuation (RW (2.4)).
3. Solve the system with exercise rows xᵢ = cᵢ.
4. Stop when the policy of the new iterate equals the policy that produced it. Then x solves
   the LCP exactly, up to the linear solve.

**Floating-point tie rule (Phase 1D finding).** The theorem holds in exact arithmetic. On an
8,229-node grid the exact comparison cycled forever at a node far out of the money: c = 0 and
x ≈ 0, so both sides of the comparison were rounding noise, and the step hit its N + 2 cap.
- Comparisons within the rounding bound of the residual, 16 ε (|A||x| + |b|)ᵢ, now count as ties,
  and so as continuation.
- A second stopping rule, "iterate stationary to rounding", is counted in the diagnostics
  (`pi_stationary_stops`).
- After the fix: the maximum is 38 solves per step on 16,000+ nodes, the mean 1.0–2.1, and the
  complementarity residual ≤ 2e-16 relative.

**Acceptance test** (audit patch). Whichever stopping rule fired, the final iterate must
satisfy, with tol_i = 64 ε ((|A||x|)_i + |b_i| + |c_i|):
- primal feasibility x − c ≥ −tol;
- dual feasibility A x − b ≥ −tol;
- complementarity |min(A x − b, x − c)| ≤ tol.

Otherwise the step is `NOT_CONVERGED`. 64 ε is the rounding bound of a backward-stable
tridiagonal solve's residual. It is looser than the 16 ε policy tie, so an unchanged policy
always passes and a stationary stop must earn it. Reported as `lcp_primal_violation_max`,
`lcp_dual_violation_max`, `lcp_scaled_residual_max` (units of tol) and
`lcp_acceptance_failures`.

**Input validation** (audit patch), before any arithmetic or allocation:
- domain width > 0;
- log step positive, finite and ≥ 8 ε max(1, |x|);
- node count ≤ 2·10⁶;
- nodes × levels ≤ 2·10¹⁰;
- operator coefficients finite (α formed as ½(σ/h)²);
- time steps positive and finite.

Failures are `INVALID_GRID`.

**Diagnostics:**
- `pi_iterations_mean`, `pi_iterations_max`;
- `complementarity_residual_max` = max over steps of ‖min(Ax − b, x − c)‖∞ / max(1, ‖b‖∞);
- `m_matrix`, `m_matrix_margin`;
- `cn_explicit_diag_min` (when negative, CN's explicit part is not monotone);
- `pi_stationary_stops`.

PSOR is not implemented. Its convergence conditions for this non-symmetric operator were not
established (blocker B-3 is resolved through policy iteration instead).

## 6. Exercise boundary

At every step the strictly exercised set is the exercise rows with c > 0 and |Ax − b| > tol. It
is split into contiguous runs, as in the tree:
- lower tail, upper tail, bounded interval (double continuation region), all nodes, or multiple
  segments;
- reported as an `ExerciseBoundary`, with times t = T − τ.

Nodal resolution only: there is no sub-grid interpolation of the boundary.

## 7. Greeks

- **At the spot node:** Δ = V_x/S and Γ = (V_xx − V_x)/S², with central differences, second
  order.
- **Θ:** calendar-time repricing on the *frozen* x-grid with frozen steps per segment. The
  valuation date moves while the calendar expiry and ex-dates stay fixed (τ_d unchanged). It is
  central, or one-sided backward when the forward bump crosses an ex-date (audit patch). The
  fixed-ex-date expiry derivative is the separate diagnostic `expiry_sensitivity_dV_dT`. `theta_operator` = −(L_h V)_spot (0 at an exercised spot) and
  `theta_last_step` are also reported.
- **Vega and rho:** central bump repricing on the frozen grid.

## 8. Measured orders (convergence report §2–3)

| case | quantity | BE (time) | CN R0 | CN R2 | CN R4 | space (CN R4) |
|---|---|---|---|---|---|---|
| European ATM put | V | 1.00 | erratic, then 2 | 2.0 | 2.0 | 2.00 |
| | Δ | 1.00 | erratic | 2.0 | 2.0 | 2.00 |
| | Γ | 1.00 | erratic (error 2.5 at M = 25) | erratic | 2.0 | 2.00 |
| | Θ | 1.00 | erratic | 2.0 | 2.0 | — |
| American put | V | 0.95–0.97 | erratic, then ~1.1 | 0.85–1.23 | 1.0–1.27 | 1.94–2.22 |
| | Δ, Γ | 0.96–0.97 | oscillatory for M ≤ 400 at h = 8.2e-4 | same | same; smooth for M ≥ 800 | — |

The European results reproduce Giles & Carter's analysis. American results are **observed only**:
- the time order is about 1–1.3 for CN with any start-up;
- the Greeks are oscillatory when k/h² is large;
- BE is smooth but first order.
