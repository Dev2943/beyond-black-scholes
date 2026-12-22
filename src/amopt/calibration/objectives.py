"""Calibration data and objectives (Phase 5E).

A calibration point is one option at forward log-moneyness k and maturity T with a mid
implied volatility and an *uncertainty band* in volatility units:

    tol_i = max(half_spread_iv_i + engine_iv_i, floor),

where ``half_spread_iv`` is half the width of the implied-volatility interval obtained by
inverting the bid and the ask, and ``engine_iv`` is the volatility uncertainty induced by the
pricing engine's own error (for de-Americanized points: American-IV engine error over vega).
Residuals are (sigma_model - sigma_mid) / tol_i, so a model that stays inside the quoted band
pays little and quotes with wide spreads or numerically uncertain inversions count less. This is
weighted least squares in IV space with weights 1/tol^2; IV-space residuals are used because
price-space residuals overweight long-dated and in-the-money options by vega.

Fit quality is always reported in both units (IV error, and price error after Black
repricing) together with the share of points whose model IV lies inside the bid-ask IV
interval. These are **calibration-fit or held-out-pricing** metrics, never forecasting
performance (evaluation tracks of amopt.validation.metrics).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from amopt.volsurface.interpolate import normalized_call

__all__ = ["CalPoint", "SliceData", "black_price", "fit_metrics", "group_slices"]

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class CalPoint:
    T: float
    k: float
    iv_mid: float
    iv_bid: float  # lower IV edge (NaN if the bid gives none: then half-spread uses the ask)
    iv_ask: float
    forward: float
    discount: float
    call: bool
    engine_iv: float = 0.0
    weight_floor: float = 1e-3
    label: str = ""

    @property
    def tol(self) -> float:
        lo = self.iv_bid if math.isfinite(self.iv_bid) else self.iv_mid
        hi = self.iv_ask if math.isfinite(self.iv_ask) else self.iv_mid
        half = 0.5 * max(hi - lo, 0.0)
        return max(half + self.engine_iv, self.weight_floor)

    @property
    def w_mid(self) -> float:
        return self.iv_mid**2 * self.T


@dataclass(frozen=True)
class SliceData:
    T: float
    points: tuple[CalPoint, ...]

    @property
    def k(self) -> FloatArray:
        return np.array([p.k for p in self.points])

    @property
    def iv(self) -> FloatArray:
        return np.array([p.iv_mid for p in self.points])

    @property
    def tol(self) -> FloatArray:
        return np.array([p.tol for p in self.points])


def group_slices(points: Sequence[CalPoint], min_points: int = 5) -> list[SliceData]:
    by: dict[float, list[CalPoint]] = {}
    for p in points:
        by.setdefault(p.T, []).append(p)
    return [
        SliceData(T, tuple(sorted(ps, key=lambda p: p.k)))
        for T, ps in sorted(by.items())
        if len(ps) >= min_points
    ]


def black_price(p: CalPoint, w: float) -> float:
    """Discounted Black price of the point's option at total variance w."""
    c = float(normalized_call(p.k, w)) * p.forward * p.discount
    if p.call:
        return c
    K = p.forward * math.exp(p.k)
    return c - p.discount * (p.forward - K)


def fit_metrics(
    points: Sequence[CalPoint], w_model: Sequence[float] | FloatArray
) -> dict[str, float]:
    """IV RMSE (vol points), mean |IV error| / tol, share inside the bid-ask IV band, price RMSE
    (Black repricing) and price RMSE relative to the mid price."""
    if not points:
        return {"n": 0}
    iv = np.array([math.sqrt(max(w, 0.0) / p.T) for p, w in zip(points, w_model, strict=True)])
    mid = np.array([p.iv_mid for p in points])
    tol = np.array([p.tol for p in points])
    lo = np.array([p.iv_bid if math.isfinite(p.iv_bid) else -np.inf for p in points])
    hi = np.array([p.iv_ask if math.isfinite(p.iv_ask) else np.inf for p in points])
    pm = np.array([black_price(p, w) for p, w in zip(points, w_model, strict=True)])
    po = np.array([black_price(p, p.w_mid) for p in points])
    e = iv - mid
    return {
        "n": float(len(points)),
        "iv_rmse": float(np.sqrt(np.mean(e * e))),
        "iv_mae": float(np.mean(np.abs(e))),
        "mean_abs_err_over_tol": float(np.mean(np.abs(e) / tol)),
        "inside_bid_ask": float(np.mean((iv >= lo - 1e-12) & (iv <= hi + 1e-12))),
        "price_rmse": float(np.sqrt(np.mean((pm - po) ** 2))),
        "price_rel_rmse": float(np.sqrt(np.mean(((pm - po) / np.maximum(po, 1e-8)) ** 2))),
    }
