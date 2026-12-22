"""Finite-difference Black-Scholes-Merton PDE: European and American vanilla options (Phase 1D-B).

Specification (docs/phase1d/pde-math.md; math register R6):
- Reversed time tau = T - t, log spot x = ln S, constant r, q, sigma:
      V_tau = (sigma^2/2) V_xx + mu V_x - r V,  mu = r - q - sigma^2/2,  V(x, 0) = g(e^x).
- Uniform x grid with the spot on a node; the strike is also put on a node when
  |ln(S/K)| >= h/2 (h = |ln(S/K)|/m). Otherwise the strike cell's payoff is its exact cell
  average (diagnostic ``strike_on_node`` False).
- Space: central differences (convection="central"), first-order upwind ("upwind"), or
  "auto" (central iff the Peclet condition sigma^2/2 >= |mu| h/2 holds, else upwind).
- Time: theta-scheme. Backward Euler (theta = 1) or Crank-Nicolson (theta = 1/2) with
  Rannacher start-up: the first R = rannacher_half_steps/2 CN steps are replaced by
  2R backward-Euler half steps (Giles & Carter 2006, J. Comput. Finance 9(4), sections 1, 3:
  four half-steps (R = 2) is the minimum for second-order V, Delta, Gamma for European
  payoffs with a kink; two half-steps is not analysed there and is compared empirically here).
- Dirichlet boundaries at both ends: the BSM European value, and for American contracts
  max(BSM European, intrinsic). Their effect is measured by the domain study.
- American: at every (sub)step the linear complementarity problem
      A x >= b, x >= c, (A x - b)_i (x - c)_i = 0,  A = I - theta k L_h, c = payoff,
  is solved by policy iteration (Reisinger & Witte, SIAM J. Financial Math. 3(1):459-478,
  2012; arXiv:1012.4976 v4, Algorithm 2.1 with the tie rule (2.4) of Corollary 2.3).
  Its convergence theorem (Thm 2.2: monotone, finite termination; Cor. 2.3: at most N + 1
  iterations) assumes A is an M-matrix. This is *checked*, not assumed: A must be a
  Z-matrix (off-diagonals <= 0) with positive diagonal and strict diagonal dominance, which
  is sufficient. Otherwise the engine returns INVALID_GRID. With central differences the
  dominance margin is 1 + theta k r, so r < 0 requires theta k |r| < 1.
- Greeks at the spot node: Delta = V_x/S, Gamma = (V_xx - V_x)/S^2 with central differences.
  Theta (dV/dt at fixed S, per year) by central calendar-time repricing on the *same* x grid
  (frozen grid, so the difference is smooth in T). The operator theta -(L_h V)(x_S) (0 at an
  exercised spot) is reported in diagnostics for comparison. Vega and rho by central bump
  repricing on the frozen grid.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.linalg import lapack

from amopt.pricing.bsm import Regime, bsm_price
from amopt.pricing.contracts import (
    CashDividend,
    ContractPrice,
    ExerciseStyle,
    GreekSet,
    MarketState,
    PricingStatus,
    VanillaContract,
)
from amopt.pricing.deterministic import continuous_american
from amopt.pricing.lattice._tree import _runs
from amopt.pricing.lattice.crr import ExerciseBoundary, RegionKind, double_continuation_expected

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
EPS: Final = float(np.finfo(np.float64).eps)
TINY: Final = float(np.finfo(np.float64).tiny)
MAX_GRID_NODES: Final = 2_000_000
MAX_TIME_STEPS: Final = 1_000_000
#: Largest nodes x time levels per solve (CPU budget guard; the memory is O(nodes)).
MAX_WORK: Final = 20_000_000_000
#: Rounding bound for grid values, prices and premiums: NEG_TOL_REL * max(S, K). Grid values are
#: O(max(S, K)) and every one comes out of O(M) solves with O(eps) relative error each, so values
#: in [-bound, 0) are rounding artifacts and values below -bound are material (a scheme or
#: interpolation defect). Neither is clipped; both are classified (audit 1D-3, finding 2).
NEG_TOL_REL: Final = 1024 * float(np.finfo(np.float64).eps)


def classify_sign(x: float, bound: float) -> str:
    """'nonnegative', 'negative_rounding' (-bound <= x < 0) or 'negative_material'."""
    if x >= 0.0:
        return "nonnegative"
    return "negative_rounding" if x >= -bound else "negative_material"


#: Largest |x| = |ln S| on the grid, so every node spot is finite and normal.
MAX_LOG_SPOT: Final = 700.0


class TimeScheme(StrEnum):
    BACKWARD_EULER = "be"
    CRANK_NICOLSON = "cn"


class Convection(StrEnum):
    CENTRAL = "central"
    UPWIND = "upwind"
    AUTO = "auto"


@dataclass(frozen=True, slots=True)
class FDConfig:
    space_steps: int = 800
    time_steps: int = 800
    scheme: TimeScheme = TimeScheme.CRANK_NICOLSON
    #: Backward-Euler half steps replacing the first CN steps (0, 2 or 4); ignored for BE.
    rannacher_half_steps: int = 4
    #: Domain half-width beyond [min(ln S, ln K), max(ln S, ln K)], in units of sigma sqrt(T),
    #: plus |mu| T.
    domain_sd: float = 8.0
    #: Explicit log-step h (overrides space_steps). Used by convergence studies.
    log_step: float | None = None
    align_strike: bool = True
    convection: Convection = Convection.AUTO
    greeks: bool = False
    boundary: bool = False
    european_twin: bool = False
    #: Policy-iteration cap; None means N + 2 (one more than Cor. 2.3's bound N + 1).
    pi_max_iter: int | None = None
    vega_bump_rel: float = 1e-4
    rho_bump_abs: float = 1e-5
    theta_bump_rel: float = 1e-4
    tie_rel_tol: float = 64 * EPS
    #: Interpolation of V(S - D, t_d+) in x = ln S at a dividend jump (ADR-0014 item 6):
    #: "pchip" (shape-preserving piecewise cubic, default since Phase 2), "cubic" (not-a-knot
    #: spline), "linear". Chosen by the predefined study configs/phase2/dividend_interpolation.toml:
    #: cubic undershoots (negative values, monotonicity violations) under stress; linear has
    #: 25x larger worst-case theta and the largest convexity defects; pchip passes both hard
    #: shape criteria with cubic-level accuracy (docs/phase2/dividend-interpolation.md).
    dividend_interpolation: str = "pchip"
    #: Time grid within each segment (Phase 2C): "uniform"; "graded", tau = a + (b - a)(m/n)^2,
    #: i.e. steps growing like sqrt(tau - a), the behaviour Forsyth & Vetzal (2002, Sec. 10)
    #: derive for their selector near expiry; "adaptive", their selector (10.1)
    #:   k_new = min_i [dnorm * max(D, |V_i^new|, |V_i^old|) / |V_i^new - V_i^old|] * k_old
    #: with D = adaptive_scale * K (they use D = 1 for dollar options; K = 100 in their tests).
    #: "auto" (default since the Phase 2 patch, ADR-0018) resolves per contract: "graded" for
    #: American contracts without applied cash dividends when time_steps >= AUTO_GRADED_MIN_STEPS
    #: (the configuration where Phase 2C/2A demonstrated its advantage), "uniform" otherwise
    #: (European, discrete dividends, coarse grids: not validated for graded). Pass "uniform"
    #: explicitly to reproduce historical (pre-patch) results.
    time_grid: str = "auto"
    adaptive_dnorm: float = 0.1
    #: Initial step of the adaptive selector as a fraction of T (FV: 1e-3 years at T = 0.25).
    adaptive_dt0_rel: float = 4e-3
    adaptive_scale: float = 0.01
    #: American contracts for which early exercise is never optimal (no applied cash dividends;
    #: call with q <= min(r, 0), put with r <= min(q, 0)) are priced by the European solve on the
    #: same grid, with provenance in the diagnostics (Phase 2 patch, ADR-0018). Skipped when
    #: boundary diagnostics are requested, because then the LCP itself is the object of study.
    no_exercise_identity: bool = True

    def __post_init__(self) -> None:
        for name in ("space_steps", "time_steps"):
            val = getattr(self, name)
            if not isinstance(val, int) or isinstance(val, bool) or val < 2:
                raise ValueError(f"{name} must be an int >= 2")
        if self.rannacher_half_steps not in (0, 2, 4):
            raise ValueError("rannacher_half_steps must be 0, 2 or 4")
        if self.time_grid not in ("auto", "uniform", "graded", "adaptive"):
            raise ValueError("time_grid must be 'auto', 'uniform', 'graded' or 'adaptive'")
        dt0 = self.adaptive_dt0_rel
        if not (self.adaptive_dnorm > 0 and 0 < dt0 < 1 and self.adaptive_scale > 0):
            raise ValueError("adaptive parameters must be positive (dt0_rel < 1)")
        if self.dividend_interpolation not in ("cubic", "pchip", "linear"):
            raise ValueError("dividend_interpolation must be 'cubic', 'pchip' or 'linear'")
        if self.time_steps > MAX_TIME_STEPS:
            raise ValueError(f"time_steps above {MAX_TIME_STEPS}")
        if not (self.domain_sd > 0 and (self.log_step is None or self.log_step > 0)):
            raise ValueError("domain_sd and log_step must be positive")
        if not (self.vega_bump_rel > 0 and self.rho_bump_abs > 0 and 0 < self.theta_bump_rel < 0.5):
            raise ValueError("bumps must be positive (theta_bump_rel < 0.5)")
        object.__setattr__(self, "scheme", TimeScheme(self.scheme))
        object.__setattr__(self, "convection", Convection(self.convection))
        if (
            self.scheme is TimeScheme.CRANK_NICOLSON
            and 2 * self.time_steps < self.rannacher_half_steps
        ):
            raise ValueError("too few time steps for the requested Rannacher start-up")


@dataclass(frozen=True, slots=True)
class Grid:
    x0: float  # ln S
    h: float
    j_lo: int  # node j has x = x0 + j h, j = j_lo..j_hi (j_lo < 0 < j_hi)
    j_hi: int
    strike_on_node: bool

    @property
    def size(self) -> int:
        return self.j_hi - self.j_lo + 1

    @property
    def spot_index(self) -> int:
        return -self.j_lo

    def x(self) -> FloatArray:
        return self.x0 + self.h * np.arange(self.j_lo, self.j_hi + 1, dtype=np.float64)


def build_grid(
    S: float, K: float, T: float, r: float, q: float, sigma: float, cfg: FDConfig,
    div_total: float = 0.0,
) -> tuple[Grid | None, str | None]:  # fmt: skip
    """Uniform log-spot grid. With cash dividends the lower end also covers
    ln(S - sum D) - half-width (when S > sum D), where the spot is after the drops."""
    x0, xk = math.log(S), math.log(K)
    mu = r - q - 0.5 * sigma * sigma
    half = cfg.domain_sd * sigma * math.sqrt(T) + abs(mu) * T
    lo, hi = min(x0, xk) - half, max(x0, xk) + half
    if 0.0 < div_total < S:
        lo = min(lo, math.log(S - div_total) - half)
    if not (abs(lo) <= MAX_LOG_SPOT and abs(hi) <= MAX_LOG_SPOT):
        return None, "grid spots outside float64 range (|ln S| > 700 at a domain end)"
    if not hi - lo > 0.0:
        return None, (f"domain collapses in float64 (sigma sqrt(T) = {sigma * math.sqrt(T):.3g} "
                      "is too small for a grid)")  # fmt: skip
    h_t = cfg.log_step if cfg.log_step is not None else (hi - lo) / cfg.space_steps
    if not (math.isfinite(h_t) and h_t > 0.0):
        return None, "log step is not positive and finite"
    dist = abs(xk - x0)
    on_node = True
    # Resolution and cell-count limits are checked on the target step *before* the strike
    # alignment divides by it (audit 1D-3, finding 1: dist / 1e-320 = inf, and round(inf)
    # raised OverflowError).
    if not h_t >= 8.0 * EPS * max(1.0, abs(lo), abs(hi)):
        return None, (f"log step {h_t:.3g} below the float64 resolution "
                      f"{8.0 * EPS * max(1.0, abs(lo), abs(hi)):.3g} of the grid")  # fmt: skip
    if cfg.align_strike and dist >= 0.5 * h_t:
        ratio = dist / h_t
        if not (math.isfinite(ratio) and ratio <= MAX_GRID_NODES):
            return None, f"strike alignment needs {ratio:.3g} cells, above {MAX_GRID_NODES}"
        m_cells = round(ratio)
        if not m_cells <= MAX_GRID_NODES:
            return None, f"strike alignment needs {m_cells:.3g} cells, above {MAX_GRID_NODES}"
        h = dist / max(1, m_cells)
    else:
        h = h_t
        on_node = dist == 0.0
    # Checked before any division by h or allocation: nodes must be distinguishable in float64
    # and their number bounded (audit 1D-2, finding 3).
    resolution = 8.0 * EPS * max(1.0, abs(lo), abs(hi))
    if not h >= resolution:
        svt = sigma * math.sqrt(T)
        return None, (f"log step {h:.3g} below the float64 resolution {resolution:.3g} of the "
                      f"grid (sigma sqrt(T) = {svt:.3g} is too small for a grid)")  # fmt: skip
    if not (hi - lo) / h + 4.0 <= MAX_GRID_NODES:
        return None, f"grid needs about {(hi - lo) / h:.3g} nodes, above {MAX_GRID_NODES}"
    j_lo = math.floor((lo - x0) / h) - 1
    j_hi = math.ceil((hi - x0) / h) + 1
    j_lo, j_hi = min(j_lo, -2), max(j_hi, 2)
    if j_hi - j_lo + 1 > MAX_GRID_NODES:
        return None, f"grid needs {j_hi - j_lo + 1} nodes, above {MAX_GRID_NODES}"
    if abs(x0 + j_lo * h) > MAX_LOG_SPOT or abs(x0 + j_hi * h) > MAX_LOG_SPOT:
        return None, "grid spots outside float64 range (|ln S| > 700 at a domain end)"
    return Grid(x0, h, j_lo, j_hi, on_node), None


def _payoff(x: FloatArray, K: float, is_call: bool) -> FloatArray:
    s = np.exp(x)
    return np.maximum(s - K, 0.0) if is_call else np.maximum(K - s, 0.0)


def _initial(grid: Grid, K: float, is_call: bool) -> FloatArray:
    """Terminal payoff; the cell containing an off-node strike gets its exact cell average."""
    x = grid.x()
    g = _payoff(x, K, is_call)
    if grid.strike_on_node:
        return g
    xk, h = math.log(K), grid.h
    j = int(np.argmin(np.abs(x - xk)))
    a, b = x[j] - 0.5 * h, x[j] + 0.5 * h
    if is_call:  # (1/h) int_{max(a,xk)}^{b} (e^x - K) dx
        lo = max(a, xk)
        g[j] = ((math.exp(b) - math.exp(lo)) - K * (b - lo)) / h if b > lo else 0.0
    else:  # (1/h) int_{a}^{min(b,xk)} (K - e^x) dx
        up = min(b, xk)
        g[j] = (K * (up - a) - (math.exp(up) - math.exp(a))) / h if up > a else 0.0
    return g


@dataclass(frozen=True, slots=True)
class Operator:
    lower: float  # coefficient of V_{j-1} in L_h V
    diag: float
    upper: float
    scheme: str  # "central" or "upwind"


def operator(r: float, q: float, sigma: float, h: float, conv: Convection) -> Operator:
    sh = sigma / h  # ratio first: sigma^2 and h^2 may both underflow
    alpha = 0.5 * sh * sh
    mu = r - q - 0.5 * sigma * sigma
    beta = mu / (2.0 * h)
    use_central = conv is Convection.CENTRAL or (conv is Convection.AUTO and alpha >= abs(beta))
    if use_central:
        return Operator(alpha - beta, -2.0 * alpha - r, alpha + beta, "central")
    if mu >= 0.0:
        return Operator(alpha, -2.0 * alpha - mu / h - r, alpha + mu / h, "upwind")
    return Operator(alpha - mu / h, -2.0 * alpha + mu / h - r, alpha, "upwind")


def operator_issue(op: Operator, k_max: float) -> str | None:
    """Reason the scaled operator coefficients are unusable (non-finite), or None."""
    vals = (op.lower, op.diag, op.upper, k_max * op.lower, k_max * op.diag, k_max * op.upper)
    if not all(math.isfinite(v) for v in vals):
        return "operator coefficients are not finite (sigma/h or the drift term overflows)"
    return None


@dataclass(frozen=True, slots=True)
class MMatrixCheck:
    ok: bool
    z_pattern: bool  # off-diagonals of A <= 0
    dominance_margin: float  # min_i (a_ii - sum_j |a_ij|) over interior rows (needs > 0)
    reason: str


def check_m_matrix(op: Operator, theta: float, k: float) -> MMatrixCheck:
    """Sufficient M-matrix conditions for A = I - theta k L_h (constant coefficients, so one
    interior row decides; boundary-adjacent rows lose an off-diagonal and only gain margin)."""
    a_l, a_d, a_u = -theta * k * op.lower, 1.0 - theta * k * op.diag, -theta * k * op.upper
    z = a_l <= 0.0 and a_u <= 0.0
    margin = a_d - abs(a_l) - abs(a_u)
    ok = z and a_d > 0.0 and margin > 0.0
    reason = "ok"
    if not z:
        reason = "A has a positive off-diagonal (Peclet condition fails; use upwind or auto)"
    elif not margin > 0.0:
        reason = f"A not strictly diagonally dominant (margin {margin:.3g}; needs theta k |r| < 1)"
    return MMatrixCheck(ok, z, margin, reason)


@dataclass(slots=True)
class SolveStats:
    pi_iterations_total: int = 0
    pi_iterations_max: int = 0
    lcp_solves: int = 0
    complementarity_residual_max: float = 0.0
    not_converged_steps: int = 0
    #: Per applied dividend (in tau order): interior nodes exercised just before the ex-date.
    dividend_exercise_nodes: list[int] = field(default_factory=list)
    #: Per applied dividend: (t_d, nodal critical spot, sub-grid estimate, uncertainty) of the
    #: cum-dividend exercise boundary (call: lowest exercised node; put: highest). Phase 2D.
    dividend_exercise_boundary: list[tuple[float, float, float, float]] = field(
        default_factory=list
    )
    #: Steps whose LCP stopped on the stationary-iterate rule rather than an unchanged policy.
    stationary_stops: int = 0
    #: Max over steps of the scaled LCP measures (acceptance needs all <= 1; see solve()).
    lcp_primal_violation_max: float = -math.inf
    lcp_dual_violation_max: float = -math.inf
    lcp_scaled_residual_max: float = 0.0
    #: Steps where the stopping rule fired but the acceptance test failed.
    acceptance_failures: int = 0
    #: Dividend-jump interpolation undershoot, classified against the rounding bound.
    jump_min_value: float = math.inf
    jump_negative_nodes_rounding: int = 0
    jump_negative_nodes_material: int = 0


@dataclass(slots=True)
class Solution:
    values: FloatArray  # at tau = T on the grid
    prev_values: FloatArray  # at the previous time level (tau = T - k_last)
    stats: SolveStats
    boundary_raw: dict[str, FloatArray] | None
    counts: tuple[int, ...] = ()  # steps per segment (frozen for bumped repricings)
    #: Adaptive mode: per-segment (step / segment length, theta), frozen for repricings.
    step_fractions: tuple[tuple[tuple[float, float], ...], ...] | None = None


def _tridiag_matvec(a_l: float, a_d: float, a_u: float, x: FloatArray) -> FloatArray:
    y = a_d * x
    y[1:] += a_l * x[:-1]
    y[:-1] += a_u * x[1:]
    return y


def _gtsv(dl: FloatArray, d: FloatArray, du: FloatArray, b: FloatArray) -> FloatArray:
    _, _, _, x, info = lapack.dgtsv(dl, d, du, b)
    if info != 0:
        raise np.linalg.LinAlgError(f"dgtsv info={info}")
    return np.asarray(x, dtype=np.float64)


def _pv_remaining(taus: FloatArray, divs: tuple[tuple[float, float], ...], r: float,
                  q: float) -> FloatArray:  # fmt: skip
    """At reversed time tau, PV of dividends still to come (tau_i < tau), discounted at r - q
    so that (S - PV) e^{(r-q) tau} is model A's forward (ADR-0014 item 7)."""
    pv = np.zeros_like(taus)
    for tau_i, amt in divs:
        later = taus > tau_i
        pv[later] += amt * np.exp(-(r - q) * (taus[later] - tau_i))
    return pv


def _boundary_values(
    s_lo: float, s_hi: float, K: float, taus: FloatArray, r: float, q: float, sigma: float,
    is_call: bool, american: bool, divs: tuple[tuple[float, float], ...] = (),
) -> tuple[FloatArray, FloatArray]:  # fmt: skip
    """Dirichlet values at both grid ends for every time level tau > 0, in one BSM call:
    the European value (escrow-adjusted spot max(S - PV, 0) when cash dividends remain; a
    boundary approximation only, ADR-0014 item 7), and for American contracts max(., intrinsic)."""
    spots = np.array([[s_lo], [s_hi]])
    adj = np.maximum(spots - _pv_remaining(taus, divs, r, q)[None, :], 0.0) if divs else spots
    eu = np.asarray(bsm_price(adj, K, taus[None, :], r, q, sigma, is_call=is_call).price)
    if american:
        intrinsic = (spots - K) if is_call else (K - spots)
        eu = np.maximum(eu, intrinsic)
    return eu[0].astype(np.float64), eu[1].astype(np.float64)


def _schedule(
    T: float, cfg: FDConfig, div_taus: list[float], counts: tuple[int, ...] | None = None
) -> tuple[list[tuple[float, float]], dict[int, int], tuple[int, ...]]:
    """Time steps (k, theta) from tau = 0 to T with every ex-date level tau_d exact.

    Segments between mandatory levels get max(1, round(M * length / T)) uniform steps; CN
    segments start with Rannacher's backward-Euler half steps, restarted after every ex-date
    (ADR-0014 item 8). ``counts`` freezes the steps per segment (bumped repricings must not
    re-round them, or the difference picks up a discretisation jump). Returns the steps,
    {step index -> dividend index} and the counts used."""
    marks = [0.0, *sorted(div_taus), T]
    steps: list[tuple[float, float]] = []
    jumps: dict[int, int] = {}
    used: list[int] = []
    order = sorted(range(len(div_taus)), key=lambda i: div_taus[i])
    # With ex-dates, every segment gets at least 8 steps: a segment of one step leaves theta
    # (calendar repricing) unresolved when an ex-date is within a step of valuation (measured:
    # error stuck at ~1.3e-4 for t_d = 1.5e-4; with 8, it converges; 02-audit-patch.md section 1).
    n_min = 8 if div_taus else 1
    for seg, (a, b) in enumerate(itertools.pairwise(marks)):
        n = counts[seg] if counts is not None else max(n_min, round(cfg.time_steps * (b - a) / T))
        used.append(n)
        if cfg.time_grid == "graded":
            edges = a + (b - a) * (np.arange(n + 1, dtype=np.float64) / n) ** 2
            ks = [float(v) for v in np.diff(edges)]
        else:
            ks = [(b - a) / n] * n
        if cfg.scheme is TimeScheme.BACKWARD_EULER:
            steps += [(k, 1.0) for k in ks]
        else:
            R = min(cfg.rannacher_half_steps // 2, n)
            for i, k in enumerate(ks):
                steps += [(0.5 * k, 1.0), (0.5 * k, 1.0)] if i < R else [(k, 0.5)]
        if seg < len(order):
            jumps[len(steps) - 1] = order[seg]
    return steps, jumps, tuple(used)


def _zero_stock_value(K: float, tau: float, r: float, is_call: bool, american: bool) -> float:
    """Option on a stock at 0 forever (limited liability after S <= D; ADR-0014 item 5)."""
    if is_call:
        return 0.0
    eu = K * math.exp(-r * tau)
    return max(K, eu) if american else eu


def _apply_dividend(
    V: FloatArray, x: FloatArray, s: FloatArray, amount: float, tau_d: float, K: float,
    r: float, q: float, sigma: float, is_call: bool, american: bool,
    later: tuple[tuple[float, float], ...], method: str = "cubic",
    pre_out: list[FloatArray] | None = None,
) -> FloatArray:  # fmt: skip
    """Jump condition V(S, t_d-) = V(S - D, t_d+), then the obstacle for American (ADR-0014
    item 4). Interpolation in x = ln S by ``method``; below the grid, the boundary formula;
    S <= D, the zero-stock value."""
    post = s - amount
    out = np.empty_like(V)
    pos = post > 0.0
    below = pos & (post < s[0])
    inside = pos & ~below
    # Cubic spline (not-a-knot) in x: O(h^4) values and O(h^2) second differences. Linear
    # interpolation (QuantLib's choice) keeps prices second order but injects O(1)-relative
    # noise into L_h V right after the jump, so theta within a few steps of an ex-date was
    # erratic (Phase 1D audit-patch study, docs/phase1d/02-audit-patch.md section 1).
    xq = np.log(post[inside])
    if method == "cubic":
        out[inside] = CubicSpline(x, V, bc_type="not-a-knot")(xq)
    elif method == "pchip":
        # scipy's slope estimate divides by secant slopes; on flat runs (V ~ 0 far OTM) that
        # overflows to inf and is then (correctly) mapped to a zero derivative. The warning is
        # benign and silenced locally.
        with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
            out[inside] = PchipInterpolator(x, V)(xq)
    else:
        out[inside] = np.interp(xq, x, V)
    if below.any():
        sb = post[below]
        pv = float(_pv_remaining(np.array([tau_d]), later, r, q)[0]) if later else 0.0
        vals = np.asarray(bsm_price(np.maximum(sb - pv, 0.0), K, tau_d, r, q, sigma,
                                    is_call=is_call).price, dtype=np.float64)  # fmt: skip
        if american:
            vals = np.maximum(vals, (sb - K) if is_call else (K - sb))
        out[below] = vals
    out[~pos] = _zero_stock_value(K, tau_d, r, is_call, american)
    if pre_out is not None:
        pre_out.append(out.copy())  # the continuation value before the obstacle
    if american:
        out = np.maximum(out, _payoff(x, K, is_call))
    return out


def _dividend_boundary(
    pre: FloatArray, s: FloatArray, g: FloatArray, is_call: bool
) -> tuple[float, float, float] | None:
    """Cum-dividend critical spot from the unconstrained jump value (Phase 2D).

    At an ex-date the obstacle is crossed transversally (h = V(S - D) - g(S) changes sign with a
    nonzero slope: no smooth pasting), so the root of h is located by linear interpolation
    between the two nodes that bracket the sign change; the uncertainty is the distance to the
    root of the quadratic through three nodes, capped at the bracket. Returns (nodal outermost
    exercised spot, estimate, uncertainty), or None when there is no sign change."""
    h = pre - g
    idx = np.flatnonzero((g > 0.0) & (h <= 0.0))
    if idx.size == 0:
        return None
    e = int(idx[0]) if is_call else int(idx[-1])
    c = e - 1 if is_call else e + 1  # its continuation neighbour
    if not (0 <= c < s.size) or not h[c] > 0.0:
        return None
    s0, s1, h0, h1 = float(s[c]), float(s[e]), float(h[c]), float(h[e])
    est = s0 + (s1 - s0) * h0 / (h0 - h1)
    width = abs(s1 - s0)
    f = c - 1 if is_call else c + 1
    unc = width
    if 0 <= f < s.size:
        coef = np.polyfit(np.array([s[f], s0, s1]) - est, np.array([h[f], h0, h1]), 2)
        real = [abs(float(z.real)) for z in np.roots(coef)
                if abs(z.imag) < 1e-12 and abs(z.real) <= width]  # fmt: skip
        if real:
            unc = min(real)
    return s1, est, unc


def _subgrid_end(si: FloatArray, gap: FloatArray, e: int, d: int) -> tuple[float, float]:
    """Free boundary near exercised node e whose continuation neighbour is e + d (d = +-1).

    Smooth pasting makes V - g ~ (Gamma/2)(S - S*)^2 near S*, so sqrt(V - g) is close to linear:
    the line through the next two continuation nodes is extrapolated to zero. The estimate is
    kept inside the two-cell range [S_{e-d}, S_{e+d}]: the discrete LCP can place the last
    exercised node on either side of the true boundary. Phase 2D measured this choice against
    an independent integral-equation boundary (docs/phase2/boundary.md): clamping to the
    one-cell bracket was 2.4x worse in median. The uncertainty is |estimate - estimate linear in
    V - g| (the linear one is biased toward continuation, so this is conservative), capped at
    the two-cell width. Returns (nan, width) when no estimate exists."""
    c1, c2, o = e + d, e + 2 * d, e - d
    if not (0 <= c1 < si.size):
        return math.nan, math.nan
    far = float(si[o]) if 0 <= o < si.size else float(si[e])
    lo_b, hi_b = sorted((far, float(si[c1])))
    width = hi_b - lo_b
    if not (0 <= c2 < si.size) or not (gap[c1] > 0.0 and gap[c2] > gap[c1]):
        return math.nan, width
    s1, s2 = float(si[c1]), float(si[c2])
    y1, y2 = math.sqrt(float(gap[c1])), math.sqrt(float(gap[c2]))
    est_sqrt = s1 - y1 * (s2 - s1) / (y2 - y1)
    est_lin = s1 - float(gap[c1]) * (s2 - s1) / float(gap[c2] - gap[c1])
    est = min(max(est_sqrt, lo_b), hi_b)
    unc = min(abs(est - est_lin), width)
    return est, unc


def _exercised_at_jump(V_post: FloatArray, x: FloatArray, K: float, is_call: bool) -> int:
    """Interior nodes where the cum-dividend obstacle binds strictly (exercise at t_d-)."""
    g = _payoff(x, K, is_call)[1:-1]
    v = V_post[1:-1]
    return int(np.sum((g > 0.0) & (np.abs(v - g) <= 64 * EPS * np.maximum(g, 1.0))))


def solve(
    grid: Grid, K: float, T: float, r: float, q: float, sigma: float, is_call: bool,
    american: bool, cfg: FDConfig, want_boundary: bool = False,
    dividends: tuple[tuple[float, float], ...] = (),
    seg_counts: tuple[int, ...] | None = None,
    fixed_steps: tuple[tuple[tuple[float, float], ...], ...] | None = None,
) -> tuple[Solution | None, str | None, PricingStatus, dict[str, object]]:  # fmt: skip
    """March from tau = 0 to tau = T. ``dividends`` are (tau_d, amount) with 0 < tau_d < T.
    Returns (solution, reason, status, grid diagnostics). Every input is validated before
    arithmetic or allocation; failures are statuses, never exceptions."""
    div_taus = [d[0] for d in dividends]
    if not (math.isfinite(T) and T > 0.0) or any(not 0.0 < t < T for t in div_taus):
        return None, "time to expiry or ex-date levels invalid", PricingStatus.INVALID_GRID, {}
    if seg_counts is not None and len(seg_counts) != len(div_taus) + 1:
        return None, "frozen schedule does not match the dividends", PricingStatus.INVALID_GRID, {}
    marks = [0.0, *sorted(div_taus), T]
    order = sorted(range(len(div_taus)), key=lambda i: div_taus[i])
    adaptive = cfg.time_grid == "adaptive" and fixed_steps is None
    if fixed_steps is not None:
        # frozen per-segment step fractions (adaptive repricing): rescale to the segment lengths
        if len(fixed_steps) != len(marks) - 1:
            return None, "frozen steps do not match the segments", PricingStatus.INVALID_GRID, {}
        steps, jumps = [], {}
        for seg, (a, b) in enumerate(itertools.pairwise(marks)):
            steps += [(f * (b - a), th) for f, th in fixed_steps[seg]]
            if seg < len(order):
                jumps[len(steps) - 1] = order[seg]
        counts = tuple(len(fs) for fs in fixed_steps)
    elif adaptive:
        k0 = min(cfg.adaptive_dt0_rel * T, marks[1] - marks[0])
        steps = [(k0, 1.0)]  # start-up: the first steps are backward Euler (see below)
        jumps = {0: order[0]} if (len(marks) > 2 and k0 >= marks[1] - 1e-15 * T) else {}
        counts = ()
    else:
        steps, jumps, counts = _schedule(T, cfg, div_taus, seg_counts)
    k_max = max(kk for kk, _ in steps) if not adaptive else T
    if not (k_max > 0.0 and math.isfinite(k_max)):
        return None, "time step not positive and finite", PricingStatus.INVALID_GRID, {}
    if grid.size * len(steps) > MAX_WORK:
        why = f"work {grid.size * len(steps):.3g} node-steps above {MAX_WORK:.3g}"
        return None, why, PricingStatus.INVALID_GRID, {}
    op = operator(r, q, sigma, grid.h, cfg.convection)
    diag: dict[str, object] = {"convection_used": op.scheme, "segment_steps": counts}
    issue = operator_issue(op, k_max)
    if issue is not None:
        return None, issue, PricingStatus.INVALID_GRID, diag
    if adaptive:  # the selector never exceeds the dominance limit; check the worst case now
        checks = {(kk, th): check_m_matrix(op, th, kk) for kk, th in set(steps)}
        k_dom = (0.9 / abs(r)) if r < 0.0 else math.inf  # margin 1 + theta k r > 0.1
    else:
        checks = {(kk, th): check_m_matrix(op, th, kk) for kk, th in set(steps)}
        k_dom = math.inf
    worst = min(checks.values(), key=lambda c: c.dominance_margin)
    diag["m_matrix"] = worst.ok
    diag["m_matrix_margin"] = worst.dominance_margin
    cn_explicit = [1.0 + (1.0 - th) * kk * op.diag for kk, th in set(steps) if th < 1.0]
    #: CN's explicit part I + (1 - theta) k L_h is a non-negative matrix (monotone) iff its
    #: off-diagonals are >= 0 (they are, once the Z-pattern holds) and this diagonal is >= 0.
    #: When it is not, positivity is not guaranteed and the output guard below applies.
    diag["cn_explicit_diag_min"] = min(cn_explicit) if cn_explicit else None
    diag["cn_explicit_monotone"] = (min(cn_explicit) >= 0.0) if cn_explicit else True
    # The implicit operator must be a (sufficient-condition) M-matrix for *every* contract:
    # for American exercise it is the policy-iteration assumption, and for European pricing it
    # is what makes the implicit solve positivity-preserving (audit 1D-2, finding 2).
    if not worst.ok:
        return None, worst.reason, PricingStatus.INVALID_GRID, diag
    x = grid.x()
    s = np.exp(x)
    c_full = _payoff(x, K, is_call)
    V = _initial(grid, K, is_call)
    n = grid.size
    ni = n - 2  # interior unknowns 1..n-2
    c = c_full[1:-1]
    stats = SolveStats()
    cap = cfg.pi_max_iter if cfg.pi_max_iter is not None else ni + 2
    n_steps = len(steps)
    del n_steps
    rec: dict[str, list[float]] | None = None
    if want_boundary and american:
        rec = {key: [] for key in ("lo", "hi", "crit", "n_ex", "n_tie", "segs", "kind", "t",
                                   "lo_i", "hi_i", "lo_u", "hi_u")}  # fmt: skip
    if not adaptive:
        taus = np.cumsum([kk for kk, _ in steps])
        for m_, d_ in jumps.items():  # make the ex-date levels exact (no cumulative rounding)
            taus[m_] = dividends[d_][0]
        bc_lo_all, bc_hi_all = _boundary_values(s[0], s[-1], K, taus, r, q, sigma, is_call,
                                                american, dividends)  # fmt: skip
    tau = 0.0
    prev = V.copy()
    policy: BoolArray | None = None  # True = continuation
    seg = 0  # adaptive: current segment index; steps taken in it
    seg_steps = 0
    seg_fracs: list[list[tuple[float, float]]] = [[] for _ in range(len(marks) - 1)]
    m = -1
    while m + 1 < len(steps):
        m += 1
        kk, th = steps[m]
        tau_new = tau + kk
        if adaptive:
            if (kk, th) not in checks:
                checks[(kk, th)] = check_m_matrix(op, th, kk)
                if not checks[(kk, th)].ok:
                    return None, checks[(kk, th)].reason, PricingStatus.INVALID_GRID, diag
            seg_fracs[seg].append((kk / (marks[seg + 1] - marks[seg]), th))
            seg_steps += 1
            bl, bh = _boundary_values(s[0], s[-1], K, np.array([tau_new]), r, q, sigma, is_call,
                                      american, dividends)  # fmt: skip
            bc_lo_all_m, bc_hi_all_m = float(bl[0]), float(bh[0])
        a_l, a_d, a_u = -th * kk * op.lower, 1.0 - th * kk * op.diag, -th * kk * op.upper
        e_l, e_d, e_u = (
            (1 - th) * kk * op.lower,
            1.0 + (1 - th) * kk * op.diag,
            (1 - th) * kk * op.upper,
        )
        if adaptive:
            bc_lo, bc_hi = bc_lo_all_m, bc_hi_all_m
        else:
            bc_lo, bc_hi = float(bc_lo_all[m]), float(bc_hi_all[m])
        rhs = e_d * V[1:-1] + e_l * V[:-2] + e_u * V[2:]
        rhs[0] -= a_l * bc_lo
        rhs[-1] -= a_u * bc_hi
        prev = V
        if not american:
            dl = np.full(ni - 1, a_l)
            dd = np.full(ni, a_d)
            du = np.full(ni - 1, a_u)
            try:
                xi = _gtsv(dl, dd, du, rhs)
            except np.linalg.LinAlgError as exc:
                return None, str(exc), PricingStatus.NUMERICAL_FAILURE, diag
        else:
            # Policy iteration (RW Algorithm 2.1). Policy True = continuation row of A,
            # False = exercise row x_i = c_i; ties go to continuation (RW (2.4)). Stop when the
            # policy of the new iterate equals the policy that produced it: then x solves the
            # LCP exactly (up to the linear solve). `its` counts linear solves.
            #
            # Floating-point tie rule: RW's theorem is in exact arithmetic. Where both
            # (A x - b)_i and (x - c)_i are at rounding level (e.g. far out of the money, c = 0,
            # x ~ 0) the exact comparison can alternate forever. A comparison within the
            # rounding bound of the residual, tol_i = 16 eps (|A||x| + |b|)_i, is treated as a
            # tie and so as continuation, as in (2.4). A second stopping rule (the iterate is
            # stationary to rounding) is counted separately in the diagnostics.
            xi = np.maximum(V[1:-1], c)  # warm start from the previous time level
            used: BoolArray | None = None
            its = 0
            converged = False
            while True:
                res = _tridiag_matvec(a_l, a_d, a_u, xi) - rhs
                tol = 16.0 * EPS * (_tridiag_matvec(abs(a_l), abs(a_d), abs(a_u), np.abs(xi))
                                    + np.abs(rhs))  # fmt: skip
                pol = res <= xi - c + tol
                if used is not None and np.array_equal(pol, used):
                    converged = True
                    break
                if its >= cap:
                    break
                ex = ~pol
                dd = np.where(ex, 1.0, a_d)
                dl = np.where(ex[1:], 0.0, a_l)
                du = np.where(ex[:-1], 0.0, a_u)
                try:
                    x_new = _gtsv(dl, dd, du, np.where(ex, c, rhs))
                except np.linalg.LinAlgError as exc:
                    return None, str(exc), PricingStatus.NUMERICAL_FAILURE, diag
                its += 1
                stationary = bool(np.all(np.abs(x_new - xi) <= 4.0 * EPS * np.abs(x_new) + TINY))
                xi = x_new
                used = pol
                if stationary and its > 1:
                    converged = True
                    stats.stationary_stops += 1
                    break
            # Independent acceptance test (audit 1D-2, finding 4): whatever rule stopped the
            # iteration, the final iterate must satisfy, componentwise and scaling-aware,
            #   primal feasibility  x - c >= -tol,  dual feasibility  A x - b >= -tol,
            #   complementarity     |min(A x - b, x - c)| <= tol,
            # tol_i = 64 eps ((|A||x|)_i + |b_i| + |c_i|): the rounding bound of the residual of
            # a backward-stable tridiagonal solve (looser than the 16 eps policy tie, so an
            # unchanged policy always passes; a stationary stop must earn it).
            res = _tridiag_matvec(a_l, a_d, a_u, xi) - rhs
            gap = xi - c
            acc = 64.0 * EPS * (_tridiag_matvec(abs(a_l), abs(a_d), abs(a_u), np.abs(xi))
                                + np.abs(rhs) + np.abs(c)) + TINY  # fmt: skip
            primal = float(np.max(-gap / acc))
            dual = float(np.max(-res / acc))
            compl = float(np.max(np.abs(np.minimum(res, gap)) / acc))
            stats.lcp_primal_violation_max = max(stats.lcp_primal_violation_max, primal)
            stats.lcp_dual_violation_max = max(stats.lcp_dual_violation_max, dual)
            stats.lcp_scaled_residual_max = max(stats.lcp_scaled_residual_max, compl)
            if converged and max(primal, dual, compl) > 1.0:
                converged = False
                stats.acceptance_failures += 1
            if not converged:
                stats.not_converged_steps += 1
            policy = used
            stats.lcp_solves += 1
            stats.pi_iterations_total += its
            stats.pi_iterations_max = max(stats.pi_iterations_max, its)
            comp = np.minimum(res, gap)
            scale = max(1.0, float(np.max(np.abs(rhs))))
            stats.complementarity_residual_max = max(
                stats.complementarity_residual_max, float(np.max(np.abs(comp))) / scale
            )
            if rec is not None and policy is not None:
                tol = cfg.tie_rel_tol * np.maximum(np.abs(xi), c)
                exer = (~policy) & (c > 0.0) & (np.abs(res) > tol)
                tie = (c > 0.0) & ~exer & (np.abs(xi - c) <= tol)
                runs = _runs(exer)
                si = s[1:-1]
                lo_v = hi_v = crit_v = math.nan
                lo_i = hi_i = lo_u = hi_u = math.nan
                kind_v = 0.0
                if runs:
                    lo_v, hi_v = float(si[runs[0][0]]), float(si[runs[-1][1]])
                    gap_ = xi - c
                    if runs[0][0] > 0:  # a continuation region below the exercise run
                        lo_i, lo_u = _subgrid_end(si, gap_, runs[0][0], -1)
                    if runs[-1][1] < ni - 1:  # a continuation region above it
                        hi_i, hi_u = _subgrid_end(si, gap_, runs[-1][1], +1)
                    crit_v = lo_v if is_call else hi_v
                    if len(runs) > 1:
                        kind = RegionKind.MULTIPLE_SEGMENTS
                    else:
                        a0, b0 = runs[0]
                        bottom, top = a0 == 0, b0 == ni - 1
                        kind = (RegionKind.ALL_NODES if bottom and top else RegionKind.LOWER_TAIL
                                if bottom else RegionKind.UPPER_TAIL if top
                                else RegionKind.BOUNDED_INTERVAL)  # fmt: skip
                    kind_v = float(kind)
                for key, val in (("t", T - tau_new), ("n_ex", float(exer.sum())),
                                 ("n_tie", float(tie.sum())), ("segs", float(len(runs))),
                                 ("lo", lo_v), ("hi", hi_v), ("crit", crit_v),
                                 ("kind", kind_v), ("lo_i", lo_i), ("hi_i", hi_i),
                                 ("lo_u", lo_u), ("hi_u", hi_u)):  # fmt: skip
                    rec[key].append(val)
        V_old = V
        V = np.concatenate(([bc_lo], xi, [bc_hi]))
        tau = tau_new
        if m in jumps:
            tau_d, amount = dividends[jumps[m]]
            tau = tau_d
            later = tuple(d for d in dividends if d[0] < tau_d)
            pre_l: list[FloatArray] = []
            V = _apply_dividend(V, x, s, amount, tau_d, K, r, q, sigma, is_call, american, later,
                                cfg.dividend_interpolation, pre_out=pre_l)  # fmt: skip
            bound = NEG_TOL_REL * max(math.exp(grid.x0), K)
            stats.jump_min_value = min(stats.jump_min_value, float(np.min(V)))
            stats.jump_negative_nodes_rounding += int(np.sum((V < 0.0) & (-bound <= V)))
            stats.jump_negative_nodes_material += int(np.sum(-bound > V))
            if american:
                stats.dividend_exercise_nodes.append(_exercised_at_jump(V, x, K, is_call))
                db = _dividend_boundary(pre_l[0][1:-1], s[1:-1], _payoff(x, K, is_call)[1:-1],
                                        is_call)  # fmt: skip
                if db is not None:
                    stats.dividend_exercise_boundary.append((T - tau_d, *db))
        if not np.all(np.isfinite(xi)):
            return None, "non-finite grid values", PricingStatus.NUMERICAL_FAILURE, diag
        if adaptive and tau < T * (1.0 - 1e-14):
            # Forsyth & Vetzal (2002) eq. (10.1); D = adaptive_scale * K. A jump at this level
            # restarts the segment (Rannacher start-up again: BE steps first).
            if m in jumps:
                seg, seg_steps = seg + 1, 0
            if m in jumps:
                k_next = cfg.adaptive_dt0_rel * T
            else:
                Dsc = cfg.adaptive_scale * K
                scale_v = np.maximum(Dsc, np.maximum(np.abs(V[1:-1]), np.abs(V_old[1:-1])))
                dv = np.abs(V[1:-1] - V_old[1:-1])
                # nodes with dv = 0 impose no limit (inf); the min over nodes is finite or inf,
                # and inf is clamped below to the remaining time
                with np.errstate(divide="ignore", over="ignore"):
                    k_next = float(np.min(cfg.adaptive_dnorm * scale_v / dv)) * kk
            k_next = min(k_next, k_dom, T - tau)
            end = marks[seg + 1]
            land = False
            if tau + k_next >= end - 1e-12 * T:
                k_next, land = end - tau, True
            th_next = 1.0 if (cfg.scheme is TimeScheme.BACKWARD_EULER
                              or seg_steps < cfg.rannacher_half_steps) else 0.5  # fmt: skip
            if not (k_next > 0.0 and math.isfinite(k_next)):
                return None, "adaptive step not positive", PricingStatus.NUMERICAL_FAILURE, diag
            steps.append((k_next, th_next))
            if land and seg < len(order):
                jumps[len(steps) - 1] = order[seg]
            if len(steps) > MAX_TIME_STEPS:
                why = "adaptive selector exceeded the step limit"
                return None, why, PricingStatus.INVALID_GRID, diag
    raw: dict[str, FloatArray] | None = None
    if rec is not None:
        raw = {key: np.asarray(val, dtype=np.float64) for key, val in rec.items()}
    if adaptive:
        counts = tuple(len(f) for f in seg_fracs)
        diag["adaptive_steps"] = len(steps)
    sol = Solution(V, prev, stats, raw, counts)
    sol.step_fractions = tuple(tuple(f) for f in seg_fracs) if adaptive else None
    if stats.not_converged_steps:
        why = (f"policy iteration not accepted at {stats.not_converged_steps} steps "
               f"({stats.acceptance_failures} failed the residual test, "
               "the others hit the cap)")  # fmt: skip
        return sol, why, PricingStatus.NOT_CONVERGED, diag
    return sol, None, PricingStatus.OK, diag


def dividends_for(
    T: float, cash: tuple[CashDividend, ...]
) -> tuple[tuple[tuple[float, float], ...], int]:
    """(tau_d, amount) for ex-dates inside (0, T) with positive amounts, and how many were
    ignored (ex-date at or after expiry, or zero amount; ADR-0014 item 3)."""
    used = tuple((T - d.time, d.amount) for d in cash if d.time < T and d.amount > 0.0)
    return used, len(cash) - len(used)


def spot_greeks(grid: Grid, V: FloatArray, S: float) -> tuple[float, float, float, float]:
    """Value, delta, gamma and V_xx at the spot node (central differences in x)."""
    j = grid.spot_index
    h = grid.h
    vx = (V[j + 1] - V[j - 1]) / (2.0 * h)
    vxx = (V[j + 1] - 2.0 * V[j] + V[j - 1]) / (h * h)
    return float(V[j]), float(vx / S), float((vxx - vx) / (S * S)), float(vxx)


#: Minimum step count for the "auto" -> "graded" resolution: graded gamma is erratic below about
#: 200 steps (docs/phase2/time-stepping.md, finding T-6).
AUTO_GRADED_MIN_STEPS: Final = 200


def no_exercise_identity(is_call: bool, r: float, q: float) -> bool:
    """Early exercise is never optimal without cash dividends: call if q <= min(r, 0), put if
    r <= min(q, 0). Call, S >= K: S e^{-qT} - K e^{-rT} >= S - K because
    S (e^{-qT} - 1) >= K (e^{-rT} - 1) when q <= 0 and q <= r (and S < K is worthless to
    exercise); the put case is symmetric. So the European value dominates immediate exercise at
    every date and the American value equals the European one (Merton 1973 for r >= 0, q = 0)."""
    return (q <= min(r, 0.0)) if is_call else (r <= min(q, 0.0))


def _with_diagnostics(res: ContractPrice, contract: VanillaContract | None = None,
                      **extra: object) -> ContractPrice:  # fmt: skip
    return replace(res, contract=contract or res.contract,
                   diagnostics={**dict(res.diagnostics), **extra})  # fmt: skip


class FDEngine:
    """Finite-difference BSM engine implementing :class:`amopt.pricing.contracts.Pricer`."""

    name = "fd_bsm"

    def __init__(self, config: FDConfig | None = None) -> None:
        self.config = config or FDConfig()

    def price(self, contract: VanillaContract, state: MarketState) -> ContractPrice:
        cfg = self.config
        S, K, T = state.spot, contract.strike, contract.maturity
        r, q, v = state.rate, state.dividend_yield, state.volatility
        call, american = contract.is_call, contract.exercise is ExerciseStyle.AMERICAN
        if cfg.time_grid == "auto":
            applied, _ = dividends_for(T, state.cash_dividends) if T > 0 else ((), 0)
            graded = (american and not applied and cfg.time_steps >= AUTO_GRADED_MIN_STEPS
                      and cfg.scheme is TimeScheme.CRANK_NICOLSON)  # fmt: skip
            resolved = "graded" if graded else "uniform"
            res = FDEngine(replace(cfg, time_grid=resolved)).price(contract, state)
            return _with_diagnostics(res, time_grid_requested="auto", time_grid=resolved)

        def result(value: float, status: PricingStatus, **d: object) -> ContractPrice:
            greeks = d.pop("_greeks", None)
            return ContractPrice(value=value, status=status, engine=self.name,
                                 contract=contract, state=state,
                                 greeks=greeks,  # type: ignore[arg-type]
                                 diagnostics=d)  # fmt: skip

        ref = bsm_price(S, K, T, r, q, v, is_call=call)
        regime = int(ref.regime)
        if regime == Regime.OUT_OF_DOMAIN:
            return result(math.nan, PricingStatus.OUT_OF_DOMAIN, input_issues=int(ref.input_issues))
        if regime == Regime.EXPIRY:
            return result(contract.payoff(S), PricingStatus.OK, regime="expiry")
        divs, ignored = dividends_for(T, state.cash_dividends)
        if regime in (Regime.ZERO_VOL, Regime.ZERO_SPOT):
            label = "zero_vol" if regime == Regime.ZERO_VOL else "zero_spot"
            if divs:
                why0 = "cash dividends with sigma = 0 or S = 0 not implemented"
                return result(math.nan, PricingStatus.UNSUPPORTED, reason=why0)
            if not american:
                return result(float(ref.price), PricingStatus.OK, regime=label)
            cont = continuous_american(S, K, T, r, q, is_call=call)
            return result(cont.value, PricingStatus.OK, regime=label,
                          continuous_time_tau=cont.tau)  # fmt: skip

        if (american and not divs and cfg.no_exercise_identity and not cfg.boundary
                and no_exercise_identity(call, r, q)):  # fmt: skip
            right = "call" if call else "put"
            eu_res = self.price(VanillaContract.of(right, "european", K, T), state)
            why_id = "call with q <= min(r, 0)" if call else "put with r <= min(q, 0)"
            return _with_diagnostics(
                eu_res, contract, exercise_policy="no_early_exercise_identity",
                identity_condition=f"{why_id}, no cash dividends: American = European",
                early_exercise_premium=0.0, fd_european=eu_res.value,
            )  # fmt: skip
        div_total = sum(a for _, a in divs)
        grid, why = build_grid(S, K, T, r, q, v, cfg, div_total)
        if grid is None:
            return result(math.nan, PricingStatus.INVALID_GRID, reason=why)
        sol, why, st, gdiag = solve(grid, K, T, r, q, v, call, american, cfg, cfg.boundary, divs)
        diag: dict[str, object] = {
            "nodes": grid.size,
            "log_step": grid.h,
            "time_steps": cfg.time_steps,
            "scheme": cfg.scheme.value,
            "rannacher_half_steps": cfg.rannacher_half_steps
            if cfg.scheme is TimeScheme.CRANK_NICOLSON else 0,
            "strike_on_node": grid.strike_on_node,
            "s_min": math.exp(grid.x0 + grid.j_lo * grid.h),
            "s_max": math.exp(grid.x0 + grid.j_hi * grid.h),
            "cash_dividends_applied": len(divs),
            "cash_dividends_ignored": ignored,
            **gdiag,
        }  # fmt: skip
        if sol is None:
            return result(math.nan, st, reason=why, **diag)
        value, delta, gamma, _ = spot_greeks(grid, sol.values, S)
        # Output guard (audit 1D-2, findings 2-3): a non-finite or materially negative price is
        # never returned as OK, and it is not clipped either.
        neg_tol = NEG_TOL_REL * max(S, K)
        warnings: list[str] = []
        diag["rounding_bound"] = neg_tol
        diag["min_grid_value"] = float(np.min(sol.values))
        diag["negative_grid_nodes_rounding"] = int(
            np.sum((sol.values < 0.0) & (sol.values >= -neg_tol)))  # fmt: skip
        diag["negative_grid_nodes"] = int(np.sum(sol.values < -neg_tol))  # material
        if divs:
            st_ = sol.stats
            diag["dividend_jump_min_value"] = st_.jump_min_value
            diag["dividend_jump_negative_nodes_rounding"] = st_.jump_negative_nodes_rounding
            diag["dividend_jump_negative_nodes_material"] = st_.jump_negative_nodes_material
            if st_.jump_negative_nodes_material:
                warnings.append(
                    f"dividend-jump interpolation undershoot: {st_.jump_negative_nodes_material} "
                    f"grid values below -{neg_tol:.2g} (min {st_.jump_min_value:.3g}); not clipped"
                )
        if diag["negative_grid_nodes"]:
            warnings.append(f"{diag['negative_grid_nodes']} final grid values materially negative")
        diag["warnings"] = warnings
        if not math.isfinite(value):
            return result(math.nan, PricingStatus.NUMERICAL_FAILURE,
                          reason="non-finite price", **diag)  # fmt: skip
        sign = classify_sign(value, neg_tol)
        diag["price_sign_class"] = sign
        if sign == "negative_material":
            mono = (
                "" if diag.get("cn_explicit_monotone", True) else " (CN explicit part not monotone)"
            )
            return result(value, PricingStatus.NUMERICAL_FAILURE,
                          reason=f"negative price {value:.3g}{mono}", **diag)  # fmt: skip
        if sign == "negative_rounding":
            return result(value, PricingStatus.ROUNDING_NEGATIVE,
                          reason=(f"price {value:.3g} is negative within its rounding bound "
                                  f"{neg_tol:.2g}: true value is below resolution"),
                          **diag)  # fmt: skip
        if not divs:
            diag["bsm_european"] = float(ref.price)
        if american:
            diag.update({
                "pi_iterations_total": sol.stats.pi_iterations_total,
                "pi_iterations_max": sol.stats.pi_iterations_max,
                "pi_iterations_mean": sol.stats.pi_iterations_total / max(1, sol.stats.lcp_solves),
                "complementarity_residual_max": sol.stats.complementarity_residual_max,
                "pi_stationary_stops": sol.stats.stationary_stops,
                "lcp_primal_violation_max": sol.stats.lcp_primal_violation_max,
                "lcp_dual_violation_max": sol.stats.lcp_dual_violation_max,
                "lcp_scaled_residual_max": sol.stats.lcp_scaled_residual_max,
                "lcp_acceptance_failures": sol.stats.acceptance_failures,
                "dividend_exercise_nodes": list(sol.stats.dividend_exercise_nodes),
                "dividend_exercise_boundary": list(sol.stats.dividend_exercise_boundary),
            })  # fmt: skip
            if cfg.european_twin:
                eu, _, _, _ = solve(grid, K, T, r, q, v, call, False, cfg, False, divs,
                                    sol.counts, sol.step_fractions)  # fmt: skip
                if eu is not None:
                    e = float(eu.values[grid.spot_index])
                    diag["fd_european"] = e
                    eep = value - e
                    diag["early_exercise_premium"] = eep
                    # American >= European on the same grid (comparison principle for the
                    # M-matrix LCP): a rounding-level negative premium is recorded as such; a
                    # material one is a defect, so the price is not accepted.
                    eep_class = classify_sign(eep, neg_tol)
                    diag["early_exercise_premium_class"] = eep_class
                    if eep_class == "negative_material":
                        return result(value, PricingStatus.NUMERICAL_FAILURE,
                                      reason=f"American below European by {-eep:.3g}",
                                      **diag)  # fmt: skip
            if cfg.boundary and sol.boundary_raw is not None:
                diag["boundary"] = _to_boundary(sol.boundary_raw, call, r, q)
        if st is not PricingStatus.OK:
            return result(value, st, reason=why, **diag)
        if cfg.greeks:
            greeks, avail, extra = self._greeks(grid, sol, contract, state, value, delta, gamma)
            diag["_greeks"] = greeks
            diag["greek_availability"] = avail
            diag.update(extra)
        return result(value, PricingStatus.OK, regime="grid", **diag)

    def _reprice(self, grid: Grid, K: float, T: float, r: float, q: float, v: float,
                 call: bool, am: bool, divs: tuple[tuple[float, float], ...],
                 counts: tuple[int, ...],
                 fixed: tuple[tuple[tuple[float, float], ...], ...] | None = None
                 ) -> tuple[float, str]:  # fmt: skip
        """Reprice on the frozen x grid with the frozen steps per segment: only k, the
        coefficients and the given dividend levels change."""
        if not (math.isfinite(v) and v > 0.0 and math.isfinite(T) and T > 0.0):
            return math.nan, "unavailable: bumped sigma or T not positive"
        sol, why, st, _ = solve(grid, K, T, r, q, v, call, am, self.config, False, divs,
                                counts if fixed is None else None, fixed)  # fmt: skip
        if sol is None or st is not PricingStatus.OK:
            return math.nan, f"unavailable: {why}"
        val = float(sol.values[grid.spot_index])
        if not math.isfinite(val):
            return math.nan, "unavailable: non-finite repriced value"
        return val, "ok"

    @staticmethod
    def _shifted(T: float, cash: tuple[CashDividend, ...], shift: float
                 ) -> tuple[tuple[tuple[float, float], ...] | None, str]:  # fmt: skip
        """Dividend levels when the valuation date moves by ``shift`` (years) with the calendar
        expiry and ex-dates fixed: remaining maturity T - shift and remaining ex-date times
        t_i - shift, so each tau_i = T - t_i is unchanged. None if the shift crosses an
        ex-date (t_i <= shift) or expiry."""
        if not T - shift > 0.0:
            return None, "bump crosses expiry"
        live = [d for d in cash if d.time < T and d.amount > 0.0]
        if any(d.time - shift <= 0.0 for d in live):
            return None, "bump crosses an ex-dividend date"
        return tuple((T - d.time, d.amount) for d in live), "ok"

    def _greeks(
        self, grid: Grid, sol: Solution, contract: VanillaContract, state: MarketState,
        value: float, delta: float, gamma: float,
    ) -> tuple[GreekSet, dict[str, str], dict[str, object]]:  # fmt: skip
        cfg = self.config
        S, K, T = state.spot, contract.strike, contract.maturity
        r, q, v = state.rate, state.dividend_yield, state.volatility
        call, am = contract.is_call, contract.exercise is ExerciseStyle.AMERICAN
        avail: dict[str, str] = {"delta": "ok", "gamma": "ok"}
        cash = state.cash_dividends
        base_divs, _ = dividends_for(T, cash)
        counts = sol.counts

        def central(lo: tuple[float, float, float], hi: tuple[float, float, float],
                    h: float, name: str) -> float:  # fmt: skip
            a, wa = self._reprice(grid, K, lo[0], lo[1], q, lo[2], call, am, base_divs, counts)
            b, wb = self._reprice(grid, K, hi[0], hi[1], q, hi[2], call, am, base_divs, counts)
            if wa != "ok" or wb != "ok":
                avail[name] = wa if wa != "ok" else wb
                return math.nan
            avail[name] = "ok"
            return (b - a) / (2.0 * h)

        # Calendar-time theta (audit 1D-2, finding 1): dV/dt with S fixed, moving the valuation
        # date while the calendar expiry and ex-dates stay put. V(t + s) prices maturity T - s
        # with ex-dates t_i - s (tau_i unchanged). Central difference when neither bump crosses
        # an event; the backward bump never crosses one, so if the forward bump crosses an
        # ex-date the second-order one-sided backward formula (3V(t) - 4V(t-h) + V(t-2h))/(2h)
        # is used (V jumps at an ex-date at fixed S, so a central difference is undefined).
        ht = cfg.theta_bump_rel * T
        vals: dict[float, float] = {0.0: value}
        notes: dict[float, str] = {}
        for sft in (ht, -ht, -2.0 * ht):
            dv, why = self._shifted(T, cash, sft)
            if dv is None:
                vals[sft], notes[sft] = math.nan, why
                continue
            vals[sft], notes[sft] = self._reprice(grid, K, T - sft, r, q, v, call, am, dv, counts)
        if notes[ht] == "ok" and notes[-ht] == "ok":
            theta = (vals[ht] - vals[-ht]) / (2.0 * ht)
            avail["theta"] = "ok (calendar-time central repricing at fixed S, frozen grid)"
        elif (
            notes[ht].startswith("bump crosses") and notes[-ht] == "ok" and notes[-2.0 * ht] == "ok"
        ):
            theta = (3.0 * value - 4.0 * vals[-ht] + vals[-2.0 * ht]) / (2.0 * ht)
            avail["theta"] = f"ok (one-sided backward: forward {notes[ht]})"
        else:
            theta = math.nan
            bad = next(n for n in (notes[ht], notes[-ht], notes[-2.0 * ht]) if n != "ok")
            avail["theta"] = bad if bad.startswith("unavailable") else f"unavailable: {bad}"
        expiry: dict[str, object] = {}
        if base_divs:
            # dV/dT with the ex-dates fixed relative to valuation: an expiry sensitivity, not
            # theta (it moves the ex-dates relative to expiry). Diagnostic only.
            a, wa = self._reprice(grid, K, T - ht, r, q, v, call, am,
                                  dividends_for(T - ht, cash)[0], counts)  # fmt: skip
            b, wb = self._reprice(grid, K, T + ht, r, q, v, call, am,
                                  dividends_for(T + ht, cash)[0], counts)  # fmt: skip
            same = (
                len(dividends_for(T - ht, cash)[0])
                == len(base_divs)
                == len(dividends_for(T + ht, cash)[0])
            )
            expiry["expiry_sensitivity_dV_dT"] = (
                (b - a) / (2.0 * ht) if wa == wb == "ok" and same else math.nan)  # fmt: skip
        hv = cfg.vega_bump_rel * v
        vega = central((T, r, v - hv), (T, r, v + hv), hv, "vega")
        hr = cfg.rho_bump_abs
        rho = central((T, r - hr, v), (T, r + hr, v), hr, "rho")
        op = operator(r, q, v, grid.h, cfg.convection)
        j, Vg = grid.spot_index, sol.values
        lv = op.lower * Vg[j - 1] + op.diag * Vg[j] + op.upper * Vg[j + 1]
        g = max(S - K, 0.0) if call else max(K - S, 0.0)
        exercised = am and g > 0.0 and abs(value - g) <= cfg.tie_rel_tol * max(g, 1.0)
        # dV/dt = -V_tau = -(L_h V) in the continuation region; 0 at an exercised spot.
        extra: dict[str, object] = {
            **expiry,
            "theta_operator": 0.0 if exercised else -float(lv),
            # one-sided difference over the last time step (first order in k)
            "theta_last_step": float((sol.prev_values[j] - Vg[j]) / (T / cfg.time_steps)),
        }
        greeks = GreekSet(delta=delta, gamma=gamma, vega=vega, theta=theta, rho=rho,
                          method=("fd_bsm: delta/gamma central differences at the spot node; "
                                  "theta calendar-time repricing; vega/rho bump-reprice "
                                  "(all on the frozen grid)"))  # fmt: skip
        return greeks, avail, extra


def _to_boundary(raw: dict[str, FloatArray], is_call: bool, r: float, q: float) -> ExerciseBoundary:
    kind = raw["kind"].astype(np.int8)
    return ExerciseBoundary(
        times=raw["t"].astype(np.float64),
        critical_spot=raw["crit"],
        exercised_nodes=raw["n_ex"].astype(np.int64),
        tie_nodes=raw["n_tie"].astype(np.int64),
        disconnected_dates=int((kind == RegionKind.MULTIPLE_SEGMENTS).sum()),
        exercise_lower=raw["lo"],
        exercise_upper=raw["hi"],
        segments=raw["segs"].astype(np.int64),
        region_kind=kind,
        bounded_interval_dates=int((kind == RegionKind.BOUNDED_INTERVAL).sum()),
        double_continuation_expected=double_continuation_expected(is_call, r, q),
        exercise_lower_interp=raw["lo_i"],
        exercise_upper_interp=raw["hi_i"],
        interp_uncertainty_lower=raw["lo_u"],
        interp_uncertainty_upper=raw["hi_u"],
    )


def fd_price(contract: VanillaContract, state: MarketState, config: FDConfig | None = None
             ) -> ContractPrice:  # fmt: skip
    return FDEngine(config).price(contract, state)


__all__ = [
    "Convection",
    "FDConfig",
    "FDEngine",
    "Grid",
    "MMatrixCheck",
    "TimeScheme",
    "build_grid",
    "check_m_matrix",
    "fd_price",
    "operator",
    "solve",
]
