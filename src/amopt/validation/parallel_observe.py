"""Exact parallel observation of a real market (Phase 10A memory hotfix).

Observing a session (``engine.observe``) inverts every quote's implied volatility and fits
the day's surfaces. It depends only on information up to that session: ``History(mk, d)``
reads the quotes of session d, spots, curves and dividends declared by d. On the real
panel this is the dominant cost: about 0.1 s of CPU per American quote, for its pricing
table. Sessions are therefore independent, and observing them in separate processes gives
the SAME ``DayObs`` as observing them one by one: the same code on the same inputs.

**Failure and liveness** (Phase 10A calendar hotfix). A worker's exception stops the run
at once: the chunks already finished are handed to ``on_chunk`` first (a cache keeps
them), queued chunks are cancelled, running workers are terminated, and
:class:`ObservationWorkerError` names the failing sessions and the cause. (Before, the
exception surfaced only after ``shutdown(wait=True)`` had run every queued chunk, silently,
for hours.) A heartbeat line is printed every ``heartbeat`` seconds whether or not a chunk
finished: sessions done, chunks running, elapsed time and the workers' peak memory.

Each worker receives the market truncated at the last session it observes, with every
quote block emptied (a "skeleton": contracts, spots, curves, declared dividends), then one
chunk of sessions' quote blocks at a time. A worker never sees a later session than the
one it observes. Workers start with ``spawn``, the macOS default, and never fork a process
that holds numerical libraries. They return their implied-volatility memo entries, so the
parent's memo serves the leakage checks' re-observations.
"""

from __future__ import annotations

import multiprocessing
import resource
import sys
import time
import traceback
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import replace
from typing import Any

import numpy as np

from amopt.forecasting.engine import DayObs, History, QuoteBlock, TableCache, observe

__all__ = ["ObservationWorkerError", "observe_parallel", "worker_peak_gib"]


class ObservationWorkerError(RuntimeError):
    """A worker failed observing a chunk; completed chunks were handed over first."""

    def __init__(self, first: int, end: int, label: str, what: str, tb: str) -> None:
        self.first, self.end, self.label, self.what, self.worker_traceback = (
            first, end, label, what, tb,
        )  # fmt: skip
        super().__init__(
            f"observing sessions {first}..{end - 1} ({label}) failed in a worker: {what}"
        )


def worker_peak_gib() -> float:
    """This process's own peak resident memory: ``VmHWM`` where /proc exists (Linux), else
    ``ru_maxrss`` (macOS, bytes). On Linux ``ru_maxrss`` is NOT used: a spawned worker
    starts as a fork of the parent, and ``ru_maxrss`` keeps the parent's resident size from
    before ``exec``, so it reports the parent's memory, not the worker's. Elsewhere the
    figure is an upper bound."""
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) / 2**20  # KiB
    except OSError:
        pass
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return float(r) / (2**30 if sys.platform == "darwin" else 2**20)


_MK: Any = None


def _empty() -> QuoteBlock:
    z = np.zeros(0)
    return QuoteBlock(np.zeros(0, np.int64), z, z, np.zeros(0, bool), np.zeros(0, bool))


_RATE = float("nan")


def _init(skeleton: Any, rate: float) -> None:
    global _MK, _RATE
    _MK, _RATE = skeleton, rate


ChunkResult = tuple[dict[int, DayObs], dict[bytes, Any], int, Counter[str], float]


def _observe_chunk(a: int, blocks: list[QuoteBlock]) -> ChunkResult:
    b = a + len(blocks) - 1
    qs = [_empty()] * a + blocks
    mk = replace(_MK.truncated(b), _quotes=qs)
    tables = TableCache(rate=_RATE, max_tables=64, memo_observations=True)  # the parent's rate
    out = {d: observe(History(mk, d), d, tables) for d in range(a, b + 1)}
    return out, tables.iv_memo, tables.built, tables.failures, worker_peak_gib()


def _run(task: Callable[[int, list[QuoteBlock]], ChunkResult], a: int,
         blocks: list[QuoteBlock]) -> ChunkResult:  # fmt: skip
    """Run ``task``; an exception comes back with its worker-side traceback as text."""
    try:
        return task(a, blocks)
    except BaseException as e:
        raise _WorkerFailureError(f"{type(e).__name__}: {e}", traceback.format_exc()) from None


class _WorkerFailureError(Exception):
    def __init__(self, what: str, tb: str) -> None:
        super().__init__(what, tb)
        self.what, self.tb = what, tb


def _stop(ex: ProcessPoolExecutor) -> None:
    """Cancel queued chunks and terminate the running workers, without waiting for them.
    The worker list is taken first: ``shutdown`` forgets it."""
    procs = list((getattr(ex, "_processes", None) or {}).values())
    ex.shutdown(wait=False, cancel_futures=True)
    for p in procs:
        if p.is_alive():
            p.terminate()
    for p in procs:
        p.join(timeout=10)
        if p.is_alive():
            p.kill()
            p.join(timeout=5)


#: called with (first session, end session, observations, memo entries, tables built,
#: table failures) as each chunk finishes
ChunkSink = Callable[[int, int, dict[int, DayObs], dict[bytes, Any], int, Counter[str]], None]


def default_chunk(n_sessions: int, workers: int) -> int:
    """At least four tasks per worker, at most 20 sessions each."""
    return max(1, min(20, -(-n_sessions // (4 * max(1, workers)))))


def observe_parallel(
    mk: Any,
    tables: TableCache,
    last: int,
    *,
    workers: int,
    chunk: int | None = None,
    progress: Callable[[str], None] | None = None,
    spans: Sequence[tuple[int, int]] | None = None,
    on_chunk: ChunkSink | None = None,
    keep: bool = True,
    heartbeat: float = 60.0,
    peak: list[float] | None = None,
    _task: Callable[[int, list[QuoteBlock]], ChunkResult] | None = None,
) -> dict[int, DayObs]:
    """``observe_all(mk, tables, last)`` in ``workers`` processes, for a ``RealMarket``.
    Results, the memo and the table counters are merged into the parent's ``tables``.
    ``chunk``: sessions per task (``default_chunk``). ``spans``: observe only these
    [first, end) session ranges (the missing chunks of a cache). ``on_chunk`` receives each
    finished chunk; with ``keep`` False nothing is accumulated here (bounded memory) and
    the parent's ``tables`` are left unchanged. ``heartbeat``: seconds between liveness
    lines (``progress``). ``peak``: if given, receives every chunk's worker peak memory
    (GiB, ``worker_peak_gib``).
    ``_task``: the chunk function (tests inject faults; default ``_observe_chunk``). Raises
    :class:`ObservationWorkerError` at the first failing chunk."""
    if spans is None:
        c = chunk or default_chunk(last + 1, workers)
        spans = [(a, min(a + c, last + 1)) for a in range(0, last + 1, c)]
    spans = list(spans)
    if not spans:
        return {}
    top = max(e for _, e in spans) - 1
    skeleton = replace(mk.truncated(top), _quotes=[_empty()] * (top + 1))
    obs: dict[int, DayObs] = {}
    t0 = time.perf_counter()
    done_days, done_chunks, top_peak = 0, 0, 0.0
    total = sum(e - a for a, e in spans)
    task = _task or _observe_chunk
    days = getattr(mk, "days", None)

    def label(a: int, e: int) -> str:
        if days is None or e - 1 >= len(days):
            return f"day indices {a}..{e - 1}"
        return f"{days[a]}..{days[e - 1]}"

    ctx = multiprocessing.get_context("spawn")
    ex = ProcessPoolExecutor(workers, mp_context=ctx, initializer=_init,
                             initargs=(skeleton, tables.rate))  # fmt: skip
    try:
        pending = {ex.submit(_run, task, a, [mk.quotes(d) for d in range(a, e)]): (a, e)
                   for a, e in spans}  # fmt: skip
        next_report = 0.0
        while pending:
            fin, _ = wait(pending, timeout=max(1.0, heartbeat), return_when=FIRST_COMPLETED)
            failed: tuple[int, int, BaseException] | None = None
            for f in sorted(fin, key=lambda f_: pending[f_]):  # successes kept before raising
                a, e = pending.pop(f)
                err = f.exception()
                if err is not None:
                    failed = failed or (a, e, err)
                    continue
                part, memo, built, fails, pk = f.result()
                top_peak = max(top_peak, pk)
                if peak is not None:
                    peak.append(pk)
                if on_chunk is not None:
                    on_chunk(a, e, part, memo, built, fails)
                if keep:
                    obs.update(part)
                    tables.iv_memo.update(memo)
                    tables.built += built
                    tables.failures.update(fails)
                done_days += e - a
                done_chunks += 1
            if failed is not None:
                a, e, err = failed
                what, tb = f"{type(err).__name__}: {err}", ""
                if isinstance(err, _WorkerFailureError):  # the worker's own exception
                    what, tb = err.what, err.tb
                if progress is not None:
                    progress(f"STOP: a worker failed on sessions {a}..{e - 1} ({label(a, e)}): "
                             f"{what}; "
                             f"{done_chunks} chunk(s) completed and kept; cancelling "
                             f"{len(pending)} other chunk(s)")  # fmt: skip
                raise ObservationWorkerError(a, e, label(a, e), what, tb)
            el = time.perf_counter() - t0
            if progress is not None and (el >= next_report or not pending):
                rate = done_days / el if el > 0 and done_days else 0.0
                eta = f"about {(total - done_days) / rate / 60:.0f} min left" if rate else (
                    "no chunk finished yet")  # fmt: skip
                mem = f"{top_peak:.2f} GiB" if done_chunks else "not yet known"
                running = min(workers, len(pending))
                progress(f"heartbeat: observed {done_days:,}/{total:,} sessions "
                         f"({done_chunks}/{len(spans)} chunks) in {el:.0f} s; {running} "
                         f"running on {workers} workers; {eta}; worker peak memory "
                         f"{mem}")  # fmt: skip
                next_report = el + heartbeat
    except BaseException:
        _stop(ex)  # an error here or Ctrl-C: never wait for the queued chunks
        raise
    else:
        ex.shutdown(wait=True)
    return {d: obs[d] for d in sorted(obs)}
