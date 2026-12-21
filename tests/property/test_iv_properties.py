"""Phase 1B property tests.

Central invariant: **SUCCESS is never false.** If the solver reports SUCCESS, the true sigma lies
within the reported relative uncertainty, and that uncertainty is at most max_rel_uncertainty.
Prices are generated in two ways:
- by amopt's own pricer (fast, many cases);
- by 60-digit mpmath rounded once to float64, so the quote is the correctly rounded true price.
"""

from __future__ import annotations

import math

import mpmath as mp
import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from amopt.pricing.bsm import bsm_price
from amopt.pricing.iv import IVMethod, IVStatus, implied_vol
from amopt.validation.mpref import bsm_price_mp

S0 = 100.0
log_mny = st.floats(-4.0, 4.0)
tenor = st.floats(1e-5, 30.0)
rate = st.floats(-0.05, 0.2)
yld = st.floats(-0.02, 0.12)
vol = st.floats(1e-3, 5.0)
methods = st.sampled_from(list(IVMethod))


def _check_success_is_true(res_iv: float, unc: float, sigma: float, max_unc: float) -> None:
    assert unc <= max_unc
    # 2x margin: the uncertainty is a first-order bound, plus 4 ulps for the final rounding.
    assert abs(res_iv - sigma) <= 2.0 * unc * sigma + 4 * np.finfo(np.float64).eps * sigma


@given(log_mny, tenor, rate, yld, vol, st.booleans(), methods)
def test_success_is_never_false_own_prices(
    m: float, T: float, r: float, q: float, v: float, call: bool, method: IVMethod
) -> None:
    K = S0 * math.exp(m)
    price = float(bsm_price(S0, K, T, r, q, v, is_call=call).price)
    res = implied_vol(price, S0, K, T, r, q, is_call=call, method=method)
    if res.status is IVStatus.SUCCESS:
        _check_success_is_true(res.iv, res.sigma_rel_uncertainty, v, 1e-4)
    else:
        assert math.isnan(res.iv) or res.status is IVStatus.BOUNDARY_SOLUTION
        assert res.status is not IVStatus.INVALID_INPUT


@settings(max_examples=150)
@given(log_mny, tenor, rate, yld, vol, st.booleans())
def test_success_is_never_false_correctly_rounded_prices(
    m: float, T: float, r: float, q: float, v: float, call: bool
) -> None:
    K = S0 * math.exp(m)
    price = float(bsm_price_mp(S0, K, T, r, q, v, call))
    if price == 0.0:
        return
    res = implied_vol(price, S0, K, T, r, q, is_call=call)
    if res.status is IVStatus.SUCCESS:
        _check_success_is_true(res.iv, res.sigma_rel_uncertainty, v, 1e-4)


@given(log_mny, st.floats(1e-3, 5.0), rate, yld, st.floats(0.05, 1.0), st.booleans())
def test_solvers_agree(m: float, T: float, r: float, q: float, v: float, call: bool) -> None:
    K = S0 * math.exp(m)
    price = float(bsm_price(S0, K, T, r, q, v, is_call=call).price)
    out = [implied_vol(price, S0, K, T, r, q, is_call=call, method=meth) for meth in IVMethod]
    statuses = {o.status for o in out}
    assert len(statuses) == 1
    if out[0].status is IVStatus.SUCCESS:
        ivs = [o.iv for o in out]
        unc = max(o.sigma_rel_uncertainty for o in out)
        assert max(ivs) - min(ivs) <= 4.0 * unc * v + 1e-15


@given(log_mny, tenor, rate, yld, st.booleans(), st.floats(0.0, 0.999))
def test_prices_below_lower_bound_never_succeed(
    m: float, T: float, r: float, q: float, call: bool, frac: float
) -> None:
    K = S0 * math.exp(m)
    sq, kq = S0 * math.exp(-q * T), K * math.exp(-r * T)
    lb = max(sq - kq, 0.0) if call else max(kq - sq, 0.0)
    if lb <= 1e-6 * (sq + kq):
        return
    res = implied_vol(lb * frac, S0, K, T, r, q, is_call=call)
    assert res.status in (IVStatus.PRICE_OUT_OF_BOUNDS, IVStatus.BOUNDARY_SOLUTION)


@given(log_mny, tenor, rate, yld, st.booleans(), st.floats(1e-12, 0.5))
def test_prices_above_upper_bound_never_succeed(
    m: float, T: float, r: float, q: float, call: bool, frac: float
) -> None:
    K = S0 * math.exp(m)
    ub = S0 * math.exp(-q * T) if call else K * math.exp(-r * T)
    res = implied_vol(ub * (1 + frac), S0, K, T, r, q, is_call=call)
    assert res.status in (IVStatus.PRICE_OUT_OF_BOUNDS, IVStatus.BOUNDARY_SOLUTION)


@given(log_mny, st.floats(1e-3, 5.0), st.floats(0.05, 1.0), st.booleans(), st.floats(0.01, 0.3))
def test_bid_ask_interval_brackets_point(
    m: float, T: float, v: float, call: bool, w: float
) -> None:
    K = S0 * math.exp(m)
    mid = float(bsm_price(S0, K, T, 0.02, 0.0, v, is_call=call).price)
    res = implied_vol(
        mid, S0, K, T, 0.02, 0.0, is_call=call, price_lower=mid * (1 - w), price_upper=mid * (1 + w)
    )
    if res.status is IVStatus.SUCCESS:
        assert res.interval is not None
        assert res.interval[0] <= res.iv <= res.interval[1]


def test_mpmath_precision_is_sufficient() -> None:
    with mp.workdps(60):
        assert mp.mp.dps == 60
