"""Regression tests for the PR #13 corrective review (owner's review of 2026-12-24).

Each test reproduces a confirmed defect of 803de59 (``docs/phase10/review-pr13.md``) and
checks the correction. Synthetic fixtures only; no licensed data.
"""

# ruff: noqa: E501
from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


# ----------------------------------------------------------------- F1 coverage
def test_f1_the_holdout_read_guard_catches_every_open_route(
    tmp_path: Path, owner_layout: Callable[..., None], forbid_holdout_reads: list[str]
) -> None:
    """The guard behind the "never opened" assertions: each read route raises and is logged."""
    import pyarrow.parquet as pq

    owner_layout(tmp_path)
    f = tmp_path / "normalized/option_quotes/2025-03.parquet"
    routes = (
        f.read_bytes,
        lambda: open(f, "rb"),  # noqa: SIM115  (the guard must refuse it)
        lambda: pq.ParquetFile(f),
        lambda: pq.read_table(f),
    )
    for fn in routes:
        with pytest.raises(PermissionError):
            fn()
    assert len(forbid_holdout_reads) == 4
    assert (
        (tmp_path / "normalized/option_quotes/2023-03.parquet")
        .read_bytes()
        .startswith(b"not parquet")
    )


def test_f1_empty_partitions_are_not_holdout_coverage(
    tmp_path: Path, owner_layout: Callable[..., None], forbid_holdout_reads: list[str]
) -> None:
    """803de59 read coverage from file names: the owner's 132 files gave a 24-month holdout
    ending 2025-12-31. Coverage now comes from the verified manifests; no file is opened."""
    from amopt.data.readiness import verified_coverage
    from amopt.forecasting.real_data import RealProtocol, holdout_months, holdout_sessions

    owner_layout(tmp_path)
    p = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
    cov = verified_coverage(tmp_path)
    assert (cov.first_month, cov.last_month, len(cov.covered)) == ("2015-01", "2025-08", 128)
    assert cov.empty == ("2025-09", "2025-10", "2025-11", "2025-12")
    assert not cov.last_month_short
    assert cov.end == date(2025, 8, 31)
    hm = holdout_months(tmp_path / "normalized", p)
    assert (hm[0], hm[-1], len(hm)) == ("2024-01", "2025-08", 20)
    s = holdout_sessions(tmp_path / "normalized", p)
    assert s[0] == date(2024, 1, 2)
    assert s[-1] == date(2025, 8, 29)
    assert forbid_holdout_reads == []


def test_f1_coverage_record_is_shareable_and_fingerprinted(
    tmp_path: Path, owner_layout: Callable[..., None]
) -> None:
    from amopt.data.adapters.optionmetrics_acquire import assert_shareable
    from amopt.data.readiness import verified_coverage

    owner_layout(tmp_path)
    cov = verified_coverage(tmp_path)
    rec = cov.record() | {"fingerprint": cov.fingerprint()}
    assert_shareable(rec)
    assert rec["last_month"] == "2025-08"
    assert rec["empty_months"][0] == "2025-09"
    assert len(cov.fingerprint()) == 64


def test_f1_a_partial_last_month_is_reported_not_hidden(
    tmp_path: Path, owner_layout: Callable[..., None]
) -> None:
    from amopt.data.readiness import verified_coverage

    owner_layout(tmp_path)
    mp = tmp_path / "normalized" / "manifest.json"
    m = json.loads(mp.read_text())
    m["months"]["2025-08"]["trade_dates"] = 15
    mp.write_text(json.dumps(m))
    cov = verified_coverage(tmp_path)
    assert cov.last_month == "2025-08"
    assert cov.last_month_short
    assert cov.short_months() == {"2025-08": (15, 21)}


@pytest.mark.parametrize(
    ("corrupt", "message"),
    [
        ("no_normalized_manifest", "missing"),
        ("no_acquisition_manifest", "missing"),
        ("other_download", "another download"),
        ("row_mismatch", "downloaded"),
        ("unlisted_file", "without a normalization manifest entry"),
        ("interior_gap", "empty months inside the coverage"),
        ("missing_count", "lacks trade_dates"),
    ],
)
def test_f1_coverage_requires_agreeing_verified_manifests(
    tmp_path: Path, corrupt: str, message: str, owner_layout: Callable[..., None]
) -> None:
    from amopt.data.readiness import CoverageError, verified_coverage

    owner_layout(tmp_path)
    nm, am = tmp_path / "normalized" / "manifest.json", tmp_path / "full" / "manifest.json"
    n, a = json.loads(nm.read_text()), json.loads(am.read_text())
    if corrupt == "no_normalized_manifest":
        nm.unlink()
    elif corrupt == "no_acquisition_manifest":
        am.unlink()
    elif corrupt == "other_download":
        a["parts"]["option_price/2025-08"]["sha256"] = "changed"
    elif corrupt == "row_mismatch":
        a["parts"]["option_price/2024-03"]["rows"] += 1
    elif corrupt == "unlisted_file":
        (tmp_path / "normalized" / "option_quotes" / "2026-01.parquet").write_bytes(b"x")
    elif corrupt == "interior_gap":
        n["months"]["2019-05"].update(quotes=0, trade_dates=0)
    elif corrupt == "missing_count":
        del n["months"]["2016-02"]["trade_dates"]
    if nm.exists():
        nm.write_text(json.dumps(n))
    if am.exists():
        am.write_text(json.dumps(a))
    with pytest.raises(CoverageError, match=message):
        verified_coverage(tmp_path)


# ------------------------------------------------- F2-F4 selection (synthetic rows)
COUNTERS = {"cand:forecast_ms": 50, "cand2:forecast_ms": 50, "frozen_iv:forecast_ms": 10,
            "cand:lookahead": 0, "cand2:lookahead": 0, "frozen_iv:lookahead": 0}  # fmt: skip


def _sel_rows(
    n_days: int, *, cand: dict[str, tuple[float, float, float, int]], seed: int = 0
) -> list[dict[str, object]]:
    """``cand``: name -> (gain, fallback share, share of HARD targets it skips, skip status).
    Hard targets (CRPS 20 for everyone) are a fixed 4% of targets."""
    import numpy as np

    rng = np.random.default_rng(seed)
    out: list[dict[str, object]] = []
    for t in range(n_days):
        for _k in range(5):
            base = 1.5 + 0.3 * rng.normal()
            hard = rng.uniform() < 0.04
            if hard:
                base = 20.0
            pit = float(rng.uniform())
            r: dict[str, object] = {"t": t, "u": "IDX", "style": "european"}
            status: dict[str, int] = {"persistence_dist": 0, "frozen_iv": 0}
            r["persistence_dist"] = {"crps": base + 0.1, "c80": True, "pit": pit}
            r["frozen_iv"] = {"crps": base, "c80": True, "pit": pit}
            for name, (gain, fb, skip, skip_status) in cand.items():
                s = skip_status if (hard and skip) else (1 if rng.uniform() < fb else 0)
                status[name] = s
                if s in (0, 1):
                    r[name] = {"crps": base - gain, "c80": bool(0.1 < pit < 0.9), "pit": pit}
            r["status"] = status
            out.append(r)
    return out


def _sel_run(
    rows: list[dict[str, object]],
    names: tuple[str, ...] = ("cand",),
    H: int = 1,
    numerical: Mapping[str, object] | None = None,
) -> dict[str, object]:
    tests = [{"candidate": c, "benchmark": b, "style": "european", "mean_diff": -0.5, "stat": -12.0,
              "reject_holm": True, "n_eff_dates": 600} for c in names for b in ("persistence_dist", "frozen_iv")]  # fmt: skip
    return {"status": "VALID", "horizon": H, "rows": rows, "tests": tests,
            "numerical": dict(COUNTERS) if numerical is None else dict(numerical)}  # fmt: skip


def _both(run: dict[str, object]) -> dict[int, dict[str, object]]:
    return {1: run, 5: run | {"horizon": 5}}


def _year(t: int) -> int:
    return 2018 + t // 100


def test_f2_fallback_forecasts_are_not_genuine_predictions() -> None:
    """803de59 counted FALLBACK as genuine: a candidate falling back on 30% of targets passed
    availability and was selected."""
    from amopt.validation.model_selection import select

    run = _sel_run(_sel_rows(600, cand={"cand": (0.5, 0.3, 0.0, 0)}))
    s = select(_both(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
        "european"
    ]
    h = s["candidates"]["cand"]["conditions"]["h1"]
    assert h["availability"] is False
    assert s["selected"] is None
    assert h["stats"]["fallback_share"] == pytest.approx(0.3, abs=0.02)
    assert h["stats"]["genuine"] < 0.75 * h["stats"]["eligible"]
    # without fallbacks the same candidate is selected: only the fallbacks made the difference
    run = _sel_run(_sel_rows(600, cand={"cand": (0.5, 0.0, 0.0, 0)}))
    assert (
        select(_both(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
            "european"
        ]["selected"]
        == "cand"
    )


def test_f2_calibration_uses_genuine_forecasts_only() -> None:
    from amopt.validation.model_selection import style_stats

    rows = _sel_rows(200, cand={"cand": (0.5, 0.3, 0.0, 0)})
    for r in rows:  # fallbacks badly calibrated, genuine forecasts well calibrated
        if r["status"]["cand"] == 1:  # type: ignore[index]
            r["cand"]["c80"] = False  # type: ignore[index]
    st = style_stats(rows, "cand", "european")
    assert st["coverage80_n"] == st["genuine"]
    assert 0.75 <= st["coverage80"] <= 0.85


def test_f3_skipping_hard_targets_earns_no_economic_improvement() -> None:
    """803de59 compared each method's mean over its OWN targets: a candidate with no gain that
    abstained on the hardest 4% showed a 0.75 half-spread "improvement"."""
    from amopt.validation.model_selection import select

    run = _sel_run(_sel_rows(600, cand={"cand": (0.0, 0.0, 1.0, 4)}))
    h = select(_both(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
        "european"
    ]["candidates"]["cand"]["conditions"]["h1"]
    assert h["improvement_over_best_benchmark"] == pytest.approx(0.0, abs=1e-12)
    assert h["economic"] is False
    assert h["matched_targets"] < h["stats"]["eligible"]


def test_f3_ranking_uses_targets_common_to_every_passing_candidate() -> None:
    """Two passing candidates: cand2 is better where both forecast, cand is scored on fewer,
    easier targets. Ranking on matched targets picks cand2; own-target means would pick cand."""
    from amopt.validation.model_selection import Criteria, select

    rows = _sel_rows(600, cand={"cand": (0.60, 0.0, 1.0, 4), "cand2": (0.65, 0.0, 0.0, 0)})
    run = _sel_run(rows, names=("cand", "cand2"))
    c = Criteria(coverage_vs_frozen=0.9)  # relaxed here only, so that both candidates pass
    s = select(
        _both(run), candidates=["cand", "cand2"], styles=["european"], year_of=_year, criteria=c
    )["styles"]["european"]
    own = {
        m: s["candidates"][m]["conditions"]["h1"]["stats"]["own_crps_hs"] for m in ("cand", "cand2")
    }
    assert own["cand"] < own["cand2"]  # the unmatched view would reward the easier subset
    assert set(s["passing"]) == {"cand", "cand2"}
    assert s["selected"] == "cand2"
    assert s["ranking"]["h1"]["common_matched_targets"] < len(rows)


def test_f3_date_level_weighting_keeps_real_underlyings_apart() -> None:
    """803de59 pooled SPX, XSP and SPY into one chain (rule written for the synthetic IDX):
    40 SPX contracts outweighed 4 SPY ones. Each underlying now weighs equally per date."""
    import numpy as np

    from amopt.validation import forecast_eval as fe

    rows = []
    for t in range(200):
        rows += [
            {
                "t": t,
                "u": "SPX",
                "style": "european",
                "status": {"c": 0, "b": 0},
                "c": {"crps": 1.0},
                "b": {"crps": 1.5},
            }
        ] * 40
        rows += [
            {
                "t": t,
                "u": "SPY",
                "style": "american",
                "status": {"c": 0, "b": 0},
                "c": {"crps": 2.0},
                "b": {"crps": 1.5},
            }
        ] * 4
    assert fe.dm_family({"rows": rows}, [("c", "b")], 1)[0]["mean_diff"] == pytest.approx(
        0.0, abs=1e-12
    )
    # the synthetic markets keep their codes, so Phase 9 inference is unchanged
    assert fe.chain_codes(["IDX", "ETF", "IDX"]).tolist() == [0, 1, 0]
    assert fe.chain_codes(["SPY", "SPX", "XSP"]).tolist() == [1, 0, 2]
    assert np.unique(fe.chain_codes(["SPX", "XSP", "SPY"])).size == 3


@pytest.mark.parametrize(
    ("drop", "condition"),
    [
        ("numerical", "cost"),
        ("cand:forecast_ms", "cost"),
        ("frozen_iv:forecast_ms", "cost"),
        ("cand:lookahead", "reliability"),
    ],
)
def test_f4_missing_counters_fail_their_criteria(drop: str, condition: str) -> None:
    """803de59 persisted no counters, and select() passed cost and reliability on missing
    evidence. A missing measurement now fails its criterion and is named."""
    from amopt.validation.model_selection import select

    num = {} if drop == "numerical" else {k: v for k, v in COUNTERS.items() if k != drop}
    run = _sel_run(_sel_rows(600, cand={"cand": (0.5, 0.0, 0.0, 0)}), numerical=num)
    if drop == "numerical":
        del run["numerical"]
    s = select(_both(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
        "european"
    ]
    h = s["candidates"]["cand"]["conditions"]["h1"]
    assert h[condition] is False
    assert s["selected"] is None
    assert any(drop in m for m in h["missing_evidence"])


def test_f4_missing_test_statistics_fail_and_are_named() -> None:
    from amopt.validation.model_selection import select

    run = _sel_run(_sel_rows(600, cand={"cand": (0.5, 0.0, 0.0, 0)}))
    for t in run["tests"]:  # type: ignore[attr-defined]
        del t["n_eff_dates"]
    h = select(_both(run), candidates=["cand"], styles=["european"], year_of=_year)["styles"][
        "european"
    ]["candidates"]["cand"]["conditions"]["h1"]
    assert h["powered_vs_frozen_iv"] is False
    assert "test:cand-frozen_iv:n_eff_dates" in h["missing_evidence"]


def test_f4_a_run_without_rows_or_horizon_cannot_be_selected_from() -> None:
    from amopt.validation.model_selection import select

    run = _sel_run(_sel_rows(50, cand={"cand": (0.5, 0.0, 0.0, 0)}))
    with pytest.raises(ValueError, match="horizon"):
        select({1: run, 5: run}, candidates=["cand"], year_of=_year)
    with pytest.raises(ValueError, match="no rows"):
        select(
            {1: run, 5: {k: v for k, v in run.items() if k != "rows"} | {"horizon": 5}},
            candidates=["cand"],
            year_of=_year,
        )


# --------------------------------------------- F4-F6 governed runs (stubbed evaluation)
from test_pr12_review import BIND, _registered, _run, _stub  # noqa: E402

from amopt.validation import real_research as rr  # noqa: E402
from amopt.validation.governance import Preregistration, Registry  # noqa: E402


def test_f4_results_json_persists_the_selection_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """803de59 wrote a VALID results.json without counters or horizon."""
    _stub(monkeypatch)
    p, reg = _registered(tmp_path)
    out = _run(p, reg, tmp_path)
    res = json.loads((Path(out["run_dir"]) / "results.json").read_text())
    assert out["status"] == "VALID"
    assert res["horizon"] == 1
    assert res["checks_ran"]["selection_evidence_recorded"] is True
    assert res["missing_selection_evidence"] == []
    assert {f"{m}:{k}" for m in res["methods"] for k in ("forecast_ms", "lookahead")} <= set(
        res["numerical"]
    )


def test_f4_a_run_without_its_counters_is_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from amopt.validation import forecast_eval as fe

    _stub(monkeypatch)
    real = fe.evaluate

    def no_timing(*a: Any, **k: Any) -> dict[str, Any]:
        r: dict[str, Any] = real(*a, **k)  # the stub
        r["numerical"] = {
            key: v for key, v in r["numerical"].items() if not key.startswith("garch:")
        }
        return r

    monkeypatch.setattr(fe, "evaluate", no_timing)
    p, reg = _registered(tmp_path)
    out = _run(p, reg, tmp_path)
    res = json.loads((Path(out["run_dir"]) / "results.json").read_text())
    assert out["status"] == "INVALID"
    assert res["checks_ran"]["selection_evidence_recorded"] is False
    assert "garch:forecast_ms" in res["missing_selection_evidence"]


def test_f4_the_evaluator_records_an_explicit_lookahead_counter_for_every_method() -> None:
    """A real (synthetic-market) evaluation: every method has forecast_ms and lookahead."""
    from amopt.validation import forecast_eval as fe
    from amopt.validation.synthetic_market import generate

    mk, tables = generate("sticky_strike", n_days=90, holdout=10, seed=2)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    cfg = fe.EvalConfig(horizon=1, n_draws=20, initial_window=40, test_size=15, origin_step=5,
                        methods=("persistence_dist", "frozen_iv", "garch"))  # fmt: skip
    res = fe.evaluate(mk, tables, obs, cfg)
    for m in cfg.methods:
        assert res["numerical"][f"{m}:lookahead"] == 0
        assert f"{m}:forecast_ms" in res["numerical"]


def _incomplete_run_dir(tmp: Path, p: Path) -> Path:
    pre = Preregistration.from_toml(p)
    d = tmp / "local" / pre.experiment_id / "20261224T000000000000Z"
    d.mkdir(parents=True)
    started = {"registration_sha256": pre.sha256,
               "binding": rr._canon(dict(BIND | {"seeds": dict(pre.content["seeds"])}))}  # fmt: skip
    (d / "binding.json").write_text(json.dumps(started))
    return d


@pytest.mark.parametrize("form", ["relative", "absolute", "dotted", "symlinked"])
def test_f5_resume_paths_resolve_consistently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    """803de59 refused the documented relative --resume path. Relative (to the current
    directory), absolute, dotted and symlinked spellings of the same directory now resume."""
    _stub(monkeypatch)
    p, reg = _registered(tmp_path)
    d = _incomplete_run_dir(tmp_path, p)
    monkeypatch.chdir(tmp_path)
    arg = {
        "relative": Path("local") / d.parent.name / d.name,
        "absolute": d,
        "dotted": Path(".") / "local" / ".." / "local" / d.parent.name / d.name,
        "symlinked": tmp_path / "alias" / d.parent.name / d.name,
    }[form]
    if form == "symlinked":
        (tmp_path / "alias").symlink_to(tmp_path / "local")
    out = _run(p, reg, tmp_path, resume=arg)
    assert out["status"] == "VALID"
    assert Path(out["run_dir"]) == d.resolve()
    entries = Registry(reg).verify()
    assert any(
        e["kind"] == "resume" and e["data"]["run_dir"] == f"{d.parent.name}/{d.name}"
        for e in entries
    )


@pytest.mark.parametrize("where", ["other_experiment", "outside", "missing", "complete"])
def test_f5_resume_paths_outside_the_experiment_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    calls = _stub(monkeypatch)
    p, reg = _registered(tmp_path)
    d = _incomplete_run_dir(tmp_path, p)
    other = tmp_path / "local" / "OTHER-H1" / d.name
    other.mkdir(parents=True)
    if where == "complete":
        (d / "results.json").write_text("{}")
    arg = {
        "other_experiment": other,
        "outside": tmp_path,
        "missing": d.parent / "nope",
        "complete": d,
    }[where]
    with pytest.raises(SystemExit, match="STOP"):
        _run(p, reg, tmp_path, resume=arg)
    assert calls == []


def test_f5_the_exact_mac_resume_command_parses_and_resolves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The documented command, run from the clone: research.py's own parser and resolver."""
    import importlib.util
    import re

    text = (ROOT / "docs/phase10/mac-commands.md").read_text()
    cmd = next(
        line.strip() for line in text.splitlines() if "--resume data/wrds/reports/local/" in line
    )
    path = re.search(r"--resume (\S+)", cmd).group(1)  # type: ignore[union-attr]
    stamp = "20261224T153000123456Z"
    rel = Path(path.replace("<stamp>", stamp))
    (tmp_path / rel).mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    spec = importlib.util.spec_from_file_location("research_cli", ROOT / "scripts/real/research.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    got = rr.resolve_run_dir(rel, tmp_path / "data/wrds/reports/local", rel.parent.name)
    assert got == (tmp_path / rel).resolve()
    assert (
        mod.build_parser()
        .parse_args(
            ["evaluate", "--zero-unit", "percent", "--registration", "x.toml", "--resume", str(rel)]
        )
        .resume
        == rel
    )


def test_f6_an_amended_registration_needs_a_new_authorization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """803de59 ran an amended, unreviewed registration on the old authorization."""
    calls = _stub(monkeypatch)
    p, reg = _registered(tmp_path)
    q = tmp_path / "amended.toml"
    q.write_text(p.read_text().replace("n_draws = 200", "n_draws = 300"))
    Registry(reg).amend(Preregistration.from_toml(q), "a later change the owner never reviewed")
    with pytest.raises(SystemExit, match="no owner authorization of its current registration"):
        _run(q, reg, tmp_path)
    assert calls == []
    from amopt.validation.governance import RegistrationMismatchError

    with pytest.raises(RegistrationMismatchError, match="differs"):  # the old file, now stale
        rr.authorize(
            reg,
            "REAL-TEST-H1",
            registration=p,
            by="Dev Golakiya",
            statement="I authorize the original file again",
        )
    rr.authorize(
        reg,
        "REAL-TEST-H1",
        registration=q,
        by="Dev Golakiya",
        statement="I reviewed and authorize the amendment",
    )
    assert _run(q, reg, tmp_path)["status"] == "VALID"
    auth = [e for e in Registry(reg).verify() if e["kind"] == "authorization"]
    assert auth[-1]["data"]["registration_sha256"] == Preregistration.from_toml(q).sha256


def _two_runs(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[int, Path]]:
    """A registered, authorized H1/H5 family evaluated with the stubbed evaluator."""
    from test_pr12_review import FakeMarket, _draft

    _stub(monkeypatch)
    paths = {1: _draft(tmp, horizons=(1, 5))}
    paths[5] = tmp / "REAL-TEST-H5.toml"
    reg = tmp / "registry.jsonl"
    dirs: dict[int, Path] = {}
    for H, p in paths.items():
        pre = Preregistration.from_toml(p)
        Registry(reg).register(pre)
        rr.authorize(
            reg,
            pre.experiment_id,
            registration=p,
            by="Dev Golakiya",
            statement="I authorize this test evaluation run",
        )
        out = rr.run_registered(registration=p, registry=reg, market=FakeMarket(),  # type: ignore[arg-type]
                                actual_binding=BIND | {"seeds": dict(pre.content["seeds"])},
                                out_local=tmp / "local", out_shareable=tmp / "share",
                                assert_shareable=lambda x: None)  # fmt: skip
        dirs[H] = Path(out["run_dir"])
    return reg, dirs


def test_f6_matching_authorized_runs_are_accepted_for_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg, dirs = _two_runs(tmp_path, monkeypatch)
    monkeypatch.chdir(tmp_path)
    rel = {H: d.relative_to(tmp_path) for H, d in dirs.items()}
    got = rr.check_selection_runs(rel, registry=reg, out_local=tmp_path / "local")
    assert {H: r["horizon"] for H, r in got.items()} == {1: 1, 5: 5}


def test_f6_swapped_horizons_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reg, dirs = _two_runs(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="evaluated at horizon 5"):
        rr.check_selection_runs(
            {1: dirs[5], 5: dirs[1]}, registry=reg, out_local=tmp_path / "local"
        )


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        ("code", "differ in code"),
        ("vintage", "differ in vintage"),
        ("inputs", "differ in inputs"),
        ("status", "not VALID"),
        ("evidence", "lacks recorded selection evidence"),
    ],
)
def test_f6_runs_that_do_not_belong_together_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edit: str, message: str
) -> None:
    reg, dirs = _two_runs(tmp_path, monkeypatch)
    f = dirs[5] / "results.json"
    r = json.loads(f.read_text())
    if edit in ("code", "vintage"):
        r["binding"][edit] = "x" * 64
    elif edit == "inputs":
        r["binding"]["inputs"] = {**r["binding"]["inputs"], "protocol_sha256": "y" * 64}
    elif edit == "status":
        r["status"] = "INVALID"
    else:
        r["missing_selection_evidence"] = ["garch:forecast_ms"]
    f.write_text(json.dumps(r))
    with pytest.raises(SystemExit, match=message):
        rr.check_selection_runs(dirs, registry=reg, out_local=tmp_path / "local")


def test_f6_unrecorded_unauthorized_or_amended_runs_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg, dirs = _two_runs(tmp_path, monkeypatch)
    # an unrecorded copy of a run directory
    copy = dirs[5].parent / "20990101T000000000000Z"
    copy.mkdir()
    (copy / "results.json").write_text((dirs[5] / "results.json").read_text())
    with pytest.raises(SystemExit, match="records no VALID result"):
        rr.check_selection_runs({1: dirs[1], 5: copy}, registry=reg, out_local=tmp_path / "local")
    # the H5 registration amended after its run
    p5 = tmp_path / "REAL-TEST-H5.toml"
    q = tmp_path / "h5-amended.toml"
    q.write_text(p5.read_text().replace("n_draws = 200", "n_draws = 300"))
    Registry(reg).amend(Preregistration.from_toml(q), "amended after the run had been recorded")
    with pytest.raises(SystemExit, match="amended since"):
        rr.check_selection_runs(dirs, registry=reg, out_local=tmp_path / "local")


def test_f6_registrations_with_different_protocol_settings_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two horizons registered with different draw counts are not one experiment family."""
    from test_pr12_review import FakeMarket, _draft

    _stub(monkeypatch)
    p1 = _draft(tmp_path, horizons=(1, 5))
    p5 = tmp_path / "REAL-TEST-H5.toml"
    p5.write_text(p5.read_text().replace("n_draws = 200", "n_draws = 300"))
    reg = tmp_path / "registry.jsonl"
    dirs = {}
    for H, p in ((1, p1), (5, p5)):
        pre = Preregistration.from_toml(p)
        Registry(reg).register(pre)
        rr.authorize(
            reg,
            pre.experiment_id,
            registration=p,
            by="Dev Golakiya",
            statement="I authorize this test evaluation run",
        )
        dirs[H] = Path(rr.run_registered(registration=p, registry=reg, market=FakeMarket(),  # type: ignore[arg-type]
                                         actual_binding=BIND | {"seeds": dict(pre.content["seeds"])},
                                         out_local=tmp_path / "local", out_shareable=tmp_path / "share",
                                         assert_shareable=lambda x: None)["run_dir"])  # fmt: skip
    with pytest.raises(SystemExit, match=r"registrations differ in .*n_draws"):
        rr.check_selection_runs(dirs, registry=reg, out_local=tmp_path / "local")


def test_f6_generated_private_research_files_are_git_ignored() -> None:
    import subprocess

    for f in ("configs/real/drafts/REAL-10A-DEV-H1.toml", "artifacts/real/registry.jsonl",
              "data/wrds/reports/local/REAL-10A-DEV-H1/x/results.json",
              "data/wrds/reports/shareable/coverage/x.json", "data/wrds/research/real/panel.parquet"):  # fmt: skip
        r = subprocess.run(["git", "check-ignore", "-q", f], cwd=ROOT, check=False)
        assert r.returncode == 0, f"{f} is not git-ignored"
    assert (
        subprocess.run(
            ["git", "check-ignore", "-q", "configs/real/protocol.toml"], cwd=ROOT, check=False
        ).returncode
        == 1
    )


def _select_cli(monkeypatch: pytest.MonkeyPatch, tmp: Path, reg: Path) -> Any:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "real_select_cli", ROOT / "scripts/real/select_models.py"
    )
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    monkeypatch.setattr(mod, "OUT", tmp / "wrds")
    monkeypatch.setattr(mod, "REG", reg)
    return mod


def test_f6_the_selection_script_checks_its_inputs_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """scripts/real/select_models.py with relative run directories: accepted when they belong
    together (the stubbed runs have no rows, so nothing can be selected), refused when swapped."""
    import shutil

    reg, dirs = _two_runs(tmp_path, monkeypatch)
    local = tmp_path / "wrds" / "reports" / "local"
    local.parent.mkdir(parents=True)
    shutil.move(str(tmp_path / "local"), str(local))
    monkeypatch.chdir(tmp_path)
    rel = {H: Path("wrds/reports/local") / d.parent.name / d.name for H, d in dirs.items()}
    mod = _select_cli(monkeypatch, tmp_path, reg)
    mod.main(["--h1", str(rel[1]), "--h5", str(rel[5])])
    share = json.loads(capsys.readouterr().out)
    for style in ("european", "american"):
        assert share[style]["platform_forecast"].startswith("benchmark:")
        assert share[style]["candidates"]["garch"]["pass"] is False
    with pytest.raises(SystemExit, match="evaluated at horizon"):
        mod.main(["--h1", str(rel[5]), "--h5", str(rel[1])])
