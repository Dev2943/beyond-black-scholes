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

Pooling (review 2, finding 3): results carry sufficient statistics (:class:`ErrorSummary`), so
MAE, RMSE and bias pool exactly; the median pools only from observation-level errors and is
refused otherwise; implied-volatility results pool on identifiable counts and refuse American
contracts (a European inversion is not an American IV); competing forecasts are compared on
matched rows (:func:`paired_errors`), and missing predictions are refused, never dropped.

Evaluation tracks are kept apart (theoretical pricing accuracy vs calibration fit vs held-out
pricing vs future forecasting): every result carries an :class:`EvaluationTrack`, a
:class:`PriceProvenance` and an exercise style, and :func:`combine` refuses to pool results from
different tracks or provenances. Synthetic counterfactual prices are never labelled as observed
market prices.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

__all__ = [
    "ErrorSummary",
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
    "iv_summary",
    "paired_errors",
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
class ErrorSummary:
    """Sufficient statistics of a set of errors e = prediction - observation (review 2,
    finding 3). MAE, RMSE and bias are recovered exactly from (n, sum e, sum |e|, sum e^2) and
    pool exactly by adding them. Order statistics (median AE) cannot be recovered from
    summaries: they are available only while the observation-level errors are kept."""

    n: int
    sum_err: float
    sum_abs: float
    sum_sq: float
    errors: F | None = None

    @classmethod
    def from_errors(cls, e: ArrayLike, keep: bool = True) -> ErrorSummary:
        x = np.asarray(e, dtype=np.float64).ravel()
        if not np.all(np.isfinite(x)):
            raise ValueError("non-finite errors (align forecasts with paired_errors first)")
        return cls(
            int(x.size),
            float(x.sum()),
            float(np.abs(x).sum()),
            float((x * x).sum()),
            x.copy() if keep else None,
        )

    def values(self) -> dict[str, float]:
        if self.n == 0:
            return {}
        out = {
            "mae": self.sum_abs / self.n,
            "rmse": math.sqrt(self.sum_sq / self.n),
            "bias": self.sum_err / self.n,
        }
        if self.errors is not None:
            out["median_ae"] = float(np.median(np.abs(self.errors)))
        return out


@dataclass(frozen=True)
class MetricResult:
    """One group's errors, labelled with track, provenance, exercise style and quantity
    ("price", "iv", "spread_normalised", ...). ``n_total`` counts the observations attempted:
    for implied volatility it exceeds ``summary.n`` (identifiable pairs only)."""

    track: EvaluationTrack
    provenance: PriceProvenance
    exercise: str  # "european" | "american" | "mixed"
    quantity: str
    summary: ErrorSummary
    n_total: int

    @property
    def n(self) -> int:
        return self.summary.n

    @property
    def values(self) -> dict[str, float]:
        v = self.summary.values()
        if self.n_total:
            v["identifiable_share"] = self.summary.n / self.n_total
        return v


def _a(x: ArrayLike) -> F:
    return np.asarray(x, dtype=np.float64)


def point_metrics(pred: ArrayLike, obs: ArrayLike) -> dict[str, float]:
    """MAE, RMSE, median AE and bias of matched predictions. Non-finite (missing) predictions
    or observations are REFUSED: silently dropping them could improve the reported accuracy
    (use :func:`paired_errors` to align forecasts and report coverage)."""
    p, y = _a(pred), _a(obs)
    if p.shape != y.shape:
        raise ValueError("predictions and observations must be matched one to one")
    if p.size == 0:
        raise ValueError("no observations")
    if not (np.all(np.isfinite(p)) and np.all(np.isfinite(y))):
        raise ValueError("missing (non-finite) predictions or observations: align first")
    return ErrorSummary.from_errors(p - y).values()


def paired_errors(
    obs: ArrayLike, forecasts: Mapping[str, ArrayLike], missing: str = "refuse"
) -> tuple[dict[str, F], dict[str, float], NDArray[np.bool_]]:
    """Errors of competing forecasts on MATCHED observations.

    ``forecasts`` maps a name to predictions aligned with ``obs`` (NaN = no forecast). Every
    forecast is evaluated on the same rows: those where the observation and every forecast
    exist. ``missing="refuse"`` (default) raises if any forecast misses a row another one
    covers; ``"intersect"`` evaluates all on the common rows and reports each forecast's
    coverage, so a forecast cannot look better by abstaining on hard cases.
    Returns (errors by name, coverage by name, mask of common rows)."""
    y = _a(obs).ravel()
    preds = {k: _a(v).ravel() for k, v in forecasts.items()}
    if not preds or any(v.shape != y.shape for v in preds.values()):
        raise ValueError("every forecast must be aligned with the observations")
    ok_y = np.isfinite(y)
    cov = {k: float(np.mean(np.isfinite(v)[ok_y])) if ok_y.any() else 0.0 for k, v in preds.items()}
    common = ok_y.copy()
    for v in preds.values():
        common &= np.isfinite(v)
    if missing == "refuse" and any(c < 1.0 for c in cov.values()):
        raise ValueError(f"forecasts miss observations (coverage {cov}); use missing='intersect'")
    if missing not in ("refuse", "intersect"):
        raise ValueError("missing must be 'refuse' or 'intersect'")
    if not common.any():
        raise ValueError("no observation is covered by every forecast")
    return {k: v[common] - y[common] for k, v in preds.items()}, cov, common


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


def iv_summary(
    pred_price: ArrayLike,
    obs_price: ArrayLike,
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    r: float,
    q: float,
    is_call: ArrayLike,
    *,
    exercise: str,
) -> tuple[ErrorSummary, int]:
    """Implied-volatility errors where BOTH prices are identifiable, with the number of pairs
    attempted. EUROPEAN contracts only: a European BSM inversion of an American price is not an
    American implied volatility, so American contracts are refused until an American-model
    inversion is provided."""
    if exercise != "european":
        raise ValueError(
            "American implied volatility needs an American-model inversion; the "
            "European BSM inversion is not valid for American prices"
        )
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
    return ErrorSummary.from_errors(np.array(errs)), int(pp.size)


def iv_errors(
    pred_price: ArrayLike,
    obs_price: ArrayLike,
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    r: float,
    q: float,
    is_call: ArrayLike,
    *,
    exercise: str = "european",
) -> dict[str, float]:
    """Summary of :func:`iv_summary` (keys prefixed iv_), with the identifiable share."""
    summ, n = iv_summary(pred_price, obs_price, S, K, T, r, q, is_call, exercise=exercise)
    out = {"identifiable_share": summ.n / n if n else 0.0, "n_identifiable": float(summ.n)}
    out |= {f"iv_{k}": v for k, v in summ.values().items()}
    return out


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


def combine(results: Sequence[MetricResult], require: Sequence[str] = ()) -> MetricResult:
    """Pool groups exactly, ONLY within one track, one provenance and one quantity.

    Sufficient statistics are added, so MAE, RMSE and bias equal those of the pooled
    observations (review 2, finding 3: averaging per-group RMSEs by counts was wrong). The
    median is pooled only if every group kept its observation-level errors; otherwise it is
    omitted, and requesting it in ``require`` raises. Implied-volatility groups pool on their
    identifiable counts. Mixing exercise styles is allowed and labelled "mixed"."""
    if not results:
        raise ValueError("nothing to combine")
    for attr, what in (
        ("track", "evaluation tracks"),
        ("provenance", "price provenances"),
        ("quantity", "quantities"),
    ):
        kinds = {getattr(r, attr) for r in results}
        if len(kinds) > 1:
            raise ValueError(f"refusing to pool different {what}: {sorted(map(str, kinds))}")
    keep = all(r.summary.errors is not None for r in results)
    errors = np.concatenate([r.summary.errors for r in results]) if keep else None
    pooled = ErrorSummary(
        sum(r.summary.n for r in results),
        sum(r.summary.sum_err for r in results),
        sum(r.summary.sum_abs for r in results),
        sum(r.summary.sum_sq for r in results),
        errors,
    )
    if "median_ae" in require and errors is None:
        raise ValueError("median AE cannot be pooled from summaries: keep observation errors")
    ex = {r.exercise for r in results}
    first = results[0]
    return MetricResult(
        first.track,
        first.provenance,
        ex.pop() if len(ex) == 1 else "mixed",
        first.quantity,
        pooled,
        sum(r.n_total for r in results),
    )
