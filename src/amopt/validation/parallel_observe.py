"""Exact parallel observation of a real market (Phase 10A memory hotfix).

Observing a session (``engine.observe``) inverts every quote's implied volatility and fits
the day's surfaces. It depends only on information up to that session: ``History(mk, d)``
reads the quotes of session d, spots, curves and dividends declared by d. On the real
panel this is the dominant cost: about 0.1 s of CPU per American quote, for its pricing
table. Sessions are therefore independent, and observing them in separate processes gives
the SAME ``DayObs`` as observing them one by one: the same code on the same inputs.

Each worker receives the market truncated at the last session it observes, with every
quote block emptied (a "skeleton": contracts, spots, curves, declared dividends), then one
chunk of sessions' quote blocks at a time. A worker never sees a later session than the
one it observes. Workers start with ``spawn``, the macOS default, and never fork a process
that holds numerical libraries. They return their implied-volatility memo entries, so the
parent's memo serves the leakage checks' re-observations.
"""

from __future__ import annotations

import multiprocessing
import time
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import replace
from typing import Any

import numpy as np

from amopt.forecasting.engine import DayObs, History, QuoteBlock, TableCache, observe

__all__ = ["observe_parallel"]

_MK: Any = None


def _empty() -> QuoteBlock:
    z = np.zeros(0)
    return QuoteBlock(np.zeros(0, np.int64), z, z, np.zeros(0, bool), np.zeros(0, bool))


_RATE = float("nan")


def _init(skeleton: Any, rate: float) -> None:
    global _MK, _RATE
    _MK, _RATE = skeleton, rate


def _observe_chunk(a: int, blocks: list[QuoteBlock]) -> tuple[dict[int, DayObs], dict[bytes, Any],
                                                              int, Counter[str]]:  # fmt: skip
    b = a + len(blocks) - 1
    qs = [_empty()] * a + blocks
    mk = replace(_MK.truncated(b), _quotes=qs)
    tables = TableCache(rate=_RATE, max_tables=64, memo_observations=True)  # the parent's rate
    out = {d: observe(History(mk, d), d, tables) for d in range(a, b + 1)}
    return out, tables.iv_memo, tables.built, tables.failures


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
) -> dict[int, DayObs]:
    """``observe_all(mk, tables, last)`` in ``workers`` processes, for a ``RealMarket``.
    Results, the memo and the table counters are merged into the parent's ``tables``.
    ``chunk``: sessions per task (``default_chunk``). ``spans``: observe only these
    [first, end) session ranges (the missing chunks of a cache). ``on_chunk`` receives each
    finished chunk; with ``keep`` False nothing is accumulated here (bounded memory) and
    the parent's ``tables`` are left unchanged."""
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
    done_days = 0
    total = sum(e - a for a, e in spans)
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(workers, mp_context=ctx, initializer=_init,
                             initargs=(skeleton, tables.rate)) as ex:  # fmt: skip
        pending = {ex.submit(_observe_chunk, a, [mk.quotes(d) for d in range(a, e)]): (a, e)
                   for a, e in spans}  # fmt: skip
        next_report = 0.0
        while pending:
            fin, _ = wait(pending, return_when=FIRST_COMPLETED)
            for f in fin:
                a, e = pending.pop(f)
                part, memo, built, fails = f.result()
                if on_chunk is not None:
                    on_chunk(a, e, part, memo, built, fails)
                if keep:
                    obs.update(part)
                    tables.iv_memo.update(memo)
                    tables.built += built
                    tables.failures.update(fails)
                done_days += e - a
            el = time.perf_counter() - t0
            if progress is not None and (el >= next_report or not pending):
                rate = done_days / el if el > 0 else 0.0
                eta = (total - done_days) / rate if rate > 0 else float("nan")
                progress(f"observed {done_days:,}/{total:,} sessions in {el:.0f} s "
                         f"({workers} workers); about {eta / 60:.0f} min left")  # fmt: skip
                next_report = el + 60.0
    return {d: obs[d] for d in sorted(obs)}
