"""European Black-Scholes-Merton prices and Greeks with a continuous dividend yield.

Conventions (ADR-0007; derivations in docs/phase1ab/mathematics.md):

* Inputs: spot S >= 0, strike K > 0, time to expiry T >= 0 in years, continuously compounded rate
  r and dividend yield q (any finite sign), volatility sigma >= 0 per sqrt(year).
* Price: present value in the currency of S and K.
* ``delta`` = dV/dS; ``gamma`` = d2V/dS2.
* ``vega`` = dV/dsigma per **1.00** of volatility (divide by 100 for "per vol point").
* ``theta`` = dV/dt = -dV/dT per **year** of calendar time (divide by 365 for ACT/365F days).
  It is the change in value as time passes with S, sigma, r and q held fixed.
* ``rho`` = dV/dr per **1.00** of rate (divide by 10,000 for "per basis point").

Regimes, evaluated element-wise in this order:

1. ``INVALID``: non-finite input, S < 0, K <= 0, T < 0, sigma < 0, or |rT|, |qT| or |ln(S/K)|
   above 700 (outside float64 exponent range). Price and Greeks are NaN.
2. ``EXPIRY`` (T = 0): intrinsic value.
3. ``ZERO_SPOT`` (S = 0, T > 0): call 0, put K e^{-rT}. The absorbing boundary of GBM.
4. ``ZERO_VOL`` (sigma*sqrt(T) = 0, T > 0): the discounted deterministic payoff,
   C = max(S e^{-qT} - K e^{-rT}, 0) and P = max(K e^{-rT} - S e^{-qT}, 0).
   This is *not* intrinsic value unless r = q = 0.
5. ``NORMAL``: the closed form, evaluated through the normalised OTM kernel plus put-call parity.

Greeks carry a per-element status that separates three cases:
- **exactly zero:** ``EXACT_LIMIT`` with value 0. Example: gamma away from the kink at expiry.
- **undefined:** ``UNDEFINED`` with NaN. Examples: delta at the expiry kink; theta at an ATM expiry
  with sigma > 0, where it diverges.
- **positive but below float64 range:** ``UNDERFLOW``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum, IntFlag
from typing import Final

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

from amopt.pricing._kernel import SQRT_2PI, log_norm_otm

FloatArray = NDArray[np.float64]
Int8Array = NDArray[np.int8]

#: Largest |exponent| accepted for rT, qT and ln(S/K); exp(700) ~ 1e304 is still finite.
MAX_EXPONENT: Final = 700.0
_EPS: Final = float(np.finfo(np.float64).eps)


class Regime(IntEnum):
    NORMAL = 0
    EXPIRY = 1
    ZERO_SPOT = 2
    ZERO_VOL = 3
    INVALID = 4


class PriceStatus(IntEnum):
    OK = 0
    INVALID_INPUT = 1
    #: The true price is positive but below the smallest normal float64 (it may be subnormal or 0).
    UNDERFLOW = 2


class GreekStatus(IntEnum):
    #: Closed-form value in the interior of the domain.
    ANALYTIC = 0
    #: Exact value or one-sided limit at a degenerate point (expiry, zero vol, zero spot).
    EXACT_LIMIT = 1
    #: The derivative does not exist (kink) or diverges; value is NaN.
    UNDEFINED = 2
    INVALID_INPUT = 3
    #: Mathematically non-zero, but smaller than float64 can represent; value is 0 or subnormal.
    UNDERFLOW = 4


class InputIssue(IntFlag):
    NONE = 0
    NONFINITE = 1
    NEGATIVE_SPOT = 2
    NONPOSITIVE_STRIKE = 4
    NEGATIVE_TIME = 8
    NEGATIVE_VOL = 16
    CARRY_OUT_OF_RANGE = 32
    MONEYNESS_OUT_OF_RANGE = 64


@dataclass(frozen=True, slots=True)
class PriceResult:
    price: FloatArray
    status: Int8Array
    regime: Int8Array
    input_issues: NDArray[np.int16]

    @property
    def ok(self) -> NDArray[np.bool_]:
        return np.asarray(self.status == PriceStatus.OK)


@dataclass(frozen=True, slots=True)
class GreeksResult:
    delta: FloatArray
    gamma: FloatArray
    vega: FloatArray
    theta: FloatArray
    rho: FloatArray
    delta_status: Int8Array
    gamma_status: Int8Array
    vega_status: Int8Array
    theta_status: Int8Array
    rho_status: Int8Array
    regime: Int8Array
    input_issues: NDArray[np.int16]


@dataclass(frozen=True, slots=True)
class _Prepared:
    S: FloatArray
    K: FloatArray
    T: FloatArray
    r: FloatArray
    q: FloatArray
    sigma: FloatArray
    call: NDArray[np.bool_]
    regime: Int8Array
    issues: NDArray[np.int16]
    x: FloatArray  # ln(F/K), valid where S > 0
    x_err: FloatArray  # rounding-error bound of x
    s: FloatArray  # sigma * sqrt(T)
    df_r: FloatArray  # e^{-rT}
    df_q: FloatArray  # e^{-qT}


def log_moneyness(S: FloatArray, K: FloatArray) -> FloatArray:
    """ln(S/K) computed without needless rounding.

    Uses log1p((S-K)/K) near the money (S-K is then exact by Sterbenz's lemma), and
    ln S - ln K when the ratio would overflow or underflow.
    """
    with np.errstate(divide="ignore", over="ignore", under="ignore", invalid="ignore"):
        ratio = S / K
        near = (ratio > 0.5) & (ratio < 2.0)
        safe = (ratio > 1e-300) & (ratio < 1e300)
        out = np.where(
            near,
            np.log1p((S - K) / K),
            np.where(safe, np.log(ratio), np.log(S) - np.log(K)),
        )
    return np.asarray(out, dtype=np.float64)


def _prepare(
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    r: ArrayLike,
    q: ArrayLike,
    sigma: ArrayLike,
    is_call: ArrayLike,
) -> _Prepared:
    arrays = np.broadcast_arrays(
        np.asarray(S, dtype=np.float64),
        np.asarray(K, dtype=np.float64),
        np.asarray(T, dtype=np.float64),
        np.asarray(r, dtype=np.float64),
        np.asarray(q, dtype=np.float64),
        np.asarray(sigma, dtype=np.float64),
        np.asarray(is_call, dtype=np.bool_),
    )
    S_, K_, T_, r_, q_, v_ = (np.array(a, dtype=np.float64) for a in arrays[:6])
    call = np.array(arrays[6], dtype=np.bool_)

    issues = np.zeros(S_.shape, dtype=np.int16)
    finite = (
        np.isfinite(S_)
        & np.isfinite(K_)
        & np.isfinite(T_)
        & np.isfinite(r_)
        & np.isfinite(q_)
        & np.isfinite(v_)
    )
    issues[~finite] |= InputIssue.NONFINITE
    with np.errstate(invalid="ignore", over="ignore"):
        issues[finite & (S_ < 0)] |= InputIssue.NEGATIVE_SPOT
        issues[finite & (K_ <= 0)] |= InputIssue.NONPOSITIVE_STRIKE
        issues[finite & (T_ < 0)] |= InputIssue.NEGATIVE_TIME
        issues[finite & (v_ < 0)] |= InputIssue.NEGATIVE_VOL
        carry_bad = finite & ((np.abs(r_ * T_) > MAX_EXPONENT) | (np.abs(q_ * T_) > MAX_EXPONENT))
        issues[carry_bad] |= InputIssue.CARRY_OUT_OF_RANGE

    valid = issues == 0
    with np.errstate(divide="ignore", invalid="ignore", over="ignore", under="ignore"):
        lm = np.where(valid & (S_ > 0), log_moneyness(S_, K_), 0.0)
    issues[valid & (np.abs(lm) > MAX_EXPONENT)] |= InputIssue.MONEYNESS_OUT_OF_RANGE
    valid = issues == 0

    with np.errstate(invalid="ignore", over="ignore", under="ignore"):
        Tv = np.where(valid, T_, 0.0)
        rv = np.where(valid, r_, 0.0)
        qv = np.where(valid, q_, 0.0)
        s = np.where(valid, v_ * np.sqrt(np.maximum(Tv, 0.0)), 0.0)
        x = lm + (rv - qv) * Tv
        x_err = 4.0 * _EPS * (1.0 + np.abs(lm) + np.abs((rv - qv) * Tv))
        df_r = np.exp(-rv * Tv)
        df_q = np.exp(-qv * Tv)

    regime = np.full(S_.shape, Regime.NORMAL, dtype=np.int8)
    regime[valid & (s == 0)] = Regime.ZERO_VOL
    regime[valid & (S_ == 0) & (Tv > 0)] = Regime.ZERO_SPOT
    regime[valid & (Tv == 0)] = Regime.EXPIRY
    regime[~valid] = Regime.INVALID
    return _Prepared(S_, K_, T_, r_, q_, v_, call, regime, issues, x, x_err, s, df_r, df_q)


def _forward_intrinsic(p: _Prepared, m: NDArray[np.bool_]) -> FloatArray:
    """S e^{-qT} - K e^{-rT} on mask m, using K e^{-rT} expm1(x) near the money."""
    S, K, x, dr, dq = p.S[m], p.K[m], p.x[m], p.df_r[m], p.df_q[m]
    with np.errstate(over="ignore", invalid="ignore"):
        return np.where(np.abs(x) <= 1.0, K * dr * np.expm1(x), S * dq - K * dr)


def bsm_price(
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    r: ArrayLike,
    q: ArrayLike,
    sigma: ArrayLike,
    *,
    is_call: ArrayLike,
) -> PriceResult:
    """European BSM price with continuous dividend yield, broadcast over all arguments.

    Scalars return 0-d arrays; use ``float(result.price)`` for a Python float.
    """
    p = _prepare(S, K, T, r, q, sigma, is_call)
    price = np.full(p.S.shape, np.nan)
    status = np.where(p.regime == Regime.INVALID, PriceStatus.INVALID_INPUT, PriceStatus.OK).astype(
        np.int8
    )

    m = p.regime == Regime.EXPIRY
    if m.any():
        price[m] = np.where(
            p.call[m], np.maximum(p.S[m] - p.K[m], 0.0), np.maximum(p.K[m] - p.S[m], 0.0)
        )

    m = p.regime == Regime.ZERO_SPOT
    if m.any():
        price[m] = np.where(p.call[m], 0.0, p.K[m] * p.df_r[m])

    m = p.regime == Regime.ZERO_VOL
    if m.any():
        fwd = _forward_intrinsic(p, m)
        price[m] = np.where(p.call[m], np.maximum(fwd, 0.0), np.maximum(-fwd, 0.0))

    m = p.regime == Regime.NORMAL
    if m.any():
        x, s = p.x[m], p.s[m]
        log_b, _ = log_norm_otm(-np.abs(x), s)
        with np.errstate(under="ignore", over="ignore", divide="ignore"):
            # sqrt(F K) e^{-rT} = sqrt(S e^{-qT}) * sqrt(K e^{-rT})
            log_scale = 0.5 * (np.log(p.S[m]) - p.q[m] * p.T[m] + np.log(p.K[m]) - p.r[m] * p.T[m])
            otm = np.exp(log_b + log_scale)
        call_is_otm = x <= 0.0
        want_otm = np.where(p.call[m], call_is_otm, ~call_is_otm)
        fwd = _forward_intrinsic(p, m)
        itm_add = np.where(p.call[m], fwd, -fwd)
        value = np.where(want_otm, otm, otm + itm_add)
        price[m] = value
        under = np.zeros(p.S.shape, dtype=np.bool_)
        under[m] = value < np.finfo(np.float64).tiny
        status[under] = PriceStatus.UNDERFLOW

    return PriceResult(price=price, status=status, regime=p.regime, input_issues=p.issues)


def bsm_greeks(
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    r: ArrayLike,
    q: ArrayLike,
    sigma: ArrayLike,
    *,
    is_call: ArrayLike,
) -> GreeksResult:
    """Analytic Delta, Gamma, Vega, Theta and Rho (conventions in the module docstring)."""
    p = _prepare(S, K, T, r, q, sigma, is_call)
    shape = p.S.shape
    out = {k: np.full(shape, np.nan) for k in ("delta", "gamma", "vega", "theta", "rho")}
    st = {k: np.full(shape, GreekStatus.INVALID_INPUT, dtype=np.int8) for k in out}

    def put(name: str, mask: NDArray[np.bool_], value: ArrayLike, status: ArrayLike) -> None:
        out[name][mask] = value
        st[name][mask] = status

    E = GreekStatus.EXACT_LIMIT
    U = GreekStatus.UNDEFINED
    nan = math.nan

    # ---- expiry (T = 0) ---------------------------------------------------------------
    m = p.regime == Regime.EXPIRY
    if m.any():
        S_, K_, r_, q_, c = p.S[m], p.K[m], p.r[m], p.q[m], p.call[m]
        kink = S_ == K_
        itm = np.where(c, S_ > K_, S_ < K_)
        sign = np.where(c, 1.0, -1.0)
        put("delta", m, np.where(kink, nan, np.where(itm, sign, 0.0)), np.where(kink, U, E))
        put("gamma", m, np.where(kink, nan, 0.0), np.where(kink, U, E))
        put("vega", m, 0.0, E)
        put("rho", m, 0.0, E)
        # Right-hand limit of -dV/dT at T = 0+.
        theta_itm = sign * (q_ * S_ - r_ * K_)
        zero_vol = p.sigma[m] == 0.0
        # At S = K with sigma = 0: V(T) = S * max(+-(e^{-qT} - e^{-rT}), 0), right derivative.
        theta_kink_sv = -S_ * np.maximum(sign * (r_ - q_), 0.0)
        theta = np.where(
            kink, np.where(zero_vol, theta_kink_sv, nan), np.where(itm, theta_itm, 0.0)
        )
        put("theta", m, theta, np.where(kink & ~zero_vol, U, E))

    # ---- zero spot (S = 0, T > 0) -------------------------------------------------------
    m = p.regime == Regime.ZERO_SPOT
    if m.any():
        c, K_, T_, r_, dr, dq = p.call[m], p.K[m], p.T[m], p.r[m], p.df_r[m], p.df_q[m]
        put("delta", m, np.where(c, 0.0, -dq), E)
        put("gamma", m, 0.0, E)
        put("vega", m, 0.0, E)
        put("theta", m, np.where(c, 0.0, r_ * K_ * dr), E)
        put("rho", m, np.where(c, 0.0, -K_ * T_ * dr), E)

    # ---- zero total volatility (T > 0) ------------------------------------------------
    m = p.regime == Regime.ZERO_VOL
    if m.any():
        c, S_, K_, T_ = p.call[m], p.S[m], p.K[m], p.T[m]
        r_, q_, dr, dq, x = p.r[m], p.q[m], p.df_r[m], p.df_q[m], p.x[m]
        # |x| within its rounding error: the side of the kink cannot be resolved in float64,
        # so the one-sided derivatives are reported as undefined rather than guessed.
        kink = np.abs(x) <= p.x_err[m]
        itm = np.where(c, x > 0.0, x < 0.0)
        sign = np.where(c, 1.0, -1.0)
        put("delta", m, np.where(kink, nan, np.where(itm, sign * dq, 0.0)), np.where(kink, U, E))
        put("gamma", m, np.where(kink, nan, 0.0), np.where(kink, U, E))
        put(
            "rho",
            m,
            np.where(kink, nan, np.where(itm, sign * K_ * T_ * dr, 0.0)),
            np.where(kink, U, E),
        )
        # Right derivative in sigma at sigma = 0: S e^{-qT} sqrt(T) phi(0) at the kink, 0 elsewhere.
        put("vega", m, np.where(kink, S_ * dq * np.sqrt(T_) / SQRT_2PI, 0.0), E)
        theta_itm = sign * (q_ * S_ * dq - r_ * K_ * dr)
        # At the kink V(T) = max(g(T), 0) with g'(T) = S e^{-qT} (r - q); differentiable iff r = q.
        theta = np.where(kink, np.where(r_ == q_, 0.0, nan), np.where(itm, theta_itm, 0.0))
        put("theta", m, theta, np.where(kink & (r_ != q_), U, E))

    # ---- interior ---------------------------------------------------------------------
    m = p.regime == Regime.NORMAL
    if m.any():
        c, S_, K_, T_ = p.call[m], p.S[m], p.K[m], p.T[m]
        r_, q_, v_, dr, dq, x, s = p.r[m], p.q[m], p.sigma[m], p.df_r[m], p.df_q[m], p.x[m], p.s[m]
        with np.errstate(over="ignore", under="ignore", divide="ignore", invalid="ignore"):
            d1 = x / s + 0.5 * s
            d2 = d1 - s
            pdf1 = np.exp(-0.5 * d1 * d1) / SQRT_2PI
            sq = S_ * dq
            kq = K_ * dr
            n1 = ndtr(np.where(c, d1, -d1))  # N(d1) for calls, N(-d1) for puts
            n2 = ndtr(np.where(c, d2, -d2))
            sign = np.where(c, 1.0, -1.0)
            delta = sign * dq * n1
            gamma = dq * pdf1 / (S_ * s)
            vega = sq * pdf1 * np.sqrt(T_)
            theta = -sq * pdf1 * v_ / (2.0 * np.sqrt(T_)) + sign * (q_ * sq * n1 - r_ * kq * n2)
            rho = sign * K_ * T_ * dr * n2
        A = GreekStatus.ANALYTIC
        UF = GreekStatus.UNDERFLOW
        put("delta", m, delta, np.where(delta == 0.0, UF, A))
        put("gamma", m, gamma, np.where(gamma == 0.0, UF, A))
        put("vega", m, vega, np.where(vega == 0.0, UF, A))
        put("theta", m, theta, A)
        put("rho", m, rho, np.where(rho == 0.0, UF, A))

    return GreeksResult(
        delta=out["delta"],
        gamma=out["gamma"],
        vega=out["vega"],
        theta=out["theta"],
        rho=out["rho"],
        delta_status=st["delta"],
        gamma_status=st["gamma"],
        vega_status=st["vega"],
        theta_status=st["theta"],
        rho_status=st["rho"],
        regime=p.regime,
        input_issues=p.issues,
    )
