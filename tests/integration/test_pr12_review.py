# ruff: noqa: E501  (adversarial registration edits are kept on one line each, verbatim)
"""Regression tests for the PR #12 audit (docs/phase9/review-pr12.md). Every defect was
reproduced on fc35d1f first (docs/phase9/review-pr12/reproduction-on-fc35d1f.txt)."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from amopt.data.calendar import TradingCalendar
from amopt.forecasting import arch_ml
from amopt.forecasting import features as feat
from amopt.forecasting.arch_ml import ML_METHODS
from amopt.forecasting.engine import History, LookaheadError
from amopt.forecasting.methods import ERROR
from amopt.validation import forecast_eval as fe
from amopt.validation import real_registration as rg
from amopt.validation import real_research as rr
from amopt.validation.governance import Preregistration, Registry
from amopt.validation.ml_audit import ml_audit
from amopt.validation.runtime_spec import RuntimeSpec, check_binding, validate_runtime
from amopt.validation.synthetic_market import generate

ROOT = Path(__file__).resolve().parents[2]
H = 5
T0 = 140


@pytest.fixture(scope="module")
def market() -> tuple[Any, Any, Any]:
    mk, tables = generate("sticky_strike", n_days=170, holdout=20, seed=5)
    return mk, tables, fe.observe_all(mk, tables, mk.holdout_start - 1)


@pytest.fixture(scope="module")
def clean_fit(market: Any) -> Any:
    mk, _t, obs = market
    mp = pytest.MonkeyPatch()
    mp.setattr(arch_ml, "STATE_MIN_ROWS", 30)
    out = fe._fit_all(mk, obs, ML_METHODS, T0 - H - 21, H)
    mp.undo()
    return out


def _listed(mk: Any, obs: Any, t: int) -> list[int]:
    return [mk.contracts[int(obs[t].cids[i])].listed for i in fe.universe(mk, obs, t, H)]


# ===================================================== A. leakage and audit completeness
def test_a_clean_fits_pass_with_runtime_access_evidence(market: Any, clean_fit: Any) -> None:
    mk, _t, obs = market
    _f, failed, diag, _ = clean_fit
    assert failed == {}
    for m in ML_METHODS:
        assert diag[m]["feature_max_offset"] <= 0  # every feature read day <= its origin
        assert diag[m]["fit_max_obs_day"] <= T0 - H - 21  # every training read <= cutoff
    a = ml_audit(
        diag, methods=ML_METHODS, cut=T0 - H - 21, origin=T0, H=H, listed=_listed(mk, obs, T0)
    )
    assert a["all_pass"], a


@pytest.mark.parametrize("drop", ["feature_max_offset", "fit_max_obs_day", "training_last_target_day",
                                  "l7_max_abs_corr", "feature_audit"])  # fmt: skip
def test_a_missing_diagnostics_fail_never_pass(market: Any, clean_fit: Any, drop: str) -> None:
    mk, _t, obs = market
    diag = {m: {k: v for k, v in d.items() if k != drop} for m, d in clean_fit[2].items()}
    a = ml_audit(diag, methods=["ml_direct_ridge"], cut=T0 - H - 21, origin=T0, H=H,
                 listed=_listed(mk, obs, T0))  # fmt: skip
    assert not a["all_pass"]
    assert any(
        f"missing:{drop}" in x for c in ("L3", "L4", "L7", "L8", "L9") for x in a[c]["fails"]
    )


def test_a_an_empty_method_list_or_no_target_is_not_an_audit() -> None:
    with pytest.raises(ValueError, match="no method"):
        ml_audit({}, methods=[], cut=1, origin=10, H=1, listed=[1])
    a = ml_audit({"m": {}}, methods=["m"], cut=1, origin=10, H=1, listed=[])
    assert not a["L5"]["pass"]


def test_a_a_future_feature_is_refused_at_runtime_and_fails_the_audit(
    market: Any, monkeypatch: Any
) -> None:
    """The reproduced leak (a training feature equal to the spot at s + h) passed the audit
    at fc35d1f. Now the guarded accessor refuses the read, the fit fails with a lookahead
    reason, and the audit fails."""
    mk, _t, obs = market
    orig = feat.origin_features

    def leaky(h: Any, o: Any, t: int, Hh: int, idx: Any, **kw: Any) -> Any:
        X = orig(h, o, t, Hh, idx, **kw)
        X[:, 0] = [o(t + Hh).spot["IDX"] for _ in idx]  # a FUTURE value
        return X

    monkeypatch.setattr(arch_ml, "origin_features", leaky)
    for o in obs.values():  # no cached clean features
        o.grids = {k: v for k, v in o.grids.items() if not k.startswith("ml_")}
    _f, failed, diag, _ = fe._fit_all(mk, obs, ("ml_direct_ridge",), T0 - H - 21, H)
    assert failed["ml_direct_ridge"].startswith("lookahead")
    a = ml_audit(diag, methods=["ml_direct_ridge"], cut=T0 - H - 21, origin=T0, H=H,
                 listed=_listed(mk, obs, T0), failed=failed)  # fmt: skip
    assert not a["L7"]["pass"]
    assert not a["L8"]["pass"]


def test_a_a_feature_reading_history_after_its_origin_is_refused(market: Any) -> None:
    mk, _t, obs = market
    h = History(mk, 120)
    with pytest.raises(LookaheadError):
        h.rate(121, 0.1)
    o = arch_ml._AtOrBefore(lambda d: obs[d], 120)
    o(120)
    with pytest.raises(LookaheadError):
        o(121)
    assert o.max_read == 120


def test_a_a_draw_reading_the_future_is_counted_as_lookahead_not_crashed(market: Any) -> None:
    mk, tables, obs = market
    fitted, _fl, _d, _c = fe._fit_all(mk, obs, ("frozen_iv",), T0 - H - 21, H)
    m = fitted["frozen_iv"]
    orig = m.draw

    def peek(h: Any, t: int, ob: Any, *a: Any, **k: Any) -> Any:
        ob(t + 1)  # reads the next day
        return orig(h, t, ob, *a, **k)

    m.draw = peek
    _meta, _P, fails, st = fe._forecast_origin(
        mk, obs, tables, {"frozen_iv": m}, T0, H, 20, 1, ["frozen_iv"]
    )
    assert fails["frozen_iv:lookahead"] == 1
    assert set(np.asarray(st["frozen_iv"]).tolist()) == {ERROR}


def test_a_every_evaluated_fold_is_audited(market: Any, monkeypatch: Any) -> None:
    mk, tables, obs = market
    monkeypatch.setattr(arch_ml, "STATE_MIN_ROWS", 30)
    monkeypatch.setattr(arch_ml, "MIN_ROWS", 1000)
    cfg = fe.EvalConfig(horizon=H, n_draws=20, initial_window=110, test_size=10,
                        methods=("persistence", "ml_direct_ridge"))  # fmt: skip
    res = fe.evaluate(mk, tables, obs, cfg)
    fa = res["fold_audit"]
    assert fa["folds_audited"] == res["folds"] >= 2
    assert fa["all_pass"], fa["failures"]


def test_a_optional_volume_and_open_interest_stay_disabled(market: Any) -> None:
    mk, _t, obs = market
    idx = fe.universe(mk, obs, T0, H)[:2]
    with pytest.raises(ValueError, match="disabled"):
        feat.origin_features(History(mk, T0), lambda d: obs[d], T0, H, idx, optional=True)
    with pytest.raises(ValueError, match="disabled"):
        feat.origin_features(History(mk, T0), lambda d: obs[d], T0, H, idx,
                          extra=lambda g, c: np.array([1.0, 2.0]))  # fmt: skip


# =================================================== B. registration-runtime consistency
def _days(n: int = 1200) -> list[date]:
    cal = TradingCalendar()
    return list(cal.sessions(date(2015, 1, 2), date(2025, 12, 31)))[:n]


BIND: dict[str, Any] = {"code": "c" * 64, "lock": "l" * 64, "vintage": "v" * 64,
        "inputs": {"panel_sha256": "p" * 64, "inputs_sha256": "i" * 64, "protocol_sha256": "q" * 64}}  # fmt: skip


def _draft(tmp: Path, **kw: Any) -> Path:
    cfg = rg.DraftConfig("REAL-TEST", **({"horizons": (1,), "candidates": ("garch",)} | kw))
    days = _days()
    return rg.draft(cfg, tmp, binding=BIND, days=days, holdout_start=len(days), holdout="sealed")[0]


def test_b_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    src = (ROOT / "configs/phase9/EXP-9-SYN-H1.toml").read_text()
    bad = src.replace('id = "P42-sticky_strike"', 'id = "P41-sticky_strike"', 1).replace(
        ', "P42-sticky_strike"]', "]"
    )
    (tmp_path / "d.toml").write_text(bad)
    errs = Preregistration.from_toml(tmp_path / "d.toml").validate()
    assert any("duplicate hypothesis" in e for e in errs)


def test_b_drafts_are_complete_and_consistent(tmp_path: Path) -> None:
    p = Preregistration.from_toml(_draft(tmp_path))
    assert validate_runtime(p, rr.supported_methods()) == []
    rs = RuntimeSpec.from_prereg(p)
    prim = [h["id"] for h in p.content["hypotheses"] if h["kind"] == "primary"]
    assert len(prim) == len(rs.primary(p)) == 4  # garch x {persistence_dist, frozen_iv} x 2 styles
    assert p.content["price_provenance"] == "observed_market"


@pytest.mark.parametrize(("edit", "needle"), [
    (lambda s: s.replace('candidate = "garch"', 'candidate = "not_a_method"', 1), "not configured"),
    (lambda s: s.replace('benchmark = "frozen_iv"\nworld', 'benchmark = "persistence_dist"\nworld', 1), "maps to"),
    (lambda s: s[: s.rindex("[[runtime.comparisons]]")], "has 0 comparisons"),
    (lambda s: s + '\n[[runtime.comparisons]]\nhypothesis = "P01-european"\ncandidate = "garch"\nbenchmark = "persistence_dist"\nworld = "real"\nstyle = "european"\n', "duplicate comparison"),
    (lambda s: s.replace('methods = ["persistence"', 'methods = ["persistence", "made_up"', 1), "unsupported method"),
    (lambda s: s.replace("horizons = [1]", "horizons = [5]"), "horizons"),
])  # fmt: skip
def test_b_inconsistent_registrations_are_rejected(tmp_path: Path, edit: Any, needle: str) -> None:
    p0 = _draft(tmp_path)
    q = tmp_path / "bad.toml"
    q.write_text(edit(p0.read_text()))
    errs = validate_runtime(Preregistration.from_toml(q), rr.supported_methods())
    assert any(needle in e for e in errs), errs


def test_b_a_run_is_bound_to_code_lock_vintage_seeds_and_inputs(tmp_path: Path) -> None:
    rs = RuntimeSpec.from_prereg(Preregistration.from_toml(_draft(tmp_path)))
    ok: dict[str, Any] = dict(code=BIND["code"], lock=BIND["lock"], vintage=BIND["vintage"],
                              seeds=dict(rs.seeds), inputs=BIND["inputs"])  # fmt: skip
    assert check_binding(rs, **ok) == []
    edits: list[tuple[str, Any]] = [("code", "x"), ("lock", "x"), ("vintage", "x"),
                                    ("seeds", {"draws": 1}),
                                    ("inputs", {**BIND["inputs"], "panel_sha256": "x"})]  # fmt: skip
    for k, v in edits:
        assert check_binding(rs, **(ok | {k: v})), k


def test_b_an_untestable_comparison_stays_in_the_family_with_p_one() -> None:
    rows = [{"t": t, "u": "IDX", "style": "european", "status": {"a": 0, "b": 0, "c": 6},
             "a": {"crps": 1.0 + 0.01 * (t % 3)}, "b": {"crps": 1.2}} for t in range(60)]  # fmt: skip
    tests = fe.dm_family({"rows": rows}, [("a", "b"), ("c", "b")], 1)
    fe.holm_adjust(tests)
    assert len(tests) == 2
    un = next(t for t in tests if t["candidate"] == "c")
    assert un["p"] == 1.0 or un.get("untestable")


# ======================================================== governed real runs (A, B, C)
class FakeMarket:
    def __init__(self) -> None:
        self.days = _days()
        self.holdout_start = len(self.days)
        self.params: dict[str, Any] = {}
        self.contracts: list[Any] = []


def _stub(
    monkeypatch: Any, *, leak_pass: bool = True, fold: dict[str, Any] | None = None
) -> list[str]:
    calls: list[str] = []

    def observe(*a: Any, **k: Any) -> dict[str, Any]:
        calls.append("observe")
        return {}

    def evaluate(*a: Any, **k: Any) -> dict[str, Any]:
        calls.append("evaluate")
        num = {f"{m}:{c}": 0 for m in a[3].methods for c in ("forecast_ms", "lookahead")}
        return {"rows": [], "folds": 3, "numerical": num, **({"fold_audit": fold} if fold else {})}

    monkeypatch.setattr(fe, "observe_all", observe)
    monkeypatch.setattr(fe, "evaluate", evaluate)
    monkeypatch.setattr(fe, "summarize", lambda *a, **k: {"availability": {}, "own_genuine": {}})
    monkeypatch.setattr(fe, "leakage_checks", lambda mk, tb, ob, cfg, origins, **k: (
        {"all_pass": leak_pass} | {f"{t}:detail": {} for t in origins}))  # fmt: skip
    monkeypatch.setattr(fe, "dm_family", lambda res, pairs, Hh, origin_step, style: [
        {"candidate": pairs[0][0], "benchmark": pairs[0][1], "p": 0.5}])  # fmt: skip
    return calls


def _registered(tmp: Path, *, authorize: bool = True, **kw: Any) -> tuple[Path, Path]:
    p = _draft(tmp, **kw)
    reg = tmp / "registry.jsonl"
    Registry(reg).register(Preregistration.from_toml(p))
    if authorize:
        rr.authorize(
            reg,
            "REAL-TEST-H1",
            registration=p,
            by="Dev Golakiya",
            statement="I authorize this test evaluation run",
        )
    return p, reg


def _run(p: Path, reg: Path, tmp: Path, binding: Any = None, **kw: Any) -> Any:
    seeds = dict(Preregistration.from_toml(p).content["seeds"])
    return rr.run_registered(registration=p, registry=reg, market=FakeMarket(),  # type: ignore[arg-type]
                             actual_binding=(binding or BIND) | {"seeds": seeds},
                             out_local=tmp / "local", out_shareable=tmp / "share",
                             assert_shareable=lambda x: None, **kw)  # fmt: skip


def test_c_a_complete_authorized_run_is_valid_and_never_overwritten(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _stub(monkeypatch)
    p, reg = _registered(tmp_path)
    out = _run(p, reg, tmp_path)
    assert out["status"] == "VALID"
    share = json.loads(Path(out["shareable"]).read_text())
    assert all(share["checks_ran"].values())
    with pytest.raises(SystemExit, match="rerun-reason"):
        _run(p, reg, tmp_path)
    out2 = _run(p, reg, tmp_path, rerun_reason="a deliberate re-run to test the no-overwrite rule")
    assert out2["run_dir"] != out["run_dir"]


def test_c_unauthorized_or_unbound_runs_are_refused_before_evaluation(
    tmp_path: Path, monkeypatch: Any
) -> None:
    calls = _stub(monkeypatch)
    p, reg = _registered(tmp_path, authorize=False)
    with pytest.raises(SystemExit, match="authorization"):
        _run(p, reg, tmp_path)
    rr.authorize(
        reg,
        "REAL-TEST-H1",
        registration=p,
        by="Dev Golakiya",
        statement="I authorize this test evaluation run",
    )
    with pytest.raises(SystemExit, match="code differs"):
        _run(p, reg, tmp_path, binding=BIND | {"code": "x"})
    assert calls == []  # nothing was observed or evaluated


def test_a_empty_or_insufficient_leakage_origins_are_refused(
    tmp_path: Path, monkeypatch: Any
) -> None:
    calls = _stub(monkeypatch)
    p, reg = _registered(tmp_path)
    rx = rr.RealRun.from_prereg(Preregistration.from_toml(p))
    kw: dict[str, Any] = dict(initial_window=756, H=1, holdout_start=1200)
    assert rr.check_leakage_origins(rx.leakage_origins, _days(), **kw) == []
    assert rr.check_leakage_origins([], _days(), **kw)  # empty
    assert rr.check_leakage_origins(rx.leakage_origins[:1], _days(), **kw)  # one origin
    assert rr.check_leakage_origins(
        ["2015-01-05", "2015-01-06"], _days(), **kw
    )  # in the training window
    assert rr.check_leakage_origins(
        ["2016-02-30", rx.leakage_origins[0]], _days(), **kw
    )  # not a date
    q = tmp_path / "empty.toml"
    s0 = p.read_text()
    k0 = s0.index("leakage_origins = [")
    edited = s0[:k0] + "leakage_origins = []" + s0[s0.index("]", k0) + 1 :]
    q.write_text(edited.replace("REAL-TEST-H1", "REAL-TEST2-H1"))
    Registry(reg).register(Preregistration.from_toml(q))
    rr.authorize(
        reg,
        "REAL-TEST2-H1",
        registration=q,
        by="Dev Golakiya",
        statement="I authorize this test evaluation run",
    )
    with pytest.raises(SystemExit, match="leakage origins"):
        _run(q, reg, tmp_path)
    assert calls == []


def test_a_a_run_whose_mandatory_checks_did_not_run_is_invalid(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """ML methods configured, but the fold audit is absent: INVALID, never VALID."""
    _stub(monkeypatch, fold=None)
    monkeypatch.setattr(fe, "_fit_all", lambda *a, **k: ({}, {}, {}, {}))
    monkeypatch.setattr(fe, "universe", lambda *a, **k: [])
    p, reg = _registered(tmp_path, candidates=("ml_resid_ridge",))
    out = _run(p, reg, tmp_path)
    share = json.loads(Path(out["shareable"]).read_text())
    assert out["status"] == "INVALID"
    assert share["checks_ran"]["ml_fold_audit"] is False
    assert "tests" not in share


def test_a_a_failed_leakage_check_is_invalid_without_numbers(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _stub(monkeypatch, leak_pass=False)
    p, reg = _registered(tmp_path)
    out = _run(p, reg, tmp_path)
    share = json.loads(Path(out["shareable"]).read_text())
    assert out["status"] == "INVALID"
    assert "own_genuine" not in share


def test_c_the_validator_and_the_workflow_agree_on_provenance(tmp_path: Path) -> None:
    text = (ROOT / "docs/real-data/workflow.md").read_text()
    assert 'price_provenance = "observed_market"' in text or "observed_market" in text
    assert '"observed"' not in text.replace("observed_market", "")
    assert "artifacts/real/registry.jsonl" in text


def test_c_the_real_workflow_dry_runs_on_fixtures(
    tmp_path: Path, monkeypatch: Any, capsys: Any
) -> None:
    """prepare, fingerprints, draft and smoke of scripts/real/research.py on the FAKE WRDS
    fixtures (no connection, no licensed data); the sealed month is never opened."""
    import test_optionmetrics_acquisition as t

    from amopt.data.adapters import optionmetrics_acquire as acq
    from amopt.data.adapters import optionmetrics_process as proc
    from amopt.data.schema import Provenance

    db = t.StreamingFake(t._big_db())
    out, disc, spec = t._setup(tmp_path, db)
    acq.download(db, out, spec, disc, "full", config=t._cfg())
    list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE, dataset_id="sample_fixtures"))
    # the fake download has no index dividend yields; supporting_inputs STOPS without them
    # (the unit is never assumed), so the fixture gets a few FAKE rows (percent units)
    import pyarrow as pa
    import pyarrow.parquet as pq

    sid = acq.load_secids(out)["SPX"]
    (out / "full" / "index_dividend").mkdir(parents=True, exist_ok=True)
    fake = [{"secid": sid, "date": date(2022, 3, d), "rate": 1.4} for d in (14, 15, 16)]
    pq.write_table(pa.Table.from_pylist(fake), out / "full" / "index_dividend" / "2022.parquet")
    proto = (ROOT / "configs/real/protocol.toml").read_text()
    for a, b in (("start = 2015-01-02", "start = 2022-01-03"), ("yield_window_end = 2017-12-29", "yield_window_end = 2022-12-30"),
                 ("validation_end = 2023-12-29", "validation_end = 2023-06-30"), ("holdout_start = 2024-01-01", "holdout_start = 2023-07-01"),
                 ("initial_window = 756", "initial_window = 60")):  # fmt: skip
        assert a in proto
        proto = proto.replace(a, b)
    (tmp_path / "protocol.toml").write_text(proto)
    sp = importlib.util.spec_from_file_location("realwf", ROOT / "scripts/real/research.py")
    assert sp is not None
    assert sp.loader is not None
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    for k, v in (("OUT", out), ("PROTOCOL", tmp_path / "protocol.toml"), ("PANEL", out / "research/real/panel.parquet"),
                 ("REG", tmp_path / "registry.jsonl"), ("DRAFTS", tmp_path / "drafts")):  # fmt: skip
        monkeypatch.setattr(mod, k, v)
    monkeypatch.setattr(mod.acq, "require_licence", lambda path, purpose: None)
    for step in (["prepare"], ["fingerprints"], ["smoke", "--sessions", "400"]):
        mod.main([*step, "--zero-unit", "percent"])
    text = capsys.readouterr().out
    assert "2023-07: sealed" in text
    assert "contract exclusions" in text
    assert "no target was scored" in text
    assert "dividends_excluded" in text


# ================================================================= D. conventions
def test_d_supporting_inputs_follow_the_validated_adapter() -> None:
    from amopt.data.adapters import optionmetrics as om

    rows = [dict(secid=1, distr_type=t, cancel_flag=c, ex_date=ex, amount=a, declare_date=dd,
                 approx_flag=ap, currency=cur, seq_num="0", record_date=None, payment_date=None)
            for t, c, ex, a, dd, ap, cur in [
                ("1", "0", date(2023, 3, 17), 1.5, None, "0", "USD"),          # no declare date
                ("1", "0", date(2023, 6, 16), 1.6, date(2023, 6, 1), "1", "USD"),  # approx
                ("1", "0", date(2023, 9, 15), 1.7, date(2023, 9, 1), "0", "CAD"),  # non-USD
                ("1", "1", date(2023, 9, 15), 1.7, date(2023, 9, 1), "0", "USD"),  # cancelled
                ("5", "0", date(2023, 12, 15), 0.4, date(2023, 12, 1), "0", "USD"),  # special: kept
                ("1", "0", date(2023, 12, 15), 1.9, date(2023, 12, 1), "0", "USD"),  # regular: kept
            ]]  # fmt: skip
    b = om.normalize_distributions(rows, ticker_by_secid={1: "SPY"}, calendar=TradingCalendar())
    assert sorted(d.kind for d in b.dividends) == ["regular", "special"]
    assert set(b.excluded) == {"no declare date or amount", "approx_flag set (meaning unconfirmed)",
                               "currency not USD", "cancelled"}  # fmt: skip
    src = (ROOT / "src/amopt/forecasting/real_inputs.py").read_text()
    assert "normalize_distributions" in src
    assert "normalize_security_prices" in src
    assert "normalize_zero_curve" in src
    assert "abs(float(" not in src  # a negative close is never read as abs(close)


def test_d_contract_conventions_exclude_adjusted_and_mismatched_contracts() -> None:
    from amopt.forecasting.real_data import RealProtocol, contract_exclusion

    p = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
    base = {"root": "SPY", "exercise": "A", "multiplier": 100.0, "adjusted": False}
    assert contract_exclusion(base, p) is None
    assert contract_exclusion(base | {"adjusted": True}, p) == "adjusted (non-standard deliverable)"
    assert contract_exclusion(base | {"multiplier": 150.0}, p) == "non-standard multiplier"
    assert (
        contract_exclusion(base | {"exercise": "E"}, p)
        == "exercise style disagrees with the protocol"
    )
    assert contract_exclusion({"root": "SPXW", "exercise": "E", "multiplier": 100.0}, p) is None
    assert contract_exclusion({"root": "XSP", "exercise": "E", "multiplier": 100.0}, p) is None


# ====================================================================== E. bounds
def test_e_put_bounds_under_negative_rates_are_partial_and_correct() -> None:
    """The direct models' bounds are PARTIAL: non-negativity and a put's upper bound from the
    origin's frozen curve (European K e^{-r tau'}: above K when r < 0; American: K). The
    scenario-dependent bounds (call <= S_{t+h}, intrinsic value) are not imposed."""
    b = arch_ml.partial_put_bound
    assert b(100.0, american=False, r=-0.02, tau=0.5) == pytest.approx(100.0 * math.exp(0.01))
    assert b(100.0, american=False, r=-0.02, tau=0.5) > 100.0
    assert b(100.0, american=False, r=0.05, tau=0.5) < 100.0
    assert b(100.0, american=True, r=-0.02, tau=0.5) == 100.0
    assert b(100.0, american=True, r=0.05, tau=0.5) == 100.0


def test_e_the_constrained_variant_respects_negative_rate_bounds(
    market: Any, monkeypatch: Any
) -> None:
    mk, tables, obs = market
    monkeypatch.setattr(History, "rate", lambda self, day, tau=None: -0.02)
    f, failed, _d, _c = fe._fit_all(mk, obs, ("ml_direct_gbdt_c",), T0 - H - 21, H)
    assert not failed
    meta, P, _f, _st = fe._forecast_origin(mk, obs, tables, f, T0, H, 50, 1, ["ml_direct_gbdt_c"])
    X = P["ml_direct_gbdt_c"]
    assert np.all(X >= 0)
    for k, mm in enumerate(meta):
        c = mk.contracts[mm["cid"]]
        if not c.call:  # never above the negative-rate bound, which exceeds K for European puts
            assert np.all(
                X[k] <= arch_ml.partial_put_bound(c.strike, american=c.american, r=-0.02, tau=1.0)
            )
    doc = (ROOT / "docs/phase9/specification.md").read_text().lower()
    assert "partial" in doc
    assert "not arbitrage enforcement" in doc or "not a complete" in doc


def test_a_a_quote_published_after_its_origin_is_excluded(tmp_path: Path) -> None:
    """Adversarial availability date: a quote whose vendor publication time is after the
    forecast origin (the next session's open) never enters the panel."""
    from datetime import UTC, datetime, timedelta

    import pyarrow as pa
    import pyarrow.parquet as pq

    from amopt.forecasting.real_data import RealProtocol, prepare_panel

    p = RealProtocol.from_toml(ROOT / "configs/real/protocol.toml")
    cal = TradingCalendar()
    d = date(2019, 6, 3)
    on_time = cal.open_utc(cal.next_session(d))
    rows = [dict(contract_id=f"c{k}", underlying="SPY", root="SPY", expiry=date(2019, 6, 28),
                 right="C", strike=275.0 + k, exercise="A", settle_timing="PM", multiplier=100.0,
                 adjusted=False, deliverable=None, bid=2.0, ask=2.1, volume=1.0, open_interest=1.0,
                 oi_date=d, quote_ts=datetime(2019, 6, 3, 19, 59, tzinfo=UTC),
                 published_ts=on_time + (timedelta(hours=1) if k == 0 else timedelta(0)),
                 trade_date=d) for k in range(3)]  # fmt: skip
    src = tmp_path / "option_quotes"
    src.mkdir()
    pq.write_table(pa.Table.from_pylist(rows), src / "2019-06.parquet")
    lines = list(prepare_panel(tmp_path, {"SPY": {d: 276.0}}, p, tmp_path / "panel.parquet"))
    assert any("rows published after their origin: 1" in x for x in lines), lines
    kept = pq.read_table(tmp_path / "panel.parquet").column("contract_id").to_pylist()
    assert "c0" not in kept


def test_every_tracked_registry_copy_verifies_and_matches_its_registrations() -> None:
    """A tracked registry copy is evidence: its hash chain must verify and every registered
    config it names must be unchanged (a text edit to either is caught here)."""
    import tomllib

    for reg in sorted(ROOT.glob("docs/phase*/registry.jsonl")):
        entries = Registry(reg).verify()
        phase = reg.parent.name
        for e in entries:
            if e["kind"] != "register":
                continue
            eid = e["experiment_id"]
            hits = [p for p in (ROOT / "configs" / phase).glob("*.toml")
                    if tomllib.loads(p.read_text()).get("experiment_id") == eid]  # fmt: skip
            if hits:
                Registry(reg).check_unchanged(Preregistration.from_toml(hits[0]))


def test_the_phase9_replication_checks_pass_except_for_a_changed_code_hash(
    monkeypatch: Any,
) -> None:
    """scripts/phase9/experiments.py --replication R1: the committed registrations agree with
    the runner (methods, comparisons, vintage, seeds); a later code change can only show up as
    a code-hash difference, which correctly stops the run."""
    monkeypatch.setattr(sys, "argv", ["experiments.py", "--replication", "R1"])
    sp = importlib.util.spec_from_file_location("p9exp", ROOT / "scripts/phase9/experiments.py")
    assert sp is not None
    assert sp.loader is not None
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    regs = [
        Preregistration.from_toml(p)
        for p in sorted((ROOT / "configs/phase9").glob("EXP-9-SYN-R1-H*.toml"))
    ]
    assert len(regs) == 3
    errs = mod.check_replication(regs)
    assert all("code differs" in e for e in errs), errs
