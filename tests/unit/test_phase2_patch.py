"""Phase 2 corrective patch (review of PR #4 at e91bf96).

1. No-arbitrage bounds consistent with capped cash dividends (reviewer reproduction and
   variants): screening bounds are valid for every sigma; model bounds bracket the model price.
2. Failed or non-finite engines never become synthetic truth or harness references.
3. FD: the no-exercise identity (with provenance) and the "auto" time grid (ADR-0018).
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import (
    CashDividend,
    ContractPrice,
    MarketState,
    PricingStatus,
    VanillaContract,
)
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.validation import harness, synthetic
from amopt.validation.bounds import model_bounds, pv_stock_range, screening_bounds
from amopt.validation.model_a_reference import european_model_a
from amopt.validation.synthetic import (
    NoiseSpec,
    QuoteFlag,
    ScenarioSpec,
    TruthUnavailableError,
    generate_chain,
    screen_quote,
)

pytestmark = pytest.mark.unit

NO_DEFECTS = NoiseSpec(
    p_missing=0, p_stale=0, p_crossed=0, p_negative_bid=0, p_below_bound=0, p_nonfinite=0
)


# ---------------------------------------------------------------- 1. bounds
def test_reviewer_reproduction_is_no_longer_rejected() -> None:
    """S = K = 20, T = 1, r = 3%, sigma = 50%, q = 0, D = 15 at t = 0.5, European put, seed 11,
    PDE 800 x 800, no injected defects. Phase 2 rejected the quote (bound 14.1856 > ask 14.17)."""
    spec = ScenarioSpec(
        seed=11,
        spot=20.0,
        rate=0.03,
        dividend_yield=0.0,
        volatility=0.5,
        cash_dividends=((0.5, 15.0),),
        strikes_rel=(1.0,),
        expiries=(1.0,),
        rights=("put",),
        exercises=("european",),
        noise=NO_DEFECTS,
        fd_space_steps=800,
        fd_time_steps=800,
    )
    q = generate_chain(spec).quotes[0]
    assert q.truth.value == pytest.approx(13.967998642292422, abs=1e-12)
    assert (q.bid, q.ask) == (13.85, 14.17)
    assert q.flag is QuoteFlag.VALID
    assert q.screen_flag is QuoteFlag.VALID
    assert not q.natural_violation
    assert q.lower_bound <= q.truth.value <= q.upper_bound
    assert q.model_lower_bound <= q.truth.value <= q.model_upper_bound
    assert q.lower_bound < 14.17  # the old, fully-paid bound was 14.185589765...


CASES = [
    # (right, exercise, S, K, T, r, q, sigma, dividends)
    ("put", "european", 20.0, 20.0, 1.0, 0.03, 0.0, 0.5, ((0.5, 15.0),)),  # reproduction
    ("put", "european", 5.0, 20.0, 1.0, 0.03, 0.0, 0.6, ((0.5, 10.0),)),  # low spot, D > S
    ("put", "american", 5.0, 20.0, 1.0, 0.03, 0.0, 0.6, ((0.5, 10.0),)),
    ("call", "european", 100.0, 90.0, 2.0, 0.04, 0.0, 0.3, ((0.3, 20.0), (1.2, 30.0))),  # large
    ("call", "american", 100.0, 90.0, 2.0, 0.04, 0.0, 0.3, ((0.3, 20.0), (1.2, 30.0))),
    ("put", "european", 100.0, 110.0, 1.5, 0.02, 0.03, 0.25, ((0.4, 3.0), (0.9, 3.0))),  # q + D
    ("call", "european", 100.0, 100.0, 1.5, 0.02, 0.03, 0.25, ((0.4, 3.0), (0.9, 3.0))),
    ("put", "european", 100.0, 100.0, 2.0, -0.02, 0.01, 0.3, ((0.7, 5.0),)),  # negative rate
    ("call", "american", 100.0, 100.0, 2.0, -0.02, -0.04, 0.3, ((0.7, 5.0),)),
    ("put", "american", 100.0, 100.0, 2.0, -0.02, 0.01, 0.3, ((0.7, 5.0),)),
    ("put", "european", 3.0, 10.0, 1.0, 0.05, 0.0, 0.8, ((0.2, 2.0), (0.4, 2.0), (0.6, 2.0))),
]


def _model_price(
    right: str,
    ex: str,
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    v: float,
    divs: tuple[tuple[float, float], ...],
) -> float:
    if ex == "european":
        return european_model_a(S, K, T, r, q, v, list(divs), right == "call")
    cash = tuple(CashDividend(t, d) for t, d in divs)
    res = FDEngine(FDConfig(space_steps=800, time_steps=800)).price(
        VanillaContract.of(right, ex, K, T), MarketState(S, r, q, v, cash)
    )
    assert res.status is PricingStatus.OK
    return res.value


@pytest.mark.parametrize("case", CASES)
def test_bounds_bracket_model_price(case: tuple[Any, ...]) -> None:
    right, ex, S, K, T, r, q, v, divs = case
    price = _model_price(right, ex, S, K, T, r, q, v, divs)
    sb = screening_bounds(right, ex, S, K, T, r, q, divs)
    mb = model_bounds(right, ex, S, K, T, r, q, v, divs)
    tol = 2e-3 * max(1.0, price) if ex == "american" else 1e-9 * max(1.0, price)
    assert sb.lower - tol <= price <= sb.upper + tol
    assert mb.lower - tol <= price <= mb.upper + tol
    assert sb.lower <= mb.lower + 1e-12  # the model bound is at least as tight
    assert mb.upper <= sb.upper + 1e-12


@pytest.mark.parametrize("sigma", [0.05, 0.3, 1.0, 2.5])
def test_screening_bounds_hold_for_every_sigma(sigma: float) -> None:
    """Model-free given the payment rule: valid whatever sigma generated the price."""
    for right, ex, S, K, T, r, q, _, divs in CASES:
        if ex != "european":
            continue
        price = european_model_a(S, K, T, r, q, sigma, list(divs), right == "call")
        sb = screening_bounds(right, ex, S, K, T, r, q, divs)
        assert sb.lower - 1e-9 <= price <= sb.upper + 1e-9


def test_pv_stock_range_accounts_for_yield_after_payment() -> None:
    lo, hi = pv_stock_range(100.0, 1.0, 0.05, 0.04, [(0.5, 10.0)])
    assert hi == pytest.approx(100.0 * math.exp(-0.04))
    assert lo == pytest.approx(hi - 10.0 * math.exp(-0.05 * 0.5 - 0.04 * 0.5))
    assert pv_stock_range(5.0, 1.0, 0.0, 0.0, [(0.5, 10.0)])[0] == 0.0  # cap: never negative


def test_upper_bound_screen_and_injection() -> None:
    assert screen_quote(1.0, 2.0, 0.0, 0.01, 1.5) is QuoteFlag.VALID
    assert screen_quote(1.6, 1.7, 0.0, 0.01, 1.5) is QuoteFlag.ABOVE_BOUND
    noise = NoiseSpec(
        p_missing=0,
        p_stale=0,
        p_crossed=0,
        p_negative_bid=0,
        p_below_bound=0,
        p_nonfinite=0,
        p_above_bound=0.5,
    )
    ch = generate_chain(
        ScenarioSpec(
            seed=4, noise=noise, exercises=("european",), fd_space_steps=200, fd_time_steps=200
        )
    )
    above = [q for q in ch.quotes if q.flag is QuoteFlag.ABOVE_BOUND]
    assert above
    assert all(q.screen_flag is QuoteFlag.ABOVE_BOUND for q in above)


def test_injected_and_natural_violations_are_distinguished() -> None:
    """Deep ITM American puts with a wide noise: some quotes cross the bound with no injection.
    Those are reported as natural violations, not as injected defects."""
    noise = NoiseSpec(
        noise_rel=0.03,
        half_spread_rel=0.0,
        half_spread_min=0.005,
        p_missing=0,
        p_stale=0,
        p_crossed=0,
        p_negative_bid=0,
        p_below_bound=0.2,
        p_nonfinite=0,
    )
    ch = generate_chain(
        ScenarioSpec(
            seed=8,
            noise=noise,
            rights=("put",),
            exercises=("american",),
            strikes_rel=(1.6, 1.8, 2.0),
            expiries=(0.25, 0.5),
            rate=0.08,
            fd_space_steps=200,
            fd_time_steps=200,
            lr_steps=(201, 401),
        )
    )
    nat = [q for q in ch.quotes if q.natural_violation]
    inj = [q for q in ch.quotes if q.flag is QuoteFlag.BELOW_BOUND]
    assert nat, "this configuration is built to produce natural violations"
    assert all(q.flag is QuoteFlag.VALID for q in nat)
    assert all(q.screen_flag is QuoteFlag.BELOW_BOUND for q in inj)
    assert {q.quote_id for q in nat} == set(ch.manifest["natural_violations"])
    assert ch.manifest["truth_outside_bounds"] == []


# ---------------------------------------------------------------- 2. failed engines
def _failing(status: PricingStatus, value: float) -> Any:
    class Eng:
        name = "fake"

        def __init__(self, *a: Any, **k: Any) -> None:
            pass

        def price(self, c: VanillaContract, s: MarketState) -> ContractPrice:
            return ContractPrice(value, status, "fake", c, s)

    return Eng


def test_failed_secondary_is_recorded_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(synthetic, "LREngine", _failing(PricingStatus.NUMERICAL_FAILURE, 1.0))
    ch = generate_chain(
        ScenarioSpec(
            seed=2,
            rights=("put",),
            exercises=("american",),
            strikes_rel=(1.0,),
            expiries=(0.5,),
            fd_space_steps=200,
            fd_time_steps=200,
        )
    )
    t = ch.quotes[0].truth
    assert t.secondary_value is None
    assert t.secondary_failure is not None
    assert "NUMERICAL_FAILURE" in t.secondary_failure
    assert synthetic.reference_for(ch.quotes[0], "fd_bsm")[2] is False


def test_nonfinite_secondary_is_recorded_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(synthetic, "LREngine", _failing(PricingStatus.OK, math.nan))
    ch = generate_chain(
        ScenarioSpec(
            seed=2,
            rights=("put",),
            exercises=("american",),
            strikes_rel=(1.0,),
            expiries=(0.5,),
            fd_space_steps=200,
            fd_time_steps=200,
        )
    )
    assert ch.quotes[0].truth.secondary_value is None
    assert "non-finite" in str(ch.quotes[0].truth.secondary_failure)


def test_failed_primary_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(synthetic, "FDEngine", _failing(PricingStatus.OK, math.inf))
    with pytest.raises(TruthUnavailableError):
        generate_chain(
            ScenarioSpec(
                seed=2,
                rights=("put",),
                exercises=("american",),
                strikes_rel=(1.0,),
                expiries=(0.5,),
            )
        )


def test_harness_drops_failed_lattice_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(harness, "LREngine", _failing(PricingStatus.INVALID_LATTICE, math.nan))
    case = harness.make_case("x", "put", "american", 36.0, 40.0, 1.0, 0.06, 0.0, 0.2)
    refs = harness.case_references(case, 200, (201, 401))
    assert len(refs) == 1
    assert refs[0].family == "pde"
    assert "lattice reference unavailable" in refs[0].notes
    _, independent = harness.pick_reference(refs, "pde")
    assert independent is False


def test_harness_rejects_failed_pde_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(harness, "FDEngine", _failing(PricingStatus.OK, math.nan))
    case = harness.make_case("x", "put", "american", 36.0, 40.0, 1.0, 0.06, 0.0, 0.2)
    with pytest.raises(harness.ReferenceUnavailableError):
        harness.case_references(case, 200, (201, 401))


# ---------------------------------------------------------------- 3. FD decisions
def test_identity_case_has_provenance_and_status_retained_without_it() -> None:
    """Harness case p37 (deep ITM call, r = q = 0): graded LCP reaches NOT_CONVERGED at 800
    steps. The status is retained on the LCP path; the identity path prices it exactly."""
    c = VanillaContract.of("call", "american", 100.0, 0.25)
    m = MarketState(160.0, 0.0, 0.0, 0.05)
    lcp = FDEngine(
        FDConfig(space_steps=800, time_steps=800, time_grid="graded", no_exercise_identity=False)
    ).price(c, m)
    assert lcp.status is PricingStatus.NOT_CONVERGED
    ident = FDEngine(FDConfig(space_steps=800, time_steps=800, time_grid="graded")).price(c, m)
    assert ident.status is PricingStatus.OK
    assert ident.diagnostics["exercise_policy"] == "no_early_exercise_identity"
    assert ident.diagnostics["early_exercise_premium"] == 0.0
    assert ident.contract == c
    exact = float(bsm_price(160.0, 100.0, 0.25, 0.0, 0.0, 0.05, is_call=True).price)
    assert abs(ident.value - exact) < 1e-7  # European FD discretisation error (measured 5e-9)


def test_identity_not_used_where_exercise_can_be_optimal() -> None:
    for right, r, q in (("put", 0.05, 0.0), ("call", 0.03, 0.08), ("put", -0.02, -0.06)):
        res = FDEngine(FDConfig(space_steps=300, time_steps=300)).price(
            VanillaContract.of(right, "american", 100.0, 1.0), MarketState(100.0, r, q, 0.25)
        )
        assert "exercise_policy" not in res.diagnostics
    cash = MarketState(100.0, 0.05, 0.0, 0.25, (CashDividend(0.5, 2.0),))
    res = FDEngine(FDConfig(space_steps=300, time_steps=300)).price(
        VanillaContract.of("call", "american", 100.0, 1.0), cash
    )
    assert "exercise_policy" not in res.diagnostics


@pytest.mark.parametrize(
    ("ex", "cash", "steps", "expected"),
    [
        ("american", (), 800, "graded"),
        ("american", (), 100, "uniform"),  # coarse: graded gamma erratic (T-6)
        ("american", ((0.5, 2.0),), 800, "uniform"),  # discrete dividends: not validated
        ("european", (), 800, "uniform"),
    ],
)
def test_auto_time_grid_resolution(
    ex: str, cash: tuple[tuple[float, float], ...], steps: int, expected: str
) -> None:
    m = MarketState(36.0, 0.06, 0.0, 0.2, tuple(CashDividend(t, d) for t, d in cash))
    res = FDEngine(FDConfig(space_steps=steps, time_steps=steps)).price(
        VanillaContract.of("put", ex, 40.0, 1.0), m
    )
    assert res.diagnostics["time_grid"] == expected
    assert res.diagnostics["time_grid_requested"] == "auto"
    explicit = FDEngine(FDConfig(space_steps=steps, time_steps=steps, time_grid=expected)).price(
        VanillaContract.of("put", ex, 40.0, 1.0), m
    )
    assert res.value == explicit.value


def test_explicit_uniform_reproduces_pre_patch_default() -> None:
    """Pre-patch default (uniform, LCP) values at 800 x 800, computed from commit e91bf96 before
    the patch: reproduced with time_grid="uniform" (and, for the no-exercise call,
    no_exercise_identity=False). Bit-identical on the machine that recorded them; across
    interpreters the last bit can differ (CI: Python 3.13 gave ...583 vs ...584, R-2-11), so the
    comparison allows 1e-12 relative (ADR-0005 determinism scope)."""

    def same(a: float, b: float) -> bool:
        return abs(a - b) <= 1e-12 * abs(b)

    put = FDEngine(FDConfig(time_grid="uniform")).price(
        VanillaContract.of("put", "american", 40.0, 1.0), MarketState(36.0, 0.06, 0.0, 0.2)
    )
    assert same(put.value, 4.486498627555584)
    call = FDEngine(FDConfig(time_grid="uniform", no_exercise_identity=False, greeks=True)).price(
        VanillaContract.of("call", "american", 100.0, 1.0), MarketState(100.0, 0.05, 0.0, 0.25)
    )
    assert same(call.value, 12.335540884911905)
    assert call.greeks is not None
    assert same(call.greeks.theta, -7.250778176537409)


# ---------------------------------------------------------------- review 2, finding 4
def test_negative_yield_american_call_upper_bound() -> None:
    """Reviewer reproduction: S = 100, K = 1, T = 1, r = 0, q = -0.1, American call. Before the
    fix the screening bounds were [109.517, 100] (upper below lower and below the European
    price). The upper bound is now S max(1, e^{-qT})."""
    sb = screening_bounds("call", "american", 100.0, 1.0, 1.0, 0.0, -0.1)
    eu = european_model_a(100.0, 1.0, 1.0, 0.0, -0.1, 0.2, [], True)
    assert sb.lower <= sb.upper
    assert sb.lower - 1e-9 <= eu <= sb.upper + 1e-9
    assert sb.upper == pytest.approx(100.0 * math.exp(0.1))
    am = FDEngine(FDConfig(space_steps=800, time_steps=800)).price(
        VanillaContract.of("call", "american", 1.0, 1.0), MarketState(100.0, 0.0, -0.1, 0.2)
    )
    assert sb.lower - 1e-6 <= am.value <= sb.upper + 1e-6


@pytest.mark.parametrize("q", [0.0, 0.02, 0.08])
def test_nonnegative_yield_call_upper_bound_unchanged(q: float) -> None:
    assert screening_bounds("call", "american", 100.0, 90.0, 2.0, 0.03, q).upper == 100.0


@pytest.mark.parametrize(("r", "q"), [(0.0, -0.1), (-0.02, -0.05), (0.03, -0.02), (-0.03, 0.01)])
def test_negative_carry_bounds_bracket_prices(r: float, q: float) -> None:
    for right in ("call", "put"):
        for S, K in ((100.0, 1.0), (100.0, 100.0), (60.0, 100.0), (150.0, 100.0)):
            sb = screening_bounds(right, "american", S, K, 1.5, r, q)
            res = FDEngine(FDConfig(space_steps=600, time_steps=600)).price(
                VanillaContract.of(right, "american", K, 1.5), MarketState(S, r, q, 0.3)
            )
            assert res.status is PricingStatus.OK
            tol = 2e-3 * max(1.0, res.value)
            assert sb.lower - tol <= res.value <= sb.upper + tol, (right, S, K, r, q)
