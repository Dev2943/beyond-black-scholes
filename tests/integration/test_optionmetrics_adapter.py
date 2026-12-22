"""OptionMetrics (IvyDB US via WRDS) adapter on hand-written rows in the documented shape.

Every value is invented (provenance ``sample``). The tests pin the conventions of the IvyDB US
Reference Manual v5.0 as implemented: strike / 1000, quote time 15:59 ET (16:00 ET 2008-03-05
to 2009-07-29, nothing earlier), early closes excluded, open interest lagged one session, AM/PM
settlement, exercise style from the security-level Option_Info, optionid persistence, -99.99
missing values, Saturday expirations, declaration dates without a time, vendor analytics kept
apart, and next-open vendor availability (Phase 5 review)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import pytest

from amopt.data.adapters.optionmetrics import (
    OptionIdMap,
    OptionInfo,
    OptionMetricsBatch,
    check_columns,
    normalize_distributions,
    normalize_option_prices,
    normalize_security_prices,
    normalize_vendor_analytics,
    normalize_zero_curve,
    quote_time,
    secid_candidates,
)
from amopt.data.calendar import NEW_YORK, TradingCalendar
from amopt.data.contracts import ContractRegistry
from amopt.data.licensing import LicenceError, Purpose, load_registry, require_use
from amopt.data.schema import Exercise, Provenance, SchemaError
from amopt.data.store import ParquetStore

pytestmark = pytest.mark.integration
CAL = TradingCalendar()
ROOT = Path(__file__).resolve().parents[2]
SAMPLE: dict[str, Any] = {"dataset_id": "sample_fixtures", "provenance": Provenance.SAMPLE}
TICKERS = {1001: "SPY", 2002: "SPX", 3003: "XSP", 4004: "IWM"}  # invented secids
INFO = {  # security-level Option_Info (secid -> style); 4004 carries the unknown style '?'
    1001: OptionInfo(1001, "A", None, None),
    2002: OptionInfo(2002, "E", None, None),
    3003: OptionInfo(3003, "E", None, None),
    4004: OptionInfo(4004, "?", None, None),
}


def opt(**kw: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "secid": 1001,
        "date": date(2023, 3, 15),
        "symbol": "SPY 230421C400000",
        "exdate": date(2023, 4, 21),
        "cp_flag": "C",
        "strike_price": 400000,
        "best_bid": 9.85,
        "best_offer": 9.92,
        "volume": 1200,
        "open_interest": 35000,
        "impl_volatility": 0.2031,
        "delta": 0.55,
        "optionid": 11,
        "contract_size": 100,
        "ss_flag": "0",
        "am_settlement": 0,
        "expiry_indicator": None,
        "last_date": date(2023, 3, 15),
    }
    row.update(kw)
    return row


def run(
    rows: list[dict[str, Any]],
    idmap: OptionIdMap | None = None,
    reg: ContractRegistry | None = None,
) -> OptionMetricsBatch:
    return normalize_option_prices(
        rows,
        ticker_by_secid=TICKERS,
        info_by_secid=INFO,
        calendar=CAL,
        registry=reg or ContractRegistry(),
        idmap=idmap or OptionIdMap(),
        **SAMPLE,
    )


def test_documented_quote_time_conventions() -> None:
    assert quote_time(date(2023, 3, 15)) == time(15, 59)
    assert quote_time(date(2009, 7, 30)) == time(15, 59)
    assert quote_time(date(2009, 7, 29)) == time(16, 0)
    assert quote_time(date(2008, 3, 5)) == time(16, 0)
    with pytest.raises(SchemaError, match="no documented time"):
        quote_time(date(2008, 3, 4))


def test_strike_units_quote_time_and_oi_lag() -> None:
    b = run([opt()])
    (q,) = b.quotes
    assert q.strike == 400.0
    assert (q.bid, q.ask) == (9.85, 9.92)
    assert q.quote_ts == datetime(2023, 3, 15, 15, 59, tzinfo=NEW_YORK).astimezone(UTC)
    assert q.quote_ts == datetime(2023, 3, 15, 19, 59, tzinfo=UTC)  # EDT (DST began 12 March)
    # observation is 15:59; the vendor record is available only from the next session's open
    # (Phase 5 review: availability is not observation)
    assert q.published_ts == CAL.open_utc(date(2023, 3, 16))
    assert q.vintage_known is False  # today's corrected WRDS vintage
    assert q.oi_date == date(2023, 3, 14)  # lagged one session
    assert q.exercise is Exercise.AMERICAN
    assert q.vendor_iv == 0.2031  # diagnostic column only
    winter = run([opt(date=date(2023, 1, 18))]).quotes[0]
    assert winter.quote_ts == datetime(2023, 1, 18, 20, 59, tzinfo=UTC)  # EST


def test_rows_are_excluded_not_repaired() -> None:
    b = run(
        [
            opt(date=date(2007, 6, 1)),  # no documented quote time
            opt(date=date(2023, 11, 24)),  # early close (day after Thanksgiving)
            opt(date=date(2023, 3, 18)),  # Saturday
            opt(secid=9999),  # not in the confirmed universe
            opt(secid=4004, symbol="IWM 230421C400000", optionid=41),  # style '?'
            opt(ss_flag="E"),  # non-standard expiration (vendor data error)
            opt(symbol="AAPL 230421C150000", optionid=12),  # root not in the product table
            opt(
                secid=2002,
                symbol="SPXW 230421C4000000",
                strike_price=4000000,
                optionid=21,
                am_settlement=1,
            ),  # SPXW is PM-settled: contradiction
        ]
    )
    assert b.quotes == []
    assert sum(b.excluded.values()) == 8
    assert b.excluded["early-close session (quote time undocumented)"] == 1
    assert b.excluded["before 2008-03-05 (no documented quote time)"] == 1
    assert b.excluded["AM/PM settlement contradicts the product table"] == 1


def test_missing_value_code_and_non_standard_deliverables() -> None:
    (q,) = run([opt(impl_volatility=-99.99, delta=-99.99)]).quotes
    assert q.vendor_iv is None
    assert q.vendor_delta is None
    (ns,) = run([opt(ss_flag="1", contract_size=150, optionid=12)]).quotes
    assert ns.adjusted
    assert "non-standard" in ns.deliverable


def test_am_and_pm_index_options() -> None:
    b = run(
        [
            opt(
                secid=2002,
                symbol="SPX 230421C4000000",
                strike_price=4000000,
                optionid=21,
                am_settlement=1,
            ),
            opt(
                secid=2002,
                symbol="SPXW 230421C4000000",
                strike_price=4000000,
                optionid=22,
                am_settlement=0,
            ),
            opt(secid=3003, symbol="XSP 230421C400000", strike_price=400000, optionid=31),
        ]
    )
    roots = {q.root: q for q in b.quotes}
    assert roots["SPX"].settle_timing == "AM"
    assert roots["SPXW"].settle_timing == "PM"
    assert roots["XSP"].exercise is Exercise.EUROPEAN
    assert len({q.contract_id for q in b.quotes}) == 3


def test_saturday_expirations_map_to_the_preceding_session() -> None:
    b = run([opt(date=date(2014, 12, 1), exdate=date(2014, 12, 20), symbol="SPY 141220C400000")])
    assert b.quotes[0].expiry == date(2014, 12, 19)
    assert any("Saturday expiration" in i for i in b.issues)


def test_optionid_is_persistent_and_term_changes_are_generations() -> None:
    reg, idm = ContractRegistry(), OptionIdMap()
    a = run([opt(), opt(date=date(2023, 3, 16))], idm, reg).quotes
    assert a[0].contract_id == a[1].contract_id
    # OCC adjustment under the same optionid: new terms, same contract
    adj = run([opt(date=date(2023, 3, 17), ss_flag="1", contract_size=150)], idm, reg)
    assert adj.quotes[0].contract_id == a[0].contract_id
    assert any("terms changed" in i for i in adj.issues)
    assert len(reg.generations(a[0].contract_id)) == 2


def test_underlying_close_and_negative_close() -> None:
    rows = [
        {
            "secid": 1001,
            "date": date(2023, 3, 15),
            "close": 395.52,
            "low": 391.0,
            "high": 396.1,
            "cfadj": 1.0,
        },
        {
            "secid": 1001,
            "date": date(2023, 3, 16),
            "close": -396.0,
            "low": -395.98,
            "high": -396.02,
            "cfadj": 1.0,
        },
    ]
    u1, u2 = normalize_security_prices(rows, ticker_by_secid=TICKERS, calendar=CAL, **SAMPLE)
    assert u1.last == 395.52
    assert u1.quote_ts == CAL.close_utc(date(2023, 3, 15))  # official close, 16:00 ET
    assert u1.published_ts == CAL.open_utc(date(2023, 3, 16))  # vendor release: next open
    assert u1.source_kind == "quote"
    assert u1.vintage_known is False
    assert u2.last is None
    assert (u2.bid, u2.ask) == (395.98, 396.02)


def test_distributions() -> None:
    rows: list[dict[str, Any]] = [
        {
            "secid": 1001,
            "record_date": date(2023, 3, 20),
            "ex_date": date(2023, 3, 17),
            "amount": 1.506,
            "declare_date": date(2023, 3, 16),
            "payment_date": date(2023, 4, 28),
            "distr_type": "1",
            "cancel_flag": "0",
            "currency": "USD",
            "seq_num": 1,
            "adj_factor": 1.0,
            "frequency": None,
            "approx_flag": None,
        },
        {
            "secid": 1001,
            "record_date": None,
            "ex_date": date(2023, 6, 16),
            "amount": 1.6,
            "declare_date": None,
            "payment_date": None,
            "distr_type": "%",
            "cancel_flag": "0",
            "currency": "USD",
            "seq_num": 1,
            "adj_factor": 1.0,
            "frequency": None,
            "approx_flag": None,
        },
        {
            "secid": 1001,
            "record_date": None,
            "ex_date": date(2023, 9, 15),
            "amount": 1.5,
            "declare_date": date(2023, 9, 14),
            "payment_date": None,
            "distr_type": "1",
            "cancel_flag": "1",
            "currency": "USD",
            "seq_num": 1,
            "adj_factor": 1.0,
            "frequency": None,
            "approx_flag": None,
        },
        {
            "secid": 1001,
            "record_date": None,
            "ex_date": date(2023, 10, 2),
            "amount": 2.0,
            "declare_date": date(2023, 9, 1),
            "payment_date": None,
            "distr_type": "2",
            "cancel_flag": "0",
            "currency": "USD",
            "seq_num": 1,
            "adj_factor": 1.0,
            "frequency": None,
            "approx_flag": None,
        },
    ]
    batch = normalize_distributions(rows, ticker_by_secid=TICKERS, calendar=CAL, **SAMPLE)
    divs, issues = batch.dividends, batch.issues
    (d,) = divs
    assert d.amount == 1.506
    assert d.status == "declared"
    # declared on the 16th with no time of day: usable only from the open of the 17th
    assert d.declaration_ts == CAL.open_utc(date(2023, 3, 17))
    assert d.schedule_published_ts is None
    assert batch.excluded == {
        "cancelled": 1,
        "distribution type 2 (corporate-action review)": 1,
        "projected (vendor estimate)": 1,
    }
    assert any("cancelled" in i for i in issues)
    assert any("corporate-action" in i for i in issues)


def test_zero_curve_requires_an_explicit_unit() -> None:
    rows = [
        {"date": date(2023, 3, 15), "days": 30, "rate": 4.62},
        {"date": date(2023, 3, 15), "days": 365, "rate": 4.71},
    ]
    with pytest.raises(ValueError, match="rate_unit"):
        normalize_zero_curve(rows, calendar=CAL, rate_unit="guess", **SAMPLE)
    r = normalize_zero_curve(rows, calendar=CAL, rate_unit="percent", **SAMPLE)
    assert r[0].tenor_years == 30 / 365
    assert r[0].rate_cc == pytest.approx(0.0462)
    assert r[0].published_ts == CAL.open_utc(date(2023, 3, 16))
    assert "vendor-constructed" in r[0].source


def test_vendor_analytics_are_kept_apart(tmp_path: Path) -> None:
    fw = normalize_vendor_analytics(
        "forward_price",
        [
            {
                "secid": 2002,
                "date": date(2023, 3, 15),
                "expiration": date(2023, 4, 21),
                "amsettlement": 1,
                "forwardprice": 3912.5,
            }
        ],
        ticker_by_secid=TICKERS,
        calendar=CAL,
        **SAMPLE,
    )
    vs = normalize_vendor_analytics(
        "volatility_surface",
        [
            {
                "secid": 2002,
                "date": date(2023, 3, 15),
                "days": 30,
                "delta": 50,
                "cp_flag": "C",
                "impl_volatility": 0.21,
                "dispersion": 0.01,
            }
        ],
        ticker_by_secid=TICKERS,
        calendar=CAL,
        **SAMPLE,
    )
    assert fw[0].key == "exp=2023-04-21;am=1"
    assert fw[0].calculated_by == "OptionMetrics"
    assert vs[0].kind == "volatility_surface_iv"
    st = ParquetStore(tmp_path, load_registry(ROOT / "data" / "licences.toml"))
    (w,) = st.write("vendor_analytics", fw + vs)
    assert w.written == 2
    # the WRDS terms permit local research and derived publication, never committing or
    # redistributing rows (Phase 5 review: dataset terms in the register, see licences.toml)
    reg = load_registry(ROOT / "data" / "licences.toml")
    for purpose in (Purpose.COMMIT_TO_GIT, Purpose.REDISTRIBUTE):
        with pytest.raises(LicenceError, match="not permitted"):
            require_use(reg, "wrds_optionmetrics_ivydb", purpose)


def test_column_check_and_secid_candidates() -> None:
    assert check_columns("zero_curve", ["date", "days", "rate"]) == []
    assert check_columns("zero_curve", ["date", "rate"]) == ["days"]
    names = [
        {
            "secid": 1001,
            "effect_date": date(1993, 1, 29),
            "ticker": "SPY",
            "issuer": "SPDR S&P 500 ETF TRUST",
            "cusip": "78462F10",
        },
        {
            "secid": 2002,
            "effect_date": date(1990, 1, 2),
            "ticker": "SPX",
            "issuer": "S&P 500 INDEX",
            "cusip": "64881510",
        },
    ]
    c = secid_candidates(names, ["SPY", "SPX", "XSP"])
    assert [r["secid"] for r in c["SPY"]] == [1001]
    assert c["XSP"] == []  # nothing is chosen for the user
