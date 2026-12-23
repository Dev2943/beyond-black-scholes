"""Level / skew / curvature / term (LSC) state of an implied-volatility surface (Phase 8).

For one underlying on one day, the observed implied volatilities are summarised by four
numbers fitted by least squares::

    log sigma(m, tau) = a + b m + c m^2 + d log(tau / tau_ref),   m = ln(K / S) / sqrt(tau)

``a`` is the log at-the-money volatility at the reference maturity (21 trading days), ``b``
the skew, ``c`` the curvature and ``d`` the term slope. It is a deliberately small state: it
makes the joint dynamics of the spot and the surface estimable from a few hundred days, and
it is a function of that day's quotes only (no information from any other day). A state is
returned only if at least ``MIN_POINTS`` volatilities on at least two expiries are available
and the fit is well conditioned; otherwise the day has no state (``None``), which a method
reports as a missing input.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray

__all__ = ["MIN_POINTS", "TAU_REF_DAYS", "lsc_fit", "lsc_logvol"]

F64 = NDArray[np.float64]
TAU_REF_DAYS = 21
MIN_POINTS = 6
#: the largest condition number accepted for the design matrix
MAX_COND = 1e6


def lsc_logvol(x: F64, m: F64, tau: F64, dt: float) -> F64:
    """log sigma from a state ``x = (a, b, c, d)`` (or an array of states, last axis 4)."""
    x = np.asarray(x, float)
    lt = np.log(np.asarray(tau, float) / (TAU_REF_DAYS * dt))
    m = np.asarray(m, float)
    return np.asarray(x[..., 0] + x[..., 1] * m + x[..., 2] * m * m + x[..., 3] * lt)


def lsc_fit(m: F64, tau: F64, iv: F64, dt: float) -> F64 | None:
    """The LSC state of one day's volatilities, or None if it is not identified."""
    m, tau, iv = (np.asarray(a, float) for a in (m, tau, iv))
    ok = np.isfinite(m) & np.isfinite(tau) & np.isfinite(iv) & (iv > 0) & (tau > 0)
    if ok.sum() < MIN_POINTS or np.unique(np.round(tau[ok] / dt)).size < 2:
        return None
    mm, tt = m[ok], tau[ok]
    X = np.column_stack([np.ones(mm.size), mm, mm * mm, np.log(tt / (TAU_REF_DAYS * dt))])
    if not math.isfinite(c := float(np.linalg.cond(X))) or c > MAX_COND:
        return None
    beta, *_ = np.linalg.lstsq(X, np.log(iv[ok]), rcond=None)
    return np.asarray(beta, float) if np.all(np.isfinite(beta)) else None
