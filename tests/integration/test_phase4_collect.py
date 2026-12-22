"""Phase 4 forward-collection runner: retries, idempotence, licence gate, missing-data logging
and health monitoring, with a scripted fake source (no network)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from amopt.data.adapters.protocol import (
    NormalizedSnapshot,
    PermanentError,
    RawSnapshot,
    TransientError,
)
from amopt.data.calendar import TradingCalendar
from amopt.data.collect import CollectionRunner, RetryPolicy, health_report, read_log
from amopt.data.contracts import ContractRegistry
from amopt.data.licensing import load_registry
from amopt.data.schema import Provenance
from amopt.data.store import ParquetStore
from amopt.validation.synthetic_chains import SyntheticChainConfig, SyntheticChains, generate

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
CAL = TradingCalendar()


@pytest.fixture(scope="module")
def syn() -> SyntheticChains:
    return generate(SyntheticChainConfig(start=date(2026, 11, 23), n_sessions=4), CAL)


class ScriptedSource:
    """Replays synthetic snapshots; ``script`` is a list of exceptions to raise first."""

    name = "synthetic"

    def __init__(self, syn: SyntheticChains, script: list[Exception] | None = None,
                 drop: dict[date, int] | None = None) -> None:  # fmt: skip
        self.syn = syn
        self.dataset_id = "synthetic_chains"
        self.provenance = Provenance.SYNTHETIC
        self.script = list(script or [])
        self.fetches = 0
        self.drop = drop or {}

    def fetch(self, underlying: str, as_of: datetime, trade_date: date) -> RawSnapshot:
        self.fetches += 1
        if self.script:
            raise self.script.pop(0)
        t = CAL.snapshot_utc(trade_date)
        return RawSnapshot(self.name, underlying, as_of, t, (), trade_date)

    def normalize(self, raw: RawSnapshot, registry: ContractRegistry) -> NormalizedSnapshot:
        qs = [q for q in self.syn.quotes if q.underlying == raw.underlying
              and q.trade_date == raw.trade_date]  # fmt: skip
        n = self.drop.get(raw.trade_date)
        if n is not None:
            keep = sorted({q.expiry for q in qs})[:n]
            qs = [q for q in qs if q.expiry in keep]
        u = next(u for u in self.syn.underlyings if u.underlying == raw.underlying
                 and u.trade_date == raw.trade_date)  # fmt: skip
        return NormalizedSnapshot(qs[0].snapshot_id if qs else "none", qs, u, [])


def runner(
    tmp_path: Path, src: ScriptedSource, **kw: object
) -> tuple[CollectionRunner, list[float]]:
    slept: list[float] = []
    store = ParquetStore(tmp_path / "store", load_registry(ROOT / "data" / "licences.toml"))
    r = CollectionRunner(
        src,
        store,
        ContractRegistry(),
        CAL,
        tmp_path / "log.jsonl",
        registry_path=tmp_path / "contracts.jsonl",
        sleep=slept.append,
        retry=RetryPolicy(max_attempts=3, base_delay=2.0, jitter=0.0),
        **kw,  # type: ignore[arg-type]
    )
    return r, slept


def test_due_follows_the_exchange_calendar(tmp_path: Path, syn: SyntheticChains) -> None:
    r, _ = runner(tmp_path, ScriptedSource(syn))
    assert r.due(CAL.snapshot_utc(date(2026, 11, 24)) + timedelta(minutes=5)) == date(2026, 11, 24)
    assert r.due(CAL.snapshot_utc(date(2026, 11, 24)) - timedelta(minutes=5)) is None
    assert r.due(datetime(2026, 11, 26, 20, 45, tzinfo=UTC)) is None  # Thanksgiving
    early = CAL.snapshot_utc(date(2026, 11, 27))  # early close: 12:45 ET
    assert r.due(early + timedelta(minutes=1)) == date(2026, 11, 27)
    (rec,) = r.run(["SPY"], now=datetime(2026, 11, 26, 20, 45, tzinfo=UTC))
    assert rec.status == "skipped"


def test_transient_errors_are_retried_with_backoff(tmp_path: Path, syn: SyntheticChains) -> None:
    src = ScriptedSource(syn, [TransientError("HTTP 503"), TransientError("timeout")])
    r, slept = runner(tmp_path, src)
    (rec,) = r.run(["SPY"], trade_date=syn.sessions[0])
    assert rec.status == "ok"
    assert rec.attempts == 3
    assert slept == [2.0, 4.0]
    assert rec.n_quotes == rec.n_written > 0
    assert (tmp_path / "contracts.jsonl").exists()


def test_permanent_errors_stop_at_once(tmp_path: Path, syn: SyntheticChains) -> None:
    src = ScriptedSource(syn, [PermanentError("HTTP 401")])
    r, slept = runner(tmp_path, src)
    (rec,) = r.run(["SPY"], trade_date=syn.sessions[0])
    assert rec.status == "failed"
    assert src.fetches == 1
    assert slept == []


def test_retries_give_up(tmp_path: Path, syn: SyntheticChains) -> None:
    src = ScriptedSource(syn, [TransientError("x")] * 5)
    r, _ = runner(tmp_path, src)
    (rec,) = r.run(["SPY"], trade_date=syn.sessions[0])
    assert rec.status == "failed"
    assert rec.attempts == 3
    assert "gave up" in rec.errors[-1]


def test_unlicensed_datasets_are_never_fetched(tmp_path: Path, syn: SyntheticChains) -> None:
    src = ScriptedSource(syn)
    src.dataset_id = "massive_options"  # registered, not approved
    r, _ = runner(tmp_path, src)
    (rec,) = r.run(["SPY"], trade_date=syn.sessions[0])
    assert rec.status == "failed"
    assert "licence" in rec.errors[0]
    assert src.fetches == 0


def test_collection_is_idempotent(tmp_path: Path, syn: SyntheticChains) -> None:
    src = ScriptedSource(syn)
    r, _ = runner(tmp_path, src)
    r.run(["SPY"], trade_date=syn.sessions[0])
    (again,) = r.run(["SPY"], trade_date=syn.sessions[0])
    assert again.status == "skipped"
    assert src.fetches == 1
    (forced,) = r.run(["SPY"], trade_date=syn.sessions[0], force=True)
    assert forced.n_written == 0  # the store deduplicates the same snapshot
    assert forced.n_duplicates == forced.n_quotes + 1  # + the underlying quote (no rejections)


def test_missing_data_is_logged_and_degrades(tmp_path: Path, syn: SyntheticChains) -> None:
    src = ScriptedSource(syn, drop={syn.sessions[1]: 1})  # only the nearest expiry arrives
    r, _ = runner(tmp_path, src)
    r.run(["SPY"], trade_date=syn.sessions[0])
    (rec,) = r.run(["SPY"], trade_date=syn.sessions[1])
    assert rec.status == "degraded"
    assert any("expiries missing" in m for m in rec.missing)
    assert any("row count fell" in m for m in rec.missing)
    log = read_log(tmp_path / "log.jsonl")
    assert [x["status"] for x in log] == ["ok", "degraded"]


def test_health_report(tmp_path: Path, syn: SyntheticChains) -> None:
    src = ScriptedSource(syn)
    r, _ = runner(tmp_path, src)
    s = syn.sessions  # 23, 24, 25 and 27 November 2026 (Thanksgiving skipped)
    r.run(["SPY"], trade_date=s[0])
    r.run(["SPY"], trade_date=s[1])
    log = read_log(tmp_path / "log.jsonl")
    rep = health_report(log, CAL, "synthetic_chains", ["SPY"], s[0], s[1])
    assert rep["status"] == "GREEN"
    rep = health_report(log, CAL, "synthetic_chains", ["SPY"], s[0], s[3])
    u = rep["underlyings"]["SPY"]
    assert u["missed_sessions"] == ["2026-11-25", "2026-11-27"]
    assert u["consecutive_failures_at_end"] == 2
    assert u["sessions_expected"] == 4  # the calendar, not weekdays: 26 Nov is a holiday
    assert rep["status"] == "RED"
    failed = [*log, {**log[-1], "trade_date": "2026-11-25", "status": "failed"}]
    rep = health_report(failed, CAL, "synthetic_chains", ["SPY"], s[0], s[2])
    assert rep["status"] == "RED"
