"""Phase 4: quote screening reasons, arbitrage-bound screening, rates and parity carry."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from _phase4 import T0, quote, und

from amopt.data.calendar import TradingCalendar
from amopt.data.carry import (
    RateCurve,
    bey_to_cc,
    dividend_yield_equivalent,
    parity_forward,
    treasury_published_ts,
    treasury_rows,
)
from amopt.data.quality import QualityConfig, Reason, screen
from amopt.data.schema import Exercise, Provenance, SchemaError, UnderlyingQuote
from amopt.pricing.bsm import bsm_price
from amopt.validation.data_quality import CarryInputs, bound_check

pytestmark = pytest.mark.unit
CAL = TradingCalendar()


def reasons(q: object, u: UnderlyingQuote | None = None, **cfg: object) -> set[str]:
    res = screen([q], [u] if u else [und()], QualityConfig(**cfg))  # type: ignore[arg-type,list-item]
    return {r.reason for r in res.rows}


def test_each_structural_reason() -> None:
    assert reasons(quote()) == {"open_interest_missing"}  # flags only
    assert "missing_quote" in reasons(quote(bid=None))
    assert "crossed" in reasons(quote(bid=1.2, ask=1.1))
    assert "nonpositive_ask" in reasons(quote(bid=0.0, ask=0.0))
    assert "negative_bid" in reasons(quote(bid=-0.05))
    assert {"zero_bid", "wide_spread"} <= reasons(quote(bid=0.0, ask=0.5))
    assert "locked" in reasons(quote(bid=1.0, ask=1.0))
    assert "expired" in reasons(quote(trade_date=date(2027, 2, 1)))
    assert "future_timestamp" in reasons(quote(quote_ts=T0 + timedelta(minutes=1)))
    stale = quote(quote_ts=T0 - timedelta(hours=2))
    assert {"stale_quote", "underlying_desync"} <= reasons(stale)
    assert "underlying_missing" in reasons(quote(), und(snapshot_id="other"))
    assert "nonstandard_deliverable" in reasons(quote(adjusted=True, deliverable="150 SPY"))


def test_every_reason_is_recorded_and_flags_do_not_reject() -> None:
    q = quote(bid=1.2, ask=1.1, quote_ts=T0 + timedelta(minutes=1))
    res = screen([q, quote(bid=0.0, ask=0.5)], [und()])
    assert len(res.rejected) == 1
    assert len(res.accepted) == 1
    rej = {r.reason for r in res.rows if r.contract_id == q.contract_id and r.severity == "reject"}
    assert {"crossed", "future_timestamp"} <= rej


def test_tight_spreads_are_never_wide() -> None:
    assert "wide_spread" not in reasons(quote(bid=0.01, ask=0.05))  # 0.04 <= tick floor


def _carry(r: float = 0.04) -> object:
    return lambda q, u: CarryInputs(r, 0.0, ())


def test_arbitrage_bound_check() -> None:
    chk = bound_check(_carry(), CAL)  # type: ignore[arg-type]
    # an American call can never be worth more than the stock
    bad = quote(bid=650.0, ask=651.0)
    assert any(r is Reason.ARBITRAGE_BOUND for r, _ in chk(bad, und()))
    # a 500-strike call on a 600 stock is worth at least 100: an ask of 50 is impossible
    cheap = quote(strike=500.0, bid=49.0, ask=50.0)
    assert any("lower bound" in d for _, d in chk(cheap, und()))
    # lower bound S - K e^{-rT} = 101.37 (T about 25 days at r = 4%): 101.5 / 102 is admissible
    assert chk(quote(strike=500.0, bid=101.5, ask=102.0), und()) == []
    missing = bound_check(lambda q, u: None, CAL)
    assert missing(quote(), und()) == [
        (Reason.CARRY_MISSING, "no carry inputs for the bound check")
    ]
    res = screen([bad], [und()], extra_checks=[chk])
    assert res.rejected == [bad]


def test_bound_check_does_not_reject_inside_the_underlying_spread() -> None:
    chk = bound_check(_carry(0.0), CAL)  # type: ignore[arg-type]
    wide = und(bid=599.0, ask=601.0)
    # lower bound at the underlying bid 599 is 99 (K = 500, r = 0): an ask of 100 is fine
    assert chk(quote(strike=500.0, bid=99.5, ask=100.0), wide) == []


# ------------------------------------------------------------------ rates
def test_bey_conversion() -> None:
    assert bey_to_cc(4.0) == pytest.approx(2 * math.log(1.02), rel=1e-15)
    assert bey_to_cc(0.0) == 0.0


def test_treasury_curve_rows_and_interpolation() -> None:
    d = date(2026, 12, 21)
    pub = treasury_published_ts(CAL, d)
    assert pub == CAL.open_utc(date(2026, 12, 22))
    rows = treasury_rows(d, {"1 Mo": 3.73, "3 Mo": 3.74, "6 Mo": 3.79, "1 Yr": None,
                             "2 Yr": 3.88}, pub, dataset_id="sample_fixtures",
                         provenance=Provenance.SAMPLE)  # fmt: skip
    assert [r.tenor_years for r in rows] == [1 / 12, 0.25, 0.5, 2.0]  # missing tenor skipped
    c = RateCurve.from_rows(rows)
    assert c.rate(0.0) == pytest.approx(bey_to_cc(3.73))  # flat below the first tenor
    assert c.rate(10.0) == pytest.approx(bey_to_cc(3.88))  # flat beyond the last
    mid = 0.5 * (bey_to_cc(3.74) + bey_to_cc(3.79))
    assert c.rate(0.375) == pytest.approx(mid)
    with pytest.raises(SchemaError):
        treasury_rows(d, {"9 Mo": 3.8}, pub, dataset_id="x", provenance=Provenance.SAMPLE)


# ------------------------------------------------------------------ parity carry
def test_parity_recovers_discount_and_forward_exactly() -> None:
    S, T, r, q = 6000.0, 0.25, 0.04, 0.013
    K = np.arange(5400.0, 6601.0, 100.0)
    c = bsm_price(S, K, T, r, q, 0.18, is_call=True).price
    p = bsm_price(S, K, T, r, q, 0.18, is_call=False).price
    fit = parity_forward(Exercise.EUROPEAN, T, K, c, p, spot=S)
    assert fit.ok
    assert fit.discount == pytest.approx(math.exp(-r * T), rel=1e-12)
    assert fit.forward == pytest.approx(S * math.exp((r - q) * T), rel=1e-12)
    assert fit.rate == pytest.approx(r, abs=1e-10)
    assert fit.implied_yield == pytest.approx(q, abs=1e-10)


def test_parity_refuses_american_and_reports_thin_chains() -> None:
    with pytest.raises(SchemaError, match="European"):
        parity_forward(Exercise.AMERICAN, 0.25, [1, 2, 3], [1, 1, 1], [1, 1, 1])
    thin = parity_forward("european", 0.25, [100.0, 110.0], [5.0, 1.0], [1.0, 6.0])
    assert not thin.ok
    assert "usable strikes" in thin.reason
    silly = parity_forward(
        "european", 0.25, [90.0, 100.0, 110.0], [1.0, 5.0, 9.0], [0.0, 0.0, 0.0]
    )  # C - P rising in K: negative discount
    assert not silly.ok
    assert "discount factor" in silly.reason


def test_dividend_equivalent_yield() -> None:
    q = dividend_yield_equivalent(600.0, 0.5, 0.04, [(0.1, 1.9), (0.35, 1.9), (0.6, 1.9)])
    pv = 1.9 * (math.exp(-0.004) + math.exp(-0.014))
    assert q == pytest.approx(-math.log(1 - pv / 600.0) / 0.5, rel=1e-14)
    _ = datetime(2026, 1, 1, tzinfo=UTC)
