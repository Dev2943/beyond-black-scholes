"""Raw SVI slices and butterfly-arbitrage diagnostics (Phase 5C/5D).

Source: J. Gatheral and A. Jacquier, "Arbitrage-free SVI volatility surfaces", Quantitative
Finance 14(1), 59-71 (2014); arXiv:1204.0646 (version of 27 Nov 2024 read on 2026-12-22).
Equation numbers below are the paper's.

Raw SVI (3.1), total implied variance w at forward log-moneyness k = ln(K/F):

    w(k) = a + b ( rho (k - m) + sqrt((k - m)^2 + sigma^2) ),
    a in R, b >= 0, |rho| < 1, m in R, sigma > 0, a + b sigma sqrt(1 - rho^2) >= 0,

the last condition making w >= 0 (its minimum).

Butterfly arbitrage (Lemma 2.2). A slice is free of butterfly arbitrage iff

    g(k) = (1 - k w'/(2w))^2 - (w'^2 / 4)(1/w + 1/4) + w''/2 >= 0  for all k,   (2.1)

and d_+(k) = -k/sqrt(w) + sqrt(w)/2 -> -inf as k -> +inf. For raw SVI the right wing grows like
b(1 + rho) k, and d_+ -> -inf iff b(1 + rho) < 2 (derivation in docs/phase5/math-spec.md). Roger
Lee's moment formula bounds both wing slopes by 2: b(1 + rho) <= 2 and b(1 - rho) <= 2.

What is a guarantee and what is not. g is checked on a finite grid; that is a numerical
diagnostic, NOT a proof that g >= 0 between grid points or beyond the grid (correction 5).
The wing-slope conditions are analytic. :func:`butterfly_report` keeps the two apart.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

__all__ = ["ButterflyReport", "RawSVI", "butterfly_report", "g_function", "jw_from_raw"]

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class RawSVI:
    a: float
    b: float
    rho: float
    m: float
    sigma: float

    def __post_init__(self) -> None:
        vals = (self.a, self.b, self.rho, self.m, self.sigma)
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("SVI parameters must be finite")
        if self.b < 0 or not -1 < self.rho < 1 or self.sigma <= 0:
            raise ValueError("need b >= 0, |rho| < 1, sigma > 0")

    @property
    def min_variance(self) -> float:
        return self.a + self.b * self.sigma * math.sqrt(1 - self.rho**2)

    @property
    def admissible(self) -> bool:
        """w >= 0 everywhere (the (3.1) condition)."""
        return self.min_variance >= 0

    def w(self, k: ArrayLike) -> FloatArray:
        x = np.asarray(k, dtype=np.float64) - self.m
        return self.a + self.b * (self.rho * x + np.sqrt(x * x + self.sigma**2))

    def dw(self, k: ArrayLike) -> FloatArray:
        x = np.asarray(k, dtype=np.float64) - self.m
        return self.b * (self.rho + x / np.sqrt(x * x + self.sigma**2))

    def d2w(self, k: ArrayLike) -> FloatArray:
        x = np.asarray(k, dtype=np.float64) - self.m
        return self.b * self.sigma**2 / (x * x + self.sigma**2) ** 1.5

    @property
    def wing_slopes(self) -> tuple[float, float]:
        """(left, right) asymptotic slopes of w in |k|: b(1 - rho), b(1 + rho)."""
        return self.b * (1 - self.rho), self.b * (1 + self.rho)


def g_function(w: FloatArray, dw: FloatArray, d2w: FloatArray, k: FloatArray) -> FloatArray:
    """Gatheral-Jacquier (2.1); any smile given by w and its k-derivatives."""
    return (1 - k * dw / (2 * w)) ** 2 - (dw**2 / 4) * (1 / w + 0.25) + d2w / 2


@dataclass(frozen=True)
class ButterflyReport:
    admissible: bool  # min w >= 0
    min_g: float  # on the grid
    argmin_k: float
    grid: tuple[float, float, int]
    grid_free: bool  # g >= -tol at every grid point (diagnostic, not a proof)
    right_wing_ok: bool  # b(1 + rho) < 2: d_+ -> -inf (analytic)
    lee_ok: bool  # both slopes <= 2 (analytic)

    @property
    def free_on_grid_and_wings(self) -> bool:
        return self.admissible and self.grid_free and self.right_wing_ok and self.lee_ok


def butterfly_report(
    p: RawSVI, k_min: float = -1.5, k_max: float = 1.5, n: int = 2001, tol: float = 1e-10
) -> ButterflyReport:
    k = np.linspace(k_min, k_max, n)
    w = p.w(k)
    if not p.admissible or np.any(w <= 0):
        return ButterflyReport(False, -math.inf, math.nan, (k_min, k_max, n), False, False, False)
    g = g_function(w, p.dw(k), p.d2w(k), k)
    i = int(np.argmin(g))
    left, right = p.wing_slopes
    return ButterflyReport(
        True,
        float(g[i]),
        float(k[i]),
        (k_min, k_max, n),
        bool(g[i] >= -tol),
        right < 2.0,
        left <= 2.0 and right <= 2.0,
    )


def jw_from_raw(p: RawSVI, t: float) -> dict[str, float]:
    """SVI-JW parameters (3.5): v_t, psi_t, p_t, c_t, vtilde_t (for reporting stability in
    trader-meaningful units)."""
    w0 = p.a + p.b * (-p.rho * p.m + math.sqrt(p.m**2 + p.sigma**2))
    sw = math.sqrt(w0)
    return {
        "v": w0 / t,
        "psi": (p.b / (2 * sw)) * (-p.m / math.sqrt(p.m**2 + p.sigma**2) + p.rho),
        "p": p.b * (1 - p.rho) / sw,
        "c": p.b * (1 + p.rho) / sw,
        "v_tilde": p.min_variance / t,
    }
