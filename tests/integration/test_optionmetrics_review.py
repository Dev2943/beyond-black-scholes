"""Phase 5 corrective review of the OptionMetrics adapter (hand-written rows; values invented).

Each test pins a defect that was reproduced on the previous code before it was fixed (output in
docs/phase5/review/reproductions.md): the Option_Info and Distribution mappings the user's WRDS
discovery rejected, defaulted flags, unchecked symbol/field consistency, duplicate rows,
colliding dividend ids, and availability taken from observation time. The WRDS column lists
below are the schema metadata the user's ``discover`` run printed (no data rows)."""

from __future__ import annotations

from datetime import date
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
    option_info_by_secid,
)
from amopt.data.adapters.protocol import PRODUCTS
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry
from amopt.data.pit import PITStore
from amopt.data.pit_bridge import quote_records, underlying_record
from amopt.data.schema import Provenance

pytestmark = pytest.mark.integration
CAL = TradingCalendar()
SAMPLE: dict[str, Any] = {"dataset_id": "sample_fixtures", "provenance": Provenance.SAMPLE}
WRDS_OPINFD = ["secid", "div_convention", "exercise_style", "am_set_flag"]
WRDS_DISTRD = [
    "secid", "record_date", "seq_num", "ex_date", "amount", "adj_factor", "declare_date",
    "payment_date", "link_secid", "distr_type", "frequency", "currency", "approx_flag",
    "cancel_flag", "liquid_flag",
]  # fmt: skip
TICK = {1: "SPY", 2: "SPX", 3: "XSP"}  # invented secids
INFO = {1: OptionInfo(1, "A", None, None), 2: OptionInfo(2, "E", None, "1"),
        3: OptionInfo(3, "E", None, None)}  # fmt: skip


def row(**kw: Any) -> dict[str, Any]:
    r: dict[str, Any] = {
        "secid": 2, "date": date(2023, 3, 15), "symbol": "SPX 230421C4000000",
        "exdate": date(2023, 4, 21), "cp_flag": "C", "strike_price": 4000000, "best_bid": 1.0,
        "best_offer": 1.1, "volume": 3, "open_interest": 7, "impl_volatility": 0.2,
        "delta": 0.5, "optionid": 7, "contract_size": 100, "ss_flag": "0",
        "am_settlement": 1, "expiry_indicator": None, "last_date": None,
    }  # fmt: skip
    r.update(kw)
    return r


def run(
    rows: list[dict[str, Any]], info: dict[int, OptionInfo] | None = None
) -> OptionMetricsBatch:
    return normalize_option_prices(
        rows, ticker_by_secid=TICK, info_by_secid=INFO if info is None else info, calendar=CAL,
        registry=ContractRegistry(), idmap=OptionIdMap(), **SAMPLE,
    )  # fmt: skip


def test_mappings_match_the_users_wrds_schema() -> None:
    """D1/D2: discovery rejected opinfd (no optionid) and distrd (record_d)."""
    assert check_columns("option_info", WRDS_OPINFD) == []
    assert check_columns("distribution", WRDS_DISTRD) == []


def test_option_info_is_security_level_with_checked_cardinality() -> None:
    raw = [
        {"secid": 1, "div_convention": "x", "exercise_style": "A", "am_set_flag": "0"},
        {"secid": 1, "div_convention": "x", "exercise_style": "A", "am_set_flag": "0"},  # dup
        {"secid": 2, "div_convention": "x", "exercise_style": "E", "am_set_flag": "1"},
        {"secid": 2, "div_convention": "x", "exercise_style": "A", "am_set_flag": "1"},  # clash
        {"secid": 9, "div_convention": "x", "exercise_style": "E", "am_set_flag": "0"},
    ]
    info, counts = option_info_by_secid(raw, [1, 2, 3])
    assert set(info) == {1}  # 2 ambiguous, 3 missing: neither is guessed
    assert counts == {
        "option_info ambiguous for a universe secid": 1,
        "option_info exact duplicate rows": 1,
        "option_info missing for a universe secid": 1,
        "option_info rows outside the universe": 1,
    }
    b = run([row()], info)
    assert b.quotes == []
    assert b.excluded == {"no unambiguous Option_Info row for the secid": 1}


def test_settlement_comes_from_the_series_and_is_never_defaulted() -> None:
    """D3: a null am_settlement on SPXW used to become PM. SPX (AM) and SPXW (PM) share a secid
    whose security-level am_set_flag cannot classify both; XSP is listed AM and PM."""
    ok = run([
        row(),  # SPX AM
        row(symbol="SPXW 230421C4000000", am_settlement=0, optionid=8),  # SPXW PM
        row(secid=3, symbol="XSP 230421C400000", strike_price=400000, am_settlement=1, optionid=9),
        row(secid=3, symbol="XSP 230421P400000", cp_flag="P", strike_price=400000,
            am_settlement=0, optionid=10),
    ])  # fmt: skip
    got = {(q.root, q.right.value): q.settle_timing for q in ok.quotes}
    assert got == {("SPX", "C"): "AM", ("SPXW", "C"): "PM", ("XSP", "C"): "AM", ("XSP", "P"): "PM"}
    assert PRODUCTS["XSP"].timings() == ("AM", "PM")
    bad = run([
        row(symbol="SPXW 230421C4000000", am_settlement=None, optionid=11),
        row(symbol="SPXW 230421C4000000", am_settlement=1, optionid=12),  # SPXW is PM
        row(am_settlement=0, optionid=13),  # SPX is AM
        row(am_settlement="Y", optionid=14),
        row(symbol="SPXPM 230421C4000000", optionid=15),  # root not in the product table
    ])  # fmt: skip
    assert bad.quotes == []
    assert bad.excluded == {
        "AM/PM settlement contradicts the product table": 2,
        "am_settlement missing or unrecognised": 2,
        "root SPXPM not in the product table": 1,
    }


def test_flags_and_fields_are_never_defaulted() -> None:
    """D4: a null ss_flag used to be read as standard."""
    b = run([
        row(ss_flag=None, optionid=1),
        row(ss_flag="Q", optionid=2),
        row(cp_flag=None, optionid=3),
        row(contract_size=None, optionid=4),
        row(optionid=None),
        row(best_bid=-99.99, optionid=5),
        row(secid=1, symbol="SPY 230421C400000", strike_price=400000, optionid=6),  # no info
    ], {**INFO, 1: OptionInfo(1, "?", None, None)})  # fmt: skip
    assert b.quotes == []
    assert b.excluded == {
        "contract_size missing or non-positive": 1,
        "cp_flag unrecognised": 1,
        "exercise style unknown in Option_Info": 1,
        "negative best_bid or best_offer": 1,
        "optionid missing": 1,
        "ss_flag missing or unrecognised": 2,
    }


def test_symbol_must_agree_with_its_fields() -> None:
    """D5/D6: strike and right that disagree with the symbol used to be accepted. The strike
    check is the x1000 scaling convention, applied to every row."""
    b = run([
        row(strike_price=4100000, optionid=1),
        row(cp_flag="P", optionid=2),
        row(exdate=date(2023, 4, 20), optionid=3),
        row(strike_price=4000, optionid=4),  # scaling off by 1000
        row(symbol="SPX 230230C4000000", optionid=5),  # invalid date in the symbol
    ])  # fmt: skip
    assert b.quotes == []
    assert b.excluded == {
        "symbol expiry differs from exdate": 1,
        "symbol right differs from cp_flag": 1,
        "symbol strike differs from strike_price (x1000 convention)": 2,
        "unparseable symbol": 1,
    }


def test_duplicate_optionid_date_rows_are_excluded() -> None:
    """D7: two rows for one (optionid, date) with different bids were both kept."""
    b = run([row(), row(best_bid=0.9), row(optionid=8, date=date(2023, 3, 16))])
    assert len(b.quotes) == 1
    assert b.excluded == {"duplicate (optionid, date) rows": 2}


def test_several_distributions_on_one_ex_date_keep_distinct_ids() -> None:
    """D8: two distributions on one ex-date shared one id."""
    base = {
        "secid": 1, "record_date": date(2023, 3, 20), "seq_num": 1, "ex_date": date(2023, 3, 17),
        "amount": 1.5, "adj_factor": 1.0, "declare_date": date(2023, 3, 1),
        "payment_date": date(2023, 4, 28), "distr_type": "1", "frequency": None,
        "currency": "USD", "approx_flag": None, "cancel_flag": "0",
    }  # fmt: skip
    b = normalize_distributions(
        [base, dict(base, seq_num=2, distr_type="5", amount=0.2),
         dict(base, seq_num=3, approx_flag="1"), dict(base, seq_num=4, currency="CAD")],
        ticker_by_secid=TICK, calendar=CAL, **SAMPLE,
    )  # fmt: skip
    assert len({d.dividend_id for d in b.dividends}) == 2
    assert b.excluded == {"approx_flag set (meaning unconfirmed)": 1, "currency not USD": 1}
    assert all(d.vintage_known is False for d in b.dividends)


def test_vendor_rows_are_not_available_at_their_observation_time() -> None:
    """P1-P4: the 15:59 quote record used to be available at 15:59; open interest was
    available before the row carrying it; the corrected vintage was not flagged."""
    (q,) = run([row()]).quotes
    (u,) = normalize_security_prices(
        [{"secid": 2, "date": date(2023, 3, 15), "close": 3891.9, "low": 3860.0,
          "high": 3900.0, "cfadj": 1.0}],
        ticker_by_secid=TICK, calendar=CAL, **SAMPLE,
    )  # fmt: skip
    assert u.source_kind == "index_value"
    recs = [*quote_records(q, CAL), underlying_record(u)]
    store = PITStore(recs)
    origin_1559 = q.quote_ts  # a 15:59 prediction origin on the quote date
    assert u.quote_ts > origin_1559  # the 16:00 close is after a 15:59 origin in any case
    assert store.view(origin_1559, allow_unknown_vintage=True).records() == []
    next_open = CAL.open_utc(date(2023, 3, 16))
    by_kind = {r.kind: r for r in recs}
    assert by_kind["open_interest"].available_ts == next_open  # not the quote date's open
    assert all(r.available_ts == next_open for r in recs)
    assert all(r.vintage_known is False for r in recs)
    assert store.view(next_open).records() == []  # corrected vintage needs an explicit opt-in
    seen = store.view(next_open, allow_unknown_vintage=True)
    assert {r.kind for r in seen.records()} == {"quote", "open_interest", "vendor_iv"}
    assert seen.vintage_unknown
