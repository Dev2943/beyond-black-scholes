"""Phase 4 adapters on hand-written fixtures (sample provenance; no network, no market data).

The fixtures follow each provider's documented response shape; they test parsing and the
schema mapping, not whether real responses match the documentation (gate G1)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from amopt.data.adapters.cboe_eod import CboeEodSummarySource, snapshots_from_csv
from amopt.data.adapters.massive import MassiveChainSource
from amopt.data.adapters.protocol import (
    ChainSource,
    PermanentError,
    RawSnapshot,
    TransientError,
)
from amopt.data.adapters.tradier import TradierChainSource
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry
from amopt.data.schema import Exercise, Provenance

pytestmark = pytest.mark.integration

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "phase4"
CAL = TradingCalendar()
D = date(2026, 12, 21)
GOT = datetime(2026, 12, 21, 20, 45, 2, tzinfo=UTC)


class FakeTransport:
    def __init__(self, responses: list[tuple[int, str]]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get(self, url: str, params: Mapping[str, str], headers: Mapping[str, str],
            timeout: float) -> tuple[int, str]:  # fmt: skip
        self.calls.append((url, dict(params), dict(headers)))
        return self.responses.pop(0)


def _sample(src: MassiveChainSource | TradierChainSource) -> None:
    src.dataset_id = "sample_fixtures"
    src.provenance = Provenance.SAMPLE


def massive_raw() -> RawSnapshot:
    pages = tuple((FIX / f"massive_chain_page{i}.json").read_text() for i in (1, 2))
    return RawSnapshot("massive", "SPY", GOT, GOT, pages, D)


def tradier_raw() -> RawSnapshot:
    pages = tuple((FIX / f).read_text() for f in ("tradier_quote.json", "tradier_chain.json"))
    return RawSnapshot("tradier", "SPY", GOT, GOT, pages, D)


def test_both_adapters_satisfy_the_protocol() -> None:
    for s in (MassiveChainSource(None, CAL), TradierChainSource(None, CAL),
              CboeEodSummarySource(CAL)):  # fmt: skip
        assert isinstance(s, ChainSource)


def test_massive_normalization() -> None:
    src = MassiveChainSource(None, CAL)
    _sample(src)
    snap = src.normalize(massive_raw(), ContractRegistry())
    assert len(snap.quotes) == 4
    assert len(snap.issues) == 2  # symbol/field disagreement and a quote without a timestamp
    assert any("disagrees" in i for i in snap.issues)
    assert any("no quote timestamp" in i for i in snap.issues)
    q = next(q for q in snap.quotes if q.strike == 590.0 and q.right.value == "C")
    assert (q.bid, q.ask, q.bid_size, q.ask_size, q.open_interest) == (18.10, 18.30, 35, 40, 5000)
    assert q.exercise is Exercise.AMERICAN
    assert q.occ_symbol == "SPY   270115C00590000"
    assert q.oi_date == date(2026, 12, 18)  # "end of the last trading day" before the 21st
    assert q.quote_ts == datetime(2026, 12, 21, 20, 44, 30, tzinfo=UTC)
    assert q.published_ts == GOT  # forward collection: what arrived, when it arrived
    assert q.vendor_iv == 0.17  # kept, but only as a diagnostic (L9)
    assert q.provenance is Provenance.SAMPLE
    assert snap.underlying is not None
    assert snap.underlying.last == 601.23


def test_the_same_contract_from_two_providers_has_one_id() -> None:
    reg = ContractRegistry()
    m, t = MassiveChainSource(None, CAL), TradierChainSource(None, CAL)
    _sample(m)
    _sample(t)
    a = {(q.strike, q.right): q.contract_id for q in m.normalize(massive_raw(), reg).quotes}
    tq = t.normalize(tradier_raw(), reg).quotes
    assert len(tq) == 2
    for q in tq:
        assert a[(q.strike, q.right)] == q.contract_id


def test_tradier_normalization_keeps_both_side_times() -> None:
    src = TradierChainSource(None, CAL)
    _sample(src)
    snap = src.normalize(tradier_raw(), ContractRegistry())
    q = snap.quotes[0]
    assert q.ask_ts == datetime(2026, 12, 21, 20, 44, 30, tzinfo=UTC)
    assert q.bid_ts == datetime(2026, 12, 21, 20, 44, 26, tzinfo=UTC)
    assert q.quote_ts == q.ask_ts  # the pair is as reported from the later side
    assert snap.underlying is not None
    assert (snap.underlying.bid, snap.underlying.ask) == (601.21, 601.24)


def test_cboe_eod_summary_file() -> None:
    text = (FIX / "cboe_eod_summary_HANDWRITTEN.csv").read_text()
    raws = snapshots_from_csv(text, GOT)
    assert [(r.underlying, r.trade_date) for r in raws] == [
        ("SPX", D), ("SPY", D), ("SPY", date(2026, 12, 22))]  # fmt: skip
    src = CboeEodSummarySource(CAL, dataset_id="sample_fixtures", provenance=Provenance.SAMPLE)
    reg = ContractRegistry()
    spy = src.normalize(raws[1], reg)
    assert len(spy.quotes) == 2
    q = spy.quotes[0]
    assert q.quote_ts == datetime(2026, 12, 21, 20, 45, tzinfo=UTC)  # 15:45 ET
    assert q.published_ts == q.quote_ts  # public in real time; not the download time
    assert spy.underlying is not None
    assert spy.underlying.bid == 601.21
    spx = src.normalize(raws[0], reg)
    assert spx.quotes[0].exercise is Exercise.EUROPEAN
    assert spx.quotes[0].root == "SPXW"
    assert spx.underlying is None  # index bid/ask absent: parity-implied forward instead
    assert any("parity" in i for i in spx.issues)
    later = src.normalize(raws[2], reg)
    assert later.quotes[0].contract_id == q.contract_id  # persistent across sessions


def test_fetch_refuses_without_credentials_before_any_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    tr = FakeTransport([])
    with pytest.raises(PermanentError, match="MASSIVE_API_KEY"):
        MassiveChainSource(tr, CAL).fetch("SPY", GOT, D)
    assert tr.calls == []


def test_massive_fetch_paginates_and_keeps_the_key_out_of_urls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MASSIVE_API_KEY", "secret-fixture-key")
    raw = massive_raw()
    tr = FakeTransport([(200, raw.pages[0]), (200, raw.pages[1])])
    got = MassiveChainSource(tr, CAL).fetch("SPX", GOT, D)
    assert len(got.pages) == 2
    assert tr.calls[0][0].endswith("/v3/snapshot/options/I:SPX")  # index prefix
    assert tr.calls[1][0].endswith("cursor=FIXTURE")
    assert all("secret" not in url + str(p) for url, p, _ in tr.calls)
    assert tr.calls[0][2]["Authorization"] == "Bearer secret-fixture-key"


HTTP_CASES = [(429, TransientError), (503, TransientError), (401, PermanentError),
              (403, PermanentError)]  # fmt: skip


@pytest.mark.parametrize(("status", "exc"), HTTP_CASES)
def test_http_status_classification(monkeypatch: pytest.MonkeyPatch, status: int,
                                    exc: type[Exception]) -> None:  # fmt: skip
    monkeypatch.setenv("TRADIER_TOKEN", "fixture")
    with pytest.raises(exc):
        TradierChainSource(FakeTransport([(status, "{}")]), CAL).fetch("SPY", GOT, D)


def test_unknown_roots_are_refused_not_defaulted() -> None:
    src = TradierChainSource(None, CAL)
    _sample(src)
    raw = tradier_raw()
    bad = raw.pages[1].replace('"root_symbol": "SPY"', '"root_symbol": "AAPL"')
    snap = src.normalize(replace(raw, pages=(raw.pages[0], bad)), ContractRegistry())
    assert snap.quotes == []
    assert all("product table" in i for i in snap.issues)
