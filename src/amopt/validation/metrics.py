"""Forecast and pricing evaluation metrics (Phase 2V-C).

Point metrics: MAE, RMSE, median absolute error, bias. Pricing errors are normalised three ways
(handover Part 3 metrics; Part 4 section 1 item 9):
  dollar error e = p - y; relative error e / max(|y|, floor); spread-normalised e / h with
  h = max(half-spread, floor) (the residual target convention of the handover).
Bid-ask-aware evaluation: whether the forecast lies inside [bid, ask], and the distance outside
the quote (zero inside), in dollars and in half-spreads. A forecast inside the spread is not
penalised beyond what the quote can resolve.
Implied-volatility errors only where identifiable: the forecast and the observation are both
inverted with amopt.pricing.iv; pairs where either inversion is not SUCCESS are excluded and
counted (identifiable share).
Probabilistic: pinball (quantile) loss; CRPS for a predictive sample (energy form,
E|X - y| - 0.5 E|X - X'|, with the unbiased "fair" variant) and the closed form for a Gaussian
predictive distribution; central-interval coverage and sharpness (mean width); the interval
score of Gneiting & Raftery (2007), which is proper for central intervals.

Evaluation tracks are kept apart (theoretical pricing accuracy vs calibration fit vs held-out
pricing vs future forecasting): every result carries an :class:`EvaluationTrack`, a
:class:`PriceProvenance` and an exercise style, and :func:`combine` refuses to pool results from
different tracks or provenances. Synthetic counterfactual prices are never labelled as observed
market prices.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

__all__ = [
    "EvaluationTrack",
    "MetricResult",
    "PriceProvenance",
    "bid_ask_metrics",
    "combine",
    "coverage",
    "crps_gaussian",
    "crps_sample",
    "interval_score",
    "iv_errors",
    "pinball_loss",
    "point_metrics",
    "pricing_errors",
]

F = NDArray[np.float64]


class EvaluationTrack(StrEnum):
    THEORETICAL_PRICING = "theoretical_pricing"  # engine vs independent reference (numerical)
    CALIBRATION_FIT = "calibration_fit"  # in-sample reproduction of calibration quotes
    HELD_OUT_PRICING = "held_out_pricing"  # same date, contracts not used in calibration
    FUTURE_FORECAST = "future_forecast"  # prices at t + h from information at t


class PriceProvenance(StrEnum):
    OBSERVED_MARKET = "observed_market"  # genuine quotes from a licensed or collected source
    SYNTHETIC = "synthetic"  # generated (amopt.validation.synthetic or simulations)
    SYNTHETIC_COUNTERFACTUAL = "synthetic_counterfactual"  # e.g. a European price for a listed
    # American contract: a model counterfactual, never an observation


@dataclass(frozen=True)
class MetricResult:
    track: EvaluationTrack
    provenance: PriceProvenance
    exercise: str  # "european" | "american" | "mixed"
    values: dict[str, float]
    n: int


def _a(x: ArrayLike) -> F:
    return np.asarray(x, dtype=np.float64)


def point_metrics(pred: ArrayLike, obs: ArrayLike) -> dict[str, float]:
    e = _a(pred) - _a(obs)
    if e.size == 0:
        raise ValueError("no observations")
    return {
        "mae": float(np.mean(np.abs(e))),
        "rmse": float(np.sqrt(np.mean(e * e))),
        "median_ae": float(np.median(np.abs(e))),
        "bias": float(np.mean(e)),
    }


def pricing_errors(
    pred: ArrayLike,
    obs: ArrayLike,
    bid: ArrayLike | None = None,
    ask: ArrayLike | None = None,
    rel_floor: float = 0.05,
    spread_floor: float = 0.005,
) -> dict[str, F]:
    """Per-quote errors: dollar, relative (floor on |y| avoids dividing by near-zero prices)
    and spread-normalised (h = max(half-spread, floor)), when bid/ask are given."""
    p, y = _a(pred), _a(obs)
    e = p - y
    out = {"dollar": e, "relative": e / np.maximum(np.abs(y), rel_floor)}
    if bid is not None and ask is not None:
        h = np.maximum(0.5 * (_a(ask) - _a(bid)), spread_floor)
        out["spread_normalised"] = e / h
    return out


def bid_ask_metrics(
    pred: ArrayLike, bid: ArrayLike, ask: ArrayLike, spread_floor: float = 0.005
) -> dict[str, float]:
    p, b, a = _a(pred), _a(bid), _a(ask)
    if np.any(b > a):
        raise ValueError("crossed quotes must be screened out before evaluation")
    outside = np.maximum(b - p, 0.0) + np.maximum(p - a, 0.0)
    h = np.maximum(0.5 * (a - b), spread_floor)
    return {
        "inside_share": float(np.mean(outside == 0.0)),
        "mean_outside_dollar": float(np.mean(outside)),
        "mean_outside_half_spreads": float(np.mean(outside / h)),
    }


def iv_errors(
    pred_price: ArrayLike,
    obs_price: ArrayLike,
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    r: float,
    q: float,
    is_call: ArrayLike,
) -> dict[str, float]:
    """Implied-volatility error where BOTH prices are identifiable (European BSM inversion)."""
    from amopt.pricing.iv import IVStatus, implied_vol

    pp, op, s, k, t = np.broadcast_arrays(_a(pred_price), _a(obs_price), _a(S), _a(K), _a(T))
    c = np.broadcast_to(np.asarray(is_call, dtype=bool), pp.shape)
    errs = []
    for i in range(pp.size):
        args = (float(s.flat[i]), float(k.flat[i]), float(t.flat[i]), r, q)
        a = implied_vol(float(pp.flat[i]), *args, is_call=bool(c.flat[i]))
        b = implied_vol(float(op.flat[i]), *args, is_call=bool(c.flat[i]))
        if a.status is IVStatus.SUCCESS and b.status is IVStatus.SUCCESS:
            errs.append(a.iv - b.iv)
    n = pp.size
    if not errs:
        return {"identifiable_share": 0.0, "n_identifiable": 0.0}
    e = np.array(errs)
    return {
        "identifiable_share": len(errs) / n,
        "n_identifiable": float(len(errs)),
        "iv_mae": float(np.mean(np.abs(e))),
        "iv_rmse": float(np.sqrt(np.mean(e * e))),
        "iv_bias": float(np.mean(e)),
    }


def pinball_loss(q_pred: ArrayLike, obs: ArrayLike, tau: float) -> float:
    if not 0.0 < tau < 1.0:
        raise ValueError("tau must be in (0, 1)")
    u = _a(obs) - _a(q_pred)
    return float(np.mean(np.maximum(tau * u, (tau - 1.0) * u)))


def crps_sample(samples: ArrayLike, obs: ArrayLike, fair: bool = False) -> F:
    """CRPS of a predictive sample per observation. ``samples`` has shape (n_obs, m).
    Energy form E|X - y| - 0.5 E|X - X'|; ``fair`` uses m(m - 1) in the second term
    (unbiased for the CRPS of the distribution the sample was drawn from)."""
    X = np.atleast_2d(_a(samples))
    y = _a(obs).reshape(-1)
    if X.shape[0] != y.size:
        raise ValueError("samples must have one row per observation")
    m = X.shape[1]
    t1 = np.mean(np.abs(X - y[:, None]), axis=1)
    Xs = np.sort(X, axis=1)
    i = np.arange(1, m + 1)
    # sum_{j,k} |x_j - x_k| = 2 sum_i (2i - m - 1) x_(i)
    pair_sum = 2.0 * np.sum((2 * i - m - 1) * Xs, axis=1)
    t2 = pair_sum / (m * (m - 1)) if fair else pair_sum / (m * m)
    out: F = t1 - 0.5 * t2
    return out


def crps_gaussian(mu: ArrayLike, sigma: ArrayLike, obs: ArrayLike) -> F:
    """Closed form (Gneiting et al. 2005): sigma [z (2 Phi(z) - 1) + 2 phi(z) - 1/sqrt(pi)]."""
    m, s, y = _a(mu), _a(sigma), _a(obs)
    if np.any(s <= 0):
        raise ValueError("sigma must be positive")
    z = (y - m) / s
    pdf = np.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)
    out: F = s * (z * (2.0 * ndtr(z) - 1.0) + 2.0 * pdf - 1.0 / math.sqrt(math.pi))
    return out


def coverage(lower: ArrayLike, upper: ArrayLike, obs: ArrayLike) -> dict[str, float]:
    lo, up, y = _a(lower), _a(upper), _a(obs)
    if np.any(lo > up):
        raise ValueError("lower above upper")
    inside = (y >= lo) & (y <= up)
    return {
        "coverage": float(np.mean(inside)),
        "mean_width": float(np.mean(up - lo)),
        "below": float(np.mean(y < lo)),
        "above": float(np.mean(y > up)),
    }


def interval_score(lower: ArrayLike, upper: ArrayLike, obs: ArrayLike, alpha: float) -> float:
    """Gneiting-Raftery interval score for a central (1 - alpha) interval (proper)."""
    lo, up, y = _a(lower), _a(upper), _a(obs)
    pen = (2.0 / alpha) * (np.maximum(lo - y, 0.0) + np.maximum(y - up, 0.0))
    return float(np.mean((up - lo) + pen))


def combine(results: Sequence[MetricResult]) -> MetricResult:
    """Pool metric dictionaries by observation-weighted mean, ONLY within one track and one
    provenance. Mixing exercise styles is allowed and labelled "mixed"."""
    if not results:
        raise ValueError("nothing to combine")
    tracks = {r.track for r in results}
    provs = {r.provenance for r in results}
    if len(tracks) > 1:
        raise ValueError(f"refusing to pool different evaluation tracks: {sorted(tracks)}")
    if len(provs) > 1:
        raise ValueError(f"refusing to pool different price provenances: {sorted(provs)}")
    keys = set.intersection(*(set(r.values) for r in results))
    n = sum(r.n for r in results)
    vals = {k: sum(r.values[k] * r.n for r in results) / n for k in sorted(keys)}
    ex = {r.exercise for r in results}
    return MetricResult(
        results[0].track, results[0].provenance, ex.pop() if len(ex) == 1 else "mixed", vals, n
    )
