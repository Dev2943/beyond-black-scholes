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

Failure handling (Phase 6 audit, finding 1). A numerical failure never disappears:

* during the search, a parameter vector at which any COS price is not OK gets a penalty
  residual (1e3 per quote, as for a model the dynamics refuse) and is counted;
* at the optimum, EVERY quote's COS price must be OK and EVERY implied-volatility inversion of
  the fitted prices must succeed. Otherwise ``success`` is False, ``iv_rmse`` is NaN (never a
  mean over the survivors) and the failures are listed with their reasons;
* :func:`iv_errors` applies the same rule to any other set of points (held-out pricing);
* :func:`synthetic_quotes` raises when a truth price cannot be inverted, unless the caller
  asks to skip and collect such points explicitly.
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

__all__ = [
    "IVErrors",
    "ModelFit",
    "Quote",
    "calibrate",
    "iv_errors",
    "make_quotes",
    "model_from",
    "parameter_uncertainty",
    "synthetic_quotes",
]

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
    #: "identified", "unidentified (rank r of p)" or "invalid variance (...)": whether the
    #: Jacobian at the optimum supports parameter uncertainty (``parameter_uncertainty``)
    uncertainty_status: str = "not computed"
    #: parameters whose uncertainty cannot be estimated (flat directions or invalid variances)
    uncertainty_invalid: list[str] = field(default_factory=list)
    optimizer_success: bool = False
    failed_evaluations: int = 0  # search points with at least one failed COS price
    failures: list[str] = field(default_factory=list)  # at the optimum (price or IV)


@dataclass(frozen=True)
class IVErrors:
    """Implied-volatility errors of a model on a set of points; ``rmse`` is NaN if ANY price
    or inversion failed (the failures are listed, never averaged away)."""

    errors: tuple[float, ...]
    failures: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.failures

    @property
    def rmse(self) -> float:
        if self.failures or not self.errors:
            return math.nan
        e = np.asarray(self.errors)
        return float(np.sqrt(np.mean(e * e)))


def _model_price(m: Merton | Heston | Bates, S: float, K: float, T: float, r: float, q: float,
                 call: bool, N: int, tol: float) -> tuple[float, str]:  # fmt: skip
    def cf(u: NDArray[np.complex128], t: float) -> NDArray[np.complex128]:
        return m.cf(u, t, r, q)

    res = cos_price(cf, S, K, T, r, q, is_call=call, N=N, tol=tol)
    return res.value, ("" if res.ok else f"COS not OK at K={K:.6g}, T={T:.6g}: {res.detail}")


def iv_errors(
    m: Merton | Heston | Bates,
    points: Sequence[CalPoint],
    truth_iv: Sequence[float],
    S: float,
    r: float,
    q: float,
    *,
    N: int = 512,
    tol: float = 1e-8,
) -> IVErrors:
    """Model IV minus ``truth_iv`` at each point (COS price, then Black inversion)."""
    errs: list[float] = []
    fails: list[str] = []
    for p, tv in zip(points, truth_iv, strict=True):
        F = S * math.exp((r - q) * p.T)
        K = F * math.exp(p.k)
        call = p.k >= 0
        v, why = _model_price(m, S, K, p.T, r, q, call, N, tol)
        if why:
            fails.append(why)
            continue
        iv = implied_vol(v, S, K, p.T, r, q, is_call=call)
        if not iv.ok:
            fails.append(f"IV inversion failed at K={K:.6g}, T={p.T:.6g}: {iv.status}")
            continue
        errs.append(iv.iv - tv)
    return IVErrors(tuple(errs), tuple(fails))


def parameter_uncertainty(J: F64, names: Sequence[str]) -> tuple[str, dict[str, float], list[str]]:
    """Parameter correlations from the Jacobian ``J`` of the scaled residuals at an optimum,
    as ``inv(J'J)`` normalized to unit diagonal, with its validity stated explicitly.

    * **unidentified:** ``J`` has numerical rank below the parameter count (singular values
      at or below ``max(J.shape) * eps * s_max``, numpy's ``matrix_rank`` rule). Some
      direction of parameter space does not change the fitted prices, so ``inv(J'J)`` is
      numerical noise: no correlation is reported, and the parameters with weight in the
      flat directions (|V| > 0.1) are listed. It used to come out as garbage, with
      ``sqrt`` of a negative "variance" and NaN correlations, or as finite meaningless ones.
    * **invalid variance:** full rank, but a diagonal entry of ``inv(J'J)`` is not positive
      and finite (rounding at extreme conditioning): those parameters are listed, and no
      correlation is reported.
    * **identified:** the correlations, exactly as before.

    Diagnostics only: no forecast reads them (``g_heston`` uses the parameters)."""
    p = len(names)
    sv, V = np.linalg.svd(J, full_matrices=False)[1:]
    tol = max(J.shape) * np.finfo(float).eps * (sv[0] if sv.size else 0.0)
    rank = int(np.sum(sv > tol))
    if rank < p or J.shape[0] < p:
        flat = np.abs(V[rank:, :]).max(axis=0) if rank < V.shape[0] else np.ones(p)
        bad = [n for n, w in zip(names, flat, strict=True) if w > 0.1] or list(names)
        return f"unidentified (rank {rank} of {p})", {}, bad
    try:
        cov = np.linalg.inv(J.T @ J)
    except np.linalg.LinAlgError:
        return f"unidentified (rank {rank} of {p}; singular)", {}, list(names)
    var = np.diag(cov)
    bad = [n for n, v in zip(names, var, strict=True) if not (math.isfinite(v) and v > 0)]
    if bad:
        return f"invalid variance ({', '.join(bad)})", {}, bad
    d = np.sqrt(var)
    C = cov / np.outer(d, d)
    corr = {f"{names[i]}~{names[j]}": float(C[i, j]) for i in range(p) for j in range(i + 1, p)}
    return "identified", corr, []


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
    mid = np.array([qu.price_mid for qu in quotes])
    scale = np.array([qu.vega * qu.point.tol for qu in quotes])

    failed_evals = 0

    def prices(x: F64) -> tuple[F64, list[str]]:
        m = model_from(kind, x)
        out = np.empty(len(quotes))
        why: list[str] = []
        for i, qu in enumerate(quotes):
            out[i], w = _model_price(m, S, qu.K, qu.point.T, r, q, qu.point.k >= 0, 256, 1e-6)
            if w:
                why.append(w)
        return out, why

    def resid(x: F64) -> F64:
        nonlocal failed_evals
        try:
            p, why = prices(x)
        except ValueError:  # parameters the model's own domain refuses
            return np.full(len(quotes), 1e3)
        if why or not np.all(np.isfinite(p)):
            failed_evals += 1
            return np.full(len(quotes), 1e3)
        return np.asarray((p - mid) / scale, dtype=np.float64)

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
    u_status, corr, u_invalid = parameter_uncertainty(J, [b[0] for b in spec])
    m_fit = model_from(kind, x)
    _, price_fail = prices(x)
    ive = iv_errors(m_fit, [qu.point for qu in quotes], [qu.point.iv_mid for qu in quotes],
                    S, r, q, N=256, tol=1e-6)  # fmt: skip
    failures = list(dict.fromkeys([*price_fail, *ive.failures]))
    names = [b[0] for b in spec]
    at_bound = [n for n, v, a, b in zip(names, x, lo, hi, strict=True)
                if v - a < 1e-6 * (b - a) or b - v < 1e-6 * (b - a)]  # fmt: skip
    opt_ok = bool(best.success)
    success = opt_ok and not failures and math.isfinite(float(best.cost))
    message = str(best.message)
    if failures:
        message += f"; {len(failures)} numerical failure(s) at the optimum: {failures[0]}"
    return ModelFit(
        kind, dict(zip(names, map(float, x), strict=True)), success, message,
        float(best.cost), int(best.nfev), time.perf_counter() - t0, ive.rmse, cond, corr,
        at_bound, u_status, u_invalid, opt_ok, failed_evals, failures,
    )  # fmt: skip


def synthetic_quotes(
    price_fn: Callable[[float, float, bool], float],
    S: float, r: float, q: float, maturities: Sequence[float], k_grid: Sequence[float] | F64,
    noise: float, seed: int, half_spread: Callable[[float], float] | None = None,
    *, skipped: list[str] | None = None,
) -> list[CalPoint]:  # fmt: skip
    """European quotes from a truth price function: mid IV = truth IV + U(-1,1) * noise *
    half-spread, band = mid +/- half-spread (half-spread 0.002 + 0.004 |k| by default).

    A truth price that is not finite or cannot be inverted raises ValueError, unless a list is
    passed as ``skipped``: then the point is left out and its reason appended there."""
    rng = np.random.default_rng(seed)
    hs = half_spread or (lambda k: 0.002 + 0.004 * abs(k))
    pts = []
    for T in maturities:
        F = S * math.exp((r - q) * T)
        for k in k_grid:
            kk = k * math.sqrt(T / 0.25)
            K = F * math.exp(kk)
            call = kk >= 0
            u = rng.uniform(-1, 1)  # drawn for every grid point, so skips do not shift noise
            price = price_fn(K, T, call)
            iv = implied_vol(price, S, K, T, r, q, is_call=call) if math.isfinite(price) else None
            if iv is None or not iv.ok:
                why = (f"truth implied volatility unavailable at K={K:.6g}, T={T:.6g}: "
                       f"{'non-finite price' if iv is None else iv.status}")  # fmt: skip
                if skipped is None:
                    raise ValueError(why)
                skipped.append(why)
                continue
            h = hs(kk)
            mid = iv.iv + u * h * noise
            pts.append(CalPoint(T, kk, mid, mid - h, mid + h, F, math.exp(-r * T), call))
    return pts
