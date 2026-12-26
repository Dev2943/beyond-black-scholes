# ruff: noqa: E501  (synthetic fixtures are kept on one line each)
"""Phase 10A calendar and parallel-execution hotfix (owner's request of 2026-12-25): the
2018-12-05 failure, other non-session expiries, the calendar preflight, fail-fast parallel
observation with heartbeats, interrupted builds and the migration of a cache built by
523c56a. Synthetic data only; no real forecast is scored.
"""

from __future__ import annotations

import contextlib
import json
import multiprocessing
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

from amopt.data.calendar import TradingCalendar
from amopt.data.expiry import CLOSURES, UnresolvedExpiryError, classify_expiry, settlement_utc
from amopt.forecasting.engine import TableCache
from amopt.forecasting.real_data import YEAR_SECONDS, RealMarket, RealProtocol, year_fraction
from amopt.validation import forecast_eval as fe
from amopt.validation.calendar_preflight import calendar_preflight
from amopt.validation.obs_cache import (
    MIGRATE_FROM,
    CacheError,
    CacheKey,
    ObservationCache,
    identical,
    migrate,
)
from amopt.validation.parallel_observe import ObservationWorkerError
from amopt.validation.synthetic_panel import panel_inputs, write_synthetic_panel

ROOT = Path(__file__).resolve().parents[2]
PROTO = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
CAL = TradingCalendar()
OLD_CODE = "df6b8e156b15c5696bd85aacfb5d2c856f6747eb1e2f3220e250bed51cc8d61e"  # 523c56a
BINDING: dict[str, Any] = {"code": "n" * 64, "lock": "l" * 64, "vintage": "v" * 64,
                           "inputs": {"panel_sha256": "p" * 64, "inputs_sha256": "i" * 64, "protocol_sha256": "q" * 64}}  # fmt: skip


def _utc(d: date, hh: int, mm: int = 0) -> datetime:
    from amopt.data.calendar import NEW_YORK

    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=NEW_YORK).astimezone(UTC)


Move = tuple[date, date, str | None, str | None]


def _panel(
    tmp: Path,
    start: date,
    end: date,
    moves: list[Move],
    *,
    rows: dict[str, int] | None = None,
    name: str = "q.parquet",
) -> tuple[Path, Any]:
    """A synthetic panel whose contracts of listed expiry ``a`` (of underlying ``u``, or all)
    are relisted as expiring ``b`` (settlement ``s`` if given), quoted only before ``b``."""
    p = write_synthetic_panel(tmp / f"base-{name}", start=start, end=end,
                              rows_per_session=rows or {"SPX": 12, "SPY": 2}, expiries=3)  # fmt: skip
    t = pq.read_table(p.path)
    for a, b, s, u in moves:
        hit = pc.equal(t["expiry"], pa.scalar(a, pa.date32()))
        if u is not None:
            hit = pc.and_(hit, pc.equal(t["underlying"], u))
        m = t.filter(hit)
        m = m.set_column(
            m.schema.get_field_index("expiry"), "expiry", pa.array([b] * m.num_rows, pa.date32())
        )
        ids = [x.replace(a.isoformat(), b.isoformat()) for x in m["contract_id"].to_pylist()]
        m = m.set_column(m.schema.get_field_index("contract_id"), "contract_id", pa.array(ids))
        if s is not None:
            m = m.set_column(
                m.schema.get_field_index("settlement"), "settlement", pa.array([s] * m.num_rows)
            )
        m = m.filter(pc.less(m["date"], pa.scalar(b, pa.date32())))
        # a listed series trades until its last session before b: carry its last quotes on
        last_d = max(m["date"].to_pylist())
        tail = m.filter(pc.equal(m["date"], pa.scalar(last_d, pa.date32())))
        extra = [tail.set_column(0, "date", pa.array([d] * tail.num_rows, pa.date32()))
                 for d in CAL.sessions(last_d, min(end, b)) if last_d < d < b]  # fmt: skip
        t = pa.concat_tables([t.filter(pc.invert(hit)), m, *extra])
    t = t.sort_by([("date", "ascending")])
    out = tmp / name
    with pq.ParquetWriter(out, t.schema) as w:  # one row group a session, like prepare_panel
        for d in sorted(set(t["date"].to_pylist())):
            w.write_table(t.filter(pc.equal(t["date"], pa.scalar(d, pa.date32()))))
    return out, p


DEC5 = date(2018, 12, 5)


@pytest.fixture(scope="module")
def dec5(tmp_path_factory: pytest.TempPathFactory) -> tuple[RealMarket, Path]:
    """Contracts listed to expire on the 2018-12-05 closure, quoted 2018-11-12..12-04."""
    tmp = tmp_path_factory.mktemp("dec5")
    path, p = _panel(
        tmp, date(2018, 11, 1), date(2018, 12, 14), [(date(2018, 12, 7), DEC5, None, None)]
    )
    mk = RealMarket.from_panel(path, PROTO, through=date(2018, 12, 14), **panel_inputs(p))  # type: ignore[arg-type]
    return mk, path


# ------------------------------------------------------------------ 1. conventions
def test_e1_every_kind_of_non_session_expiry_is_classified() -> None:
    assert classify_expiry(CAL, date(2018, 12, 4), "PM").kind == "session"
    k = classify_expiry(CAL, DEC5, "PM")
    assert (k.kind, k.resolved) == ("closure", True)
    k = classify_expiry(CAL, DEC5, "AM")  # no documented AM rule: not assigned either day
    assert (k.kind, k.resolved) == ("closure", False)
    assert classify_expiry(CAL, date(2019, 4, 19), "PM").kind == "holiday"  # Good Friday
    assert classify_expiry(CAL, date(2019, 4, 27), "AM").kind == "weekend"  # a Saturday
    for d in (date(2012, 10, 29), date(2012, 10, 30), date(2025, 1, 9)):  # no recorded rule
        k = classify_expiry(CAL, d, "PM")
        assert (k.kind, k.resolved) == ("adhoc", False)
    for d in (date(2019, 4, 19), date(2019, 4, 27)):
        assert not classify_expiry(CAL, d, "PM").resolved
    assert classify_expiry(CAL, date(2035, 1, 5), "PM").kind == "outside"
    with pytest.raises(ValueError, match="settlement"):
        classify_expiry(CAL, DEC5, "XX")


def test_e1_every_recorded_closure_is_an_ad_hoc_closure_of_the_calendar_with_sources() -> None:
    adhoc = {d.date() for d in CAL._cal.adhoc_holidays}
    for d, c in CLOSURES.items():
        assert d in adhoc
        assert c.announced <= c.last_session < d
        assert CAL.is_session(c.last_session)
        assert c.last_session == CAL.previous_session(d)
        assert len(c.sources) >= 3
    assert CLOSURES[DEC5].announced == date(2018, 12, 1)  # a Saturday: known from 2018-12-03


def test_e2_settlement_times_are_point_in_time() -> None:
    # before the announcement: the listed day's regular close; from it: the 2018-12-04 close
    assert settlement_utc(CAL, DEC5, "PM", date(2018, 11, 30)) == _utc(DEC5, 16)
    assert settlement_utc(CAL, DEC5, "PM", date(2018, 12, 3)) == _utc(date(2018, 12, 4), 16)
    assert settlement_utc(CAL, DEC5, "PM", date(2018, 12, 4)) == CAL.close_utc(date(2018, 12, 4))
    # sessions: exactly the calendar's open and close, whatever the knowledge date
    for as_of in (date(2018, 1, 2), date(2018, 3, 16)):
        assert settlement_utc(CAL, date(2018, 3, 16), "AM", as_of) == CAL.open_utc(
            date(2018, 3, 16)
        )
        assert settlement_utc(CAL, date(2018, 3, 16), "PM", as_of) == CAL.close_utc(
            date(2018, 3, 16)
        )
    # an early close: the PM settlement is the early close (13:00 ET the day after Thanksgiving)
    assert settlement_utc(CAL, date(2018, 11, 23), "PM", date(2018, 11, 1)) == _utc(
        date(2018, 11, 23), 13
    )
    for d, s in (
        (DEC5, "AM"),
        (date(2019, 4, 19), "PM"),
        (date(2019, 4, 27), "AM"),
        (date(2025, 1, 9), "PM"),
    ):
        with pytest.raises(UnresolvedExpiryError):
            settlement_utc(CAL, d, s, date(2018, 11, 1))


def test_e2_year_fractions_before_and_after_the_announcement() -> None:
    def snap(d: date) -> float:
        return CAL.close_utc(d).timestamp() - 60  # 15:59 ET

    before = year_fraction(date(2018, 11, 30), DEC5, "PM")
    assert before == pytest.approx(
        (_utc(DEC5, 16).timestamp() - snap(date(2018, 11, 30))) / YEAR_SECONDS, abs=1e-15
    )
    after = year_fraction(date(2018, 12, 3), DEC5, "PM")
    assert after == pytest.approx(
        (_utc(date(2018, 12, 4), 16).timestamp() - snap(date(2018, 12, 3))) / YEAR_SECONDS,
        abs=1e-15,
    )
    # a forecast made on 2018-11-30 of 2018-12-03 uses what it knew on 2018-11-30
    assert year_fraction(date(2018, 12, 3), DEC5, "PM", as_of=date(2018, 11, 30)) > after
    # a session expiry: unchanged from the original formula
    d, e = date(2023, 3, 13), date(2023, 3, 17)
    assert year_fraction(d, e, "AM") == pytest.approx(
        ((CAL.open_utc(e) - CAL.close_utc(d)).total_seconds() + 60) / YEAR_SECONDS, abs=1e-15
    )


# ------------------------------------------------- 2. the 2018-12-05 regression
def test_r1_the_2018_12_05_contracts_are_observed_not_raised(dec5: tuple[RealMarket, Path]) -> None:
    """523c56a: engine.py:383 years() -> real_data.py year_fraction() -> _expiry_ts() ->
    calendar.close_utc(): ValueError: 2018-12-05 is not a session."""
    mk, _ = dec5
    with pytest.raises(ValueError, match="2018-12-05 is not a session"):
        CAL.close_utc(DEC5)  # the root cause is unchanged: the calendar is right
    cids = [c.cid for c in mk.contracts if mk._expiry_dates[c.cid] == DEC5]
    assert cids
    t_nov30, t_dec3 = mk.days.index(date(2018, 11, 30)), mk.days.index(date(2018, 12, 3))
    obs = fe.observe_all(mk, TableCache(rate=float("nan")), mk.days.index(date(2018, 12, 4)))  # type: ignore[arg-type]
    for t, expect in ((t_nov30, year_fraction(date(2018, 11, 30), DEC5, "PM")),
                      (t_dec3, year_fraction(date(2018, 12, 3), DEC5, "PM"))):  # fmt: skip
        o = obs[t]
        sel = [i for i, c in enumerate(o.cids) if int(c) in cids]
        assert sel
        assert all(o.tau[i] == expect for i in sel)
    # the expiry's day index is the first session after the closed day: below it, every
    # session to 2018-12-04 (the universe rule expiry > t + H is unaffected)
    c = mk.contracts[cids[0]]
    assert mk.days[c.expiry] == date(2018, 12, 6)
    # a forecast at t = 2018-11-30 of t + 1 = 2018-12-03 uses the origin's knowledge
    assert mk.years(t_dec3, contract=c, as_of=t_nov30) == year_fraction(
        date(2018, 12, 3), DEC5, "PM", as_of=date(2018, 11, 30)
    )
    assert mk.years(t_dec3, contract=c) == year_fraction(date(2018, 12, 3), DEC5, "PM")


def test_r1_forecast_origins_use_the_origins_knowledge(
    dec5: tuple[RealMarket, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    mk, _ = dec5
    seen: list[Any] = []
    from amopt.forecasting import engine

    real = engine.years

    def spy(data: Any, from_day: int, to_day: Any = None, contract: Any = None, **k: Any) -> float:
        seen.append((from_day, k.get("as_of")))
        return real(data, from_day, to_day, contract, **k)

    monkeypatch.setattr(fe, "years", spy)
    t = mk.days.index(date(2018, 11, 30))
    obs = fe.observe_all(mk, TableCache(rate=float("nan")), t + 1)  # type: ignore[arg-type]
    seen.clear()
    fe._forecast_origin(
        mk,  # type: ignore[arg-type]
        obs,
        TableCache(rate=float("nan")),
        {},
        t,
        1,
        10,
        0,
        methods=["persistence"],
    )
    assert (t + 1, t) in seen  # tau at t + H, as known at t


# ---------------------------------------------- 3. exclusions and the preflight
@pytest.fixture(scope="module")
def odd(tmp_path_factory: pytest.TempPathFactory) -> tuple[RealMarket, Path, Any]:
    """Every unresolved kind beside the resolved 2018-12-05 PM (SPX): 2018-12-05 AM (SPY),
    a Good Friday expiry (2019-04-19) and a Saturday (2019-04-27), both underlyings."""
    tmp = tmp_path_factory.mktemp("odd")
    path, p = _panel(tmp, date(2018, 11, 1), date(2019, 4, 30),
                     [(date(2018, 12, 7), DEC5, None, "SPX"), (date(2018, 12, 7), DEC5, "AM", "SPY"),
                      (date(2019, 4, 18), date(2019, 4, 19), None, None),
                      (date(2019, 4, 26), date(2019, 4, 27), None, None)])  # fmt: skip
    mk = RealMarket.from_panel(path, PROTO, through=date(2019, 4, 30), **panel_inputs(p))  # type: ignore[arg-type]
    return mk, path, p


def test_x1_unresolved_quotes_are_excluded_without_renumbering(
    odd: tuple[RealMarket, Path, Any],
) -> None:
    mk, path, _p = odd
    t = pq.read_table(path)
    ex = mk.params["expiry_exclusions"]
    bad = {
        mk._expiry_dates[c.cid]
        for c in mk.contracts
        if not classify_expiry(CAL, mk._expiry_dates[c.cid], c.settlement).resolved
    }
    assert bad == {DEC5, date(2019, 4, 19), date(2019, 4, 27)}
    # every contract keeps its number (a whole-table read in file order), quotes or not
    order = list(
        dict.fromkeys(
            t.filter(pc.less_equal(t["date"], pa.scalar(date(2019, 4, 30), pa.date32())))[
                "contract_id"
            ].to_pylist()
        )
    )
    assert [c.key for c in mk.contracts] == order
    quoted = {int(c) for d in range(mk.n_days) for c in mk.quotes(d).cids}
    unresolved = {
        c.cid
        for c in mk.contracts
        if not classify_expiry(CAL, mk._expiry_dates[c.cid], c.settlement).resolved
    }
    assert not quoted & unresolved
    n_bad = sum(
        1
        for r in t.select(["expiry", "settlement"]).to_pylist()
        if not classify_expiry(CAL, r["expiry"], r["settlement"]).resolved
    )
    assert ex["rows"] == n_bad
    assert ex["contracts"] == len(unresolved)
    assert sum(ex["by_session"].values()) == n_bad
    assert mk.params["rows"] == t.num_rows - n_bad
    # and every remaining session observes without error
    fe.observe_all(mk, TableCache(rate=float("nan")), mk.n_days - 1)  # type: ignore[arg-type]


def test_x2_the_preflight_reports_every_exclusion_and_convention(
    odd: tuple[RealMarket, Path, Any],
) -> None:
    mk, path, p = odd
    pf = calendar_preflight(path, dividends=panel_inputs(p)["dividends"])  # type: ignore[arg-type]
    r = pf.report
    assert pf.status == "excluding"
    assert pf.excluded_rows == mk.params["expiry_exclusions"]["rows"]
    kinds = {(u["expiry"], u["settlement"]): u["kind"] for u in r["unresolved"]}
    assert set(kinds.values()) == {"closure", "holiday", "weekend"}
    assert kinds[(DEC5.isoformat(), "AM")] == "closure"
    resolved = [g for g in r["groups"] if g["resolved"]]
    assert {(g["expiry"], g["settlement"]) for g in resolved} == {(DEC5.isoformat(), "PM")}
    assert resolved[0]["last_trading_session"] == "2018-12-04"
    assert resolved[0]["observed_before_announcement"] is True
    assert r["excluded"]["contracts"] == mk.params["expiry_exclusions"]["contracts"]
    assert not r["conflicts"]
    assert not r["quoted_after_expiry"]
    assert "status excluding" in pf.summary()
    from amopt.data.adapters.optionmetrics_acquire import assert_shareable

    assert_shareable(pf.shareable())  # counts only
    assert pf.shareable()["unresolved_by_kind"] == {"closure": 1, "holiday": 2, "weekend": 2}


def test_x2_a_clean_panel_passes_and_a_violated_assumption_stops(
    tmp_path: Path, dec5: tuple[RealMarket, Path]
) -> None:
    clean = write_synthetic_panel(
        tmp_path / "c.parquet",
        start=date(2019, 1, 2),
        end=date(2019, 2, 1),
        rows_per_session={"SPX": 6},
        expiries=2,
    )
    pf = calendar_preflight(clean.path)
    assert pf.status == "pass"
    assert pf.report["non_session"]["groups"] == 0
    _, path = dec5
    pf = calendar_preflight(path)
    assert pf.status == "pass"  # 2018-12-05 PM is resolved
    # a dividend going ex between the last trading session and the expiry's day index
    pf = calendar_preflight(path, dividends={"SPY": [(date(2018, 12, 6), 1.0, date(2018, 11, 15))]})
    assert pf.status == "stop"
    assert "2018-12-06" in pf.report["conflicts"][0]
    # a quote dated after its expiry
    t = pq.read_table(path)
    late = t.filter(pc.equal(t["date"], pa.scalar(date(2018, 12, 4), pa.date32()))).slice(0, 1)
    late = late.set_column(
        late.schema.get_field_index("expiry"), "expiry", pa.array([date(2018, 12, 3)], pa.date32())
    )
    pq.write_table(pa.concat_tables([t, late]), tmp_path / "late.parquet")
    pf = calendar_preflight(tmp_path / "late.parquet")
    assert pf.status == "stop"
    assert pf.report["quoted_after_expiry"]


# -------------------------------------- 4. fail fast, heartbeat, interrupted builds
def fail_second_sleep_third(a: int, blocks: list[Any]) -> Any:
    """Worker-side fault injection (imported by spawned workers through sys.path)."""
    from amopt.validation import parallel_observe as po

    if a == 20:
        time.sleep(5)  # after chunk 0 has finished
        raise ValueError("2018-12-05 is not a session (injected)")
    if a == 40:
        time.sleep(600)
    return po._observe_chunk(a, blocks)


def quick_first_sleep_rest(a: int, blocks: list[Any]) -> Any:
    from amopt.validation import parallel_observe as po

    if a != 0:
        time.sleep(600)
    return po._observe_chunk(a, blocks)


def slow_chunk(a: int, blocks: list[Any]) -> Any:
    from amopt.validation import parallel_observe as po

    time.sleep(4)
    return po._observe_chunk(a, blocks)


@pytest.fixture(scope="module")
def euro(tmp_path_factory: pytest.TempPathFactory) -> RealMarket:
    tmp = tmp_path_factory.mktemp("euro")
    p = write_synthetic_panel(
        tmp / "p.parquet", end=date(2015, 4, 2), rows_per_session={"SPX": 6}, expiries=2
    )
    return RealMarket.from_panel(p.path, PROTO, through=date(2015, 4, 2), **panel_inputs(p))  # type: ignore[arg-type]


def test_p1_a_worker_exception_stops_the_build_at_once_and_keeps_finished_chunks(
    tmp_path: Path, euro: RealMarket
) -> None:
    """523c56a: the exception surfaced only after shutdown(wait=True) had run every queued
    chunk (hours, silently). Now: within seconds, workers terminated, chunks kept."""
    c = ObservationCache(tmp_path, CacheKey.from_binding(BINDING, euro))
    lines: list[str] = []
    t0 = time.perf_counter()
    with pytest.raises(ObservationWorkerError) as ei:
        c.build(euro, workers=2, progress=lines.append, heartbeat=1, _task=fail_second_sleep_third)
    took = time.perf_counter() - t0
    assert took < 60  # a sleeping chunk (600 s) was running: it was not waited for
    e = ei.value
    assert (e.first, e.end) == (20, 40)
    assert e.label == f"{euro.days[20]}..{euro.days[39]}"
    assert "ValueError: 2018-12-05 is not a session (injected)" in str(e)
    assert "fail_second_sleep_third" in e.worker_traceback
    assert any(ln.startswith("STOP: a worker failed on sessions 20..39") for ln in lines)
    assert multiprocessing.active_children() == []
    st = c.status()
    assert st["chunks"] == 1  # chunk 0..19 finished first and is kept
    assert not st["complete"]
    assert not (c.dir / "build.lock").exists()
    # the next build reuses it and completes, identical to an uncached observation
    info = c.build(euro, workers=2)
    assert info["reused_chunks"] == 1
    assert identical(c.load(), fe.observe_all(euro, TableCache(rate=float("nan")), euro.n_days - 1))  # type: ignore[arg-type]


def test_p2_heartbeats_come_even_when_no_chunk_has_finished(
    tmp_path: Path, euro: RealMarket
) -> None:
    c = ObservationCache(tmp_path, CacheKey.from_binding(BINDING, euro))
    lines: list[str] = []
    info = c.build(euro, workers=2, progress=lines.append, heartbeat=1, _task=slow_chunk)
    beats = [ln for ln in lines if ln.startswith("heartbeat:")]
    assert any("no chunk finished yet" in ln for ln in beats)
    assert any("4/4 chunks" in ln for ln in beats)
    assert info["worker_peak_gib"] > 0
    serial: list[str] = []
    ObservationCache(tmp_path / "s", c.key).build(
        euro, workers=1, progress=serial.append, heartbeat=0.0
    )
    assert any(ln.startswith("heartbeat: chunk 1/4, session 1/20") for ln in serial)


def test_p3_an_interrupted_parallel_build_stops_cleanly_and_resumes(
    tmp_path: Path, euro: RealMarket
) -> None:
    c = ObservationCache(tmp_path, CacheKey.from_binding(BINDING, euro))
    t0 = time.perf_counter()
    with pytest.raises(KeyboardInterrupt):  # as Ctrl-C in the parent after the first chunk
        c.build(euro, workers=2, _fail_after=1, _task=quick_first_sleep_rest)
    assert time.perf_counter() - t0 < 60
    assert multiprocessing.active_children() == []
    assert c.status()["chunks"] == 1
    assert not (c.dir / "build.lock").exists()
    assert c.build(euro, workers=2)["reused_chunks"] == 1
    assert identical(c.load(), fe.observe_all(euro, TableCache(rate=float("nan")), euro.n_days - 1))  # type: ignore[arg-type]


# --------------------------------------------------------------- 5. migration
def _old_and_new(
    tmp: Path, mk: RealMarket, chunks: int, **old_edit: Any
) -> tuple[ObservationCache, ObservationCache]:
    old = ObservationCache(tmp, CacheKey.from_binding(BINDING | {"code": OLD_CODE} | old_edit, mk))
    if chunks:
        with contextlib.suppress(KeyboardInterrupt):
            old.build(mk, _fail_after=chunks)
    return old, ObservationCache(tmp, CacheKey.from_binding(BINDING, mk))


def test_m1_completed_chunks_migrate_after_every_check_and_equal_a_fresh_build(
    tmp_path: Path, euro: RealMarket
) -> None:
    assert OLD_CODE in MIGRATE_FROM
    old, new = _old_and_new(tmp_path, euro, 2)
    assert old.dir != new.dir
    before = {f.name: f.read_bytes() for f in old.dir.iterdir()}
    info = migrate(tmp_path, old.dir.name, new, euro, workers=2)
    assert info["migrated_chunks"] == 2
    assert info["remaining"] == len(new.spans) - 2
    assert len(info["recomputed_sessions"]) == 2
    assert {f.name: f.read_bytes() for f in old.dir.iterdir()} == before  # the old cache untouched
    for name in ("chunk-00000-00019.pkl", "chunk-00020-00039.pkl"):
        assert (new.dir / name).read_bytes() == before[name]  # byte for byte
    rec = json.loads((new.dir / "migration.json").read_text())
    assert rec["from"]["code"] == OLD_CODE
    assert rec["to"]["key"] == new.key.digest
    assert len(rec["checks"]) == 5
    built = new.build(euro, workers=1)  # the normal build completes the rest
    assert built["reused_chunks"] == 2
    fresh = fe.observe_all(euro, TableCache(rate=float("nan")), euro.n_days - 1)  # type: ignore[arg-type]
    assert identical(new.load(), fresh)


def test_m2_migration_refuses_anything_it_cannot_prove(tmp_path: Path, euro: RealMarket) -> None:
    import hashlib
    import pickle

    old, new = _old_and_new(tmp_path / "a", euro, 1, code="x" * 64)  # an unknown code
    with pytest.raises(CacheError, match="not one this code can migrate from"):
        migrate(tmp_path / "a", old.dir.name, new, euro)
    old, new = _old_and_new(tmp_path / "b", euro, 1, lock="y" * 64)  # other inputs too
    with pytest.raises(CacheError, match=r"differs in \['lock'\]"):
        migrate(tmp_path / "b", old.dir.name, new, euro)
    old, new = _old_and_new(tmp_path / "c", euro, 2)
    f = old.dir / "chunk-00020-00039.pkl"
    f.write_bytes(f.read_bytes()[:-5])  # a damaged chunk
    with pytest.raises(CacheError, match="does not match its manifest"):
        migrate(tmp_path / "c", old.dir.name, new, euro)
    assert not new.dir.exists()  # nothing was written
    # a cached observation altered consistently (valid sha256): the recomputation catches it
    old, new = _old_and_new(tmp_path / "d", euro, 1)
    name = "chunk-00000-00019.pkl"
    part = pickle.loads((old.dir / name).read_bytes())
    for o in part["obs"].values():
        o.iv[:] = o.iv * 1.0001
    blob = pickle.dumps(part, protocol=5)
    (old.dir / name).write_bytes(blob)
    m = json.loads((old.dir / "manifest.json").read_text())
    m["chunks"][name] |= {"sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)}
    (old.dir / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(CacheError, match="re-observed with the current code differs"):
        migrate(tmp_path / "d", old.dir.name, new, euro)
    # a new cache that already holds chunks
    old, new = _old_and_new(tmp_path / "e", euro, 1)
    with contextlib.suppress(KeyboardInterrupt):
        new.build(euro, _fail_after=1)
    with pytest.raises(CacheError, match="already holds chunks"):
        migrate(tmp_path / "e", old.dir.name, new, euro)
    # a key.json that does not hash to its directory's name
    old, new = _old_and_new(tmp_path / "f", euro, 1)
    k = json.loads((old.dir / "key.json").read_text())
    (old.dir / "key.json").write_text(json.dumps(k | {"vintage": "w"}))
    with pytest.raises(CacheError, match="not to its name"):
        migrate(tmp_path / "f", old.dir.name, new, euro)


def test_m3_a_chunk_whose_sessions_the_calendar_rules_changed_is_not_migrated(
    tmp_path: Path, odd: tuple[RealMarket, Path, Any]
) -> None:
    """The structural checks: sessions that lost quotes to the exclusions, or quote a
    contract with a non-session expiry, are refused (523c56a could not have completed them,
    but the migration checks rather than assumes)."""
    mk, _, _ = odd
    dec = mk.days.index(date(2018, 11, 30))
    a = dec - dec % 20
    old = ObservationCache(tmp_path, CacheKey.from_binding(BINDING | {"code": OLD_CODE}, mk))
    old.dir.mkdir(parents=True)
    (old.dir / "key.json").write_text(json.dumps(old.key.fields, indent=1, sort_keys=True))
    # forge an "old" chunk over those sessions (as a pre-fix build could never have written)
    from amopt.forecasting.engine import History, observe
    from amopt.validation.obs_cache import _atomic_write

    tc = TableCache(rate=float("nan"))
    e = min(a + 20, mk.n_days)
    part = {
        "first": a,
        "end": e,
        "obs": {d: observe(History(mk, d), d, tc) for d in range(a, e)},
        "memo": {},
        "built": 0,
        "failures": {},
    }
    import hashlib
    import pickle

    blob = pickle.dumps(part, protocol=5)
    name = old._name(a, e)
    _atomic_write(old.dir / name, blob)
    old._write_manifest(
        {
            "key": old.key.digest,
            "complete": False,
            "chunks": {
                name: {
                    "sha256": hashlib.sha256(blob).hexdigest(),
                    "bytes": len(blob),
                    "first": a,
                    "last": e - 1,
                }
            },
        }
    )
    new = ObservationCache(tmp_path, CacheKey.from_binding(BINDING, mk))
    with pytest.raises(CacheError, match=r"lost .* quote|not a session"):
        migrate(tmp_path, old.dir.name, new, mk)


def test_m4_the_cli_lists_old_caches_and_migrates_on_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    euro: RealMarket,
) -> None:
    from test_readiness_10a import _cli, _cli_inputs

    mod = _cli("research_cli_cal")
    monkeypatch.setattr(mod, "PANEL", Path(euro.params["panel"]))
    monkeypatch.setattr(mod, "OUT", tmp_path / "out")
    monkeypatch.setattr(mod, "OBS_CACHE", tmp_path / "observations")
    monkeypatch.setattr(mod.acq, "require_licence", lambda *a, **k: None)
    monkeypatch.setattr(mod, "_inputs", lambda *a, **k: _cli_inputs())
    monkeypatch.setattr(mod, "_binding", lambda *a, **k: dict(BINDING))
    monkeypatch.setattr(mod, "_market", lambda *a, **k: euro)
    monkeypatch.setattr(mod, "session_days", lambda *a, **k: list(euro.days))
    old, _ = _old_and_new(tmp_path / "observations", euro, 2)
    mod.main(["observe", "--zero-unit", "percent", "--status"])
    out = capsys.readouterr().out
    assert "calendar preflight:" in out
    st = json.loads(out[out.index("{\n") :])
    assert st["current"]["exists"] is False
    assert st["other_directories"] == [
        {
            "dir": old.dir.name,
            "code": OLD_CODE[:12],
            "chunks": 2,
            "complete": False,
            "migratable_code": True,
        }
    ]
    assert (tmp_path / "out/reports/shareable/calendar_preflight.json").exists()
    assert (tmp_path / "out/reports/local/calendar_preflight.json").exists()
    mod.main(
        [
            "observe",
            "--zero-unit",
            "percent",
            "--workers",
            "2",
            "--migrate-from",
            old.dir.name,
            "--heartbeat",
            "5",
        ]
    )
    out = capsys.readouterr().out
    assert "migration: 2 chunks carried into" in out
    assert "2 chunks computed, 2 reused, 0 repaired" in out
    assert "verified identical" in out
    assert "(largest worker)" in out
    # the same command again (e.g. after an interruption): no second migration, nothing redone
    mod.main(
        ["observe", "--zero-unit", "percent", "--workers", "2", "--migrate-from", old.dir.name]
    )
    out = capsys.readouterr().out
    assert f"migration from {old.dir.name} already done" in out
    assert "0 chunks computed, 4 reused, 0 repaired" in out


def test_m4_the_cli_stops_with_an_actionable_message_on_a_worker_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, euro: RealMarket
) -> None:
    from test_readiness_10a import _cli, _cli_inputs

    from amopt.validation import obs_cache as oc

    mod = _cli("research_cli_fail")
    monkeypatch.setattr(mod, "PANEL", Path(euro.params["panel"]))
    monkeypatch.setattr(mod, "OUT", tmp_path / "out")
    monkeypatch.setattr(mod, "OBS_CACHE", tmp_path / "observations")
    monkeypatch.setattr(mod.acq, "require_licence", lambda *a, **k: None)
    monkeypatch.setattr(mod, "_inputs", lambda *a, **k: _cli_inputs())
    monkeypatch.setattr(mod, "_binding", lambda *a, **k: dict(BINDING))
    monkeypatch.setattr(mod, "_market", lambda *a, **k: euro)
    real_build = oc.ObservationCache.build
    monkeypatch.setattr(
        oc.ObservationCache,
        "build",
        lambda self, mk, **k: real_build(self, mk, **k, _task=fail_second_sleep_third),
    )
    with pytest.raises(SystemExit) as ei:
        mod.main(["observe", "--zero-unit", "percent", "--workers", "2"])
    msg = str(ei.value)
    assert msg.startswith("STOP: observing sessions 20..39")
    assert "worker traceback (last lines)" in msg
    assert "ValueError: 2018-12-05 is not a session (injected)" in msg
    assert "chunk finished before it is kept (1/4)" in msg
    assert multiprocessing.active_children() == []


def test_w1_the_default_worker_count_is_memory_safe() -> None:
    from test_readiness_10a import _cli

    mod = _cli("research_cli_workers")
    f = mod.safe_workers
    # the benchmark's market (278,064 contracts, main 0.95 GiB) on a 16 GB, 10-core Mac: 6
    n, why = f(10, 16.0, 278_064, 0.95)
    assert n == 6
    assert "of a 8.0 GiB budget (50% of 16 GiB)" in why
    # twice and four times as many contracts: fewer workers, always within the budget
    for contracts, want in ((600_000, 5), (1_200_000, 2)):
        n, _ = f(10, 16.0, contracts, 0.95)
        assert n == want
        worker = mod.WORKER_BASE_GIB + mod.WORKER_KIB_PER_CONTRACT * contracts / 2**20
        assert 0.95 + mod.MAIN_MARGIN_GIB + n * worker <= 8.0
    assert f(4, 16.0, 278_064, 0.95)[0] == 2  # two cores left free
    assert f(2, 16.0, 278_064, 0.95)[0] == 1  # at least one
    assert f(64, 256.0, 278_064, 0.95)[0] == 6  # at most six
    assert f(10, 2.0, 278_064, 0.95)[0] == 1  # no budget: one worker, never zero
