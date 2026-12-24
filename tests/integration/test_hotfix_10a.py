# ruff: noqa: E501  (synthetic fixtures are kept on one line each)
"""Regression tests for the Phase 10A hotfix (owner's first real-data run, 2026-12-24).

H1: ``scripts/real/select.py`` shadowed the standard library's ``select`` module. On macOS
builds ``select`` is a lib-dynload extension, so ``python scripts/real/<any>.py`` put the
script folder first on sys.path and ``import subprocess`` (via pandas) loaded the script:
a circular import. Linux CI interpreters compile ``select`` in, which hid it.
See ``docs/phase10/hotfix-10a.md``. Synthetic fixtures only.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from amopt.data.adapters.optionmetrics import DistributionBatch
from amopt.data.calendar import TradingCalendar

ROOT = Path(__file__).resolve().parents[2]
REAL_SCRIPTS = sorted((ROOT / "scripts" / "real").glob("*.py"))

#: run a script like ``python <script>``, but resolve built-in stdlib modules through
#: sys.path FIRST: the macOS order, where ``select`` is a file in lib-dynload
MACOS_ORDER = """
import importlib.machinery, runpy, sys
from pathlib import Path
script = Path(sys.argv[1]).resolve()
sys.argv = [str(script), *sys.argv[2:]]
sys.path[0] = str(script.parent)
class PathFirst:
    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if "." not in name and name in sys.builtin_module_names and name in sys.stdlib_module_names:
            spec = importlib.machinery.PathFinder.find_spec(name, sys.path)
            if spec is not None and spec.origin and not spec.origin.startswith(sys.base_prefix):
                return spec
        return None
assert not {"select", "selectors", "subprocess"} & set(sys.modules)
sys.meta_path.insert(0, PathFirst)
runpy.run_path(str(script), run_name="__main__")
"""


def _run(args: list[str], cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=300, check=False)


def test_h1_no_script_shadows_a_standard_library_module() -> None:
    """A script's folder is sys.path[0] when it runs: its file names must not be stdlib
    module names, built-in ones included (they are files on other platforms)."""
    bad = [str(p.relative_to(ROOT)) for p in sorted((ROOT / "scripts").rglob("*.py"))
           if p.stem in sys.stdlib_module_names]  # fmt: skip
    assert bad == []
    assert (ROOT / "scripts/real/select_models.py").exists()
    assert not (ROOT / "scripts/real/select.py").exists()


@pytest.mark.parametrize("script", REAL_SCRIPTS, ids=lambda p: p.name)
def test_h1_each_real_script_starts_as_a_plain_subprocess(script: Path) -> None:
    """Exactly as in the Mac commands: ``python scripts/real/<x>.py``, without -P."""
    r = _run([sys.executable, str(script.relative_to(ROOT)), "--help"])
    assert r.returncode == 0, r.stderr[-2000:]
    assert "usage:" in r.stdout


@pytest.mark.parametrize("script", REAL_SCRIPTS, ids=lambda p: p.name)
def test_h1_each_real_script_starts_under_the_macos_import_order(
    tmp_path: Path, script: Path
) -> None:
    launcher = tmp_path / "macos_order.py"
    launcher.write_text(MACOS_ORDER)
    r = _run([sys.executable, str(launcher), str(script.relative_to(ROOT)), "--help"])
    assert r.returncode == 0, r.stderr[-2000:]
    assert "usage:" in r.stdout


def test_h1_the_macos_order_check_detects_a_stdlib_shadow(tmp_path: Path) -> None:
    """The check above can fail: a folder holding select.py breaks a script that imports
    subprocess, because the folder's file replaces the standard library module."""
    (tmp_path / "select.py").write_text("import subprocess\n")
    (tmp_path / "tool.py").write_text("import subprocess\nprint('usage: tool')\n")
    launcher = tmp_path / "macos_order.py"
    launcher.write_text(MACOS_ORDER)
    r = _run([sys.executable, str(launcher), str(tmp_path / "tool.py")], cwd=tmp_path)
    assert r.returncode != 0
    assert "module 'select'" in r.stderr or "partially initialized" in r.stderr, r.stderr[-1500:]


# ------------------------------------------------ H2: placeholder dividend dates
def _drow(decl: object, ex: object = "2019-03-15", **kw: object) -> dict[str, object]:
    r: dict[str, object] = {"secid": 109820, "record_date": "2019-03-18", "seq_num": 0, "ex_date": ex,
                            "amount": 1.23, "adj_factor": 1.0, "declare_date": decl,
                            "payment_date": "2019-04-30", "distr_type": "1", "frequency": "3",
                            "currency": "USD", "approx_flag": "0", "cancel_flag": "0"}  # fmt: skip
    return r | kw


def _norm(rows: list[dict[str, object]], cal: TradingCalendar | None = None) -> DistributionBatch:
    from amopt.data.adapters import optionmetrics as om

    return om.normalize_distributions(
        rows, ticker_by_secid={109820: "SPY"}, calendar=cal or TradingCalendar()
    )


def test_h2_a_1900_declaration_date_is_excluded_and_counted_not_a_crash() -> None:
    """de57cfd: CalendarCoverageError: 1900-01-01 is outside the calendar range."""
    b = _norm([_drow("1900-01-01"), _drow("2019-02-14", ex="2019-03-15", seq_num=1)])
    assert isinstance(b, DistributionBatch)
    assert len(b.dividends) == 1  # the genuine one is kept
    assert b.dividends[0].declaration_ts is not None
    assert b.excluded == {"declaration date invalid (placeholder or outside the calendar range)": 1}
    assert b.excluded_by_underlying == {
        "SPY": {"declaration date invalid (placeholder or outside the calendar range)": 1}
    }
    assert any("1900-01-01" in i for i in b.issues)


def test_h2_an_implausibly_early_declaration_is_never_used_lookahead() -> None:
    """Inside a wider calendar, a placeholder-like early date would make the amount public
    decades before its ex-date. It is treated as missing: excluded, never re-dated."""
    from datetime import date

    wide = TradingCalendar(start=date(1990, 1, 1))
    b = _norm([_drow("1990-01-02")], wide)
    assert b.dividends == []
    assert sum(b.excluded.values()) == 1
    assert "more than 366 days" in next(iter(b.excluded))


def test_h2_valid_declarations_keep_their_point_in_time_availability() -> None:
    from datetime import date

    from amopt.data.calendar import NEW_YORK

    b = _norm([_drow("2019-02-14")])
    d = b.dividends[0]
    assert d.declaration_ts is not None
    assert d.declaration_ts.astimezone(NEW_YORK).date() == date(
        2019, 2, 15
    )  # the next session's open
    assert b.excluded == {}
    assert b.flagged == {}


def test_h2_a_declaration_after_the_ex_date_is_kept_public_only_after_it() -> None:
    from datetime import date

    from amopt.data.calendar import NEW_YORK

    b = _norm([_drow("2019-03-20")])
    d = b.dividends[0]
    assert d.declaration_ts is not None
    assert d.declaration_ts.astimezone(NEW_YORK).date() == date(2019, 3, 21)
    assert list(b.flagged) == ["declaration after the ex-date (kept; public after the declaration)"]


def test_h2_placeholder_ex_record_and_payment_dates_do_not_crash() -> None:
    b = _norm([_drow("2019-02-14", payment_date="1900-01-01", record_date="1900-01-01"),
               _drow("2019-02-14", ex="1900-01-01", seq_num=2)])  # fmt: skip
    assert len(b.dividends) == 1
    d = b.dividends[0]
    assert d.pay_date is None
    assert d.record_date is None
    assert b.excluded == {"ex-date missing or outside the calendar range": 1}
    assert sum(b.flagged.values()) == 2


def test_h2_the_supporting_input_report_carries_the_counts() -> None:
    src = (ROOT / "src/amopt/forecasting/real_inputs.py").read_text()
    for k in ("dividends_excluded", "dividends_excluded_by_underlying", "dividends_flagged"):
        assert f'report["{k}"]' in src


def test_h2_supporting_inputs_survive_a_placeholder_declaration_end_to_end(tmp_path: Path) -> None:
    """The path that crashed on the owner's Mac (research.py prepare -> supporting_inputs ->
    normalize_distributions), on a minimal synthetic layout of the downloaded parts."""
    from datetime import date

    import pyarrow as pa
    import pyarrow.parquet as pq

    from amopt.forecasting.real_inputs import supporting_inputs

    full = tmp_path / "full"

    def part(ds: str, year: int, rows: list[dict[str, object]]) -> None:
        (full / ds).mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows), full / ds / f"{year}.parquet")

    sessions = [date(2019, 3, d) for d in (11, 12, 13, 14, 15, 18)]
    part("security_price", 2019, [{"secid": s, "date": d, "close": c, "low": c, "high": c, "cfadj": 1.0}
                                  for d in sessions for s, c in ((109820, 280.0), (108105, 2800.0))])  # fmt: skip
    divs = [_drow("1900-01-01"), _drow("2019-02-14", seq_num=1)]
    part("distribution", 2018, [])
    part("distribution", 2019, divs)
    part("zero_curve", 2019, [{"date": d, "days": 30, "rate": 2.4} for d in sessions])
    part("index_dividend", 2019, [{"secid": 108105, "date": d, "rate": 1.9} for d in sessions])
    inp = supporting_inputs(
        tmp_path, secids={"SPY": 109820, "SPX": 108105}, underlyings=["SPY", "SPX"],
        american={"SPY": True, "SPX": False}, years=[2019], last_day=date(2019, 3, 18),
        yield_window=(date(2019, 3, 11), date(2019, 3, 18)), zero_unit="percent",
    )  # fmt: skip
    assert inp.dividends["SPY"] == [(date(2019, 3, 15), 1.23, date(2019, 2, 15))]
    rep = inp.report
    assert rep["dividends_excluded"] == {
        "declaration date invalid (placeholder or outside the calendar range)": 1
    }
    assert rep["dividends_excluded_by_underlying"]["SPY"]


# --------------------------------- H3: coverage counts against sessions without quotes
def _dev_layout(out: Path, *, drop_extra: tuple[str, ...] = ()) -> None:
    """The owner's observed pattern: every XNYS session downloaded (manifest trade_dates =
    sessions); every row of an early-close session excluded by the approved rule, so the
    normalized development files have no rows for those sessions. ``drop_extra``: ordinary
    sessions also without quotes (an unexplained gap). Holdout files hold garbage."""
    import json
    import os
    from datetime import date

    import pyarrow as pa
    import pyarrow.parquet as pq

    from amopt.data.calendar import TradingCalendar
    from amopt.data.readiness import EARLY_CLOSE_REASON

    cal = TradingCalendar()
    q = out / "normalized" / "option_quotes"
    q.mkdir(parents=True)
    schema = pa.schema(
        [
            ("trade_date", pa.date32()),
            ("root", pa.string()),
            ("bid", pa.float64()),
            ("ask", pa.float64()),
        ]
    )
    months: dict[str, object] = {}
    parts: dict[str, object] = {}
    for y in range(2015, 2026):
        for m in range(1, 13):
            label = f"{y}-{m:02d}"
            end = date.fromordinal(date(y + (m == 12), m % 12 + 1, 1).toordinal() - 1)
            ss = cal.sessions(date(y, m, 1), end) if (y, m) <= (2025, 8) else []
            early = [d for d in ss if cal.is_early_close(d)]
            f = q / f"{label}.parquet"
            if y < 2024:
                with pq.ParquetWriter(f, schema) as w:
                    for d in ss:
                        if d not in early and d.isoformat() not in drop_extra:
                            w.write_table(
                                pa.table(
                                    {
                                        "trade_date": [d],
                                        "root": ["SPX"],
                                        "bid": [1.0],
                                        "ask": [1.1],
                                    },
                                    schema=schema,
                                )
                            )
            else:
                fd = os.open(f, os.O_WRONLY | os.O_CREAT)
                os.write(fd, b"holdout: never opened")
                os.close(fd)
            parts[f"option_price/{label}"] = {"rows": 10 * len(ss), "sha256": label}
            months[label] = {"dependencies": {"inputs": {f"option_price/{label}": label}}, "rows_in": 10 * len(ss),
                             "quotes": 10 * (len(ss) - len(early)), "trade_dates": len(ss),
                             "excluded_by_reason": {EARLY_CLOSE_REASON: 10 * len(early)} if early else {}}  # fmt: skip
    (out / "normalized" / "manifest.json").write_text(json.dumps({"months": months}))
    (out / "full").mkdir()
    (out / "full" / "manifest.json").write_text(json.dumps({"parts": parts}))


def test_h3_the_17_sessions_without_quotes_are_the_early_close_sessions(
    tmp_path: Path, forbid_holdout_reads: list[str]
) -> None:
    """de57cfd: quality found 17 sessions without quotes while coverage showed no short
    month and called the last month complete, explaining neither. Both now account for them."""
    from datetime import date

    from amopt.data.readiness import quality_report, shareable, verified_coverage

    _dev_layout(tmp_path)
    qr = quality_report(tmp_path / "normalized", holdout_start=date(2024, 1, 1))
    assert qr["sessions_with_quotes"] == 2247  # the owner's figures
    assert len(qr["sessions_without_quotes"]) == 17
    assert len(qr["sessions_without_quotes_early_close"]) == 17
    assert qr["sessions_without_quotes_unexplained"] == []
    assert "2018-12-24" in qr["sessions_without_quotes_early_close"]
    sh = shareable(qr)
    assert (
        sh["sessions_without_quotes_early_close"],
        sh["sessions_without_quotes_unexplained"],
    ) == (17, 0)
    cov = verified_coverage(tmp_path)
    assert cov.short_months() == {}
    assert cov.sessions_excluded_by_rule(before="2024-01") == 17
    rec = cov.record()
    assert rec["downloaded_dates"] == rec["xnys_sessions"]
    assert "last_month_complete" not in rec  # counts never claim completeness
    assert rec["last_month_short"] is False
    assert forbid_holdout_reads == []


def test_h3_an_unexplained_missing_session_is_reported_and_stops_the_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import importlib.util

    _dev_layout(tmp_path / "wrds", drop_extra=("2019-05-14",))
    spec = importlib.util.spec_from_file_location(
        "readiness_cli", ROOT / "scripts/real/readiness.py"
    )
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    monkeypatch.setattr(mod, "OUT", tmp_path / "wrds")
    with pytest.raises(SystemExit, match="not all explained"):
        mod.main(["quality"])
    out = capsys.readouterr().out
    assert (
        "sessions without quotes: 18 = 17 early-close (excluded by the approved rule) + 1 unexplained"
        in out
    )


def test_h3_the_quality_step_reconciles_with_coverage_when_all_are_early_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import importlib.util
    import json

    _dev_layout(tmp_path / "wrds")
    spec = importlib.util.spec_from_file_location(
        "readiness_cli2", ROOT / "scripts/real/readiness.py"
    )
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    monkeypatch.setattr(mod, "OUT", tmp_path / "wrds")
    mod.main(["quality"])
    mod.main(["coverage"])
    out = capsys.readouterr().out
    assert "17 early-close (excluded by the approved rule) + 0 unexplained" in out
    assert (
        "21 early-close sessions have no quotes by the approved rule" in out
    )  # 17 + 4 in the sealed months (calendar only)
    shared = sorted((tmp_path / "wrds/reports/shareable/quality").glob("*.json"))
    assert json.loads(shared[-1].read_text())["reconciliation"]["agrees"] is True
