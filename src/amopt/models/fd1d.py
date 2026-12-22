"""One-dimensional finite differences for local volatility and Merton jumps (Phase 6).

Solves, in x = ln S and time to expiry tau, the pricing PIDE under Q

    V_tau = 1/2 s(x,t)^2 V_xx + (r - q - lam m - s^2/2) V_x - (r + lam) V
            + lam int V(x + y) f(y) dy,      f = N(mu_j, delta^2)

with s(x, t) a local volatility (constant s gives Merton; lam = 0 gives local volatility; both
give Black-Scholes). Discretisation (the standard IMEX choice for jump-diffusions; written for
this project, validated against independent methods rather than taken from one source):

* uniform grid in x on ln S0 +/- a width set by the volatility, the jumps and T;
* diffusion, drift and discounting: Crank-Nicolson, preceded by four fully implicit quarter
  steps (Rannacher start, which damps the payoff kink);
* the jump integral: Gauss-Hermite quadrature (24 nodes) with linear interpolation of V
  (values beyond the grid come from the boundary rule), given the same theta weighting as the
  diffusion; its implicit half is resolved by fixed-point iteration (3 sweeps). A purely
  explicit jump term was tried first and measured first-order in time (error 1.8e-3 at
  nt = 400 for an ATM one-year Merton put), which is why the iteration is used;
* boundaries: Dirichlet with the discounted intrinsic values (put: K e^{-r tau} - S e^{-q tau}
  below, 0 above; call the reverse), floored at the payoff for American contracts;
* American exercise: at each step the linear complementarity problem
  min(A V - b, V - payoff) = 0 is solved exactly by policy iteration on the tridiagonal
  system (Howard's algorithm, as in Phase 1D for the BSM PDE); non-convergence is a status.

Accuracy is measured, not assumed: European Merton prices against the series, Black-Scholes
against the closed form, American Black-Scholes against the Phase 1D engine, American Merton
against LSM, local volatility against Monte Carlo and the input surface (tests and studies).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.linalg import solve_banded

__all__ = ["FD1DConfig", "FD1DResult", "price_fd1d"]

F64 = NDArray[np.float64]
GH_X, GH_W = np.polynomial.hermite.hermgauss(24)


@dataclass(frozen=True)
class FD1DConfig:
    nx: int = 1201
    nt: int = 400
    width_sd: float = 7.0  # half-width in standard deviations of ln S_T
    max_policy_iter: int = 100
    jump_iterations: int = 3


@dataclass(frozen=True)
class FD1DResult:
    value: float
    ok: bool
    reason: str
    nx: int
    nt: int
    max_policy_iterations: int


def price_fd1d(
    S0: float,
    K: float,
    T: float,
    r: float,
    q: float,
    *,
    call: bool,
    american: bool,
    sigma: Callable[[F64, float], F64] | float,
    lam: float = 0.0,
    mu_j: float = 0.0,
    delta: float = 0.0,
    sigma_ref: float | None = None,
    cfg: FD1DConfig | None = None,
) -> FD1DResult:
    """Price one vanilla. ``sigma`` is a constant or a local volatility s(S, t) with t the
    calendar time from today (vectorised in S); ``sigma_ref`` sizes the grid when it is a
    function (default 0.5)."""
    cfg = cfg or FD1DConfig()
    if not (S0 > 0 and K > 0 and T > 0 and cfg.nx >= 51 and cfg.nt >= 8):
        raise ValueError("need S0, K, T > 0, nx >= 51 and nt >= 8")
    if lam < 0 or delta < 0:
        raise ValueError("lam and delta must be >= 0")
    const = not callable(sigma)
    s_ref = float(sigma) if const else (sigma_ref or 0.5)  # type: ignore[arg-type]
    m = math.exp(mu_j + 0.5 * delta**2) - 1.0 if lam > 0 else 0.0
    sd = math.sqrt((s_ref**2 + lam * (mu_j**2 + delta**2)) * T)
    half = cfg.width_sd * max(sd, 0.05) + abs(math.log(K / S0))
    x = np.linspace(math.log(S0) - half, math.log(S0) + half, cfg.nx)
    h = x[1] - x[0]
    Sx = np.exp(x)
    payoff = np.maximum(Sx - K, 0.0) if call else np.maximum(K - Sx, 0.0)

    def sig(t: float) -> F64:
        if const:
            return np.full_like(x, float(sigma))  # type: ignore[arg-type]
        return np.asarray(sigma(Sx, t), dtype=np.float64)  # type: ignore[operator]

    def bounds(tau: float) -> tuple[float, float]:
        lo_S, hi_S = Sx[0], Sx[-1]
        if call:
            lo, hi = 0.0, hi_S * math.exp(-q * tau) - K * math.exp(-r * tau)
        else:
            lo, hi = K * math.exp(-r * tau) - lo_S * math.exp(-q * tau), 0.0
        if american:
            lo, hi = max(lo, float(payoff[0])), max(hi, float(payoff[-1]))
        return lo, hi

    def jump_term(V: F64, tau: float) -> F64:
        if lam == 0:
            return np.zeros_like(V)
        lo, hi = bounds(tau)
        acc = np.zeros_like(V)
        for z, w in zip(GH_X, GH_W, strict=True):
            y = mu_j + math.sqrt(2.0) * delta * z
            acc += w * np.interp(x + y, x, V, left=lo, right=hi)
        return lam * acc / math.sqrt(math.pi)

    def coeffs(t: float) -> tuple[F64, F64, F64]:
        s2 = sig(t) ** 2
        mu = r - q - lam * m - 0.5 * s2
        lower = 0.5 * s2 / h**2 - 0.5 * mu / h
        upper = 0.5 * s2 / h**2 + 0.5 * mu / h
        diag = -s2 / h**2 - (r + lam)
        return lower, diag, upper

    V = payoff.copy()
    dt = T / cfg.nt
    steps = [(dt / 4, 1.0)] * 4 + [(dt, 0.5)] * (cfg.nt - 1)
    tau = 0.0
    max_it = 0
    for k, th in steps:
        t_cal = T - (tau + 0.5 * k)  # calendar time at the step's middle
        lo_c, di_c, up_c = coeffs(max(t_cal, 0.0))
        LV = di_c * V
        LV[1:] += lo_c[1:] * V[:-1]
        LV[:-1] += up_c[:-1] * V[1:]
        J_old = jump_term(V, tau)
        base = V + k * (1 - th) * (LV + J_old)
        tau += k
        ab = np.zeros((3, cfg.nx))
        ab[1] = 1.0 - k * th * di_c
        ab[0, 1:] = -k * th * up_c[:-1]
        ab[2, :-1] = -k * th * lo_c[1:]
        lo_b, hi_b = bounds(tau)
        ab[1, 0] = ab[1, -1] = 1.0  # Dirichlet rows
        ab[0, 1] = 0.0
        ab[2, -2] = 0.0
        # the jump term takes the same theta weighting as the diffusion; its implicit part is
        # resolved by fixed-point iteration (a contraction: lam * k * theta << 1)
        V_it = V
        for _ in range(cfg.jump_iterations if lam > 0 else 1):
            rhs = base + k * th * jump_term(V_it, tau) if lam > 0 else base.copy()
            rhs[0], rhs[-1] = lo_b, hi_b
            if american:
                V_new, it, ok = _lcp(ab, rhs, payoff, cfg.max_policy_iter)
                max_it = max(max_it, it)
                if not ok:
                    return FD1DResult(math.nan, False, "policy iteration did not converge",
                                      cfg.nx, cfg.nt, max_it)  # fmt: skip
            else:
                V_new = solve_banded((1, 1), ab, rhs)
            V_it = V_new
        V = V_it
    val = float(np.interp(math.log(S0), x, V))
    return FD1DResult(val, math.isfinite(val), "ok", cfg.nx, cfg.nt, max_it)


def _lcp(ab: F64, b: F64, g: F64, max_iter: int) -> tuple[F64, int, bool]:
    """min(A V - b, V - g) = 0 for a tridiagonal A (banded form), by policy iteration."""
    n = len(b)
    active = np.zeros(n, dtype=bool)
    for it in range(1, max_iter + 1):
        a2 = ab.copy()
        rhs = b.copy()
        idx = np.flatnonzero(active)
        a2[1, idx] = 1.0
        rhs[idx] = g[idx]
        # zero the off-diagonals of the active rows (banded storage: row i's upper entry is
        # ab[0, i+1], its lower entry ab[2, i-1])
        up_idx = idx[idx + 1 < n] + 1
        a2[0, up_idx] = 0.0
        lo_idx = idx[idx - 1 >= 0] - 1
        a2[2, lo_idx] = 0.0
        V = solve_banded((1, 1), a2, rhs)
        AV = ab[1] * V
        AV[:-1] += ab[0, 1:] * V[1:]
        AV[1:] += ab[2, :-1] * V[:-1]
        new = (V - g) < (AV - b)
        new[0] = new[-1] = False  # Dirichlet rows are never exercise rows
        if np.array_equal(new, active):
            return np.maximum(V, g), it, True
        active = new
    return V, max_iter, False
