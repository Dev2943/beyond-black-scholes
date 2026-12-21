"""Normalised out-of-the-money Black kernel (internal).

Every European BSM price in amopt is assembled from one quantity: the *normalised OTM call*

    b(x, s) = e^{x/2} N(x/s + s/2) - e^{-x/2} N(x/s - s/2),     x <= 0, s > 0,

where x = ln(F/K) is log forward-moneyness and s = sigma*sqrt(T) is total volatility. The
undiscounted OTM price is sqrt(F K) * b(-|x|, s). In-the-money prices follow from put-call parity
(see `amopt.pricing.bsm`).

Why not evaluate the textbook difference directly? For deep OTM options, and for near-the-money
options with tiny total volatility, the two terms agree in most of their leading digits, so the
difference loses roughly log10(|d1|/s) or log10(1/s) digits. It also underflows to zero long
before the true price does. The derivation in docs/phase1ab/04-numerical-stability.md gives

    b = 1/2 * exp(-x^2/(2 s^2) - s^2/8) * D(a, h),
    D(a, h) = erfcx(a) - erfcx(a + h),     a = -d1/sqrt(2),  h = s/sqrt(2),

and the cancellation-free integral

    D(a, h) = (2/sqrt(pi)) * int_0^inf exp(-u^2 - 2 a u) * (1 - exp(-2 h u)) du,

whose integrand is non-negative. When D would lose more than one bit to cancellation
(erfcx(a+h) > erfcx(a)/2), the integral is evaluated by fixed Gauss-Legendre quadrature:
  - for a >= 1, in w = 2 a u on [0, 45];
  - for a < 1, in u on [0, 9.5].
Otherwise the closed-form difference is used. The node counts and cut-offs were chosen against
60-digit mpmath (max relative error <= 2e-15 on 3,000 random points per regime; the full study is
in the stability report).

Both a vectorised implementation and a scalar one (for the implied-volatility root finder) are
provided. They share every constant, and a test checks that they agree to a few ulps.
"""

from __future__ import annotations

import math
from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy.special import erfc, erfcx

FloatArray = NDArray[np.float64]

SQRT2: Final = math.sqrt(2.0)
SQRT_PI: Final = math.sqrt(math.pi)
SQRT_2PI: Final = math.sqrt(2.0 * math.pi)
LOG_HALF: Final = math.log(0.5)

#: Regime codes for the kernel (diagnostic only).
KERNEL_DIRECT_ERFCX: Final = 0
KERNEL_DIRECT_ERFC: Final = 1
KERNEL_QUAD_W: Final = 2
KERNEL_QUAD_U: Final = 3

_N_NODES: Final = 48
_W_MAX: Final = 45.0
_U_MAX: Final = 9.5
_RATIO_SWITCH: Final = 0.5
_A_SWITCH: Final = 1.0


def _legendre(n: int, upper: float) -> tuple[FloatArray, FloatArray]:
    nodes, weights = np.polynomial.legendre.leggauss(n)
    return (0.5 * upper * (nodes + 1.0)).astype(np.float64), (0.5 * upper * weights).astype(
        np.float64
    )


_W_NODES, _W_WEIGHTS = _legendre(_N_NODES, _W_MAX)
_U_NODES, _U_WEIGHTS = _legendre(_N_NODES, _U_MAX)


# --------------------------------------------------------------------------------------------
# Vectorised kernel
# --------------------------------------------------------------------------------------------


def log_norm_otm(x: FloatArray, s: FloatArray) -> tuple[FloatArray, NDArray[np.int8]]:
    """Return ln b(x, s) and the kernel regime per element.

    Preconditions (checked by callers): x <= 0, s > 0, both finite, same shape.
    The result is -inf only when b is smaller than exp(-1e308): a genuine underflow.
    """
    out = np.empty_like(x)
    regime = np.empty(x.shape, dtype=np.int8)
    with np.errstate(divide="ignore", over="ignore", under="ignore", invalid="ignore"):
        h = s / SQRT2
        a = (-x / s - 0.5 * s) / SQRT2
        ea = erfcx(a)
        eb = erfcx(a + h)
        gauss_log = LOG_HALF - 0.5 * (x / s) ** 2 - 0.125 * s * s

        direct = eb <= _RATIO_SWITCH * ea
        d_pos = direct & (a >= 0.0)
        d_neg = direct & (a < 0.0)
        q_w = ~direct & (a >= _A_SWITCH)
        q_u = ~direct & (a < _A_SWITCH)

        if d_pos.any():
            out[d_pos] = gauss_log[d_pos] + np.log(ea[d_pos] - eb[d_pos])
            regime[d_pos] = KERNEL_DIRECT_ERFCX
        if d_neg.any():
            xn, an, hn = x[d_neg], a[d_neg], h[d_neg]
            b = 0.5 * (np.exp(0.5 * xn) * erfc(an) - np.exp(-0.5 * xn) * erfc(an + hn))
            out[d_neg] = np.log(b)
            regime[d_neg] = KERNEL_DIRECT_ERFC
        if q_w.any():
            aw, hw = a[q_w][:, None], h[q_w][:, None]
            w = _W_NODES[None, :]
            integrand = np.exp(-w - (w / (2.0 * aw)) ** 2) * -np.expm1(-hw * w / aw)
            integral = integrand @ _W_WEIGHTS
            out[q_w] = gauss_log[q_w] + np.log(integral) - np.log(SQRT_PI * a[q_w])
            regime[q_w] = KERNEL_QUAD_W
        if q_u.any():
            au, hu = a[q_u][:, None], h[q_u][:, None]
            u = _U_NODES[None, :]
            integrand = np.exp(-u * u - 2.0 * au * u) * -np.expm1(-2.0 * hu * u)
            integral = integrand @ _U_WEIGHTS
            out[q_u] = gauss_log[q_u] + np.log(2.0 / SQRT_PI * integral)
            regime[q_u] = KERNEL_QUAD_U
    return out, regime


# --------------------------------------------------------------------------------------------
# Scalar kernel (same algorithm, Python floats; used inside root finders)
# --------------------------------------------------------------------------------------------


def log_norm_otm_scalar(x: float, s: float) -> float:
    """Scalar version of :func:`log_norm_otm` (x <= 0, s > 0)."""
    h = s / SQRT2
    a = (-x / s - 0.5 * s) / SQRT2
    ea = float(erfcx(a))
    eb = float(erfcx(a + h))
    ratio_ok = eb <= _RATIO_SWITCH * ea
    z = x / s
    gauss_log = LOG_HALF - 0.5 * z * z - 0.125 * s * s if math.isfinite(z) else -math.inf
    if ratio_ok:
        if a >= 0.0:
            diff = ea - eb
            return gauss_log + math.log(diff) if diff > 0.0 else -math.inf
        b = 0.5 * (math.exp(0.5 * x) * float(erfc(a)) - math.exp(-0.5 * x) * float(erfc(a + h)))
        return math.log(b) if b > 0.0 else -math.inf
    if a >= _A_SWITCH:
        with np.errstate(under="ignore"):
            w = _W_NODES
            integrand = np.exp(-w - (w / (2.0 * a)) ** 2) * -np.expm1(-h * w / a)
            integral = float(integrand @ _W_WEIGHTS)
        if integral <= 0.0 or not math.isfinite(gauss_log):
            return -math.inf
        return gauss_log + math.log(integral) - math.log(SQRT_PI * a)
    with np.errstate(under="ignore"):
        u = _U_NODES
        integrand = np.exp(-u * u - 2.0 * a * u) * -np.expm1(-2.0 * h * u)
        integral = float(integrand @ _U_WEIGHTS)
    if integral <= 0.0:
        return -math.inf
    return gauss_log + math.log(2.0 / SQRT_PI * integral)


def dlog_norm_otm_ds_scalar(x: float, s: float, log_b: float) -> float:
    """d ln b / d s = (normalised vega) / b, with normalised vega = phi(x/s) exp(-s^2/8).

    Computed in log space so that it stays finite when b and the vega both underflow.
    """
    z = x / s
    log_vega = -0.5 * z * z - 0.125 * s * s - math.log(SQRT_2PI)
    return math.exp(log_vega - log_b)
