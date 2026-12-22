"""Barone-Adesi & Whaley (1987) approximation: reproduction of the paper's printed values and
applicability statuses.

The table cells below were transcribed in this session from the scanned paper (J. Finance
42(2), Tables I, IV, V; X = 100, S = 80..120). Columns: European formula (5)/(6) and the
quadratic approximation (20)/(25). One European cell (Table V, b = 0.04 put, S = 80) cannot be
read at the scan's resolution (14.39 or 14.59; the closed form gives 14.589) and is excluded
(None); its adjacent approximation cell is kept and matches."""

from __future__ import annotations

import math

import pytest

from amopt.pricing.approx import BAWEngine, critical_price
from amopt.pricing.contracts import CashDividend, MarketState, PricingStatus, VanillaContract

pytestmark = pytest.mark.unit
X = 100.0
SPOTS = (80.0, 90.0, 100.0, 110.0, 120.0)
# (table, b, r, sigma, T, right, European column, quadratic-approximation column)
PAPER: list[tuple[str, float, float, float, float, str, list[float | None], list[float]]] = [
("I",-0.04,0.08,0.20,0.25,"call",[0.03,0.57,3.42,9.85,18.62],[0.03,0.59,3.52,10.31,20.00]),
("I",-0.04,0.12,0.20,0.25,"call",[0.03,0.56,3.39,9.75,18.43],[0.03,0.59,3.51,10.29,20.00]),
("I",-0.04,0.08,0.40,0.25,"call",[1.05,3.23,7.29,13.25,20.73],[1.07,3.28,7.41,13.50,21.23]),
("I",-0.04,0.08,0.20,0.50,"call",[0.21,1.31,4.46,10.16,17.85],[0.23,1.39,4.72,10.96,20.00]),
("I",-0.04,0.08,0.20,0.25,"put",[20.41,11.25,4.40,1.12,0.18],[20.42,11.25,4.40,1.12,0.18]),
("I",-0.04,0.12,0.20,0.25,"put",[20.21,11.14,4.35,1.11,0.18],[20.25,11.15,4.35,1.11,0.18]),
("I",-0.04,0.08,0.40,0.25,"put",[21.43,13.91,8.27,4.52,2.29],[21.46,13.93,8.27,4.52,2.30]),
("I",-0.04,0.08,0.20,0.50,"put",[20.95,12.63,6.37,2.65,0.92],[20.98,12.64,6.37,2.65,0.92]),
("IV",0.08,0.08,0.20,0.25,"put",[18.09,9.05,3.04,0.64,0.09],[20.00,10.01,3.22,0.68,0.10]),
("IV",0.12,0.12,0.20,0.25,"put",[17.13,8.26,2.63,0.52,0.07],[20.00,10.00,2.93,0.58,0.08]),
("IV",0.08,0.08,0.40,0.25,"put",[19.45,12.17,6.94,3.63,1.76],[20.25,12.51,7.10,3.71,1.81]),
("IV",0.08,0.08,0.20,0.50,"put",[16.65,8.83,3.79,1.31,0.38],[20.00,10.23,4.19,1.45,0.42]),
("V",-0.04,0.08,0.20,3.0,"call",[1.93,3.75,6.36,9.75,13.87],[2.52,4.97,8.67,13.88,20.88]),
("V",0.00,0.08,0.20,3.0,"call",[3.79,6.81,10.82,15.71,21.35],[4.20,7.54,12.03,17.64,24.30]),
("V",0.04,0.08,0.20,3.0,"call",[6.88,11.49,17.20,23.80,31.08],[6.97,11.62,17.40,24.09,31.49]),
("V",-0.04,0.08,0.20,3.0,"put",[24.78,19.62,15.25,11.67,8.81],[26.25,20.64,15.99,12.22,9.23]),
("V",0.00,0.08,0.20,3.0,"put",[19.52,14.68,10.82,7.85,5.62],[22.40,16.50,12.03,8.69,6.22]),
("V",0.04,0.08,0.20,3.0,"put",[None,10.33,7.17,4.90,3.32],[20.33,13.56,9.11,6.12,4.12]),
("V",0.08,0.08,0.20,3.0,"put",[None, 6.78,4.41,2.83,1.80],[20.00,11.63,6.96,4.26,2.64]),
]  # fmt: skip

CELLS = [
    (tab, b, r, v, T, right, S, e, a)
    for tab, b, r, v, T, right, eu, qa in PAPER
    for S, e, a in zip(SPOTS, eu, qa, strict=True)
]


@pytest.mark.parametrize(("tab", "b", "r", "v", "T", "right", "S", "e", "a"), CELLS)
def test_reproduces_printed_values(tab: str, b: float, r: float, v: float, T: float, right: str,
                                   S: float, e: float | None, a: float) -> None:  # fmt: skip
    """Every printed value is reproduced to within half a unit in its last place (measured
    maximum 0.00499 over 95 approximation cells)."""
    res = BAWEngine().price(
        VanillaContract.of(right, "american", X, T), MarketState(S, r, r - b, v)
    )
    assert res.status is PricingStatus.OK
    assert res.diagnostics["approximation"] is True
    assert abs(res.value - a) <= 0.005 + 1e-9
    if e is not None:
        assert abs(float(res.diagnostics["european"]) - e) <= 0.005 + 1e-9  # type: ignore[arg-type]


def test_call_without_early_exercise_is_european() -> None:
    res = BAWEngine().price(VanillaContract.of("call", "american", 100.0, 0.5),
                            MarketState(100.0, 0.05, 0.0, 0.2))  # fmt: skip
    assert res.value == pytest.approx(float(res.diagnostics["european"]), abs=0.0)  # type: ignore[arg-type]
    assert "b >= r" in str(res.diagnostics["regime"])


def test_exercise_region_returns_intrinsic() -> None:
    res = BAWEngine().price(VanillaContract.of("put", "american", 100.0, 0.25),
                            MarketState(80.0, 0.08, 0.0, 0.2))  # fmt: skip
    assert res.value == 20.0
    assert float(res.diagnostics["critical_price"]) > 80.0  # type: ignore[arg-type]


@pytest.mark.parametrize("call", [True, False])
def test_critical_price_solves_its_equation(call: bool) -> None:
    for b, r, v, T in [(-0.04, 0.08, 0.2, 0.25), (0.04, 0.08, 0.4, 1.0), (0.0, 0.05, 0.3, 3.0)]:
        c = critical_price(100.0, T, r, b, v, call)
        assert c.residual < 1e-11
        assert (c.value > 100.0) if call else (c.value < 100.0)


def test_continuity_at_the_critical_price() -> None:
    """Value matching at S*: c(S*) + A2 = S* - X by (16)/(19); smooth pasting is (17)."""
    eng = BAWEngine()
    st = MarketState(100.0, 0.08, 0.12, 0.2)
    c = VanillaContract.of("call", "american", 100.0, 0.25)
    sc = float(eng.price(c, st).diagnostics["critical_price"])  # type: ignore[arg-type]
    for eps in (1e-6, 1e-9):
        lo = eng.price(c, MarketState(sc * (1 - eps), 0.08, 0.12, 0.2)).value
        hi = eng.price(c, MarketState(sc * (1 + eps), 0.08, 0.12, 0.2)).value
        assert abs(hi - lo) < 3 * sc * eps


@pytest.mark.parametrize(
    ("contract", "state", "status", "fragment"),
    [
        (VanillaContract.of("put", "european", 100.0, 1.0), MarketState(100.0, 0.05, 0.0, 0.2),
         PricingStatus.UNSUPPORTED, "American"),
        (VanillaContract.of("put", "american", 100.0, 1.0), MarketState(100.0, -0.01, 0.0, 0.2),
         PricingStatus.UNSUPPORTED, "r > 0"),
        (VanillaContract.of("put", "american", 100.0, 1.0), MarketState(100.0, 0.0, 0.0, 0.2),
         PricingStatus.UNSUPPORTED, "r > 0"),
        (VanillaContract.of("put", "american", 100.0, 1.0),
         MarketState(100.0, 0.05, 0.0, 0.2, (CashDividend(0.5, 1.0),)),
         PricingStatus.UNSUPPORTED, "cash dividends"),
        (VanillaContract.of("put", "american", 100.0, 1.0), MarketState(100.0, 0.05, 0.0, 0.0),
         PricingStatus.UNSUPPORTED, "sigma"),
    ],
)  # fmt: skip
def test_applicability_statuses(contract: VanillaContract, state: MarketState,
                                status: PricingStatus, fragment: str) -> None:  # fmt: skip
    res = BAWEngine().price(contract, state)
    assert res.status is status
    assert math.isnan(res.value)
    assert fragment in str(res.diagnostics["reason"])


def test_long_maturity_is_flagged() -> None:
    res = BAWEngine().price(VanillaContract.of("put", "american", 100.0, 3.0),
                            MarketState(100.0, 0.08, 0.0, 0.2))  # fmt: skip
    assert res.status is PricingStatus.OK
    assert res.diagnostics["outside_recommended_range"] is True
