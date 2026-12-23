"""Regression tests for the Phase 6 audit findings (PR #8 review of 5b26894).

Each test reproduces a defect confirmed on 5b26894 (see docs/phase6/audit-resolution.md for
the measured reproduction) and passes only once it is fixed. They assert behaviour, so they
were run against the unfixed code first.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest
from scipy.special import ndtr

import amopt.models.calibrate as cal
from amopt.models.calibrate import calibrate, make_quotes, synthetic_quotes
from amopt.models.dynamics import Heston, Merton, merton_series_price
from amopt.models.fd1d import FD1DConfig, price_fd1d
from amopt.pricing import fourier
from amopt.pricing.fourier import FourierResult, cos_price, gil_pelaez_price
from amopt.pricing.iv import IVResult, IVStatus, implied_vol
from amopt.pricing.lsm import lsm_price

S0, R, Q = 100.0, 0.03, 0.0


def bs(S: float, K: float, T: float, r: float, q: float, s: float, call: bool) -> float:
    d1 = (math.log(S / K) + (r - q + 0.5 * s * s) * T) / (s * math.sqrt(T))
    d2 = d1 - s * math.sqrt(T)
    c = S * math.exp(-q * T) * float(ndtr(d1)) - K * math.exp(-r * T) * float(ndtr(d2))
    return c if call else c - S * math.exp(-q * T) + K * math.exp(-r * T)


def cf_bs(s: float, r: float, q: float, compensated: bool = True):  # type: ignore[no-untyped-def]
    drift = r - q - (0.5 * s * s if compensated else 0.0)

    def cf(u: np.ndarray, T: float) -> np.ndarray:
        return np.asarray(np.exp(1j * u * drift * T - 0.5 * s * s * T * u * u))

    return cf


# ---------------------------------------------------------------- finding 2: Fourier safeguards


@pytest.mark.parametrize("bad", [{"S": math.inf}, {"r": math.nan}, {"q": math.inf},
                                 {"T": math.nan}, {"K": -1.0}])  # fmt: skip
def test_fourier_pricers_reject_non_finite_inputs(bad: dict[str, float]) -> None:
    args = {"S": 100.0, "K": 100.0, "T": 1.0, "r": 0.03, "q": 0.0} | bad
    for pricer in (cos_price, gil_pelaez_price):
        with pytest.raises(ValueError, match=r"non-finite|need"):
            pricer(cf_bs(0.2, 0.03, 0.0), args["S"], args["K"], args["T"], args["r"],
                   args["q"], is_call=False)  # fmt: skip


def test_a_non_martingale_characteristic_function_is_not_ok() -> None:
    # 5b26894: COS returned ok=True and 2.6534 for a call whose correct price is 7.7333
    for pricer in (cos_price, gil_pelaez_price):
        res = pricer(cf_bs(0.4, R, Q, compensated=False), S0, 130.0, 1.0, R, Q, is_call=True)
        assert not res.ok
        assert "martingale" in res.detail


def test_gil_pelaez_does_not_accept_a_truncated_integral() -> None:
    # 5b26894: ok=True and -0.000562 for a put whose price is 0.017028 (|phi(400)| ~ 0.98)
    s, T = 0.01, 1 / 365
    res = gil_pelaez_price(cf_bs(s, R, Q), S0, 100.0, T, R, Q, is_call=False)
    true = bs(S0, 100.0, T, R, Q, s, False)
    if res.ok:
        assert abs(res.value - true) <= 1e-7
    else:
        assert "tail" in res.detail or "quadrature" in res.detail


def test_prices_outside_no_arbitrage_bounds_are_flagged_not_clipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fourier, "_cos_put", lambda *a, **k: -0.25)
    res = cos_price(cf_bs(0.2, R, Q), S0, 100.0, 1.0, R, Q, is_call=False)
    assert not res.ok
    assert res.value == -0.25  # reported as computed, never clipped
    assert "bound" in res.detail


def test_fourier_prices_on_a_valid_model_stay_ok_and_inside_bounds() -> None:
    h = Heston(0.04, 1.5, 0.04, 0.5, -0.7)
    for K in (60.0, 100.0, 160.0):
        for T in (0.05, 1.0, 5.0):
            for call in (False, True):
                c = cos_price(lambda u, t: h.cf(u, t, R, Q), S0, K, T, R, Q, is_call=call)
                g = gil_pelaez_price(lambda u, t: h.cf(u, t, R, Q), S0, K, T, R, Q, is_call=call)
                assert c.ok, (K, T, call, c.detail)
                assert g.ok, (K, T, call, g.detail)
                assert abs(c.value - g.value) <= 1e-8


# -------------------------------------------------------------- finding 1: calibration failures


def _heston_quotes() -> tuple[list[cal.Quote], Heston]:
    h = Heston(0.04, 1.5, 0.05, 0.6, -0.6)
    pts = synthetic_quotes(
        lambda K, T, c: cos_price(lambda u, t: h.cf(u, t, R, Q), S0, K, T, R, Q, is_call=c).value,
        S0, R, Q, (0.25, 1.0), np.linspace(-0.3, 0.2, 7), 0.0, 0,
    )  # fmt: skip
    return make_quotes(pts, S0, R, Q), h


START = [[0.04, 1.5, 0.05, 0.6, -0.6]]


def test_a_failed_cos_price_cannot_produce_a_successful_calibration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    quotes, _ = _heston_quotes()
    real = fourier.cos_price
    bad_K = quotes[3].K

    def flaky(*a: object, **k: object) -> FourierResult:
        res = real(*a, **k)  # type: ignore[arg-type]
        if a[2] == bad_K:  # one quote's price "fails" (finite value, ok False)
            return FourierResult(res.value, 1.0, False, "cos", "forced failure")
        return res

    monkeypatch.setattr(cal, "cos_price", flaky)
    fit = calibrate("heston", quotes, S0, R, Q, starts=START, max_nfev=20)
    assert not fit.success  # 5b26894: success=True, iv_rmse ~ 0


def test_failed_iv_inversions_cannot_vanish_from_the_rmse(monkeypatch: pytest.MonkeyPatch) -> None:
    quotes, _ = _heston_quotes()
    real = implied_vol
    bad_K = quotes[2].K

    def flaky(price: float, S: float, K: float, *a: object, **k: object) -> IVResult:
        res = real(price, S, K, *a, **k)  # type: ignore[arg-type]
        if bad_K == K:
            return dataclasses.replace(res, iv=math.nan, status=IVStatus.NON_CONVERGENCE)
        return res

    monkeypatch.setattr(cal, "implied_vol", flaky)
    fit = calibrate("heston", quotes, S0, R, Q, starts=START, max_nfev=20)
    # 5b26894: nanmean dropped the failure and reported success with a finite RMSE
    assert not fit.success
    assert not math.isfinite(fit.iv_rmse)


def test_synthetic_quotes_do_not_silently_drop_failed_inversions() -> None:
    def broken(K: float, T: float, call: bool) -> float:  # below intrinsic deep ITM
        return 0.0 if K > 120 else bs(S0, K, T, R, Q, 0.2, call)

    with pytest.raises(ValueError, match="implied volatility"):
        synthetic_quotes(broken, S0, R, Q, (1.0,), np.linspace(-0.3, 0.4, 8), 0.0, 0)


# ----------------------------------------------------------- finding 3: finite-difference safety


def test_fd1d_does_not_return_a_negative_price_from_a_non_m_matrix() -> None:
    # 5b26894: ok=True and -0.0551 for a European put worth ~0 (Peclet condition broken)
    res = price_fd1d(100, 100, 1, 0.2, 0, call=False, american=False, sigma=0.01,
                     cfg=FD1DConfig(nx=51, nt=50))  # fmt: skip
    if res.ok:
        assert res.value >= -1e-10
        assert abs(res.value - bs(100, 100, 1, 0.2, 0, 0.01, False)) <= 1e-3


def test_fd1d_central_scheme_refuses_a_non_m_matrix() -> None:
    res = price_fd1d(100, 100, 1, 0.2, 0, call=False, american=False, sigma=0.01,
                     cfg=FD1DConfig(nx=51, nt=50, convection="central"))  # fmt: skip
    assert not res.ok
    assert "M-matrix" in res.reason


def test_fd1d_jump_iterations_converge_or_fail() -> None:
    # 5b26894: 3 fixed sweeps; at nt = 8, lam = 5, T = 5 the put was 31.896 against 33.685
    m = Merton(0.2, 5.0, -0.1, 0.2)
    ref = merton_series_price(m, S0, 100.0, 5.0, R, Q, call=False)[0]
    res = price_fd1d(S0, 100, 5, R, Q, call=False, american=False, sigma=0.2, lam=5.0,
                     mu_j=-0.1, delta=0.2, cfg=FD1DConfig(nt=8))  # fmt: skip
    assert res.ok
    assert abs(res.value - ref) < 0.05  # time error of a converged nt = 8 solve
    capped = price_fd1d(S0, 100, 5, R, Q, call=False, american=False, sigma=0.2, lam=5.0,
                        mu_j=-0.1, delta=0.2,
                        cfg=FD1DConfig(nt=8, jump_max_iterations=3))  # fmt: skip
    assert not capped.ok
    assert "jump" in capped.reason


def test_fd1d_american_solution_passes_the_lcp_acceptance_test_unclipped() -> None:
    res = price_fd1d(S0, 100, 1, 0.06, 0, call=False, american=True, sigma=0.3, lam=0.5,
                     mu_j=-0.1, delta=0.15)  # fmt: skip
    assert res.ok
    d = {k: v for k, v in res.diagnostics.items() if isinstance(v, float)}
    assert d["lcp_primal_violation_max"] <= 1.0
    assert d["lcp_dual_violation_max"] <= 1.0
    assert d["lcp_complementarity_max"] <= 1.0
    assert res.diagnostics["m_matrix"] is True
    assert d["jump_contraction_bound"] < 1.0


# ---------------------------------------------------------------- finding 4: LSM selection bias


def test_lsm_exercise_now_is_decided_on_training_paths_only() -> None:
    times = np.array([0.0, 0.5, 1.0])
    n = 400
    # training paths: the stock crashes, so continuing is worth far more than exercising now
    train = np.column_stack([np.full(n, 90.0), np.full(n, 70.0), np.full(n, 50.0)])
    # pricing paths: the stock stays at 90, so the realised cash flow is below the payoff now
    price = np.column_stack([np.full(n, 90.0), np.full(n, 90.0), np.full(n, 90.0)])
    res = lsm_price(train, price, times, 100.0, 0.05, call=False)
    # the policy (continue) comes from training; the pricing set only values it
    assert res.value == pytest.approx(10.0 * math.exp(-0.05), rel=1e-12)
    # 5b26894 returned max(estimate, 10) = 10: the pricing sample chose the decision
