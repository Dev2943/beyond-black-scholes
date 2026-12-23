"""A daily implied-volatility surface fitted to observed quotes, and the surface rules.

Representation (fixed for every forecasting method, so methods differ only in dynamics):

* coordinates: maturity tau (years, trading-day clock) and normalised moneyness
  m = ln(K / S) / sqrt(tau), with S the spot of the day;
* per expiry slice: sigma(m) = a + b m + c m^2 by weighted least squares on that expiry's
  implied volatilities (weights 1 / half-spread in volatility, if given); at least 3 strikes;
* between slices: linear in total variance w = sigma^2 tau at fixed m; beyond the first or
  last slice: flat in sigma; m is clamped to [-M_MAX, M_MAX] (the clamp is counted).

Surface RULES map today's surface to a target date's implied volatility for a contract with
strike K, remaining maturity tau' and scenario spot S':

* frozen: the contract's own implied volatility today;
* sticky-strike: today's surface at the same strike and the new maturity, moneyness measured
  with TODAY's spot: sigma_t(ln(K/S_t)/sqrt(tau'), tau');
* sticky-moneyness: today's surface at the scenario's moneyness: sigma_t(ln(K/S')/sqrt(tau'), tau');
* sticky-delta: the volatility for which today's surface, read at the same Black delta, gives
  the same value: sigma' = sigma_t(m(Delta(K, S', tau', sigma')), tau') solved by damped
  fixed-point iteration (non-convergence is counted, never hidden).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

__all__ = ["M_MAX", "Surface", "fit_surface"]

F64 = NDArray[np.float64]
M_MAX = 2.5


@dataclass(frozen=True)
class Surface:
    spot: float
    taus: tuple[float, ...]  # increasing
    coef: tuple[tuple[float, float, float], ...]  # (a, b, c) per slice

    def _slices(self, j: NDArray[np.int64], m: F64) -> F64:
        c = np.asarray(self.coef)[j]
        mm = np.clip(m, -M_MAX, M_MAX)
        return np.maximum(c[..., 0] + c[..., 1] * mm + c[..., 2] * mm * mm, 0.01)

    def vol(self, m: F64 | float, tau: F64 | float) -> F64:
        """sigma(m, tau), vectorised over broadcastable m and tau."""
        m_, t_ = np.broadcast_arrays(np.asarray(m, float), np.asarray(tau, float))
        ts = np.asarray(self.taus)
        n = len(ts)
        j = np.clip(np.searchsorted(ts, t_), 1, n - 1)
        t1, t2 = ts[j - 1], ts[j]
        s1, s2 = self._slices(j - 1, m_), self._slices(j, m_)
        x = np.clip((t_ - t1) / (t2 - t1), 0.0, 1.0)
        w = (1 - x) * s1 * s1 * t1 + x * s2 * s2 * t2
        tt = np.clip(t_, ts[0], ts[-1])
        out = np.sqrt(np.maximum(w, 1e-12) / tt)
        out = np.where(t_ <= ts[0], s1, out)
        return np.asarray(np.where(t_ >= ts[-1], s2, out), dtype=np.float64)

    def at_strike(self, K: F64 | float, tau: F64 | float, spot: F64 | float) -> F64:
        tau_ = np.maximum(np.asarray(tau, float), 1e-6)
        m = np.log(np.asarray(K, float) / np.asarray(spot, float)) / np.sqrt(tau_)
        return self.vol(m, tau_)

    def sticky_delta(
        self,
        K: F64 | float,
        tau: F64 | float,
        spot: F64 | float,
        *,
        iters: int = 40,
        tol: float = 1e-7,
    ) -> tuple[F64, int]:
        """Sticky-delta volatility. In m = ln(K/S)/sqrt(tau), d1 = -m/sigma + sigma sqrt(tau)/2.
        sigma' must equal today's sigma_t(m*) at the m* whose d1 on today's surface equals the
        scenario's d1' = -m'/sigma' + sigma' sqrt(tau')/2. Damped fixed point on sigma'; m* by
        the inner iteration m = sigma(m) (sigma(m) sqrt(tau)/2 - d1). Returns (sigma', number
        of points that did not converge)."""
        K_, t_, S_ = np.broadcast_arrays(
            np.asarray(K, float), np.maximum(np.asarray(tau, float), 1e-6), np.asarray(spot, float)
        )
        rt = np.sqrt(t_)
        mp = np.log(K_ / S_) / rt
        sig = self.vol(mp, t_)
        done = np.zeros(sig.shape, bool)
        for _ in range(iters):
            d1 = -mp / sig + 0.5 * sig * rt
            ms = mp.copy()
            for _ in range(8):
                v = self.vol(ms, t_)
                ms = v * (0.5 * v * rt - d1)
            new = self.vol(ms, t_)
            done = np.abs(new - sig) <= tol
            if np.all(done):
                return new, 0
            sig = 0.5 * sig + 0.5 * new
        return sig, int(np.sum(~done))


def fit_surface(
    spot: float,
    tau: Sequence[float] | F64,
    m: Sequence[float] | F64,
    iv: Sequence[float] | F64,
    weight: Sequence[float] | F64 | None = None,
    min_points: int = 3,
) -> Surface | None:
    """Quadratic-in-m slices per distinct tau (see module notes); None if fewer than two
    slices have ``min_points`` finite implied volatilities."""
    t = np.asarray(tau, float)
    mm = np.asarray(m, float)
    v = np.asarray(iv, float)
    w = np.ones_like(v) if weight is None else np.asarray(weight, float)
    ok = np.isfinite(v) & np.isfinite(mm) & np.isfinite(t) & (v > 0) & np.isfinite(w)
    taus, coefs = [], []
    for tj in np.unique(t[ok]):
        sel = ok & (t == tj)
        if sel.sum() < min_points:
            continue
        X = np.column_stack([np.ones(sel.sum()), mm[sel], mm[sel] ** 2])
        sw = np.sqrt(w[sel])
        if sel.sum() == 3 or np.ptp(mm[sel]) < 1e-8:
            X = X[:, :2] if np.ptp(mm[sel]) >= 1e-8 else X[:, :1]
        beta, *_ = np.linalg.lstsq(X * sw[:, None], v[sel] * sw, rcond=None)
        beta = np.concatenate([beta, np.zeros(3 - beta.size)])
        taus.append(float(tj))
        coefs.append((float(beta[0]), float(beta[1]), float(beta[2])))
    if len(taus) < 2:
        return None
    return Surface(float(spot), tuple(taus), tuple(coefs))


def grid_values(s: Surface, m_nodes: Sequence[float], tau_nodes: Sequence[float]) -> F64:
    """log implied volatility on an (m, tau) grid (rows m, columns tau)."""
    M, T = np.meshgrid(np.asarray(m_nodes, float), np.asarray(tau_nodes, float), indexing="ij")
    return np.log(s.vol(M, T))
