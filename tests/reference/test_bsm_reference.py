"""Phase 1A reference tests: amopt vs 60-digit mpmath and vs QuantLib 1.40.

Tolerance policy (stability report, section 4): |error| <= C * eps * cond, where
cond = |V| + sum_i |x_i dV/dx_i| is the change caused by one unit of relative rounding in every
input. For Greeks the scale is the Greek's own value, checked separately against the
1-ulp input-sensitivity in the report. No absolute floor is used except for values below the
float64 normal range, which must carry the UNDERFLOW status instead.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from amopt.pricing.bsm import GreekStatus, PriceStatus, bsm_greeks, bsm_price
from amopt.validation.mpref import bsm_mp

EPS = float(np.finfo(np.float64).eps)
TINY = float(np.finfo(np.float64).tiny)
C_PRICE = 16.0  # measured worst case 2.2 (report), margin 7x
C_GREEK_REL = 4096.0  # relative to |G|: d1-error amplification in tails (report, section 3)


def _grid(n: int, seed: int) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    return {
        "S": 100.0 * np.ones(n),
        "K": 100.0 * np.exp(rng.uniform(-2.5, 2.5, n)),
        "T": 10 ** rng.uniform(-4, 1.5, n),
        "r": rng.uniform(-0.05, 0.15, n),
        "q": rng.uniform(-0.02, 0.10, n),
        "sigma": 10 ** rng.uniform(-3, 1, n),
        "call": rng.random(n) < 0.5,
    }


def test_price_vs_mpmath_conditioning_aware() -> None:
    g = _grid(400, 11)
    res = bsm_price(g["S"], g["K"], g["T"], g["r"], g["q"], g["sigma"], is_call=g["call"])
    worst = 0.0
    for i in range(len(g["S"])):
        args = (g["S"][i], g["K"][i], g["T"][i], g["r"][i], g["q"][i], g["sigma"][i])
        m = bsm_mp(*args, bool(g["call"][i]))
        ref = float(m.price)
        if ref < TINY:
            assert res.status[i] == PriceStatus.UNDERFLOW
            continue
        assert res.status[i] == PriceStatus.OK
        ratio = abs(res.price[i] - ref) / (EPS * m.condition_scale(*args))
        worst = max(worst, ratio)
    assert worst <= C_PRICE, worst


def test_greeks_vs_mpmath() -> None:
    g = _grid(300, 12)
    res = bsm_greeks(g["S"], g["K"], g["T"], g["r"], g["q"], g["sigma"], is_call=g["call"])
    for i in range(len(g["S"])):
        args = (g["S"][i], g["K"][i], g["T"][i], g["r"][i], g["q"][i], g["sigma"][i])
        m = bsm_mp(*args, bool(g["call"][i]))
        for name in ("delta", "gamma", "vega", "theta", "rho"):
            ref = float(getattr(m, name))
            got = float(getattr(res, name)[i])
            status = getattr(res, f"{name}_status")[i]
            if abs(ref) < TINY:
                assert status in (GreekStatus.UNDERFLOW, GreekStatus.ANALYTIC)
                continue
            assert status == GreekStatus.ANALYTIC
            assert abs(got - ref) <= C_GREEK_REL * EPS * abs(ref), (name, args, got, ref)


ql: Any = pytest.importorskip("QuantLib")


def _ql_greeks(
    S: float, K: float, days: int, r: float, q: float, v: float, call: bool
) -> tuple[float, ...]:
    today = ql.Date(2, 1, 2025)
    ql.Settings.instance().evaluationDate = today
    dc = ql.Actual365Fixed()
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(S)),
        ql.YieldTermStructureHandle(ql.FlatForward(today, q, dc, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(today, r, dc, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(today, ql.NullCalendar(), v, dc)),
    )
    opt = ql.VanillaOption(
        ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K),
        ql.EuropeanExercise(today + days),
    )
    opt.setPricingEngine(ql.AnalyticEuropeanEngine(proc))
    return opt.NPV(), opt.delta(), opt.gamma(), opt.vega(), opt.theta(), opt.rho()


def test_quantlib_identical_assumptions() -> None:
    rng = np.random.default_rng(13)
    worst = 0.0
    for _ in range(200):
        days = int(rng.integers(1, 3650))
        T = days / 365.0
        S, K = 100.0, float(100 * math.exp(rng.uniform(-1, 1)))
        r, q = float(rng.uniform(-0.03, 0.1)), float(rng.uniform(-0.01, 0.08))
        v, call = float(10 ** rng.uniform(-1.5, 0.3)), bool(rng.random() < 0.5)
        qlv = _ql_greeks(S, K, days, r, q, v, call)
        p = float(bsm_price(S, K, T, r, q, v, is_call=call).price)
        g = bsm_greeks(S, K, T, r, q, v, is_call=call)
        ours = (p, float(g.delta), float(g.gamma), float(g.vega), float(g.theta), float(g.rho))
        m = bsm_mp(S, K, T, r, q, v, call)
        # QuantLib evaluates the textbook difference, whose absolute error scales with
        # eps * (S e^{-qT} + K e^{-rT}) rather than with the price (measured <= 1.1 in units of
        # that scale; it returns a negative price for one deep-OTM case on this grid).
        ql_scale = S * math.exp(-q * T) + K * math.exp(-r * T)
        tol = C_PRICE * EPS * m.condition_scale(S, K, T, r, q, v) + 4 * EPS * ql_scale
        worst = max(worst, abs(ours[0] - qlv[0]) / tol)
        for a, b in zip(ours[1:], qlv[1:], strict=True):
            assert abs(a - b) <= 1e-10 * max(1.0, abs(b)), (a, b)
    assert worst <= 1.0, worst
