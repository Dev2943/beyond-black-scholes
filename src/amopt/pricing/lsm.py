"""Least-squares Monte Carlo for Bermudan / American options (Longstaff and Schwartz 2001).

Source: Longstaff and Schwartz, RFS 14(1), 113-147 (read in Phase 2 from the PDF you
supplied; docs/phase2/sources.md L-LS-1). Backward induction over the exercise dates; at each
date the discounted realised future cash flow is regressed, on IN-THE-MONEY paths only, on a
basis of the state (their American-put example: a constant and the first three weighted
Laguerre polynomials of S, 50 exercise dates per year up to and including expiry); a path
exercises where the immediate payoff exceeds the fitted continuation value.

Bias control: the WHOLE exercise policy is fixed from the training paths and then applied,
unchanged, to an independent second set (``price_paths``):

* the regression coefficients at every exercise date are fitted on the training paths;
* the decision to exercise immediately at t = 0 compares the payoff now with the training
  estimate of the continuation value (the in-sample mean of the training cash flows), never
  with the pricing-set estimate. (Phase 6 audit, finding 4: until 5b26894 the result was
  max(pricing estimate, payoff now), which lets the evaluation sample choose the decision and
  so biases the estimate upwards, E[max(X, c)] >= max(E[X], c).)

A fixed policy evaluated on independent paths gives an unbiased estimate of THAT policy's
value, which is no greater than the optimal Bermudan value (any fixed exercise rule is at most
as good as the optimal one), which in turn is no greater than the American value. So ``value``
is an ESTIMATED lower bound: low-biased in expectation, but any single estimate can exceed the
true value by sampling error. ``lower_confidence_95`` = value - 1.645 se is a one-sided 95%
statistical lower bound for the policy value (and so for the Bermudan and American values). It
is a statistical statement, not a guaranteed numerical bound, and it carries no information
about the regression error of the policy. No upper (dual) bound is computed (postponed by the
owner; see the Phase 6 risk register). The in-sample estimate is returned for reference only.

Nothing here knows about a model: paths come from any simulator (``amopt.models.mc``).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

__all__ = ["LSMResult", "basis_laguerre", "basis_poly2d", "lsm_price"]

F64 = NDArray[np.float64]
Basis = Callable[[F64, F64 | None], F64]


def basis_laguerre(x: F64, _v: F64 | None = None) -> F64:
    """Constant plus the first three weighted Laguerre polynomials (Longstaff-Schwartz eq. 2
    family) of the moneyness x = S/K."""
    e = np.exp(-x / 2)
    return np.column_stack([np.ones_like(x), e, e * (1 - x), e * (1 - 2 * x + x * x / 2)])


def basis_poly2d(x: F64, v: F64 | None) -> F64:
    """Constant, x, x^2, x^3 in moneyness, plus v, v^2, x v when a variance state is given
    (stochastic volatility: the continuation value depends on both)."""
    cols = [np.ones_like(x), x, x * x, x**3]
    if v is not None:
        cols += [v, v * v, x * v]
    return np.column_stack(cols)


@dataclass(frozen=True)
class LSMResult:
    value: float  # out-of-sample estimate of the training policy's value (low-biased)
    se: float
    in_sample: float
    exercise_now: float  # the payoff of immediate exercise
    n_train: int
    n_price: int
    n_dates: int
    regression_condition_max: float
    exercise_at_zero: bool = False  # the training policy exercises immediately
    bound_kind: str = "estimated_lower_bound"  # never a guaranteed bound

    @property
    def lower_confidence_95(self) -> float:
        """One-sided 95% statistical lower bound of the policy value (not a numerical bound)."""
        return self.value - 1.645 * self.se


def _payoff(S: F64, K: float, call: bool) -> F64:
    return np.maximum(S - K, 0.0) if call else np.maximum(K - S, 0.0)


def _fit_and_apply(
    S: F64, v: F64 | None, times: F64, K: float, r: float, call: bool, basis: Basis,
    coefs: list[F64 | None] | None,
) -> tuple[F64, list[F64 | None], float]:  # fmt: skip
    """Backward induction. With ``coefs`` None, fit and return them; otherwise apply them."""
    m1 = S.shape[1]
    cash = _payoff(S[:, -1], K, call)
    fitted: list[F64 | None] = [None] * m1
    cond_max = 0.0
    for j in range(m1 - 2, 0, -1):
        cash = cash * math.exp(-r * (times[j + 1] - times[j]))
        ex = _payoff(S[:, j], K, call)
        itm = ex > 0
        if not np.any(itm):
            continue
        X = basis(S[itm, j] / K, None if v is None else v[itm, j])
        if coefs is None:
            if itm.sum() <= X.shape[1]:
                continue
            beta, *_ = np.linalg.lstsq(X, cash[itm], rcond=None)
            cond_max = max(cond_max, float(np.linalg.cond(X)))
            fitted[j] = beta
        else:
            beta_j = coefs[j]
            if beta_j is None:
                continue
            beta = beta_j
        cont = X @ beta
        stop = ex[itm] > cont
        idx = np.flatnonzero(itm)[stop]
        cash[idx] = ex[idx]
    cash = cash * math.exp(-r * (times[1] - times[0]))
    return cash, (fitted if coefs is None else coefs), cond_max


def lsm_price(
    train_S: F64,
    price_S: F64,
    times: F64,
    K: float,
    r: float,
    *,
    call: bool,
    train_v: F64 | None = None,
    price_v: F64 | None = None,
    basis: Basis = basis_laguerre,
    price_antithetic: bool = False,
) -> LSMResult:
    """Bermudan price at the exercise ``times`` (times[0] = 0, the last is expiry)."""
    times = np.asarray(times, dtype=np.float64)
    if train_S.shape[1] != len(times) or price_S.shape[1] != len(times):
        raise ValueError("paths must be recorded at the exercise times")
    in_cash, coefs, cond = _fit_and_apply(train_S, train_v, times, K, r, call, basis, None)
    cash, _, _ = _fit_and_apply(price_S, price_v, times, K, r, call, basis, coefs)
    if price_antithetic:
        h = len(cash) // 2
        cash = 0.5 * (cash[:h] + cash[h:])
    now = float(_payoff(np.array([price_S[0, 0]]), K, call)[0])
    if float(train_S[0, 0]) != float(price_S[0, 0]):
        raise ValueError("training and pricing paths must start from the same spot")
    in_mean = float(np.mean(in_cash))
    exercise = now > in_mean  # decided on training information only
    if exercise:
        est, se = now, 0.0
    else:
        est = float(np.mean(cash))
        se = float(np.std(cash, ddof=1) / math.sqrt(len(cash)))
    return LSMResult(
        est, se, in_mean, now, len(train_S), len(price_S), len(times) - 1, cond, exercise,
    )  # fmt: skip
