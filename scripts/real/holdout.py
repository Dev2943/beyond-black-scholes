"""Phase 10B: the one-time final-holdout evaluation (LOCAL ONLY, on the owner's Mac).

docs/phase10b/mac-commands.md has the exact sequence. Every step before ``execute`` reads the
manifests only and never opens a holdout file. ``execute`` is the period's single opening; it
needs the owner's recorded approval, and refuses anything changed since the freeze.

    uv run --no-sync python scripts/real/holdout.py status
    uv run --no-sync python scripts/real/holdout.py draft --zero-unit percent \\
        --h1 data/wrds/reports/local/REAL-10A-DEV2-H1/<stamp> \\
        --h5 data/wrds/reports/local/REAL-10A-DEV2-H5/<stamp>
    REG=configs/real/drafts/REAL-10B-HOLDOUT.toml
    uv run --no-sync python scripts/real/holdout.py register --registration $REG
    uv run --no-sync python scripts/real/holdout.py freeze   --registration $REG
    uv run --no-sync python scripts/real/holdout.py approve  --registration $REG \
        --name "..." --statement "..."
    uv run --no-sync python scripts/real/holdout.py execute  --registration $REG --zero-unit percent
    uv run --no-sync python scripts/real/holdout.py resume   --registration $REG \
        --zero-unit percent --exec-dir <dir>
    uv run --no-sync python scripts/real/holdout.py close    --registration $REG \
        --name "..." --reason "..."
    uv run --no-sync python scripts/real/holdout.py anchor   --registration $REG
    uv run --no-sync python scripts/real/holdout.py abandon  --registration $REG \
        --name "..." --reason "..."     (before the opening only)

Private (git-ignored): the drafts, the registry, the lock and freeze files, the holdout panel,
its observation cache and the run directory. Shareable: the aggregate summary under
data/wrds/reports/shareable/holdout/, checked by assert_shareable.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import research as dev  # noqa: E402  (the development workflow's helpers, unchanged)

from amopt.core.hashing import canonical_sha256  # noqa: E402
from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.forecasting.engine import TableCache  # noqa: E402
from amopt.forecasting.real_data import RealMarket, prepare_panel  # noqa: E402
from amopt.validation import holdout_10b as hb  # noqa: E402
from amopt.validation import real_research as rr  # noqa: E402
from amopt.validation.governance import Preregistration, Registry  # noqa: E402
from amopt.validation.holdout_workflow import build_freeze  # noqa: E402
from amopt.validation.model_selection import select  # noqa: E402
from amopt.validation.real_registration import CANDIDATES  # noqa: E402
from amopt.validation.runtime_spec import code_sha256, lock_sha256  # noqa: E402

OUT, REG, PROTOCOL, DRAFTS = dev.OUT, dev.REG, dev.PROTOCOL, dev.DRAFTS
HOLDOUT_PROTOCOL = ROOT / "configs" / "real" / "holdout-protocol.toml"
PRIVATE = ROOT / "artifacts" / "real" / "holdout"
HOLDOUT_PANEL = OUT / "research" / "real" / "holdout" / "panel.parquet"
OBS_HOLDOUT = OUT / "research" / "real" / "observations-holdout"
RUNS = OUT / "reports" / "local" / "holdout"
SHARE = OUT / "reports" / "shareable" / "holdout"


def _say(line: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {line}", flush=True)


def _plan() -> tuple[Any, Any, hb.HoldoutPlan]:
    proto, splits = dev._protocol()
    return proto, splits, hb.plan_from_manifests(OUT, proto)


def _pre_binding(plan: hb.HoldoutPlan) -> dict[str, Any]:
    """Everything bound BEFORE the opening (no holdout file read)."""
    return {
        "code": code_sha256(ROOT),
        "lock": lock_sha256(ROOT),
        "vintage": dev._vintage(),
        "holdout_months": plan.months_fingerprint,
        "development_panel_sha256": rr.file_sha256(dev.PANEL),
        "protocol_sha256": rr.file_sha256(PROTOCOL),
        "holdout_protocol_sha256": rr.file_sha256(HOLDOUT_PROTOCOL),
    }


def _manifest(registration: Path, content: dict[str, Any]) -> dict[str, Any]:
    sel = {
        "styles": content["holdout"]["deployed"],
        "report_sha256": content["holdout"]["selection_report_sha256"],
        "development_runs": content["holdout"]["development_runs"],
    }
    deployed = sorted({v["deployed"] for v in sel["styles"].values()})
    m = build_freeze(
        selected_models=deployed, registration=registration, protocol=PROTOCOL, root=ROOT
    )
    return {
        **m,
        "development_selection": sel,
        "holdout_protocol": tomllib.loads(HOLDOUT_PROTOCOL.read_text()),
    }


def _paths(eid: str) -> tuple[Path, Path]:
    return PRIVATE / f"{eid}.lock", PRIVATE / f"{eid}.freeze.json"


def _sealed(registration: Path) -> tuple[hb.SealedHoldout, dict[str, Any], hb.HoldoutPlan]:
    _, _, plan = _plan()
    pr = Preregistration.from_toml(registration)
    reg = Registry(REG)
    reg.check_unchanged(pr)
    lock, _ = _paths(pr.experiment_id)
    return hb.SealedHoldout(lock, reg, registration, plan), dict(pr.content), plan


def cmd_status(a: argparse.Namespace) -> None:
    _, _, plan = _plan()
    st = hb.period_state(Registry(REG), plan)
    print(
        json.dumps(
            {
                "plan": {k: v for k, v in plan.to_dict().items() if k != "months"},
                "months": f"{plan.months[0]} to {plan.months[-1]} ({len(plan.months)})",
                "state": st["state"],
                "experiments": st["experiments"],
                "events": [(e["seq"], e["kind"], e["experiment_id"]) for e in st["events"]],
            },
            indent=1,
        )
    )


def cmd_draft(a: argparse.Namespace) -> None:
    if not (a.h1 and a.h5):
        sys.exit("draft needs --h1 and --h5: the VALID REAL-10A-DEV2 run directories")
    runs = rr.check_selection_runs(
        {1: a.h1, 5: a.h5}, registry=REG, out_local=OUT / "reports" / "local"
    )
    proto, _, plan = _plan()
    from amopt.data.calendar import TradingCalendar

    sessions = list(TradingCalendar().sessions(proto.start, proto.validation_end))
    rep = select(runs, candidates=CANDIDATES, year_of=lambda t: sessions[t].year)
    reg = Registry(REG)
    dev_eid = runs[1]["experiment_id"]
    dev = next(
        e["data"]["content"]
        for e in reversed(reg.verify())
        if e["experiment_id"] == dev_eid and e["kind"] in ("register", "amend")
    )
    sel = hb.frozen_selection(
        rep,
        report_sha256=canonical_sha256(rep),
        development_runs={
            "h1_experiment": dev_eid,
            "h5_experiment": runs[5]["experiment_id"],
            "h1_registration_sha256": runs[1]["registration_sha256"],
            "h5_registration_sha256": runs[5]["registration_sha256"],
        },
    )
    content = hb.registration_content(
        experiment_id=a.experiment,
        plan=plan,
        selection=sel,
        development=dev,
        candidates=CANDIDATES,
        binding=_pre_binding(plan),
        protocol=tomllib.loads(HOLDOUT_PROTOCOL.read_text()),
    )
    DRAFTS.mkdir(parents=True, exist_ok=True)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    path = DRAFTS / f"{a.experiment}.toml"
    path.write_text(hb.toml_dumps(content))
    manifest = _manifest(path, content)
    path.write_text(
        "# DRAFT of the Phase 10B holdout registration; NOT registered. Review it.\n"
        + hb.toml_dumps(hb.with_freeze(content, manifest))
    )
    _, mpath = _paths(a.experiment)
    mpath.write_text(json.dumps(manifest, indent=1, default=str))
    fam = hb.holdout_family(sel, CANDIDATES)
    print(
        json.dumps(
            {
                "draft": str(path.relative_to(ROOT)),
                "period": f"{plan.start} to {plan.end}",
                "sessions": len(plan.sessions),
                "months": len(plan.months),
                "short_months": list(plan.short_months),
                "deployed": {s: f"{v['deployed']} ({v['kind']})" for s, v in sel["styles"].items()},
                "HB1": sum(h["family"] == "HB1" for h in fam),
                "HB2": {f"h{H}": sum(h["family"] == f"HB2-h{H}" for h in fam) for H in hb.HORIZONS},
                "leakage_origins": content["holdout"]["leakage_origins"],
                "freeze_sha256": canonical_sha256(manifest),
            },
            indent=1,
        )
    )


def cmd_register(a: argparse.Namespace) -> None:
    pr = Preregistration.from_toml(a.registration)
    if "holdout" not in pr.content or "freeze" not in pr.content:
        sys.exit("STOP: not a holdout registration with its [freeze] section (run draft)")
    print(json.dumps(Registry(REG).register(pr)["entry_sha256"]))


def cmd_freeze(a: argparse.Namespace) -> None:
    sh, content, _ = _sealed(a.registration)
    manifest = _manifest(a.registration, content)
    _, mpath = _paths(sh.eid)
    saved = json.loads(mpath.read_text())
    if canonical_sha256(manifest) != canonical_sha256(saved):
        sys.exit(
            "STOP: the manifest rebuilt from this checkout differs from the draft's (code, "
            "settings or protocol changed since draft): draft again"
        )
    body = sh.freeze(manifest)
    print(
        json.dumps(
            {
                "locked": sh.eid,
                "definition_sha256": body["definition_sha256"],
                "seal_sha256": body["seal_sha256"],
            },
            indent=1,
        )
    )


def cmd_approve(a: argparse.Namespace) -> None:
    if not (a.name and a.statement):
        sys.exit("approve needs --name and --statement")
    sh, _, _ = _sealed(a.registration)
    e = sh.approve(by=a.name, statement=a.statement)
    print(json.dumps({"approved": sh.eid, "entry_sha256": e["entry_sha256"]}, indent=1))


def _load(
    access: hb.HoldoutAccess, proto: Any, splits: Any, plan: hb.HoldoutPlan, zero_unit: str
) -> tuple[RealMarket, dict[str, Any]]:
    """The holdout's whole history (2015 to the end of the data), inside the opening, through
    the UNCHANGED development loaders: only the in-memory protocol view differs."""
    q = hb.unsealed_protocol(proto, plan, access)  # refuses without the live access
    inp = dev._inputs(q, splits, zero_unit)  # the development helper, on the view
    for line in prepare_panel(OUT / "normalized", inp.spots, q, HOLDOUT_PANEL):
        _say(line)
    hb.unsealed_protocol(proto, plan, access)  # still the live opening
    mk = RealMarket.from_panel(
        HOLDOUT_PANEL,
        q,
        spots=inp.spots,
        dividends=inp.dividends,
        curves=inp.curves,
        input_report=inp.report,
        progress=_say,
    )
    data = {
        "panel_sha256": rr.file_sha256(HOLDOUT_PANEL),
        "inputs_sha256": rr.fingerprint_inputs(inp.fingerprint_view()),
        "protocol_sha256": rr.file_sha256(PROTOCOL),
        "last_session": mk.days[-1].isoformat(),
        "sessions": mk.n_days,
    }
    if mk.days[-1] != plan.end:
        raise SystemExit(f"STOP: the holdout market ends {mk.days[-1]}, the plan {plan.end}")
    return mk, data


def _run(a: argparse.Namespace, resume: bool) -> None:
    proto, splits = dev._protocol()
    sh, content, plan = _sealed(a.registration)
    if not a.zero_unit:
        sys.exit("--zero-unit is required (the owner confirmed 'percent')")
    manifest = _manifest(a.registration, content)
    binding = _pre_binding(plan)
    if binding != content["runtime"]["binding"]:
        diff = sorted(k for k in binding if binding[k] != content["runtime"]["binding"].get(k))
        sys.exit(f"STOP: the binding differs from the registered one in {diff}; nothing opened")
    if resume:
        access = sh.resume(
            exec_dir=a.exec_dir, current_manifest=manifest, binding=binding, actor=a.actor
        )
    else:
        access = sh.start(
            actor=a.actor,
            current_manifest=manifest,
            binding=binding,
            exec_dir=hb.new_exec_dir(RUNS, sh.eid),
        )
        _say(
            f"OPENED the holdout period {plan.period_id[:12]} once: "
            f"execution {access.exec_dir.name}"
        )
    try:
        mk, data = _load(access, proto, splits, plan, a.zero_unit)
        rec = access.exec_dir / "holdout-data.json"
        if rec.exists() and json.loads(rec.read_text()) != data:
            raise SystemExit("STOP: the holdout data differs from the started execution's")
        rec.write_text(json.dumps(data))
        Registry(REG).log("holdout_data", sh.eid, {"period_id": plan.period_id, **data})
        from amopt.validation.obs_cache import CacheKey, ObservationCache

        tables = TableCache(rate=math.nan, max_tables=4096, memo_observations=True)
        ob = {
            "code": binding["code"],
            "lock": binding["lock"],
            "vintage": binding["vintage"],
            "inputs": {k: data[k] for k in ("panel_sha256", "inputs_sha256", "protocol_sha256")},
        }
        cache = ObservationCache(OBS_HOLDOUT, CacheKey.from_binding(ob, mk))
        workers = a.workers or dev._default_workers(len(mk.contracts))
        cache.build(mk, workers=workers, progress=_say, heartbeat=60.0)
        obs = cache.load(tables, progress=_say)
        verified = cache.verify(mk, obs, cache.verification_sessions(mk))
        cfg = hb.eval_config_of(content, [d.isoformat() for d in mk.days])
        first = mk.days.index(plan.start)
        sel = {"styles": content["holdout"]["deployed"]}
        result = hb.evaluate_holdout(
            mk,
            tables,
            obs,
            first,
            cfg,
            sel,
            year_of=hb.years_of(mk.days),
            checkpoint=access.exec_dir / "folds",
            progress=_say,
            run_key=canonical_sha256({"freeze": canonical_sha256(manifest), "data": data}),
        )
        result["observations"] = {"verified_sessions": verified, "key": cache.key.digest}
        if not verified:
            result["status"] = "INVALID"
            result["checks_ran"]["observations_verified"] = False
        share = hb.shareable_summary(sh.eid, plan, result)
        acq.assert_shareable(json.loads(json.dumps(share, default=str)))
        local = access.exec_dir / "results.json"
        local.write_text(json.dumps({**result, "data": data}, default=str))
        SHARE.mkdir(parents=True, exist_ok=True)
        sp = SHARE / f"{sh.eid}-{access.exec_dir.name}.json"
        sp.write_text(json.dumps(share, indent=1, default=str))
        e = sh.record_result(
            access,
            status=result["status"],
            summary={
                "shareable_sha256": rr.file_sha256(sp),
                "results_sha256": rr.file_sha256(local),
            },
        )
        print(
            json.dumps(
                {
                    "status": result["status"],
                    "shareable": str(sp.relative_to(ROOT)),
                    "result_entry_sha256": e["entry_sha256"],
                },
                indent=1,
            )
        )
    except BaseException as e:  # a crash is recorded; the execution can be resumed or closed
        sh.record_failure(access, f"{type(e).__name__}: {e}")
        print(
            f"\nThe execution stopped and was recorded. Resume it unchanged with:\n"
            f"  uv run --no-sync python scripts/real/holdout.py resume --registration "
            f"{a.registration} --zero-unit {a.zero_unit} --exec-dir {access.exec_dir}\n"
            "or close it as INCOMPLETE with the close command. It is never re-run."
        )
        raise


def cmd_abandon(a: argparse.Namespace) -> None:
    """Retire a freeze BEFORE the opening (kept, logged); the period can then be locked by a
    new registration, again under the period seal."""
    if not (a.name and a.reason):
        sys.exit("abandon needs --name and --reason (at least 20 characters)")
    sh, _, _ = _sealed(a.registration)
    e = sh.abandon(by=a.name, reason=a.reason)
    print(json.dumps({"abandoned": sh.eid, "entry_sha256": e["entry_sha256"]}))


def cmd_close(a: argparse.Namespace) -> None:
    if not (a.name and a.reason):
        sys.exit("close needs --name and --reason")
    sh, _, _ = _sealed(a.registration)
    e = sh.record_incomplete(by=a.name, reason=a.reason)
    print(json.dumps({"closed": sh.eid, "status": "INCOMPLETE", "entry_sha256": e["entry_sha256"]}))


def cmd_anchor(a: argparse.Namespace) -> None:
    """Hashes to post publicly (for example as a PR comment): they reveal nothing about the
    data, and make any later rewrite of the local registry detectable."""
    sh, _, plan = _sealed(a.registration)
    st = hb.period_state(sh.registry, plan)
    head = sh.registry.verify()[-1]
    print(
        json.dumps(
            {
                "experiment": sh.eid,
                "period_id": plan.period_id,
                "state": st["state"],
                "registry_head": {"seq": head["seq"], "entry_sha256": head["entry_sha256"]},
                "period_events": [
                    (e["seq"], e["kind"], e["entry_sha256"][:16]) for e in st["events"]
                ],
            },
            indent=1,
        )
    )


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument(
        "step",
        choices=[
            "status",
            "draft",
            "register",
            "freeze",
            "approve",
            "abandon",
            "execute",
            "resume",
            "close",
            "anchor",
        ],
    )
    ap.add_argument("--registration", type=Path)
    ap.add_argument("--experiment", default="REAL-10B-HOLDOUT")
    ap.add_argument("--h1", type=Path)
    ap.add_argument("--h5", type=Path)
    ap.add_argument("--zero-unit", choices=["percent", "decimal"])
    ap.add_argument("--name")
    ap.add_argument("--statement")
    ap.add_argument("--reason")
    ap.add_argument("--exec-dir", type=Path)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--actor", default="owner")
    return ap


def main(argv: list[str] | None = None) -> None:
    a = build_parser().parse_args(argv)
    if a.step not in ("status", "draft") and a.registration is None:
        sys.exit(f"{a.step} needs --registration")
    if a.step == "resume" and a.exec_dir is None:
        sys.exit("resume needs --exec-dir (the started execution's directory)")
    {
        "status": cmd_status,
        "draft": cmd_draft,
        "register": cmd_register,
        "freeze": cmd_freeze,
        "approve": cmd_approve,
        "abandon": cmd_abandon,
        "execute": lambda x: _run(x, False),
        "resume": lambda x: _run(x, True),
        "close": cmd_close,
        "anchor": cmd_anchor,
    }[a.step](a)


if __name__ == "__main__":
    main()
