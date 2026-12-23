"""One-dimensional finite differences for local volatility and Merton jumps (Phase 6).

Solves, in x = ln S and time to expiry tau, the pricing PIDE under Q

    V_tau = 1/2 s(x,t)^2 V_xx + (r - q - lam m - s^2/2) V_x - (r + lam) V
            + lam int V(x + y) f(y) dy,      f = N(mu_j, delta^2)

with s(x, t) a local volatility (constant s gives Merton; lam = 0 gives local volatility; both
give Black-Scholes). Discretisation (the standard IMEX choice for jump-diffusions; written for
this project, validated against independent methods rather than taken from one source):

* uniform grid in x on ln S0 +/- a width set by the volatility, the jumps and T; ``nx`` must be
  odd so that S0 is a grid node (the price is read off a node, not interpolated);
* diffusion, drift and discounting: Crank-Nicolson, preceded by four fully implicit quarter
  steps (Rannacher start, which damps the payoff kink) at the start and after every dividend;
* convection: central differences where the cell Peclet condition |mu| h <= s^2 holds, first-
  order upwind at the nodes where it fails (``convection="auto"``, the default); ``"central"``
  refuses a grid on which it fails, ``"upwind"`` upwinds everywhere;
* the jump integral: Gauss-Hermite quadrature (24 nodes) with linear interpolation of V
  (values beyond the grid come from the boundary rule), given the same theta weighting as the
  diffusion; its implicit half is resolved by fixed-point iteration TO CONVERGENCE;
* boundaries: Dirichlet values (below), floored at the payoff for American contracts;
* American exercise: at each step the linear complementarity problem
  min(A V - b, V - payoff) = 0 is solved by policy iteration on the tridiagonal system
  (Howard's algorithm, as in Phase 1D for the BSM PDE);
* discrete cash dividends (ADR-0014, model A, spot drop): ex-dates are mandatory time levels;
  at an ex-date V(S, t_d-) = V(S - D, t_d+) (PCHIP in x), with the limited-liability value of
  an option on a stock at 0 where S <= D, and, for American contracts, then
  V = max(payoff, V) (exercise cum-dividend). Ex-dates at or after T have no effect.

Safeguards (Phase 6 audit, finding 3; the Phase 1D standards of ADR-0013 carried over). A
result is OK only if all of these hold, and nothing is clipped to make it so:

1. every implicit matrix A = I - theta k L_h is a (sufficient-condition) M-matrix: off-
   diagonals <= 0, positive diagonal, strict diagonal dominance on every interior row;
2. the jump fixed point V = A^{-1}(b + k theta J(V)) is a contraction: its sup-norm Lipschitz
   bound rho = k theta lam / min_i(a_ii - sum_j |a_ij|) (J averages with weights summing to
   lam) is < 1, and within ``jump_max_iterations`` sweeps the a-posteriori bound on the
   remaining error, rho / (1 - rho) max|V_{n+1} - V_n|, falls to jump_tol max(1, max|V|)
   (non-convergence is a failure, not a stopping rule);
3. American: the policy iteration terminates (unchanged policy) and the final iterate passes
   the Phase 1D acceptance test on every interior row, with tol_i = 64 eps ((|A||V|)_i + |b_i|
   + |g_i|): primal V - g >= -tol, dual A V - b >= -tol, complementarity |min(.,.)| <= tol;
4. the value at S0 satisfies the no-arbitrage bounds (European: call in
   [max(S e^{-qT} - PV(D) - K e^{-rT}, 0), S e^{-qT}], put in [max(K e^{-rT} - S e^{-qT}, 0),
   K e^{-rT}]; American: additionally >= the payoff, put <= max(K, K e^{-rT}), call <= S), with
   a rounding slack of 1e-10 max(S, K).

The Crank-Nicolson explicit half is monotone only when 1 + (1 - theta) k diag >= 0; as in
Phase 1D this is REPORTED (``cn_explicit_monotone``), not required, because the Rannacher start
damps the oscillations that a non-monotone explicit half can cause.

Accuracy is measured, not assumed: European Merton prices against the series, Black-Scholes
against the closed form, American Black-Scholes and cash dividends against the Phase 1D engine,
American Merton against LSM, local volatility against Monte Carlo and the input surface.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import PchipInterpolator
from scipy.linalg import solve_banded

__all__ = ["FD1DConfig", "FD1DResult", "price_fd1d"]

F64 = NDArray[np.float64]
GH_X, GH_W = np.polynomial.hermite.hermgauss(24)
EPS = float(np.finfo(np.float64).eps)
TINY = 1e-300


@dataclass(frozen=True)
class FD1DConfig:
    nx: int = 1201
    nt: int = 400
    width_sd: float = 7.0  # half-width in standard deviations of ln S_T
    max_policy_iter: int = 100
    jump_max_iterations: int = 200
    jump_tol: float = 1e-12  # bound on the remaining fixed-point error, relative to max(1, |V|)
    convection: str = "auto"  # "auto" | "central" | "upwind"

    def __post_init__(self) -> None:
        if self.convection not in ("auto", "central", "upwind"):
            raise ValueError("convection must be 'auto', 'central' or 'upwind'")
        if self.jump_max_iterations < 1 or not self.jump_tol > 0:
            raise ValueError("need jump_max_iterations >= 1 and jump_tol > 0")


@dataclass(frozen=True)
class FD1DResult:
    value: float
    ok: bool
    reason: str
    nx: int
    nt: int
    max_policy_iterations: int
    diagnostics: dict[str, object] = field(default_factory=dict)


def _fail(reason: str, cfg: FD1DConfig, it: int, diag: dict[str, object],
          value: float = math.nan) -> FD1DResult:  # fmt: skip
    return FD1DResult(value, False, reason, cfg.nx, cfg.nt, it, diag)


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
    dividends: Sequence[tuple[float, float]] = (),
    cfg: FD1DConfig | None = None,
    grid_out: list[tuple[F64, F64]] | None = None,
) -> FD1DResult:
    """Price one vanilla. ``sigma`` is a constant or a local volatility s(S, t) with t the
    calendar time from today (vectorised in S); ``sigma_ref`` sizes the grid when it is a
    function (default 0.5). ``dividends`` are (ex-date in years, cash amount) pairs. With
    ``grid_out`` (a list), an OK solve also appends (S grid, values at time 0 on it): one solve
    prices every spot on the grid (used for scenario repricing tables)."""
    cfg = cfg or FD1DConfig()
    scal = {"S0": S0, "K": K, "T": T, "r": r, "q": q, "lam": lam, "mu_j": mu_j, "delta": delta}
    if not all(math.isfinite(v) for v in scal.values()):
        raise ValueError("all scalar inputs must be finite")
    if not (S0 > 0 and K > 0 and T > 0 and cfg.nx >= 51 and cfg.nt >= 8):
        raise ValueError("need S0, K, T > 0, nx >= 51 and nt >= 8")
    if cfg.nx % 2 == 0:
        raise ValueError("nx must be odd, so that S0 is a grid node")
    if lam < 0 or delta < 0:
        raise ValueError("lam and delta must be >= 0")
    divs = sorted((float(t), float(d)) for t, d in dividends)
    for t, d in divs:
        if not (math.isfinite(t) and math.isfinite(d) and t > 0 and d >= 0):
            raise ValueError("dividends need finite ex-dates > 0 and amounts >= 0")
    if any(b[0] <= a[0] for a, b in itertools.pairwise(divs)):
        raise ValueError("dividend ex-dates must be strictly increasing")
    live = [(t, d) for t, d in divs if t < T]  # an ex-date at or after T has no effect
    diag: dict[str, object] = {"dividends_ignored_after_expiry": len(divs) - len(live)}
    const = not callable(sigma)
    if const and not (math.isfinite(float(sigma)) and float(sigma) > 0):  # type: ignore[arg-type]
        raise ValueError("constant sigma must be finite and > 0")
    s_ref = float(sigma) if const else (sigma_ref or 0.5)  # type: ignore[arg-type]
    m = math.exp(mu_j + 0.5 * delta**2) - 1.0 if lam > 0 else 0.0
    sd = math.sqrt((s_ref**2 + lam * (mu_j**2 + delta**2)) * T)
    half = cfg.width_sd * max(sd, 0.05) + abs(math.log(K / S0))
    x = np.linspace(math.log(S0) - half, math.log(S0) + half, cfg.nx)
    mid = cfg.nx // 2
    x[mid] = math.log(S0)
    h = (x[-1] - x[0]) / (cfg.nx - 1)
    Sx = np.exp(x)
    payoff = np.maximum(Sx - K, 0.0) if call else np.maximum(K - Sx, 0.0)

    def pv_div(tau: float) -> float:
        """e^{-r tau} sum D_i e^{(r-q)(T - t_i)} over the dividends still to come at
        calendar time T - tau (model A's forward deficit, discounted)."""
        t_now = T - tau
        return sum(d * math.exp(-r * tau + (r - q) * (T - ti)) for ti, d in live if ti > t_now)

    def sig(t: float) -> F64:
        if const:
            return np.full_like(x, float(sigma))  # type: ignore[arg-type]
        return np.asarray(sigma(Sx, t), dtype=np.float64)  # type: ignore[operator]

    def boundary_value(S: F64 | float, tau: float, *, low: bool) -> F64:
        """Dirichlet value at a far end (a boundary approximation; ADR-0014 item 7)."""
        Sa = np.asarray(S, dtype=np.float64)
        fs = Sa * math.exp(-q * tau) - pv_div(tau)
        fk = K * math.exp(-r * tau)
        if call:
            v = np.zeros_like(Sa) if low else np.maximum(fs - fk, 0.0)
        else:
            v = fk - np.maximum(fs, 0.0) if low else np.zeros_like(Sa)
            v = np.maximum(v, 0.0)
        if american:
            v = np.maximum(v, np.maximum(Sa - K, 0.0) if call else np.maximum(K - Sa, 0.0))
        return v

    def bounds(tau: float) -> tuple[float, float]:
        return (float(boundary_value(Sx[0], tau, low=True)),
                float(boundary_value(Sx[-1], tau, low=False)))  # fmt: skip

    def jump_term(V: F64, tau: float) -> F64:
        if lam == 0:
            return np.zeros_like(V)
        lo, hi = bounds(tau)
        acc = np.zeros_like(V)
        for z, w in zip(GH_X, GH_W, strict=True):
            y = mu_j + math.sqrt(2.0) * delta * z
            acc += w * np.interp(x + y, x, V, left=lo, right=hi)
        return lam * acc / math.sqrt(math.pi)

    upwinded_max = 0

    def coeffs(t: float) -> tuple[F64, F64, F64]:
        nonlocal upwinded_max
        s2 = sig(t) ** 2
        if not np.all(np.isfinite(s2)) or np.any(s2 <= 0):
            raise _NumericalFailureError("local volatility is not finite and positive on the grid")
        mu = r - q - lam * m - 0.5 * s2
        a = 0.5 * s2 / h**2
        lower = a - 0.5 * mu / h
        upper = a + 0.5 * mu / h
        diag_ = -2 * a - (r + lam)
        if cfg.convection != "central":
            bad = (lower < 0) | (upper < 0) if cfg.convection == "auto" else np.ones_like(a, bool)
            if np.any(bad):
                upwinded_max = max(upwinded_max, int(np.sum(bad[1:-1])))
                up_l = np.where(mu >= 0, a, a - mu / h)
                up_u = np.where(mu >= 0, a + mu / h, a)
                up_d = -2 * a - np.abs(mu) / h - (r + lam)
                lower, upper = np.where(bad, up_l, lower), np.where(bad, up_u, upper)
                diag_ = np.where(bad, up_d, diag_)
        return lower, diag_, upper

    # time levels: segments between ex-dates (in tau), Rannacher start in each
    cuts = [0.0, *sorted(T - t for t, _ in live), T]
    lens = np.diff(cuts)
    n_seg = np.maximum(2, np.round(cfg.nt * lens / T).astype(int))
    div_at_end = [d for _, d in sorted(live, key=lambda p: -p[0])] + [None]
    steps: list[tuple[float, float, float | None]] = []  # (k, theta, dividend after step)
    for L_seg, n, dd in zip(lens, n_seg, div_at_end, strict=True):
        k = L_seg / n
        none: float | None = None
        seg = [(k / 4, 1.0, none)] * 4 + [(k, 0.5, none)] * (int(n) - 1)
        seg[-1] = (seg[-1][0], seg[-1][1], dd)
        steps += seg
    diag["time_steps"] = len(steps)

    V = payoff.copy()
    tau = 0.0
    max_it = 0
    m_margin_min = math.inf
    rho_max = 0.0
    cn_min = math.inf
    jump_sweeps_max = 0
    jump_change_final_max = 0.0
    primal_max = dual_max = compl_max = -math.inf
    try:
        for k, th, dd in steps:
            t_cal = T - (tau + 0.5 * k)  # calendar time at the step's middle
            lo_c, di_c, up_c = coeffs(max(t_cal, 0.0))
            # 1. M-matrix test of A = I - th k L on the interior rows
            a_l, a_d, a_u = -k * th * lo_c[1:-1], 1.0 - k * th * di_c[1:-1], -k * th * up_c[1:-1]
            if np.any(a_l > 0) or np.any(a_u > 0):
                diag["m_matrix"] = False
                return _fail("implicit matrix is not an M-matrix (positive off-diagonal: the "
                             "Peclet condition fails; use convection='auto' or 'upwind')",
                             cfg, max_it, diag)  # fmt: skip
            margin = float(np.min(a_d - np.abs(a_l) - np.abs(a_u)))
            if not (margin > 0 and np.all(a_d > 0)):
                diag["m_matrix"] = False
                return _fail(f"implicit matrix is not an M-matrix (diagonal dominance margin "
                             f"{margin:.3g})", cfg, max_it, diag)  # fmt: skip
            m_margin_min = min(m_margin_min, margin)
            if th < 1:
                cn_min = min(cn_min, float(np.min(1.0 + (1 - th) * k * di_c[1:-1])))
            # 2. contraction bound of the jump fixed point
            rho = k * th * lam / margin
            rho_max = max(rho_max, rho)
            if lam > 0 and not rho < 1:
                return _fail(f"jump fixed-point iteration is not a contraction (bound {rho:.3g})",
                             cfg, max_it, diag)  # fmt: skip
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
            V_it = V
            converged = lam == 0
            sweeps = 0
            change = 0.0
            for sweeps in range(1, (cfg.jump_max_iterations if lam > 0 else 1) + 1):  # noqa: B007
                rhs = base + k * th * jump_term(V_it, tau) if lam > 0 else base.copy()
                rhs[0], rhs[-1] = lo_b, hi_b
                if american:
                    V_new, it, ok, acc = _lcp(ab, rhs, payoff, cfg.max_policy_iter)
                    max_it = max(max_it, it)
                    if not ok:
                        diag.update(acc)
                        return _fail("policy iteration did not converge or failed the LCP "
                                     "acceptance test", cfg, max_it, diag)  # fmt: skip
                    primal_max = max(primal_max, acc["lcp_primal_violation_max"])
                    dual_max = max(dual_max, acc["lcp_dual_violation_max"])
                    compl_max = max(compl_max, acc["lcp_complementarity_max"])
                else:
                    V_new = solve_banded((1, 1), ab, rhs)
                if not np.all(np.isfinite(V_new)):
                    return _fail("non-finite values in the solution", cfg, max_it, diag)
                if lam > 0:
                    change = float(np.max(np.abs(V_new - V_it)))
                    bound = rho / (1.0 - rho) * change  # remaining error (contraction)
                    if bound <= cfg.jump_tol * max(1.0, float(np.max(np.abs(V_new)))):
                        converged = True
                        V_it = V_new
                        break
                V_it = V_new
            jump_sweeps_max = max(jump_sweeps_max, sweeps)
            jump_change_final_max = max(jump_change_final_max, change)
            if not converged:
                diag["jump_sweeps_max"] = jump_sweeps_max
                diag["jump_change_final"] = change
                return _fail(f"jump fixed-point iteration did not converge in "
                             f"{cfg.jump_max_iterations} sweeps (last change {change:.3g})",
                             cfg, max_it, diag)  # fmt: skip
            V = V_it
            if dd is not None and dd > 0:
                V = _dividend_jump(V, x, Sx, dd, tau, K, r, call, american, payoff,
                                   lambda S, t: boundary_value(S, t, low=True))  # fmt: skip
    except _NumericalFailureError as exc:
        return _fail(str(exc), cfg, max_it, diag)
    val = float(V[mid])
    diag.update({
        "m_matrix": True, "m_matrix_margin_min": m_margin_min,
        "jump_contraction_bound": rho_max, "jump_sweeps_max": jump_sweeps_max,
        "jump_change_final_max": jump_change_final_max,
        "cn_explicit_diag_min": cn_min, "cn_explicit_monotone": bool(cn_min >= 0),
        "upwinded_nodes_max": upwinded_max,
        "lcp_primal_violation_max": primal_max if american else None,
        "lcp_dual_violation_max": dual_max if american else None,
        "lcp_complementarity_max": compl_max if american else None,
        "pv_dividends": pv_div(T),
    })  # fmt: skip
    lo_v, hi_v = _value_bounds(S0, K, T, r, q, call, american, pv_div(T))
    slack = 1e-10 * max(S0, K)
    diag["bounds"] = (lo_v, hi_v)
    if not (lo_v - slack <= val <= hi_v + slack):
        return _fail(f"value {val:.8g} violates the no-arbitrage bounds [{lo_v:.8g}, {hi_v:.8g}]",
                     cfg, max_it, diag, val)  # fmt: skip
    if grid_out is not None:
        grid_out.append((Sx.copy(), V.copy()))
    return FD1DResult(val, True, "ok", cfg.nx, cfg.nt, max_it, diag)


class _NumericalFailureError(Exception):
    pass


def _value_bounds(S: float, K: float, T: float, r: float, q: float, call: bool,
                  american: bool, pv: float) -> tuple[float, float]:  # fmt: skip
    fs, fk = S * math.exp(-q * T), K * math.exp(-r * T)
    if call:
        lo, hi = max(fs - pv - fk, 0.0), fs
        if american:
            lo, hi = max(lo, S - K), S
    else:
        lo, hi = max(fk - fs, 0.0), fk
        if american:
            lo, hi = max(lo, K - S), max(K, fk)
    return lo, hi


def _dividend_jump(V: F64, x: F64, Sx: F64, D: float, tau: float, K: float, r: float,
                   call: bool, american: bool, payoff: F64,
                   low_boundary: Callable[[F64, float], F64]) -> F64:  # fmt: skip
    """V(S, t_d-) = V(S - D, t_d+) (ADR-0014): PCHIP in x on the grid, the low-boundary rule
    below the grid, the limited-liability value at S - D <= 0; American: then the obstacle."""
    post = Sx - D
    out = np.empty_like(V)
    dead = post <= 0
    if call:
        out[dead] = 0.0
    else:
        out[dead] = max(K, K * math.exp(-r * tau)) if american else K * math.exp(-r * tau)
    below = (~dead) & (post < Sx[0])
    if np.any(below):
        out[below] = low_boundary(post[below], tau)
    inside = (~dead) & ~below
    out[inside] = PchipInterpolator(x, V)(np.log(post[inside]))
    if american:
        out = np.maximum(out, payoff)  # exercise just before the ex-date (the model, ADR-0014)
    return out


def _lcp(ab: F64, b: F64, g: F64, max_iter: int) -> tuple[F64, int, bool, dict[str, float]]:
    """min(A V - b, V - g) = 0 for a tridiagonal A (banded form), by policy iteration with the
    Phase 1D tie rule and acceptance test (no clipping of the result)."""
    n = len(b)
    absab = np.abs(ab)

    def matvec(a: F64, v: F64) -> F64:
        out: F64 = np.asarray(a[1] * v, dtype=np.float64)
        out[:-1] += a[0, 1:] * v[1:]
        out[1:] += a[2, :-1] * v[:-1]
        return out

    active = np.zeros(n, dtype=bool)
    V = np.maximum(b, g)
    ok = False
    it = 0
    for it in range(1, max_iter + 1):  # noqa: B007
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
        res = matvec(ab, V) - b
        tie = 16.0 * EPS * (matvec(absab, np.abs(V)) + np.abs(b))
        new = (V - g) + tie < res  # ties go to continuation (Phase 1D rule)
        new[0] = new[-1] = False  # Dirichlet rows are never exercise rows
        if np.array_equal(new, active):
            ok = True
            break
        active = new
    res = matvec(ab, V) - b
    gap = V - g
    tol = 64.0 * EPS * (matvec(absab, np.abs(V)) + np.abs(b) + np.abs(g)) + TINY
    inner = slice(1, n - 1)
    acc = {
        "lcp_primal_violation_max": float(np.max(-gap[inner] / tol[inner])),
        "lcp_dual_violation_max": float(np.max(-res[inner] / tol[inner])),
        "lcp_complementarity_max": float(np.max(np.abs(np.minimum(res, gap))[inner] / tol[inner])),
    }
    if ok and max(acc.values()) > 1.0:
        ok = False
    return V, it, ok, acc
