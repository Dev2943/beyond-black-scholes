"""Phase 7 forecasting components: P/Q separation, surface rules, American repricing tables,
time-series estimators (recovery on simulated data), point-in-time access and dividends."""

from __future__ import annotations

import math

import numpy as np
import pytest

from amopt.forecasting.american_table import build_table
from amopt.forecasting.engine import DividendInfo, History, LookaheadError, dividend_schedule
from amopt.forecasting.measures import MeasureError, require_p
from amopt.forecasting.methods import METHODS, make_methods
from amopt.forecasting.surface import Surface, fit_surface
from amopt.forecasting.timeseries import fit_garch, fit_har, fit_pca, fit_var
from amopt.models.dynamics import Heston
from amopt.models.fd1d import FD1DConfig, price_fd1d


def test_q_models_cannot_be_used_as_forecasts() -> None:
    with pytest.raises(MeasureError, match="measure 'Q'"):
        require_p(Heston(0.04, 1.5, 0.04, 0.5, -0.7))
    with pytest.raises(MeasureError):
        require_p(object())
    for m in make_methods(METHODS).values():
        require_p(m)  # every forecasting method declares P


def _surface() -> Surface:
    tau = np.repeat([0.05, 0.1, 0.25], 7)
    m = np.tile(np.linspace(-1.5, 1.5, 7), 3)
    iv = 0.2 - 0.03 * m + 0.01 * m * m + 0.03 * np.repeat([0.0, 0.4, 1.0], 7)
    s = fit_surface(100.0, tau, m, iv)
    assert s is not None
    return s


def test_surface_fit_and_total_variance_interpolation() -> None:
    s = _surface()
    assert s.coef[0] == pytest.approx((0.2, -0.03, 0.01), abs=1e-10)
    t = 0.175  # between the 0.1 and 0.25 slices: linear in total variance at fixed m
    w1, w2 = (s.vol(0.5, 0.1) ** 2) * 0.1, (s.vol(0.5, 0.25) ** 2) * 0.25
    want = math.sqrt((w1 + (w2 - w1) * (t - 0.1) / 0.15) / t)
    assert float(s.vol(0.5, t)) == pytest.approx(float(want), rel=1e-12)
    assert fit_surface(100.0, [0.1] * 7, np.linspace(-1, 1, 7), [0.2] * 7) is None  # one slice


def test_surface_rules_coincide_when_nothing_moves() -> None:
    s = _surface()
    K, T = np.array([[90.0], [100.0], [110.0]]), np.array([[0.1], [0.1], [0.1]])
    strike = s.at_strike(K, T, 100.0)
    moneyness = s.at_strike(K, T, np.array([[100.0]]))
    delta, nc = s.sticky_delta(K, T, np.array([[100.0]]))
    assert nc == 0
    np.testing.assert_allclose(moneyness, strike, rtol=1e-12)
    np.testing.assert_allclose(delta, strike, rtol=1e-6)
    # a spot move separates them: sticky-moneyness moves with the spot, sticky-strike does not
    up = np.array([[105.0]])
    assert not np.allclose(s.at_strike(K, T, up), strike)
    flat = fit_surface(
        100.0, np.repeat([0.05, 0.1], 5), np.tile(np.linspace(-1, 1, 5), 2), [0.25] * 10
    )
    assert flat is not None
    v, _ = flat.sticky_delta(K, T, up)
    np.testing.assert_allclose(v, 0.25, rtol=1e-9)


def test_american_tables_match_direct_fd_and_invert() -> None:
    """Measured at the production settings (8 nodes, nx 121, nt 40): max |error| 0.0105 on
    strikes near 40 against nx 1201 / nt 400; the bound below is 2x the measurement."""
    rng = np.random.default_rng(1)
    errs = []
    for K, T, call, div in (
        (40.0, 30 / 252, True, ((10 / 252, 0.4),)),
        (38.0, 40 / 252, False, ((30 / 252, 0.4),)),
    ):
        tb = build_table(K, T, 0.04, 0.0, call=call, dividends=div)
        for _ in range(8):
            S = K * math.exp(rng.normal(0, 0.06))
            sig = math.exp(rng.uniform(math.log(0.1), math.log(0.6)))
            v, _ = tb.value(S, sig)
            ref = price_fd1d(
                S,
                K,
                T,
                0.04,
                0.0,
                call=call,
                american=True,
                sigma=sig,
                dividends=div,
                cfg=FD1DConfig(nx=1201, nt=400),
            ).value
            errs.append(abs(float(v) - ref))
        p = float(tb.value(K, 0.23)[0])
        assert tb.implied_vol(p, K) == pytest.approx(0.23, abs=1e-6)
    assert max(errs) < 0.021


def test_garch_recovers_its_parameters() -> None:
    rng = np.random.default_rng(3)
    om, a, b, n = 2e-6, 0.08, 0.9, 4000
    r = np.empty(n)
    v = om / (1 - a - b)
    for t in range(n):
        r[t] = math.sqrt(v) * rng.standard_normal()
        v = om + a * r[t] ** 2 + b * v
    g = fit_garch(r)
    assert g.alpha == pytest.approx(a, abs=0.03)
    assert g.beta == pytest.approx(b, abs=0.04)
    assert g.persistence < 1


def test_har_needs_intraday_rv_and_recovers_coefficients() -> None:
    rng = np.random.default_rng(4)
    n = 3000
    lrv = np.full(n, -9.0)
    for t in range(22, n):
        week, month = lrv[t - 5 : t].mean(), lrv[t - 22 : t].mean()
        lrv[t] = -1.0 + 0.4 * lrv[t - 1] + 0.3 * week + 0.2 * month + 0.3 * rng.standard_normal()
    with pytest.raises(ValueError, match="intraday"):
        fit_har(np.exp(lrv), 1, "daily_squared_returns")
    hm = fit_har(np.exp(lrv[30:]), 1, "intraday")
    assert hm.coef[1] + hm.coef[2] + hm.coef[3] == pytest.approx(0.9, abs=0.05)


def test_var_selects_the_lag_and_flags_instability() -> None:
    rng = np.random.default_rng(5)
    A = np.array([[0.5, 0.1], [0.0, 0.8]])
    Y = np.zeros((3000, 2))
    for t in range(1, 3000):
        Y[t] = A @ Y[t - 1] + rng.standard_normal(2)
    v = fit_var(Y)
    assert v.p == 1
    np.testing.assert_allclose(v.A[0], A, atol=0.05)
    assert v.stable
    Z = np.zeros((400, 2))
    for t in range(1, 400):  # explosive: the fit must say it is not stable
        Z[t] = 1.02 * Z[t - 1] + rng.standard_normal(2)
    bad = fit_var(Z)
    assert bad.max_eig > 1.0
    assert not bad.stable


def test_pca_recovers_a_two_factor_structure() -> None:
    rng = np.random.default_rng(6)
    L = np.column_stack([np.ones(10), np.linspace(-1, 1, 10)])
    X = rng.standard_normal((2000, 2)) @ (L * np.array([1.0, 0.5])).T + 0.01 * rng.standard_normal(
        (2000, 10)
    )
    p = fit_pca(X, k=3)
    assert p.explained[:2].sum() > 0.99


class _Tiny:
    n_days, dt, rate = 10, 1 / 252, 0.03
    underlyings = ("ETF",)
    contracts: tuple[()] = ()

    def yield_of(self, u: str) -> float:
        return 0.0

    def spot(self, u: str) -> np.ndarray:
        return np.linspace(40, 41, 10)

    def quotes(self, day: int):  # type: ignore[no-untyped-def]
        raise AssertionError

    def dividends(self, u: str) -> list[DividendInfo]:
        return [DividendInfo("ETF", 6, 0.11, 3), DividendInfo("ETF", 2, 0.10, 0)]

    def scheduled_ex_dates(self, u: str, as_of: int) -> list[int] | None:
        return [2, 6, 9]  # a published schedule, known from day 0

    def realized_ex_dates(self, u: str) -> list[int]:
        return [2, 6, 9]

    def realized_variance(self, u: str) -> None:
        return None


def test_history_refuses_lookahead_and_dividends_are_point_in_time() -> None:
    h = History(_Tiny(), 4)
    assert h.spot("ETF").size == 5
    with pytest.raises(LookaheadError):
        h.dividends_known("ETF", 5)
    # on day 2 the ex-6 amount is not declared yet: the last declared amount is assumed
    s2 = dividend_schedule(h, "ETF", 2, 2, 10)
    assert [a for _, a in s2] == [0.10, 0.10]
    s4 = dividend_schedule(h, "ETF", 4, 4, 10)
    assert [a for _, a in s4] == [0.11, 0.11]
