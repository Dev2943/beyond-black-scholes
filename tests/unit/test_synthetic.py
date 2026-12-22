"""Synthetic market generator (Phase 2E): determinism, labelling, truth provenance and
independence, defect labels and the consumer-side screen. Small grids keep this fast; truth
accuracy at production resolution is covered by the harness study."""

from __future__ import annotations

import dataclasses
import math
from collections import Counter

import pytest

from amopt.pricing.bsm import bsm_price
from amopt.validation.synthetic import (
    DATA_LABEL,
    NoiseSpec,
    QuoteFlag,
    ScenarioSpec,
    generate_chain,
    no_arbitrage_lower_bound,
    reference_for,
    screen_quote,
)

pytestmark = pytest.mark.unit

SMALL = {"fd_space_steps": 300, "fd_time_steps": 300, "lr_steps": (301, 601),
         "strikes_rel": (0.9, 1.0, 1.1), "expiries": (0.25, 1.0)}  # fmt: skip


@pytest.fixture(scope="module")
def chain():  # type: ignore[no-untyped-def]
    return generate_chain(ScenarioSpec(seed=11, **SMALL))  # type: ignore[arg-type]


def test_deterministic_in_seed(chain) -> None:  # type: ignore[no-untyped-def]
    again = generate_chain(ScenarioSpec(seed=11, **SMALL))  # type: ignore[arg-type]
    assert again.manifest["quotes_sha256"] == chain.manifest["quotes_sha256"]
    other = generate_chain(ScenarioSpec(seed=12, **SMALL))  # type: ignore[arg-type]
    assert other.manifest["quotes_sha256"] != chain.manifest["quotes_sha256"]


def test_defect_probabilities_do_not_move_other_noise() -> None:
    a = generate_chain(ScenarioSpec(seed=5, **SMALL))  # type: ignore[arg-type]
    none = NoiseSpec(p_missing=0, p_stale=0, p_crossed=0, p_negative_bid=0, p_below_bound=0,
                     p_nonfinite=0)  # fmt: skip
    b = generate_chain(ScenarioSpec(seed=5, noise=none, **SMALL))  # type: ignore[arg-type]
    for qa, qb in zip(a.quotes, b.quotes, strict=True):
        if qa.flag is QuoteFlag.VALID:
            assert (qa.bid, qa.ask) == (qb.bid, qb.ask)
        assert qb.flag is QuoteFlag.VALID


def test_everything_is_labelled_synthetic(chain) -> None:  # type: ignore[no-untyped-def]
    assert chain.synthetic is True
    assert chain.label == DATA_LABEL
    assert "NOT market data" in DATA_LABEL
    assert chain.manifest["purpose"] == "risk_neutral_pricing"
    for rec in chain.records():
        assert rec["synthetic"] is True
        assert rec["label"] == DATA_LABEL


def test_forecasting_scenarios_are_not_generated() -> None:
    spec = ScenarioSpec(seed=1, **SMALL)  # type: ignore[arg-type]
    bad = dataclasses.replace(spec, purpose="forecasting")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="no forecasting"):
        generate_chain(bad)


def test_truth_provenance_and_independence(chain) -> None:  # type: ignore[no-untyped-def]
    methods = Counter(q.truth.method for q in chain.quotes)
    assert set(methods) <= {"bsm_closed_form", "european_identity", "fd_bsm"}
    for q in chain.quotes:
        t = q.truth
        assert t.secondary_method is not None
        assert t.secondary_method != t.method
        if q.exercise == "european":
            ref = float(bsm_price(100.0, q.strike, q.expiry, 0.05, 0.0, 0.25,
                                  is_call=q.right == "call").price)  # fmt: skip
            assert t.value == ref
            assert t.uncertainty < 1e-10  # closed form vs quadrature
        # scoring an engine never silently uses its own method family
        for eng in ("bsm-analytic", "fd_bsm", "leisen_reimer", "crr"):
            _, method, independent = reference_for(q, eng)
            if independent:
                assert method not in {eng}
    fd_put = next(q for q in chain.quotes if q.truth.method == "fd_bsm")
    _, method, independent = reference_for(fd_put, "fd_bsm")
    assert independent
    assert method == "leisen_reimer"


def test_cash_dividend_american_truth_is_single_method() -> None:
    spec = ScenarioSpec(seed=3, cash_dividends=((0.5, 2.0),), rights=("put",),
                        exercises=("american",), **SMALL)  # type: ignore[arg-type]  # fmt: skip
    ch = generate_chain(spec)
    q = next(q for q in ch.quotes if q.expiry == 1.0)
    assert q.truth.secondary_value is None
    assert math.isnan(q.truth.uncertainty)
    assert reference_for(q, "fd_bsm")[2] is False  # self-consistency only, reported as such


def test_american_not_below_european(chain) -> None:  # type: ignore[no-untyped-def]
    assert chain.manifest["american_below_european"] == []


def test_screen_recovers_every_detectable_label() -> None:
    noisy = NoiseSpec(p_missing=0.1, p_stale=0.1, p_crossed=0.1, p_negative_bid=0.1,
                      p_below_bound=0.1, p_nonfinite=0.1)  # fmt: skip
    spec = ScenarioSpec(seed=21, noise=noisy, exercises=("european",),
                        strikes_rel=(0.6, 0.8, 1.0, 1.2, 1.4),
                        expiries=(0.5, 1.0, 2.0))  # fmt: skip
    ch = generate_chain(spec)
    flags = Counter(q.flag for q in ch.quotes)
    assert len(flags) >= 5
    stale_caught = 0
    for q in ch.quotes:
        got = screen_quote(q.bid, q.ask, q.lower_bound, noisy.tick)
        if q.flag is QuoteFlag.STALE:
            # well formed; caught only when the old price breaks today's no-arbitrage bound
            assert got in (QuoteFlag.VALID, QuoteFlag.BELOW_BOUND), q.quote_id
            stale_caught += got is QuoteFlag.BELOW_BOUND
        else:
            assert got is q.flag, q.quote_id
    assert stale_caught < flags[QuoteFlag.STALE]  # most stale quotes are undetectable


def test_valid_quotes_are_well_formed(chain) -> None:  # type: ignore[no-untyped-def]
    for q in chain.quotes:
        if q.flag is QuoteFlag.VALID:
            assert 0.0 <= q.bid < q.ask
            assert q.ask >= q.lower_bound - 0.005


def test_lower_bound_formula() -> None:
    lb = no_arbitrage_lower_bound("put", "american", 80.0, 100.0, 1.0, 0.05, 0.0, ())
    assert lb == 20.0
    lb_e = no_arbitrage_lower_bound("put", "european", 80.0, 100.0, 1.0, 0.05, 0.0, ())
    assert lb_e == pytest.approx(100.0 * math.exp(-0.05) - 80.0)
    with_div = no_arbitrage_lower_bound("call", "european", 100.0, 90.0, 1.0, 0.0, 0.0,
                                        ((0.5, 5.0),))  # fmt: skip
    assert with_div == pytest.approx(5.0)


def test_spec_validation() -> None:
    with pytest.raises(ValueError, match="seed"):
        ScenarioSpec(seed=-1)
    with pytest.raises(ValueError, match="probabilities"):
        NoiseSpec(p_missing=0.6, p_stale=0.6)
