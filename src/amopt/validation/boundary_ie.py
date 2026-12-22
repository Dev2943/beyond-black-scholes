"""Independent early-exercise boundary for the American put (Phase 2D validation reference).

The boundary B(tau) (tau = time to expiry) is the solution of the value-matching condition of the
early-exercise-premium representation of the American put (standard result; see e.g. Kim 1990,
Jacka 1991, Carr, Jarrow & Myneni 1992 -- cited as the standard representation; those papers were
NOT obtained in this project and no table from them is used):

    K - B(tau) = p_E(B(tau), tau)
                 + int_0^tau [ r K e^{-r u} N(-d2(u)) - q B(tau) e^{-q u} N(-d1(u)) ] du,
    d1(u) = (ln(B(tau) / B(tau - u)) + (r - q + sigma^2/2) u) / (sigma sqrt u),
    d2(u) = d1(u) - sigma sqrt u,

with B(0) = K min(1, r/q). It is solved here by forward marching on a graded tau grid
(tau_i = T (i/n)^2), trapezoid quadrature in the lag u, and a scalar root solve for each B_i.
Nothing in this module shares code with the PDE or lattice engines except the closed-form BSM
price, which is itself validated against mpmath references (Phase 1B). Scope: put, r > 0
(lower-tail exercise region). Accuracy is estimated by the caller from two grid sizes.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import brentq
from scipy.special import ndtr

from amopt.pricing.bsm import bsm_price

FloatArray = NDArray[np.float64]


def put_boundary_ie(
    K: float, T: float, r: float, q: float, sigma: float, n: int = 1000
) -> tuple[FloatArray, FloatArray]:
    """Return (tau, B) on the graded grid tau_i = T (i/n)^2, i = 0..n. Requires r > 0."""
    if not (r > 0.0 and sigma > 0.0 and T > 0.0 and K > 0.0 and n >= 2):
        raise ValueError("put_boundary_ie needs r > 0, sigma > 0, T > 0, K > 0, n >= 2")
    tau = T * (np.arange(n + 1, dtype=np.float64) / n) ** 2
    B = np.empty(n + 1)
    B[0] = K * min(1.0, r / q) if q > 0.0 else K
    for i in range(1, n + 1):
        ti = float(tau[i])
        u = ti - tau[: i + 1]  # lags, u[i] = 0
        w = np.empty(i + 1)  # trapezoid weights in the lag (nonuniform)
        du = -np.diff(u)
        w[0] = du[0] / 2.0
        w[-1] = du[-1] / 2.0
        w[1:-1] = (du[:-1] + du[1:]) / 2.0
        prev = B[: i + 1].copy()
        up = u[:-1]
        sq = sigma * np.sqrt(up)
        er, eq_ = np.exp(-r * u), np.exp(-q * u)

        def f(b: float, prev: FloatArray = prev, up: FloatArray = up, sq: FloatArray = sq,
              er: FloatArray = er, eq_: FloatArray = eq_, w: FloatArray = w,
              ti: float = ti, i: int = i) -> float:  # fmt: skip
            d1 = (np.log(b / prev[:i]) + (r - q + 0.5 * sigma * sigma) * up) / sq
            d2 = d1 - sq
            n1 = np.append(ndtr(-d1), 0.5)  # the u -> 0 limit of N(-d) is 1/2
            n2 = np.append(ndtr(-d2), 0.5)
            integral = float(np.sum(w * (r * K * er * n2 - q * b * eq_ * n1)))
            pe = float(bsm_price(b, K, ti, r, q, sigma, is_call=False).price)
            return (K - b) - pe - integral

        hi = float(B[i - 1])
        lo = 0.5 * hi
        while f(lo) * f(hi * (1.0 - 1e-15)) > 0.0 and lo > 1e-6 * K:
            lo *= 0.5
        B[i] = brentq(f, lo, hi * (1.0 - 1e-15), xtol=1e-13 * K, rtol=1e-14)
    return tau, B


def boundary_at(K: float, T: float, r: float, q: float, sigma: float, t: float,
                n: int = 1000) -> float:  # fmt: skip
    """B at calendar time t (time to expiry T - t), linear interpolation in sqrt(tau)."""
    tau, B = put_boundary_ie(K, T, r, q, sigma, n)
    return float(np.interp(math.sqrt(T - t), np.sqrt(tau), B))
