"""Kernel accuracy over the *whole* supported domain (audit finding 6).

The supported domain is x in [-2100, 0] (|ln S/K| <= 700 plus |r - q| T <= 1400) and
s = sigma sqrt(T) in (0, 1e150].

Three checks:
1. Where mpmath's erfc works (s <= 1e6 and |x|/s <= 1e6), compare against the textbook formula
   at adaptive precision. The precision is raised by the digits the difference loses, which
   fixed 80-digit references did not do for s < 1e-80.
2. For s > 1e6, b = e^{x/2} to float64 precision.
3. For |x|/s > 1e6, compare against the leading asymptotic ln b with a bound on the omitted terms.

The tolerance is the IV engine's documented budget: 32 eps + 4 eps |ln b|.
"""

from __future__ import annotations

import math

import mpmath as mp
import numpy as np

from amopt.pricing._kernel import log_norm_otm, log_norm_otm_scalar

EPS = 2.220446049250313e-16


def _domain(n: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    s = 10 ** rng.uniform(-320, 150, n)
    x = -np.where(rng.random(n) < 0.1, 0.0, 10 ** rng.uniform(-320, math.log10(2100), n))
    return x, s


def _ref(x: float, s: float) -> mp.mpf:
    lost = max(0.0, -math.log10(s)) + max(0.0, math.log10(abs(x) / s + 1.0))
    with mp.workdps(int(60 + 1.2 * lost)):
        X, S = mp.mpf(x), mp.mpf(s)
        b = mp.exp(X / 2) * mp.ncdf(X / S + S / 2) - mp.exp(-X / 2) * mp.ncdf(X / S - S / 2)
        return mp.log(b) if b > 0 else -mp.inf


def test_no_nan_or_positive_inf_anywhere_in_domain() -> None:
    x, s = _domain(50_000, 1)
    L, _ = log_norm_otm(x, s)
    assert not np.isnan(L).any()
    assert not np.isposinf(L).any()
    finite = np.isfinite(L)
    # never above the supremum ln b < x/2, beyond rounding of x/2 itself
    assert (L[finite] <= 0.5 * x[finite] + 4 * EPS * np.maximum(1.0, np.abs(x[finite]))).all()


def test_against_adaptive_precision_mpmath() -> None:
    x, s = _domain(4_000, 2)
    L, _ = log_norm_otm(x, s)
    checked = 0
    for i in range(len(x)):
        xi, si = float(x[i]), float(s[i])
        if si > 1e6 or abs(xi) / si > 1e6:
            continue
        ref = _ref(xi, si)
        checked += 1
        if ref == -mp.inf:
            continue
        assert math.isfinite(L[i]), (xi, si)
        err = float(abs(mp.expm1(mp.mpf(L[i]) - ref)))
        assert err <= 32 * EPS + 4 * EPS * abs(float(ref)), (xi, si, err)
        sc = log_norm_otm_scalar(xi, si)
        assert abs(sc - L[i]) <= 8 * EPS * max(1.0, abs(L[i]))
    assert checked > 1000


def test_huge_total_vol_is_the_upper_bound() -> None:
    x, s = _domain(50_000, 3)
    big = s > 1e6
    L, _ = log_norm_otm(x[big], s[big])
    assert np.isfinite(L).all()
    assert (np.abs(L - 0.5 * x[big]) <= 2 * EPS * np.maximum(1.0, np.abs(x[big]))).all()


def test_deep_tail_matches_leading_asymptotics() -> None:
    x, s = _domain(50_000, 4)
    with np.errstate(over="ignore"):
        tail = (s <= 1e6) & (np.abs(x) / s > 1e6)
    L, _ = log_norm_otm(x[tail], s[tail])
    fin = np.isfinite(L)
    xt, st = x[tail][fin], s[tail][fin]
    a = (-xt / st - st / 2) / math.sqrt(2)
    h = st / math.sqrt(2)
    asym = (
        -0.5 * (xt / st) ** 2
        - st**2 / 8
        + math.log(0.5)
        + np.log(h)
        - 0.5 * math.log(math.pi)
        - 2 * np.log(a)
    )
    omitted = 3 / (2 * a**2) + h / a  # first neglected terms of ln D
    assert (np.abs(L[fin] - asym) <= omitted + 4 * EPS * np.abs(asym) + 1e-300).all()
    # -inf only where ln b is below -8.9e307 (the Gaussian exponent overflowed)
    with np.errstate(over="ignore"):
        z2 = (x[tail][~fin] / s[tail][~fin]) ** 2
    assert (z2 > 1.7e308).all()
