"""Discrete cash dividends in the FD engine (ADR-0014, model A: spot drop + jump condition)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import CashDividend, MarketState, PricingStatus, VanillaContract
from amopt.pricing.engines import BSMEngine
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.lattice import CRREngine
from amopt.pricing.lattice.crr import ExerciseBoundary
from amopt.pricing.lattice.lr import LREngine

pytestmark = pytest.mark.unit
K, T, R, V = 100.0, 1.0, 0.05, 0.25


def _fd(right: str, ex: str, S: float, divs: tuple[CashDividend, ...], N: int = 1000,
        **kw: Any) -> Any:  # fmt: skip
    cfg = FDConfig(space_steps=N, time_steps=N, **kw)
    return FDEngine(cfg).price(VanillaContract.of(right, ex, K, T), MarketState(S, R, 0.0, V, divs))


def test_schedule_validation() -> None:
    with pytest.raises(ValueError, match="increasing"):
        MarketState(100.0, R, 0.0, V, (CashDividend(0.5, 1.0), CashDividend(0.5, 1.0)))
    with pytest.raises(ValueError, match="> 0"):
        CashDividend(0.0, 1.0)
    with pytest.raises(ValueError, match=">= 0"):
        CashDividend(0.5, -1.0)


def test_other_engines_refuse_cash_dividends() -> None:
    st = MarketState(100.0, R, 0.0, V, (CashDividend(0.5, 2.0),))
    c = VanillaContract.of("put", "european", K, T)
    for eng in (BSMEngine(), CRREngine(), LREngine()):
        res = eng.price(c, st)
        assert res.status is PricingStatus.UNSUPPORTED
        assert "ADR-0014" in str(res.diagnostics["reason"])


def test_dividends_after_expiry_are_ignored_and_reported() -> None:
    divs = (CashDividend(1.0, 5.0), CashDividend(1.5, 5.0))  # ex-date at T counts as after
    res = _fd("call", "european", 100.0, divs, 400)
    base = _fd("call", "european", 100.0, (), 400)
    assert res.value == base.value
    assert res.diagnostics["cash_dividends_ignored"] == 2


def test_vanishing_dividend_is_continuous() -> None:
    """D = 1e-12 changes only the time schedule (an inserted level and a Rannacher restart):
    measured difference 1.3e-6 at N = 1000, i.e. time-discretisation level."""
    a = _fd("call", "european", 100.0, (CashDividend(0.5, 1e-12),)).value
    b = _fd("call", "european", 100.0, ()).value
    assert abs(a - b) < 5e-6


def test_ex_date_immediately_after_valuation() -> None:
    """V_div(S) = V_nodiv(S - D) (European) when the ex-date is at 0+; measured 1.4e-4 at
    N = 1000 (the PDE's own discretisation error)."""
    res = _fd("call", "european", 100.0, (CashDividend(1e-6, 3.0),))
    exact = float(bsm_price(97.0, K, T, R, 0.0, V, is_call=True).price)
    assert abs(res.value - exact) < 3e-4


def test_put_call_parity_model_a() -> None:
    """C - P = S - sum D_i e^{-r t_i} (q = 0) while S > D on all relevant paths."""
    divs = (CashDividend(0.3, 2.0), CashDividend(0.8, 2.0))
    c = _fd("call", "european", 100.0, divs).value
    p = _fd("put", "european", 100.0, divs).value
    fwd = 100.0 - sum(d.amount * math.exp(-R * d.time) for d in divs) - K * math.exp(-R * T)
    assert c - p == pytest.approx(fwd, abs=5e-4)


def test_european_against_monte_carlo_of_model_a() -> None:
    """Exact GBM between ex-dates and the drop at each, 400k paths, fixed seed; within 3 SE
    (the study with 2e6 paths gave z = -0.27 call, -0.77 put)."""
    divs = (CashDividend(0.3, 2.0), CashDividend(0.8, 2.0))
    rng = np.random.default_rng(20261221)
    n = 400_000
    s = np.full(n, 100.0)
    t0 = 0.0
    for d in (*divs, None):
        t1 = d.time if d is not None else T
        dt = t1 - t0
        s = s * np.exp((R - 0.5 * V * V) * dt + V * math.sqrt(dt) * rng.standard_normal(n))
        if d is not None:
            s = np.maximum(s - d.amount, 0.0)
        t0 = t1
    for right in ("call", "put"):
        pay = np.maximum(s - K, 0.0) if right == "call" else np.maximum(K - s, 0.0)
        mc = math.exp(-R * T) * pay.mean()
        se = math.exp(-R * T) * pay.std() / math.sqrt(n)
        pde = _fd(right, "european", 100.0, divs).value
        assert abs(pde - mc) < 3 * se


def test_american_call_exercises_only_just_before_ex_dates() -> None:
    divs = (CashDividend(0.4, 3.0), CashDividend(0.9, 3.0))
    res = _fd("call", "american", 110.0, divs, 800, boundary=True, european_twin=True)
    d = res.diagnostics
    b = d["boundary"]
    assert isinstance(b, ExerciseBoundary)
    assert int(b.exercised_nodes.max()) == 0  # no exercise between ex-dates (q = 0)
    assert all(n > 0 for n in d["dividend_exercise_nodes"])  # exercise at t_d-
    assert float(d["early_exercise_premium"]) > 1.0


@pytest.mark.parametrize("S", [50.0, 100.0, 151.0, 200.0])
def test_huge_dividend_limits(S: float) -> None:
    """D = 150 at t = 0.5 wipes the stock out wherever S(t_d) <= 150 (limited liability)."""
    divs = (CashDividend(0.5, 150.0),)
    vals = {}
    for right in ("call", "put"):
        for ex in ("european", "american"):
            res = _fd(right, ex, S, divs, 400)
            assert res.status is PricingStatus.OK
            vals[right, ex] = res.value
            assert math.isfinite(vals[right, ex])
    assert vals["put", "american"] >= vals["put", "european"] - 1e-10
    assert vals["call", "american"] >= vals["call", "european"] - 1e-10
    if S == 50.0:  # S(t_d) <= 150 almost surely: put pays K, American exercises at t_d
        assert vals["put", "european"] == pytest.approx(K * math.exp(-R * T), abs=1e-3)
        assert vals["put", "american"] == pytest.approx(K * math.exp(-R * 0.5), abs=1e-3)
    if S == 200.0:  # deep ITM call: exercise just before the ex-date, S - K e^{-r t_d}
        assert vals["call", "american"] == pytest.approx(S - K * math.exp(-R * 0.5), abs=2e-3)


def test_greeks_available_with_dividends() -> None:
    res = _fd("put", "american", 100.0, (CashDividend(0.5, 2.0),), 400, greeks=True)
    avail = res.diagnostics["greek_availability"]
    assert all(str(x).startswith("ok") for x in avail.values())
    g = res.greeks
    assert -1.0 < g.delta < 0.0
    assert g.gamma > 0.0
