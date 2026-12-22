"""Phase 5 surfaces: raw SVI, SSVI analytic conditions, arbitrage detection, interpolation.

Independent checks: the SVI-JW conversion is compared with the numbers Gatheral and Jacquier
print for the Vogt smile (Example 5.1 of arXiv:1204.0646, which the paper calls arbitrageable),
and every analytic SSVI guarantee is re-checked numerically on dense theta and k grids."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest

from amopt.volsurface.arbitrage import (
    butterfly_grid,
    calendar_grid,
    crossedness,
    price_space_violations,
)
from amopt.volsurface.interpolate import (
    ExtrapolationError,
    NotIdentifiableError,
    SliceSurface,
    normalized_call,
    normalized_otm,
    total_variance_from_call,
    total_variance_from_otm,
)
from amopt.volsurface.ssvi import M_HESTON, SSVI, guarantee, phi
from amopt.volsurface.svi import RawSVI, butterfly_report, jw_from_raw

pytestmark = pytest.mark.unit

VOGT = RawSVI(-0.0410, 0.1331, 0.3060, 0.3586, 0.4153)  # Gatheral-Jacquier Example 3.1 / 5.1


def test_svi_jw_matches_the_paper_for_the_vogt_smile() -> None:
    jw = jw_from_raw(VOGT, 1.0)
    paper = {"v": 0.01742625, "psi": -0.1752111, "p": 0.6997381, "c": 1.316798,
             "v_tilde": 0.0116249}  # fmt: skip
    for key, val in paper.items():
        assert jw[key] == pytest.approx(val, rel=2e-6), key


def test_the_vogt_smile_is_detected_as_butterfly_arbitrage() -> None:
    rep = butterfly_report(VOGT, -1.5, 1.5, 3001)
    assert rep.admissible
    assert not rep.grid_free
    assert rep.min_g < 0
    assert 0.5 < rep.argmin_k < 1.2
    # the generic finite-difference check agrees with the analytic one
    gen = butterfly_grid(VOGT.w, -1.5, 1.5, 3001)
    assert gen.violations > 0
    assert gen.at == pytest.approx(rep.argmin_k, abs=0.01)


def test_svi_derivatives_and_wings() -> None:
    p = RawSVI(0.01, 0.1, -0.4, 0.05, 0.2)
    k = np.linspace(-1, 1, 11)
    h = 1e-5
    assert np.allclose(p.dw(k), (p.w(k + h) - p.w(k - h)) / (2 * h), atol=1e-8)
    assert np.allclose(p.d2w(k), (p.w(k + h) - 2 * p.w(k) + p.w(k - h)) / h**2, atol=1e-4)
    assert p.wing_slopes == pytest.approx((0.14, 0.06))
    steep = RawSVI(0.0, 1.9, 0.2, 0.0, 0.1)
    rep = butterfly_report(steep)
    assert not rep.right_wing_ok  # b(1 + rho) = 2.28 >= 2: d_+ does not go to -inf
    assert not rep.lee_ok
    assert not RawSVI(-0.1, 0.1, 0.0, 0.0, 0.1).admissible
    with pytest.raises(ValueError, match="rho"):
        RawSVI(0.0, 0.1, 1.0, 0.0, 0.1)


# ------------------------------------------------------------------ SSVI conditions
def _conditions(kind: str, rho: float, theta: np.ndarray, **kw: float) -> dict[str, float]:
    """Numerical Corollary 4.1 (2)-(4) on a theta grid: the worst margins (>= 0 is fine)."""
    f = phi(kind, theta, **kw)
    tp = theta * f
    d_tp = np.gradient(tp, theta)
    upper = np.inf if rho == 0 else (1 + math.sqrt(1 - rho * rho)) / rho**2
    a = 1 + abs(rho)
    return {
        "cal_lower": float(np.min(d_tp)),
        "cal_upper": float(np.min(upper * f - d_tp)),
        "bfly_3": float(np.min(4 - tp * a)),
        "bfly_4": float(np.min(4 - theta * f * f * a)),
    }


THETA = np.geomspace(1e-5, 50.0, 20001)


@pytest.mark.parametrize("rho", [-0.9, -0.5, 0.0, 0.3])
@pytest.mark.parametrize("gamma", [0.1, 0.3, 0.5])
def test_power_mod_guarantee_holds_numerically(rho: float, gamma: float) -> None:
    eta = 2.0 / (1 + abs(rho))  # on the boundary of Remark 4.4
    assert guarantee("power_mod", rho, eta, gamma).free
    c = _conditions("power_mod", rho, THETA, eta=eta, gamma=gamma)
    assert all(v >= -1e-6 for v in c.values()), c


@pytest.mark.parametrize("rho", [-0.8, 0.0, 0.6])
def test_heston_guarantee_is_exactly_the_stated_lambda_threshold(rho: float) -> None:
    need = max(1.0, M_HESTON) * (1 + abs(rho)) / 4
    assert guarantee("heston", rho, lam=need).free
    assert not guarantee("heston", rho, lam=0.99 * need).free
    c = _conditions("heston", rho, THETA, lam=need)
    assert all(v >= -1e-6 for v in c.values()), c
    big = np.geomspace(1e-3, 1e5, 4001)
    below = _conditions("heston", rho, big, lam=0.9 * need)
    assert below["bfly_3"] < 0  # sup theta*phi = 1/lam is approached: (3) fails


def test_m_heston_is_the_supremum() -> None:
    u = np.geomspace(1e-4, 100, 200001)
    h = 1 - (1 - np.exp(-u)) / u
    assert pytest.approx(float(np.max(h * h / u)), rel=1e-6) == M_HESTON


def test_power_law_guarantee_is_only_on_a_bounded_theta_range() -> None:
    g = guarantee("power", -0.5, eta=1.5, gamma=0.5)
    lo, hi = g.theta_range
    assert g.free
    assert lo == 0.0
    assert hi == pytest.approx((4 / (1.5 * 1.5)) ** 2)
    inside = _conditions("power", -0.5, np.geomspace(1e-6, 0.99 * hi, 5001), eta=1.5, gamma=0.5)
    assert min(inside.values()) >= -1e-9
    beyond = _conditions("power", -0.5, np.array([1.01 * hi, 2 * hi]), eta=1.5, gamma=0.5)
    assert beyond["bfly_3"] < 0


def test_ssvi_surface_checks() -> None:
    s = SSVI(-0.6, "power_mod", 1.2, 0.4, 1.0, (0.1, 0.5, 1.0), (0.004, 0.02, 0.044))
    assert s.guarantee().free
    slices = [s.w_fn(i) for i in range(3)]
    for f in slices:
        assert butterfly_grid(f).violations == 0
    for f1, f2 in itertools.pairwise(slices):
        assert calendar_grid(f1, f2).violations == 0
    bad = SSVI(-0.6, "power_mod", 1.2, 0.4, 1.0, (0.1, 0.5), (0.02, 0.01))
    assert not bad.calendar_monotone
    assert not bad.guarantee().free
    assert calendar_grid(lambda k: bad.w(k, 0), lambda k: bad.w(k, 1)).violations > 0
    over = SSVI(-0.9, "power_mod", 4.0, 0.5, 1.0, (1.0,), (0.5,))
    assert not over.guarantee().free  # eta(1+|rho|) = 7.6 > 2
    assert butterfly_grid(lambda k: over.w(k, 0), -3, 3, 4001).violations > 0


# ------------------------------------------------------------------ price space
def test_price_space_checks() -> None:
    K = np.array([80.0, 90.0, 100.0, 110.0, 120.0])
    calls = np.array([21.0, 12.5, 6.0, 2.3, 0.8])
    assert price_space_violations(K, calls, call=True) == {"monotonicity": 0, "convexity": 0}
    bent = calls.copy()
    bent[2] = 3.0
    assert price_space_violations(K, bent, call=True)["convexity"] > 0
    assert price_space_violations(K, calls[::-1], call=True)["monotonicity"] > 0


# ------------------------------------------------------------------ interpolation
def test_otm_inversion_round_trips_where_a_call_price_cannot() -> None:
    for k in (-0.3, 0.0, 0.2):
        for w in (1e-4, 0.01, 0.2):
            o = float(normalized_otm(k, w))
            assert total_variance_from_otm(k, o) == pytest.approx(w, rel=1e-8)
            c = float(normalized_call(k, w))
            assert c - float(normalized_otm(k, w)) == pytest.approx(max(1 - math.exp(k), 0.0))
    # an in-the-money call at tiny variance: its time value (~1e-92) is below double
    # precision next to the intrinsic value, so the call price no longer identifies w. The
    # earlier code returned w = 0 here (Phase 5 review: now refused, not reported as zero)
    c = float(normalized_call(-0.3, 1e-4))
    with pytest.raises(NotIdentifiableError):
        total_variance_from_call(-0.3, c)
    assert total_variance_from_call(0.2, float(normalized_call(0.2, 0.01))) == pytest.approx(0.01)


def test_lemma_5_1_interpolation() -> None:
    s = SSVI(-0.6, "power_mod", 1.2, 0.4, 1.0, (0.1, 0.5, 1.0), (0.004, 0.02, 0.044))
    surf = SliceSurface(s.t, tuple(s.w_fn(i) for i in range(3)), (-0.6, 0.4))
    k = np.linspace(-0.6, 0.4, 41)
    assert np.allclose(surf.w(k, 0.5), s.w(k, 1))  # nodes reproduce the slices
    prev = lambda kk: surf.w(kk, 0.1)  # noqa: E731
    for t in (0.2, 0.3, 0.5, 0.7, 0.9, 1.0, 1.1):
        cur = lambda kk, t=t: surf.w(kk, t)  # noqa: E731
        assert calendar_grid(prev, cur, -0.6, 0.4, 41).violations == 0, t
        assert butterfly_grid(cur, -0.6, 0.4, 101).violations == 0, t
        prev = cur
    assert surf.w([0.0], 0.05)[0] == pytest.approx(0.002, rel=0.02)  # before t1: from t0 = 0
    ext = surf.w(k, 1.2)
    assert np.allclose(ext - s.w(k, 2), surf._theta_t(1.2) - 0.044)
    with pytest.raises(ExtrapolationError):
        surf.w(k, 1.3)  # beyond t_n (1 + t_extend)
    with pytest.raises(ExtrapolationError):
        surf.w([1.0], 0.5)  # beyond the k range + margin
    assert crossedness(lambda kk: s.w(kk, 2), lambda kk: s.w(kk, 0)) > 0
