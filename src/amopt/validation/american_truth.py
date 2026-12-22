"""Ground truth for de-Americanization studies: American prices under a deterministic,
time-varying volatility sigma(t), where constant-volatility de-Americanization is NOT exact.

Under sigma(t) the European price depends only on the total variance V = int_0^T sigma^2 dt
(BSM with sigma_eff = sqrt(V / T)), but the American price depends on *when* the variance
arrives, because the exercise decision is taken along the way. So a constant-sigma engine that
matches an American quote implies a European-equivalent price that differs from the true
European price. That difference is the de-Americanization error this module lets us measure.

Method: a recombining binomial tree in *variance time*. Steps carry equal variance v = V / n
(u = e^{sqrt v}, d = 1/u), so the tree recombines although sigma varies; step i spans the
calendar interval [t_i, t_{i+1}] with int sigma^2 = v, and uses that interval's drift and
discounting (p_i = (e^{(r-q) dt_i} - d) / (u - d)). With constant sigma it is exactly the CRR
tree. Continuous dividend yield only (no cash dividends). This is a validation instrument for
studies, not a production engine.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

__all__ = ["effective_vol", "variance_time_tree"]


def _times(sig: Callable[[float], float], T: float, n: int) -> tuple[np.ndarray, float]:
    grid = np.linspace(0.0, T, 20_001)
    s2 = np.array([sig(t) ** 2 for t in grid])
    cum = np.concatenate([[0.0], np.cumsum(0.5 * (s2[1:] + s2[:-1]) * np.diff(grid))])
    V = float(cum[-1])
    targets = np.linspace(0.0, V, n + 1)
    return np.interp(targets, cum, grid), V


def effective_vol(sig: Callable[[float], float], T: float) -> float:
    """sqrt(int_0^T sigma^2 dt / T): the European-relevant constant volatility."""
    _, V = _times(sig, T, 1)
    return math.sqrt(V / T)


def variance_time_tree(S: float, K: float, T: float, r: float, q: float,
                       sig: Callable[[float], float], *, call: bool, american: bool,
                       n: int = 2000) -> float:  # fmt: skip
    if not (S > 0 and K > 0 and T > 0 and n >= 10):
        raise ValueError("need S, K, T > 0 and n >= 10")
    t, V = _times(sig, T, n)
    v = V / n
    u = math.exp(math.sqrt(v))
    d = 1.0 / u
    dt = np.diff(t)
    j = np.arange(n + 1)
    ST = S * u ** (n - 2 * j)
    val = np.maximum(ST - K, 0.0) if call else np.maximum(K - ST, 0.0)
    for i in range(n - 1, -1, -1):
        g = math.exp((r - q) * dt[i])
        p = (g - d) / (u - d)
        if not 0.0 < p < 1.0:
            raise ValueError(f"step {i}: probability {p:.4f} outside (0, 1); increase n")
        val = math.exp(-r * dt[i]) * (p * val[:-1] + (1.0 - p) * val[1:])
        if american:
            Si = S * u ** (i - 2 * np.arange(i + 1))
            val = np.maximum(val, (Si - K) if call else (K - Si))
    return float(val[0])
