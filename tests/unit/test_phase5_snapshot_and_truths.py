"""Phase 5F surface representation, the Merton synthetic truth, the Phase 5 registrations and a
documented limit of Lemma 5.1 maturity interpolation. All synthetic."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from amopt.pricing.bsm import bsm_price
from amopt.validation.governance import Preregistration
from amopt.validation.synthetic_surfaces import Merton
from amopt.volsurface.interpolate import SliceSurface
from amopt.volsurface.snapshot import SliceRecord, SurfaceSnapshot
from amopt.volsurface.ssvi import SSVI

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[2]


def _rec(T: float) -> SliceRecord:
    return SliceRecord(T, 100.0, 0.99, "raw_svi_penalised", {"a": 0.01}, (-0.3, 0.2), 9, 0, 1e-3)


def _snap(style: str, treatment: str, **kw: object) -> SurfaceSnapshot:
    args: dict[str, object] = {
        "underlying": "SYNTH",
        "root": "X",
        "settle_timing": "PM",
        "exercise_style": style,
        "as_of": "2026-01-02T20:59:00+00:00",
        "provenance": "synthetic",
        "calculated_by": "amopt",
        "early_exercise_treatment": treatment,
        "slices": (_rec(0.25), _rec(0.5)),
        "calendar_crossedness": 0.0,
    }
    args.update(kw)
    return SurfaceSnapshot(**args)  # type: ignore[arg-type]


def test_snapshot_keeps_exercise_styles_apart_and_round_trips() -> None:
    eu = _snap("european", "none")
    am = _snap("american", "deamericanized:fd_crank_nicolson")
    assert not eu.is_model_counterfactual
    assert am.is_model_counterfactual
    assert SurfaceSnapshot.from_dict(am.to_dict()) == am
    with pytest.raises(ValueError, match="built directly"):
        _snap("european", "deamericanized:fd")
    with pytest.raises(ValueError, match="early-exercise treatment"):
        _snap("american", "none")
    with pytest.raises(ValueError, match="provenance"):
        _snap("european", "none", provenance="vendor")
    with pytest.raises(ValueError, match="increasing"):
        _snap("european", "none", slices=(_rec(0.5), _rec(0.25)))
    with pytest.raises(ValueError, match="schema"):
        SurfaceSnapshot.from_dict({**eu.to_dict(), "schema": "other"})


def test_merton_reduces_to_black_scholes_and_satisfies_parity() -> None:
    K = np.array([70.0, 90.0, 100.0, 110.0, 140.0])
    S, T, r, q = 100.0, 0.5, 0.04, 0.01
    no_jumps = Merton(sigma=0.2, lam=0.0)
    bs = bsm_price(S, K, T, r, q, 0.2, is_call=True).price
    assert np.allclose(no_jumps.price(S, K, T, r, q, call=True), bs, rtol=0, atol=1e-12)
    m = Merton()
    c = m.price(S, K, T, r, q, call=True)
    p = m.price(S, K, T, r, q, call=False)
    assert np.allclose(c - p, S * math.exp(-q * T) - K * math.exp(-r * T), atol=1e-10)
    grid = m.price(S, np.linspace(60.0, 140.0, 17), T, r, q, call=True)
    assert np.all(np.diff(grid) < 0)  # decreasing in K
    assert np.all(np.diff(grid, 2) > 0)  # convex in K (equally spaced strikes)


def test_phase5_registrations_are_valid() -> None:
    files = sorted((ROOT / "configs" / "phase5").glob("EXP-5-SYN-*.toml"))
    assert len(files) == 3
    for f in files:
        reg = Preregistration.from_toml(f)
        assert reg.validate() == [], f.name
        assert reg.content["price_provenance"] != "observed_market"


def test_lemma_5_1_is_arbitrage_free_but_inaccurate_in_wings_across_a_wide_gap() -> None:
    """Documented limit (Phase 5 risk register): with exact SSVI slices at T = 0.25 and 1.0,
    price-space interpolation at fixed k keeps w between its neighbours and the ATM level
    close, but overstates wing variance at T = 0.5 by several vol points."""
    true = SSVI(-0.6, "power_mod", 1.2, 0.4, 1.0, (0.25, 0.5, 1.0), (0.01, 0.021, 0.044))
    surf = SliceSurface((0.25, 1.0), (true.w_fn(0), true.w_fn(2)), (-0.6, 0.6))
    k = np.linspace(-0.55, 0.4, 9)
    w = surf.w(k, 0.5)
    assert np.all(w >= true.w(k, 0) - 1e-14)
    assert np.all(w <= true.w(k, 2) + 1e-14)
    iv, iv_true = np.sqrt(w / 0.5), np.sqrt(true.w(k, 1) / 0.5)
    atm = int(np.argmin(np.abs(k)))
    assert abs(iv[atm] - iv_true[atm]) < 0.01
    assert np.max(np.abs(iv - iv_true)) > 0.03  # the limitation, not a tolerance to tighten
