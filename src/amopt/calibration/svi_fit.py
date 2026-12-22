"""Raw SVI slice calibration, SSVI surface calibration and simple benchmarks (Phase 5E).

All fits minimise the tolerance-scaled IV residuals of :mod:`amopt.calibration.objectives`
with ``scipy.optimize.least_squares`` (trust-region reflective, box bounds), from several
starting points (a coarse multi-start in place of a global search), and report runtime,
iterations, success and the arbitrage diagnostics of the result.

Constraint modes (to report the trade-off the constraints introduce):

* raw SVI ``mode="free"``: only the parameter box (b >= 0, |rho| < 1, sigma > 0) and
  a + b sigma sqrt(1 - rho^2) >= 0;
  ``mode="penalised"``: adds the analytic wing conditions b(1 + |rho|) <= 2 (box), a penalty on
  negative g(k) over a grid, and (when ``previous`` is given) a penalty on crossedness with the
  previous slice, following the recipe of Gatheral-Jacquier Section 5.2 ("minimising squared
  errors plus a large penalty for crossing"). Grid penalties remove violations on the grid
  only; they are not a proof;
* SSVI ``constrained=True``: the analytic Corollary 4.1 sufficient conditions are imposed by
  reparametrisation (theta_i increasing, eta(1 + |rho|) <= 2 for power_mod with gamma in
  (0, 1/2], lambda >= (1 + |rho|)/4 for heston), so the fitted surface carries an analytic
  guarantee; ``constrained=False`` drops them (eta > 0, gamma in (0, 1), theta_i > 0 free).

Benchmarks: a flat volatility per expiry (the H2 benchmark of the handover), and a quadratic
polynomial in k for total variance per expiry.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import least_squares

from amopt.calibration.objectives import SliceData
from amopt.volsurface.ssvi import SSVI
from amopt.volsurface.svi import RawSVI, butterfly_report, g_function

__all__ = [
    "FitResult",
    "SSVIFit",
    "fit_flat",
    "fit_quadratic",
    "fit_raw_svi",
    "fit_ssvi",
]

FloatArray = NDArray[np.float64]
PENALTY = 1e3
GRID_PENALTY = 1e5
G_MARGIN = 1e-4  # g must clear this on the penalty grid (covers between-node dips)
W_MARGIN = 1e-6  # total-variance margin over the previous slice on the penalty grid


@dataclass
class FitResult:
    method: str
    T: float
    params: dict[str, float]
    wfun: Callable[[FloatArray], FloatArray]
    success: bool
    cost: float
    nfev: int
    runtime_s: float
    diagnostics: dict[str, float] = field(default_factory=dict)
    message: str = ""  # why the optimiser stopped (reported with every fit, success or not)


def _iv(w: FloatArray, T: float) -> FloatArray:
    return np.sqrt(np.maximum(w, 1e-12) / T)


def _svi_from(x: FloatArray) -> RawSVI:
    return RawSVI(float(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]))


def fit_raw_svi(
    data: SliceData,
    *,
    mode: str = "penalised",
    previous: Callable[[FloatArray], FloatArray] | None = None,
    k_grid: tuple[float, float, int] = (-1.5, 1.5, 401),
    starts: int = 6,
    seed: int = 0,
) -> FitResult:
    if mode not in ("free", "penalised"):
        raise ValueError("mode must be 'free' or 'penalised'")
    if len(data.points) < 5:
        raise ValueError("raw SVI has five parameters: it needs at least 5 quotes per slice")
    k, iv, tol, T = data.k, data.iv, data.tol, data.T
    w_obs = iv * iv * T
    kg = np.linspace(*k_grid)
    w_prev = previous(kg) if previous is not None else None
    t0 = time.perf_counter()

    def resid(x: FloatArray) -> FloatArray:
        a, b, rho, m, s = x
        x_ = k - m
        w = a + b * (rho * x_ + np.sqrt(x_ * x_ + s * s))
        r = (_iv(w, T) - iv) / tol
        extra: list[float] = [PENALTY * max(0.0, -(a + b * s * math.sqrt(1 - rho * rho)))]
        if mode == "penalised":
            extra.append(PENALTY * max(0.0, b * (1 + abs(rho)) - 2.0))  # Lee / d+ wing bound
            xg = kg - m
            sq = np.sqrt(xg * xg + s * s)
            wg = a + b * (rho * xg + sq)
            dw = b * (rho + xg / sq)
            d2 = b * s * s / sq**3
            g = g_function(np.maximum(wg, 1e-12), dw, d2, kg)
            # one residual per grid point with g below a small margin (vector penalty)
            extra.extend(GRID_PENALTY * np.minimum(g - G_MARGIN, 0.0))
            if w_prev is not None:  # calendar: one residual per grid point (vector penalty)
                extra.extend(GRID_PENALTY * np.minimum(wg - w_prev - W_MARGIN, 0.0))
        return np.concatenate([r, np.array(extra)])

    rng = np.random.default_rng(seed)
    wmin, wmax = float(w_obs.min()), float(w_obs.max())
    slope_cap = 2.0 if mode == "penalised" else 10.0  # b(1 + |rho|) <= 2 is penalised
    lo = np.array([-wmax, 1e-6, -0.999, float(k.min()) - 1.0, 1e-4])
    hi = np.array([wmax, slope_cap, 0.999, float(k.max()) + 1.0, 5.0])
    best = None
    seeds: list[FloatArray] = []
    if mode == "penalised":
        # warm start: the fast unconstrained fit, then refine under the penalties
        warm = fit_raw_svi(data, mode="free", starts=starts, seed=seed, k_grid=k_grid)
        seeds.append(np.array([warm.params[n] for n in ("a", "b", "rho", "m", "sigma")]))
        starts = 2
    for i in range(starts + len(seeds)):
        if i < len(seeds):
            res = least_squares(
                resid,
                np.clip(seeds[i], lo + 1e-9, hi - 1e-9),
                bounds=(lo, hi),
                method="trf",
                x_scale="jac",
                max_nfev=2000,
            )
            best = res
            continue
        j = i - len(seeds)  # j == 0: the default start
        x0 = (
            np.array(
                [
                    0.5 * wmin,
                    0.1 + 0.3 * rng.random(),
                    -0.5 + rng.random() * 0.8,
                    float(k[np.argmin(w_obs)]) + 0.1 * rng.standard_normal(),
                    0.05 + 0.3 * rng.random(),
                ]
            )
            if j
            else np.array([0.5 * wmin, 0.2, -0.3, 0.0, 0.2])
        )
        x0 = np.clip(x0, lo + 1e-9, hi - 1e-9)
        res = least_squares(resid, x0, bounds=(lo, hi), method="trf", x_scale="jac", max_nfev=2000)
        if best is None or res.cost < best.cost:
            best = res
    assert best is not None
    p = _svi_from(best.x)
    rep = butterfly_report(p, k_grid[0], k_grid[1], 2001)
    diag = {
        "min_g_grid": rep.min_g,
        "grid_free": float(rep.grid_free),
        "right_wing_ok": float(rep.right_wing_ok),
        "lee_ok": float(rep.lee_ok),
    }
    if previous is not None:
        kk = np.linspace(k_grid[0], k_grid[1], 2001)
        diag["crossedness"] = float(np.max(np.maximum(0.0, previous(kk) - p.w(kk))))
    return FitResult(
        f"svi_{mode}",
        T,
        {"a": p.a, "b": p.b, "rho": p.rho, "m": p.m, "sigma": p.sigma},
        p.w,
        bool(best.success),
        float(best.cost),
        int(best.nfev),
        time.perf_counter() - t0,
        diag,
        str(best.message),
    )


def fit_flat(data: SliceData) -> FitResult:
    t0 = time.perf_counter()
    wts = 1.0 / data.tol**2
    s = float(np.sum(wts * data.iv) / np.sum(wts))
    w = s * s * data.T
    return FitResult(
        "flat",
        data.T,
        {"sigma": s},
        lambda k: np.full(np.shape(k), w),
        True,
        float(0.5 * np.sum(((s - data.iv) / data.tol) ** 2)),
        1,
        time.perf_counter() - t0,
        message="closed form",
    )


def fit_quadratic(data: SliceData) -> FitResult:
    """w(k) = c0 + c1 k + c2 k^2 by weighted least squares in total variance (IV-tolerance
    weights converted to variance units: d w = 2 sigma T d sigma)."""
    if len(data.points) < 3:
        raise ValueError("a quadratic smile needs at least 3 quotes")
    t0 = time.perf_counter()
    k, T = data.k, data.T
    w = data.iv**2 * T
    sw = 2 * data.iv * T * data.tol
    X = np.column_stack([np.ones_like(k), k, k * k]) / sw[:, None]
    c, *_ = np.linalg.lstsq(X, w / sw, rcond=None)

    def fn(kk: FloatArray) -> FloatArray:
        x = np.asarray(kk, dtype=np.float64)
        return np.asarray(c[0] + c[1] * x + c[2] * x * x, dtype=np.float64)

    r = (_iv(fn(k), T) - data.iv) / data.tol
    return FitResult(
        "quadratic",
        T,
        {"c0": c[0], "c1": c[1], "c2": c[2]},
        fn,
        True,
        float(0.5 * np.sum(r * r)),
        1,
        time.perf_counter() - t0,
        message="closed form",
    )


@dataclass
class SSVIFit:
    surface: SSVI
    constrained: bool
    success: bool
    cost: float
    nfev: int
    runtime_s: float
    guarantee_free: bool
    guarantee_reason: str
    message: str = ""

    def wfun(self, i: int) -> Callable[[FloatArray], FloatArray]:
        return lambda k: self.surface.w(k, i)


def _sig(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def fit_ssvi(
    slices: Sequence[SliceData],
    *,
    kind: str = "power_mod",
    constrained: bool = True,
    starts: int = 4,
    seed: int = 0,
) -> SSVIFit:
    """Joint SSVI fit to all slices (theta_i, rho and the phi parameters)."""
    if kind not in ("power_mod", "heston", "power"):
        raise ValueError(f"unknown phi family {kind!r}")
    if not slices:
        raise ValueError("SSVI needs at least one slice")
    if len({s.price_kind for s in slices}) != 1:
        raise ValueError("SSVI slices must share one price kind (european or deamericanized)")
    n_par = 3 + len(slices)
    if sum(len(s.points) for s in slices) < n_par + 1:
        raise ValueError(f"SSVI has {n_par} parameters here: it needs at least {n_par + 1} quotes")
    ts = [s.T for s in slices]
    atm = []
    for s in slices:  # initial theta from the observed total variance nearest k = 0
        j = int(np.argmin(np.abs(s.k)))
        atm.append(float(s.iv[j] ** 2 * s.T))
    t0 = time.perf_counter()

    def unpack(x: FloatArray) -> SSVI:
        rho = 0.999 * math.tanh(float(x[0]))
        if kind == "heston":
            base = (1 + abs(rho)) / 4.0 if constrained else 1e-3
            lam = base + math.exp(float(x[1]))
            eta, gamma = 1.0, 0.5
        else:
            lam = 1.0
            if constrained and kind == "power_mod":
                eta = 2.0 / (1 + abs(rho)) * _sig(float(x[1]))
                gamma = 0.5 * _sig(float(x[2]))
            else:
                eta = math.exp(float(x[1]))
                gamma = _sig(float(x[2]))
        if constrained:
            inc = np.exp(x[3:])
            theta = np.cumsum(inc)
        else:
            theta = np.exp(x[3:])
        return SSVI(rho, kind, eta, gamma, lam, tuple(ts), tuple(float(v) for v in theta))

    def resid(x: FloatArray) -> FloatArray:
        try:
            sv = unpack(x)
        except ValueError:
            return np.full(sum(len(s.points) for s in slices), 1e6)
        out = []
        for i, s in enumerate(slices):
            out.append((_iv(sv.w(s.k, i), s.T) - s.iv) / s.tol)
        return np.concatenate(out)

    rng = np.random.default_rng(seed)
    th0 = np.maximum.accumulate(np.maximum(atm, 1e-6))
    if constrained:
        inc0 = np.diff(np.concatenate([[0.0], th0]))
        th_x = np.log(np.maximum(inc0, 1e-6))
    else:
        th_x = np.log(np.maximum(np.asarray(atm), 1e-6))
    best = None
    for i in range(starts):
        x0 = np.concatenate(
            [
                [
                    math.atanh(-0.4) + (0.3 * rng.standard_normal() if i else 0.0),
                    (0.0 if i == 0 else rng.standard_normal()),
                    (0.0 if i == 0 else rng.standard_normal()),
                ],
                th_x,
            ]
        )
        res = least_squares(resid, x0, method="trf", max_nfev=4000)
        if best is None or res.cost < best.cost:
            best = res
    assert best is not None
    sv = unpack(best.x)
    g = sv.guarantee()
    return SSVIFit(
        sv,
        constrained,
        bool(best.success),
        float(best.cost),
        int(best.nfev),
        time.perf_counter() - t0,
        g.free,
        g.reason,
        str(best.message),
    )
