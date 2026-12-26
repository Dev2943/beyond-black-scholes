# ruff: noqa: E501  (synthetic fixtures are kept on one line each)
"""Regression tests for the Phase 10A memory hotfix (owner's smoke run, 2026-12-24).

On the owner's 16 GB Mac the smoke test ran 76 minutes with 20 GB of swap. Causes, reproduced
on 866eceb (``docs/phase10/memory-hotfix-10a.md``):
- ``RealMarket.from_panel`` read the whole panel and made a Python dict per row (about 1.36 GiB
  per million rows, about 9 GiB for the owner's 6.8 million);
- smoke built the full market to observe 260 sessions;
- the American table cache kept every table (about 15 KiB each, one per American quote).
Synthetic fixtures only.
"""

from __future__ import annotations

import dataclasses
import json
import math
import subprocess
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from amopt.data.calendar import TradingCalendar
from amopt.data.expiry import classify_expiry
from amopt.forecasting.engine import ContractSpec, DividendInfo, QuoteBlock, TableCache
from amopt.forecasting.real_data import PANEL_SCHEMA, RealMarket, RealProtocol, session_days
from amopt.validation.synthetic_panel import SyntheticPanel, panel_inputs, write_synthetic_panel

ROOT = Path(__file__).resolve().parents[2]
PROTO = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, np.ndarray):
        return (
            isinstance(b, np.ndarray)
            and a.dtype == b.dtype
            and np.array_equal(a, b, equal_nan=True)
        )
    if dataclasses.is_dataclass(a) and not isinstance(a, type):
        return type(a) is type(b) and all(
            _same(getattr(a, f.name), getattr(b, f.name)) for f in dataclasses.fields(a)
        )
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list | tuple):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, float) and math.isnan(a):
        return isinstance(b, float) and math.isnan(b)
    return bool(a == b)


def _oracle(
    panel: Path, protocol: RealProtocol, *, spots: Any, dividends: Any, curves: Any
) -> RealMarket:
    """The whole-table loader of 866eceb (to_pylist), verbatim in substance: the reference.
    One deliberate addition (Phase 10A calendar hotfix): the quotes of a contract whose
    expiry is not a session and has no documented rule are excluded (the contract keeps its
    number), as ``amopt.data.expiry`` requires; 866eceb would have raised on them later."""
    cal = TradingCalendar()
    t = pq.read_table(panel)
    if t.num_rows and max(t.column("date").to_pylist()) >= protocol.holdout_start:
        raise ValueError("the panel contains holdout days: rebuild it")
    days = session_days(protocol.start, protocol.validation_end, cal)
    idx = {d: i for i, d in enumerate(days)}

    def day_index(d: date) -> int:
        if d in idx:
            return idx[d]
        if d <= days[-1]:
            return idx[cal.next_session(d)] if d >= days[0] else 0
        return len(days) - 1 + cal.sessions_between(days[-1], d)

    cid_of: dict[str, int] = {}
    contracts: list[ContractSpec] = []
    exp_dates: dict[int, date] = {}
    per_day: dict[int, list[tuple[int, float, float, bool, bool]]] = defaultdict(list)
    for r in t.to_pylist():
        i = idx.get(r["date"])
        if i is None:
            continue
        k = r["contract_id"]
        if k not in cid_of:
            cid_of[k] = len(contracts)
            contracts.append(ContractSpec(len(contracts), r["underlying"], r["american"], r["call"], r["strike"],
                                          day_index(r["expiry"]), i, root=r["root"], settlement=r["settlement"], key=k))  # fmt: skip
            exp_dates[cid_of[k]] = r["expiry"]
        if not classify_expiry(cal, r["expiry"], r["settlement"]).resolved:
            continue  # the calendar hotfix's exclusion: never observed, never shifted
        per_day[i].append(
            (cid_of[k], r["bid"] or 0.0, r["ask"] or 0.0, bool(r["origin_ok"]), bool(r["calib_ok"]))
        )
    quotes = []
    for i in range(len(days)):
        q = per_day.get(i, [])
        quotes.append(QuoteBlock(np.array([x[0] for x in q], np.int64), np.array([x[1] for x in q], float),
                                 np.array([x[2] for x in q], float), np.array([x[3] for x in q], bool),
                                 np.array([x[4] for x in q], bool)))  # fmt: skip
    sp = {
        u: np.array([spots.get(u, {}).get(d, math.nan) for d in days]) for u in protocol.underlyings
    }
    divs = {
        u: [DividendInfo(u, day_index(ex), float(a), day_index(k)) for ex, a, k in v]
        for u, v in dividends.items()
    }
    cv = {idx[d]: list(c) for d, c in curves.items() if d in idx}
    return RealMarket(
        days,
        contracts,
        quotes,
        sp,
        divs,
        cv,
        dict(protocol.index_yield),
        len(days),
        exp_dates,
        _cal=cal,
    )


def _awkward_panel(tmp: Path) -> SyntheticPanel:
    """A small synthetic panel plus every awkward case of a real file: a row group holding
    two sessions, null bid/ask/flags, a row on a non-session date, a row group out of date
    order, a contract first seen in a later row group at an EARLIER date, and an expiry on a
    non-session after the development period."""
    base = write_synthetic_panel(
        tmp / "base.parquet", end=date(2015, 2, 27), rows_per_session={"SPX": 16, "SPY": 12}
    )
    t = pq.read_table(base.path)
    d = t.column("date").to_pylist()
    first = t.filter(pa.array([x <= date(2015, 2, 13) for x in d]))
    late = t.filter(pa.array([x > date(2015, 2, 13) for x in d]))
    row = first.slice(0, 1).to_pylist()[0]

    def rows(**kw: Any) -> pa.Table:
        return pa.Table.from_pylist([row | kw], schema=PANEL_SCHEMA)

    extra = [
        rows(
            date=date(2015, 2, 2),
            contract_id="SPX|X|null",
            bid=None,
            ask=None,
            origin_ok=None,
            calib_ok=None,
        ),
        rows(date=date(2015, 2, 7), contract_id="SPX|X|saturday"),  # not a session: dropped
        rows(
            date=date(2015, 2, 20),
            contract_id="SPY|X|late-first",
            underlying="SPY",
            american=True,
            expiry=date(2024, 1, 6),
        ),
    ]
    out = tmp / "awkward.parquet"
    with pq.ParquetWriter(out, PANEL_SCHEMA) as w:
        two = first.filter(
            pa.array(
                [
                    x in (date(2015, 1, 2), date(2015, 1, 5))
                    for x in first.column("date").to_pylist()
                ]
            )
        )
        w.write_table(two, row_group_size=10**6)  # one row group, two sessions
        w.write_table(
            first.filter(
                pa.array([x > date(2015, 1, 5) for x in first.column("date").to_pylist()])
            ),
            row_group_size=500,
        )
        w.write_table(late, row_group_size=500)
        for e in extra:
            w.write_table(e)
        # out of date order, and the contract first seen above (2015-02-20) quoted earlier
        w.write_table(
            rows(
                date=date(2015, 1, 7),
                contract_id="SPY|X|late-first",
                underlying="SPY",
                american=True,
                expiry=date(2024, 1, 6),
            )
        )
    return dataclasses.replace(base, path=out)


def test_m1_the_streaming_loader_equals_the_whole_table_loader(tmp_path: Path) -> None:
    p = _awkward_panel(tmp_path)
    new = RealMarket.from_panel(p.path, PROTO, **panel_inputs(p))  # type: ignore[arg-type]
    old = _oracle(p.path, PROTO, **panel_inputs(p))
    for f in (
        "days",
        "_contracts",
        "_quotes",
        "_spot",
        "_divs",
        "_curves",
        "_yields",
        "holdout_start",
        "_expiry_dates",
    ):
        assert _same(getattr(new, f), getattr(old, f)), f
    late = next(c for c in new.contracts if c.key == "SPY|X|late-first")
    assert new.days[late.listed] == date(2015, 2, 20)  # first in FILE order, as before
    # its expiry (a Saturday after the development period) has no settlement rule: its two
    # quotes are excluded and counted, the contract keeps its number and its day index
    ex = new.params["expiry_exclusions"]
    assert ex["rows"] == 2
    assert ex["contracts"] == 1
    assert ex["by_root_expiry_settlement_kind"] == {
        f"{late.root}|2024-01-06|{late.settlement}|weekend": 2
    }
    assert not any(late.cid in q.cids for q in new._quotes)
    assert late.expiry == len(new.days) - 1 + TradingCalendar().sessions_between(
        new.days[-1], date(2024, 1, 5)
    )
    assert all("saturday" not in c.key for c in new.contracts)


def test_m1_through_is_an_exact_prefix_of_the_full_market(tmp_path: Path) -> None:
    """Smoke loads only the sessions it needs: the same as truncating the full market."""
    p = _awkward_panel(tmp_path)
    full = RealMarket.from_panel(p.path, PROTO, **panel_inputs(p))  # type: ignore[arg-type]
    for through in (date(2015, 1, 12), date(2015, 2, 7), date(2015, 2, 27)):
        part = RealMarket.from_panel(p.path, PROTO, through=through, **panel_inputs(p))  # type: ignore[arg-type]
        t = len(part.days) - 1
        assert part.days[-1] <= through
        assert t + 1 == len(full.days) or full.days[t + 1] > through
        ref = full.truncated(t)
        for f in ("days", "_quotes", "_spot", "_divs", "_curves", "holdout_start"):
            assert _same(getattr(part, f), getattr(ref, f)), (through, f)
        n = len(part.contracts)
        assert _same(list(part.contracts), list(full.contracts[:n]))  # same numbering
        assert all(part._expiry_dates[i] == full._expiry_dates[i] for i in range(n))
        assert all(q.cids.size == 0 or q.cids.max() < n for q in part._quotes)


def test_m1_holdout_rows_are_refused_with_or_without_statistics(tmp_path: Path) -> None:
    p = write_synthetic_panel(
        tmp_path / "p.parquet", end=date(2015, 1, 30), rows_per_session={"SPX": 4}
    )
    t = pq.read_table(p.path)
    bad = t.slice(0, 1).to_pylist()[0] | {"date": date(2024, 1, 2)}
    for stats in (True, False):
        out = tmp_path / f"holdout-{stats}.parquet"
        with pq.ParquetWriter(out, PANEL_SCHEMA, write_statistics=stats) as w:
            w.write_table(t)
            w.write_table(pa.Table.from_pylist([bad], schema=PANEL_SCHEMA))
        with pytest.raises(ValueError, match="holdout days"):
            RealMarket.from_panel(out, PROTO, **panel_inputs(p))  # type: ignore[arg-type]
        with pytest.raises(
            ValueError, match="holdout days"
        ):  # also when the row is after `through`
            RealMarket.from_panel(out, PROTO, through=date(2015, 1, 9), **panel_inputs(p))  # type: ignore[arg-type]


_PEAK = """
import pickle, resource, sys, json
from pathlib import Path
from amopt.forecasting.real_data import RealMarket, RealProtocol
inp = pickle.load(open(sys.argv[2], "rb"))
proto = RealProtocol.from_toml(Path(sys.argv[3]))
base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
mk = RealMarket.from_panel(Path(sys.argv[1]), proto, **inp)
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
scale = 2**30 if sys.platform == "darwin" else 2**20
print(json.dumps({"growth_gib": (peak - base) / scale, "rows": int(mk.params["rows"])}))
"""


def test_m1_loader_memory_is_bounded(tmp_path: Path) -> None:
    """600,000 rows: the whole-table loader grew about 0.8 GiB (1.36 GiB per million rows,
    measured on 866eceb); the streaming loader must stay well below 0.25 GiB."""
    import pickle

    p = write_synthetic_panel(tmp_path / "p.parquet", end=date(2015, 10, 2))
    (tmp_path / "in.pkl").write_bytes(pickle.dumps(panel_inputs(p)))
    (tmp_path / "peak.py").write_text(_PEAK)
    r = subprocess.run([sys.executable, str(tmp_path / "peak.py"), str(p.path), str(tmp_path / "in.pkl"),
                        str(ROOT / "configs/real/protocol.toml")], capture_output=True, text=True, timeout=600, check=False)  # fmt: skip
    assert r.returncode == 0, r.stderr[-2000:]
    got = json.loads(r.stdout.strip().splitlines()[-1])
    assert got["rows"] >= 550_000
    assert got["growth_gib"] < 0.25, got


def test_m1_the_loader_reports_progress(tmp_path: Path) -> None:
    p = write_synthetic_panel(
        tmp_path / "p.parquet", end=date(2015, 3, 31), rows_per_session={"SPX": 6}
    )
    lines: list[str] = []
    RealMarket.from_panel(p.path, PROTO, progress=lines.append, **panel_inputs(p))  # type: ignore[arg-type]
    assert sum(ln.startswith("panel: row group") for ln in lines) >= 10
    assert lines[-1].startswith("market: ")
    assert "peak memory" in lines[-1]


# ----------------------------------------------------------------- the table cache
def _contract(cid: int, K: float = 200.0, expiry: int = 40) -> ContractSpec:
    return ContractSpec(
        cid, "SPY", True, False, K, expiry, 0, root="SPY", settlement="PM", key=str(cid)
    )


def test_m2_the_table_cache_is_bounded_and_least_recently_used_goes_first() -> None:
    tc = TableCache(rate=float("nan"), max_tables=3)
    cs = [_contract(i, 190.0 + i) for i in range(5)]
    for c in cs[:3]:
        tc.get(c, 0, 1 / 252, 0.01, (), 0.03, 0.15)
    tc.get(cs[0], 0, 1 / 252, 0.01, (), 0.03, 0.15)  # used again: most recent
    tc.get(cs[3], 0, 1 / 252, 0.01, (), 0.03, 0.15)
    assert len(tc.tables) == 3
    assert {k[0] for k in tc.tables} == {0, 2, 3}  # contract 1 was least recently used
    assert tc.built == 4


def test_m2_memoized_observation_values_equal_the_table_path() -> None:
    from amopt.forecasting.american_table import build_table

    full = TableCache(rate=float("nan"))
    memo = TableCache(rate=float("nan"), max_tables=4, memo_observations=True)
    for i in range(6):
        c = _contract(i, 195.0 + 2 * i)
        args = (c, 3, 1 / 252, 0.012, ((0.05, 0.9),), 0.031, 0.12, 4.2 + 0.3 * i, 201.5)
        a, b = full.observed_iv(*args), memo.observed_iv(*args)
        tb = build_table(c.strike, 0.12, 0.031, 0.012, call=False, dividends=((0.05, 0.9),))
        assert _same(a, b)
        assert _same(a, float(tb.implied_vol(4.2 + 0.3 * i, 201.5)))
        assert _same(memo.observed_iv(*args), b)  # a hit: the identical value
    assert len(memo.tables) == 0
    assert len(memo.iv_memo) == 6
    assert memo.memo_hits == 6
    # any differing input is a different key: recomputed, never served from the memo
    c = _contract(0, 195.0)
    memo.observed_iv(c, 3, 1 / 252, 0.012, ((0.05, 0.95),), 0.031, 0.12, 4.2, 201.5)
    assert len(memo.iv_memo) == 7


def test_m2_a_memoized_failure_is_counted_again_like_a_rebuild(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from amopt.forecasting import engine
    from amopt.forecasting.american_table import TableError

    def boom(*a: Any, **k: Any) -> Any:
        raise TableError("synthetic failure")

    monkeypatch.setattr(engine, "build_table", boom)
    for tc in (
        TableCache(rate=float("nan")),
        TableCache(rate=float("nan"), memo_observations=True),
    ):
        args = (_contract(1), 3, 1 / 252, 0.01, (), 0.03, 0.12, 4.0, 200.0)
        assert math.isnan(tc.observed_iv(*args))
        assert math.isnan(tc.observed_iv(*args))
        assert tc.failures == {"TableError": 2}


# ------------------------------------------------------------- parallel observation
def test_m3_parallel_observation_equals_serial(tmp_path: Path) -> None:
    from amopt.validation import forecast_eval as fe

    p = write_synthetic_panel(
        tmp_path / "p.parquet", end=date(2015, 1, 16), rows_per_session={"SPX": 24, "SPY": 6}
    )
    mk = RealMarket.from_panel(p.path, PROTO, through=date(2015, 1, 16), **panel_inputs(p))  # type: ignore[arg-type]
    last = mk.n_days - 1
    serial = fe.observe_all(mk, TableCache(rate=float("nan")), last)  # type: ignore[arg-type]
    tp = TableCache(rate=float("nan"), max_tables=64, memo_observations=True)
    lines: list[str] = []
    par = fe.observe_all(mk, tp, last, workers=2, progress=lines.append)  # type: ignore[arg-type]
    assert list(par) == list(serial)
    assert _same(par, serial)
    assert len(tp.iv_memo) == sum(
        int(mk.contracts[int(c)].american)
        for o in serial.values()
        for c in o.cids
        if o.bid[list(o.cids).index(c)] > 0
    )
    assert lines
    assert "observed" in lines[-1]
    # the leakage checks' re-observation: served by the memo, identical
    hits = tp.memo_hits
    again = fe.observe_all(mk.truncated(last), tp, last)  # type: ignore[arg-type]
    assert _same(again, serial)
    assert tp.memo_hits > hits


# --------------------------------------------------------------- the workflow wiring
def test_m4_the_governed_run_uses_the_bounded_cache_and_the_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_pr12_review import _registered, _run, _stub

    from amopt.validation import forecast_eval as fe

    _stub(monkeypatch)
    seen: dict[str, Any] = {}

    def observe(mk: Any, tables: TableCache, last: int, **k: Any) -> dict[int, Any]:
        seen.update(k, max_tables=tables.max_tables, memo=tables.memo_observations)
        return {}

    monkeypatch.setattr(fe, "observe_all", observe)
    p, reg = _registered(tmp_path)
    from amopt.validation import real_research as rr

    real = rr.run_registered

    def with_workers(**kw: Any) -> Any:
        return real(**kw, observe_workers=3)

    monkeypatch.setattr(rr, "run_registered", with_workers)
    out = _run(p, reg, tmp_path)
    assert out["status"] == "VALID"
    assert seen["workers"] == 3
    assert seen["max_tables"] == 4096
    assert seen["memo"] is True
    assert callable(seen["progress"]) or seen["progress"] is None


def test_m4_smoke_loads_only_its_sessions_and_projects_the_full_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import importlib.util
    from types import SimpleNamespace

    p = write_synthetic_panel(
        tmp_path / "panel.parquet", end=date(2015, 2, 27), rows_per_session={"SPX": 30, "SPY": 6}
    )
    spec = importlib.util.spec_from_file_location(
        "research_cli_mem", ROOT / "scripts/real/research.py"
    )
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    inp = SimpleNamespace(
        **panel_inputs(p),
        report={},
        yields={"SPX": 0.018},
        local_issues=["SPY ex 2019-03-15: amount 1.23; ...; no dividend lost"],
    )
    monkeypatch.setattr(mod, "PANEL", p.path)
    monkeypatch.setattr(mod.acq, "require_licence", lambda *a, **k: None)
    monkeypatch.setattr(mod, "_inputs", lambda *a, **k: inp)
    monkeypatch.setattr(mod, "_binding", lambda *a, **k: {})
    loaded: list[Any] = []
    real = RealMarket.from_panel

    def spy(*a: Any, **k: Any) -> RealMarket:
        loaded.append(k.get("through"))
        return real(*a, **k)

    monkeypatch.setattr(mod.RealMarket, "from_panel", spy)
    mod.main(["smoke", "--zero-unit", "percent", "--sessions", "8", "--workers", "1"])
    out = capsys.readouterr().out
    assert loaded == [
        session_days(PROTO.start, PROTO.validation_end)[7]
    ]  # the 8th session, not 2,264
    assert "smoke: observing 8 sessions" in out
    assert "projection for one evaluation run" in out
    assert "American quotes" in out
    assert "no target was scored" in out
    # the private dividend diagnostics are written next to the panel, never printed
    assert (p.path.parent / "dividend-issues.local.txt").read_text().startswith("SPY ex 2019-03-15")
    assert "2019-03-15" not in out


# ------------------------------------------------------- the three excluded SPY dividends
def test_m5_excluded_dividends_are_classified_as_duplicate_or_lost(tmp_path: Path) -> None:
    """A placeholder-dated row on an ex-date that also has a KEPT dividend loses nothing (a
    vendor duplicate); one without is a dividend the market will not know. Counted in the
    shareable report; the dates go to the private diagnostics only."""
    from test_hotfix_10a import _drow

    from amopt.forecasting.real_inputs import supporting_inputs

    full = tmp_path / "full"

    def part(ds: str, year: int, rows: list[dict[str, object]]) -> None:
        (full / ds).mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows), full / ds / f"{year}.parquet")

    sessions = [date(2019, 3, d) for d in (11, 12, 13, 14, 15, 18)] + [
        date(2019, 6, d) for d in (17, 18, 19, 20, 21)
    ]
    part("security_price", 2019, [{"secid": s, "date": d, "close": c, "low": c, "high": c, "cfadj": 1.0}
                                  for d in sessions for s, c in ((109820, 280.0), (108105, 2800.0))])  # fmt: skip
    part("distribution", 2018, [])
    part(
        "distribution",
        2019,
        [
            _drow("2019-02-14", seq_num=1),  # kept, 2019-03-15
            _drow("1900-01-01", seq_num=2),  # same ex-date: duplicate
            _drow("1900-01-01", ex="2019-06-21"),
        ],
    )  # alone: lost
    part("zero_curve", 2019, [{"date": d, "days": 30, "rate": 2.4} for d in sessions])
    part("index_dividend", 2019, [{"secid": 108105, "date": d, "rate": 1.9} for d in sessions])
    inp = supporting_inputs(
        tmp_path, secids={"SPY": 109820, "SPX": 108105}, underlyings=["SPY", "SPX"],
        american={"SPY": True, "SPX": False}, years=[2019], last_day=date(2019, 6, 21),
        yield_window=(date(2019, 3, 11), date(2019, 6, 21)), zero_unit="percent",
    )  # fmt: skip
    assert inp.report["dividends_excluded_declaration"] == {
        "with_a_kept_dividend_on_the_same_ex_date": 1,
        "without_one (dividends unknown to the market)": 1,
    }
    assert any("2019-03-15" in x and "no dividend lost" in x for x in inp.local_issues)
    assert any("2019-06-21" in x and "unknown to the market" in x for x in inp.local_issues)
    assert "2019" not in json.dumps(inp.report["dividends_excluded_declaration"])


# ------------------------------------------------ found by the fold benchmark: GARCH overflow
def test_m6_garch_no_longer_crashes_on_constant_volatility_returns() -> None:
    """866eceb: fit_garch raised OverflowError (math.exp in the likelihood) on 2 of 20 iid
    return series; one such fold would have ended a governed run. The region is now scored
    infeasible, like a non-positive variance path; every other likelihood value is unchanged."""
    from amopt.forecasting.timeseries import fit_garch

    for seed in range(20):
        g = fit_garch(np.random.default_rng(seed).normal(0.0003, 0.0107, 820))
        assert 0 <= g.alpha < 1
        assert 0 <= g.beta < 1
        assert g.alpha + g.beta < 1
        assert np.all(np.isfinite(g.sigma2))


def test_m6_an_arithmetic_error_in_a_fit_is_a_fit_failure_not_a_crash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from amopt.forecasting import methods
    from amopt.validation import forecast_eval as fe
    from amopt.validation.synthetic_market import generate

    def boom(*a: Any, **k: Any) -> Any:
        raise OverflowError("math range error")

    monkeypatch.setattr(methods, "fit_garch", boom)
    mk, tables = generate("sticky_strike", n_days=90, holdout=10, seed=2)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    fitted, failed, _, _ = fe._fit_all(mk, obs, ("garch", "frozen_iv"), 60, 1)
    assert "garch" in failed
    assert failed["garch"].startswith("OverflowError")
    assert "frozen_iv" in fitted
