"""Real-data research workflow (LOCAL ONLY, on the owner's Mac). One entry point for every
phase from the PR #12 corrections on; docs/real-data/workflow.md has the full sequence.

    uv run --no-sync python scripts/real/research.py prepare --zero-unit percent
    uv run --no-sync python scripts/real/research.py fingerprints --zero-unit percent
    uv run --no-sync python scripts/real/research.py smoke --zero-unit percent [--sessions 260]
    uv run --no-sync python scripts/real/research.py observe --zero-unit percent [--repair]
    uv run --no-sync python scripts/real/research.py draft --zero-unit percent --prefix REAL-10A-DEV
    uv run --no-sync python scripts/real/research.py register \
        --registration configs/real/drafts/REAL-10A-DEV-H1.toml
    uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV-H1 \
        --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV-H1 on 2015-2023"
    uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
        --registration configs/real/drafts/REAL-10A-DEV-H1.toml [--rerun-reason "..."]

Paths (all git-ignored, private):
- panel: data/wrds/research/real/panel.parquet;
- registry: artifacts/real/registry.jsonl;
- reports: data/wrds/reports/local/<experiment>/<stamp>/ (private) and
  data/wrds/reports/shareable/<experiment>/<stamp>.json (aggregates, checked by
  assert_shareable).

Supporting inputs come from the validated adapters (``amopt.forecasting.real_inputs``). The
sealed holdout (2024-2025) is never read. Nothing here connects to WRDS or reads a password.
``observe`` builds (or resumes, or with ``--repair`` repairs) the shared observation cache
of the development sessions, for this code and these inputs: once, for every horizon and
resumption; ``--status`` reports it. ``evaluate`` uses it (building what is missing), and
verifies two cached sessions against a fresh computation; ``--no-obs-cache`` observes
directly instead. ``smoke`` scores no target.
``evaluate`` refuses unless the experiment is registered,
authorized by the owner and bound to this exact code, lock, vintage and inputs.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.licensing import Purpose  # noqa: E402
from amopt.forecasting.real_data import (  # noqa: E402
    RealMarket,
    RealProtocol,
    holdout_months,
    panel_counts,
    peak_rss_gib,
    prepare_panel,
    session_days,
)
from amopt.forecasting.real_inputs import supporting_inputs  # noqa: E402
from amopt.validation import real_registration as rg  # noqa: E402
from amopt.validation import real_research as rr  # noqa: E402
from amopt.validation.governance import Preregistration, Registry  # noqa: E402
from amopt.validation.runtime_spec import code_sha256, lock_sha256, validate_runtime  # noqa: E402

OUT = ROOT / "data" / "wrds"
PROTOCOL = ROOT / "configs" / "real" / "protocol.toml"
PANEL = OUT / "research" / "real" / "panel.parquet"
REG = ROOT / "artifacts" / "real" / "registry.jsonl"
#: the shared observation cache (private, git-ignored under data/)
OBS_CACHE = OUT / "research" / "real" / "observations"
LICENCES = ROOT / "data" / "licences.toml"
DRAFTS = ROOT / "configs" / "real" / "drafts"


def _protocol() -> tuple[RealProtocol, Any]:
    raw = tomllib.loads(PROTOCOL.read_text())
    return RealProtocol.from_toml(PROTOCOL), raw["splits"]


def _inputs(proto: RealProtocol, splits: Any, zero_unit: str) -> Any:
    years = range(proto.start.year, proto.validation_end.year + 1)
    return supporting_inputs(
        OUT, secids=acq.load_secids(OUT), underlyings=list(proto.underlyings),
        american=proto.american, years=years, last_day=proto.validation_end,
        yield_window=(proto.start, splits["yield_window_end"]), zero_unit=zero_unit,
    )  # fmt: skip


def _vintage() -> str:
    """The acquisition manifest of the full download (its UTC times and part hashes)."""
    m = acq._manifest_path(OUT, "full")
    return rr.file_sha256(m) if m.exists() else "missing"


def _binding(inp: Any) -> dict[str, Any]:
    return {
        "code": code_sha256(ROOT),
        "lock": lock_sha256(ROOT),
        "vintage": _vintage(),
        "inputs": {
            "panel_sha256": rr.file_sha256(PANEL),
            "inputs_sha256": rr.fingerprint_inputs(inp.fingerprint_view()),
            "protocol_sha256": rr.file_sha256(PROTOCOL),
        },
    }


def _market(proto: RealProtocol, inp: Any, through: Any = None) -> RealMarket:
    return RealMarket.from_panel(PANEL, proto, spots=inp.spots, dividends=inp.dividends,
                                 curves=inp.curves, input_report=inp.report, through=through,
                                 progress=_say)  # fmt: skip


def _say(line: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {line}", flush=True)


#: Memory-safe parallel observation (Phase 10A calendar hotfix; benchmark in
#: docs/phase10/calendar-hotfix-10a.md). A worker holds the market's skeleton: measured
#: 0.07 GiB of interpreter plus ~1.5 KiB per contract (0.46 GiB for 278,064 contracts), with
#: six workers beside a 0.95 GiB main process totalling 4.08 GiB. The rule budgets 2 KiB per
#: contract (+35%), 0.5 GiB of margin on the main process, and half the physical memory.
WORKER_BASE_GIB = 0.10
WORKER_KIB_PER_CONTRACT = 2.0
MAIN_MARGIN_GIB = 0.5
MEMORY_SHARE = 0.5
MAX_WORKERS = 6


def _ram_gib() -> float:
    try:
        return float(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")) / 2**30
    except (ValueError, OSError, AttributeError):
        return 16.0


def safe_workers(cores: int, ram_gib: float, contracts: int, main_gib: float) -> tuple[int, str]:
    """Workers that leave two cores free, at most MAX_WORKERS, and keep the main process
    plus every worker within MEMORY_SHARE of physical memory; with the reasoning."""
    worker = WORKER_BASE_GIB + WORKER_KIB_PER_CONTRACT * contracts / 2**20
    main = main_gib + MAIN_MARGIN_GIB
    budget = MEMORY_SHARE * ram_gib
    fit = int((budget - main) // worker) if budget > main else 0
    n = max(1, min(MAX_WORKERS, cores - 2, fit))
    why = (f"{n} worker(s): {cores} cores - 2, at most {MAX_WORKERS}, and memory: main "
           f"{main:.1f} GiB + {n} x {worker:.2f} GiB ({contracts:,} contracts) = "
           f"{main + n * worker:.1f} GiB of a {budget:.1f} GiB budget ({MEMORY_SHARE:.0%} of "
           f"{ram_gib:.0f} GiB)")  # fmt: skip
    return n, why


def _default_workers(contracts: int | None = None) -> int:
    """Before the market is loaded (smoke): the rule with a 600,000-contract market and a
    1 GiB main process; after (observe, evaluate): the market's own figures."""
    n, why = safe_workers(os.cpu_count() or 2, _ram_gib(),
                          600_000 if contracts is None else contracts,
                          1.0 if contracts is None else peak_rss_gib())  # fmt: skip
    _say(f"parallel observation: {why} (override with --workers)")
    return n


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("step", choices=["prepare", "fingerprints", "smoke", "observe", "draft",
                                     "register", "authorize", "evaluate"])  # fmt: skip
    ap.add_argument("--zero-unit", choices=["percent", "decimal"])
    ap.add_argument("--registration", type=Path)
    ap.add_argument("--experiment")
    ap.add_argument("--name")
    ap.add_argument("--statement")
    ap.add_argument("--prefix", default="REAL-10A-DEV")
    ap.add_argument("--rerun-reason")
    ap.add_argument("--resume", type=Path, help="evaluate: an incomplete run directory to resume")
    ap.add_argument("--sessions", type=int, default=260)
    ap.add_argument("--repair", action="store_true",
                    help="observe: recompute cached chunks that fail their checks")  # fmt: skip
    ap.add_argument("--status", action="store_true",
                    help="observe: report the cache's state without computing")  # fmt: skip
    ap.add_argument("--no-obs-cache", action="store_true",
                    help="evaluate: observe directly, without the shared cache")  # fmt: skip
    ap.add_argument("--workers", type=int, default=None,
                    help="processes observing sessions in parallel (identical results); "
                         "default: memory-safe (see _default_workers)")  # fmt: skip
    ap.add_argument("--heartbeat", type=float, default=60.0,
                    help="observe/evaluate: seconds between liveness lines")  # fmt: skip
    ap.add_argument("--migrate-from",
                    help="observe: an older cache directory (name under the cache root) whose "
                         "completed chunks are checked and carried into this cache")  # fmt: skip
    return ap


def _preflight(inp: Any) -> Any:
    """The calendar preflight of the panel (before any observation): an aggregate report,
    saved as shareable; a violated assumption stops the run."""
    from amopt.validation.calendar_preflight import calendar_preflight

    t0 = time.perf_counter()
    pf = calendar_preflight(PANEL, dividends=inp.dividends)
    full = OUT / "reports" / "local" / "calendar_preflight.json"  # PRIVATE: per-expiry detail
    share = OUT / "reports" / "shareable" / "calendar_preflight.json"  # counts only
    for f in (full, share):
        f.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(json.dumps(pf.report, indent=1, default=str))
    acq.assert_shareable(pf.shareable())
    share.write_text(json.dumps(pf.shareable(), indent=1))
    _say(f"{pf.summary()} ({time.perf_counter() - t0:.0f} s; detail {os.path.relpath(full, ROOT)},"
         f" shareable {os.path.relpath(share, ROOT)})")  # fmt: skip
    for u in pf.report["unresolved"]:
        _say(f"  unresolved, excluded: {u['root']} {u['expiry']} ({u['weekday']}) "
             f"{u['settlement']}: {u['rows']:,} rows, {u['contracts']} contracts: "
             f"{u['rule']}")  # fmt: skip
    for g in pf.report["groups"]:
        if g["resolved"]:
            _say(f"  resolved: {g['root']} {g['expiry']} {g['settlement']}: {g['rows']:,} rows "
                 f"-> last trading session {g['last_trading_session']} (announced "
                 f"{g['announced']}; earlier observations use the listed date)")  # fmt: skip
    if pf.status == "stop":
        problems = (pf.report["conflicts"] + pf.report["unknown_settlement_codes"]
                    + pf.report["quoted_after_expiry"])  # fmt: skip
        sys.exit("STOP: calendar preflight:\n  " + "\n  ".join(problems))
    return pf


def _status(binding: Mapping[str, Any], days: Sequence[Any]) -> None:
    """The current key's cache, and every other cache directory with its code (no market
    is loaded: the key needs only the development sessions)."""
    from types import SimpleNamespace

    from amopt.validation.obs_cache import MIGRATE_FROM, CacheKey, ObservationCache

    cur = ObservationCache(OBS_CACHE, CacheKey.from_binding(
        binding, SimpleNamespace(holdout_start=len(days), days=list(days))))  # fmt: skip
    others = []
    for d in sorted(OBS_CACHE.glob("*/key.json")) if OBS_CACHE.exists() else []:
        if d.parent == cur.dir:
            continue
        f = json.loads(d.read_text())
        m = json.loads((d.parent / "manifest.json").read_text()) if (
            d.parent / "manifest.json").exists() else {"chunks": {}, "complete": False}  # fmt: skip
        others.append({"dir": d.parent.name, "code": str(f.get("code"))[:12],
                       "chunks": len(m["chunks"]), "complete": bool(m.get("complete")),
                       "migratable_code": f.get("code") in MIGRATE_FROM})  # fmt: skip
    print(json.dumps({"current": {"key": cur.key.digest[:24], **cur.status()},
                      "other_directories": others}, indent=1))  # fmt: skip


def _check_exclusions(pf: Any, mk: Any) -> None:
    """The market excluded exactly the rows the preflight reported (full market only)."""
    got = int(mk.params["expiry_exclusions"]["rows"])
    if got != pf.excluded_rows:
        sys.exit(f"STOP: the market excluded {got:,} rows for their expiry, the preflight "
                 f"{pf.excluded_rows:,}")  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    a = build_parser().parse_args(argv)
    if a.step == "register":
        p = Preregistration.from_toml(a.registration)
        errs = rr.unavailable_method_errors(p) + validate_runtime(p, rr.supported_real_methods())
        if errs:
            sys.exit("STOP: not registrable:\n  " + "\n  ".join(errs))
        print(json.dumps(Registry(REG).register(p), indent=1))
        return
    if a.step == "authorize":
        if a.registration is None or a.experiment is None:
            sys.exit("authorize needs --experiment and --registration (the file you reviewed)")
        print(
            json.dumps(
                rr.authorize(
                    REG,
                    a.experiment,
                    registration=a.registration,
                    by=a.name or "",
                    statement=a.statement or "",
                ),
                indent=1,
            )
        )
        return
    if a.zero_unit is None:
        sys.exit("--zero-unit is required (the owner confirmed 'percent' on the sample)")
    acq.require_licence(LICENCES, Purpose.RESEARCH)
    proto, splits = _protocol()
    inp = _inputs(proto, splits, a.zero_unit)
    proto = replace(proto, index_yield=inp.yields)
    # PRIVATE: which dividends were excluded or flagged, and why (dates, raw vendor values)
    issues = PANEL.parent / "dividend-issues.local.txt"
    issues.parent.mkdir(parents=True, exist_ok=True)
    issues.write_text("".join(f"{x}\n" for x in inp.local_issues))
    dx = inp.report.get("dividends_excluded_declaration", {})
    dup = dx.get("with_a_kept_dividend_on_the_same_ex_date", 0)
    _say(f"dividends kept: {inp.report.get('dividends_kept')}; excluded for their declaration "
         f"date: {sum(dx.values())}, of which {dup} "
         f"have a kept dividend on the same ex-date (no dividend lost) and "
         f"{dx.get('without_one (dividends unknown to the market)', 0)} do not (details, private: "
         f"{os.path.relpath(issues, ROOT)})")  # fmt: skip
    if a.step == "prepare":
        for line in prepare_panel(OUT / "normalized", inp.spots, proto, PANEL):
            print(line, flush=True)
        (PANEL.parent / "inputs-report.json").write_text(
            json.dumps(inp.report, indent=1, default=str)
        )
        print("supporting inputs:", json.dumps(inp.report, default=str))
        return
    binding = _binding(inp)
    if a.step == "fingerprints":
        print(json.dumps(binding, indent=1))
        return
    workers = a.workers or (_default_workers() if a.step == "smoke" else 1)
    all_days = session_days(proto.start, proto.validation_end)
    if a.step == "draft":
        from amopt.data.readiness import verified_coverage

        cov = verified_coverage(OUT)
        hm = holdout_months(OUT / "normalized", proto)
        if not hm:
            raise SystemExit("the verified manifests show no holdout month with quotes")
        hold = (
            f"the sealed final holdout: {hm[0]} to {hm[-1]} ({len(hm)} months with quotes; "
            f"coverage {cov.first_month} to {cov.last_month} from the verified acquisition and "
            f"normalization manifests; empty partitions {', '.join(cov.empty) or 'none'} are "
            f"not coverage; the last month is "
            f"{'SHORT in the download' if cov.last_month_short else 'not short in the download'}"
            f"; {cov.sessions_excluded_by_rule()} early-close sessions have no quotes by rule; "
            f"coverage fingerprint "
            f"{cov.fingerprint()[:16]}); never read by the development workflow; "
            f"the development evaluation ends {proto.validation_end}"
        )
        # the market's sessions and holdout index, without loading the panel
        from amopt.validation.sensitivity import registration_section

        # the pre-registered SPY dividend sensitivity analysis, when dividends are lost
        sec = registration_section([ex for u, ex in inp.lost_dividends if u == "SPY"],
                                   inp.dividends.get("SPY", []),
                                   period=(all_days[0], all_days[-1]))  # fmt: skip
        if sec is not None:
            _say(f"registering the SPY dividend sensitivity analysis: {len(sec['lost_ex_dates'])} "
                 f"lost ex-date(s) in the period, window {sec['declaration_lead_sessions']} "
                 "sessions before each, plus the horizon")  # fmt: skip
        for p in rg.draft(rg.DraftConfig(a.prefix), DRAFTS, binding=binding, days=all_days,
                          holdout_start=len(all_days), holdout=hold,
                          sensitivity=sec):  # fmt: skip
            print("validated draft (not registered):", p)
        return
    if a.step == "smoke":
        from amopt.forecasting.arch_g import G_METHODS
        from amopt.forecasting.arch_ml import ML_METHODS
        from amopt.forecasting.engine import TableCache
        from amopt.validation import forecast_eval as fe

        _preflight(inp)
        n = min(a.sessions, len(all_days))
        # only the sessions the smoke test uses: an exact prefix of the full market
        mk = _market(proto, inp, through=all_days[n - 1])
        am = int(mk.params["american_quotes"])
        _say(f"smoke: observing {n} sessions ({mk.params['rows']:,} quotes, {am:,} American) "
             f"with {workers} worker(s)")  # fmt: skip
        t0 = time.perf_counter()
        tables = TableCache(rate=float("nan"), max_tables=4096, memo_observations=True)
        obs = fe.observe_all(mk, tables, n - 1, workers=workers, progress=_say)  # type: ignore[arg-type]
        t_obs = time.perf_counter() - t0
        full = panel_counts(PANEL)
        per = t_obs / max(am, 1)
        _say(f"observed {n} sessions in {t_obs:.0f} s: {1000 * per * workers:.0f} ms of CPU per "
             f"American quote (American tables built: {tables.built:,})")  # fmt: skip
        hours = per * full["american"] / 3600
        _say(f"projection for one evaluation run (observing all {len(all_days):,} development "
             f"sessions, {full['american']:,} American quotes): about {hours:.1f} h with "
             f"{workers} worker(s), before forecasting")  # fmt: skip
        names = (*fe.METHODS_V2, *G_METHODS, *ML_METHODS)  # every implemented method
        t1 = time.perf_counter()
        _, failed, _, cost = fe._fit_all(mk, obs, names, n - 1, 1)  # type: ignore[arg-type]
        _say(f"fitted {len(names)} methods in {time.perf_counter() - t1:.0f} s")
        print("fit failures:", failed)
        print("fit seconds:", {k: round(v, 2) for k, v in cost.items()})
        print(f"peak memory {peak_rss_gib():.2f} GiB (this process; each worker adds its own)")
        print("market:", json.dumps(mk.params, default=str)[:2000])
        print("no target was scored (no real-market outcome was examined)")
        return
    pf = _preflight(inp)
    if a.step == "observe" and a.status:
        _status(binding, all_days)
        return
    mk = _market(proto, inp)
    _check_exclusions(pf, mk)
    if a.workers is None:  # memory-safe for this market (its contracts set a worker's size)
        workers = _default_workers(len(mk.contracts))
    if a.step == "observe":
        from amopt.validation.obs_cache import CacheError, CacheKey, ObservationCache, migrate
        from amopt.validation.parallel_observe import ObservationWorkerError

        cache = ObservationCache(OBS_CACHE, CacheKey.from_binding(binding, mk))
        try:
            done = cache.dir / "migration.json"
            if (
                a.migrate_from
                and done.exists()
                and (json.loads(done.read_text())["from"]["dir"] == a.migrate_from)
            ):  # a rerun after the migration: its chunks are checked by the build as usual
                _say(f"migration from {a.migrate_from} already done ({done.name}); continuing")
            elif a.migrate_from:
                migrate(OBS_CACHE, a.migrate_from, cache, mk, workers=workers, progress=_say)
            t0 = time.perf_counter()
            info = cache.build(mk, workers=workers, progress=_say, repair=a.repair,
                               heartbeat=a.heartbeat)  # fmt: skip
            t_build = time.perf_counter() - t0
            t1 = time.perf_counter()
            obs = cache.load(progress=_say)
            t_load = time.perf_counter() - t1
            vs = cache.verification_sessions(mk)
            _say(f"verifying sessions {vs} against a fresh computation")
            t2 = time.perf_counter()
            cache.verify(mk, obs, vs)
            t_ver = time.perf_counter() - t2
        except CacheError as e:
            sys.exit(f"STOP: observation cache: {e}")
        except ObservationWorkerError as e:
            tail = "\n    ".join(e.worker_traceback.strip().splitlines()[-6:])
            sys.exit(f"STOP: {e}\n  worker traceback (last lines):\n    {tail}\n  every chunk "
                     f"finished before it is kept ({cache.status()['chunks']}/"
                     f"{len(cache.spans)}); rerun the same command once fixed")  # fmt: skip
        _say(f"observation cache complete: {len(obs):,} sessions, "
             f"{info['bytes'] / 2**20:.0f} MiB at {os.path.relpath(cache.dir, ROOT)}; built or "
             f"resumed in {t_build:.0f} s ({info['computed_chunks']} chunks computed, "
             f"{info['reused_chunks']} reused, {info['repaired_chunks']} repaired); loads in "
             f"{t_load:.0f} s; sessions {vs} verified identical in {t_ver:.0f} s; "
             f"peak memory {peak_rss_gib():.2f} GiB (main), "
             f"{info.get('worker_peak_gib')} GiB (largest worker)")  # fmt: skip
        return
    if a.registration is None:
        sys.exit("evaluate needs --registration")
    seeds = dict(tomllib.loads(a.registration.read_text()).get("seeds", {}))
    res = rr.run_registered(
        registration=a.registration, registry=REG, market=mk,
        actual_binding=binding | {"seeds": seeds},
        out_local=OUT / "reports" / "local", out_shareable=OUT / "reports" / "shareable",
        assert_shareable=acq.assert_shareable, rerun_reason=a.rerun_reason, progress=_say,
        resume=a.resume, observe_workers=workers, heartbeat=a.heartbeat,
        obs_cache=None if a.no_obs_cache else OBS_CACHE,
    )  # fmt: skip
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
