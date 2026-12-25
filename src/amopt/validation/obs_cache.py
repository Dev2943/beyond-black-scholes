"""Exact, resumable observation cache shared by the H1 and H5 runs (Phase 10A readiness).

Observing the development sessions (``engine.observe``: every quote's implied volatility
and the day's surfaces) does not depend on the forecast horizon, the seeds or the
methods. It depends on the code, the locked dependencies, the dataset vintage, the panel,
the supporting inputs and the protocol: exactly the binding's ``code``, ``lock``,
``vintage`` and ``inputs``. Observations computed once can therefore serve the H1 run, the
H5 run and any resumption, and they are the SAME observations.

**Key.** ``CacheKey`` digests those binding fields, the session range and ``FORMAT``. A
different key is a different directory; a directory whose ``key.json`` does not match its
key is refused (stale). Any code change changes the code fingerprint, and so the key.

**Layout** (``data/wrds/research/real/observations/<digest>/``, private: under the
git-ignored ``data/``):
- ``key.json``: the key fields;
- ``chunk-AAAAA-BBBBB.pkl``: the observations of sessions AAAAA..BBBBB (``CHUNK`` sessions
  a chunk, fixed, so that a resumption with another worker count reuses every chunk), and
  that chunk's American implied-volatility memo entries (``TableCache.iv_memo``);
- ``manifest.json``: each completed chunk's sha256 and size, and ``complete``.

**Integrity.** Every file is written to a temporary name, flushed, fsynced and renamed, so
an interrupted write leaves either the old state or the new one, never a partial file
under a final name. The manifest is rewritten (the same way) after each chunk. ``load``
refuses a manifest with gaps, a chunk whose bytes do not match its sha256, or a chunk whose
sessions are not the expected ones. ``build(repair=True)`` recomputes every chunk that fails
those checks. A lock file holding the builder's process id prevents two concurrent builds;
a lock whose process is gone is taken over.

**Equivalence.** ``verify`` recomputes chosen sessions from scratch, with a fresh table
cache WITHOUT the memo (the original code path), and requires the cached observations to be
identical (``identical``: every array bit for bit, NaN included, and every surface).
Governed runs verify two sessions on every load and record it.

**Leakage checks are not bypassed.** The checks re-observe their altered markets from
scratch: they never read the cache. The memo serves an American implied volatility only
when every input of its inversion is identical, which is how a leak would show itself.

Pickle files are read only from this private directory, after their sha256 has matched the
manifest.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import pickle
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from amopt.forecasting.engine import DayObs, History, TableCache, observe

__all__ = ["CHUNK", "FORMAT", "CacheError", "CacheKey", "ObservationCache", "identical"]

FORMAT = 1
CHUNK = 20


class CacheError(RuntimeError):
    """The cache cannot be used as it is (stale, incomplete, corrupt or locked)."""


def identical(a: Any, b: Any) -> bool:
    """Bitwise equality of observations: arrays (dtype and every bit, NaN equal to NaN),
    dataclasses field by field, mappings, sequences and floats."""
    if isinstance(a, np.ndarray):
        return (
            isinstance(b, np.ndarray)
            and a.dtype == b.dtype
            and a.shape == b.shape
            and (a.tobytes() == b.tobytes() or bool(np.array_equal(a, b, equal_nan=True)))
        )
    if dataclasses.is_dataclass(a) and not isinstance(a, type):
        return type(a) is type(b) and all(
            identical(getattr(a, f.name), getattr(b, f.name)) for f in dataclasses.fields(a)
        )
    if isinstance(a, Mapping):
        return (
            isinstance(b, Mapping)
            and a.keys() == b.keys()
            and all(identical(a[k], b[k]) for k in a)
        )
    if isinstance(a, list | tuple):
        return (
            isinstance(b, list | tuple)
            and len(a) == len(b)
            and all(identical(x, y) for x, y in zip(a, b, strict=True))
        )
    if isinstance(a, float) and math.isnan(a):
        return isinstance(b, float) and math.isnan(b)
    return bool(a == b)


@dataclass(frozen=True)
class CacheKey:
    fields: dict[str, Any]

    @classmethod
    def from_binding(cls, binding: Mapping[str, Any], market: Any) -> CacheKey:
        """The observation-relevant part of a run's binding, and the market's sessions."""
        missing = [k for k in ("code", "lock", "vintage", "inputs") if not binding.get(k)]
        if missing:
            raise CacheError(f"the binding lacks {missing}: no cache key without them")
        n = int(market.holdout_start)
        return cls({
            "format": FORMAT,
            "chunk": CHUNK,
            "code": binding["code"],
            "lock": binding["lock"],
            "vintage": binding["vintage"],
            "inputs": dict(sorted(dict(binding["inputs"]).items())),
            "sessions": n,
            "first": market.days[0].isoformat(),
            "last": market.days[n - 1].isoformat(),
        })  # fmt: skip

    @property
    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.fields, sort_keys=True).encode()).hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    try:  # make the rename durable too
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class ObservationCache:
    """The cache of one key under ``root``."""

    def __init__(self, root: Path, key: CacheKey) -> None:
        self.key = key
        self.dir = root / key.digest[:24]
        self.n = int(key.fields["sessions"])
        self.spans = [(a, min(a + CHUNK, self.n)) for a in range(0, self.n, CHUNK)]

    # --------------------------------------------------------------- bookkeeping
    @staticmethod
    def _name(a: int, e: int) -> str:
        return f"chunk-{a:05d}-{e - 1:05d}.pkl"

    def _check_key(self) -> None:
        kf = self.dir / "key.json"
        if not kf.exists():
            raise CacheError(f"{self.dir} has no key.json: not a cache directory")
        if json.loads(kf.read_text()) != json.loads(json.dumps(self.key.fields)):
            raise CacheError(f"{self.dir}: key.json does not match this run's key (stale cache)")

    def manifest(self) -> dict[str, Any]:
        mf = self.dir / "manifest.json"
        if not mf.exists():
            return {"key": self.key.digest, "chunks": {}, "complete": False}
        m: dict[str, Any] = json.loads(mf.read_text())
        if m.get("key") != self.key.digest:
            raise CacheError(f"{mf} belongs to another key (stale cache)")
        return m

    def _write_manifest(self, m: Mapping[str, Any]) -> None:
        _atomic_write(self.dir / "manifest.json", json.dumps(m, indent=1, sort_keys=True).encode())

    def status(self) -> dict[str, Any]:
        if not self.dir.exists():
            return {"exists": False, "complete": False, "chunks": 0, "of": len(self.spans),
                    "bytes": 0}  # fmt: skip
        self._check_key()
        m = self.manifest()
        return {"exists": True, "complete": bool(m.get("complete")), "chunks": len(m["chunks"]),
                "of": len(self.spans), "bytes": sum(c["bytes"] for c in m["chunks"].values()),
                "dir": str(self.dir)}  # fmt: skip

    def _chunk_ok(self, name: str, meta: Mapping[str, Any]) -> bool:
        f = self.dir / name
        if not f.exists() or f.stat().st_size != meta["bytes"]:
            return False
        return bool(hashlib.sha256(f.read_bytes()).hexdigest() == meta["sha256"])

    # --------------------------------------------------------------- building
    def build(
        self,
        market: Any,
        *,
        workers: int = 1,
        progress: Callable[[str], None] | None = None,
        repair: bool = False,
        _fail_after: int | None = None,
    ) -> dict[str, Any]:
        """Observe and store every missing chunk; resumable. Returns what was done.
        ``repair``: recompute chunks whose bytes do not match the manifest (otherwise those
        are an error). ``_fail_after``: tests only, simulate an interruption."""
        self.dir.mkdir(parents=True, exist_ok=True)
        kf = self.dir / "key.json"
        if kf.exists():
            self._check_key()
        else:
            _atomic_write(kf, json.dumps(self.key.fields, indent=1, sort_keys=True).encode())
        lock = self.dir / "build.lock"
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                pid = int(lock.read_text().strip() or 0)
            except (OSError, ValueError):
                pid = 0
            if pid and _alive(pid) and pid != os.getpid():
                raise CacheError(f"another build (process {pid}) holds {lock}") from None
            lock.unlink(missing_ok=True)  # a crashed build's lock: taken over
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        try:
            return self._build(market, workers, progress, repair, _fail_after)
        finally:
            lock.unlink(missing_ok=True)

    def _build(self, market: Any, workers: int, progress: Callable[[str], None] | None,
               repair: bool, fail_after: int | None) -> dict[str, Any]:  # fmt: skip
        for tmp in self.dir.glob(".*.tmp"):  # leftovers of an interrupted write
            tmp.unlink(missing_ok=True)
        m = self.manifest()
        bad = [n for n, meta in m["chunks"].items() if not self._chunk_ok(n, meta)]
        if bad and not repair:
            raise CacheError(f"{len(bad)} cached chunk(s) do not match the manifest (e.g. "
                             f"{bad[0]}): rerun with repair to recompute them")  # fmt: skip
        for n in bad:
            del m["chunks"][n]
        have = set(m["chunks"])
        todo = [(a, e) for a, e in self.spans if self._name(a, e) not in have]
        reused = len(self.spans) - len(todo)
        t0 = time.perf_counter()
        if progress is not None:
            progress(f"observation cache {self.dir.name}: {reused}/{len(self.spans)} chunks "
                     f"present, {len(todo)} to compute, {len(bad)} repaired")  # fmt: skip
        done = 0

        def sink(a: int, e: int, part: dict[int, DayObs], memo: dict[bytes, Any], built: int,
                 fails: Counter[str]) -> None:  # fmt: skip
            nonlocal done
            if sorted(part) != list(range(a, e)):
                raise CacheError(f"chunk {a}..{e - 1} returned sessions {sorted(part)[:3]}...")
            blob = pickle.dumps({"first": a, "end": e, "obs": part, "memo": memo,
                                 "built": built, "failures": dict(fails)}, protocol=5)  # fmt: skip
            name = self._name(a, e)
            _atomic_write(self.dir / name, blob)
            m["chunks"][name] = {"sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob),
                                 "first": a, "last": e - 1}  # fmt: skip
            m["complete"] = len(m["chunks"]) == len(self.spans)
            self._write_manifest(m)
            done += 1
            if fail_after is not None and done >= fail_after:
                raise KeyboardInterrupt("simulated interruption")

        if todo:
            if workers > 1:
                from amopt.validation.parallel_observe import observe_parallel

                observe_parallel(market, TableCache(rate=float("nan")), self.n - 1,
                                 workers=workers, progress=progress, spans=todo, on_chunk=sink,
                                 keep=False)  # fmt: skip
            else:
                next_report = 60.0
                for a, e in todo:
                    tc = TableCache(rate=float("nan"), max_tables=64, memo_observations=True)
                    part = {d: observe(History(market, d), d, tc) for d in range(a, e)}
                    sink(a, e, part, tc.iv_memo, tc.built, tc.failures)
                    el = time.perf_counter() - t0
                    if progress is not None and (el >= next_report or (a, e) == todo[-1]):
                        left = el / done * (len(todo) - done)
                        progress(f"observation cache: {done}/{len(todo)} chunks in {el:.0f} s; "
                                 f"about {left / 60:.0f} min left")  # fmt: skip
                        next_report = el + 60.0
        else:
            m["complete"] = True
            self._write_manifest(m)
        st = self.status()
        return {"reused_chunks": reused, "computed_chunks": len(todo), "repaired_chunks": len(bad),
                "seconds": round(time.perf_counter() - t0, 1), "bytes": st["bytes"],
                "complete": st["complete"]}  # fmt: skip

    # --------------------------------------------------------------- loading
    def load(self, tables: TableCache | None = None,
             progress: Callable[[str], None] | None = None) -> dict[int, DayObs]:  # fmt: skip
        """Every cached observation, checked: key, complete coverage, each chunk's sha256 and
        sessions. The chunks' memo entries go into ``tables.iv_memo``."""
        t0 = time.perf_counter()
        self._check_key()
        m = self.manifest()
        if not m.get("complete"):
            have = f"{len(m['chunks'])}/{len(self.spans)}"
            raise CacheError(f"{self.dir}: incomplete ({have} chunks)")
        names = [self._name(a, e) for a, e in self.spans]
        if sorted(m["chunks"]) != sorted(names):
            raise CacheError(f"{self.dir}: the manifest's chunks do not cover sessions "
                             f"0..{self.n - 1}")  # fmt: skip
        obs: dict[int, DayObs] = {}
        for (a, e), name in zip(self.spans, names, strict=True):
            meta = m["chunks"][name]
            try:
                blob = (self.dir / name).read_bytes()
            except OSError as err:
                raise CacheError(f"{name} is missing or unreadable ({err.strerror}); rerun "
                                 "the observe step with --repair") from err  # fmt: skip
            if len(blob) != meta["bytes"] or hashlib.sha256(blob).hexdigest() != meta["sha256"]:
                raise CacheError(f"{name} does not match the manifest (corrupt or replaced)")
            c = pickle.loads(blob)  # private file, sha256 checked above
            if (c["first"], c["end"]) != (a, e) or sorted(c["obs"]) != list(range(a, e)):
                raise CacheError(f"{name} holds other sessions than {a}..{e - 1}")
            if any(c["obs"][d].day != d for d in range(a, e)):
                raise CacheError(f"{name}: an observation's session does not match its position")
            obs.update(c["obs"])
            if tables is not None:
                tables.iv_memo.update(c["memo"])
        if progress is not None:
            progress(f"observation cache: loaded {len(obs):,} sessions "
                     f"({sum(c['bytes'] for c in m['chunks'].values()) / 2**20:.0f} MiB) in "
                     f"{time.perf_counter() - t0:.0f} s")  # fmt: skip
        return {d: obs[d] for d in range(self.n)}

    def verify(self, market: Any, obs: Mapping[int, DayObs], sessions: Sequence[int],
               rate: float = float("nan")) -> list[int]:  # fmt: skip
        """Recompute ``sessions`` from scratch (a fresh table cache, no memo: the original
        code path) and require identical observations. Returns the sessions checked."""
        for d in sessions:
            fresh = observe(History(market, d), d, TableCache(rate=rate))
            if not identical(fresh, obs[d]):
                raise CacheError(f"session {d}: the cached observation differs from a fresh one")
        return list(sessions)

    def verification_sessions(self, market: Any, k: int = 2) -> list[int]:
        """``k`` sessions spread over the period, each the nearest with American quotes
        (the costliest, memoized part), else with any quotes."""
        out: list[int] = []
        for j in range(1, k + 1):
            target = round(j * self.n / (k + 1))
            order = sorted(range(self.n), key=lambda d: (abs(d - target), d))
            cs = market.contracts
            pick = next((d for d in order if d not in out and any(
                cs[int(c)].american for c in market.quotes(d).cids)), None)  # fmt: skip
            if pick is None:
                pick = next((d for d in order if d not in out and market.quotes(d).cids.size), None)
            if pick is not None:
                out.append(pick)
        return out
