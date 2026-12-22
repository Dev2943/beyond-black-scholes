"""Phase 4 review-3 correction: European parity regressions are never pooled across instruments,
roots, contract specifications, settlement instants, snapshots or provenance.

Before the fix, ``match_panel`` grouped European quotes by expiry date only. The reproduction
(SPXW and XSP chains with the same expiry, exact BSM prices) gave a pooled regression that
reported ``ok=True`` with a forward of 4859, against true forwards of 6008 and 600.8.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import date, timedelta

import pytest

from amopt.data.adapters.protocol import RawSnapshot, build_quote
from amopt.data.calendar import TradingCalendar
from amopt.data.carry import RateCurve, parity_forward
from amopt.data.contracts import ContractRegistry
from amopt.data.dividends import YEAR_SECONDS
from amopt.data.schema import (
    AvailabilityPolicy,
    OptionQuote,
    Provenance,
    RateRow,
    Right,
    UnderlyingQuote,
)
from amopt.pricing.bsm import bsm_price
from amopt.validation.comparative import (
    ParityGroup,
    match_panel,
    parity_fits,
    parity_groups,
    settlement_utc,
)

pytestmark = pytest.mark.integration
CAL = TradingCalendar()
S0 = date(2026, 3, 2)
EXP = date(2026, 3, 20)  # third Friday: standard SPX (AM) and SPXW (PM) both expire
R = 0.04
SNAP = CAL.snapshot_utc(S0)
PROV = Provenance.SYNTHETIC
DS = "synthetic_chains"

# (underlying, root, index level, dividend yield): distinct carry so every group has its own F
SPECS = [
    ("SPX", "SPX", 6000.0, 0.013),
    ("SPX", "SPXW", 6000.0, 0.013),
    ("XSP", "XSP", 600.0, 0.011),
]


def chain(
    und: str, root: str, level: float, q: float, reg: ContractRegistry, snapshot_label: str = "1545"
) -> tuple[list[OptionQuote], float, float]:
    """Exact BSM mids (half-spread 0.005) for 5 strikes x 2 rights; returns (quotes, F, D)."""
    raw = RawSnapshot("synthetic", und, SNAP, SNAP, (), S0, snapshot_label)
    probe = build_quote(
        raw=raw,
        dataset_id=DS,
        provenance=PROV,
        registry=reg,
        policy=AvailabilityPolicy(),
        root=root,
        expiry=EXP,
        right=Right.CALL,
        strike=level,
        vendor_symbol=None,
        bid=1.0,
        ask=1.0,
        bid_size=1,
        ask_size=1,
        last=None,
        volume=1,
        open_interest=1,
        oi_date=None,
        vendor_iv=None,
        vendor_delta=None,
        quote_ts=SNAP,
    )
    T = (settlement_utc(CAL, probe) - SNAP).total_seconds() / YEAR_SECONDS
    out = []
    step = 50.0 if level > 1000 else 5.0
    for i in range(-2, 3):
        K = level + i * step
        for rt in (Right.CALL, Right.PUT):
            p = float(bsm_price(level, K, T, R, q, 0.2, is_call=rt is Right.CALL).price)
            out.append(
                build_quote(
                    raw=raw,
                    dataset_id=DS,
                    provenance=PROV,
                    registry=reg,
                    policy=AvailabilityPolicy(),
                    root=root,
                    expiry=EXP,
                    right=rt,
                    strike=K,
                    vendor_symbol=None,
                    bid=p - 0.005,
                    ask=p + 0.005,
                    bid_size=1,
                    ask_size=1,
                    last=None,
                    volume=1,
                    open_interest=1,
                    oi_date=None,
                    vendor_iv=None,
                    vendor_delta=None,
                    quote_ts=SNAP,
                )
            )
    return out, level * math.exp((R - q) * T), math.exp(-R * T)


@pytest.fixture(scope="module")
def mixed() -> tuple[list[OptionQuote], dict[str, tuple[float, float]]]:
    reg = ContractRegistry()
    quotes: list[OptionQuote] = []
    truth: dict[str, tuple[float, float]] = {}
    for und, root, level, q in SPECS:
        qs, F, D = chain(und, root, level, q, reg)
        quotes += qs
        truth[root] = (F, D)
    return quotes, truth


def test_the_pooled_regression_was_silently_wrong(mixed: tuple) -> None:  # type: ignore[type-arg]
    """The defect: one regression over SPXW and XSP strikes 'succeeds' with a meaningless F."""
    quotes, truth = mixed
    legs = [q for q in quotes if q.root in ("SPXW", "XSP")]
    calls = {q.strike: q for q in legs if q.right is Right.CALL}
    puts = {q.strike: q for q in legs if q.right is Right.PUT}
    ks = sorted(calls)
    pooled = parity_forward(
        "european", 0.05, ks, [calls[k].mid for k in ks], [puts[k].mid for k in ks]
    )
    # depending on the strike layout the pooled fit either fails or "succeeds" with a forward
    # that belongs to neither index (the reproduction above): never a valid estimate
    assert not pooled.ok or all(abs(pooled.forward / F - 1) > 0.1 for F, _ in truth.values())
    # the reproduction's layout (three strikes per index at 95/100/105%)
    three = [q for q in legs if q.strike in (5900.0, 6000.0, 6100.0, 590.0, 600.0, 610.0)]
    c3 = {q.strike: q.mid for q in three if q.right is Right.CALL}
    p3 = {q.strike: q.mid for q in three if q.right is Right.PUT}
    k3 = sorted(c3)
    silent = parity_forward("european", 0.05, k3, [c3[k] for k in k3], [p3[k] for k in k3])
    assert not silent.ok or all(abs(silent.forward / F - 1) > 0.1 for F, _ in truth.values())


def test_each_compatible_group_gets_its_own_forward(mixed: tuple) -> None:  # type: ignore[type-arg]
    quotes, truth = mixed
    groups = parity_groups(CAL, quotes)
    assert sorted(g.control for g in groups) == [
        ("SPX", "SPX", "AM"),
        ("SPX", "SPXW", "PM"),
        ("XSP", "XSP", "PM"),
    ]
    fits = parity_fits(CAL, quotes, [])
    assert len(fits) == 3
    for g, gf in fits.items():
        F, D = truth[g.root]
        assert gf.n_strikes == 5
        assert gf.fit.forward == pytest.approx(F, rel=1e-9)
        assert gf.fit.discount == pytest.approx(D, rel=1e-9)
        assert all(ParityGroup.of(CAL, q) == g for q in groups[g])


def test_am_and_pm_series_with_one_expiry_date_settle_at_different_instants(
    mixed: tuple,  # type: ignore[type-arg]
) -> None:
    quotes, _ = mixed
    am = next(q for q in quotes if q.root == "SPX")
    pm = next(q for q in quotes if q.root == "SPXW")
    assert am.expiry == pm.expiry
    assert settlement_utc(CAL, am) == CAL.open_utc(EXP)
    assert settlement_utc(CAL, pm) == CAL.option_close_utc(EXP, "SPXW", expiring=True)
    assert settlement_utc(CAL, pm) - settlement_utc(CAL, am) == timedelta(hours=6, minutes=30)
    assert ParityGroup.of(CAL, am) != ParityGroup.of(CAL, pm)


def test_incompatible_contracts_cannot_share_a_group(mixed: tuple) -> None:  # type: ignore[type-arg]
    quotes, _ = mixed
    q = next(x for x in quotes if x.root == "SPXW")
    base = ParityGroup.of(CAL, q)
    variants = {
        "provenance": replace(q, provenance=Provenance.OBSERVED),
        "dataset": replace(q, dataset_id="other_vendor"),
        "snapshot": replace(q, snapshot_id="synthetic:synthetic_chains:SPX:2026-03-02:1500"),
        "adjusted deliverable": replace(q, deliverable="cash x 50 SPX", adjusted=True),
        "multiplier": replace(q, multiplier=50.0),
        "underlying": replace(q, underlying="XSP"),
        "settle timing": replace(q, settle_timing="AM"),
    }
    for name, v in variants.items():
        assert ParityGroup.of(CAL, v) != base, name


def test_a_group_never_holds_two_quotes_for_one_contract(mixed: tuple) -> None:  # type: ignore[type-arg]
    quotes, _ = mixed
    q = next(x for x in quotes if x.root == "XSP")
    with pytest.raises(ValueError, match="two quotes for strike"):
        parity_groups(CAL, [*quotes, replace(q, contract_id="c_duplicate")])
    american = replace(q, exercise="american")
    with pytest.raises(ValueError, match="European"):
        parity_groups(CAL, [american])


def test_two_snapshots_of_one_instrument_are_fitted_separately() -> None:
    reg = ContractRegistry()
    a, F, _ = chain("XSP", "XSP", 600.0, 0.011, reg, "1545")
    b, _, _ = chain("XSP", "XSP", 600.0, 0.011, reg, "1500")
    fits = parity_fits(CAL, a + b, [])
    assert len(fits) == 2
    assert all(gf.fit.forward == pytest.approx(F, rel=1e-9) for gf in fits.values())


def test_match_panel_reports_each_european_control_separately(mixed: tuple) -> None:  # type: ignore[type-arg]
    quotes, _ = mixed
    reg = ContractRegistry()
    raw = RawSnapshot("synthetic", "SPY", SNAP, SNAP, (), S0)
    spy = 600.0
    T = (CAL.option_close_utc(EXP, "SPY", expiring=True) - SNAP).total_seconds() / YEAR_SECONDS
    F = spy * math.exp(R * T)
    american = []
    for K in (F * 0.995, F * 1.005):
        K = float(round(K))
        px = float(bsm_price(spy, K, T, R, 0.0, 0.2, is_call=False).price) + 0.05
        american.append(
            build_quote(
                raw=raw,
                dataset_id=DS,
                provenance=PROV,
                registry=reg,
                policy=AvailabilityPolicy(),
                root="SPY",
                expiry=EXP,
                right=Right.PUT,
                strike=K,
                vendor_symbol=None,
                bid=px - 0.01,
                ask=px + 0.01,
                bid_size=1,
                ask_size=1,
                last=None,
                volume=1,
                open_interest=1,
                oi_date=None,
                vendor_iv=None,
                vendor_delta=None,
                quote_ts=SNAP,
            )
        )
    und = [
        UnderlyingQuote(
            DS,
            PROV,
            american[0].snapshot_id,
            "SPY",
            "quote",
            spy - 0.01,
            spy + 0.01,
            None,
            SNAP,
            SNAP,
            SNAP,
            S0,
        )
    ]
    curve = RateCurve.from_rows(
        [
            RateRow(DS, PROV, "flat", S0, t, 4.0, "x", R, CAL.open_utc(S0), "synthetic")
            for t in (1 / 12, 1.0)
        ]
    )
    pairs = match_panel(
        CAL,
        quotes,
        american,
        und,
        {S0: curve},
        lambda q: [],
    )
    groups = parity_groups(CAL, quotes)
    by_id = {q.contract_id: ParityGroup.of(CAL, q) for qs in groups.values() for q in qs}
    controls = {(p.european_underlying, p.european_root, p.european_settle_timing) for p in pairs}
    assert controls == {("SPX", "SPX", "AM"), ("SPX", "SPXW", "PM"), ("XSP", "XSP", "PM")}
    for p in pairs:
        assert by_id[p.european_id].control == (
            p.european_underlying,
            p.european_root,
            p.european_settle_timing,
        )
        assert p.iv_european == pytest.approx(0.2, abs=2e-4)
