"""Phase 4 end to end on synthetic chains: store -> PIT -> Phase 2V leakage suite, contract
targets, the matched European-American panel, and the reproducible quality report.

Everything here is synthetic (provenance ``synthetic``); none of it is evidence about markets.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from amopt.data.audit import build_report, main, render_markdown
from amopt.data.calendar import TradingCalendar
from amopt.data.carry import RateCurve
from amopt.data.dividends import pricing_dividends
from amopt.data.licensing import load_registry
from amopt.data.quality import screen
from amopt.data.schema import OptionQuote, Provenance
from amopt.data.store import ParquetStore
from amopt.validation.comparative import MatchedPair, match_panel, summarize
from amopt.validation.leakage import leakage_suite
from amopt.validation.market_pipeline import (
    MidCarryProbe,
    contract_targets,
    research_store,
    session_eligible,
    session_folds,
)
from amopt.validation.splits import SplitConfig
from amopt.validation.synthetic_chains import SyntheticChainConfig, SyntheticChains, generate

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
CAL = TradingCalendar()
REG = load_registry(ROOT / "data" / "licences.toml")


@pytest.fixture(scope="module")
def syn() -> SyntheticChains:
    return generate(SyntheticChainConfig(n_sessions=10), CAL)


@pytest.fixture(scope="module")
def stored(syn: SyntheticChains, tmp_path_factory: pytest.TempPathFactory) -> ParquetStore:
    st = ParquetStore(tmp_path_factory.mktemp("store"), REG)
    res = screen(syn.quotes, syn.underlyings)
    for table, rows in (("option_quotes", syn.quotes), ("underlying_quotes", syn.underlyings),
                        ("rejections", res.rows), ("dividends", syn.dividends),
                        ("rates", syn.rates)):  # fmt: skip
        st.write(table, rows)
    return st


def _targets(st: ParquetStore, h: int) -> tuple[list[OptionQuote], list, object]:  # type: ignore[type-arg]
    quotes = st.read("option_quotes")
    rej = {(r.snapshot_id, r.contract_id) for r in st.read("rejections") if r.severity == "reject"}
    tg, summ = contract_targets(quotes, CAL, h, rej)
    return quotes, tg, summ


def test_contract_targets(stored: ParquetStore, syn: SyntheticChains) -> None:
    quotes, tg, summ = _targets(stored, 1)
    per_session = len(quotes) // len(syn.sessions)
    assert summ.produced == per_session * (len(syn.sessions) - 1)  # type: ignore[attr-defined]
    assert summ.beyond_sample == per_session  # type: ignore[attr-defined]
    t = tg[0]
    assert t.kind == "target"
    ev = date.fromisoformat(t.payload["eval_session"])
    assert ev == CAL.offset(date.fromisoformat(t.payload["origin_session"]), 1)
    eq = next(q for q in quotes if q.contract_id == t.key and q.trade_date == ev)
    assert t.published_ts == eq.published_ts  # a target is known when its quote was
    # a missing evaluation quote is counted, never filled
    dropped = [q for q in quotes if not (q.contract_id == t.key and q.trade_date == ev)]
    _, s2 = contract_targets(dropped, CAL, 1)
    assert s2.missing_eval_quote == 1
    mixed = [replace(eq, provenance=Provenance.OBSERVED) if q is eq else q for q in quotes]
    with pytest.raises(ValueError, match="provenance"):
        contract_targets(mixed, CAL, 1)


@pytest.mark.parametrize(
    ("leak", "expected"),
    [(None, set()), ("target", {"L7"}), ("eval_quote", {"L1", "L2", "L5"}),
     ("spread_on_eval", {"L6"})],
)  # fmt: skip
def test_leakage_suite_on_the_market_schema(
    stored: ParquetStore, syn: SyntheticChains, leak: str | None, expected: set[str]
) -> None:
    quotes, tg, _ = _targets(stored, 1)
    st = research_store(CAL, quotes, stored.read("underlying_quotes"), stored.read("dividends"),
                        (), stored.read("rates"), tg)  # fmt: skip
    cfg = SplitConfig(horizon=1, initial_window=4, test_size=2, embargo=1)
    folds = session_folds(syn.sessions, cfg)
    fold_of = {syn.sessions[i]: f for f in folds for i in f.test}
    f = folds[1]
    origin = CAL.snapshot_utc(syn.sessions[f.test[0]]) + timedelta(minutes=1)
    probe = MidCarryProbe(CAL, syn.sessions, fold_of, leak)
    rep = leakage_suite(probe, st, origin, embargo=timedelta(days=1),
                        training_eligible=session_eligible(f, syn.sessions, ["quote"]))  # fmt: skip
    assert expected <= set(rep.failed())
    if leak is None:
        assert rep.passed, rep.results


def _curves(syn: SyntheticChains) -> dict[date, RateCurve]:
    by: dict[date, list] = {}  # type: ignore[type-arg]
    for r in syn.rates:
        by.setdefault(r.curve_date, []).append(r)
    return {d: RateCurve.from_rows(v) for d, v in by.items()}


def _pairs(syn: SyntheticChains, session: date) -> list[MatchedPair]:
    st = research_store(CAL, syn.quotes, syn.underlyings, syn.dividends)

    def divs(q: OptionQuote) -> list[tuple[float, float]]:
        close = CAL.option_close_utc(q.expiry, q.root, expiring=True)
        return pricing_dividends(st.view(q.quote_ts), "SPY", q.quote_ts, close)[0]

    eu = [q for q in syn.quotes if q.underlying == "SPX" and q.trade_date == session]
    am = [q for q in syn.quotes if q.underlying == "SPY" and q.trade_date == session]
    return match_panel(CAL, eu, am, syn.underlyings, _curves(syn), divs)


def test_matched_panel(syn: SyntheticChains) -> None:
    pairs = _pairs(syn, syn.sessions[0])
    assert len(pairs) == 30  # every synthetic SPY contract finds its SPX twin
    for p in pairs:
        assert p.provenance == "synthetic"
        assert abs(p.k_american - p.k_european) <= 0.01
        assert p.eep_model >= -1e-6  # an American option is worth at least its European twin
        # SPX mids come from the generator's smile (rounded to cents), so the volatility the
        # panel implies from the SPX leg recovers that smile volatility
        sid = f"synthetic:synthetic_chains:SPX:{syn.sessions[0].isoformat()}:1545"
        assert p.iv_european == pytest.approx(syn.truth[f"{sid}|{p.european_id}"], abs=5e-3)
        assert p.carry_difference is not None
    # deep in-the-money calls with the March ex-date just before expiry carry a large premium;
    # out-of-the-money calls almost none
    itm = [
        p for p in pairs if p.right == "C" and p.k_american < -0.08 and p.tenor_bucket == "8-30d"
    ]
    otm = [p for p in pairs if p.right == "C" and p.k_american > 0.08]
    assert min(p.eep_model for p in itm) > 1.0
    assert max(p.eep_model for p in otm) < 0.05
    rows = summarize(pairs)
    assert sum(int(r["pairs"]) for r in rows) == 30  # type: ignore[call-overload]
    assert {r["provenance"] for r in rows} == {"synthetic"}
    assert {r["european_control"] for r in rows} == {"SPX/SPXW/PM"}


def test_matched_panel_refuses_mixed_provenance(syn: SyntheticChains) -> None:
    s = syn.sessions[0]
    eu = [q for q in syn.quotes if q.underlying == "SPX" and q.trade_date == s]
    am = [replace(q, provenance=Provenance.OBSERVED) for q in syn.quotes
          if q.underlying == "SPY" and q.trade_date == s]  # fmt: skip
    with pytest.raises(ValueError, match="provenance"):
        match_panel(CAL, eu, am, syn.underlyings, _curves(syn), lambda q: [])
    with pytest.raises(ValueError, match="European"):
        match_panel(CAL, am, am, syn.underlyings, _curves(syn), lambda q: [])


def test_quality_report_is_reproducible(stored: ParquetStore, tmp_path: Path) -> None:
    rep = build_report(stored, CAL)
    ds = rep["datasets"]["synthetic_chains"]
    assert rep["provenance_present"] == ["synthetic"]
    assert ds["underlyings"]["SPY"]["missing_sessions"] == []
    assert ds["underlyings"]["SPY"]["clock_checks"]["quote_after_retrieval"] == 0
    md = render_markdown(rep)
    assert "NOT market data" in md
    outs = []
    for k in (1, 2):
        out = tmp_path / f"r{k}"
        assert main(["--store", str(stored.root), "--out", str(out),
                     "--licences", str(ROOT / "data" / "licences.toml")]) == 0  # fmt: skip
        outs.append(((out / "quality_report.json").read_bytes(),
                     (out / "quality_report.md").read_bytes()))  # fmt: skip
    assert outs[0] == outs[1]
    assert (
        json.loads(outs[0][0])["datasets"]["synthetic_chains"]["fingerprint"] == ds["fingerprint"]
    )
