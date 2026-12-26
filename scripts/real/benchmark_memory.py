"""Memory and runtime benchmarks of the real-data workflow on a SYNTHETIC panel the size
of the owner's (Phase 10A memory hotfix). No licensed data is read.

    uv run --no-sync python scripts/real/benchmark_memory.py generate --out /tmp/bench
    uv run --no-sync python scripts/real/benchmark_memory.py load --out /tmp/bench
    uv run --no-sync python scripts/real/benchmark_memory.py load --out /tmp/bench \
        --through 2016-01-13
    uv run --no-sync python scripts/real/benchmark_memory.py observe --out /tmp/bench --sessions 20
    uv run --no-sync python scripts/real/benchmark_memory.py fold --out /tmp/bench --workers 2
    uv run --no-sync python scripts/real/benchmark_memory.py cache --out /tmp/bench \
        --panel european --sessions 0 --workers 2 --compare

``generate``: ``mixed.parquet`` (2,264 sessions; SPX 1,800 and SPY 1,200 rows a session:
6.79 million rows) and ``european.parquet`` (the same size, SPX only).
``load``: ``RealMarket.from_panel`` on ``mixed.parquet``.
``observe``: the smoke test's observation of the first sessions of ``mixed.parquet``: time
per American quote, and the memory of this process and of the workers.
``fold``: observe ALL 2,264 sessions of ``european.parquet`` (the full observation set
stays in memory, without American pricing tables, which take days of CPU here), then
evaluate the first walk-forward fold (63 origins, the ten registered methods, 200 draws).
That is the evaluation's working memory, and its time per origin.
``cache``: the shared observation cache (Phase 10A readiness) on the first ``--sessions``
sessions (0: all) of ``--panel``: build time, a rerun's reuse, load and verification
time, size on disk, peak memory; with ``--compare`` also the uncached observation, its
time, and whether the cached observations are bitwise identical to it.

Each step prints one JSON line. Peak memory is ``ru_maxrss``: this process, and the
largest child process (the observation workers).
"""

from __future__ import annotations

import argparse
import json
import pickle
import resource
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _gib(who: int) -> float:
    peak = resource.getrusage(who).ru_maxrss
    return round(peak / 2**30 if sys.platform == "darwin" else peak / 2**20, 2)


def _proto() -> Any:
    from amopt.forecasting.real_data import RealProtocol

    return RealProtocol.from_toml(ROOT / "configs" / "real" / "protocol.toml")


def _load(out: Path, name: str, through: date | None = None) -> Any:
    from amopt.forecasting.real_data import RealMarket

    inp = pickle.loads((out / f"{name}.inputs.pkl").read_bytes())
    return RealMarket.from_panel(out / f"{name}.parquet", _proto(), through=through, **inp)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("step", choices=["generate", "load", "observe", "fold", "cache", "workers"])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--through", type=date.fromisoformat)
    ap.add_argument("--sessions", type=int, default=20)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--panel", choices=["mixed", "european"], default="european")
    ap.add_argument("--compare", action="store_true")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    if a.step == "generate":
        from amopt.validation.synthetic_panel import panel_inputs, write_synthetic_panel

        a.out.mkdir(parents=True, exist_ok=True)
        res = {}
        for name, rows in (("mixed", {"SPX": 1800, "SPY": 1200}), ("european", {"SPX": 3000})):
            p = write_synthetic_panel(a.out / f"{name}.parquet", rows_per_session=rows)
            (a.out / f"{name}.inputs.pkl").write_bytes(pickle.dumps(panel_inputs(p)))
            res[name] = p.rows
        print(
            json.dumps(
                {"step": "generate", "rows": res, "seconds": round(time.perf_counter() - t0)}
            )
        )
        return
    if a.step == "load":
        mk = _load(a.out, "mixed", a.through)
        print(json.dumps({"step": "load", "through": str(a.through), "sessions": mk.n_days,
                          "rows": mk.params["rows"], "american": mk.params["american_quotes"],
                          "contracts": mk.params["contracts"],
                          "seconds": round(time.perf_counter() - t0, 1),
                          "peak_gib": _gib(resource.RUSAGE_SELF)}))  # fmt: skip
        return
    from amopt.forecasting.engine import TableCache
    from amopt.forecasting.real_data import session_days
    from amopt.validation import forecast_eval as fe

    if a.step == "cache":
        _cache_step(a)
        return
    if a.step == "workers":
        _workers_step(a)
        return
    if a.step == "observe":
        days = session_days(_proto().start, _proto().validation_end)
        mk = _load(a.out, "mixed", days[a.sessions - 1])
        t1 = time.perf_counter()
        tables = TableCache(rate=float("nan"), max_tables=4096, memo_observations=True)
        obs = fe.observe_all(mk, tables, mk.n_days - 1, workers=a.workers)  # type: ignore[arg-type]
        el = time.perf_counter() - t1
        am = int(mk.params["american_quotes"])
        obs_bytes = len(pickle.dumps(obs, protocol=5))
        print(json.dumps({"step": "observe", "sessions": mk.n_days, "workers": a.workers,
                          "quotes": mk.params["rows"], "american": am, "seconds": round(el, 1),
                          "wall_ms_per_american": round(1000 * el / max(am, 1), 1),
                          "cpu_ms_per_american": round(1000 * el * a.workers / max(am, 1), 1),
                          "obs_bytes_per_session": obs_bytes // mk.n_days,
                          "memo_entries": len(tables.iv_memo),
                          "peak_gib": _gib(resource.RUSAGE_SELF),
                          "peak_worker_gib": _gib(resource.RUSAGE_CHILDREN)}))  # fmt: skip
        return
    # fold: the full observation set, then one walk-forward fold
    from amopt.validation.real_registration import BENCHMARKS, CANDIDATES

    mk = _load(a.out, "european")
    t1 = time.perf_counter()
    tables = TableCache(rate=float("nan"), max_tables=4096, memo_observations=True)
    obs = fe.observe_all(mk, tables, mk.n_days - 1, workers=a.workers)  # type: ignore[arg-type]
    t_obs = time.perf_counter() - t1
    after_obs = _gib(resource.RUSAGE_SELF)
    methods = (*BENCHMARKS.values(), *CANDIDATES)
    cfg = fe.EvalConfig(horizon=1, n_draws=200, initial_window=756, test_size=63, origin_step=1,
                        methods=methods)  # fmt: skip
    n = 756 + 63 + 2 * 1 + 1
    one = mk.truncated(n - 1)  # exactly one fold; ``obs`` (all sessions) stays in memory
    t2 = time.perf_counter()
    res = fe.evaluate(one, tables, {d: obs[d] for d in range(n)}, cfg)  # type: ignore[arg-type]
    t_fold = time.perf_counter() - t2
    origins = len({r["t"] for r in res["rows"]})
    print(json.dumps({"step": "fold", "sessions_observed": len(obs), "quotes": mk.params["rows"],
                      "observe_seconds": round(t_obs), "peak_after_observation_gib": after_obs,
                      "fold_origins": origins, "fold_rows": len(res["rows"]),
                      "fold_seconds": round(t_fold),
                      "seconds_per_origin": round(t_fold / max(origins, 1), 1),
                      "rows_bytes_per_origin": len(pickle.dumps(res["rows"])) // max(origins, 1),
                      "peak_gib": _gib(resource.RUSAGE_SELF),
                      "peak_worker_gib": _gib(resource.RUSAGE_CHILDREN)}))  # fmt: skip


def _cache_step(a: argparse.Namespace) -> None:
    import shutil

    from amopt.forecasting.engine import TableCache
    from amopt.forecasting.real_data import session_days
    from amopt.validation import forecast_eval as fe
    from amopt.validation.obs_cache import CacheKey, ObservationCache, identical

    days = session_days(_proto().start, _proto().validation_end)
    mk = _load(a.out, a.panel, days[a.sessions - 1] if a.sessions else None)
    binding = {"code": "benchmark", "lock": "benchmark", "vintage": "synthetic",
               "inputs": {"panel": a.panel, "sessions": mk.n_days}}  # fmt: skip
    root = a.out / "obs-cache"
    shutil.rmtree(root, ignore_errors=True)
    c = ObservationCache(root, CacheKey.from_binding(binding, mk))
    t = time.perf_counter()
    built = c.build(mk, workers=a.workers)
    t_build = time.perf_counter() - t
    t = time.perf_counter()
    rerun = c.build(mk, workers=a.workers)
    t_rerun = time.perf_counter() - t
    tables = TableCache(rate=float("nan"), memo_observations=True)
    t = time.perf_counter()
    obs = c.load(tables)
    t_load = time.perf_counter() - t
    peak_load = _gib(resource.RUSAGE_SELF)
    vs = c.verification_sessions(mk)
    t = time.perf_counter()
    c.verify(mk, obs, vs)
    t_verify = time.perf_counter() - t
    res: dict[str, Any] = {
        "step": "cache", "panel": a.panel, "sessions": mk.n_days, "quotes": mk.params["rows"],
        "american": mk.params["american_quotes"], "workers": a.workers,
        "chunks": len(c.spans), "build_seconds": round(t_build, 1),
        "rerun_seconds": round(t_rerun, 2), "rerun_reused_chunks": rerun["reused_chunks"],
        "rerun_computed_chunks": rerun["computed_chunks"], "load_seconds": round(t_load, 1),
        "verify_sessions": vs, "verify_seconds": round(t_verify, 1),
        "disk_mib": round(built["bytes"] / 2**20, 1), "memo_entries": len(tables.iv_memo),
        "peak_after_load_gib": peak_load, "peak_worker_gib": _gib(resource.RUSAGE_CHILDREN),
    }  # fmt: skip
    if a.compare:
        del obs
        t = time.perf_counter()
        fresh = fe.observe_all(mk, TableCache(rate=float("nan"), memo_observations=True),
                               mk.n_days - 1, workers=a.workers)  # type: ignore[arg-type]  # fmt: skip
        res["uncached_seconds"] = round(time.perf_counter() - t, 1)
        res["identical_to_uncached"] = identical(c.load(), fresh)
    res["peak_gib"] = _gib(resource.RUSAGE_SELF)
    print(json.dumps(res))


def _vmhwm() -> float:
    from amopt.validation.parallel_observe import worker_peak_gib

    return worker_peak_gib()


def _workers_step(a: argparse.Namespace) -> None:
    """Per-worker peak memory of the cache build's parallel observation, measured where it
    is largest: every worker holds the skeleton of the whole market (the build's spans end
    at the last session), plus its chunk's quotes and pricing tables. ``--workers`` chunks
    of ``--sessions`` sessions each, at the END of the full ``--panel`` market."""
    from amopt.forecasting.engine import TableCache
    from amopt.validation.parallel_observe import observe_parallel

    t = time.perf_counter()
    mk = _load(a.out, a.panel)
    t_load = time.perf_counter() - t
    main_after_load = _gib(resource.RUSAGE_SELF)
    n, k = mk.n_days, a.sessions
    spans = [(n - (i + 1) * k, n - i * k) for i in range(a.workers)][::-1]
    am = sum(1 for e0, e1 in spans for d in range(e0, e1) for c in mk.quotes(d).cids
             if mk.contracts[int(c)].american)  # fmt: skip
    peak: list[float] = []
    tables = TableCache(rate=float("nan"), memo_observations=True)
    t = time.perf_counter()

    def say(line: str) -> None:
        print(line, file=sys.stderr, flush=True)

    observe_parallel(mk, tables, n - 1, workers=a.workers, spans=spans, peak=peak,
                     heartbeat=60.0, progress=say)  # fmt: skip
    t_obs = time.perf_counter() - t
    print(json.dumps({
        "step": "workers", "panel": a.panel, "sessions": n, "quotes": mk.params["rows"],
        "american": mk.params["american_quotes"], "contracts": len(mk.contracts),
        "workers": a.workers, "spans": spans, "american_observed": am,
        "tables_built": tables.built, "load_seconds": round(t_load, 1),
        "observe_seconds": round(t_obs, 1),
        "cpu_ms_per_american": round(1000 * t_obs * a.workers / max(am, 1), 1),
        "main_after_load_gib": main_after_load, "main_peak_gib": _gib(resource.RUSAGE_SELF),
        "worker_peak_gib": round(max(peak), 2) if peak else None,
        "worker_peaks_gib": [round(x, 3) for x in peak],
        "main_vmhwm_gib": round(_vmhwm(), 2),
        "ru_maxrss_children_gib_inherits_parent_on_linux": _gib(resource.RUSAGE_CHILDREN),
    }))  # fmt: skip


if __name__ == "__main__":
    main()
