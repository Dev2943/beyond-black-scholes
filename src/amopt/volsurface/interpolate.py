"""Interpolation across maturities and extrapolation limits (Phase 5C).

Source: Gatheral and Jacquier (2014), Section 5.1 (Lemma 5.1, eqs. 5.1-5.3) and the
extrapolation paragraph that follows (read 2026-12-22).

Between two fitted slices t1 < t2, both free of butterfly arbitrage and not crossed
(w(k, t2) >= w(k, t1)), interpolate in **normalised call-price space** at fixed forward
log-moneyness k:

    c_t(k) = alpha_t c_1(k) + (1 - alpha_t) c_2(k),
    alpha_t = (sqrt(theta_2) - sqrt(theta_t)) / (sqrt(theta_2) - sqrt(theta_1)) in [0, 1],

where c = C/F is the undiscounted Black call per unit forward, c(k, w) = N(d1) - e^k N(d2)
(the paper interpolates C/K; at fixed k, C/K = c e^{-k}, so the two rules are the same),
and theta_t is the ATM total variance interpolated monotonically between theta_1 and theta_2
(here linearly in t). Lemma 5.1 shows the interpolated surface is free of static arbitrage;
the total variance w(k, t) is recovered by inverting c. Interpolating total variance directly
is NOT covered by that lemma, which is why price space is used.

Before the first slice the paper interpolates between t0 = 0 (intrinsic value, theta_0 = 0)
and t1 with the same rule. Beyond the last slice it extends with
w(k, t) = w(k, t_n) + theta_t - theta_{t_n} for a nondecreasing theta_t, which is free of
static arbitrage if the last slice is free of butterfly arbitrage (Theorem 4.3); here theta_t is
extended linearly with the last segment's slope (at least zero).

Supported domain (documented extrapolation limits): k in [k_min, k_max] of the calibration
data widened by ``k_margin``, and t in (0, t_n * (1 + t_extend)]. Requests outside raise
:class:`ExtrapolationError` instead of silently returning numbers.

Validation (Phase 5 review). A surface is checked when it is BUILT, on a grid over the
supported k range: every slice must be positive and finite, ATM total variance must strictly
increase (Lemma 5.1 divides by sqrt(theta_2) - sqrt(theta_1)), and adjacent slices must not
cross (a calendar arbitrage the lemma assumes away). These are finite-grid checks, not proofs.
Where an interpolated OTM price falls below double precision the total variance cannot be
recovered, and :class:`NotIdentifiableError` is raised instead of returning w = 0.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import brentq
from scipy.special import ndtr

__all__ = [
    "ExtrapolationError",
    "NotIdentifiableError",
    "SliceSurface",
    "normalized_call",
    "normalized_otm",
    "total_variance_from_call",
    "total_variance_from_otm",
]

FloatArray = NDArray[np.float64]


class ExtrapolationError(ValueError):
    pass


class NotIdentifiableError(ValueError):
    """The price carries no recoverable information about w (it underflowed)."""


def normalized_call(k: ArrayLike, w: ArrayLike) -> FloatArray:
    """Undiscounted Black call per unit forward at log-moneyness k and total variance w."""
    kk = np.asarray(k, dtype=np.float64)
    ww = np.asarray(w, dtype=np.float64)
    out = np.maximum(1.0 - np.exp(kk), 0.0)
    pos = ww > 0
    sw = np.sqrt(np.where(pos, ww, 1.0))
    d1 = -kk / sw + sw / 2
    d2 = d1 - sw
    val = ndtr(d1) - np.exp(kk) * ndtr(d2)
    return np.where(pos, val, out)


def normalized_otm(k: ArrayLike, w: ArrayLike) -> FloatArray:
    """Out-of-the-money normalised price: the call for k >= 0, the put for k < 0.

    By put-call parity c - p = 1 - e^k (independent of w), so interpolating or inverting the
    OTM price is the same rule as for the call, without the cancellation that makes an
    in-the-money call's time value vanish below double precision."""
    kk = np.asarray(k, dtype=np.float64)
    ww = np.asarray(w, dtype=np.float64)
    pos = ww > 0
    sw = np.sqrt(np.where(pos, ww, 1.0))
    d1 = -kk / sw + sw / 2
    d2 = d1 - sw
    call = ndtr(d1) - np.exp(kk) * ndtr(d2)
    put = np.exp(kk) * ndtr(-d2) - ndtr(-d1)
    return np.where(pos, np.where(kk >= 0, call, put), 0.0)


def total_variance_from_call(k: float, c: float, w_hi: float = 25.0) -> float:
    """Invert :func:`normalized_call` for w at one k (via the OTM price)."""
    return total_variance_from_otm(k, c - max(1.0 - math.exp(k), 0.0) if k < 0 else c, w_hi)


def total_variance_from_otm(k: float, o: float, w_hi: float = 25.0) -> float:
    """Invert :func:`normalized_otm` for w at one k (monotone in w).

    ``o = 0`` means w = 0 only at the money; away from it a zero OTM price is an underflow
    and the total variance is not identifiable (raises :class:`NotIdentifiableError`)."""
    if not (math.isfinite(k) and math.isfinite(o)):
        raise ValueError("k and the price must be finite")
    if o < 0.0:
        raise ValueError("a negative OTM price")
    if o == 0.0:
        if k == 0.0:
            return 0.0
        raise NotIdentifiableError(
            f"OTM price at k={k:.4g} is below double precision: w is not identifiable"
        )
    cap = 1.0 if k >= 0 else math.exp(k)
    if o >= cap:
        raise ValueError("OTM normalised price above its no-arbitrage bound")

    def f(w: float) -> float:
        return float(normalized_otm(k, w)) - o

    while f(w_hi) < 0:
        w_hi *= 2
        if w_hi > 1e4:
            raise ValueError("no total variance reproduces this price")
    return float(brentq(f, 1e-16, w_hi, xtol=1e-16, rtol=1e-13))


@dataclass(frozen=True)
class SliceSurface:
    """Fitted slices w_i(k) at maturities t_i, with Lemma 5.1 interpolation in between."""

    t: tuple[float, ...]
    slices: tuple[Callable[[FloatArray], FloatArray], ...]
    k_range: tuple[float, float]
    k_margin: float = 0.25
    t_extend: float = 0.25

    def __post_init__(self) -> None:
        if len(self.t) != len(self.slices) or not self.t:
            raise ValueError("t and slices must be non-empty and of equal length")
        if not all(math.isfinite(x) and x > 0 for x in self.t):
            raise ValueError("maturities must be positive and finite")
        if any(b <= a for a, b in zip(self.t, self.t[1:], strict=False)):
            raise ValueError("maturities must be strictly increasing")
        lo, hi = self.k_range
        if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
            raise ValueError("k_range must be finite and ordered")
        grid = np.linspace(lo - self.k_margin, hi + self.k_margin, 201)
        ws = [np.asarray(f(grid), dtype=np.float64) for f in self.slices]
        for i, w in enumerate(ws):
            if w.shape != grid.shape or not np.all(np.isfinite(w)) or not np.all(w > 0):
                raise ValueError(f"slice {i}: total variance must be positive and finite")
        th = [self.theta(i) for i in range(len(self.t))]
        if any(b <= a for a, b in itertools.pairwise(th)):
            raise ValueError("ATM total variance must strictly increase across slices (Lemma 5.1)")
        for i in range(len(ws) - 1):
            gap = float(np.min(ws[i + 1] - ws[i]))
            if gap < -1e-12:
                raise ValueError(
                    f"slices {i} and {i + 1} cross (calendar arbitrage on the grid, "
                    f"min w_{i + 1} - w_{i} = {gap:.3g})"
                )

    def theta(self, i: int) -> float:
        return float(self.slices[i](np.array([0.0]))[0])

    def _theta_t(self, t: float) -> float:
        ts = [0.0, *self.t]
        th = [0.0, *(self.theta(i) for i in range(len(self.t)))]
        if t <= ts[-1]:
            return float(np.interp(t, ts, th))
        slope = max(0.0, (th[-1] - th[-2]) / (ts[-1] - ts[-2]))
        return th[-1] + slope * (t - ts[-1])

    def _check(self, k: FloatArray, t: float) -> None:
        lo, hi = self.k_range
        if np.any(k < lo - self.k_margin) or np.any(k > hi + self.k_margin):
            raise ExtrapolationError(
                f"k outside [{lo - self.k_margin:.3g}, {hi + self.k_margin:.3g}]"
            )
        if not 0 < t <= self.t[-1] * (1 + self.t_extend):
            raise ExtrapolationError(
                f"t={t:.4g} outside (0, {self.t[-1] * (1 + self.t_extend):.4g}]"
            )

    def w(self, k: ArrayLike, t: float) -> FloatArray:
        kk = np.atleast_1d(np.asarray(k, dtype=np.float64))
        self._check(kk, t)
        for i, ti in enumerate(self.t):
            if math.isclose(t, ti, rel_tol=0, abs_tol=1e-14):
                return self.slices[i](kk)
        if t > self.t[-1]:
            return self.slices[-1](kk) + self._theta_t(t) - self.theta(len(self.t) - 1)
        j = int(np.searchsorted(self.t, t))
        th_t = self._theta_t(t)
        if j == 0:
            th1, th2 = 0.0, self.theta(0)
            c1 = normalized_otm(kk, np.zeros_like(kk))
            c2 = normalized_otm(kk, self.slices[0](kk))
        else:
            th1, th2 = self.theta(j - 1), self.theta(j)
            c1 = normalized_otm(kk, self.slices[j - 1](kk))
            c2 = normalized_otm(kk, self.slices[j](kk))
        if th2 <= th1:
            raise ValueError("ATM total variance must increase between slices for Lemma 5.1")
        alpha = (math.sqrt(th2) - math.sqrt(th_t)) / (math.sqrt(th2) - math.sqrt(th1))
        c = alpha * c1 + (1 - alpha) * c2
        return np.array(
            [total_variance_from_otm(float(a), float(b)) for a, b in zip(kk, c, strict=True)]
        )
