"""Phase 1A property tests (Hypothesis, derandomised 'ci' profile).

Tolerances are conditioning-aware: a quantity built from terms of size A may be off by
c * eps * A, where A is stated per test (docs/phase1ab/04-numerical-stability.md section 4).
"""

from __future__ import annotations

import math

import numpy as np
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from amopt.pricing._kernel import log_norm_otm, log_norm_otm_scalar
from amopt.pricing.bsm import GreekStatus, PriceStatus, bsm_greeks, bsm_price

EPS = float(np.finfo(np.float64).eps)

spot = st.floats(1.0, 1e4)
log_mny = st.floats(-2.5, 2.5)
tenor = st.floats(1e-4, 30.0)
rate = st.floats(-0.05, 0.2)
yld = st.floats(-0.02, 0.12)
vol = st.floats(1e-3, 4.0)


def _p(S: float, K: float, T: float, r: float, q: float, v: float, call: bool) -> float:
    return float(bsm_price(S, K, T, r, q, v, is_call=call).price)


@given(spot, log_mny, tenor, rate, yld, vol)
def test_put_call_parity(S: float, m: float, T: float, r: float, q: float, v: float) -> None:
    K = S * math.exp(m)
    c, p = _p(S, K, T, r, q, v, True), _p(S, K, T, r, q, v, False)
    fwd = S * math.exp(-q * T) - K * math.exp(-r * T)
    scale = S * math.exp(-q * T) + K * math.exp(-r * T)
    assert abs((c - p) - fwd) <= 16 * EPS * scale


@given(spot, log_mny, tenor, rate, yld, vol)
def test_no_arbitrage_bounds(S: float, m: float, T: float, r: float, q: float, v: float) -> None:
    K = S * math.exp(m)
    sq, kq = S * math.exp(-q * T), K * math.exp(-r * T)
    tol = 16 * EPS * (sq + kq)
    c, p = _p(S, K, T, r, q, v, True), _p(S, K, T, r, q, v, False)
    assert max(sq - kq, 0.0) - tol <= c <= sq + tol
    assert max(kq - sq, 0.0) - tol <= p <= kq + tol


@given(spot, log_mny, st.floats(1e-3, 0.2), tenor, rate, yld, vol, st.booleans())
def test_strike_monotone_and_convex(
    S: float, m: float, dm: float, T: float, r: float, q: float, v: float, call: bool
) -> None:
    K1 = S * math.exp(m)
    K2, K3 = K1 * math.exp(dm), K1 * math.exp(2 * dm)
    p1, p2, p3 = (_p(S, K, T, r, q, v, call) for K in (K1, K2, K3))
    tol = 32 * EPS * (S * math.exp(-q * T) + K3 * math.exp(-r * T))
    if call:
        assert p2 <= p1 + tol
        assert p3 <= p2 + tol
    else:
        assert p2 >= p1 - tol
        assert p3 >= p2 - tol
    # convexity on a non-uniform grid: price at K2 below the chord
    w = (K3 - K2) / (K3 - K1)
    assert p2 <= w * p1 + (1 - w) * p3 + tol


@given(spot, log_mny, st.floats(1e-3, 0.2), tenor, rate, yld, vol, st.booleans())
def test_spot_monotone(
    S: float, m: float, ds: float, T: float, r: float, q: float, v: float, call: bool
) -> None:
    K = S * math.exp(m)
    S2 = S * math.exp(ds)
    a, b = _p(S, K, T, r, q, v, call), _p(S2, K, T, r, q, v, call)
    tol = 32 * EPS * (S2 * math.exp(-q * T) + K * math.exp(-r * T))
    assert (b >= a - tol) if call else (b <= a + tol)


@given(spot, log_mny, tenor, rate, yld, vol, st.floats(1e-3, 0.5), st.booleans())
def test_vol_monotone(
    S: float, m: float, T: float, r: float, q: float, v: float, dv: float, call: bool
) -> None:
    K = S * math.exp(m)
    a, b = _p(S, K, T, r, q, v, call), _p(S, K, T, r, q, v + dv, call)
    tol = 32 * EPS * (S * math.exp(-q * T) + K * math.exp(-r * T))
    assert b >= a - tol


@given(spot, log_mny, tenor, rate, st.floats(-0.02, 0.1), vol, st.floats(1e-3, 0.05))
def test_dividend_sensitivity_signs(
    S: float, m: float, T: float, r: float, q: float, v: float, dq: float
) -> None:
    K = S * math.exp(m)
    tol = 32 * EPS * (S + K * math.exp(-r * T))
    assert _p(S, K, T, r, q + dq, v, True) <= _p(S, K, T, r, q, v, True) + tol
    assert _p(S, K, T, r, q + dq, v, False) >= _p(S, K, T, r, q, v, False) - tol


@given(spot, log_mny, tenor, rate, yld, vol, st.floats(1e-3, 1e3), st.booleans())
def test_homogeneity(
    S: float, m: float, T: float, r: float, q: float, v: float, lam: float, call: bool
) -> None:
    K = S * math.exp(m)
    a = _p(S, K, T, r, q, v, call)
    b = _p(lam * S, lam * K, T, r, q, v, call)
    tol = 64 * EPS * lam * (S * math.exp(-q * T) + K * math.exp(-r * T))
    assert abs(b - lam * a) <= tol


@given(
    st.lists(
        st.tuples(spot, log_mny, tenor, rate, yld, vol, st.booleans()), min_size=1, max_size=20
    )
)
def test_scalar_matches_vector(
    rows: list[tuple[float, float, float, float, float, float, bool]],
) -> None:
    """Scalar and vector evaluation agree to a few ulps, amplified only by the tail factor.

    They are not bitwise identical: NumPy's SIMD exp/log/log1p loops give results that can
    differ by about 1 ulp depending on an element's position in the array (measured: 1.27 ulp
    for the same input at positions 0 and 4 of a length-6 array). The stability report has the
    details.
    """
    S = np.array([r[0] for r in rows])
    K = S * np.exp([r[1] for r in rows])
    T, rr, qq, v = (np.array([r[i] for r in rows]) for i in (2, 3, 4, 5))
    c = np.array([r[6] for r in rows])
    vec = bsm_price(S, K, T, rr, qq, v, is_call=c).price
    gvec = bsm_greeks(S, K, T, rr, qq, v, is_call=c)
    for i in range(len(rows)):
        s = v[i] * math.sqrt(T[i])
        d1 = (math.log(S[i] / K[i]) + (rr[i] - qq[i]) * T[i]) / s + 0.5 * s
        amp = 1.0 + d1 * d1 + abs(d1) / s
        scale = S[i] * math.exp(-qq[i] * T[i]) + K[i] * math.exp(-rr[i] * T[i])
        one = float(bsm_price(S[i], K[i], T[i], rr[i], qq[i], v[i], is_call=c[i]).price)
        assert abs(one - vec[i]) <= 16 * EPS * amp * max(abs(one), 1e-300) + 16 * EPS * scale * 1e-3
        g1 = bsm_greeks(S[i], K[i], T[i], rr[i], qq[i], v[i], is_call=c[i])
        for name in ("delta", "gamma", "vega", "rho"):
            a, b = float(getattr(g1, name)), float(getattr(gvec, name)[i])
            assert abs(a - b) <= 64 * EPS * amp * abs(a) + 1e-300
        th_scale = S[i] * v[i] / (2 * math.sqrt(T[i])) + abs(rr[i]) * K[i] + abs(qq[i]) * S[i]
        assert abs(float(g1.theta) - float(gvec.theta[i])) <= 64 * EPS * amp * th_scale


@given(st.floats(-60.0, 0.0), st.floats(1e-6, 30.0))
def test_kernel_scalar_matches_vector(x: float, s: float) -> None:
    vec, _ = log_norm_otm(np.array([x]), np.array([s]))
    one = log_norm_otm_scalar(x, s)
    assume(math.isfinite(one))
    assert abs(one - vec[0]) <= 8 * EPS * max(1.0, abs(one))


@given(spot, log_mny, tenor, rate, yld, vol, st.booleans())
def test_price_status_ok_or_underflow(
    S: float, m: float, T: float, r: float, q: float, v: float, call: bool
) -> None:
    res = bsm_price(S, S * math.exp(m), T, r, q, v, is_call=call)
    assert int(res.status) in (PriceStatus.OK, PriceStatus.UNDERFLOW)
    assert float(res.price) >= 0.0


@settings(max_examples=300)
@given(
    st.floats(1e-3, 1e5),
    st.floats(-0.3, 0.3),
    st.floats(-0.3, 0.3),
    st.floats(1e-3, 30.0),
    st.integers(-40, 40),
    st.booleans(),
)
def test_zero_vol_kink_side_resolution_is_never_wrong(
    S: float, r: float, q: float, T: float, ulps: int, call: bool
) -> None:
    """When the zero-vol Greeks claim a side of F = K, exact arithmetic must agree."""
    import mpmath as mp

    K = S * math.exp((r - q) * T)
    for _ in range(abs(ulps)):
        K = float(np.nextafter(K, np.inf if ulps > 0 else -np.inf))
    assume(K > 0)
    g = bsm_greeks(S, K, T, r, q, 0.0, is_call=call)
    with mp.workdps(60):
        x_true = mp.log(mp.mpf(S) / mp.mpf(K)) + (mp.mpf(r) - mp.mpf(q)) * mp.mpf(T)
    st_ = int(g.delta_status)
    if st_ == GreekStatus.EXACT_LIMIT:
        itm = (x_true > 0) if call else (x_true < 0)
        assert (float(g.delta) != 0.0) == bool(itm)
    elif st_ == GreekStatus.UNDEFINED:
        assert x_true == 0  # only a true kink may be UNDEFINED
    else:
        assert st_ == GreekStatus.UNRESOLVED_KINK
