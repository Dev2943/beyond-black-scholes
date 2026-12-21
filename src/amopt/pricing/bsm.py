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

``OUT_OF_DOMAIN`` (regime and status) marks finite, mathematically valid inputs outside the
supported **numerical domain** (ADR-0010):
- |rT|, |qT| and |ln(S/K)| <= 700;
- ln S - qT and ln K - rT <= ln(1e300);
- sigma * sqrt(T) finite and <= 1e150.

Every exponential and product inside the closed forms is then finite. Inside the domain, any
non-finite result is reported as ``NUMERICAL_FAILURE`` and never as OK. None has been observed
in testing.

Greek statuses:
- ``ANALYTIC``: closed-form value in the interior.
- ``EXACT_LIMIT``: an exact value or one-sided limit at a degenerate point, e.g. gamma away from
  the kink at expiry.
- ``UNDEFINED``: NaN, at a *true* mathematical kink or divergence (e.g. delta at S = K, T = 0).
- ``UNRESOLVED_KINK``: NaN. The inputs are not at a kink mathematically, but float64 cannot tell
  which side of it they are on, so a one-sided value would be a guess.
- ``UNDERFLOW``: positive but below the float64 normal range.
- ``OVERFLOW``: finite mathematically but beyond float64 range; the value is +-inf. Example:
  gamma for sigma*sqrt(T) ~ 1e-320 at the money.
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
#: Largest ln(S e^{-qT}) and ln(K e^{-rT}); leaves 8 decades of headroom for Greeks.
MAX_LOG_SCALE: Final = math.log(1e300)
#: Largest total volatility sigma*sqrt(T). The kernel is accurate for any finite s (tested to
#: 1e8 against mpmath); beyond ~40 every price equals its upper bound in float64.
MAX_TOTAL_VOL: Final = 1e150
_EPS: Final = float(np.finfo(np.float64).eps)


class Regime(IntEnum):
    NORMAL = 0
    EXPIRY = 1
    ZERO_SPOT = 2
    ZERO_VOL = 3
    INVALID = 4
    OUT_OF_DOMAIN = 5


class PriceStatus(IntEnum):
    OK = 0
    INVALID_INPUT = 1
    #: The true price is positive but below the smallest normal float64 (it may be subnormal or 0).
    UNDERFLOW = 2
    #: Finite, valid inputs outside the supported numerical domain (see module docstring).
    OUT_OF_DOMAIN = 3
    #: Non-finite result inside the domain. A defect guard: never observed in testing.
    NUMERICAL_FAILURE = 4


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
    OUT_OF_DOMAIN = 5
    #: Finite mathematically but larger than float64 can represent; value is +-inf.
    OVERFLOW = 6
    #: Non-finite value inside the domain where a finite one was expected (defect guard).
    NUMERICAL_FAILURE = 7
    #: Not a true kink, but float64 rounding of ln(F/K) cannot resolve which side it is on.
    UNRESOLVED_KINK = 8


class InputIssue(IntFlag):
    NONE = 0
    NONFINITE = 1
    NEGATIVE_SPOT = 2
    NONPOSITIVE_STRIKE = 4
    NEGATIVE_TIME = 8
    NEGATIVE_VOL = 16
    CARRY_OUT_OF_RANGE = 32
    MONEYNESS_OUT_OF_RANGE = 64
    TOTAL_VOL_OUT_OF_RANGE = 128
    SCALE_OUT_OF_RANGE = 256


#: Issues that mean "valid but outside the numerical domain", not "invalid input".
DOMAIN_ISSUES: Final = (
    InputIssue.CARRY_OUT_OF_RANGE
    | InputIssue.MONEYNESS_OUT_OF_RANGE
    | InputIssue.TOTAL_VOL_OUT_OF_RANGE
    | InputIssue.SCALE_OUT_OF_RANGE
)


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
    true_kink: NDArray[np.bool_]  # F = K exactly (S == K and r == q)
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
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        s_raw = np.where(valid, v_ * np.sqrt(np.where(valid, T_, 0.0)), 0.0)
        log_sq = np.where(valid & (S_ > 0), np.log(np.where(S_ > 0, S_, 1.0)) - q_ * T_, -np.inf)
        log_kq = np.where(valid, np.log(np.where(K_ > 0, K_, 1.0)) - r_ * T_, -np.inf)
    issues[valid & ~(s_raw <= MAX_TOTAL_VOL)] |= InputIssue.TOTAL_VOL_OUT_OF_RANGE
    issues[valid & ((log_sq > MAX_LOG_SCALE) | (log_kq > MAX_LOG_SCALE))] |= (
        InputIssue.SCALE_OUT_OF_RANGE
    )
    valid = issues == 0

    with np.errstate(invalid="ignore", over="ignore", under="ignore"):
        Tv = np.where(valid, T_, 0.0)
        rv = np.where(valid, r_, 0.0)
        qv = np.where(valid, q_, 0.0)
        s = np.where(valid, v_ * np.sqrt(np.maximum(Tv, 0.0)), 0.0)
        carry = (rv - qv) * Tv
        x = lm + carry
        # Rounding bound of x (mathematics.md section 3.1): lm carries <= 2 eps relative error
        # (exact S - K, one division, log1p), plus eps/2 absolute outside the near-money branch;
        # the carry product <= eps relative; the sum eps/2 relative. Doubled for margin.
        ratio = np.where(valid, S_ / np.where(K_ > 0, K_, 1.0), 1.0)
        far = ~((ratio > 0.5) & (ratio < 2.0))
        x_err = 2.0 * _EPS * (2.0 * np.abs(lm) + np.abs(carry) + 0.5 * np.abs(x)) + np.where(
            far, _EPS, 0.0
        )
        # A true kink F = K needs ln(S/K) = -(r - q)T exactly. For float inputs ln(S/K) is
        # transcendental unless S = K, so it happens only when S == K and r == q.
        true_kink = (S_ == K_) & (rv == qv)
        df_r = np.exp(-rv * Tv)
        df_q = np.exp(-qv * Tv)

    regime = np.full(S_.shape, Regime.NORMAL, dtype=np.int8)
    regime[valid & (s == 0)] = Regime.ZERO_VOL
    regime[valid & (S_ == 0) & (Tv > 0)] = Regime.ZERO_SPOT
    regime[valid & (Tv == 0)] = Regime.EXPIRY
    domain_only = (issues != 0) & ((issues & ~np.int16(DOMAIN_ISSUES)) == 0)
    regime[~valid] = Regime.INVALID
    regime[domain_only] = Regime.OUT_OF_DOMAIN
    return _Prepared(
        S_, K_, T_, r_, q_, v_, call, regime, issues, x, x_err, true_kink, s, df_r, df_q
    )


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
    status = np.full(p.S.shape, PriceStatus.OK, dtype=np.int8)
    status[p.regime == Regime.INVALID] = PriceStatus.INVALID_INPUT
    status[p.regime == Regime.OUT_OF_DOMAIN] = PriceStatus.OUT_OF_DOMAIN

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

    # Defect guard: inside the domain every price is finite; never report a non-finite one as OK.
    bad = (status == PriceStatus.OK) & ~np.isfinite(price)
    status[bad] = PriceStatus.NUMERICAL_FAILURE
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
    for k in st:
        st[k][p.regime == Regime.OUT_OF_DOMAIN] = GreekStatus.OUT_OF_DOMAIN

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
        # Three cases (mathematics.md section 3.1):
        #   true kink (F = K exactly)           -> UNDEFINED for delta/gamma/rho; vega one-sided;
        #                                          theta defined (= 0, because r == q there);
        #   |x| within rounding, not a true kink -> UNRESOLVED_KINK for every Greek (NaN);
        #   side resolved                        -> exact one-sided values.
        kink = p.true_kink[m]
        unres = ~kink & (np.abs(x) <= p.x_err[m])
        itm = np.where(c, x > 0.0, x < 0.0)
        sign = np.where(c, 1.0, -1.0)
        UR = GreekStatus.UNRESOLVED_KINK

        def code(defined_at_kink: bool) -> NDArray[np.int8]:
            at_kink = E if defined_at_kink else U
            return np.where(unres, UR, np.where(kink, at_kink, E)).astype(np.int8)

        def val(at_kink: ArrayLike, resolved: ArrayLike) -> FloatArray:
            return np.where(unres, nan, np.where(kink, at_kink, resolved))

        put("delta", m, val(nan, np.where(itm, sign * dq, 0.0)), code(False))
        put("gamma", m, val(nan, 0.0), code(False))
        put("rho", m, val(nan, np.where(itm, sign * K_ * T_ * dr, 0.0)), code(False))
        # Right derivative in sigma at sigma = 0: S e^{-qT} sqrt(T) phi(0) at the kink, 0 elsewhere.
        put("vega", m, val(S_ * dq * np.sqrt(T_) / SQRT_2PI, 0.0), code(True))
        theta_itm = sign * (q_ * S_ * dq - r_ * K_ * dr)
        # At the true kink r == q, so V(T) = S e^{-qT} * max(+-(1 - 1), 0) = 0 for all T: theta 0.
        put("theta", m, val(0.0, np.where(itm, theta_itm, 0.0)), code(True))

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

    # Defect / range guard: a non-finite Greek is never reported as ANALYTIC or EXACT_LIMIT.
    for k in out:
        ok = np.isin(st[k], (GreekStatus.ANALYTIC, GreekStatus.EXACT_LIMIT, GreekStatus.UNDERFLOW))
        st[k][ok & np.isinf(out[k])] = GreekStatus.OVERFLOW
        st[k][ok & np.isnan(out[k])] = GreekStatus.NUMERICAL_FAILURE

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
