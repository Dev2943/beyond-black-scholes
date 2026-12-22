"""Phase 6: local volatility from SSVI (checked against the price form of Dupire, the 1D FD
and Monte Carlo) and model calibration (recovery, refusal of counterfactual or too few
quotes). Synthetic inputs only."""

from __future__ import annotations

import math

import numpy as np
import pytest

from amopt.calibration.objectives import CalPoint
from amopt.models.calibrate import calibrate, make_quotes, synthetic_quotes
from amopt.models.dynamics import Heston, Merton, merton_series_price
from amopt.models.fd1d import FD1DConfig, price_fd1d
from amopt.models.localvol import LocalVolError, SSVILocalVol
from amopt.models.mc import european_mc, simulate_local_vol
from amopt.pricing.bsm import bsm_price
from amopt.pricing.fourier import cos_price
from amopt.volsurface.ssvi import SSVI

pytestmark = pytest.mark.unit
S0, R, Q = 100.0, 0.03, 0.01
SV = SSVI(-0.6, "power_mod", 1.2, 0.4, 1.0, (0.1, 0.25, 0.5, 1.0), (0.004, 0.01, 0.021, 0.044))
LV = SSVILocalVol(SV, S0, R, Q)


def _black(K: float, T: float, call: bool) -> float:
    F = S0 * math.exp((R - Q) * T)
    w = float(LV.w(math.log(K / F), T)[0])
    return float(bsm_price(S0, K, T, R, Q, math.sqrt(w / T), is_call=call).price)


@pytest.mark.parametrize("K", [85.0, 100.0, 115.0])
@pytest.mark.parametrize("T", [0.35, 0.75])
def test_local_variance_matches_the_price_form(K: float, T: float) -> None:
    """Total-variance Dupire (dw/dT / g) against the price form
    2 (C_T + (r-q) K C_K + q C) / (K^2 C_KK) by finite differences of Black prices; the
    tolerance is the finite-difference error of the price form (measured <= 2.1e-3)."""
    dK, dT = 0.01 * K, 1e-4

    def C(k_: float, t_: float) -> float:
        return _black(k_, t_, True)

    ct = (C(K, T + dT) - C(K, T - dT)) / (2 * dT)
    ck = (C(K + dK, T) - C(K - dK, T)) / (2 * dK)
    ckk = (C(K + dK, T) - 2 * C(K, T) + C(K - dK, T)) / dK**2
    price_form = 2 * (ct + (R - Q) * K * ck + Q * C(K, T)) / (K * K * ckk)
    F = S0 * math.exp((R - Q) * T)
    total_var = float(LV.local_variance_k(math.log(K / F), T)[0])
    assert price_form == pytest.approx(total_var, rel=3e-3)


def test_local_vol_reprices_its_surface_by_fd_and_mc() -> None:
    for K in (85.0, 100.0, 115.0):
        for T in (0.5, 1.0):
            f = price_fd1d(S0, K, T, R, Q, call=False, american=False, sigma=LV.sigma,
                           sigma_ref=0.3, cfg=FD1DConfig(nx=801, nt=400))  # fmt: skip
            assert f.value == pytest.approx(_black(K, T, False), abs=1e-3)
    P = simulate_local_vol(LV.sigma, S0, R, Q, np.array([0.0, 1.0]), 100_000, 5,
                           steps_per_interval=200)  # fmt: skip
    m = european_mc(P, 100.0, R, call=False)
    assert abs(m.value - _black(100.0, 1.0, False)) < 4 * m.se


def test_american_local_vol_dominates_european() -> None:
    eu = price_fd1d(S0, 100.0, 1.0, R, Q, call=False, american=False, sigma=LV.sigma,
                    sigma_ref=0.3)  # fmt: skip
    am = price_fd1d(S0, 100.0, 1.0, R, Q, call=False, american=True, sigma=LV.sigma,
                    sigma_ref=0.3)  # fmt: skip
    assert am.value > eu.value


def test_a_surface_with_calendar_arbitrage_has_no_local_vol() -> None:
    bad = SSVI(-0.6, "power_mod", 1.2, 0.4, 1.0, (0.25, 0.5), (0.02, 0.01))  # theta falls
    with pytest.raises(LocalVolError, match="no local volatility"):
        SSVILocalVol(bad, S0, R, Q).local_variance_k(np.array([0.0]), 0.4)


def test_heston_and_merton_calibration_recover_their_parameters() -> None:
    h = Heston(0.04, 1.5, 0.05, 0.5, -0.7)

    def truth(K: float, T: float, c: bool) -> float:
        return cos_price(lambda u, t: h.cf(u, t, R, Q), S0, K, T, R, Q, is_call=c).value

    pts = synthetic_quotes(
        truth, S0, R, Q, (0.1, 0.25, 0.5, 1.0, 2.0), np.linspace(-0.4, 0.3, 9), 0.0, 1
    )
    f = calibrate("heston", make_quotes(pts, S0, R, Q), S0, R, Q,
                  starts=[(0.03, 1.0, 0.04, 0.4, -0.5)])  # fmt: skip
    assert f.success
    for k, v in {"v0": 0.04, "kappa": 1.5, "theta": 0.05, "xi": 0.5, "rho": -0.7}.items():
        assert f.params[k] == pytest.approx(v, rel=1e-5)
    assert f.iv_rmse < 1e-7
    assert f.message
    m = Merton(0.15, 0.6, -0.12, 0.10)

    def mt(K: float, T: float, c: bool) -> float:
        return merton_series_price(m, S0, K, T, R, Q, call=c)[0]

    mp = synthetic_quotes(mt, S0, R, Q, (0.1, 0.25, 0.5, 1.0), np.linspace(-0.4, 0.3, 9), 0.0, 2)
    fm = calibrate("merton", make_quotes(mp, S0, R, Q), S0, R, Q, starts=[(0.2, 1.0, -0.05, 0.2)])
    for k, v in {"sigma": 0.15, "lam": 0.6, "mu_j": -0.12, "delta": 0.10}.items():
        assert fm.params[k] == pytest.approx(v, rel=1e-4)


def test_calibration_refuses_counterfactual_or_too_few_quotes() -> None:
    p = CalPoint(0.5, 0.0, 0.2, 0.19, 0.21, 100.0, 1.0, True, price_kind="deamericanized")
    with pytest.raises(ValueError, match="European quotes only"):
        make_quotes([p], S0, R, Q)
    few = make_quotes([CalPoint(0.5, 0.0, 0.2, 0.19, 0.21, 100.0, 1.0, True)] * 5, S0, R, Q)
    with pytest.raises(ValueError, match="needs more quotes"):
        calibrate("heston", few, S0, R, Q, starts=[(0.04, 1.0, 0.04, 0.5, -0.5)])
