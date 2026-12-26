# ruff: noqa: E501  (synthetic fixtures are kept on one line each)
"""Phase 10A research readiness (owner's approval of 2026-12-25): the shared observation
cache, the calibration uncertainty warning, HAR-RV availability and the SPY dividend
sensitivity analysis. Synthetic fixtures only; no real forecast is scored.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import warnings
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from amopt.forecasting.engine import TableCache
from amopt.forecasting.real_data import RealMarket, RealProtocol
from amopt.validation import forecast_eval as fe
from amopt.validation.obs_cache import CHUNK, CacheError, CacheKey, ObservationCache, identical
from amopt.validation.synthetic_panel import panel_inputs, write_synthetic_panel

ROOT = Path(__file__).resolve().parents[2]
PROTO = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
BINDING: dict[str, Any] = {"code": "c" * 64, "lock": "l" * 64, "vintage": "v" * 64,
                           "inputs": {"panel_sha256": "p" * 64, "inputs_sha256": "i" * 64, "protocol_sha256": "q" * 64}}  # fmt: skip


@pytest.fixture(scope="module")
def small(tmp_path_factory: pytest.TempPathFactory) -> RealMarket:
    """45 sessions, SPX and a few SPY (American) quotes a session: the memo path is used."""
    tmp = tmp_path_factory.mktemp("small")
    p = write_synthetic_panel(
        tmp / "p.parquet", end=date(2015, 3, 6), rows_per_session={"SPX": 12, "SPY": 2}, expiries=2
    )
    return RealMarket.from_panel(p.path, PROTO, through=date(2015, 3, 6), **panel_inputs(p))  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def reference(small: RealMarket) -> dict[int, Any]:
    """Observations computed WITHOUT any cache or memo (the original code path)."""
    return fe.observe_all(small, TableCache(rate=float("nan")), small.n_days - 1)  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def longer(tmp_path_factory: pytest.TempPathFactory) -> tuple[RealMarket, dict[int, Any]]:
    """188 sessions, European only (cheap to observe): enough history for the methods to fit,
    so a fit failure is the method's own and not 'too few training windows'."""
    tmp = tmp_path_factory.mktemp("longer")
    p = write_synthetic_panel(
        tmp / "p.parquet", end=date(2015, 9, 30), rows_per_session={"SPX": 6}, expiries=2
    )
    mk = RealMarket.from_panel(p.path, PROTO, through=date(2015, 9, 30), **panel_inputs(p))  # type: ignore[arg-type]
    return mk, fe.observe_all(mk, TableCache(rate=float("nan")), mk.n_days - 1)  # type: ignore[arg-type]


def _cache(root: Path, mk: RealMarket, **edit: Any) -> ObservationCache:
    return ObservationCache(root, CacheKey.from_binding(BINDING | edit, mk))


# ------------------------------------------------------------------ 1. the cache
def test_c1_a_cache_built_serially_or_in_parallel_equals_uncached_observation(
    tmp_path: Path, small: RealMarket, reference: dict[int, Any]
) -> None:
    for w in (1, 2):
        c = _cache(tmp_path / f"w{w}", small)
        info = c.build(small, workers=w)
        assert info["computed_chunks"] == len(c.spans)
        assert info["complete"]
        tc = TableCache(rate=float("nan"), memo_observations=True)
        got = c.load(tc)
        assert list(got) == list(range(small.n_days))
        assert identical(got, reference)
        assert len(tc.iv_memo) > 0  # the American values, for the leakage re-observation
        assert c.verify(small, got, c.verification_sessions(small))


def test_c1_the_key_ignores_horizon_and_seeds_but_not_code_data_or_inputs(
    small: RealMarket,
) -> None:
    k = CacheKey.from_binding(BINDING, small).digest
    assert CacheKey.from_binding(BINDING | {"seeds": {"draws": 7}, "horizon": 5}, small).digest == k
    for edit in ({"code": "x" * 64}, {"lock": "x" * 64}, {"vintage": "x"},
                 {"inputs": BINDING["inputs"] | {"panel_sha256": "x" * 64}},
                 {"inputs": BINDING["inputs"] | {"protocol_sha256": "x" * 64}}):  # fmt: skip
        assert CacheKey.from_binding(BINDING | edit, small).digest != k
    assert CacheKey.from_binding(BINDING, small.truncated(20)).digest != k  # other sessions
    with pytest.raises(CacheError, match="lacks"):
        CacheKey.from_binding({"code": "c"}, small)


def test_c2_an_interrupted_build_resumes_and_reuses_every_completed_chunk(
    tmp_path: Path, small: RealMarket, reference: dict[int, Any]
) -> None:
    c = _cache(tmp_path, small)
    with pytest.raises(KeyboardInterrupt):
        c.build(small, _fail_after=1)
    st = c.status()
    assert st["chunks"] == 1
    assert not st["complete"]
    assert not (c.dir / "build.lock").exists()
    with pytest.raises(CacheError, match="incomplete"):
        c.load()
    info = c.build(small, workers=2)  # another worker count: the chunks are fixed
    assert info == info | {"reused_chunks": 1, "computed_chunks": len(c.spans) - 1}
    assert identical(c.load(), reference)
    again = c.build(small)
    assert again["computed_chunks"] == 0
    assert again["reused_chunks"] == len(c.spans)
    assert CHUNK == 20
    assert [b - a for a, b in c.spans[:-1]] == [CHUNK] * (len(c.spans) - 1)


def test_c3_a_corrupt_chunk_is_refused_and_repaired(
    tmp_path: Path, small: RealMarket, reference: dict[int, Any]
) -> None:
    c = _cache(tmp_path, small)
    c.build(small)
    name = sorted(c.dir.glob("chunk-*.pkl"))[1]
    raw = bytearray(name.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    name.write_bytes(bytes(raw))
    with pytest.raises(CacheError, match="does not match the manifest"):
        c.load()
    with pytest.raises(CacheError, match="repair"):
        c.build(small)
    info = c.build(small, repair=True)
    assert info["repaired_chunks"] == 1
    assert info["computed_chunks"] == 1
    assert identical(c.load(), reference)


def test_c3_incomplete_writes_and_missing_files_are_detected(
    tmp_path: Path, small: RealMarket
) -> None:
    c = _cache(tmp_path, small)
    c.build(small)
    leftover = c.dir / ".chunk-00000-00019.pkl.999.tmp"
    leftover.write_bytes(b"half a chunk")
    c.build(small)  # a rerun clears an interrupted write's leftovers
    assert not leftover.exists()
    first = sorted(c.dir.glob("chunk-*.pkl"))[0]
    first.unlink()
    with pytest.raises(CacheError):
        c.load()
    assert c.build(small, repair=True)["computed_chunks"] == 1
    # a chunk replaced by another chunk's (valid) file: wrong sessions or wrong hash
    a, b = sorted(c.dir.glob("chunk-*.pkl"))[:2]
    a.write_bytes(b.read_bytes())
    with pytest.raises(CacheError):
        c.load()


def test_c4_a_stale_cache_is_never_used(tmp_path: Path, small: RealMarket) -> None:
    c = _cache(tmp_path, small)
    c.build(small)
    other = _cache(tmp_path, small, code="d" * 64)  # new code: another directory, nothing reused
    assert other.dir != c.dir
    assert other.status()["exists"] is False
    kf = c.dir / "key.json"
    k = json.loads(kf.read_text())
    kf.write_text(json.dumps(k | {"vintage": "tampered"}))
    with pytest.raises(CacheError, match="stale"):
        c.load()
    with pytest.raises(CacheError, match="stale"):
        c.build(small)


def test_c4_a_live_builder_holds_the_lock_and_a_dead_ones_lock_is_taken_over(
    tmp_path: Path, small: RealMarket
) -> None:
    c = _cache(tmp_path, small)
    c.dir.mkdir(parents=True)
    (c.dir / "key.json").write_text(json.dumps(c.key.fields, indent=1, sort_keys=True))
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        (c.dir / "build.lock").write_text(str(sleeper.pid))
        with pytest.raises(CacheError, match="another build"):
            c.build(small)
    finally:
        sleeper.kill()
        sleeper.wait()
    assert c.build(small)["complete"]  # the dead process's lock is taken over


def test_c5_verification_catches_an_altered_cached_observation(
    tmp_path: Path, small: RealMarket
) -> None:
    c = _cache(tmp_path, small)
    c.build(small)
    obs = c.load()
    d = c.verification_sessions(small)[0]
    obs[d].iv[0] = obs[d].iv[0] + 1e-12 if math.isfinite(obs[d].iv[0]) else 0.2
    with pytest.raises(CacheError, match="differs from a fresh one"):
        c.verify(small, obs, [d])


def test_c5_leakage_checks_reobserve_independently_and_see_a_tampered_cache(
    longer: tuple[RealMarket, dict[int, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The leakage checks never read the cache: they re-observe their altered markets. So a
    cached observation that is wrong in a way that changes a forecast shows up as a leak
    (any bitwise difference at all is the verification's job, test_c5 above)."""
    import dataclasses

    small, reference = longer
    cfg = fe.EvalConfig(
        horizon=1,
        n_draws=20,
        initial_window=120,
        test_size=20,
        origin_step=1,
        methods=("persistence_dist", "frozen_iv"),
    )
    t = 170
    tables = TableCache(rate=float("nan"), memo_observations=True)
    calls: list[int] = []
    real = fe.observe_all

    def spy(mk: Any, tb: Any, last: int, **k: Any) -> Any:
        calls.append(last)
        return real(mk, tb, last, **k)

    monkeypatch.setattr(fe, "observe_all", spy)
    clean = fe.leakage_checks(small, tables, dict(reference), cfg, [t])  # type: ignore[arg-type]
    assert clean["all_pass"]
    assert calls == [t, t]
    bad = dict(reference)
    o = bad[t]  # a cached origin observation gone wrong: its implied vols and mids
    bad[t] = dataclasses.replace(o, iv=o.iv * 1.01, mid=o.mid * 1.01)
    assert fe.leakage_checks(small, tables, bad, cfg, [t])["all_pass"] is False  # type: ignore[arg-type]


def test_c6_a_governed_run_builds_once_reuses_and_verifies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_pr12_review import BIND, _days, _registered, _stub

    from amopt.validation import real_research as rr

    days = _days()
    p = write_synthetic_panel(
        tmp_path / "panel.parquet", end=days[-1], rows_per_session={"SPX": 4}, expiries=2
    )
    mk = RealMarket.from_panel(p.path, PROTO, through=days[-1], **panel_inputs(p))  # type: ignore[arg-type]
    assert mk.days == days
    real_observe = fe.observe_all
    _stub(monkeypatch)
    monkeypatch.setattr(fe, "observe_all", real_observe)  # the uncached run really observes
    seen: list[dict[int, Any]] = []
    stub_eval = fe.evaluate

    def capture(market: Any, tables: Any, obs: Any, cfg: Any, **k: Any) -> Any:
        seen.append(obs)
        return stub_eval(market, tables, obs, cfg, **k)

    monkeypatch.setattr(fe, "evaluate", capture)
    reg_p, reg = _registered(tmp_path)
    from amopt.validation.governance import Preregistration

    seeds = dict(Preregistration.from_toml(reg_p).content["seeds"])

    def run(**kw: Any) -> Any:
        return rr.run_registered(registration=reg_p, registry=reg, market=mk, actual_binding=BIND | {"seeds": seeds},
                                 out_local=tmp_path / "local", out_shareable=tmp_path / "share",
                                 assert_shareable=lambda x: None, **kw)  # fmt: skip

    first = run(obs_cache=tmp_path / "cache")
    r1 = json.loads((Path(first["run_dir"]) / "results.json").read_text())
    assert first["status"] == "VALID"
    assert r1["checks_ran"]["observations_verified"]
    o1 = r1["observations"]
    assert o1["source"] == "cache"
    assert o1["computed_chunks"] > 0
    assert o1["verified_sessions"]
    second = run(
        obs_cache=tmp_path / "cache", rerun_reason="the H5 run would reuse it the same way"
    )
    o2 = json.loads((Path(second["run_dir"]) / "results.json").read_text())["observations"]
    assert o2["computed_chunks"] == 0
    assert o2["reused_chunks"] == o1["computed_chunks"]
    assert o2["key"] == o1["key"]
    third = run(rerun_reason="no cache, for the equivalence check")
    o3 = json.loads((Path(third["run_dir"]) / "results.json").read_text())["observations"]
    assert o3["source"] == "computed"
    # the evaluation received identical observations each time
    assert identical(seen[0], seen[1])
    assert identical(seen[0], seen[2])


def test_c6_a_corrupt_cache_stops_a_governed_run_before_evaluation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_pr12_review import BIND, _days, _registered, _stub

    from amopt.validation import real_research as rr

    days = _days()
    p = write_synthetic_panel(
        tmp_path / "panel.parquet", end=days[-1], rows_per_session={"SPX": 4}, expiries=2
    )
    mk = RealMarket.from_panel(p.path, PROTO, through=days[-1], **panel_inputs(p))  # type: ignore[arg-type]
    calls = _stub(monkeypatch)
    reg_p, reg = _registered(tmp_path)
    c = ObservationCache(tmp_path / "cache", CacheKey.from_binding(BIND, mk))
    c.build(mk)
    f = sorted(c.dir.glob("chunk-*.pkl"))[3]
    f.write_bytes(f.read_bytes()[:-10])
    with pytest.raises(SystemExit, match="observation cache"):
        rr.run_registered(registration=reg_p, registry=reg, market=mk, actual_binding=BIND | {"seeds": {"draws": 20261224}},
                          out_local=tmp_path / "local", out_shareable=tmp_path / "share",
                          assert_shareable=lambda x: None, obs_cache=tmp_path / "cache")  # fmt: skip
    assert "evaluate" not in calls


def test_c7_cache_files_are_private_and_git_ignored() -> None:
    r = subprocess.run(
        [
            "git",
            "check-ignore",
            "-q",
            "data/wrds/research/real/observations/abc/chunk-00000-00019.pkl",
        ],
        cwd=ROOT,
        check=False,
    )
    assert r.returncode == 0


# ------------------------------------------------------- 2. the calibration warning
def _fit_repeated_quotes() -> Any:
    from amopt.models.calibrate import calibrate, make_quotes, synthetic_quotes
    from amopt.models.dynamics import Heston
    from amopt.pricing.fourier import cos_price

    S0, R, Q = 100.0, 0.02, 0.01
    h = Heston(0.04, 1.5, 0.05, 0.5, -0.7)

    def truth(K: float, T: float, c: bool) -> float:
        return cos_price(lambda u, t: h.cf(u, t, R, Q), S0, K, T, R, Q, is_call=c).value

    pts = synthetic_quotes(
        truth, S0, R, Q, (0.05,), np.array([0.0, 0.0, 0.0, 0.0, 0.01, 0.01, 0.01, 0.01]), 0.0, 1
    )
    return calibrate(
        "heston",
        make_quotes(pts, S0, R, Q),
        S0,
        R,
        Q,
        starts=[(0.03, 1.0, 0.04, 0.4, -0.5)],
        max_nfev=200,
    )


def test_k1_unidentified_parameters_are_reported_not_a_sqrt_warning() -> None:
    """866eceb/8725489: quotes at two strikes of one maturity gave 'invalid value encountered in
    sqrt' and 10 NaN correlations (calibrate.py:240); a nearly identical case gave FINITE,
    meaningless correlations and no warning at all."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        f = _fit_repeated_quotes()
    assert f.uncertainty_status.startswith("unidentified")
    assert f.correlations == {}
    assert f.uncertainty_invalid
    assert all(math.isfinite(v) for v in f.params.values())


def test_k1_parameter_uncertainty_states_each_case() -> None:
    from amopt.models.calibrate import parameter_uncertainty

    rng = np.random.default_rng(0)
    names = ["a", "b", "c"]
    J = rng.normal(size=(12, 3))
    st, corr, bad = parameter_uncertainty(J, names)
    cov = np.linalg.inv(J.T @ J)
    d = np.sqrt(np.diag(cov))
    assert st == "identified"
    assert bad == []
    assert corr == {
        "a~b": float((cov / np.outer(d, d))[0, 1]),
        "a~c": float((cov / np.outer(d, d))[0, 2]),
        "b~c": float((cov / np.outer(d, d))[1, 2]),
    }  # exactly the previous values
    J2 = J.copy()
    J2[:, 2] = 2 * J2[:, 0]  # c moves the prices exactly like a: a flat direction
    st, corr, bad = parameter_uncertainty(J2, names)
    assert st == "unidentified (rank 2 of 3)"
    assert corr == {}
    assert set(bad) == {"a", "c"}
    st, _, bad = parameter_uncertainty(J[:2], names)  # fewer residuals than parameters
    assert st.startswith("unidentified")
    assert bad


def test_k1_an_invalid_variance_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    from amopt.models import calibrate as cal

    real = np.linalg.inv
    monkeypatch.setattr(np.linalg, "inv", lambda m: real(m) * np.array([1.0, -1.0, 1.0]))
    st, corr, bad = cal.parameter_uncertainty(
        np.random.default_rng(1).normal(size=(10, 3)), ["a", "b", "c"]
    )
    assert st == "invalid variance (b)"
    assert corr == {}
    assert bad == ["b"]


def test_k2_no_forecast_reads_the_correlations() -> None:
    """The warning could not change a forecast: forecasting code never reads them."""
    src = "".join(p.read_text() for p in (ROOT / "src/amopt/forecasting").glob("*.py"))
    assert ".correlations" not in src
    assert "condition_number" not in src
    assert '"unidentified_successful"' in (ROOT / "src/amopt/forecasting/arch_g.py").read_text()


# ------------------------------------------------------------------- 3. HAR-RV
def test_h1_har_rv_is_unavailable_on_the_real_market_and_says_so(
    longer: tuple[RealMarket, dict[int, Any]],
) -> None:
    small, reference = longer
    assert all(small.realized_variance(u) is None for u in PROTO.underlyings)
    fitted, failed, _, _ = fe._fit_all(
        small,  # type: ignore[arg-type]
        reference,
        ("har_rv", "frozen_iv"),
        small.n_days - 1,
        1,
    )
    assert "har_rv" not in fitted
    assert "frozen_iv" in fitted
    assert failed["har_rv"] == "har_rv: no realized-variance series for SPX"


def test_h1_a_real_registration_naming_har_rv_is_refused_with_the_reason(tmp_path: Path) -> None:
    from test_pr12_review import _draft

    from amopt.validation.real_research import supported_methods, supported_real_methods

    assert "har_rv" in supported_methods()
    assert "har_rv" not in supported_real_methods()
    with pytest.raises(ValueError, match="har_rv is unavailable on the real panel"):
        _draft(tmp_path, candidates=("har_rv",))


# --------------------------------------------------- 4. the SPY dividend sensitivity
def test_s1_the_window_comes_from_the_kept_dividends_and_the_horizon() -> None:
    from amopt.data.calendar import TradingCalendar
    from amopt.validation.sensitivity import excluded_origins, registration_section

    cal = TradingCalendar()
    days = list(cal.sessions(date(2015, 1, 2), date(2016, 12, 30)))
    kept = [(date(2015, 3, 20), 1.0, cal.offset(date(2015, 3, 20), -12)),
            (date(2015, 6, 19), 1.0, cal.offset(date(2015, 6, 19), -20)),
            (date(2015, 9, 18), 1.0, cal.offset(date(2015, 9, 18), -15))]  # fmt: skip
    lost = [date(2016, 3, 18), date(2014, 12, 19)]
    sec = registration_section(lost, kept, period=(days[0], days[-1]))
    assert sec is not None
    assert sec["declaration_lead_sessions"] == 20  # the longest observed lead
    assert sec["lost_ex_dates"] == ["2016-03-18"]
    assert sec["lost_outside_period"] == 1
    assert "Retrospective" in sec["statement"]
    assert "never used for model selection" in sec["statement"]
    e = days.index(date(2016, 3, 18))
    for H in (1, 5):
        assert excluded_origins(sec, days, H) == set(range(e - 20 - H, e + 1))
    assert registration_section([], kept, period=(days[0], days[-1])) is None
    with pytest.raises(ValueError, match="no kept"):
        registration_section(lost, [], period=(days[0], days[-1]))


def test_s2_the_sensitivity_drops_only_the_windowed_spy_rows_and_keeps_the_primary() -> None:
    from amopt.validation.sensitivity import run_sensitivity

    days = [date(2016, 1, 4) for _ in range(1)]  # replaced below
    from amopt.data.calendar import TradingCalendar

    days = list(TradingCalendar().sessions(date(2015, 1, 2), date(2016, 12, 30)))
    rng = np.random.default_rng(3)
    rows = []
    for t in range(300, 500):
        for u, style in (("SPY", "american"), ("SPX", "european")):
            for _ in range(3):
                b = 1.0 + 0.1 * rng.normal()
                rows.append({"t": t, "u": u, "style": style, "status": {"cand": 0, "frozen_iv": 0},
                             "cand": {"crps": b - 0.05}, "frozen_iv": {"crps": b}})  # fmt: skip
    spec = {"id": "SENS-SPY-DIV", "underlying": "SPY", "style": "american", "lost_ex_dates": [days[400].isoformat()],
            "declaration_lead_sessions": 10, "statement": "Retrospective"}  # fmt: skip
    res = {"rows": rows}
    before = json.dumps(rows)
    out = run_sensitivity(res, spec, [("P1", "cand", "frozen_iv")], days=days, H=5, origin_step=1)
    assert out["excluded_origin_sessions"] == 16  # 400 - 10 - 5 .. 400
    assert out["excluded_rows"] == 16 * 3  # SPY rows only
    assert json.dumps(rows) == before  # the primary rows are untouched
    t = out["tests"][0]
    assert t["hypothesis"] == "P1"
    assert t["style"] == "american"
    assert "p_holm" in t


def test_s3_drafts_register_the_section_identically_for_both_horizons(tmp_path: Path) -> None:
    from test_pr12_review import BIND, _days

    from amopt.validation import real_registration as rg
    from amopt.validation.governance import Preregistration
    from amopt.validation.sensitivity import spec_of

    days = _days()
    sec = {"id": "SENS-SPY-DIV", "kind": "retrospective sensitivity analysis (secondary; never used for selection)",
           "underlying": "SPY", "style": "american", "lost_ex_dates": [days[900].isoformat()], "lost_outside_period": 0,
           "declaration_lead_sessions": 24, "statement": "Retrospective: ..."}  # fmt: skip
    ps = rg.draft(rg.DraftConfig("REAL-TEST", candidates=("garch",)), tmp_path, binding=BIND, days=days,
                  holdout_start=len(days), holdout="sealed", sensitivity=sec)  # fmt: skip
    specs = [spec_of(Preregistration.from_toml(p).content) for p in ps]
    assert len(ps) == 2
    assert specs[0] == specs[1] == sec
    bad = sec | {"lost_ex_dates": ["2015-01-03"]}  # a Saturday: not placeable
    with pytest.raises(ValueError, match="not a development session"):
        rg.draft(rg.DraftConfig("REAL-BAD", candidates=("garch",)), tmp_path, binding=BIND, days=days,
                 holdout_start=len(days), holdout="sealed", sensitivity=bad)  # fmt: skip


def test_s4_a_governed_run_reports_the_sensitivity_separately_without_dates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_pr12_review import BIND, FakeMarket, _days, _stub

    from amopt.validation import real_registration as rg
    from amopt.validation import real_research as rr
    from amopt.validation.governance import Preregistration, Registry

    _stub(monkeypatch)
    days = _days()
    sec = {"id": "SENS-SPY-DIV", "kind": "retrospective", "underlying": "SPY", "style": "american",
           "lost_ex_dates": [days[900].isoformat()], "lost_outside_period": 0, "declaration_lead_sessions": 24,
           "statement": "Retrospective"}  # fmt: skip
    p = rg.draft(rg.DraftConfig("REAL-TEST", horizons=(1,), candidates=("garch",)), tmp_path, binding=BIND, days=days,
                 holdout_start=len(days), holdout="sealed", sensitivity=sec)[0]  # fmt: skip
    reg = tmp_path / "registry.jsonl"
    Registry(reg).register(Preregistration.from_toml(p))
    rr.authorize(
        reg,
        "REAL-TEST-H1",
        registration=p,
        by="Dev Golakiya",
        statement="I authorize this test evaluation run",
    )
    mk = FakeMarket()
    mk.params = {
        "inputs": {
            "dividends_excluded_declaration": {"without_one (dividends unknown to the market)": 1}
        }
    }
    share: list[Any] = []
    out = rr.run_registered(registration=p, registry=reg, market=mk, actual_binding=BIND | {"seeds": {"draws": 20261224}},  # type: ignore[arg-type]
                            out_local=tmp_path / "local", out_shareable=tmp_path / "share",
                            assert_shareable=share.append)  # fmt: skip
    r = json.loads((Path(out["run_dir"]) / "results.json").read_text())
    assert out["status"] == "VALID"
    assert r["checks_ran"]["sensitivity_as_registered"]
    assert r["sensitivity"]["id"] == "SENS-SPY-DIV"
    assert r["sensitivity"]["tests"]
    assert r["tests"]
    assert "p_holm" in r["sensitivity"]["tests"][0]
    s = share[-1]["sensitivity"]
    assert days[900].isoformat() not in json.dumps(share[-1])  # no dates leave the machine
    assert s["kind"] == "retrospective"
    assert "tests" in s
    # registered for 1 lost dividend, but the inputs now show 2: not as registered
    mk.params = {
        "inputs": {
            "dividends_excluded_declaration": {"without_one (dividends unknown to the market)": 2}
        }
    }
    out = rr.run_registered(registration=p, registry=reg, market=mk, actual_binding=BIND | {"seeds": {"draws": 20261224}},  # type: ignore[arg-type]
                            out_local=tmp_path / "local", out_shareable=tmp_path / "share",
                            assert_shareable=share.append, rerun_reason="the inputs changed after registration")  # fmt: skip
    assert out["status"] == "INVALID"


def test_s5_inputs_report_lost_dividends_privately(tmp_path: Path) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq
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
        "distribution", 2019, [_drow("2019-02-14", seq_num=1), _drow("1900-01-01", ex="2019-06-21")]
    )
    part("zero_curve", 2019, [{"date": d, "days": 30, "rate": 2.4} for d in sessions])
    part("index_dividend", 2019, [{"secid": 108105, "date": d, "rate": 1.9} for d in sessions])
    inp = supporting_inputs(tmp_path, secids={"SPY": 109820, "SPX": 108105}, underlyings=["SPY", "SPX"],
                            american={"SPY": True, "SPX": False}, years=[2019], last_day=date(2019, 6, 21),
                            yield_window=(date(2019, 3, 11), date(2019, 6, 21)), zero_unit="percent")  # fmt: skip
    assert inp.lost_dividends == [("SPY", date(2019, 6, 21))]
    private = {k: v for k, v in inp.report.items() if k != "last_day"}  # the run's own end date
    assert "2019-06-21" not in json.dumps(private, default=str)  # the lost ex-date stays local


def test_s6_the_cli_lists_the_new_steps() -> None:
    r = subprocess.run([sys.executable, "scripts/real/research.py", "--help"], cwd=ROOT, capture_output=True, text=True, check=False,
                       env=os.environ | {"PYTHONWARNINGS": "error::RuntimeWarning"})  # fmt: skip
    assert r.returncode == 0
    for word in ("observe", "--repair", "--status", "--no-obs-cache"):
        assert word in r.stdout


def _cli(name: str) -> Any:
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/real/research.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def _cli_inputs(**kw: Any) -> Any:
    from types import SimpleNamespace

    base: dict[str, Any] = {"report": {}, "yields": {"SPX": 0.018}, "local_issues": [],
                            "lost_dividends": [], "dividends": {}}  # fmt: skip
    return SimpleNamespace(**(base | kw))


def test_c8_the_observe_step_builds_resumes_and_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    small: RealMarket,
) -> None:
    mod = _cli("research_cli_obs")
    # the calendar preflight (Phase 10A calendar hotfix) reads the panel: the market's own
    monkeypatch.setattr(mod, "PANEL", Path(small.params["panel"]))
    monkeypatch.setattr(mod, "OUT", tmp_path / "out")
    monkeypatch.setattr(mod, "session_days", lambda *a, **k: list(small.days))
    monkeypatch.setattr(mod, "OBS_CACHE", tmp_path / "observations")
    monkeypatch.setattr(mod.acq, "require_licence", lambda *a, **k: None)
    monkeypatch.setattr(mod, "_inputs", lambda *a, **k: _cli_inputs())
    monkeypatch.setattr(mod, "_binding", lambda *a, **k: dict(BINDING))
    monkeypatch.setattr(mod, "_market", lambda *a, **k: small)
    mod.main(["observe", "--zero-unit", "percent", "--workers", "2"])
    out = capsys.readouterr().out
    assert f"{len(small.days)} sessions" in out
    assert "3 chunks computed, 0 reused, 0 repaired" in out
    assert "verified identical" in out
    mod.main(["observe", "--zero-unit", "percent", "--workers", "1"])  # a rerun: nothing recomputed
    assert "0 chunks computed, 3 reused, 0 repaired" in capsys.readouterr().out
    mod.main(["observe", "--zero-unit", "percent", "--status"])
    out = capsys.readouterr().out
    st = json.loads(out[out.index("{\n") :])["current"]  # after the dividend and preflight lines
    assert st["complete"] is True
    assert st["chunks"] == 3


def test_s7_the_draft_step_registers_the_sensitivity_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from types import SimpleNamespace

    import amopt.data.readiness as readiness
    from amopt.forecasting.real_data import session_days

    mod = _cli("research_cli_draft")
    days = session_days(PROTO.start, PROTO.validation_end)
    kept = [(days[i], 1.4, days[i - 12]) for i in (60, 123, 186)]
    inp = _cli_inputs(lost_dividends=[("SPY", days[249]), ("SPY", date(2024, 3, 15))])
    inp.dividends = {"SPY": kept}
    monkeypatch.setattr(mod, "PANEL", tmp_path / "panel.parquet")
    monkeypatch.setattr(mod.acq, "require_licence", lambda *a, **k: None)
    monkeypatch.setattr(mod, "_inputs", lambda *a, **k: inp)
    monkeypatch.setattr(mod, "_binding", lambda *a, **k: dict(BINDING))
    monkeypatch.setattr(mod, "holdout_months", lambda *a, **k: ["2024-01", "2025-08"])
    cov = SimpleNamespace(first_month="2015-01", last_month="2025-08", empty=[], last_month_short=False,
                          sessions_excluded_by_rule=lambda: 21, fingerprint=lambda: "f" * 64)  # fmt: skip
    monkeypatch.setattr(readiness, "verified_coverage", lambda *a, **k: cov)
    got: list[Any] = []

    def fake_draft(*a: Any, **k: Any) -> list[Path]:
        got.append(k["sensitivity"])
        return []

    monkeypatch.setattr(mod.rg, "draft", fake_draft)
    mod.main(["draft", "--zero-unit", "percent", "--prefix", "REAL-T"])
    sec = got[0]
    assert sec["lost_ex_dates"] == [days[249].isoformat()]  # the 2024 one is outside the period
    assert sec["lost_outside_period"] == 1
    assert sec["declaration_lead_sessions"] == 12
    assert (
        "registering the SPY dividend sensitivity analysis: 1 lost ex-date(s)"
        in capsys.readouterr().out
    )
    inp.lost_dividends = []
    mod.main(["draft", "--zero-unit", "percent", "--prefix", "REAL-T"])
    assert got[1] is None  # nothing lost: no section, the primary drafts unchanged


def test_d1_every_documented_research_command_parses() -> None:
    """docs/phase10/mac-commands.md: each research.py command, as written, is accepted by
    the script's own parser (continuations joined, ``caffeinate -i`` removed)."""
    import shlex

    mod = _cli("research_cli_docs")
    text = (ROOT / "docs/phase10/mac-commands.md").read_text().replace("\\\n", " ")
    cmds = [
        line.strip().removeprefix("caffeinate -i ")
        for line in text.splitlines()
        if "scripts/real/research.py" in line and line.strip().startswith(("uv run", "caffeinate"))
    ]
    steps = set()
    for c in cmds:
        argv = shlex.split(c.replace("<stamp>", "20261226T140512123456Z"))
        a = mod.build_parser().parse_args(argv[argv.index("scripts/real/research.py") + 1 :])
        steps.add(a.step)
    assert {"observe", "draft", "register", "authorize", "evaluate"} <= steps
    assert any("observe" in c and "--status" in c for c in cmds)
    assert any("observe" in c and "--repair" in c for c in cmds)
