"""Phase 8: Architecture G methods and the real-data entry point (synthetic data only)."""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest

from amopt.forecasting import real_data as rd
from amopt.forecasting.arch_g import G_METHODS, _fwd_z
from amopt.forecasting.engine import History, TableCache, observe
from amopt.forecasting.lsc import lsc_fit, lsc_logvol
from amopt.forecasting.methods import ABSTAIN, GENUINE, NUMERICAL
from amopt.validation import forecast_eval as fe
from amopt.validation.synthetic_market import generate

pytestmark = pytest.mark.integration
DT = 1 / 252
T0, H = 290, 5


# --------------------------------------------------------------------------- LSC
def test_lsc_recovers_its_parameters_and_refuses_unidentified_days() -> None:
    rng = np.random.default_rng(0)
    m = rng.uniform(-1.5, 1.5, 30)
    tau = np.asarray(rng.choice([10, 21, 42], 30) * DT, dtype=np.float64)
    x = np.array([math.log(0.2), -0.08, 0.03, -0.05])
    iv = np.exp(lsc_logvol(x, m, tau, DT))
    est = lsc_fit(m, tau, iv, DT)
    assert est is not None
    np.testing.assert_allclose(est, x, atol=1e-10)
    assert lsc_fit(m, np.full(30, 21 * DT), iv, DT) is None  # one expiry: term slope unidentified
    assert lsc_fit(m[:5], tau[:5], iv[:5], DT) is None  # too few points


# ------------------------------------------------------------------- G methods
@pytest.fixture(scope="module")
def market() -> tuple[Any, Any, Any]:
    mk, tables = generate("sv", n_days=340, holdout=40, seed=11, include_etf=False)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)
    return mk, tables, obs


def test_every_g_method_forecasts_genuinely_and_finitely(market: Any) -> None:
    mk, tables, obs = market
    names = ("frozen_iv", *G_METHODS)
    fitted, failed, diag, _ = fe._fit_all(mk, obs, names, T0 - H - 21, H)
    assert failed == {}
    assert diag["g_lsc_var_pu"]["IDX:stable_refits"] >= 10  # parameter uncertainty present
    assert diag["g_heston"]["heston"]["successful"] >= 3
    meta, P, _, st = fe._forecast_origin(mk, obs, tables, fitted, T0, H, 60, 1, names)
    for m in G_METHODS:
        if m == "g_heston":
            # PR #11 review E: the table no longer extrapolates, so a target with a scenario
            # outside the table's domain is NUMERICAL (explicitly), never silently extrapolated.
            # At 19c8aeb this assertion was {GENUINE} only because the table extrapolated.
            s = np.asarray(st[m])
            assert set(s.tolist()) <= {GENUINE, NUMERICAL}, m
            assert np.mean(s == GENUINE) >= 0.9, m
            bad = ~np.all(np.isfinite(P[m]), axis=1)
            assert np.array_equal(bad, s == NUMERICAL), m
            assert np.all(P[m][s == GENUINE] >= 0), m
            continue
        assert set(st[m]) == {GENUINE}, m
        assert np.all(np.isfinite(P[m])), m
        assert np.all(P[m] >= 0), m
    # the parameter-uncertainty variant is wider than the plug-in VAR
    w = [np.mean(np.std(P[m], axis=1)) for m in ("g_lsc_var", "g_lsc_var_pu")]
    assert w[1] >= 0.9 * w[0]
    assert len(meta) == P["g_mix"].shape[0]


def test_g_heston_abstains_on_american_contracts(market: Any) -> None:
    mk, _tables, obs = market
    fitted, *_ = fe._fit_all(mk, obs, ["g_heston"], T0 - H - 21, H)
    g = fitted["g_heston"]
    o = obs[T0]
    specs = [(replace(mk.contracts[int(c)], american=(i % 2 == 0)), float(o.iv[i]))
             for i, c in enumerate(o.cids[:6])]  # fmt: skip
    tau2 = np.array([(c.expiry - T0 - H) * mk.dt for c, _ in specs])
    d = g.draw(History(mk, T0), T0, lambda x: obs[x], specs, tau2, 20, np.random.default_rng(0))
    assert d.status is not None
    assert [int(s) for s in d.status] == [ABSTAIN if i % 2 == 0 else GENUINE for i in range(6)]


def test_the_heston_filter_recovers_a_known_variance(market: Any) -> None:
    mk, _tables, obs = market
    fitted, *_ = fe._fit_all(mk, obs, ["g_heston"], T0 - H - 21, H)
    g = fitted["g_heston"]
    o = obs[T0]
    h = History(mk, T0)
    K = np.array([mk.contracts[int(c)].strike for c in o.cids])
    # the table is indexed by FORWARD moneyness (PR #11 review E): build the quotes the same way
    z = _fwd_z(h, T0, "IDX", K, o.spot["IDX"], np.asarray(o.tau))
    for v in (0.01, 0.04, 0.12):
        iv = g._tab(np.column_stack([np.full(z.size, math.log(v)), o.tau, z]))
        o2 = replace(o, iv=iv, grids={})
        assert math.exp(g._filter_v(h, o2)) == pytest.approx(v, rel=0.02)


def test_g_methods_pass_every_leakage_check(market: Any) -> None:
    mk, tables, obs = market
    cfg = fe.EvalConfig(horizon=H, n_draws=40, methods=("persistence", "frozen_iv", *G_METHODS))
    lk = fe.leakage_checks(mk, tables, obs, cfg, [T0])
    assert lk["all_pass"], lk[f"{T0}:detail"]
    for c in ("L1_truncated", "L2_perturbed", "L6_fit_on_training_only"):
        assert lk[f"{T0}:detail"][c]["untestable"] == []


def test_regime_and_liquidity_strata_are_reported(market: Any) -> None:
    mk, tables, obs = market
    cfg = fe.EvalConfig(horizon=H, n_draws=30, origin_step=4,
                        methods=("persistence", "frozen_iv", "g_lsc_var"))  # fmt: skip
    s = fe.summarize(fe.evaluate(mk, tables, obs, cfg), cfg.methods)
    keys = set(s["strata_common"])
    assert {"regime=calm", "regime=normal", "regime=stressed"} <= keys
    assert any(k.startswith("half_spread=") for k in keys)
    assert all(np.isfinite(x) for x in s["regime_cuts_rv21"]["IDX"])


# ---------------------------------------------------------------- real-data path
def _protocol() -> rd.RealProtocol:
    return rd.RealProtocol(
        underlyings={"SPX": ("SPX", "SPXW"), "SPY": ("SPY",)},
        american={"SPX": False, "SPY": True},
        start=date(2022, 1, 1),
        validation_end=date(2023, 6, 30),
        holdout_start=date(2023, 7, 1),
        index_yield={"SPX": 0.015},
    )


def test_the_real_data_path_streams_seals_the_holdout_and_serves_the_engine(
    tmp_path: Path, monkeypatch: Any
) -> None:
    import test_optionmetrics_acquisition as t

    from amopt.data.adapters import optionmetrics_acquire as acq
    from amopt.data.adapters import optionmetrics_process as proc
    from amopt.data.schema import Provenance

    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE, dataset_id="sample_fixtures"))
    label = {t.SPY: "SPY", t.SPX: "SPX"}
    spots: dict[str, dict[date, float]] = {"SPY": {}, "SPX": {}}
    for r in db.tables["secprd"]:
        if r["secid"] in label:
            spots[label[r["secid"]]][r["date"]] = r["close"]
    opened: list[str] = []
    real = pq.ParquetFile

    def spy(p: Any, *a: Any, **k: Any) -> Any:
        opened.append(Path(p).stem)
        return real(p, *a, **k)

    monkeypatch.setattr(pq, "ParquetFile", spy)  # the module object real_data uses
    p = _protocol()
    panel = tmp_path / "panel.parquet"
    lines = list(rd.prepare_panel(out / "normalized", spots, p, panel))
    assert "2023-07" not in opened  # the sealed holdout month was never opened
    assert any("2023-07: sealed" in x for x in lines)
    days = pq.read_table(panel).column("date").to_pylist()
    assert days
    assert max(days) <= p.validation_end
    mk = rd.RealMarket.from_panel(
        # PR #12 audit D: the inputs as the validated adapters give them: the dividend's
        # third field is the session it became public (declared 03-13 -> public 03-14) and
        # rates are decimal
        panel, p, spots=spots, dividends={"SPY": [(date(2023, 3, 17), 1.5, date(2023, 3, 14))]},
        curves={d: [(10, 0.044), (60, 0.046)] for d in days},
    )  # fmt: skip
    assert mk.realized_variance("SPY") is None  # HAR-RV must refuse: no intraday data
    assert set(mk.underlyings) == {"SPX", "SPY"}
    assert mk.rate_on(mk.days.index(date(2023, 3, 15)), 35 / 365) == pytest.approx(0.045)
    i = mk.days.index(date(2023, 3, 15))
    o = observe(History(mk, i), i, TableCache(rate=0.0))
    assert len(o.cids) > 0
    assert set(o.spot) == {"SPX", "SPY"}
    assert any(mk.contracts[int(c)].american for c in o.cids)
    assert mk.truncated(i).n_days == i + 1
    with pytest.raises(ValueError, match="holdout"):
        rd.RealProtocol(**{**p.__dict__, "holdout_start": date(2023, 7, 15)})
