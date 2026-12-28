"""Phase 10B corrective audit (findings F1-F5 on PR #19): regression tests.

Each test reproduces a confirmed defect of a0c677c and checks its correction
(docs/phase10b/corrective-audit.md). SYNTHETIC and stub fixtures only: nothing here reads
real data, and the stubbed loaders never touch a file.
"""

from __future__ import annotations

import argparse
import dataclasses
import importlib.util
import json
import os
import subprocess
import sys
import textwrap
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import test_phase10b_prep as base

from amopt.validation import forecast_eval as fe
from amopt.validation import governance as gv
from amopt.validation import holdout_10b as hb
from amopt.validation.governance import (
    GovernanceError,
    HoldoutReuseError,
    Registry,
    TamperError,
)

ROOT = Path(__file__).resolve().parents[2]
PY_PATH = [str(ROOT / "src"), str(ROOT / "tests" / "integration")]


def _cli() -> Any:
    sys.path.insert(0, str(ROOT / "scripts" / "real"))
    spec = importlib.util.spec_from_file_location("holdout_cli", ROOT / "scripts/real/holdout.py")
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _plan() -> hb.HoldoutPlan:
    return base.plan_for(base.synthetic_days(base.N_DAYS), base.N_DAYS - base.HOLDOUT)


def _started(tmp: Path) -> dict[str, Any]:
    lc = base.lifecycle(tmp, None, plan=_plan())
    base.approve(lc["sh"])
    access = lc["sh"].start(
        actor="t", current_manifest=lc["manifest"], binding=lc["binding"], exec_dir=tmp / "ex"
    )
    return {**lc, "access": access}


# ------------------------------------------------------------------ F1: zero-curve unit
@pytest.mark.parametrize("unit", [None, "decimal"])
def test_f1_the_registration_needs_the_protocol_unit(tmp_path: Path, unit: str | None) -> None:
    lc = base.lifecycle(tmp_path, None, plan=_plan())
    b = {k: v for k, v in lc["binding"].items() if k != "zero_curve_unit"}
    if unit is not None:
        b["zero_curve_unit"] = unit
    with pytest.raises(GovernanceError, match="zero-curve unit must be bound"):
        hb.registration_content(
            experiment_id="X",
            plan=lc["plan"],
            selection=lc["selection"],
            development=base.dev_content(),
            candidates=base.CANDIDATES,
            binding=b,
            protocol=base.PROTOCOL,
            development_inputs=base.DEV_INPUTS,
            sensitivity_lead=base.SENS_LEAD,
        )
    assert lc["content"]["holdout"]["zero_curve_unit"] == "percent"
    assert lc["content"]["runtime"]["binding"]["zero_curve_unit"] == "percent"


def test_f1_the_cli_refuses_another_unit_before_anything() -> None:
    cli = _cli()
    with pytest.raises(SystemExit, match="--zero-unit percent is required"):
        cli._unit(argparse.Namespace(zero_unit="decimal"))
    with pytest.raises(SystemExit, match="--zero-unit percent is required"):
        cli._unit(argparse.Namespace(zero_unit=None))
    assert cli._unit(argparse.Namespace(zero_unit="percent")) == "percent"


def test_f1_resuming_with_another_unit_is_refused(tmp_path: Path) -> None:
    s = _started(tmp_path)
    s["sh"].record_failure(s["access"], "simulated crash")
    with pytest.raises(GovernanceError, match="binding changed"):
        s["sh"].resume(
            exec_dir=tmp_path / "ex",
            current_manifest=s["manifest"],
            binding=s["binding"] | {"zero_curve_unit": "decimal"},
            actor="t",
        )
    ok = s["sh"].resume(
        exec_dir=tmp_path / "ex", current_manifest=s["manifest"], binding=s["binding"], actor="t"
    )
    ok.check()


def test_f1_before_opening_a_different_unit_shows_in_the_development_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The development inputs rebuilt with the bound unit must equal the development runs'
    hash: a decimal reading of a percent curve changes every rate, so it is caught before any
    holdout row is read (stubbed inputs; no file is read)."""
    cli = _cli()
    panel, proto = tmp_path / "panel.parquet", tmp_path / "protocol.toml"
    panel.write_bytes(b"dev panel")
    proto.write_bytes(b"dev protocol")
    monkeypatch.setattr(cli.dev, "PANEL", panel)
    monkeypatch.setattr(cli, "PROTOCOL", proto)
    raw = {date(2023, 12, 29): [(30, 5.3), (365, 4.8)]}  # percent, as OptionMetrics stores it

    def inputs(_p: Any, _s: Any, unit: str) -> Any:
        k = 0.01 if unit == "percent" else 1.0
        curves = {d: [(t, r * k) for t, r in v] for d, v in raw.items()}
        return SimpleNamespace(fingerprint_view=lambda: {"curves": curves})

    monkeypatch.setattr(cli.dev, "_inputs", inputs)
    dev_inputs = {
        "panel_sha256": cli.rr.file_sha256(panel),
        "protocol_sha256": cli.rr.file_sha256(proto),
        "inputs_sha256": cli.rr.fingerprint_inputs(
            inputs(None, None, "percent").fingerprint_view()
        ),
    }
    plan = _plan()
    exp = base.PROTOCOL["period"]["expected_last_month"]
    plan = dataclasses.replace(plan, months=(*plan.months[:-1], exp))
    assert cli.preopening_problems(None, None, plan, dev_inputs, "percent") == []
    probs = cli.preopening_problems(None, None, plan, dev_inputs, "decimal")
    assert any("zero-curve unit 'decimal'" in p for p in probs), probs


# ------------------------------------------------------------------ F2: power
def test_f2_estimated_effective_dates_cannot_exceed_non_overlapping_dates() -> None:
    """Reproduction: an MA(1) loss difference with theta = -0.9 over 415 dates gives an
    'effective' 9,506 dates at h = 5; only 83 non-overlapping dates exist."""
    rng = np.random.default_rng(0)
    e = rng.normal(size=416)
    dl = e[1:] - 0.9 * e[:-1]
    est = fe.effective_n(dl, 4)
    assert est > 1000  # the estimate is unbounded: the defect
    t = {"n_dates": 415, "n_eff_dates": est, "mean_diff": -0.5, "stat": -10.0, "p": 1e-9}
    p5 = hb.power_of(t, H=5, origin_step=1, family_size=4, benchmark_mean=2.0)
    assert p5["n_nonoverlapping_dates"] == 83
    assert p5["n_power_dates"] == 83
    assert p5["powered"] is False
    p1 = hb.power_of(t, H=1, origin_step=1, family_size=4, benchmark_mean=2.0)
    assert p1["n_power_dates"] == 415
    assert p1["mde"] <= p1["economic_threshold"] == 0.25  # se 0.05: MDE about 0.17
    assert p1["powered"] is True


def test_f2_power_also_needs_the_minimum_detectable_difference() -> None:
    t = {"n_dates": 400, "n_eff_dates": 380.0, "mean_diff": -0.05, "stat": -0.2, "p": 0.8}
    p = hb.power_of(t, H=1, origin_step=1, family_size=32, benchmark_mean=1.0)
    assert p["n_power_dates"] == 380
    assert p["mde"] > p["economic_threshold"] == 0.25
    assert p["powered"] is False
    untestable = hb.power_of(
        {"n_dates": 0, "p": float("nan")}, H=1, origin_step=1, family_size=4, benchmark_mean=1.0
    )
    assert untestable["powered"] is False


def _hb1(h1: dict[str, Any], h5: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(x, family="HB1", style="american", horizon=H) for H, x in ((1, h1), (5, h5))]


def test_f2_an_inconclusive_h5_is_never_evidence_of_superiority() -> None:
    better = {"reject_holm": True, "mean_diff": -0.4, "powered": True}
    nonrej = {"reject_holm": False, "mean_diff": -0.1, "powered": False, "n_power_dates": 83}
    v = hb.classify_hb1(_hb1(better, nonrej), "american")
    assert v["outcome"] == "SUPPORTED"
    assert v["supported_horizons"] == [1]
    assert v["inconclusive_horizons"] == [5]
    assert v["by_horizon"]["h5"]["result"] == "INCONCLUSIVE"
    assert v["underpowered"] == {"h1": False, "h5": True}
    assert v["reading"] == "h = 1: supported; h = 5: inconclusive (underpowered)"


@pytest.mark.parametrize(
    ("h1", "h5", "outcome"),
    [
        (
            {"reject_holm": True, "mean_diff": -0.4},
            {"reject_holm": True, "mean_diff": 0.3},
            "CONTRADICTED",
        ),
        (
            {"reject_holm": True, "mean_diff": 0.4},
            {"reject_holm": False, "mean_diff": -0.3},
            "CONTRADICTED",
        ),
        (
            {"reject_holm": False, "mean_diff": -0.4},
            {"reject_holm": False, "mean_diff": -0.3},
            "INCONCLUSIVE",
        ),
        ({"untestable": True, "reject_holm": False}, {"reject_holm": False}, "INCONCLUSIVE"),
    ],
)
def test_f2_style_outcomes(h1: dict[str, Any], h5: dict[str, Any], outcome: str) -> None:
    assert hb.classify_hb1(_hb1(h1, h5), "american")["outcome"] == outcome


# ------------------------------------------------------------------ F4: the pipeline
def test_f4_the_holdout_loader_follows_the_development_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reproduction: a0c677c built the holdout market without the estimated index yield,
    without the calendar preflight and without the exclusion check. Stubbed loaders record
    the calls (no data is read)."""
    cli = _cli()
    s = _started(tmp_path)
    plan = s["plan"]
    calls: list[tuple[str, Any]] = []
    yields = {"SPX": 0.0137}
    inp = SimpleNamespace(
        yields=yields,
        spots={},
        dividends={},
        curves={},
        report={},
        lost_dividends=[],
        fingerprint_view=lambda: {"y": yields},
    )
    proto = SimpleNamespace(
        holdout_start=plan.start, validation_end=plan.development_end, index_yield={}
    )
    monkeypatch.setattr(cli, "replace", lambda o, **k: SimpleNamespace(**{**o.__dict__, **k}))
    monkeypatch.setattr(hb, "unsealed_protocol", lambda p, pl, a: (a.check(), p)[1])

    def inputs(q: Any, sp: Any, u: str) -> Any:
        calls.append(("inputs", u))
        return inp

    def panel(*a: Any) -> Any:
        calls.append(("panel", a[2]))
        return iter(())

    monkeypatch.setattr(cli.dev, "_inputs", inputs)
    monkeypatch.setattr(cli, "prepare_panel", panel)
    excluded = {"n": 7}
    pf = SimpleNamespace(
        excluded_rows=7,
        status="pass",
        report={},
        summary=lambda: "pf",
        shareable=lambda: {"status": "pass"},
    )

    def run_preflight(*a: Any) -> Any:
        calls.append(("preflight", None))
        return pf

    monkeypatch.setattr(cli, "preflight", run_preflight)
    days = [date.fromisoformat(d) for d in plan.sessions]

    def market(path: Any, q: Any, **k: Any) -> Any:
        calls.append(("market", dict(q.index_yield)))
        return SimpleNamespace(
            days=days, n_days=len(days), params={"expiry_exclusions": {"rows": excluded["n"]}}
        )

    monkeypatch.setattr(cli.RealMarket, "from_panel", market)
    monkeypatch.setattr(cli.rr, "file_sha256", lambda p: "h")
    _mk, data, _, _ = cli._load(s["access"], proto, {}, plan, "percent")
    assert [c[0] for c in calls] == ["inputs", "panel", "preflight", "market"]
    assert calls[0] == ("inputs", "percent")
    assert calls[1][1].index_yield == yields  # the panel sees the estimated index yield
    assert calls[3] == ("market", yields)  # and so does the market, as in development
    assert data["zero_curve_unit"] == "percent"
    excluded["n"] = 8  # the market excluded rows the preflight did not report
    with pytest.raises(SystemExit, match="excluded 8 rows"):
        cli._load(s["access"], proto, {}, plan, "percent")
    excluded["n"] = 7
    days.pop(3)  # a holdout session missing from the market
    with pytest.raises(SystemExit, match="holdout sessions"):
        cli._load(s["access"], proto, {}, plan, "percent")


def test_f4_a_stopping_preflight_stops_before_any_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import amopt.validation.calendar_preflight as cp

    cli = _cli()
    report = {
        "conflicts": ["SPX 2024-xx: ex-dividend after the closure"],
        "unknown_settlement_codes": [],
        "quoted_after_expiry": [],
    }
    stop = SimpleNamespace(
        status="stop", report=report, summary=lambda: "stop", shareable=lambda: {"status": "stop"}
    )
    monkeypatch.setattr(cp, "calendar_preflight", lambda *a, **k: stop)
    (tmp_path / "ex").mkdir()
    with pytest.raises(SystemExit, match="calendar preflight of the holdout panel"):
        cli.preflight(tmp_path / "p.parquet", SimpleNamespace(dividends={}), tmp_path / "ex")
    assert (tmp_path / "ex" / "calendar_preflight.json").exists()  # private detail kept


def test_f4_sensitivity_lost_dividends_are_taken_from_inside_the_holdout_only() -> None:
    plan = _plan()
    content = {
        "holdout": {
            "sensitivity": {
                "id": "S",
                "underlying": "SPY",
                "style": "american",
                "declaration_lead_sessions": 9,
            }
        }
    }
    inside = date.fromisoformat(plan.sessions[5])
    spec = hb.sensitivity_spec(
        content, [("SPY", inside), ("SPY", plan.development_end), ("SPX", inside)], plan
    )
    assert spec["lost_ex_dates"] == [inside.isoformat()]
    assert spec["declaration_lead_sessions"] == 9  # the development's, frozen


# ------------------------------------------------------------------ F5: atomic, one process
def _spawn(code: str, *args: str) -> subprocess.Popen[str]:
    head = f"import sys; sys.path[:0] = {PY_PATH!r}\n"
    return subprocess.Popen(
        [sys.executable, "-c", head + textwrap.dedent(code), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def test_f5_concurrent_registry_appends_keep_the_chain(tmp_path: Path) -> None:
    """Reproduction: on a0c677c four concurrent writers broke the chain after one entry."""
    reg, go = tmp_path / "r.jsonl", tmp_path / "go"
    code = f"""
        import os, time
        from pathlib import Path
        from amopt.validation.governance import Registry
        while not os.path.exists({str(go)!r}): time.sleep(0.001)
        r = Registry(Path({str(reg)!r}))
        for i in range(25):
            r.log("note", "RACE", {{"i": i}})
        print("done")
    """
    ps = [_spawn(code) for _ in range(4)]
    time.sleep(1.5)
    go.write_text("")
    outs = [p.communicate(timeout=120)[0] for p in ps]
    assert all("done" in o for o in outs), outs
    ents = Registry(reg).verify()
    assert len(ents) == 100
    assert [e["seq"] for e in ents] == list(range(100))


START = """
    import json, os, sys, time
    from pathlib import Path
    import test_phase10b_prep as T
    from amopt.validation import holdout_10b as hb
    from amopt.validation.governance import Registry
    d = Path(sys.argv[1]); a = json.loads((d / "args.json").read_text())
    plan = T.plan_for(T.synthetic_days(T.N_DAYS), T.N_DAYS - T.HOLDOUT)
    sh = hb.SealedHoldout(d / "SYN-10B-HOLDOUT.lock", Registry(d / "registry.jsonl"),
                          d / "SYN-10B-HOLDOUT.toml", plan)
    while not os.path.exists(d / "go"): time.sleep(0.001)
    try:
        with sh.mutex:
            sh.start(actor=sys.argv[2], current_manifest=a["manifest"], binding=a["binding"],
                     exec_dir=d / ("ex-" + sys.argv[2]))
            print("OPENED", flush=True)
            time.sleep(float(sys.argv[3]))  # an execution in progress holds the lock
    except Exception as e:
        print(type(e).__name__, flush=True)
"""


def _args(tmp: Path, lc: dict[str, Any]) -> None:
    (tmp / "args.json").write_text(
        json.dumps({"manifest": lc["manifest"], "binding": lc["binding"]}, default=str)
    )


def test_f5_two_processes_cannot_both_open_the_holdout(tmp_path: Path) -> None:
    """Reproduction: on a0c677c two simultaneous starts gave one opening AND a broken
    registry chain. Now exactly one opens; the other is refused; the chain is intact."""
    lc = base.lifecycle(tmp_path, None, plan=_plan())
    base.approve(lc["sh"])
    _args(tmp_path, lc)
    ps = [_spawn(START, str(tmp_path), f"p{i}", "2") for i in range(2)]
    time.sleep(4.0)
    (tmp_path / "go").write_text("")
    outs = sorted(p.communicate(timeout=180)[0].strip().splitlines()[-1] for p in ps)
    assert outs[0] == "HoldoutBusyError" or outs[0] == "HoldoutPeriodError", outs
    assert outs[1] == "OPENED", outs
    ents = Registry(tmp_path / "registry.jsonl").verify()
    assert sum(e["kind"] == "holdout_open" for e in ents) == 1
    assert sum(e["kind"] == "holdout_execution_started" for e in ents) == 1
    # after the first process ends, a later start is refused by the record (opened once)
    with pytest.raises(hb.HoldoutPeriodError):
        lc["sh"].start(
            actor="late",
            current_manifest=lc["manifest"],
            binding=lc["binding"],
            exec_dir=tmp_path / "ex-late",
        )


def test_f5_no_resume_close_or_record_while_an_execution_holds_the_lock(tmp_path: Path) -> None:
    lc = base.lifecycle(tmp_path, None, plan=_plan())
    base.approve(lc["sh"])
    _args(tmp_path, lc)
    p = _spawn(START, str(tmp_path), "runner", "20")
    (tmp_path / "go").write_text("")
    for _ in range(600):
        ents = Registry(tmp_path / "registry.jsonl").verify()
        if any(e["kind"] == "holdout_execution_started" for e in ents):
            break
        time.sleep(0.05)
    sh = lc["sh"]
    with pytest.raises(hb.HoldoutBusyError):  # a concurrent resume
        sh.resume(
            exec_dir=tmp_path / "ex-runner",
            current_manifest=lc["manifest"],
            binding=lc["binding"],
            actor="second",
        )
    with pytest.raises(hb.HoldoutBusyError):  # a concurrent close
        sh.record_incomplete(by="Synthetic Owner", reason="closing while it is still running")
    p.kill()  # the runner dies: the operating system releases the lock
    p.communicate(timeout=60)
    acc = sh.resume(
        exec_dir=tmp_path / "ex-runner",
        current_manifest=lc["manifest"],
        binding=lc["binding"],
        actor="second",
    )
    acc.check()


def test_f5_a_completed_execution_cannot_be_resumed(tmp_path: Path) -> None:
    s = _started(tmp_path)
    s["sh"].record_result(s["access"], status="INVALID", summary={})
    with pytest.raises(HoldoutReuseError):
        s["sh"].resume(
            exec_dir=tmp_path / "ex",
            current_manifest=s["manifest"],
            binding=s["binding"],
            actor="t",
        )
    with pytest.raises(HoldoutReuseError):  # and a second result is refused
        s["sh"].record_result(s["access"], status="VALID", summary={})
    with pytest.raises(GovernanceError, match="nothing to close"):
        s["sh"].record_incomplete(by="Synthetic Owner", reason="closing a finished execution")


def test_f5_a_torn_registry_line_is_refused_and_nothing_opens(tmp_path: Path) -> None:
    lc = base.lifecycle(tmp_path, None, plan=_plan())
    base.approve(lc["sh"])
    reg = tmp_path / "registry.jsonl"
    with reg.open("a") as fh:  # an append interrupted mid-line (a crash or power loss)
        fh.write('{"seq": 99, "kind": "holdout_res')
    with pytest.raises(TamperError, match="interrupted write"):
        Registry(reg).verify()
    with pytest.raises(TamperError):
        lc["sh"].start(
            actor="t",
            current_manifest=lc["manifest"],
            binding=lc["binding"],
            exec_dir=tmp_path / "ex",
        )
    assert not (tmp_path / "ex").exists()


def test_f5_an_interrupted_lock_write_leaves_the_previous_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lc = base.lifecycle(tmp_path, None, plan=_plan())
    lock = tmp_path / "SYN-10B-HOLDOUT.lock"
    before = lock.read_bytes()
    body = json.loads(before)

    def crash(*a: Any, **k: Any) -> None:
        raise OSError("simulated power loss during the rename")

    monkeypatch.setattr(os, "replace", crash)
    with pytest.raises(OSError, match="power loss"):
        gv.HoldoutLock(lock, lc["registry"])._write({**body, "state": "opened"})
    monkeypatch.undo()
    assert lock.read_bytes() == before  # the old, intact lock
    gv.HoldoutLock(lock, lc["registry"]).read()
    assert not list(tmp_path.glob(".*.tmp"))  # no stray temporary file
    with pytest.raises(GovernanceError, match="already exists"):  # created once, atomically
        gv.HoldoutLock(lock, lc["registry"]).create(
            "SYN-10B-HOLDOUT", {"dates": ["x"], "dataset_fingerprint": "f"}, "p"
        )


def test_f5_a_crash_between_opening_and_start_can_only_be_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lc = base.lifecycle(tmp_path, None, plan=_plan())
    base.approve(lc["sh"])

    def crash(*a: Any, **k: Any) -> None:
        raise OSError("simulated crash writing the execution record")

    monkeypatch.setattr(hb, "atomic_write_text", crash)
    with pytest.raises(OSError, match="simulated crash"):
        lc["sh"].start(
            actor="t",
            current_manifest=lc["manifest"],
            binding=lc["binding"],
            exec_dir=tmp_path / "ex",
        )
    monkeypatch.undo()
    st = hb.period_state(lc["registry"], lc["plan"])
    assert st["state"] == "opened"  # logged as opened: never evaluated, never reopened
    with pytest.raises(GovernanceError, match="no started execution"):
        lc["sh"].resume(
            exec_dir=tmp_path / "ex",
            current_manifest=lc["manifest"],
            binding=lc["binding"],
            actor="t",
        )
    with pytest.raises(hb.HoldoutPeriodError):
        lc["sh"].start(
            actor="t",
            current_manifest=lc["manifest"],
            binding=lc["binding"],
            exec_dir=tmp_path / "ex2",
        )
    e = lc["sh"].record_incomplete(by="Synthetic Owner", reason="the opening crashed before start")
    assert e["data"]["status"] == "INCOMPLETE"
    assert hb.period_state(lc["registry"], lc["plan"])["state"] == "reported"


def test_f5_the_lock_is_released_when_its_holder_dies(tmp_path: Path) -> None:
    reg = Registry(tmp_path / "r.jsonl")
    code = f"""
        import os, time
        from pathlib import Path
        from amopt.validation import holdout_10b as hb
        from amopt.validation.governance import Registry
        m = hb.HoldoutMutex(Registry(Path({str(reg.path)!r})))
        m.__enter__()
        print("held", flush=True)
        time.sleep(30)
    """
    p = _spawn(code)
    assert p.stdout is not None
    assert p.stdout.readline().strip() == "held"
    with pytest.raises(hb.HoldoutBusyError), hb.HoldoutMutex(reg):
        pass
    os.kill(p.pid, 9)
    p.communicate(timeout=60)
    with hb.HoldoutMutex(reg), hb.HoldoutMutex(reg):  # free again, and re-entrant in-process
        pass


# ------------------------------------------------------------------ S6 economic threshold
def _s6_rows(excluded_bench: float) -> tuple[list[dict[str, Any]], list[date], dict[str, Any]]:
    """Synthetic rows: SPY (american) and SPX (european) at 60 origins; the SPY rows inside
    the lost dividend's window get benchmark CRPS ``excluded_bench``, every other row 10."""
    from datetime import timedelta

    from amopt.forecasting.methods import GENUINE

    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(60)]
    spec = {
        "id": "S",
        "underlying": "SPY",
        "style": "american",
        "lost_ex_dates": [days[30].isoformat()],
        "declaration_lead_sessions": 5,
    }
    rows = []
    for t in range(60):
        for u, st in (("SPY", "american"), ("SPX", "european")):
            b = excluded_bench if (u == "SPY" and 24 <= t <= 30) else 10.0
            rows.append(
                {
                    "t": t,
                    "u": u,
                    "style": st,
                    "status": {"cand": GENUINE, "bench": GENUINE},
                    "cand": {"crps": b - 1.0},
                    "bench": {"crps": b},
                }
            )
    return rows, days, spec


def _s6_test() -> dict[str, Any]:
    return {
        "hypothesis": "P1",
        "candidate": "cand",
        "benchmark": "bench",
        "style": "american",
        "n_dates": 60,
        "n_eff_dates": 60.0,
        "mean_diff": -1.0,
        "stat": -5.0,
        "p": 1e-6,
        "family_size": 1,
    }


def test_s6_threshold_uses_the_filtered_matched_rows() -> None:
    """Reproduction (before the fix): the S6 benchmark mean came from the unfiltered rows,
    20.5 here, so the threshold was 2.05 instead of 1.0."""
    rows, days, spec = _s6_rows(excluded_bench=100.0)
    kept = hb.sensitivity_kept_rows(rows, spec, days, 1)
    assert len(rows) - len(kept) == 7  # the SPY rows of origins 24..30 are excluded
    full = hb._matched_benchmark_mean(rows, "cand", "bench", "american")
    filt = hb._matched_benchmark_mean(kept, "cand", "bench", "american")
    assert (round(full, 6), round(filt, 6)) == (20.5, 10.0)  # excluding changes the mean
    tests = [_s6_test()]
    hb.classify_sensitivity_power(tests, kept, H=1, origin_step=1)
    assert tests[0]["economic_threshold"] == pytest.approx(1.0)  # 10% of the filtered 10.0
    assert tests[0]["economic_threshold"] != pytest.approx(max(0.25, 0.1 * full))


def test_s6_threshold_is_unchanged_when_no_row_is_removed() -> None:
    rows, days, spec = _s6_rows(excluded_bench=100.0)
    spec = {**spec, "lost_ex_dates": [days[0].isoformat()]}  # window before every row's origin
    spec["declaration_lead_sessions"] = 0
    rows = [r for r in rows if r["t"] > 0]  # no evaluated row at the excluded origin
    kept = hb.sensitivity_kept_rows(rows, spec, days, 1)
    assert len(kept) == len(rows)
    tests = [_s6_test()]
    hb.classify_sensitivity_power(tests, kept, H=1, origin_step=1)
    full = hb._matched_benchmark_mean(rows, "cand", "bench", "american")
    assert tests[0]["economic_threshold"] == pytest.approx(max(0.25, 0.1 * full))


def test_s6_filter_is_the_sensitivity_analysis_own_filter() -> None:
    """The rows used for the threshold are exactly run_sensitivity's (its rows_kept)."""
    from amopt.validation.sensitivity import run_sensitivity

    rows, days, spec = _s6_rows(excluded_bench=100.0)
    got = run_sensitivity(
        {"rows": rows}, spec, [("P1", "cand", "bench")], days=days, H=1, origin_step=1
    )
    assert got["rows_kept"] == len(hb.sensitivity_kept_rows(rows, spec, days, 1))
