"""Forward collection of daily near-close option-chain snapshots (Phase 4).

``python -m amopt.data.collect run ...`` takes one snapshot per underlying per session and
``python -m amopt.data.collect health ...`` summarises the collection log. Designed to be
called often (e.g. every 15 minutes from cron between 12:30 and 16:00 ET): the runner itself
decides whether a snapshot is due, using the exchange calendar (holidays, early closes, DST),
so the scheduler needs no market knowledge.

One run, per underlying:

1. licence check before any network call: a dataset not registered as ``available`` for
   research is never fetched;
2. skip if the session already has a successful snapshot (idempotent; snapshot ids are
   deterministic, and the store deduplicates anyway);
3. fetch with retries: :class:`~amopt.data.adapters.protocol.TransientError` is retried with
   capped exponential backoff and seeded jitter; ``PermanentError`` stops at once;
4. normalize, then missing-data checks against the previous successful snapshot (empty chain,
   missing underlying, expiries that disappeared before their date, a row-count drop, missing
   open interest);
5. quality screen; every normalized quote is stored (raw decisions stay auditable) with its
   reasons in the ``rejections`` table;
6. append one JSON line to the collection log: status ``ok`` / ``degraded`` / ``failed`` /
   ``skipped``, counts, reasons, attempts and errors.

Credentials are read from environment variables named by the adapter and never logged.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time as _time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from amopt.data.adapters.protocol import (
    ChainSource,
    NormalizedSnapshot,
    PermanentError,
    TransientError,
)
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry
from amopt.data.licensing import LicenceError, Purpose, load_registry, require_use
from amopt.data.quality import Check, QualityConfig, screen
from amopt.data.store import ParquetStore

__all__ = [
    "CollectionRunner",
    "RetryPolicy",
    "RunRecord",
    "UrllibTransport",
    "health_report",
    "main",
    "read_log",
]


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 4
    base_delay: float = 2.0
    max_delay: float = 60.0
    jitter: float = 0.25  # +- fraction of each delay

    def delay(self, attempt: int, rng: random.Random) -> float:
        d = min(self.max_delay, self.base_delay * 2.0 ** (attempt - 1))
        return max(0.0, d * (1.0 + self.jitter * (2.0 * rng.random() - 1.0)))


@dataclass
class RunRecord:
    run_id: str
    source: str
    dataset_id: str
    underlying: str
    trade_date: str | None
    snapshot_id: str | None
    status: str  # ok | degraded | failed | skipped
    started_utc: str
    finished_utc: str
    attempts: int = 0
    errors: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    n_quotes: int = 0
    n_accepted: int = 0
    n_rejected: int = 0
    reasons: dict[str, int] = field(default_factory=dict)
    n_written: int = 0
    n_duplicates: int = 0
    n_conflicts: int = 0
    n_issues: int = 0
    issues_sample: list[str] = field(default_factory=list)
    quote_age_median_s: float | None = None
    quote_age_max_s: float | None = None
    note: str = ""


def read_log(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


class CollectionRunner:
    def __init__(
        self,
        source: ChainSource,
        store: ParquetStore,
        registry: ContractRegistry,
        calendar: TradingCalendar,
        log_path: Path,
        *,
        registry_path: Path | None = None,
        quality: QualityConfig | None = None,
        retry: RetryPolicy | None = None,
        clock: Callable[[], datetime] | None = None,
        sleep: Callable[[float], None] | None = None,
        seed: int = 0,
        extra_checks: Sequence[Check] = (),
        window: timedelta = timedelta(minutes=25),
        drop_threshold: float = 0.3,
        label: str = "1545",
    ) -> None:
        self.source = source
        self.store = store
        self.registry = registry
        self.calendar = calendar
        self.log_path = log_path
        self.registry_path = registry_path
        self.quality = quality or QualityConfig()
        self.retry = retry or RetryPolicy()
        self.clock = clock or (lambda: datetime.now(UTC))
        self.sleep = sleep or _time.sleep
        self.rng = random.Random(seed)
        self.extra_checks = tuple(extra_checks)
        self.window = window
        self.drop_threshold = drop_threshold
        self.label = label

    # ------------------------------------------------------------------ helpers
    def _log(self, rec: RunRecord) -> RunRecord:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(rec), sort_keys=True) + "\n")
        return rec

    def _done(self, underlying: str, d: date) -> bool:
        return any(
            r["dataset_id"] == self.source.dataset_id
            and r["underlying"] == underlying
            and r["trade_date"] == d.isoformat()
            and r["status"] in ("ok", "degraded")
            for r in read_log(self.log_path)
        )

    def _previous(self, underlying: str, d: date) -> dict[str, Any] | None:
        prior = [
            r
            for r in read_log(self.log_path)
            if r["dataset_id"] == self.source.dataset_id
            and r["underlying"] == underlying
            and r["status"] in ("ok", "degraded")
            and r["trade_date"] < d.isoformat()
        ]
        return max(prior, key=lambda r: r["trade_date"]) if prior else None

    def _fetch(self, underlying: str, now: datetime, d: date, rec: RunRecord) -> Any:
        last: Exception | None = None
        for attempt in range(1, self.retry.max_attempts + 1):
            rec.attempts = attempt
            try:
                return self.source.fetch(underlying, now, d)
            except TransientError as e:
                last = e
                rec.errors.append(f"attempt {attempt}: transient: {e}")
                if attempt < self.retry.max_attempts:
                    self.sleep(self.retry.delay(attempt, self.rng))
            except PermanentError as e:
                rec.errors.append(f"attempt {attempt}: permanent: {e}")
                return None
        rec.errors.append(f"gave up after {self.retry.max_attempts} attempts ({last})")
        return None

    def _missing(self, snap: NormalizedSnapshot, underlying: str, d: date) -> list[str]:
        out: list[str] = []
        if snap.underlying is None:
            out.append("underlying quote missing")
        if snap.quotes and sum(q.open_interest is None for q in snap.quotes) > len(snap.quotes) / 2:
            out.append("open interest missing for more than half the contracts")
        prev = self._previous(underlying, d)
        if prev is None or prev["snapshot_id"] is None:
            return out
        prior = self.store.read_rows(
            "option_quotes",
            dataset_id=self.source.dataset_id,
            where={"underlying": underlying, "trade_date": prev["trade_date"]},
            columns=["expiry", "snapshot_id"],
        )
        prior_exp = {r["expiry"] for r in prior if r["snapshot_id"] == prev["snapshot_id"]}
        now_exp = {q.expiry for q in snap.quotes}
        gone = sorted(e for e in prior_exp - now_exp if e >= d)
        if gone:
            out.append(f"expiries missing vs previous snapshot: {[e.isoformat() for e in gone]}")
        n_prev = prev.get("n_quotes", 0)
        if n_prev and len(snap.quotes) < (1.0 - self.drop_threshold) * n_prev:
            out.append(f"row count fell from {n_prev} to {len(snap.quotes)}")
        return out

    # ------------------------------------------------------------------ run
    def due(self, now: datetime) -> date | None:
        d = now.astimezone(UTC).date()
        for cand in (d, d - timedelta(days=1)):
            if self.calendar.is_session(cand):
                t = self.calendar.snapshot_utc(cand)
                if t <= now <= t + self.window:
                    return cand
        return None

    def run(
        self,
        underlyings: Sequence[str],
        *,
        now: datetime | None = None,
        trade_date: date | None = None,
        force: bool = False,
    ) -> list[RunRecord]:
        now = now or self.clock()
        out = []
        for u in underlyings:
            out.append(self._run_one(u, now, trade_date, force))
        return out

    def _run_one(self, u: str, now: datetime, trade_date: date | None, force: bool) -> RunRecord:
        start = self.clock()
        rec = RunRecord(
            uuid.uuid4().hex,
            self.source.name,
            self.source.dataset_id,
            u,
            None,
            None,
            "skipped",
            start.isoformat(),
            start.isoformat(),
        )
        d = trade_date or self.due(now)
        if d is None:
            rec.note = "no snapshot due at this time (not a session, or outside the window)"
            return self._finish(rec)
        rec.trade_date = d.isoformat()
        if not self.calendar.is_session(d):
            rec.note = f"{d} is not a trading session"
            return self._finish(rec)
        try:
            require_use(self.store.registry, self.source.dataset_id, Purpose.RESEARCH)
        except LicenceError as e:
            rec.status = "failed"
            rec.errors.append(f"licence: {e}")
            return self._finish(rec)
        if not force and self._done(u, d):
            rec.note = "already collected for this session"
            return self._finish(rec)
        raw = self._fetch(u, now, d, rec)
        if raw is None:
            rec.status = "failed"
            return self._finish(rec)
        snap = self.source.normalize(raw, self.registry)
        rec.snapshot_id = snap.snapshot_id
        rec.n_quotes = len(snap.quotes)
        rec.n_issues = len(snap.issues)
        rec.issues_sample = snap.issues[:10]
        if not snap.quotes:
            rec.status = "failed"
            rec.missing.append("empty chain")
            return self._finish(rec)
        rec.missing = self._missing(snap, u, d)
        res = screen(
            snap.quotes,
            [snap.underlying] if snap.underlying else [],
            self.quality,
            self.extra_checks,
        )
        rec.n_accepted, rec.n_rejected = len(res.accepted), len(res.rejected)
        rec.reasons = res.reasons()
        ages = [(q.retrieved_ts - q.quote_ts).total_seconds() for q in snap.quotes]
        rec.quote_age_median_s = statistics.median(ages)
        rec.quote_age_max_s = max(ages)
        for table, rows in (
            ("option_quotes", snap.quotes),
            ("underlying_quotes", [snap.underlying] if snap.underlying else []),
            ("rejections", res.rows),
        ):
            for w in self.store.write(table, rows):
                if table == "option_quotes":
                    rec.n_written += w.written
                rec.n_duplicates += w.duplicates
                rec.n_conflicts += len(w.conflicts)
        if self.registry_path is not None:
            self.registry.save(self.registry_path)
        degraded = rec.missing or rec.n_conflicts or snap.issues
        rec.status = "degraded" if degraded else "ok"
        return self._finish(rec)

    def _finish(self, rec: RunRecord) -> RunRecord:
        rec.finished_utc = self.clock().isoformat()
        return self._log(rec)


def health_report(
    log: Sequence[Mapping[str, Any]],
    calendar: TradingCalendar,
    dataset_id: str,
    underlyings: Sequence[str],
    start: date,
    end: date,
) -> dict[str, Any]:
    """Per underlying: sessions expected and collected, missed sessions, consecutive failures
    at the end of the window, last success; overall GREEN / AMBER / RED."""
    sessions = calendar.sessions(start, end)
    per: dict[str, Any] = {}
    worst = "GREEN"
    rank = {"GREEN": 0, "AMBER": 1, "RED": 2}
    for u in underlyings:
        rows = [
            r
            for r in log
            if r["dataset_id"] == dataset_id
            and r["underlying"] == u
            and r["trade_date"] is not None
        ]
        best: dict[str, str] = {}
        for r in rows:
            order = {"ok": 3, "degraded": 2, "failed": 1, "skipped": 0}
            if order[r["status"]] > order.get(best.get(r["trade_date"], "skipped"), -1):
                best[r["trade_date"]] = r["status"]
        status_by_day = [best.get(s.isoformat(), "missing") for s in sessions]
        missed = [
            s.isoformat()
            for s, st in zip(sessions, status_by_day, strict=True)
            if st in ("missing", "failed", "skipped")
        ]
        tail = 0
        for st in reversed(status_by_day):
            if st in ("ok", "degraded"):
                break
            tail += 1
        ok_days = [
            s.isoformat()
            for s, st in zip(sessions, status_by_day, strict=True)
            if st in ("ok", "degraded")
        ]
        degraded = sum(st == "degraded" for st in status_by_day)
        st = "GREEN"
        if missed or degraded:
            st = "AMBER"
        if tail >= 2 or (sessions and status_by_day[-1] in ("missing", "failed")):
            st = "RED"
        worst = max(worst, st, key=rank.__getitem__)
        per[u] = {
            "sessions_expected": len(sessions),
            "collected": len(ok_days),
            "degraded": degraded,
            "missed_sessions": missed,
            "consecutive_failures_at_end": tail,
            "last_success": ok_days[-1] if ok_days else None,
            "status": st,
        }
    return {
        "dataset_id": dataset_id,
        "window": [start.isoformat(), end.isoformat()],
        "status": worst,
        "underlyings": per,
    }


class UrllibTransport:
    """Minimal HTTPS transport on the standard library (no new dependency)."""

    def get(
        self, url: str, params: Mapping[str, str], headers: Mapping[str, str], timeout: float
    ) -> tuple[int, str]:
        if params:
            url = f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(dict(params))}"
        req = urllib.request.Request(url, headers=dict(headers), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return int(resp.status), resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return int(e.code), e.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TransientError(f"network: {e}") from e


def _source(name: str, calendar: TradingCalendar) -> ChainSource:
    if name == "massive":
        from amopt.data.adapters.massive import MassiveChainSource

        return MassiveChainSource(UrllibTransport(), calendar)
    if name == "tradier":
        from amopt.data.adapters.tradier import TradierChainSource

        return TradierChainSource(UrllibTransport(), calendar)
    raise SystemExit(f"unknown source {name!r}")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m amopt.data.collect")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="take the due near-close snapshot(s)")
    r.add_argument("--source", required=True, choices=["massive", "tradier"])
    r.add_argument("--underlying", action="append", required=True)
    r.add_argument("--store", type=Path, required=True)
    r.add_argument("--log", type=Path, required=True)
    r.add_argument("--registry-file", type=Path, required=True)
    r.add_argument("--licences", type=Path, default=Path("data/licences.toml"))
    r.add_argument("--date", type=date.fromisoformat)
    r.add_argument("--force", action="store_true")
    h = sub.add_parser("health", help="summarise the collection log")
    h.add_argument("--log", type=Path, required=True)
    h.add_argument("--dataset", required=True)
    h.add_argument("--underlying", action="append", required=True)
    h.add_argument("--start", type=date.fromisoformat, required=True)
    h.add_argument("--end", type=date.fromisoformat, required=True)
    a = ap.parse_args(argv)
    cal = TradingCalendar()
    if a.cmd == "health":
        rep = health_report(read_log(a.log), cal, a.dataset, a.underlying, a.start, a.end)
        print(json.dumps(rep, indent=2, sort_keys=True))
        return 0 if rep["status"] != "RED" else 2
    registry = (
        ContractRegistry.load(a.registry_file) if a.registry_file.exists() else ContractRegistry()
    )
    store = ParquetStore(a.store, load_registry(a.licences))
    runner = CollectionRunner(
        _source(a.source, cal), store, registry, cal, a.log, registry_path=a.registry_file
    )
    recs = runner.run(a.underlying, trade_date=a.date, force=a.force)
    for rec in recs:
        print(
            json.dumps(
                {
                    k: getattr(rec, k)
                    for k in (
                        "underlying",
                        "trade_date",
                        "status",
                        "n_quotes",
                        "n_rejected",
                        "errors",
                        "missing",
                        "note",
                    )
                }
            )
        )
    return 0 if all(x.status in ("ok", "degraded", "skipped") for x in recs) else 1


if __name__ == "__main__":
    sys.exit(main())
