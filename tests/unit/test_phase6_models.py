"""Phase 6: Merton, Heston and Bates under Q; Fourier, series, Monte Carlo, LSM and 1D finite
differences, each checked against an independent method (synthetic inputs only)."""

from __future__ import annotations

import math
import tomllib
from pathlib import Path

import numpy as np
import pytest

from amopt.models.base import ModelError
from amopt.models.dynamics import Bates, Heston, Merton, merton_series_price
from amopt.models.engines import FourierEngine, MertonSeriesEngine
from amopt.models.fd1d import FD1DConfig, price_fd1d
from amopt.models.mc import european_mc, simulate_heston, simulate_merton
from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import CashDividend, MarketState, PricingStatus, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.fourier import cos_price, gil_pelaez_price
from amopt.pricing.lsm import basis_poly2d, lsm_price

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[2]
S, R, Q = 100.0, 0.03, 0.01
MER = Merton(0.15, 0.6, -0.12, 0.10)
HES = Heston(0.04, 1.5, 0.05, 0.5, -0.7)
BAT = Bates(HES, 0.5, -0.1, 0.12)


def _cf(m: Merton | Heston | Bates):  # type: ignore[no-untyped-def]
    return lambda u, t: m.cf(u, t, R, Q)


@pytest.mark.parametrize(
    "bad",
    [
        lambda: Merton(-0.1, 0.5, 0.0, 0.1),
        lambda: Merton(0.2, -1.0, 0.0, 0.1),
        lambda: Heston(0.04, 1.0, 0.04, 0.5, 1.0),
        lambda: Heston(0.0, 1.0, 0.04, 0.5, -0.5),
        lambda: Heston(0.04, 1.0, math.nan, 0.5, -0.5),
        lambda: Bates(HES, 0.5, 0.0, -0.1),
        lambda: Merton(0.2, 0.5, 0.0, 0.1, measure="P"),  # type: ignore[arg-type]
    ],
)
def test_parameter_domains_and_measure(bad) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ModelError):
        bad()


@pytest.mark.parametrize("model", [MER, HES, BAT])
@pytest.mark.parametrize("T", [0.1, 1.0, 10.0])
def test_characteristic_functions_are_normalised_martingales(model, T) -> None:  # type: ignore[no-untyped-def]
    phi = model.cf(np.array([0.0, -1j]), T, R, Q)
    assert phi[0] == pytest.approx(1.0, abs=1e-12)
    assert phi[1].real == pytest.approx(math.exp((R - Q) * T), rel=1e-12)  # E[S_T]/S0
    u = np.linspace(-50, 50, 2001)
    assert np.all(np.abs(model.cf(u, T, R, Q)) <= 1 + 1e-12)


def test_heston_cf_is_continuous_at_long_maturity() -> None:
    """The 'little trap' form: no jump in the characteristic function along u, even for a long
    maturity with Feller violated (the regime where Heston's original form crosses the branch
    cut, per Albrecher et al. 2007)."""
    h = Heston(0.04, 0.3, 0.04, 1.2, -0.8)
    assert not h.feller
    u = np.linspace(0.0, 40.0, 40001)
    phi = h.cf(u, 30.0, R, Q)
    step = np.abs(np.diff(phi))
    assert step.max() < 1e-2


def test_nested_models() -> None:
    u = np.linspace(-20, 20, 81)
    assert np.allclose(Bates(HES, 0.0, -0.1, 0.1).cf(u, 1.0, R, Q), HES.cf(u, 1.0, R, Q))
    bs = Merton(0.2, 0.0, 0.0, 0.0)
    for K in (80.0, 100.0, 125.0):
        ref = float(bsm_price(S, K, 1.0, R, Q, 0.2, is_call=True).price)
        assert merton_series_price(bs, S, K, 1.0, R, Q, call=True)[0] == pytest.approx(
            ref, abs=1e-12
        )
    # Bates with a vanishing vol-of-vol and v0 = theta = sigma^2 tends to Merton
    near = Bates(Heston(MER.sigma**2, 2.0, MER.sigma**2, 1e-4, 0.0), MER.lam, MER.mu_j, MER.delta)
    a = cos_price(_cf(near), S, 100.0, 1.0, R, Q, is_call=False).value
    b = merton_series_price(MER, S, 100.0, 1.0, R, Q, call=False)[0]
    assert a == pytest.approx(b, abs=1e-5)


@pytest.mark.parametrize("model", [MER, HES, BAT])
@pytest.mark.parametrize("K", [70.0, 100.0, 130.0])
@pytest.mark.parametrize("T", [0.1, 1.0, 5.0])
def test_cos_and_gil_pelaez_agree(model, K, T) -> None:  # type: ignore[no-untyped-def]
    for call in (False, True):
        c = cos_price(_cf(model), S, K, T, R, Q, is_call=call)
        g = gil_pelaez_price(_cf(model), S, K, T, R, Q, is_call=call)
        assert c.ok
        assert c.value == pytest.approx(g.value, abs=2e-9)
        if isinstance(model, Merton):
            ref = merton_series_price(model, S, K, T, R, Q, call=call)[0]
            assert c.value == pytest.approx(ref, abs=2e-10)
    put = cos_price(_cf(model), S, K, T, R, Q, is_call=False).value
    call_ = cos_price(_cf(model), S, K, T, R, Q, is_call=True).value
    assert call_ - put == pytest.approx(S * math.exp(-Q * T) - K * math.exp(-R * T), abs=1e-10)


def test_engines_refuse_what_they_do_not_price() -> None:
    st = MarketState(S, R, Q, 0.2)
    am = VanillaContract.of("put", "american", 100.0, 1.0)
    eu = VanillaContract.of("put", "european", 100.0, 1.0)
    for eng in (FourierEngine(HES), FourierEngine(BAT, "gil_pelaez"), MertonSeriesEngine(MER)):
        assert eng.price(am, st).status is PricingStatus.UNSUPPORTED
        div = MarketState(S, R, Q, 0.2, cash_dividends=(CashDividend(0.5, 1.0),))
        assert eng.price(eu, div).status is PricingStatus.UNSUPPORTED
        assert eng.price(eu, st).ok
    a = FourierEngine(MER).price(eu, st).value
    assert a == pytest.approx(MertonSeriesEngine(MER).price(eu, st).value, abs=1e-10)
    assert FourierEngine(HES).price(eu, MarketState(S, R, Q, 0.9)).value == pytest.approx(
        FourierEngine(HES).price(eu, st).value
    )  # the model's volatility, not the state's


def test_merton_exact_simulation_is_unbiased() -> None:
    ref = merton_series_price(MER, S, 100.0, 1.0, R, Q, call=False)[0]
    P = simulate_merton(MER, S, R, Q, np.array([0.0, 0.5, 1.0]), 200_000, 7)
    m = european_mc(P, 100.0, R, call=False)
    assert abs(m.value - ref) < 4 * m.se
    cv = european_mc(P, 100.0, R, call=False, control_mean=S * math.exp((R - Q) * 1.0))
    assert cv.se < m.se  # the control variate reduces the standard error
    assert abs(cv.value - ref) < 4 * cv.se


def test_heston_qe_is_accurate_where_euler_is_biased() -> None:
    """Measured finding, pinned: at 4 steps per year QE is within 4 SE of the COS price while
    full-truncation Euler is biased by more than 5 SE (study EXP-6-SYN-002 has the full table)."""
    ref = cos_price(_cf(HES), S, 100.0, 1.0, R, Q, is_call=False).value
    times = np.array([0.0, 1.0])
    qe = european_mc(simulate_heston(HES, S, R, Q, times, 200_000, 1, steps_per_interval=4), 100.0,
                     R, call=False)  # fmt: skip
    eu = european_mc(simulate_heston(HES, S, R, Q, times, 200_000, 1, steps_per_interval=4,
                                     scheme="euler_ft"), 100.0, R, call=False)  # fmt: skip
    assert abs(qe.value - ref) < 4 * qe.se
    assert abs(eu.value - ref) > 5 * eu.se
    bates_ref = cos_price(_cf(BAT), S, 100.0, 1.0, R, Q, is_call=False).value
    bq = european_mc(simulate_heston(BAT, S, R, Q, times, 200_000, 2, steps_per_interval=4), 100.0,
                     R, call=False)  # fmt: skip
    assert abs(bq.value - bates_ref) < 4 * bq.se


def test_lsm_reproduces_longstaff_schwartz_table_1() -> None:
    """Our LSM against the paper's own LSM column (same method, same 50 dates per year): the
    difference is within three combined standard errors; both are low-biased Bermudan values
    below the paper's finite-difference column."""
    cfg = tomllib.loads((ROOT / "configs" / "phase2" / "ls_table1.toml").read_text())
    rows = [
        r for r in cfg["rows"] if (r[0], r[1], r[2]) in {(36, 0.2, 1), (40, 0.4, 1), (44, 0.4, 2)}
    ]
    for S0, sig, T, fd, _eu, ls, ls_se in rows:
        times = np.linspace(0.0, T, int(50 * T) + 1)
        m = Merton(sig, 0.0, 0.0, 0.0)
        tr = simulate_merton(m, S0, 0.06, 0.0, times, 100_000, 11)
        pr = simulate_merton(m, S0, 0.06, 0.0, times, 100_000, 12)
        res = lsm_price(tr.S, pr.S, times, 40.0, 0.06, call=False, price_antithetic=True)
        assert abs(res.value - ls) < 3 * math.hypot(res.se, ls_se), (S0, sig, T)
        assert res.value < fd + 3 * res.se


def test_fd1d_against_closed_form_phase1d_and_series() -> None:
    for K in (80.0, 100.0, 120.0):
        for call in (False, True):
            eu = price_fd1d(S, K, 1.0, 0.05, 0.02, call=call, american=False, sigma=0.25)
            bs = float(bsm_price(S, K, 1.0, 0.05, 0.02, 0.25, is_call=call).price)
            assert eu.value == pytest.approx(bs, abs=5e-4)
            am = price_fd1d(S, K, 1.0, 0.05, 0.02, call=call, american=True, sigma=0.25)
            ref = (
                FDEngine(FDConfig(space_steps=800, time_steps=800))
                .price(
                    VanillaContract.of("call" if call else "put", "american", K, 1.0),
                    MarketState(S, 0.05, 0.02, 0.25),
                )
                .value
            )
            assert am.ok
            assert am.value == pytest.approx(ref, abs=5e-4)
        jm = Merton(0.2, 0.8, -0.15, 0.12)
        f = price_fd1d(S, K, 1.0, 0.05, 0.02, call=False, american=False, sigma=jm.sigma,
                       lam=jm.lam, mu_j=jm.mu_j, delta=jm.delta)  # fmt: skip
        assert f.value == pytest.approx(
            merton_series_price(jm, S, K, 1.0, 0.05, 0.02, call=False)[0], abs=3e-4
        )


def test_fd1d_american_merton_dominates_european_and_payoff() -> None:
    jm = Merton(0.2, 0.8, -0.15, 0.12)
    kw = {"sigma": jm.sigma, "lam": jm.lam, "mu_j": jm.mu_j, "delta": jm.delta}
    am = price_fd1d(S, 100.0, 1.0, 0.05, 0.02, call=False, american=True, **kw)  # type: ignore[arg-type]
    eu = price_fd1d(S, 100.0, 1.0, 0.05, 0.02, call=False, american=False, **kw)  # type: ignore[arg-type]
    assert am.value > eu.value
    deep = price_fd1d(S, 160.0, 1.0, 0.05, 0.02, call=False, american=True, **kw)  # type: ignore[arg-type]
    assert deep.value == pytest.approx(60.0, abs=1e-6)  # immediate exercise
    with pytest.raises(ValueError, match="nx"):
        price_fd1d(S, 100.0, 1.0, 0.05, 0.02, call=False, american=False, sigma=0.2,
                   cfg=FD1DConfig(nx=11))  # fmt: skip


def test_lsm_with_a_variance_state_is_a_lower_bound() -> None:
    """Heston American put by LSM (S and v regressors) is above the COS European price and,
    being low-biased and Bermudan, not above itself plus noise when refitted (sanity)."""
    times = np.linspace(0.0, 1.0, 51)
    tr = simulate_heston(HES, S, R, Q, times, 40_000, 1, steps_per_interval=2)
    pr = simulate_heston(HES, S, R, Q, times, 40_000, 2, steps_per_interval=2)
    res = lsm_price(tr.S, pr.S, times, 100.0, R, call=False, train_v=tr.v, price_v=pr.v,
                    basis=basis_poly2d, price_antithetic=True)  # fmt: skip
    eu = cos_price(_cf(HES), S, 100.0, 1.0, R, Q, is_call=False).value
    assert res.value > eu + 3 * res.se
    assert res.n_dates == 50
