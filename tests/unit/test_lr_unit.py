"""Leisen-Reimer tree: construction, stability, statuses and convergence (Phase 1D-A)."""

from __future__ import annotations

import itertools
import math

import mpmath as mp
import numpy as np
import pytest

from amopt.pricing.bsm import bsm_greeks, bsm_price
from amopt.pricing.contracts import MarketState, PricingStatus, VanillaContract
from amopt.pricing.lattice import RegionKind
from amopt.pricing.lattice.crr import ExerciseBoundary
from amopt.pricing.lattice.lr import LRConfig, LREngine, lr_params, peizer_pratt_2

pytestmark = pytest.mark.unit


def _price(right: str, ex: str, S: float, K: float, T: float, r: float, q: float, v: float,
           n: int, **kw: bool) -> tuple[float, PricingStatus, dict[str, object]]:  # fmt: skip
    res = LREngine(LRConfig(steps=n, **kw)).price(
        VanillaContract.of(right, ex, K, T), MarketState(S, r, q, v)
    )
    return res.value, res.status, dict(res.diagnostics)


def test_even_steps_rejected_not_silently_changed() -> None:
    with pytest.raises(ValueError, match="odd"):
        LRConfig(steps=1000)
    with pytest.raises(ValueError, match="odd"):
        peizer_pratt_2(0.3, 10)


@pytest.mark.parametrize("n", [1, 3, 11, 101, 1001])
@pytest.mark.parametrize("z", [-8.0, -2.0, -0.3, 0.0, 0.3, 2.0, 8.0])
def test_peizer_pratt_tails_are_consistent(z: float, n: int) -> None:
    t = peizer_pratt_2(z, n)
    m = peizer_pratt_2(-z, n)
    assert t.p == m.q  # exact antisymmetry h(-z) = 1 - h(z)
    assert t.q == m.p
    assert abs(t.p + t.q - 1.0) <= 2e-16
    small = min(t.p, t.q)  # the tail formed directly; the other is 1 - small
    log_small, log_big = (t.log_p, t.log_q) if t.p <= t.q else (t.log_q, t.log_p)
    assert log_small == pytest.approx(float(mp.log(mp.mpf(small))), rel=4e-16)
    assert log_big == pytest.approx(float(mp.log1p(-mp.mpf(small))), rel=4e-16, abs=1e-300)


def test_peizer_pratt_small_tail_has_no_cancellation() -> None:
    """h(z; n) ~ 1/2 + z/(2 sqrt n), so the per-step probability is tiny only for |z| >> sqrt n.
    At z = -80, n = 101 it is ~1e-28, where 0.5 - 0.5 sqrt(1 - e) would round to 0."""
    z, n = -80.0, 101
    t = peizer_pratt_2(z, n)
    a = mp.mpf(z) / (n + mp.mpf(1) / 3 + mp.mpf("0.1") / (n + 1))
    exact = mp.mpf("0.5") - mp.mpf("0.5") * mp.sqrt(1 - mp.exp(-(a**2) * (n + mp.mpf(1) / 6)))
    assert t.p < 1e-20
    assert t.p == pytest.approx(float(exact), rel=1e-13)


@pytest.mark.parametrize("n", [3, 101, 1001])
def test_inversion_property_against_exact_binomial_tail(n: int) -> None:
    """P[Bin(n, h(z; n)) >= (n+1)/2] approximates Phi(z) with error O(n^-2) (measured:
    peizer_pratt_check.py). Bound 1e-3 n^-2 * (n/3)^0 is not used; the per-n bounds below are
    2x the measured maxima over z in [-3, 3]."""
    bound = {3: 1.3e-3, 101: 1.6e-6, 1001: 1.7e-8}[n]
    mp.mp.dps = 40
    j = (n + 1) // 2
    for z in (-3.0, -1.0, -0.1, 0.4, 1.5, 3.0):
        p = peizer_pratt_2(z, n).p
        tail = mp.betainc(j, n - j + 1, 0, mp.mpf(p), regularized=True)
        assert abs(float(tail - mp.ncdf(z))) < bound


@pytest.mark.parametrize(("r", "q"), [(0.05, 0.0), (0.04, 0.02), (-0.1, -0.05), (0.0, 0.3)])
def test_tree_is_martingale_and_brackets_forward(r: float, q: float) -> None:
    for n in (1, 11, 501):
        prm = lr_params(100.0, 95.0, 1.3, r, q, 0.25, n)
        assert prm.admissible
        g = math.exp((r - q) * prm.dt)
        resid = prm.p * math.exp(prm.log_u) + prm.p_down * math.exp(prm.log_d) - g
        assert abs(resid) <= 4 * np.finfo(float).eps
        assert prm.log_d < (r - q) * prm.dt < prm.log_u


def test_european_put_call_parity_on_tree() -> None:
    S, K, T, r, q, v = 100.0, 105.0, 0.75, 0.04, 0.02, 0.3
    fwd = S * math.exp(-q * T) - K * math.exp(-r * T)
    for n in (11, 101, 1001):
        c, _, _ = _price("call", "european", S, K, T, r, q, v, n)
        p, _, _ = _price("put", "european", S, K, T, r, q, v, n)
        assert c - p == pytest.approx(fwd, abs=5e-11)


@pytest.mark.parametrize("right", ["call", "put"])
def test_european_converges_at_second_order(right: str) -> None:
    """Measured error ratio per doubling 3.86 -> 3.99 (both rights)."""
    S, K, T, r, q, v = 100.0, 105.0, 0.75, 0.04, 0.02, 0.3
    ref = float(bsm_price(S, K, T, r, q, v, is_call=right == "call").price)
    errs = [abs(_price(right, "european", S, K, T, r, q, v, n)[0] - ref) for n in (201, 401, 801)]
    assert errs[2] < 1e-6
    for a, b in itertools.pairwise(errs):
        assert 3.7 < a / b < 4.3


def test_american_put_first_order_monotone_from_below() -> None:
    """Measured: errors -4.81e-3 (n=101) ... -7.24e-5 (n=6401), ratio ~2 per doubling,
    always below the reference (QuantLib FD Richardson 4.48667442 +- 4.8e-7)."""
    S, K, T, r, q, v = 36.0, 40.0, 1.0, 0.06, 0.0, 0.2
    ref = 4.48667442
    vals = [_price("put", "american", S, K, T, r, q, v, n)[0] for n in (201, 401, 801, 1601)]
    errs = [x - ref for x in vals]
    assert all(e < 0 for e in errs)
    for a, b in itertools.pairwise(errs):
        assert 1.8 < a / b < 2.2


def test_american_dominates_european_and_intrinsic() -> None:
    for S, K, r, q in [
        (36.0, 40.0, 0.06, 0.0),
        (100.0, 90.0, 0.03, 0.08),
        (100.0, 100.0, 0.0, 0.0),
    ]:
        for right in ("call", "put"):
            am, st, d = _price(right, "american", S, K, 1.0, r, q, 0.25, 301)
            assert st is PricingStatus.OK
            eu = float(d["lattice_european"])  # type: ignore[arg-type]
            assert am >= eu - 1e-14
            assert am >= max(S - K, 0.0) if right == "call" else am >= max(K - S, 0.0)


def test_american_call_without_dividends_equals_european() -> None:
    am, _, d = _price("call", "american", 100.0, 95.0, 1.0, 0.05, 0.0, 0.3, 501)
    assert am == pytest.approx(float(d["lattice_european"]), abs=1e-13)  # type: ignore[arg-type]


def test_saturated_probabilities_give_status() -> None:
    """d2 ~ 460 with n = 101: both Peizer-Pratt tails underflow; reported, not clipped."""
    val, st, d = _price("call", "american", 100.0, 1.0, 1.0, 0.0, 0.0, 0.01, 101)
    assert st is PricingStatus.INVALID_LATTICE
    assert math.isnan(val)
    assert "saturate" in str(d["reason"])


def test_node_range_checked_before_exponentials() -> None:
    val, st, d = _price("put", "european", 100.0, 100.0, 1.0, 0.0, 0.0, 500.0, 1001)
    assert st in (PricingStatus.OUT_OF_DOMAIN, PricingStatus.INVALID_LATTICE)
    assert math.isnan(val)
    assert "reason" in d


def test_greeks_against_bsm_european() -> None:
    """Measured at n = 1001: |delta err| 3.3e-5 (tree delta sits at date 1, not 0), gamma
    5.8e-6, vega 1.9e-6, theta 3.5e-7, rho 7.6e-7. Bounds are 3x those."""
    S, K, T, r, q, v = 100.0, 105.0, 0.75, 0.04, 0.02, 0.3
    bound = {"delta": 1e-4, "gamma": 2e-5, "vega": 6e-6, "theta": 1.1e-6, "rho": 2.3e-6}
    for right in ("call", "put"):
        res = LREngine(LRConfig(steps=1001, greeks=True)).price(
            VanillaContract.of(right, "european", K, T), MarketState(S, r, q, v)
        )
        ref = bsm_greeks(S, K, T, r, q, v, is_call=right == "call")
        assert res.greeks is not None
        for k, b in bound.items():
            assert abs(getattr(res.greeks, k) - float(getattr(ref, k))) < b, k


def test_one_step_greek_availability() -> None:
    res = LREngine(LRConfig(steps=1, greeks=True)).price(
        VanillaContract.of("put", "american", 100.0, 1.0), MarketState(100.0, 0.05, 0.0, 0.2)
    )
    avail = res.diagnostics["greek_availability"]
    assert isinstance(avail, dict)
    assert avail["gamma"].startswith("unavailable")
    assert avail["delta"] == "ok"
    assert avail["theta"].startswith("ok")  # calendar repricing needs no date-2 node


def test_negative_rate_call_bounded_interval() -> None:
    """Battauz et al. double continuation region (r < q < 0) appears in LR as well."""
    _, st, d = _price("call", "american", 100.0, 100.0, 2.0, -0.10, -0.05, 0.20, 401,
                      boundary=True)  # fmt: skip
    assert st is PricingStatus.OK
    b = d["boundary"]
    assert isinstance(b, ExerciseBoundary)
    assert b.double_continuation_expected
    assert b.disconnected_dates == 0
    assert b.bounded_interval_dates > 0
    kinds = set(np.unique(b.region_kind).tolist())
    assert kinds <= {RegionKind.NONE, RegionKind.UPPER_TAIL, RegionKind.BOUNDED_INTERVAL}
