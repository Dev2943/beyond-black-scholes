"""Phase 4: schema validation, OCC symbology and persistent contract identifiers."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from _phase4 import T0, quote, terms

from amopt.data.contracts import ContractRegistry, contract_id_for, format_occ, parse_occ
from amopt.data.corporate_actions import adjusted_terms, apply_action, position_factor
from amopt.data.schema import (
    AvailabilityPolicy,
    CorporateActionRow,
    DividendRow,
    Provenance,
    Right,
    SchemaError,
    from_row,
    to_row,
)

pytestmark = pytest.mark.unit


# ------------------------------------------------------------------ OCC symbology
@pytest.mark.parametrize(
    ("root", "exp", "right", "strike", "sym"),
    [
        ("SPY", date(2027, 12, 17), Right.CALL, 600.0, "SPY   271217C00600000"),
        ("SPXW", date(2027, 1, 15), Right.PUT, 5975.0, "SPXW  270115P05975000"),
        ("XSP", date(2027, 3, 19), Right.CALL, 597.5, "XSP   270319C00597500"),
        ("SPY1", date(2027, 1, 15), Right.PUT, 33.333, "SPY1  270115P00033333"),
    ],
)
def test_occ_symbol_round_trip(root: str, exp: date, right: Right, strike: float, sym: str) -> None:
    assert format_occ(root, exp, right, strike) == sym
    for form in (sym, sym.replace(" ", ""), "O:" + sym.replace(" ", "")):
        assert parse_occ(form) == (root, exp, right, strike)


@pytest.mark.parametrize(
    "bad", ["SPY", "SPY271317C00600000", "SPY270115X00600000", "TOOLONGROOT270115C006"]
)
def test_bad_occ_symbols_are_refused(bad: str) -> None:
    with pytest.raises(SchemaError):
        parse_occ(bad)


def test_occ_refuses_unrepresentable_strikes() -> None:
    with pytest.raises(SchemaError):
        format_occ("SPY", date(2027, 1, 15), Right.CALL, 600.0005)
    with pytest.raises(SchemaError):
        format_occ("SEVENCH", date(2027, 1, 15), Right.CALL, 600.0)


# ------------------------------------------------------------------ schema invariants
def test_terms_validation() -> None:
    with pytest.raises(SchemaError):
        terms(strike=0.0)
    with pytest.raises(SchemaError):
        terms(root="")
    with pytest.raises(SchemaError):
        replace(terms(), settle_timing="XX")
    with pytest.raises(SchemaError):
        terms(strike=600.0004)


def test_quote_clocks_must_be_utc_aware() -> None:
    with pytest.raises(SchemaError):
        quote(quote_ts=datetime(2026, 12, 21, 20, 45))
    with pytest.raises(SchemaError):
        quote(quote_ts=datetime(2026, 12, 21, 15, 45, tzinfo=timezone(timedelta(hours=-5))))
    with pytest.raises(SchemaError):
        quote(revised_ts=T0)  # a correction needs supersedes too
    with pytest.raises(SchemaError):
        quote(bid=float("nan"))
    with pytest.raises(SchemaError):
        quote(open_interest=-1)


def test_row_round_trip() -> None:
    q = quote(revised_ts=T0 + timedelta(hours=1), supersedes="s0:c_x")
    assert from_row("option_quotes", to_row(q)) == q
    assert to_row(q)["provenance"] == "sample"


def test_dividend_rows_keep_schedule_and_amount_apart() -> None:
    pub = datetime(2026, 1, 2, 14, 30, tzinfo=UTC)
    with pytest.raises(SchemaError):  # a scheduled dividend has no amount yet
        DividendRow("d", Provenance.SAMPLE, "x", "SPY", "regular", "scheduled", 1.9, "USD",
                    date(2026, 3, 20), None, None, pub, None, "s")  # fmt: skip
    with pytest.raises(SchemaError):  # declared needs the declaration time
        DividendRow("d", Provenance.SAMPLE, "x", "SPY", "regular", "declared", 1.9, "USD",
                    date(2026, 3, 20), None, None, pub, None, "s")  # fmt: skip


def test_availability_policy() -> None:
    ev, got = T0, T0 + timedelta(minutes=17)
    assert AvailabilityPolicy("forward").published(ev, got) == got
    assert AvailabilityPolicy("public_plus_delay", timedelta(minutes=15)).published(ev, got) == (
        ev + timedelta(minutes=15)
    )
    with pytest.raises(SchemaError):
        AvailabilityPolicy("whenever")


# ------------------------------------------------------------------ persistent ids
def test_contract_id_is_deterministic_and_provider_independent() -> None:
    a, b = ContractRegistry(), ContractRegistry()
    d = date(2026, 12, 21)
    assert a.resolve(terms(), d) == b.resolve(terms(), d) == contract_id_for(terms())
    assert a.resolve(terms(), d) != a.resolve(terms(right=Right.PUT), d)


def split(ratio_new: float, ratio_old: float, **kw: object) -> CorporateActionRow:
    return CorporateActionRow("sample_fixtures", Provenance.SAMPLE, "ca1", "SPY", "split",
                              date(2027, 1, 4), T0, ratio_new, ratio_old, **kw)  # type: ignore[arg-type]  # fmt: skip


def test_whole_split_keeps_the_id_through_the_adjustment(tmp_path: Path) -> None:
    reg = ContractRegistry()
    old = terms(600.0)
    cid = reg.resolve(old, date(2026, 12, 21))
    a = split(2, 1)
    gens = apply_action(reg, a, [cid])
    assert len(gens) == 1
    assert gens[0].terms.strike == 300.0
    assert not gens[0].terms.adjusted
    assert position_factor(a) == 2.0
    after = date(2027, 1, 5)
    assert reg.resolve(terms(300.0), after) == cid  # the vendor now quotes the 300 strike
    assert reg.resolve(old, date(2026, 12, 31)) == cid  # history still resolves
    with pytest.raises(SchemaError):  # pre-split terms quoted after the effective date
        reg.resolve(old, after)
    reg.save(tmp_path / "reg.jsonl")
    again = ContractRegistry.load(tmp_path / "reg.jsonl")
    assert again.resolve(terms(300.0), after) == cid
    assert [g.terms.strike for g in again.generations(cid)] == [600.0, 300.0]


def test_fungible_series_after_a_split_share_one_id() -> None:
    reg = ContractRegistry()
    d0 = date(2026, 12, 21)
    standard_150 = reg.resolve(terms(150.0), d0)  # an existing standard series
    old_300 = reg.resolve(terms(300.0), d0)
    apply_action(reg, split(2, 1), [old_300])
    assert reg.alias(old_300) == standard_150
    assert reg.resolve(terms(150.0), date(2027, 1, 5)) == standard_150


def test_non_whole_splits_need_the_occ_memo() -> None:
    with pytest.raises(SchemaError, match="OCC memo"):
        adjusted_terms(terms(600.0), split(3, 2))
    t = adjusted_terms(terms(600.0), split(3, 2, new_root="SPY1", new_deliverable="150 SPY"))
    assert (t.root, t.strike, t.deliverable, t.adjusted) == ("SPY1", 600.0, "150 SPY", True)
    rev = adjusted_terms(terms(600.0), split(1, 4, new_root="SPY2", new_deliverable="25 SPY"))
    assert rev.deliverable == "25 SPY"
    assert rev.adjusted
    sd = CorporateActionRow("sample_fixtures", Provenance.SAMPLE, "ca2", "SPY", "special_dividend",
                            date(2027, 1, 4), T0, cash_amount=5.0, strike_subtract=5.0)  # fmt: skip
    assert adjusted_terms(terms(600.0), sd).strike == 595.0
    with pytest.raises(SchemaError):  # no memo terms: refused, not guessed
        adjusted_terms(terms(600.0), replace(sd, strike_subtract=None))


def test_three_for_one_split_rounds_to_occ_precision() -> None:
    t = adjusted_terms(terms(100.0), split(3, 1))
    assert t.strike == 33.333
    format_occ(t.root, t.expiry, t.right, t.strike)  # representable
