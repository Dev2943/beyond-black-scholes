"""Phase 1C property tests on the CRR lattice.

Each property is labelled with what it is on the *finite* lattice:
- [lattice-exact]: holds on every admissible lattice up to rounding. Proofs are in
  docs/phase1c/crr-math.md section 3.
- [observed]: a continuous-model property with no lattice guarantee. It is asserted because no
  violation was found in 600 random cases (bumps down to 0.05%). A violation would be a
  reportable discretisation effect, not necessarily a bug.
"""

from __future__ import annotations

import math

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from amopt.pricing.contracts import MarketState, PricingStatus, VanillaContract
from amopt.pricing.lattice import CRRConfig, CRREngine

EPS = 2.220446049250313e-16
mny = st.floats(-0.6, 0.6)
tenor = st.floats(0.02, 5.0)
rate = st.floats(-0.04, 0.12)
yld = st.floats(-0.03, 0.10)
vol = st.floats(0.08, 0.8)
steps = st.integers(20, 300)
right = st.sampled_from(["call", "put"])


def V(
    r_: str, ex: str, S: float, K: float, T: float, r: float, q: float, v: float, n: int
) -> float:
    res = CRREngine(CRRConfig(steps=n, european_twin=False)).price(
        VanillaContract.of(r_, ex, K, T),
        MarketState(S, r, q, v),
    )
    assume(res.status is PricingStatus.OK)
    return res.value


@given(mny, tenor, rate, yld, vol, steps, right)
def test_american_dominates_european_and_intrinsic(
    m: float, T: float, r: float, q: float, v: float, n: int, rt: str
) -> None:
    """[lattice-exact] max(g, c) >= c node by node, and >= g at the root."""
    S, K = 100.0, 100.0 * math.exp(m)
    a, e = V(rt, "american", S, K, T, r, q, v, n), V(rt, "european", S, K, T, r, q, v, n)
    assert a >= e - 8 * EPS * (S + K)
    assert a >= (max(S - K, 0) if rt == "call" else max(K - S, 0)) - 8 * EPS * (S + K)


@given(mny, tenor, st.floats(0.0, 0.12), st.floats(-0.03, 0.0), vol, steps)
def test_call_without_dividends_equals_european(
    m: float, T: float, r: float, q: float, v: float, n: int
) -> None:
    """[lattice-exact] q <= 0, r >= 0: continuation >= S - K e^{-r dt} >= S - K at every node."""
    S, K = 100.0, 100.0 * math.exp(m)
    a, e = V("call", "american", S, K, T, r, q, v, n), V("call", "european", S, K, T, r, q, v, n)
    assert abs(a - e) <= 64 * EPS * (S + K)


@given(mny, tenor, rate, yld, vol, steps)
def test_american_put_call_symmetry(
    m: float, T: float, r: float, q: float, v: float, n: int
) -> None:
    """[lattice-exact] C(S, K, r, q) = P(K, S, q, r): with d = 1/u, 1 - p' = p u e^{-(r-q)dt}
    (change of numeraire to the stock), so the swapped lattice is the same lattice."""
    S, K = 100.0, 100.0 * math.exp(m)
    c = V("call", "american", S, K, T, r, q, v, n)
    p = V("put", "american", K, S, T, q, r, v, n)
    assert abs(c - p) <= 1e-11 * (S + K)


@given(mny, st.floats(1e-3, 0.1), tenor, rate, yld, vol, steps, right)
def test_monotone_in_spot(
    m: float, dm: float, T: float, r: float, q: float, v: float, n: int, rt: str
) -> None:
    """[lattice-exact] payoff monotone in S; positive linear steps and max preserve it."""
    S, K = 100.0, 100.0 * math.exp(m)
    a, b = (
        V(rt, "american", S, K, T, r, q, v, n),
        V(rt, "american", S * math.exp(dm), K, T, r, q, v, n),
    )
    tol = 32 * EPS * (S + K)
    assert (b >= a - tol) if rt == "call" else (b <= a + tol)


@given(mny, st.floats(1e-3, 0.1), tenor, rate, yld, vol, steps, right)
def test_convex_in_strike(
    m: float, dk: float, T: float, r: float, q: float, v: float, n: int, rt: str
) -> None:
    """[lattice-exact] payoff convex in K; positive linear steps and max preserve convexity."""
    S = 100.0
    K1, K2, K3 = 100 * math.exp(m - dk), 100 * math.exp(m), 100 * math.exp(m + dk)
    v1, v2, v3 = (V(rt, "american", S, k, T, r, q, v, n) for k in (K1, K2, K3))
    w = (K3 - K2) / (K3 - K1)
    assert v2 <= w * v1 + (1 - w) * v3 + 64 * EPS * (S + K3)


@given(mny, tenor, rate, yld, vol, steps, right, st.floats(1e-3, 1e3))
def test_homogeneity(
    m: float, T: float, r: float, q: float, v: float, n: int, rt: str, lam: float
) -> None:
    """[lattice-exact] V(lam S, lam K) = lam V(S, K): every node scales by lam."""
    S, K = 100.0, 100.0 * math.exp(m)
    a, b = (
        V(rt, "american", S, K, T, r, q, v, n),
        V(rt, "american", lam * S, lam * K, T, r, q, v, n),
    )
    assert abs(b - lam * a) <= 1e-12 * lam * (S + K)


@settings(max_examples=100)
@given(mny, tenor, rate, yld, vol, st.integers(20, 200), right, st.floats(5e-4, 0.05))
def test_vol_monotone_observed(
    m: float, T: float, r: float, q: float, v: float, n: int, rt: str, dv: float
) -> None:
    """[observed] the continuous American price is increasing in sigma; on a fixed lattice
    the node grid moves with sigma, so this is not guaranteed."""
    S, K = 100.0, 100.0 * math.exp(m)
    a = V(rt, "american", S, K, T, r, q, v, n)
    b = V(rt, "american", S, K, T, r, q, v * (1 + dv), n)
    assert b >= a - 1e-12 * (S + K)


@given(mny, tenor, rate, yld, vol, st.integers(20, 200), st.integers(1, 50), right)
def test_maturity_monotone_at_fixed_dt(
    m: float, T: float, r: float, q: float, v: float, n: int, extra: int, rt: str
) -> None:
    """[lattice-exact] extend the lattice by `extra` steps of the *same* dt: the longer option's
    exercise set contains every stopping rule of the shorter one, so its value cannot be lower."""
    S, K = 100.0, 100.0 * math.exp(m)
    a = V(rt, "american", S, K, T, r, q, v, n)
    b = V(rt, "american", S, K, T * (n + extra) / n, r, q, v, n + extra)
    assert b >= a - 64 * EPS * (S + K)


def test_maturity_monotonicity_can_fail_at_fixed_n() -> None:
    """Discretisation effect, found by Hypothesis (Phase 1C). With n fixed, a longer T means a
    coarser dt and a different node grid. Here the 20-step American call *loses* value when T
    grows by 3.125%. The continuous-model property does not transfer to fixed-n lattices."""
    eng = CRREngine(CRRConfig(steps=20, european_twin=False))
    st_ = MarketState(100.0, 0.0, 0.09375, 0.09375)
    a = eng.price(VanillaContract.of("call", "american", 100.0, 2.0), st_)
    b = eng.price(VanillaContract.of("call", "american", 100.0, 2.0625), st_)
    assert a.ok
    assert b.ok
    assert b.value < a.value  # documents the effect; magnitude 0.0035 (0.24%)
