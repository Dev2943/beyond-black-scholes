# ruff: noqa: E501  (fabricated synthetic result fixtures are kept on one line each)
"""Phase 10A: model selection, readiness checks and resumability (SYNTHETIC fixtures only)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from amopt.data.readiness import APPROVED_SPEC_SHA256, ESTIMATED_ROWS, check_estimate
from amopt.validation.model_selection import Criteria, mde, select

ROOT = Path(__file__).resolve().parents[2]


def _rows(n_days: int, gain: float, *, style: str = "european", noise: float = 0.3, seed: int = 0,
          cov_ok: bool = True, genuine_share: float = 1.0) -> list[dict[str, Any]]:  # fmt: skip
    rng = np.random.default_rng(seed)
    out = []
    for t in range(n_days):
        for _k in range(5):
            base = 1.5 + noise * rng.normal()
            pit = float(rng.uniform()) if cov_ok else float(rng.uniform(0.0, 0.3))
            r: dict[str, Any] = {"t": t, "u": "IDX", "style": style, "status": {}}
            for m, crps in (("persistence_dist", base + 0.1), ("frozen_iv", base),
                            ("cand", base - gain)):  # fmt: skip
                ok = m != "cand" or rng.uniform() < genuine_share
                r["status"][m] = 0 if ok else 3
                if ok:
                    r[m] = {"crps": crps, "c80": bool(0.1 < pit < 0.9) if m == "cand" else True,
                            "pit": pit if m == "cand" else float(rng.uniform())}  # fmt: skip
            out.append(r)
    return out


#: the counters a governed run records (forecast_eval): forecast time and the lookahead count
COUNTERS = {"cand:forecast_ms": 50, "frozen_iv:forecast_ms": 10, "cand:lookahead": 0,
            "frozen_iv:lookahead": 0, "persistence_dist:lookahead": 0}  # fmt: skip


def _run(
    rows: list[dict[str, Any]],
    *,
    reject: bool,
    md: float,
    stat: float,
    n_eff: int,
    horizon: int = 1,
) -> dict[str, Any]:
    tests = [{"candidate": "cand", "benchmark": b, "style": "european", "mean_diff": md, "stat": stat,
              "reject_holm": reject, "n_eff_dates": n_eff} for b in ("persistence_dist", "frozen_iv")]  # fmt: skip
    return {
        "status": "VALID",
        "horizon": horizon,
        "rows": rows,
        "tests": tests,
        "numerical": dict(COUNTERS),
    }


def _pair(run: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """The same synthetic evidence at both primary horizons."""
    return {1: run, 5: run | {"horizon": 5}}


def _year(t: int) -> int:
    return 2018 + t // 100


def test_a_clear_powered_calibrated_stable_winner_is_selected() -> None:
    rows = _rows(600, gain=0.5)
    run = _run(rows, reject=True, md=-0.5, stat=-12.0, n_eff=600)
    rep = select(_pair(run), candidates=["cand"], styles=["european"], year_of=_year)
    s = rep["styles"]["european"]
    assert s["selected"] == "cand", s["candidates"]["cand"]


@pytest.mark.parametrize(("change", "why"), [
    (dict(reject=False), "beats_frozen_iv"),
    (dict(n_eff=100), "powered_vs_frozen_iv"),
    (dict(stat=-1.5), "powered_vs_frozen_iv"),  # se 0.33: MDE far above 0.25
])  # fmt: skip
def test_statistical_and_power_failures_select_nothing(change: dict[str, Any], why: str) -> None:
    rows = _rows(600, gain=0.5)
    kw = dict(reject=True, md=-0.5, stat=-12.0, n_eff=600) | change
    run = _run(rows, **kw)
    s = select(_pair(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
        "european"
    ]
    assert s["selected"] is None
    assert s["platform_forecast"] == "benchmark:frozen_iv"
    assert s["candidates"]["cand"]["conditions"]["h1"][why] is False


def test_detectable_but_not_economic_improvements_select_nothing() -> None:
    rows = _rows(600, gain=0.1)  # below the 0.25 half-spread threshold
    run = _run(rows, reject=True, md=-0.1, stat=-12.0, n_eff=600)
    c = select(_pair(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
        "european"
    ]
    assert c["selected"] is None
    assert c["candidates"]["cand"]["conditions"]["h1"]["economic"] is False


def test_miscalibrated_or_unavailable_candidates_are_not_selected() -> None:
    for kw, key in ((dict(cov_ok=False), "calibration"), (dict(genuine_share=0.8), "availability")):
        rows = _rows(600, gain=0.5, **kw)
        run = _run(rows, reject=True, md=-0.5, stat=-12.0, n_eff=600)
        c = select(_pair(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
            "european"
        ]
        assert c["selected"] is None, key
        assert c["candidates"]["cand"]["conditions"]["h1"][key] is False


def test_an_unstable_improvement_is_not_selected() -> None:
    rows = _rows(600, gain=0.5)
    for r in rows:  # the improvement reverses in four of six years
        if _year(r["t"]) >= 2020:
            r["cand"]["crps"] += 1.5
    run = _run(rows, reject=True, md=-0.5, stat=-12.0, n_eff=600)
    c = select(_pair(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
        "european"
    ]
    assert c["candidates"]["cand"]["conditions"]["h1"]["stability"] is False


def test_selection_needs_valid_runs_at_every_primary_horizon() -> None:
    run = _run(_rows(100, gain=0.5), reject=True, md=-0.5, stat=-12.0, n_eff=600)
    with pytest.raises(ValueError, match="h = 5"):
        select({1: run}, candidates=["cand"], year_of=_year)
    with pytest.raises(ValueError, match="not VALID"):
        select(
            _pair(run) | {5: run | {"horizon": 5, "status": "INVALID"}},
            candidates=["cand"],
            year_of=_year,
        )


def test_mde_matches_the_normal_formula() -> None:
    from scipy.stats import norm

    assert mde(0.1, alpha=0.05, family_size=32, power=0.8) == pytest.approx(
        (norm.ppf(1 - 0.05 / 64) + norm.ppf(0.8)) * 0.1
    )
    assert mde(float("nan"), alpha=0.05, family_size=1, power=0.8) == float("inf")
    assert Criteria().economic_threshold == 0.25


def test_the_estimate_check_uses_the_owners_records(tmp_path: Path) -> None:
    assert ESTIMATED_ROWS == 80_628_011
    assert check_estimate(tmp_path)["status"] == "NO_ESTIMATE"
    parts: list[dict[str, Any]] = [
        {"key": f"p{k}", "rows": ESTIMATED_ROWS // 211} for k in range(210)
    ]
    parts.append({"key": "p210", "rows": ESTIMATED_ROWS - 210 * (ESTIMATED_ROWS // 211)})
    (tmp_path / "estimate.json").write_text(
        json.dumps({"spec_sha256": APPROVED_SPEC_SHA256, "parts": parts})
    )
    assert check_estimate(tmp_path)["status"] == "MATCH"
    parts[0]["rows"] += 1
    (tmp_path / "estimate.json").write_text(json.dumps({"spec_sha256": "x" * 64, "parts": parts}))
    rep = check_estimate(tmp_path)
    assert rep["status"] == "DIFFERENT"
    assert len(rep["problems"]) == 2


# ------------------------------------------------------------------ resumability
def _month_rows(d0: Any, n_days: int) -> list[dict[str, Any]]:
    from datetime import UTC, datetime, timedelta

    from amopt.data.calendar import TradingCalendar

    cal = TradingCalendar()
    out = []
    for d in list(cal.sessions(d0, d0 + timedelta(days=40)))[:n_days]:
        for k in range(6):
            out.append(
                dict(
                    contract_id=f"SPY-{k}",
                    underlying="SPY",
                    root="SPY",
                    expiry=d + timedelta(days=30),
                    right="C" if k % 2 else "P",
                    strike=270.0 + 2 * k,
                    exercise="A",
                    settle_timing="PM",
                    multiplier=100.0,
                    adjusted=False,
                    deliverable=None,
                    bid=2.0,
                    ask=2.1,
                    volume=1.0,
                    open_interest=1.0,
                    oi_date=d,
                    quote_ts=datetime(d.year, d.month, d.day, 19, 59, tzinfo=UTC),
                    published_ts=cal.open_utc(cal.next_session(d)),
                    trade_date=d,
                )
            )
    return out


def test_the_panel_build_resumes_after_an_interruption(tmp_path: Path) -> None:
    from datetime import date

    import pyarrow as pa
    import pyarrow.parquet as pq

    from amopt.forecasting.real_data import RealProtocol, prepare_panel

    p = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
    src = tmp_path / "n" / "option_quotes"
    src.mkdir(parents=True)
    spots: dict[str, dict[date, float]] = {"SPY": {}}
    for m in (4, 5, 6):
        rows = _month_rows(date(2019, m, 1), 15)
        rows = [r for r in rows if r["trade_date"].month == m]
        for r in rows:
            spots["SPY"][r["trade_date"]] = 276.0
        t = pa.Table.from_pylist(rows)
        with pq.ParquetWriter(src / f"2019-{m:02d}.parquet", t.schema) as w:
            for d in sorted({r["trade_date"] for r in rows}):  # one row group per day
                w.write_table(
                    pa.Table.from_pylist([r for r in rows if r["trade_date"] == d], schema=t.schema)
                )
    full = tmp_path / "full.parquet"
    list(prepare_panel(tmp_path / "n", spots, p, full, resume=False))
    part = tmp_path / "panel.parquet"
    g = prepare_panel(tmp_path / "n", spots, p, part)
    assert "2019-04" in next(g)  # first month done ... then the process "dies"
    g.close()
    lines = list(prepare_panel(tmp_path / "n", spots, p, part))
    assert any("2019-04: reused" in x for x in lines), lines
    assert not any("2019-05: reused" in x for x in lines)
    assert pq.read_table(part).equals(pq.read_table(full))
    again = list(prepare_panel(tmp_path / "n", spots, p, part))
    assert sum("reused" in x for x in again) == 3
    spots["SPY"][date(2019, 5, 2)] = 277.0  # a changed input invalidates every checkpoint
    changed = list(prepare_panel(tmp_path / "n", spots, p, part))
    assert not any("reused" in x for x in changed)


def test_an_interrupted_evaluation_resumes_with_identical_results(tmp_path: Path) -> None:
    from amopt.validation import forecast_eval as fe
    from amopt.validation.synthetic_market import generate

    mk, tables = generate("sticky_strike", n_days=90, holdout=10, seed=2)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    cfg = fe.EvalConfig(
        horizon=1,
        n_draws=20,
        initial_window=40,
        test_size=10,
        methods=("persistence", "persistence_dist", "frozen_iv"),
    )
    ref = fe.evaluate(mk, tables, obs, cfg)
    ck = tmp_path / "folds"
    first = fe.evaluate(mk, tables, obs, cfg, checkpoint=ck, run_key="k")
    files = sorted(ck.glob("fold-*.pkl"))
    assert len(files) == first["folds"] >= 3
    files[-1].unlink()  # the run "died" during its last fold
    log: list[str] = []
    again = fe.evaluate(mk, tables, obs, cfg, checkpoint=ck, run_key="k", progress=log.append)
    assert sum("reused from checkpoint" in x for x in log) == first["folds"] - 1

    def counts(r: dict[str, Any]) -> dict[str, Any]:  # timings (*_ms) differ between runs
        return {k: v for k, v in r["numerical"].items() if not k.endswith("_ms")}

    for r in (first, again):
        assert r["rows"] == ref["rows"]
        assert counts(r) == counts(ref)
    other = fe.evaluate(
        mk, tables, obs, cfg, checkpoint=ck, run_key="another binding", progress=log.append
    )
    assert other["rows"] == ref["rows"]
    assert sum("reused" in x for x in log) == first["folds"] - 1  # a different key reuses nothing


def test_calibration_rows_are_capped_to_the_nearest_expiries() -> None:
    from datetime import date, timedelta

    from amopt.forecasting.real_data import RealProtocol, _classify_day

    p = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
    assert p.calib_expiries_per_underlying == 6
    d = date(2019, 6, 3)
    rows = [dict(contract_id=f"X{e}-{k}", root="SPXW", expiry=d + timedelta(days=7 + 5 * e), right="C",
                 strike=2700.0 + 10 * k, settle_timing="PM", bid=10.0, ask=10.5)
            for e in range(10) for k in range(5)]  # fmt: skip
    out = _classify_day(rows, {"SPX": 2750.0}, p, d, {}, 100)
    calib_exp = {r["expiry"] for r in out if r["calib_ok"]}
    assert len(calib_exp) == 6
    assert max(calib_exp) == d + timedelta(days=7 + 5 * 5)
