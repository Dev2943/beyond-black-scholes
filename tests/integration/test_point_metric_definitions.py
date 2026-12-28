"""Point-accuracy and transaction-cost metric definitions, checked row by row on a SYNTHETIC
market (Phase 10A report §3.10 verification): forecast-target alignment, price units, the
half-spread normalisation and its floor, the inside-the-quote rule, and the consistency of
the inside share with the share of losses beyond one half-spread.

Point persistence forecasts today's mid, so its errors are a pure property of the quotes:
if forecasts and targets were in different units (a contract multiplier, cents) or targets
were misaligned (another contract or date), its absolute error would not equal
|mid(t) - mid(t + h)| / half-spread(t + h) for the same contract.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from amopt.validation import forecast_eval as fe
from amopt.validation.synthetic_market import generate

pytestmark = pytest.mark.integration

FLOOR = 0.005  # the registered half-spread floor, in quote units (price per share)


@pytest.fixture(scope="module")
def evaluated() -> dict[int, Any]:
    mk, tables = generate("sticky_strike", n_days=340, holdout=40, seed=11, include_etf=False)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    out = {}
    for H in (1, 5):
        cfg = fe.EvalConfig(horizon=H, n_draws=60, origin_step=2,
                            methods=("persistence", "persistence_dist", "frozen_iv"))  # fmt: skip
        out[H] = (fe.evaluate(mk, tables, obs, cfg), obs)
    return out


@pytest.mark.parametrize("H", [1, 5])
def test_targets_are_the_same_contract_at_t_plus_h(evaluated: dict[int, Any], H: int) -> None:
    res, obs = evaluated[H]
    assert res["rows"]
    for r in res["rows"]:
        ot = obs[r["t"] + H]
        j = {int(c): i for i, c in enumerate(ot.cids)}[int(r["cid"])]
        assert (r["y"], r["bid"], r["ask"]) == (
            float(ot.mid[j]),
            float(ot.bid[j]),
            float(ot.ask[j]),
        )
        assert r["bid"] < r["y"] < r["ask"]  # a two-sided quote; y is its mid
        assert r["half"] == max(0.5 * (r["ask"] - r["bid"]), FLOOR)


@pytest.mark.parametrize("H", [1, 5])
def test_point_errors_are_in_the_quotes_own_units(evaluated: dict[int, Any], H: int) -> None:
    """Persistence's median is the origin mid of the same contract: its error, divided by the
    target's half-spread, must match the quotes exactly (no multiplier, no rescaling)."""
    res, obs = evaluated[H]
    n = 0
    for r in res["rows"]:
        if "persistence" not in r:
            continue
        o = obs[r["t"]]
        i = {int(c): k for k, c in enumerate(o.cids)}[int(r["cid"])]
        mid0 = float(o.mid[i])
        assert r["persistence"]["ae"] == pytest.approx(abs(mid0 - r["y"]) / r["half"], rel=1e-12)
        assert r["persistence"]["inside"] == (r["bid"] <= mid0 <= r["ask"])
        n += 1
    assert n > 100


@pytest.mark.parametrize("H", [1, 5])
def test_inside_and_beyond_half_spread_are_consistent(evaluated: dict[int, Any], H: int) -> None:
    """inside (bid <= median <= ask) implies an error within one half-spread; without the
    floor, the reverse holds too; so inside share + beyond share = 1 up to floored rows."""
    res, _ = evaluated[H]
    for m in ("persistence", "persistence_dist", "frozen_iv"):
        v = [(r, r[m]) for r in res["rows"] if m in r]
        assert v, m
        for r, x in v:
            if x["inside"]:
                assert x["ae"] <= 1 + 1e-9
            elif r["half"] > FLOOR:  # unfloored: outside the quote is beyond one half-spread
                assert x["ae"] >= 1 - 1e-9
        floored = sum(r["half"] == FLOOR for r, _ in v)
        inside = np.mean([x["inside"] for _, x in v])
        beyond = np.mean([x["ae"] > 1 for _, x in v])
        assert abs(inside + beyond - 1) <= floored / len(v) + 1e-12, m
