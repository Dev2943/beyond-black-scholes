"""Local volatility from an arbitrage-free SSVI surface (Phase 6).

In forward log-moneyness k = ln(K/F_T) and total implied variance w(k, T), Dupire's local
variance is

    sigma_L^2(K, T) = (dw/dT) / g(k),
    g(k) = (1 - k w_k / (2 w))^2 - (w_k^2 / 4)(1/w + 1/4) + w_kk / 2,

with g the same function as the butterfly condition of Gatheral and Jacquier (2014, eq. 2.1;
read in Phase 5). The total-variance form is DERIVED here from Dupire's price-form equation
(Dupire 1994, Risk 7(1); not read) and is checked numerically against an independent finite-
difference evaluation of the price form

    sigma_L^2 = 2 (C_T + (r - q) K C_K + q C) / (K^2 C_KK)

on Black prices from the same surface (test ``test_local_variance_matches_the_price_form``).
Both denominators are positive exactly when the surface is free of butterfly arbitrage, and
the numerator is the calendar condition; a non-positive value is a typed failure naming the
point, never a clipped number.

The surface is SSVI (``amopt.volsurface.ssvi.SSVI``) with theta(t) linear in t between the
fitted maturities (and from 0 at t = 0), extended flat-slope beyond the last; k-derivatives are
analytic, the theta-derivative is a central difference. theta(t) is piecewise linear, so
sigma_L jumps in t at the fitted maturities (recorded limitation). The local volatility is a
pricing and consistency tool: its smile dynamics are not realistic and it is never presented
as a forecasting model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from amopt.volsurface.ssvi import SSVI

__all__ = ["LocalVolError", "SSVILocalVol"]

F64 = NDArray[np.float64]


class LocalVolError(ValueError):
    """The surface admits no local volatility at a point (non-positive g or dw/dT)."""


@dataclass(frozen=True)
class SSVILocalVol:
    surface: SSVI
    S0: float
    r: float
    q: float
    measure: str = "Q"

    def theta_t(self, t: float) -> float:
        ts = [0.0, *self.surface.t]
        th = [0.0, *self.surface.theta]
        if t <= ts[-1]:
            return float(np.interp(t, ts, th))
        slope = (th[-1] - th[-2]) / (ts[-1] - ts[-2])
        return th[-1] + slope * (t - ts[-1])

    def dtheta_dt(self, t: float) -> float:
        ts = [0.0, *self.surface.t]
        th = [0.0, *self.surface.theta]
        j = min(max(int(np.searchsorted(ts, t, side="right")) - 1, 0), len(ts) - 2)
        return (th[j + 1] - th[j]) / (ts[j + 1] - ts[j])

    def w(self, k: ArrayLike, t: float) -> F64:
        return np.atleast_1d(self.surface.w_theta(np.asarray(k, dtype=np.float64), self.theta_t(t)))

    def _derivs(self, k: F64, theta: float) -> tuple[F64, F64, F64]:
        s = self.surface
        p = float(s.phi(theta))
        r = s.rho
        root = np.sqrt((p * k + r) ** 2 + 1 - r * r)
        w = 0.5 * theta * (1 + r * p * k + root)
        wk = 0.5 * theta * p * (r + (p * k + r) / root)
        wkk = 0.5 * theta * p * p * (1 - r * r) / root**3
        return w, wk, wkk

    def local_variance_k(self, k: ArrayLike, t: float) -> F64:
        kk = np.atleast_1d(np.asarray(k, dtype=np.float64))
        th = self.theta_t(t)
        w, wk, wkk = self._derivs(kk, th)
        g = (1 - kk * wk / (2 * w)) ** 2 - wk * wk / 4 * (1 / w + 0.25) + wkk / 2
        h = 1e-6 * th
        dwdth = (self.surface.w_theta(kk, th + h) - self.surface.w_theta(kk, th - h)) / (2 * h)
        dwdt = dwdth * self.dtheta_dt(t)
        bad = (g <= 0) | (dwdt < 0) | ~np.isfinite(g)
        if np.any(bad):
            i = int(np.flatnonzero(bad)[0])
            raise LocalVolError(
                f"no local volatility at k={kk[i]:.4g}, t={t:.4g} "
                f"(g={g[i]:.3g}, dw/dT={dwdt[i]:.3g})"
            )
        return np.asarray(dwdt / g)

    def sigma(self, S: ArrayLike, t: float) -> F64:
        """sigma_L(S, t) with k = ln(S / F_t), F_t = S0 e^{(r-q)t}; t = 0 uses t = 1e-6."""
        tt = max(t, 1e-6)
        F = self.S0 * math.exp((self.r - self.q) * tt)
        k = np.log(np.asarray(S, dtype=np.float64) / F)
        return np.sqrt(self.local_variance_k(k, tt))
