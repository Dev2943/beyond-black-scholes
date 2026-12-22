"""Phase 5 corrective review, numerical part (synthetic inputs).

Each test pins a defect reproduced on the previous code before it was fixed (outputs in
docs/phase5/review/reproductions.md): crossed / invalid bid-ask edges giving an inverted or NaN
interval; a failed error engine silently treated as zero engine error; SSVI accepting a
negative eta (and then reporting an arbitrage guarantee); slice surfaces accepting decreasing,
equal, negative or NaN total variance until queried; an underflowed OTM price inverted to
w = 0; calibration points accepting crossed IVs, NaN mids and T <= 0; a two-quote raw SVI fit
reported as a success; mixed maturities and mixed observed / de-Americanized points in one
slice."""

from __future__ import annotations

import math

import numpy as np
import pytest

from amopt.calibration.deamericanize import deamericanize
from amopt.calibration.objectives import CalPoint, SliceData, group_slices
from amopt.calibration.svi_fit import fit_flat, fit_quadratic, fit_raw_svi, fit_ssvi
from amopt.pricing.american_iv import american_implied_vol
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.iv import IVStatus
from amopt.pricing.lattice.lr import LRConfig, LREngine
from amopt.volsurface.interpolate import (
    NotIdentifiableError,
    SliceSurface,
    normalized_otm,
    total_variance_from_otm,
)
from amopt.volsurface.ssvi import SSVI

pytestmark = pytest.mark.unit
FD = FDEngine(FDConfig(space_steps=200, time_steps=200))
C = VanillaContract.of("put", "american", 100.0, 0.5)
ST = MarketState(100.0, 0.04, 0.0, 0.2, cash_dividends=(CashDividend(0.25, 1.0),))
P = FD.price(C, ST).value


def test_invalid_bid_ask_edges_give_no_interval() -> None:
    for bid, ask, why in (
        (P + 0.5, P - 0.5, "crossed"),
        (math.nan, P + 0.1, "non-finite"),
        (-1.0, P + 0.1, "negative"),
        (P - 0.1, math.inf, "non-finite"),
    ):
        r = american_implied_vol(P, C, ST, FD, bid=bid, ask=ask)
        assert r.status is IVStatus.SUCCESS  # the mid inversion is unaffected
        assert r.interval is None
        assert r.interval_kinds is None
        assert why in r.diagnostics_text
    ok = american_implied_vol(P, C, ST, FD, bid=P - 0.05, ask=P + 0.05)
    assert ok.interval is not None
    assert ok.interval[0] < ok.iv < ok.interval[1]


def test_a_failed_error_engine_is_not_zero_engine_error() -> None:
    lr = LREngine(LRConfig(steps=801))  # cannot price cash dividends
    r = american_implied_vol(P, C, ST, FD, error_engine=lr)
    assert r.status is IVStatus.NOT_IDENTIFIABLE
    assert math.isnan(r.sigma_engine_uncertainty)
    assert r.numerically_identifiable is None
    assert "error engine" in r.reason
    assert math.isfinite(r.root)  # the root is kept, its precision is unknown
    d = deamericanize(P, C, ST, FD, error_engine=lr)
    assert not d.ok


@pytest.mark.parametrize(
    "kw",
    [
        {"eta": -1.0},
        {"eta": 0.0},
        {"gamma": 0.0},
        {"gamma": 1.2},
        {"theta": (0.01, math.nan)},
        {"kind": "heston", "lam": 0.0},
        {"kind": "other"},
        {"t": (0.0, 0.5)},
    ],
)
def test_ssvi_parameter_domains_are_validated(kw: dict[str, object]) -> None:
    base: dict[str, object] = {
        "rho": -0.5, "kind": "power_mod", "eta": 1.0, "gamma": 0.4, "lam": 1.0,
        "t": (0.25, 0.5), "theta": (0.01, 0.02),
    }  # fmt: skip
    base.update(kw)
    with pytest.raises(ValueError, match=r"phi|eta|gamma|lambda|theta|maturities"):
        SSVI(**base)  # type: ignore[arg-type]


def test_slice_surfaces_are_validated_when_built() -> None:
    def flat(v: float):  # type: ignore[no-untyped-def]
        return lambda k: v + 0.0 * k

    k_range = (-0.3, 0.3)
    with pytest.raises(ValueError, match="strictly increase"):
        SliceSurface((0.25, 0.5), (flat(0.01), flat(0.01)), k_range)  # equal ATM variance
    with pytest.raises(ValueError, match="strictly increase"):
        SliceSurface((0.25, 0.5), (flat(0.02), flat(0.01)), k_range)
    with pytest.raises(ValueError, match="positive and finite"):
        SliceSurface((0.25, 0.5), (flat(-0.01), flat(0.02)), k_range)
    with pytest.raises(ValueError, match="positive and finite"):
        SliceSurface((0.25, 0.5), (flat(math.nan), flat(0.02)), k_range)

    def crossing(k: np.ndarray) -> np.ndarray:
        return np.asarray(0.015 + 0.2 * k * k)  # above the later slice in the wings

    with pytest.raises(ValueError, match="calendar"):
        SliceSurface((0.25, 0.5), (crossing, flat(0.02)), k_range)
    ok = SliceSurface((0.25, 0.5), (flat(0.01), flat(0.02)), k_range)
    assert float(ok.w(np.array([0.1]), 0.4)[0]) == pytest.approx(0.016, rel=0.05)


def test_an_underflowed_otm_price_is_not_inverted_to_zero_variance() -> None:
    o = float(normalized_otm(0.5, 1e-4))
    assert o == 0.0  # below double precision
    with pytest.raises(NotIdentifiableError):
        total_variance_from_otm(0.5, o)
    tiny = float(normalized_otm(0.6, 1e-3))  # 3e-83 is still representable and invertible
    assert total_variance_from_otm(0.6, tiny) == pytest.approx(1e-3, rel=1e-9)
    with pytest.raises(ValueError, match="finite"):
        total_variance_from_otm(0.1, math.nan)


@pytest.mark.parametrize(
    "args",
    [
        (0.5, 0.0, 0.2, 0.21, 0.19),  # crossed IV band
        (0.5, 0.0, math.nan, 0.19, 0.21),
        (0.0, 0.0, 0.2, 0.19, 0.21),
        (0.5, math.inf, 0.2, 0.19, 0.21),
        (0.5, 0.0, -0.2, -0.21, -0.19),
    ],
)
def test_calibration_points_are_validated(args: tuple[float, float, float, float, float]) -> None:
    T, k, mid, lo, hi = args
    with pytest.raises(ValueError, match=r"IV|T must|k must"):
        CalPoint(T, k, mid, lo, hi, 100.0, 1.0, True)


def test_engine_uncertainty_must_be_finite() -> None:
    with pytest.raises(ValueError, match="engine_iv"):
        CalPoint(0.5, 0.0, 0.2, 0.19, 0.21, 100.0, 1.0, True, engine_iv=math.nan)


def _pts(n: int, T: float = 0.5, kind: str = "european") -> tuple[CalPoint, ...]:
    return tuple(
        CalPoint(T, float(k), 0.2 + 0.1 * k * k, 0.19, 0.21 + 0.1 * k * k, 100.0, 1.0,
                 bool(k > 0), price_kind=kind)
        for k in np.linspace(-0.2, 0.2, n)
    )  # fmt: skip


def test_underdetermined_fits_are_refused_not_reported_as_success() -> None:
    with pytest.raises(ValueError, match="at least 5"):
        fit_raw_svi(SliceData(0.5, _pts(2)), mode="free")
    with pytest.raises(ValueError, match="at least 3"):
        fit_quadratic(SliceData(0.5, _pts(2)))
    assert fit_flat(SliceData(0.5, _pts(1))).success
    with pytest.raises(ValueError, match="at least"):
        fit_ssvi([SliceData(0.5, _pts(1))])
    f = fit_raw_svi(SliceData(0.5, _pts(9)), mode="free")
    assert f.message  # every fit reports why the optimiser stopped


def test_slices_hold_one_maturity_and_one_price_kind() -> None:
    with pytest.raises(ValueError, match="one maturity"):
        SliceData(0.5, (*_pts(3), *_pts(1, T=1.0)))
    with pytest.raises(ValueError, match="price kind"):
        SliceData(0.5, (*_pts(3), *_pts(2, kind="deamericanized")))
    with pytest.raises(ValueError, match="price kind"):
        CalPoint(0.5, 0.0, 0.2, 0.19, 0.21, 100.0, 1.0, True, price_kind="vendor")
    mixed = (*_pts(5), *_pts(5, T=1.0, kind="deamericanized"))
    assert {s.points[0].price_kind for s in group_slices(mixed)} == {"european", "deamericanized"}
    with pytest.raises(ValueError, match="price kind"):
        fit_ssvi(group_slices(mixed))
