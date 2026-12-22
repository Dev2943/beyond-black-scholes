"""Static-arbitrage detection for any smile or surface on a finite grid (Phase 5D).

These checks are independent of how the surface was built (SVI, SSVI, a benchmark, raw
quotes), so the same code audits every method. All of them are **finite-grid numerical
diagnostics**: passing them does not prove the absence of arbitrage between grid points, beyond
the grid, or for maturities between the checked ones (correction 5). Analytic guarantees exist
only for SSVI families (:func:`amopt.volsurface.ssvi.guarantee`) and for SVI wings
(:func:`amopt.volsurface.svi.butterfly_report`).

* Butterfly (density) check on a total-variance smile: Gatheral-Jacquier g(k) >= 0 with
  derivatives by central differences when no analytic derivative is available.
* Calendar check between two slices: w(k, t2) >= w(k, t1) at every grid k (Lemma 2.1 of
  Gatheral-Jacquier; with proportional dividends, total variance is nondecreasing in t at
  fixed forward log-moneyness).
* Crossedness of two slices (Definition 5.1), used as a calibration penalty.
* Price-space checks for quotes, valid for American prices too: call prices nonincreasing and
  convex in strike, put prices nondecreasing and convex. (For American options these follow
  from the value being a supremum over stopping times of payoffs convex and monotone in K; a
  derivation, not a citation; docs/phase5/math-spec.md.)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from amopt.volsurface.svi import g_function

__all__ = [
    "GridCheck",
    "butterfly_grid",
    "calendar_grid",
    "crossedness",
    "price_space_violations",
]

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class GridCheck:
    violations: int
    worst: float  # most negative margin (0 if none)
    at: float  # k (or strike) of the worst violation
    grid: tuple[float, float, int]
    note: str = "finite-grid diagnostic, not a proof"


def butterfly_grid(
    wfun: Callable[[FloatArray], FloatArray],
    k_min: float = -1.5,
    k_max: float = 1.5,
    n: int = 2001,
    tol: float = 1e-9,
) -> GridCheck:
    k = np.linspace(k_min, k_max, n)
    h = k[1] - k[0]
    w = wfun(k)
    wp = wfun(k + h)
    wm = wfun(k - h)
    dw = (wp - wm) / (2 * h)
    d2w = (wp - 2 * w + wm) / (h * h)
    bad_w = w <= 0
    g = np.where(bad_w, -np.inf, g_function(np.where(bad_w, 1.0, w), dw, d2w, k))
    viol = g < -tol
    i = int(np.argmin(g))
    return GridCheck(int(viol.sum()), float(min(g[i], 0.0)), float(k[i]), (k_min, k_max, n))


def calendar_grid(
    w1: Callable[[FloatArray], FloatArray],
    w2: Callable[[FloatArray], FloatArray],
    k_min: float = -1.5,
    k_max: float = 1.5,
    n: int = 2001,
    tol: float = 1e-12,
) -> GridCheck:
    """w2 (later maturity) minus w1 must be >= 0 at every grid k."""
    k = np.linspace(k_min, k_max, n)
    diff = w2(k) - w1(k)
    i = int(np.argmin(diff))
    return GridCheck(
        int((diff < -tol).sum()), float(min(diff[i], 0.0)), float(k[i]), (k_min, k_max, n)
    )


def crossedness(
    w1: Callable[[FloatArray], FloatArray],
    w2: Callable[[FloatArray], FloatArray],
    k_min: float = -1.5,
    k_max: float = 1.5,
    n: int = 2001,
) -> float:
    """max over k of max(0, w1 - w2): zero iff the earlier slice never lies above the later
    one on the grid (the grid version of Gatheral-Jacquier Definition 5.1)."""
    k = np.linspace(k_min, k_max, n)
    return float(np.max(np.maximum(0.0, w1(k) - w2(k))))


def price_space_violations(
    strikes: ArrayLike, prices: ArrayLike, *, call: bool, tol: float = 1e-9
) -> dict[str, int]:
    """Monotonicity and convexity in strike of one expiry's prices (European or American).

    Convexity is checked with the three-point divided difference on non-uniform strikes."""
    K = np.asarray(strikes, dtype=np.float64)
    P = np.asarray(prices, dtype=np.float64)
    o = np.argsort(K)
    K, P = K[o], P[o]
    d = np.diff(P) / np.diff(K)
    mono = int(((d > tol) if call else (d < -tol)).sum())
    conv = int((np.diff(d) < -tol).sum()) if len(d) > 1 else 0
    return {"monotonicity": mono, "convexity": conv}
