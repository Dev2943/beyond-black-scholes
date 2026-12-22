"""Calibration of the Phase 6 models to European option quotes (synthetic first).

Objective: the Phase 5 band-weighted implied-volatility residuals, approximated to first order
in price space, r_i = (P_model,i - P_mid,i) / (vega_i * tol_i), with vega_i the Black vega at
the quote's mid implied volatility and tol_i its IV uncertainty band (``CalPoint.tol``). Model
prices are by COS (:func:`amopt.pricing.fourier.cos_price`). Bounded trust-region least squares
with several deterministic starts; every fit reports its optimiser message, cost, evaluation
count and runtime, and the IV RMSE after full inversion of the fitted prices.

Identification diagnostics at the optimum: the singular values / condition number of the
residual Jacobian and the parameter correlations from (J^T J)^{-1}. A large condition number
or a correlation near +/-1 means the quotes do not pin the parameters down separately; the
studies report it rather than regularising it away. This is CALIBRATION (fit to today's
prices under Q); nothing here is a forecast.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import least_squares
from scipy.special import ndtr

from amopt.calibration.objectives import CalPoint
from amopt.models.dynamics import Bates, Heston, Merton
from amopt.pricing.fourier import cos_price
from amopt.pricing.iv import implied_vol

__all__ = ["ModelFit", "Quote", "calibrate", "make_quotes", "model_from", "synthetic_quotes"]

F64 = NDArray[np.float64]


@dataclass(frozen=True)
class Quote:
    point: CalPoint  # T, k, IV mid and band (price_kind must be "european")
    K: float
    price_mid: float
    vega: float


def make_quotes(points: Sequence[CalPoint], S: float, r: float, q: float) -> list[Quote]:
    out = []
    for p in points:
        if p.price_kind != "european":
            raise ValueError("model calibration here uses European quotes only")
        F = S * math.exp((r - q) * p.T)
        K = F * math.exp(p.k)
        s = p.iv_mid * math.sqrt(p.T)
        d1 = (math.log(F / K) + 0.5 * s * s) / s
        call = p.k >= 0
        df = math.exp(-r * p.T)
        c = df * (F * float(ndtr(d1)) - K * float(ndtr(d1 - s)))
        price = c if call else c - df * (F - K)
        vega = df * F * math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) * math.sqrt(p.T)
        out.append(Quote(p, K, price, vega))
    return out


SPECS: dict[str, tuple[tuple[str, float, float], ...]] = {
    # name: (parameter, lower, upper) bounds
    "merton": (("sigma", 0.01, 1.5), ("lam", 0.0, 5.0), ("mu_j", -1.0, 0.5),
               ("delta", 0.0, 1.0)),
    "heston": (("v0", 1e-4, 1.0), ("kappa", 0.05, 15.0), ("theta", 1e-4, 1.0),
               ("xi", 0.01, 3.0), ("rho", -0.99, 0.99)),
    "bates": (("v0", 1e-4, 1.0), ("kappa", 0.05, 15.0), ("theta", 1e-4, 1.0),
              ("xi", 0.01, 3.0), ("rho", -0.99, 0.99), ("lam", 0.0, 5.0),
              ("mu_j", -1.0, 0.5), ("delta", 0.0, 1.0)),
}  # fmt: skip


def model_from(kind: str, x: Sequence[float] | F64) -> Merton | Heston | Bates:
    if kind == "merton":
        return Merton(x[0], x[1], x[2], x[3])
    h = Heston(x[0], x[1], x[2], x[3], x[4])
    return h if kind == "heston" else Bates(h, x[5], x[6], x[7])


@dataclass
class ModelFit:
    kind: str
    params: dict[str, float]
    success: bool
    message: str
    cost: float
    nfev: int
    runtime_s: float
    iv_rmse: float
    condition_number: float
    correlations: dict[str, float] = field(default_factory=dict)
    at_bound: list[str] = field(default_factory=list)


def calibrate(
    kind: str,
    quotes: Sequence[Quote],
    S: float,
    r: float,
    q: float,
    *,
    starts: Sequence[Sequence[float]],
    max_nfev: int = 400,
) -> ModelFit:
    if kind not in SPECS:
        raise ValueError(f"unknown model {kind!r}")
    spec = SPECS[kind]
    lo = np.array([b[1] for b in spec])
    hi = np.array([b[2] for b in spec])
    if len(quotes) <= len(spec):
        raise ValueError(f"{kind} has {len(spec)} parameters: it needs more quotes than that")
    by_T: dict[float, list[int]] = {}
    for i, qu in enumerate(quotes):
        by_T.setdefault(qu.point.T, []).append(i)
    mid = np.array([qu.price_mid for qu in quotes])
    scale = np.array([qu.vega * qu.point.tol for qu in quotes])

    def prices(x: F64) -> F64:
        m = model_from(kind, x)
        out = np.empty(len(quotes))
        for T, idx in by_T.items():

            def cf(u: NDArray[np.complex128], t: float) -> NDArray[np.complex128]:
                return m.cf(u, t, r, q)

            for i in idx:
                qu = quotes[i]
                res = cos_price(cf, S, qu.K, T, r, q, is_call=qu.point.k >= 0, N=256, tol=1e-6)
                out[i] = res.value
        return out

    def resid(x: F64) -> F64:
        try:
            return np.asarray((prices(x) - mid) / scale, dtype=np.float64)
        except ValueError:
            return np.full(len(quotes), 1e3)

    t0 = time.perf_counter()
    best = None
    for s0 in starts:
        x0 = np.clip(np.asarray(s0, dtype=np.float64), lo + 1e-9, hi - 1e-9)
        res = least_squares(resid, x0, bounds=(lo, hi), method="trf", x_scale="jac",
                            max_nfev=max_nfev)  # fmt: skip
        if best is None or res.cost < best.cost:
            best = res
    assert best is not None
    x = best.x
    J = np.asarray(best.jac, dtype=np.float64)
    sv = np.linalg.svd(J, compute_uv=False)
    cond = float(sv[0] / sv[-1]) if sv[-1] > 0 else math.inf
    corr: dict[str, float] = {}
    try:
        cov = np.linalg.inv(J.T @ J)
        d = np.sqrt(np.diag(cov))
        C = cov / np.outer(d, d)
        names = [b[0] for b in spec]
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                corr[f"{names[i]}~{names[j]}"] = float(C[i, j])
    except np.linalg.LinAlgError:
        corr = {}
    fitted = prices(x)
    ivs = []
    for qu, p in zip(quotes, fitted, strict=True):
        iv = implied_vol(float(p), S, qu.K, qu.point.T, r, q, is_call=qu.point.k >= 0)
        ivs.append((iv.iv - qu.point.iv_mid) if iv.ok else math.nan)
    e = np.array(ivs)
    names = [b[0] for b in spec]
    at_bound = [n for n, v, a, b in zip(names, x, lo, hi, strict=True)
                if v - a < 1e-6 * (b - a) or b - v < 1e-6 * (b - a)]  # fmt: skip
    return ModelFit(
        kind, dict(zip(names, map(float, x), strict=True)), bool(best.success),
        str(best.message), float(best.cost), int(best.nfev), time.perf_counter() - t0,
        float(np.sqrt(np.nanmean(e * e))), cond, corr, at_bound,
    )  # fmt: skip


def synthetic_quotes(
    price_fn: Callable[[float, float, bool], float],
    S: float, r: float, q: float, maturities: Sequence[float], k_grid: Sequence[float] | F64,
    noise: float, seed: int, half_spread: Callable[[float], float] | None = None,
) -> list[CalPoint]:  # fmt: skip
    """European quotes from a truth price function: mid IV = truth IV + U(-1,1) * noise *
    half-spread, band = mid +/- half-spread (half-spread 0.002 + 0.004 |k| by default)."""
    rng = np.random.default_rng(seed)
    hs = half_spread or (lambda k: 0.002 + 0.004 * abs(k))
    pts = []
    for T in maturities:
        F = S * math.exp((r - q) * T)
        for k in k_grid:
            kk = k * math.sqrt(T / 0.25)
            K = F * math.exp(kk)
            call = kk >= 0
            iv = implied_vol(price_fn(K, T, call), S, K, T, r, q, is_call=call)
            if not iv.ok:
                continue
            h = hs(kk)
            mid = iv.iv + rng.uniform(-1, 1) * h * noise
            pts.append(CalPoint(T, kk, mid, mid - h, mid + h, F, math.exp(-r * T), call))
    return pts
