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
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from amopt.forecasting.engine import DayObs, History, TableCache, observe

__all__ = [
    "CHUNK",
    "FORMAT",
    "MIGRATE_FROM",
    "CacheError",
    "CacheKey",
    "MigrationSource",
    "ObservationCache",
    "code_sha256_except",
    "identical",
    "migrate",
]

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
        heartbeat: float = 60.0,
        _fail_after: int | None = None,
        _task: Any = None,
    ) -> dict[str, Any]:
        """Observe and store every missing chunk; resumable. Returns what was done.
        ``repair``: recompute chunks whose bytes do not match the manifest (otherwise those
        are an error). ``heartbeat``: seconds between liveness lines. A failing chunk stops
        the build at once (``ObservationWorkerError`` in parallel, the exception itself
        serially); every chunk finished before it is kept. ``_fail_after``, ``_task``: tests
        only (simulate an interruption; inject a failing chunk function)."""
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
            return self._build(market, workers, progress, repair, _fail_after, heartbeat, _task)
        finally:
            lock.unlink(missing_ok=True)

    def _build(self, market: Any, workers: int, progress: Callable[[str], None] | None,
               repair: bool, fail_after: int | None, heartbeat: float = 60.0,
               task: Any = None) -> dict[str, Any]:  # fmt: skip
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
        peak: list[float] = []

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
                                 keep=False, heartbeat=heartbeat, peak=peak,
                                 _task=task)  # fmt: skip
            else:
                next_report = heartbeat
                for a, e in todo:
                    tc = TableCache(rate=float("nan"), max_tables=64, memo_observations=True)
                    part = {}
                    for d in range(a, e):  # a heartbeat at least once a session
                        part[d] = observe(History(market, d), d, tc)
                        el = time.perf_counter() - t0
                        if progress is not None and el >= next_report:
                            progress(f"heartbeat: chunk {done + 1}/{len(todo)}, session "
                                     f"{d - a + 1}/{e - a}; {el:.0f} s")  # fmt: skip
                            next_report = el + heartbeat
                    sink(a, e, part, tc.iv_memo, tc.built, tc.failures)
                    el = time.perf_counter() - t0
                    if progress is not None and (a, e) == todo[-1]:
                        progress(f"observation cache: {done}/{len(todo)} chunks in {el:.0f} s")
        else:
            m["complete"] = True
            self._write_manifest(m)
        st = self.status()
        return {"reused_chunks": reused, "computed_chunks": len(todo), "repaired_chunks": len(bad),
                "seconds": round(time.perf_counter() - t0, 1), "bytes": st["bytes"],
                "complete": st["complete"],
                "worker_peak_gib": round(max(peak), 2) if peak else None}  # fmt: skip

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


# ------------------------------------------------------------------ migration
@dataclass(frozen=True)
class MigrationSource:
    """A code whose cached chunks may be migrated to the current code, and why.

    ``calendar_rules_changed``: the calendar rules differ between that code and this one, so
    every cached session must be one the new rules leave untouched (no excluded quote, only
    session expiries). ``changed`` and ``unchanged_sha256``: the files (relative to the
    repository) changed or added since that code, and the digest of EVERY OTHER file the code
    fingerprint covers (:func:`code_sha256_except`), as computed on that code: the migration
    recomputes it and refuses if any other file differs."""

    rationale: str
    calendar_rules_changed: bool = True
    changed: tuple[str, ...] = ()
    unchanged_sha256: str | None = None


#: Code fingerprints (``runtime_spec.code_sha256``) whose cached chunks may be migrated to
#: the current code, and why their observations are unchanged where the checks below pass.
MIGRATE_FROM: dict[str, MigrationSource] = {
    # df6b8e15...: main at 523c56a (Phase 10A readiness), whose build stopped at 2018-12-05
    "df6b8e156b15c5696bd85aacfb5d2c856f6747eb1e2f3220e250bed51cc8d61e": MigrationSource(
        "523c56a -> calendar hotfix: only quotes whose expiry is not a session change (they "
        "raised before; now a documented rule or exclusion), the parallel executor's failure "
        "handling and heartbeat, and a forecast's knowledge date. A chunk 523c56a completed "
        "observed no such quote, since it would have raised."
    ),
    # 2331dff2...: main at 8596ba7 (calendar hotfix, PR #17): the H1 and H5 cache
    "2331dff2c55540ae0e2183036924bef79262af8175b3c0059f6a6ec71eeda219": MigrationSource(
        "8596ba7 -> H5 fold-audit correction: only the ML fold audit (which origins' targets "
        "it checks), the governed-run bookkeeping (withdrawal, re-registration check, fold "
        "audit preview) and this migration entry change. Phase 10B adds only new files (the "
        "holdout workflow, its CLI and the 10A aggregate report), an opt-in holdout fold "
        "path in forecast_eval (unused by development), and locked, crash-safe registry and "
        "lock-file writes in governance (the record format is unchanged). Observation code, "
        "the calendar "
        "rules and the market construction are byte-identical (checked by digest).",
        calendar_rules_changed=False,
        changed=(
            "scripts/real/holdout.py",  # added (Phase 10B)
            "scripts/real/report_10a.py",  # added (Phase 10B)
            "scripts/real/rerun.py",
            "src/amopt/validation/forecast_eval.py",
            "src/amopt/validation/governance.py",  # Phase 10B F5: locking, atomic writes
            "src/amopt/validation/holdout_10b.py",  # added (Phase 10B)
            "src/amopt/validation/ml_audit.py",
            "src/amopt/validation/obs_cache.py",
            "src/amopt/validation/real_research.py",
        ),
        # recomputed on the 8596ba7 tree with the list above (docs/phase10b/holdout-protocol.md
        # gives the command); 906c1310... before governance.py joined the list
        unchanged_sha256="4b6329bad87785430468176f26249928b94d2fd56e37765cf37ab6691443ac66",
    ),
}


def code_sha256_except(root: Path, skip: Sequence[str]) -> str:
    """``runtime_spec.code_sha256`` without the files ``skip`` (paths relative to ``root``):
    the same files, order and framing otherwise."""
    h = hashlib.sha256()
    skipped = set(skip)
    for p in sorted([*(root / "src").rglob("*.py"), *(root / "scripts").rglob("*.py")]):
        rel = p.relative_to(root)
        if "__pycache__" in p.parts or rel.as_posix() in skipped:
            continue
        h.update(str(rel).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def migrate(
    root: Path,
    old_dir: str,
    new: ObservationCache,
    market: Any,
    *,
    workers: int = 1,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Carry the completed chunks of the cache ``root/old_dir`` (built by a code in
    :data:`MIGRATE_FROM`) into ``new``, the current key's cache, after proving each is what
    the current code computes:

    1. the old cache is intact: its key.json hashes to its directory name, its manifest is
       its own, and every chunk's bytes match their sha256 and size, with the right sessions;
    2. the old key equals the new one in every field except ``code`` (format, chunk size,
       lock, vintage, panel, inputs, protocol, sessions);
    3. per cached session: the cached contract numbers, bids, asks, masks and spots equal the
       current market's for that session; and, when the calendar rules changed since that
       code, no quote was excluded by the new rules and every quote's expiry is a session;
       when they did not, every code file except the declared ones is byte-identical to
       that code's (:class:`MigrationSource`);
    4. one session per chunk (the one with most American quotes) is observed afresh with the
       current code and must be bitwise identical.

    The chunks are copied byte for byte into ``new`` (new manifest, the old one untouched),
    with ``migration.json`` recording every check. The new cache is then used with all its
    normal checks; missing chunks are built as usual. Raises :class:`CacheError`."""
    src = root / old_dir
    kf = src / "key.json"
    if not kf.exists():
        raise CacheError(f"{src} has no key.json: not a cache directory")
    old_fields = json.loads(kf.read_text())
    old = ObservationCache(root, CacheKey(old_fields))
    if old.dir != src:
        raise CacheError(f"{src}: key.json hashes to {old.key.digest[:24]}, not to its name")
    code = str(old_fields.get("code"))
    if code not in MIGRATE_FROM:
        raise CacheError(f"{src} was built by code {code[:12]}..., not one this code can "
                         "migrate from; build afresh")  # fmt: skip
    source = MIGRATE_FROM[code]
    if source.unchanged_sha256 is not None:
        from amopt.validation.runtime_spec import ROOT

        got = code_sha256_except(ROOT, source.changed)
        if got != source.unchanged_sha256:
            raise CacheError(f"this code differs from {code[:12]}... in more than the files "
                             f"the migration was written for ({', '.join(source.changed)}): "
                             "not migratable; build afresh")  # fmt: skip
    diff = sorted(k for k in {*old_fields, *new.key.fields}
                  if k != "code" and old_fields.get(k) != new.key.fields.get(k))  # fmt: skip
    if diff:
        raise CacheError(f"{src}: the old key differs in {diff} (not only the code): its "
                         "observations belong to other inputs; build afresh")  # fmt: skip
    if new.dir.exists() and any(new.dir.glob("chunk-*.pkl")):
        raise CacheError(f"{new.dir} already holds chunks: migrate only into an empty cache")
    m = old.manifest()
    names = {old._name(a, e): (a, e) for a, e in old.spans}
    excl = {int(k): v for k, v in
            market.params.get("expiry_exclusions", {}).get("by_session", {}).items()}  # fmt: skip
    exp_dates = market._expiry_dates
    cal = market._cal
    checked: dict[str, dict[str, Any]] = {}
    sample: list[int] = []
    for name in sorted(m["chunks"]):
        meta = m["chunks"][name]
        if name not in names:
            raise CacheError(f"{src}: unexpected chunk {name}")
        if not old._chunk_ok(name, meta):
            raise CacheError(f"{src}/{name} does not match its manifest (sha256 or size)")
        a, e = names[name]
        part = pickle.loads((src / name).read_bytes())
        obs = part["obs"]
        if part["first"] != a or part["end"] != e or sorted(obs) != list(range(a, e)):
            raise CacheError(f"{src}/{name} holds other sessions than {a}..{e - 1}")
        best, best_n = a, -1
        for d in range(a, e):
            o, q = obs[d], market.quotes(d)
            if o.day != d:
                raise CacheError(f"{src}/{name}: session {d} is stored as {o.day}")
            if source.calendar_rules_changed and excl.get(d):
                raise CacheError(f"{name}: session {d} lost {excl[d]} quote(s) to the calendar "
                                 "rules; its observation is not migratable")  # fmt: skip
            bad = [int(c) for c in q.cids if not cal.is_session(exp_dates[int(c)])]
            if source.calendar_rules_changed and bad:
                raise CacheError(f"{name}: session {d} quotes {len(bad)} contract(s) whose "
                                 "expiry is not a session; not migratable")  # fmt: skip
            spots_ok = all(identical(o.spot[u], float(market.spot(u)[d])) for u in o.spot)
            same = (identical(o.cids, q.cids) and identical(o.bid, q.bid)
                    and identical(o.ask, q.ask) and identical(o.origin_mask, q.origin_ok)
                    and identical(o.calib_mask, q.calib_ok) and spots_ok)  # fmt: skip
            if not same:
                raise CacheError(f"{name}: session {d}'s cached quotes or spots differ from "
                                 "the current market's; not migratable")  # fmt: skip
            n_am = sum(1 for c in q.cids if market.contracts[int(c)].american)
            if n_am > best_n:
                best, best_n = d, n_am
        sample.append(best)
        checked[name] = {"sha256": meta["sha256"], "bytes": meta["bytes"], "first": a,
                         "last": e - 1, "recomputed_session": best,
                         "american_quotes_recomputed": best_n}  # fmt: skip
    if not checked:
        raise CacheError(f"{src} holds no chunk to migrate")
    if progress is not None:
        progress(f"migration: {len(checked)} chunks intact and structurally identical; "
                 f"re-observing {len(sample)} sessions (one per chunk) with this code")  # fmt: skip
    t0 = time.perf_counter()
    if workers > 1:
        from amopt.validation.parallel_observe import observe_parallel

        fresh = observe_parallel(market, TableCache(rate=float("nan")), market.n_days - 1,
                                 workers=workers, progress=progress,
                                 spans=[(d, d + 1) for d in sample])  # fmt: skip
    else:
        tc = TableCache(rate=float("nan"))
        fresh = {d: observe(History(market, d), d, tc) for d in sample}
    t_rec = time.perf_counter() - t0
    for name, info in checked.items():
        d = info["recomputed_session"]
        old_obs = pickle.loads((src / name).read_bytes())["obs"][d]
        if not identical(old_obs, fresh[d]):
            raise CacheError(f"{name}: session {d} re-observed with the current code differs "
                             "from the cached one; not migratable (build afresh)")  # fmt: skip
    # copy, byte for byte; a fresh manifest under the new key; the old cache untouched
    new.dir.mkdir(parents=True, exist_ok=True)
    nk = new.dir / "key.json"
    if nk.exists():
        new._check_key()
    else:
        _atomic_write(nk, json.dumps(new.key.fields, indent=1, sort_keys=True).encode())
    nm = new.manifest()
    for name, info in checked.items():
        blob = (src / name).read_bytes()
        if hashlib.sha256(blob).hexdigest() != info["sha256"]:
            raise CacheError(f"{src}/{name} changed during the migration")
        _atomic_write(new.dir / name, blob)
        nm["chunks"][name] = {"sha256": info["sha256"], "bytes": info["bytes"],
                              "first": info["first"], "last": info["last"]}  # fmt: skip
    nm["complete"] = len(nm["chunks"]) == len(new.spans)
    record = {
        "from": {"dir": old_dir, "key": old.key.digest, "code": code},
        "to": {"dir": new.dir.name, "key": new.key.digest, "code": new.key.fields["code"]},
        "rationale": source.rationale,
        "checks": ["old cache intact (key, manifest, sha256, sizes, sessions)",
                   "keys equal except code",
                   *(["no calendar exclusion and only session expiries in every cached session"]
                     if source.calendar_rules_changed else
                     [f"every code file except {list(source.changed)} identical to {code[:12]} "
                      f"(digest {str(source.unchanged_sha256)[:16]}); calendar rules unchanged"]),
                   "cached quotes, masks and spots equal the current market's",
                   "one session per chunk re-observed and bitwise identical"],
        "chunks": checked,
        "recompute_seconds": round(t_rec, 1),
        "migrated_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }  # fmt: skip
    _atomic_write(new.dir / "migration.json", json.dumps(record, indent=1).encode())
    new._write_manifest(nm)
    if progress is not None:
        progress(f"migration: {len(checked)} chunks carried into {new.dir.name} "
                 f"({len(new.spans) - len(nm['chunks'])} still to build); recomputation "
                 f"{t_rec:.0f} s")  # fmt: skip
    return {
        "migrated_chunks": len(checked),
        "recomputed_sessions": sample,
        "recompute_seconds": round(t_rec, 1),
        "remaining": len(new.spans) - len(nm["chunks"]),
    }
