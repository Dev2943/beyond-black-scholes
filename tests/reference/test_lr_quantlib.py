"""Leisen-Reimer vs QuantLib 1.40 ("lr"), and the QuantLib American terminal-date observation.

QuantLib is a reference implementation, not ground truth. Its LeisenReimer tree
(ql/methods/lattices/binomialtree.cpp, tag v1.40) follows equations (24:1)-(24:4) of the
working paper with the same Peizer-Pratt method-2 inversion, so prices, deltas and gammas must
agree at rounding level for European contracts.

American comparisons use only step counts where QuantLib's time grid ends exactly at T: on
other step counts QuantLib 1.40 skips the terminal payoff of its American lattice (source-level
cause, see test_quantlib_american_terminal_payoff_mechanism and
docs/phase1d/quantlib-american-terminal.md).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from amopt.pricing.contracts import MarketState, VanillaContract
from amopt.pricing.lattice import CRRConfig, CRREngine, Probability
from amopt.pricing.lattice.lr import LRConfig, LREngine

ql: Any = pytest.importorskip("QuantLib")
TODAY = ql.Date(2, 1, 2025)
DC = ql.Actual365Fixed()


def _opt(S: float, K: float, days: int, r: float, q: float, v: float, call: bool, am: bool,
         tree: str, n: int) -> Any:  # fmt: skip
    ql.Settings.instance().evaluationDate = TODAY
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(S)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, q, DC, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, r, DC, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(TODAY, ql.NullCalendar(), v, DC)),
    )
    ex = ql.AmericanExercise(TODAY, TODAY + days) if am else ql.EuropeanExercise(TODAY + days)
    opt = ql.VanillaOption(ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K), ex)
    opt.setPricingEngine(ql.BinomialVanillaEngine(proc, tree, n))
    return opt


def _ql_q(S: float, days: int, r: float, q: float, v: float) -> float:
    """Dividend yield that reproduces QuantLib's tree drift exactly.

    QuantLib's tree takes its drift from process->drift(0, x0) (binomialtree.hpp line 46),
    a numerically differentiated forward rate: for these curves it differs from r - q - v^2/2
    by ~1.2e-12, which moves prices by ~1e-10 (dV/d drift ~ S T). Discounting uses the exact
    zero rate. Using q_eff = r - v^2/2 - drift_QL gives both libraries identical inputs."""
    ql.Settings.instance().evaluationDate = TODAY
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(S)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, q, DC, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, r, DC, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(TODAY, ql.NullCalendar(), v, DC)),
    )
    return float(r - 0.5 * v * v - proc.drift(0.0, S))


def _grid_ends_at_T(days: int, n: int) -> bool:
    T = DC.yearFraction(TODAY, TODAY + days)
    g = ql.TimeGrid(T, n)
    return bool(g[len(g) - 1] >= T)


CASES = [
    (36.0, 40.0, 365, 0.06, 0.0, 0.2, False),
    (100.0, 100.0, 365, 0.05, 0.03, 0.25, True),
    (100.0, 110.0, 730, 0.02, 0.01, 0.3, False),
    (100.0, 90.0, 182, -0.01, -0.005, 0.18, False),
    (100.0, 120.0, 1095, 0.04, 0.06, 0.35, True),
    (100.0, 100.0, 730, -0.10, -0.05, 0.20, True),
]


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("n", [101, 501, 1001])
def test_european_matches_quantlib_lr(case: tuple[Any, ...], n: int) -> None:
    S, K, days, r, q, v, call = case
    T = DC.yearFraction(TODAY, TODAY + days)
    res = LREngine(LRConfig(steps=n, greeks=True)).price(
        VanillaContract.of("call" if call else "put", "european", K, T),
        MarketState(S, r, _ql_q(S, days, r, q, v), v),
    )
    o = _opt(S, K, days, r, q, v, call, False, "lr", n)
    assert res.greeks is not None
    assert res.value == pytest.approx(o.NPV(), abs=2e-11)
    assert res.greeks.delta == pytest.approx(o.delta(), abs=1e-12)
    assert res.greeks.gamma == pytest.approx(o.gamma(), abs=1e-12)


@pytest.mark.parametrize("case", CASES)
def test_european_quantlib_gap_is_its_drift_input(case: tuple[Any, ...]) -> None:
    """With the exact drift the gap is constant in n (an input difference, not a tree one) and
    bounded by |dV/d drift| * |drift error| <~ 2 S T * 1.2e-12."""
    S, K, days, r, q, v, call = case
    T = DC.yearFraction(TODAY, TODAY + days)
    gaps = []
    for n in (11, 1001):
        ours = (
            LREngine(LRConfig(steps=n))
            .price(
                VanillaContract.of("call" if call else "put", "european", K, T),
                MarketState(S, r, q, v),
            )
            .value
        )
        gaps.append(ours - _opt(S, K, days, r, q, v, call, False, "lr", n).NPV())
    assert abs(gaps[0] - gaps[1]) < 3e-11
    assert abs(gaps[0]) < 2 * S * T * 1.2e-12 + 2e-11


@pytest.mark.parametrize("case", CASES)
def test_american_matches_quantlib_lr_on_exact_grids(case: tuple[Any, ...]) -> None:
    S, K, days, r, q, v, call = case
    T = DC.yearFraction(TODAY, TODAY + days)
    ns = [n for n in (101, 201, 301, 501, 701, 1001, 1501) if _grid_ends_at_T(days, n)]
    assert len(ns) >= 3, "too few step counts with an exact QuantLib grid end"
    for n in ns[:3]:
        res = LREngine(LRConfig(steps=n, european_twin=False)).price(
            VanillaContract.of("call" if call else "put", "american", K, T),
            MarketState(S, r, _ql_q(S, days, r, q, v), v),
        )
        assert res.value == pytest.approx(_opt(S, K, days, r, q, v, call, True, "lr", n).NPV(),
                                          abs=2e-11)  # fmt: skip


def _crr_without_terminal_payoff(S: float, K: float, T: float, r: float, q: float, v: float,
                                 n: int) -> float:  # fmt: skip
    """Independent numpy log-drift CRR put lattice whose terminal payoff is omitted (values 0
    at t = T, exercise from t_{n-1} down): QuantLib 1.40's behaviour on a short grid."""
    dt = T / n
    dx = v * math.sqrt(dt)
    pu = 0.5 + 0.5 * (r - q - 0.5 * v * v) * dt / dx
    disc = math.exp(-r * dt)
    vals = np.zeros(n + 1)
    for i in range(n - 1, -1, -1):
        vals = disc * (pu * vals[1:] + (1.0 - pu) * vals[:-1])
        spot = S * np.exp(dx * (2.0 * np.arange(i + 1) - i))
        vals = np.maximum(vals, K - spot)
    return float(vals[0])


def test_quantlib_american_terminal_payoff_mechanism() -> None:
    """Source: DiscretizedVanillaOption::postAdjustValuesImpl applies American exercise only if
    ``now <= stoppingTimes_[1]`` (exact float comparison; the European branch uses
    close_enough). stoppingTimes_[1] = (T/n)*n from TimeGrid, while the lattice starts at t = T.
    If (T/n)*n < T the terminal payoff is never applied.

    Checked here: (a) every n in 2..400 with QuantLib American < European has a short grid;
    (b) on short grids QuantLib's American NPV equals a lattice without terminal payoff;
    (c) amopt is unaffected (American = European, no early exercise when r < q < 0 for a put).
    """
    S, K, days, r, q, v = 100.0, 90.0, 182, -0.01, -0.005, 0.18
    T = DC.yearFraction(TODAY, TODAY + days)
    short = [n for n in range(2, 401) if not _grid_ends_at_T(days, n)]
    anomalous = [
        n for n in range(2, 401)
        if _opt(S, K, days, r, q, v, False, True, "crr", n).NPV()
        < _opt(S, K, days, r, q, v, False, False, "crr", n).NPV() - 1e-12
    ]  # fmt: skip
    assert anomalous
    assert set(anomalous) <= set(short)
    for n in [*short[:10], 500]:
        if n == 500:
            assert not _grid_ends_at_T(days, 500)  # the Phase 1C observation used n = 500
        qlv = _opt(S, K, days, r, q, v, False, True, "crr", n).NPV()
        assert qlv == pytest.approx(_crr_without_terminal_payoff(S, K, T, r, q, v, n), abs=1e-10)
    eng = CRREngine(CRRConfig(steps=500, probability=Probability.LOG_DRIFT))
    am = eng.price(VanillaContract.of("put", "american", K, T), MarketState(S, r, q, v)).value
    eu = eng.price(VanillaContract.of("put", "european", K, T), MarketState(S, r, q, v)).value
    assert am == pytest.approx(eu, abs=1e-14)
    assert eu == pytest.approx(_opt(S, K, days, r, q, v, False, False, "crr", 500).NPV(), abs=1e-9)
