"""Time-series estimators used by the Phase 7 forecasting methods (all under P).

Each estimator reports its identification diagnostics; none is tuned on evaluation data.

* GARCH(1,1), Gaussian quasi-maximum likelihood (Bollerslev 1986; QMLE: the standard
  estimator, consistent under non-Gaussian innovations): sigma2_t = omega + alpha e2_{t-1} +
  beta sigma2_{t-1}, with omega > 0, alpha, beta >= 0, alpha + beta < 1; reported: persistence
  alpha + beta, the optimiser status. Scenarios are FILTERED HISTORICAL SIMULATION: paths of the
  recursion driven by resampled standardised residuals of the fit.
* HAR-RV (Corsi 2009), in logs, DIRECT h-step form: the mean of log RV over (t, t+h] on a
  constant, log RV_t and the 5- and 22-day means of log RV up to t, by OLS. Needs genuine
  realized variance (intraday returns): the method refuses a series whose provenance is not
  "intraday".
* VAR(p), OLS equation by equation with an intercept; p chosen by BIC on 1..p_max; stability
  checked on the companion matrix (largest eigenvalue modulus < 1); scenarios from resampled
  residual VECTORS (keeps the contemporaneous correlation, e.g. the leverage effect).
* PCA of daily changes of the log implied-volatility grid (centred), by SVD; reported:
  explained variance shares; scores' levels follow AR(1) fits.

The sources above define the models; the formulas used are the textbook forms stated here.
They have not been re-read for this phase and are listed as source-verification items
(docs/phase7/sources.md); the implementations are checked by recovery on simulated data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize

__all__ = [
    "AR1",
    "GARCH",
    "HAR",
    "PCA",
    "VAR",
    "fit_ar1",
    "fit_garch",
    "fit_har",
    "fit_pca",
    "fit_var",
]

F64 = NDArray[np.float64]


# ------------------------------------------------------------------------------ GARCH(1,1)
@dataclass(frozen=True)
class GARCH:
    omega: float
    alpha: float
    beta: float
    mu: float
    sigma2: F64  # conditional variance path over the fit sample (sigma2[t] for return t)
    std_resid: F64
    converged: bool
    message: str

    @property
    def persistence(self) -> float:
        return self.alpha + self.beta

    def next_var(self, last_ret: float, last_var: float) -> float:
        e = last_ret - self.mu
        return self.omega + self.alpha * e * e + self.beta * last_var

    def simulate(
        self, h: int, n: int, rng: np.random.Generator, last_ret: float, last_var: float
    ) -> tuple[F64, F64]:
        """h-day cumulative returns and the conditional variance after h days (FHS)."""
        v = np.full(n, self.next_var(last_ret, last_var))
        cum = np.zeros(n)
        for _ in range(h):
            z = self.std_resid[rng.integers(0, self.std_resid.size, n)]
            e = np.sqrt(v) * z
            cum += self.mu + e
            v = self.omega + self.alpha * e * e + self.beta * v
        return cum, v


def _garch_path(p: F64, x: F64, v0: float) -> F64:
    omega, alpha, beta = p
    s2 = np.empty(x.size)
    s2[0] = v0
    for t in range(1, x.size):
        s2[t] = omega + alpha * x[t - 1] ** 2 + beta * s2[t - 1]
    return s2


def fit_garch(r: F64) -> GARCH:
    r = np.asarray(r, float)
    if r.size < 100 or not np.all(np.isfinite(r)):
        raise ValueError("GARCH needs at least 100 finite returns")
    mu = float(np.mean(r))
    x = r - mu
    v0 = float(np.var(x))

    def nll(z: F64) -> float:
        try:
            a = 1 / (1 + math.exp(-z[1]))
            b = (1 - a) / (1 + math.exp(-z[2]))  # alpha + beta < 1 by construction
            om = v0 * (1 - a - b) * math.exp(z[0])
        except OverflowError:  # the search left the representable region: infeasible, as
            return 1e12  # below (it used to crash the fit; every other value is unchanged)
        s2 = _garch_path(np.array([om, a, b]), x, v0)
        if np.any(s2 <= 0) or not np.all(np.isfinite(s2)):
            return 1e12
        return float(0.5 * np.sum(np.log(s2) + x * x / s2))

    best = None
    for z0 in ([0.0, -2.5, 2.5], [0.0, -2.0, 1.5], [0.0, -3.0, 3.5]):
        res = minimize(
            nll,
            np.array(z0),
            method="Nelder-Mead",
            options={"xatol": 1e-6, "fatol": 1e-8, "maxiter": 4000},
        )
        if best is None or res.fun < best.fun:
            best = res
    assert best is not None
    try:
        a = 1 / (1 + math.exp(-best.x[1]))
        b = (1 - a) / (1 + math.exp(-best.x[2]))
        om = v0 * (1 - a - b) * math.exp(best.x[0])
    except OverflowError as e:
        raise ValueError("GARCH fit left the representable parameter region") from e
    s2 = _garch_path(np.array([om, a, b]), x, v0)
    return GARCH(om, a, b, mu, s2, x / np.sqrt(s2), bool(best.success), str(best.message))


# ---------------------------------------------------------------------------------- HAR-RV
@dataclass(frozen=True)
class HAR:
    h: int
    coef: F64  # const, daily, weekly, monthly (log RV)
    resid: F64
    r2: float

    def predict(self, log_rv: F64) -> float:
        x = self._x(log_rv, len(log_rv) - 1)
        return float(self.coef @ x)

    @staticmethod
    def _x(lrv: F64, t: int) -> F64:
        return np.array([1.0, lrv[t], np.mean(lrv[t - 4 : t + 1]), np.mean(lrv[t - 21 : t + 1])])


def fit_har(rv: F64, h: int, provenance: str) -> HAR:
    if provenance != "intraday":
        raise ValueError(
            "HAR-RV needs realized variance from intraday returns; "
            f"got provenance {provenance!r} (no RV is fabricated)"
        )
    lrv = np.log(np.asarray(rv, float))
    if lrv.size < 22 + h + 30 or not np.all(np.isfinite(lrv)):
        raise ValueError("too few finite realized variances for HAR")
    X, y = [], []
    for t in range(21, lrv.size - h):
        X.append(HAR._x(lrv, t))
        y.append(np.mean(lrv[t + 1 : t + h + 1]))
    Xa, ya = np.asarray(X), np.asarray(y)
    beta, *_ = np.linalg.lstsq(Xa, ya, rcond=None)
    res = ya - Xa @ beta
    return HAR(h, beta, res, float(1 - res.var() / ya.var()))


# --------------------------------------------------------------------------------------- VAR
@dataclass(frozen=True)
class VAR:
    p: int
    c: F64
    A: tuple[F64, ...]  # A_1..A_p
    resid: F64  # (n, k)
    bic: dict[int, float]
    max_eig: float

    @property
    def stable(self) -> bool:
        return self.max_eig < 1.0

    def simulate(self, hist: F64, h: int, n: int, rng: np.random.Generator) -> F64:
        """n paths of h steps from the last p rows of ``hist``; returns (n, h, k)."""
        k = hist.shape[1]
        lags = np.repeat(hist[-self.p :][None, :, :], n, axis=0)  # (n, p, k) oldest first
        out = np.empty((n, h, k))
        for s in range(h):
            y = self.c + sum(lags[:, -i - 1, :] @ self.A[i].T for i in range(self.p))
            y = y + self.resid[rng.integers(0, self.resid.shape[0], n)]
            out[:, s, :] = y
            lags = np.concatenate([lags[:, 1:, :], y[:, None, :]], axis=1)
        return out


def fit_var(Y: F64, p_max: int = 3) -> VAR:
    Y = np.asarray(Y, float)
    n, k = Y.shape
    fits = {}
    for p in range(1, p_max + 1):
        X = np.column_stack([np.ones(n - p)] + [Y[p - i - 1 : n - i - 1] for i in range(p)])
        yy = Y[p:]
        B, *_ = np.linalg.lstsq(X, yy, rcond=None)
        E = yy - X @ B
        S = E.T @ E / E.shape[0]
        sign, logdet = np.linalg.slogdet(S)
        T = E.shape[0]
        fits[p] = (logdet + (k * k * p + k) * math.log(T) / T if sign > 0 else math.inf, B, E)
    p = min(fits, key=lambda q: fits[q][0])
    _, B, E = fits[p]
    c = B[0]
    A = tuple(B[1 + i * k : 1 + (i + 1) * k].T for i in range(p))
    comp = np.zeros((k * p, k * p))
    comp[:k, :] = np.hstack(A)
    if p > 1:
        comp[k:, :-k] = np.eye(k * (p - 1))
    return VAR(
        p,
        c,
        A,
        E,
        {q: float(v[0]) for q, v in fits.items()},
        float(np.max(np.abs(np.linalg.eigvals(comp)))),
    )


# --------------------------------------------------------------------------------- PCA, AR(1)
@dataclass(frozen=True)
class PCA:
    mean: F64
    loadings: F64  # (n_features, k)
    explained: F64  # share of variance of each kept component

    def scores(self, X: F64) -> F64:
        return (np.asarray(X) - self.mean) @ self.loadings


def fit_pca(X: F64, k: int = 3) -> PCA:
    X = np.asarray(X, float)
    mu = X.mean(axis=0)
    _, s, Vt = np.linalg.svd(X - mu, full_matrices=False)
    var = s * s
    return PCA(mu, Vt[:k].T, var[:k] / var.sum())


@dataclass(frozen=True)
class AR1:
    c: float
    phi: float
    resid: F64


def fit_ar1(x: F64) -> AR1:
    x = np.asarray(x, float)
    X = np.column_stack([np.ones(x.size - 1), x[:-1]])
    b, *_ = np.linalg.lstsq(X, x[1:], rcond=None)
    return AR1(float(b[0]), float(b[1]), x[1:] - X @ b)
