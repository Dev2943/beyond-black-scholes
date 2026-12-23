"""Regression tests for the external review of PR #11 at 19c8aeb: future interest-rate and
dividend-calendar leakage (A, B), target retrieval by persistent identity (C), contract
conventions and time (D), rate conventions and the Heston numerics (E), real-data
governance (F). Synthetic data only; the defects these tests caught on 19c8aeb are recorded
in docs/phase8/review-pr11/reproduction-on-19c8aeb.txt."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest

from amopt.forecasting.engine import DividendInfo
from amopt.validation import forecast_eval as fe
from amopt.validation.synthetic_market import generate

pytestmark = pytest.mark.integration


class Wrapped:
    """A synthetic market with a day-dependent zero rate and (optionally) a REALIZED
    ex-dividend calendar, like RealMarket. ``truncated`` and ``perturbed`` also delete or
    perturb future rates and future dividends (amounts, declaration dates, ex-dates)."""

    def __init__(self, base: Any, rates: np.ndarray, realized_calendar: bool,
                 divs: dict[str, list[DividendInfo]] | None = None) -> None:  # fmt: skip
        self._base, self._rates, self._realized = base, rates, realized_calendar
        self._divs = (
            divs if divs is not None else {u: list(base.dividends(u)) for u in base.underlyings}
        )

    def __getattr__(self, k: str) -> Any:
        return getattr(self._base, k)

    def dividends(self, u: str) -> Sequence[DividendInfo]:
        return self._divs.get(u, [])

    def ex_calendar(self, u: str) -> Sequence[int]:  # the 19c8aeb interface
        if self._realized:  # every realized ex-date, as RealMarket did at 19c8aeb
            return sorted({d.ex_day for d in self._divs.get(u, [])})
        return list(self._base.ex_calendar(u))

    def scheduled_ex_dates(self, u: str, as_of: int) -> Sequence[int] | None:
        return None if self._realized else self._base.scheduled_ex_dates(u, as_of)

    def realized_ex_dates(self, u: str) -> Sequence[int]:
        return self.ex_calendar(u)

    def truncated(self, t: int) -> Wrapped:
        d = {u: [x for x in v if x.declared <= t] for u, v in self._divs.items()}
        return type(self)(self._base.truncated(t), self._rates[: t + 1], self._realized, d)

    def perturbed(self, t: int, seed: int) -> Wrapped:
        rng = np.random.default_rng(seed)
        r = self._rates.copy()
        r[t + 1 :] += rng.normal(0, 0.01, r.size - t - 1)
        d = {u: [x if x.declared <= t else replace(x, amount=x.amount * 1.5, ex_day=x.ex_day + 2,
                                                     declared=x.declared + 1) for x in v]
             for u, v in self._divs.items()}  # fmt: skip
        return type(self)(self._base.perturbed(t, seed), r, self._realized, d)


class WrappedRate(Wrapped):
    """... with a day-dependent zero rate (``rate_on``), like RealMarket."""

    def rate_on(self, day: int, tau: float | None = None) -> float:
        return float(self._rates[day])


@pytest.fixture(scope="module")
def etf_market() -> tuple[Any, Any, Any]:
    mk, tables = generate("sticky_strike", n_days=170, holdout=20, seed=5)
    rates = 0.03 + 0.015 * np.sin(np.arange(mk.n_days) / 25.0)
    return mk, tables, rates


def _leak(mk: Any, tables: Any, t: int, H: int = 5) -> dict[str, Any]:
    obs = fe.observe_all(mk, tables, t + H)
    cfg = fe.EvalConfig(horizon=H, n_draws=30, initial_window=60,
                        methods=("persistence", "frozen_iv", "sticky_strike"))  # fmt: skip
    return fe.leakage_checks(mk, tables, obs, cfg, [t])


def test_a_future_interest_rates_do_not_reach_the_forecast(etf_market: Any) -> None:
    mk, tables, rates = etf_market
    w = WrappedRate(mk, rates, realized_calendar=False)
    lk = _leak(w, tables, 140)
    assert lk["all_pass"], lk


def _origin_with_undeclared_dividend(mk: Any) -> int:
    """An origin at which a not-yet-declared ex-date falls before an ETF option's expiry, so
    that a schedule built from the realized calendar would differ from a point-in-time one."""
    for t in range(150, 90, -1):
        exp = [c.expiry for c in mk.contracts if c.american and c.listed <= t < c.expiry]
        if any(t < d.ex_day < max(exp, default=t) and d.declared > t for d in mk.dividends("ETF")):
            return t
    raise AssertionError("no such origin in the fixture")


def test_b_future_dividends_do_not_reach_the_forecast(etf_market: Any) -> None:
    mk, tables, _ = etf_market
    w = Wrapped(mk, np.full(mk.n_days, mk.rate), realized_calendar=True)
    lk = _leak(w, tables, _origin_with_undeclared_dividend(mk))
    assert lk["all_pass"], lk


def test_c_a_target_is_retrieved_by_identity_after_it_leaves_the_origin_selection(
    tmp_path: Path,
) -> None:
    """SPY jumps from 395 to 445 on 2023-03-14: every SPY call quoted on the 13th is in the
    money on the 14th and fails the out-of-the-money origin rule, but its quote must stay
    in the panel for targets."""
    import test_optionmetrics_acquisition as t

    from amopt.data.adapters import optionmetrics_acquire as acq
    from amopt.data.adapters import optionmetrics_process as proc
    from amopt.data.schema import Provenance
    from amopt.forecasting import real_data as rd

    db = t.StreamingFake(t._big_db())
    for r in db.tables["secprd"]:
        if r["secid"] == t.SPY and r["date"] >= date(2023, 3, 14):
            r["close"] = 445.0
    out, disc, spec = t._setup(tmp_path, db)
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE, dataset_id="sample_fixtures"))
    spots: dict[str, dict[date, float]] = {"SPY": {}, "SPX": {}}
    for r in db.tables["secprd"]:
        lab = {t.SPY: "SPY", t.SPX: "SPX"}.get(r["secid"])
        if lab:
            spots[lab][r["date"]] = r["close"]
    p = rd.RealProtocol(
        underlyings={"SPX": ("SPX", "SPXW"), "SPY": ("SPY",)},
        american={"SPX": False, "SPY": True},
        start=date(2022, 1, 1),
        validation_end=date(2023, 6, 30),
        holdout_start=date(2023, 7, 1),
    )
    panel = tmp_path / "panel.parquet"
    list(rd.prepare_panel(out / "normalized", spots, p, panel))
    rows = pq.read_table(panel).to_pylist()

    def spy(d: date) -> set[str]:
        return {r["contract_id"] for r in rows if r["date"] == d and r["underlying"] == "SPY"}

    first, later = spy(date(2023, 3, 13)), spy(date(2023, 3, 14))
    assert first
    assert first <= later  # retrieved by identity on the target date


def test_d_missing_sessions_do_not_shorten_horizons_and_settlements_stay_apart() -> None:
    from amopt.data.calendar import TradingCalendar
    from amopt.forecasting import real_data as rd

    cal = TradingCalendar()
    days = rd.session_days(date(2023, 3, 1), date(2023, 3, 31), cal)
    assert date(2023, 3, 13) in days
    assert date(2023, 3, 11) not in days  # a Saturday
    assert len(days) == 23  # March 2023 had 23 sessions
    assert rd.settlement_of("SPX") == "AM"
    assert rd.settlement_of("SPXW") == "PM"
    am = rd.year_fraction(date(2023, 3, 13), date(2023, 3, 17), "AM")
    pm = rd.year_fraction(date(2023, 3, 13), date(2023, 3, 17), "PM")
    assert pm - am == pytest.approx(6.5 / 24 / 365)  # 09:30 against 16:00 ET, Actual/365


def test_e_ivydb_zero_rates_are_continuous_percent_interpolated_at_the_maturity() -> None:
    from amopt.forecasting import real_data as rd

    curve = [(10, 4.0), (30, 5.0)]  # days, percent (continuously compounded, Actual/365)
    assert rd.zero_rate(curve, 20 / 365) == pytest.approx(0.045)
    assert rd.zero_rate(curve, 5 / 365) == pytest.approx(0.04)  # flat beyond the first point
    assert rd.zero_rate(curve, 90 / 365) == pytest.approx(0.05)


# ------------------------------------------------------------------ E. Heston numerics
def test_e_the_heston_table_is_rate_free_and_never_extrapolates_or_fills(monkeypatch: Any) -> None:
    from amopt.forecasting import arch_g as g
    from amopt.models.dynamics import Heston
    from amopt.pricing.fourier import cos_price
    from amopt.pricing.iv import implied_vol

    monkeypatch.setattr(g, "V_NODES", np.array([0.02, 0.04, 0.08]))
    monkeypatch.setattr(g, "T_YEARS", np.array([10, 30, 60]) / 252.0)
    monkeypatch.setattr(g, "Z_NODES", np.linspace(-2.0, 2.0, 9))
    m = Heston(0.04, 2.0, 0.04, 0.5, -0.7)
    tab = g.heston_iv_table(m)
    # the same forward moneyness gives the same implied volatility at r = 5%, q = 2%
    T, r, q, S, v = 30 / 252.0, 0.05, 0.02, 100.0, 0.04
    F = S * math.exp((r - q) * T)
    z = 0.5
    K = F * math.exp(z * math.sqrt(T))
    hm = Heston(v, m.kappa, m.theta, m.xi, m.rho)
    p = cos_price(lambda u, TT: hm.cf(u, TT, r, q), S, K, T, r, q, is_call=True, N=256)
    iv = implied_vol(p.value, S, K, T, r, q, is_call=True).iv
    assert float(tab(np.array([[math.log(v), T, z]]))[0]) == pytest.approx(iv, abs=2e-4)
    # outside the domain: NaN, never extrapolated
    assert math.isnan(float(tab(np.array([[math.log(v), T, 5.0]]))[0]))
    assert math.isnan(float(tab(np.array([[math.log(0.5), T, 0.0]]))[0]))


def test_e_the_variance_filter_never_scores_a_partial_candidate(monkeypatch: Any) -> None:
    """At 19c8aeb the filter summed squared errors with nansum, so a candidate whose table
    lookups were partly NaN scored on fewer quotes and could win. Now such a candidate is
    excluded, and a day with no complete candidate is a numerical failure (NaN)."""
    from amopt.forecasting import arch_g as g

    class Tab:
        values = np.zeros(1)

        def __call__(self, pts: np.ndarray) -> np.ndarray:
            lv, z = pts[:, 0], pts[:, 2]
            out = 0.25 + 0.0 * lv  # every complete candidate misses by 0.05 ...
            band = (lv > math.log(0.01)) & (lv < math.log(0.03))
            out[band] = 0.2  # ... a band of variances is exact where finite ...
            out[band & (z > 0)] = math.nan  # ... but NaN on half the quotes
            return out

    class H:
        data = type("D", (), {"rate": 0.0, "yield_of": staticmethod(lambda u: 0.0),
                              "dt": 1 / 252})()  # fmt: skip

        @staticmethod
        def contract(i: int) -> Any:
            return type("C", (), {"underlying": "IDX", "american": False,
                                  "strike": 90.0 + 2.5 * i})()  # fmt: skip

        @staticmethod
        def rate(day: int, tau: float | None = None) -> float:
            return 0.0

    o = type("O", (), {})()
    o.cids, o.iv, o.tau, o.spot, o.day = (
        np.arange(8),
        np.full(8, 0.2),
        np.full(8, 0.1),
        {"IDX": 100.0},
        0,
    )
    o.grids = {}
    o.calib_ok = lambda i: True
    gh = g.GHeston("g_heston")
    gh._tab = Tab()  # type: ignore[assignment]
    v = gh._filter_v(H(), o)  # type: ignore[arg-type]
    assert math.isfinite(v)
    # 19c8aeb (nansum) picked the band: v = 0.0102 (docs/phase8/review-pr11/reproduction)
    assert not (math.log(0.01) < v < math.log(0.03))  # never a partly-NaN candidate
    gh2 = g.GHeston("g_heston")

    class AllNan(Tab):
        def __call__(self, pts: np.ndarray) -> np.ndarray:
            return np.full(pts.shape[0], math.nan)

    gh2._tab = AllNan()  # type: ignore[assignment]
    o.grids = {}
    assert math.isnan(gh2._filter_v(H(), o))  # type: ignore[arg-type]


# --------------------------------------------------------------- F. governance
def _spec(**kw: Any) -> Any:
    from amopt.validation.real_research import RunSpec

    base: dict[str, Any] = dict(horizon=1, n_draws=50, initial_window=756, test_size=63,
                origin_step=1,
                methods=("persistence", "frozen_iv"), leakage_origins=("2019-06-03",),
                pairs=(("frozen_iv", "persistence_dist"),), styles=("all", "european", "american"),
                panel_sha256="p" * 64, inputs_sha256="i" * 64,
                protocol_sha256="q" * 64)  # fmt: skip
    return RunSpec(**(base | kw))


def test_f_runtime_parameters_and_fingerprints_must_equal_the_registration() -> None:
    from amopt.validation.real_research import check_runtime

    assert check_runtime(_spec(), _spec()) == []
    bad = check_runtime(_spec(), _spec(n_draws=40, panel_sha256="x" * 64))
    assert any(b.startswith("n_draws") for b in bad)
    assert any(b.startswith("panel_sha256") for b in bad)


def _reg_file(tmp: Path, spec: Any) -> Path:
    import json as _j

    src = Path("configs/phase8/EXP-8-SYN-H1.toml").read_text()
    src = src.replace('experiment_id = "EXP-8-SYN-H1"', 'experiment_id = "REAL-8-TEST-H1"')
    rd = spec.__dict__

    def toml(k: str, v: Any) -> str:
        if k == "pairs":
            return _j.dumps([list(x) for x in v])
        return _j.dumps(list(v) if isinstance(v, tuple) else v)

    extra = "\n[real_data]\n" + "\n".join(f"{k} = {toml(k, v)}" for k, v in rd.items())
    p = tmp / "REAL-8-TEST-H1.toml"
    p.write_text(src + extra + "\n")
    return p


def test_f_registered_runs_refuse_mismatch_and_reruns_and_never_report_failure_as_success(
    tmp_path: Path, monkeypatch: Any
) -> None:
    from amopt.validation import real_research as rr
    from amopt.validation.governance import Preregistration, Registry

    spec = _spec()
    regf = _reg_file(tmp_path, spec)
    registry = tmp_path / "registry.jsonl"
    common = dict(registration=regf, registry=registry, market=type("M", (), {
        "holdout_start": 10, "days": [date(2019, 6, 3)], "params": {}})(),
        out_local=tmp_path / "local", out_shareable=tmp_path / "share",
        assert_shareable=lambda x: None)  # fmt: skip
    with pytest.raises(SystemExit, match="not registered"):
        rr.run_registered(actual=spec, **common)
    Registry(registry).register(Preregistration.from_toml(regf))
    with pytest.raises(SystemExit, match="differs from its registration"):
        rr.run_registered(actual=_spec(inputs_sha256="z" * 64), **common)
    # stub the heavy evaluation: one row, a FAILING leakage check
    monkeypatch.setattr(fe, "observe_all", lambda *a, **k: {})
    monkeypatch.setattr(fe, "evaluate", lambda *a, **k: {"rows": []})
    monkeypatch.setattr(fe, "summarize", lambda *a, **k: {"availability": {}, "own_genuine": {}})
    monkeypatch.setattr(fe, "leakage_checks", lambda *a, **k: {"all_pass": False})
    styles: list[Any] = []

    def fake_dm(res: Any, pairs: Any, H: int, origin_step: int, style: Any) -> list[Any]:
        styles.append(style)
        return [{"candidate": "a", "benchmark": "b", "p": 0.01}]

    monkeypatch.setattr(fe, "dm_family", fake_dm)
    out = rr.run_registered(actual=spec, **common)
    assert out["status"] == "INVALID"
    import json as _j

    share = _j.loads(Path(out["shareable"]).read_text())
    assert share["status"] == "INVALID"
    assert "tests" not in share
    assert "own_genuine" not in share  # no performance numbers
    assert styles == [None, "european", "american"]  # all, then each style separately
    with pytest.raises(SystemExit, match="rerun-reason"):
        rr.run_registered(actual=spec, **common)
    out2 = rr.run_registered(
        actual=spec, rerun_reason="the first run's leakage check failed", **common
    )
    assert out2["run_dir"] != out["run_dir"]  # a new directory; nothing overwritten


def test_f_pairwise_tests_can_be_separated_by_exercise_style() -> None:
    rows = []
    for t in range(60):
        for style in ("european", "american"):
            rows.append({"t": t, "u": "IDX" if style == "european" else "ETF", "style": style,
                         "status": {"a": 0, "b": 0},
                         "a": {"crps": 1.0 + 0.01 * (t % 3)}, "b": {"crps": 1.2}})  # fmt: skip
    res = {"rows": rows}
    eu = fe.dm_family(res, [("a", "b")], 1, style="european")
    am = fe.dm_family(res, [("a", "b")], 1, style="american")
    al = fe.dm_family(res, [("a", "b")], 1)
    assert eu[0]["n_targets"] == am[0]["n_targets"] == 60
    assert al[0]["n_targets"] == 120
    assert eu[0]["style"] == "european"


def test_f_the_real_data_script_dry_runs_on_fixtures(
    tmp_path: Path, monkeypatch: Any, capsys: Any
) -> None:
    """prepare, fingerprints and smoke of scripts/phase8/real_data_research.py on the FAKE
    WRDS fixtures (no connection, no licensed data): the holdout month is never opened, the
    licence is checked for research use, and smoke scores no target."""
    import importlib.util
    import json as _j
    import sys as _sys

    import test_optionmetrics_acquisition as t

    from amopt.data.adapters import optionmetrics_acquire as acq
    from amopt.data.adapters import optionmetrics_process as proc
    from amopt.data.licensing import Purpose
    from amopt.data.schema import Provenance

    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE, dataset_id="sample_fixtures"))
    root = Path(__file__).resolve().parents[2]
    proto = (root / "configs" / "phase8" / "REAL-8-protocol.toml").read_text()
    for a, b in (("start = 2015-01-02", "start = 2022-01-03"),
                 ("yield_window_end = 2017-12-29", "yield_window_end = 2022-12-30"),
                 ("validation_end = 2023-12-29", "validation_end = 2023-06-30"),
                 ("holdout_start = 2024-01-01", "holdout_start = 2023-07-01")):  # fmt: skip
        assert a in proto
        proto = proto.replace(a, b)
    (tmp_path / "protocol.toml").write_text(proto)
    sp = importlib.util.spec_from_file_location(
        "rdr", root / "scripts" / "phase8" / "real_data_research.py"
    )
    assert sp is not None
    assert sp.loader is not None
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    monkeypatch.setattr(mod, "OUT", out)
    monkeypatch.setattr(mod, "PROTOCOL", tmp_path / "protocol.toml")
    monkeypatch.setattr(mod, "PANEL", out / "research" / "phase8" / "panel.parquet")
    calls: list[Any] = []
    monkeypatch.setattr(mod.acq, "require_licence", lambda path, purpose: calls.append(purpose))
    for step in (["prepare"], ["fingerprints"], ["smoke", "--sessions", "400"]):
        monkeypatch.setattr(_sys, "argv", ["real_data_research.py", *step])
        mod.main()
    text = capsys.readouterr().out
    assert calls == [Purpose.RESEARCH] * 3
    assert "2023-07: sealed" in text
    fp = _j.loads(text[text.index("{\n") : text.index("}\n") + 1])
    assert set(fp) == {"panel_sha256", "inputs_sha256", "protocol_sha256"}
    assert all(len(v) == 64 for v in fp.values())
    assert "no target was scored" in text
    assert "peak memory" in text
    # the zero curve is percent, continuously compounded: 4.4% at 10 days -> 0.044
    inp = mod.inputs(mod.RealProtocol.from_toml(tmp_path / "protocol.toml"), date(2022, 12, 30))
    assert inp["curves"]
    assert all(0 < r < 20 for c in inp["curves"].values() for _, r in c)  # still percent here


def test_f_input_fingerprints_handle_dates_and_see_every_change() -> None:
    from amopt.validation.real_research import fingerprint_inputs

    base = {"spots": {"SPY": {date(2023, 3, 13): 395.0}},
            "curves": {date(2023, 3, 13): [(10, 4.4)]},
            "dividends": {"SPY": [(date(2023, 3, 17), 1.5, None)]}}  # fmt: skip
    f0 = fingerprint_inputs(base)
    assert f0 == fingerprint_inputs(dict(reversed(list(base.items()))))  # order-free
    moved = {**base, "spots": {"SPY": {date(2023, 3, 13): 395.0 + 1e-12}}}
    assert fingerprint_inputs(moved) != f0
    later = {**base, "dividends": {"SPY": [(date(2023, 3, 17), 1.5, date(2023, 3, 1))]}}
    assert fingerprint_inputs(later) != f0
