"""Statistical inference for forecast comparison (Phase 2V-D).

Handover Part 4, section 1 item 7 ("Dependence") and section 3 item 4 ("Statistical power"):

* the unit of analysis is the DATE, not the contract: losses are averaged equally within each
  (date, underlying) chain, then across underlyings per date (:func:`date_level`). Thousands of
  options on one date share that date's market move and are one observation, not thousands;
* Diebold-Mariano on the date-level loss differential with a HAC long-run variance, lag >= h - 1
  for overlapping h-day targets (:func:`dm_test`); default: truncated kernel at lag h - 1
  (Bartlett available); the Harvey-Leybourne-Newbold correction with Student-t reference;
* a time-block bootstrap that resamples whole dates (all contracts of a date together, so the
  cross-sectional dependence is preserved); default block max(3h, 5) (:func:`default_block`,
  :func:`moving_blocks`, :func:`bootstrap_mean`, :func:`bootstrap_panel_mean`);
* the defaults come from the Phase 2V-D study: the handover minimums (Bartlett lag h - 1, block h)
  over-rejected under overlap (docs/phase2v/inference.md);
* Holm's step-down correction over the pre-registered primary family (:func:`holm`);
* minimum detectable effect delta_min = (z_{1 - alpha'/2} + z_{1 - beta}) sqrt(LRV / N) and the
  matching N for a target effect (:func:`mde`, :func:`required_dates`), confirmed by simulation:
  resample the development loss differential by block bootstrap, inject the effect, measure the
  rejection rate (:func:`simulated_power`).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.stats import norm
from scipy.stats import t as student_t

from amopt.core.seeds import generator

__all__ = [
    "DMResult",
    "bootstrap_mean",
    "bootstrap_panel_mean",
    "date_level",
    "default_block",
    "default_lag",
    "dm_test",
    "holm",
    "mde",
    "moving_blocks",
    "newey_west_lrv",
    "required_dates",
    "simulated_power",
]

F = NDArray[np.float64]


def date_level(
    dates: ArrayLike, losses: ArrayLike, underlyings: ArrayLike | None = None
) -> tuple[NDArray[np.int64], F]:
    """Equal-weighted mean within each (date, underlying), then mean across underlyings per date.
    Returns (sorted unique dates, one loss per date). Invariant to row order within a date and
    to the number of contracts per chain."""
    d = np.asarray(dates)
    x = np.asarray(losses, dtype=np.float64)
    u = np.zeros(d.shape, dtype=np.int64) if underlyings is None else np.asarray(underlyings)
    if not (d.shape == x.shape == u.shape):
        raise ValueError("dates, losses and underlyings must have the same shape")
    if not np.all(np.isfinite(x)):
        raise ValueError("losses must be finite (screen or drop missing targets first)")
    out_d = np.unique(d)
    out = np.empty(out_d.size)
    for i, di in enumerate(out_d):
        m = d == di
        chains = [float(np.mean(x[m & (u == ui)])) for ui in np.unique(u[m])]
        out[i] = float(np.mean(chains))
    return out_d.astype(np.int64), out


def default_lag(n: int, horizon: int) -> int:
    """max(h - 1, floor(4 (n / 100)^(2/9))): at least the overlap, plus the usual automatic lag."""
    return max(horizon - 1, int(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0))))  # noqa: RUF046


def newey_west_lrv(d: ArrayLike, lag: int, kernel: str = "bartlett") -> float:
    """Long-run variance of a series (demeaned). ``kernel``: "bartlett" (Newey-West weights
    1 - k/(L+1); non-negative by construction) or "rectangular" (truncated, weights 1: exact for
    an MA(L) series, as in Diebold & Mariano's original lag h - 1 proposal, but it can be
    negative in a sample; callers handle that)."""
    x = np.asarray(d, dtype=np.float64)
    x = x - x.mean()
    n = x.size
    if lag < 0 or lag >= n:
        raise ValueError("need 0 <= lag < n")
    if kernel not in ("bartlett", "rectangular"):
        raise ValueError("kernel must be 'bartlett' or 'rectangular'")
    v = float(x @ x) / n
    for k in range(1, lag + 1):
        w = 1.0 if kernel == "rectangular" else 1.0 - k / (lag + 1.0)
        v += 2.0 * w * float(x[k:] @ x[:-k]) / n
    return v


@dataclass(frozen=True)
class DMResult:
    mean: float
    stat: float
    p_value: float
    lag: int
    n: int
    lrv: float
    kernel: str = "bartlett"
    fallback: bool = False  # rectangular LRV was not positive; Bartlett used instead


def dm_test(
    d: ArrayLike,
    horizon: int = 1,
    lag: int | None = None,
    hln: bool = True,
    alternative: str = "two-sided",
    kernel: str = "rectangular",
) -> DMResult:
    """Diebold-Mariano test of E[d] = 0 for a date-level loss differential d (candidate minus
    benchmark; negative mean = candidate better). ``alternative``: "two-sided", "less"
    (candidate better) or "greater".

    Default policy (Phase 2V-D, confirmed on a fresh seed, docs/phase2v/inference.md): the
    truncated (rectangular) kernel at lag h - 1 for h > 1 (the automatic lag for h = 1), with a
    Bartlett fallback if that estimate is not positive. The handover minimum "Bartlett with lag
    >= h - 1" over-rejected (size 0.09 at h = 5 with 500 dates) because Bartlett weights
    under-state the long-run variance of an MA(h - 1) differential."""
    x = np.asarray(d, dtype=np.float64)
    n = x.size
    if n < 3:
        raise ValueError("too few dates")
    if lag is None:
        L = horizon - 1 if (kernel == "rectangular" and horizon > 1) else default_lag(n, horizon)
    else:
        L = lag
    if horizon - 1 > L:
        raise ValueError("lag below h - 1 under-states the variance of overlapping targets")
    lrv = newey_west_lrv(x, L, kernel)
    fallback = False
    if kernel == "rectangular" and lrv <= 0.0:
        lrv, fallback = newey_west_lrv(x, L, "bartlett"), True
    if lrv <= 0.0:
        return DMResult(float(x.mean()), math.nan, math.nan, L, n, lrv, kernel, fallback)
    stat = float(x.mean()) / math.sqrt(lrv / n)
    if hln:  # Harvey, Leybourne & Newbold (1997), with t_{n-1}
        stat *= math.sqrt((n + 1 - 2 * horizon + horizon * (horizon - 1) / n) / n)

    def cdf(z: float) -> float:
        return float(student_t.cdf(z, n - 1)) if hln else float(norm.cdf(z))

    if alternative == "two-sided":
        p = 2.0 * min(cdf(stat), 1.0 - cdf(stat))
    elif alternative == "less":
        p = cdf(stat)
    elif alternative == "greater":
        p = 1.0 - cdf(stat)
    else:
        raise ValueError("alternative must be two-sided, less or greater")
    return DMResult(float(x.mean()), stat, p, L, n, lrv, kernel, fallback)


def default_block(horizon: int) -> int:
    """Bootstrap block length max(3h, 5) (Phase 2V-D: blocks of length h under-cover)."""
    return max(3 * horizon, 5)


def moving_blocks(n: int, block: int, rng: np.random.Generator) -> NDArray[np.int64]:
    """Circular moving-block bootstrap: indices of one resample of length n."""
    if not 1 <= block <= n:
        raise ValueError("need 1 <= block <= n")
    k = -(-n // block)
    starts = rng.integers(0, n, size=k)
    idx = (starts[:, None] + np.arange(block)[None, :]) % n
    return idx.ravel()[:n].astype(np.int64)


def bootstrap_mean(
    d: ArrayLike, block: int, reps: int, seed: int, alpha: float = 0.05
) -> dict[str, float]:
    """Percentile CI for the mean and a two-sided p-value for mean = 0 (centred resamples)."""
    x = np.asarray(d, dtype=np.float64)
    rng = generator(seed, "inference/bootstrap_mean")
    means = np.array([x[moving_blocks(x.size, block, rng)].mean() for _ in range(reps)])
    m = float(x.mean())
    centred = means - m
    p = float((1 + np.sum(np.abs(centred) >= abs(m))) / (reps + 1))
    lo, hi = np.quantile(means, [alpha / 2, 1 - alpha / 2])
    return {"mean": m, "ci_low": float(lo), "ci_high": float(hi), "p_value": p}


def bootstrap_panel_mean(
    dates: ArrayLike, values: ArrayLike, block: int, reps: int, seed: int, alpha: float = 0.05
) -> dict[str, float]:
    """Block bootstrap over DATES of a contract-level panel: every resampled date brings all of
    its contracts (cross-sectional dependence preserved); the statistic is the date-level mean."""
    ud, dl = date_level(dates, values)
    return bootstrap_mean(dl, block, reps, seed, alpha) | {"n_dates": float(ud.size)}


def holm(p_values: Sequence[float], alpha: float = 0.05) -> tuple[list[bool], list[float]]:
    """Holm step-down: (reject?, adjusted p) in the input order. Controls the family-wise error
    rate at alpha under arbitrary dependence."""
    p = np.asarray(p_values, dtype=np.float64)
    if np.any((p < 0) | (p > 1)) or p.size == 0:
        raise ValueError("p-values must lie in [0, 1]")
    m = p.size
    order = np.argsort(p, kind="stable")
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        adj[i] = running
    return [bool(a <= alpha) for a in adj], [float(a) for a in adj]


def mde(lrv: float, n: int, alpha: float = 0.05, power: float = 0.8, family: int = 1) -> float:
    """delta_min = (z_{1 - alpha'/2} + z_{1 - beta}) sqrt(LRV / N), alpha' = alpha / family
    (Bonferroni, the conservative bound on Holm's first step)."""
    a = alpha / family
    return (norm.ppf(1 - a / 2) + norm.ppf(power)) * math.sqrt(lrv / n)


def required_dates(
    delta: float, lrv: float, alpha: float = 0.05, power: float = 0.8, family: int = 1
) -> int:
    a = alpha / family
    return math.ceil(((norm.ppf(1 - a / 2) + norm.ppf(power)) ** 2) * lrv / delta**2)


def simulated_power(
    d_dev: ArrayLike,
    effect: float,
    horizon: int,
    block: int,
    reps: int,
    seed: int,
    alpha: float = 0.05,
    test: Callable[[F], float] | None = None,
) -> float:
    """Rejection rate of the DM test when the development differential is block-resampled,
    re-centred to zero and shifted by ``effect`` (the handover's confirmation step)."""
    x = np.asarray(d_dev, dtype=np.float64)
    x = x - x.mean()
    rng = generator(seed, "inference/power")
    tst = test or (lambda s: dm_test(s, horizon).p_value)
    rej = 0
    for _ in range(reps):
        s = x[moving_blocks(x.size, block, rng)] + effect
        rej += tst(s) <= alpha
    return rej / reps
