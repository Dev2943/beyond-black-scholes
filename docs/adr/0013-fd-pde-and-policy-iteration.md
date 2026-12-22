# ADR-0013: Finite-difference BSM PDE with policy iteration (Phase 1D-B)

Status: accepted (Phase 1D), pending user approval
Date: 2026-12-21

## Context

The American put benchmark needs a second independent amopt method (B-10). Blocker B-3 was
PSOR's convergence theory for a non-symmetric operator. Blocker B-4 was the Rannacher step
count.

## Decision

1. **New subsystem module** `amopt.pricing.fd` (inside `pricing`; the layering rules are
   unchanged). It uses numpy and scipy only: LAPACK `dgtsv` for the tridiagonal solves. There are
   no new dependencies.
2. **Log-spot uniform grid, θ-scheme, Rannacher.** The default is CN with four BE half-steps
   (Giles & Carter 2006). The specification is in docs/phase1d/pde-math.md.
3. **LCP by policy iteration** (Reisinger & Witte 2012), not PSOR. Policy iteration's
   convergence theorem needs only an M-matrix, which is **checked numerically**: a strictly
   diagonally dominant Z-matrix with positive diagonal. If the check fails, an American price
   returns `INVALID_GRID`. PSOR is not implemented (B-3 is closed by this choice).
4. **Floating-point tie rule.** A comparison within the residual's rounding bound counts as a tie
   and goes to continuation, plus a stationary-iterate stop. This is required: the exact rule
   cycled on fine grids.
5. **Convection.** `auto` uses central differences when the Péclet condition holds and first-order
   upwind otherwise, so that A stays a Z-matrix.
6. **New statuses.** `INVALID_GRID` (unusable grid or operator) and `NOT_CONVERGED` (iteration
   cap reached).
7. **Theta is the instantaneous dV/dt**, by calendar repricing on a frozen grid. QuantLib's
   0.99-day forward difference is a different quantity (docs/phase1d/theta-discrepancy.md).
8. **Discrete cash dividends** follow ADR-0014. Only this engine supports them.

## Consequences

- European: second order in space and time (CN R4), for V, Δ, Γ, Θ.
- American: second order in space; about first order in time (1.0–1.3 measured for CN), so the
  extrapolations must use observed orders.
- The engine is the Phase 1D reference for American theta and for cash dividends.
