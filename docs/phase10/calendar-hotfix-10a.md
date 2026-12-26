# Phase 10A — calendar and parallel-execution hotfix

The owner's full observation cache build on 523c56a stopped making progress. It completed
44 of 114 chunks (880 of 2,264 sessions, 132,079,528 bytes, key
`e0926a751770a2c62c787c46`) and then printed nothing for several hours. The root traceback:

```
engine.py:383 -> years()
real_data.py:607 -> year_fraction()
real_data.py:149 -> _expiry_ts()
real_data.py:140 -> calendar.close_utc()
ValueError: 2018-12-05 is not a session
```

When the build was interrupted, the traceback showed `ProcessPoolExecutor` waiting in
`shutdown(wait=True)`.

This change:
- corrects the defect and the executor's behaviour around it;
- adds a calendar preflight;
- sizes workers from measured memory;
- carries the 44 chunks over through an explicit, tested migration.

The panel is not rebuilt, since the defect is in how its dates are read, not in the
dates themselves. No WRDS data was read, no real forecast examined, the holdout stays
sealed, and the forecasting methodology is unchanged. Every number below comes from
synthetic panels.

| # | Required | Outcome |
|---|---|---|
| 1 | Non-session expiries | 2018-12-05 settled by the exchanges' published rule, point in time; every other non-session expiry is unresolved, excluded and reported, never shifted (§1) |
| 2 | Calendar preflight | every (root, expiry, settlement) classified before observation; aggregate report of exclusions and unresolved conventions; stops on a violated assumption (§2) |
| 3 | Fail fast | first worker error: finished chunks kept, queued ones cancelled, workers terminated, actionable STOP within seconds (§3) |
| 4 | Heartbeat | a line every 60 s (configurable), including "no chunk finished yet" (§3) |
| 5 | Memory | a worker is 0.46 GiB, not 0.95; six workers total 4.08 GiB on a panel of the owner's size; the default worker count is computed from the loaded market (§4) |
| 6 | The 44 chunks | an explicit `--migrate-from` with five checks, including bitwise re-observation; rehearsed end to end with the real 523c56a code (§5) |
| 7 | Regression tests | `tests/integration/test_calendar_10a.py`, 18 tests (§6) |

## 1. Expiry dates that are not sessions

**Reproduced** on 523c56a (`calendar-hotfix-10a/repro-dec5-on-523c56a.txt`, script
`repro_dec5.py.txt`, run as a Python script). A synthetic panel whose contracts are listed to expire on 2018-12-05
raises the owner's exact frames:

```
real_data.py:607 -> years()
real_data.py:149 -> year_fraction()
real_data.py:140 -> _expiry_ts()
calendar.py:169 -> close_utc()
ValueError: 2018-12-05 is not a session
```

**Root cause.**
- Each quote's time to settlement was computed from the expiry date's session open (AM)
  or close (PM).
- The calendar is right that 2018-12-05 is not a session: it was the unscheduled closure
  for the national day of mourning for President George H. W. Bush.
- Series listed before the closure keep that date as their expiration date, so the
  lookup raised.
- The expiry's day index already maps a closed day to the next session. That is correct
  for its uses (ordering, the universe rule `expiry > t + H`, dividend windows), so it is
  unchanged.

**What the exchanges did** (`amopt.data.expiry`, with sources in `CLOSURES`):
- **Announcement:** NYSE and Cboe announced the closure on Saturday 2018-12-01 (Cboe press
  release, 2018-12-01).
- **Last trading day:** options expiring 2018-12-05 last traded on 2018-12-04. SPY's last
  trading date was 2018-12-04, and SPX and XSP series expiring 2018-12-05 closed at
  4:00 p.m. ET that day. This comes from a broker's client notice of 2018-12-04, reproduced
  on the Andlil forum without its issuer's name.
- **CME:** it moved its equity options expiring 2018-12-05 to expire on 2018-12-04
  (SER-8289; Clearing Advisory 18-474).
- **OCC:** it processed the expiration on 2018-12-05 with unchanged timeframes, and the
  contrary-exercise cut-off moved to 10:00 a.m. ET on 2018-12-05 (FINRA Information Notice
  of 2018-12-04, citing OCC Information Memo #44125).
- **So:** a PM-settled series' settlement value is the close of 2018-12-04.
- **AM-settled series:** no rule for one on that day is recorded here. The one AM product
  whose rule was published, VIX weekly options, moved its settlement one day later (SOQ of
  2018-12-06). So an AM series expiring 2018-12-05 is unresolved.

**Point in time; no lookahead.** The closure was not known before 2018-12-01.
- An observation dated before the announcement (to 2018-11-30) uses what the market then
  expected: the listed day at regular hours (16:00 ET for PM, 09:30 ET for AM).
- From 2018-12-03 on, it uses the 2018-12-04 close.
- A forecast uses the knowledge of its origin: `forecast_eval` now computes a target's
  remaining maturity at t + H with `as_of=t`. A forecast made on 2018-11-30 of 2018-12-03
  therefore keeps the 2018-12-05 close (test r1).
- Sessions are unaffected: their settlement is exactly the calendar's open or close, as
  before, including early closes. The day after Thanksgiving, for example, settles at the
  13:00 ET close.

**Every other non-session expiry is unresolved, never shifted.**
- For days known to be closed when a series is listed, the exchanges move the expiration
  date itself before listing. A weekly that would expire on a closed Tuesday to Friday
  expires on the business day before it, and a Monday weekly on the business day after it
  (Cboe Rules 4.5(d) and 4.13(e), as in SR-CBOE-2026-089 and SR-CBOE-2025-004).
- So the listed expiration date is a session, and a vendor date on a scheduled holiday is
  not an exchange expiration date. Moving it either way would be a guess.
- The same holds for weekends (pre-2015 Saturday expirations are already mapped to the
  preceding session at ingestion), for ad hoc closures with no recorded rule (2012-10-29
  and 2012-10-30, Hurricane Sandy; 2025-01-09, in the holdout), and for dates outside the
  calendar.
- Quotes of such contracts are **excluded** from the market. The contracts keep their
  numbers, so no other contract's number moves. The exclusions are counted per root,
  expiry, settlement and kind, and per session (`market.params["expiry_exclusions"]`).
- Before the hotfix, any such quote raised. So exclusion changes no observation the old
  code could produce.

## 2. Calendar preflight

`amopt.validation.calendar_preflight` reads the panel one row group at a time (six
columns). It runs at the start of `smoke`, `observe` and `evaluate`, before any
observation:
- **Classification:** every (root, expiry, settlement) group is classified.
- **Counts:** for non-session expiries, it counts rows and contracts.
- **The rules' own assumptions:**
  - no quote is dated after its expiry, or after a closure's last trading session;
  - no kept dividend of the underlying goes ex after the last trading session and up to
    the expiry's day index (it would enter that option's dividend schedule);
  - every settlement code is AM or PM.
- **Status:** `pass`, `excluding` (unresolved rows are excluded and listed), or `stop` (an
  assumption is violated; the run ends before observing).
- **Consistency:** after loading, the market must have excluded exactly the rows the
  preflight reported, or the run stops.

The full report, per expiry date with rules and sources, is private
(`data/wrds/reports/local/calendar_preflight.json`). Counts only go to
`data/wrds/reports/shareable/calendar_preflight.json`, checked by `assert_shareable`.

## 3. Parallel execution: fail fast and heartbeat

**Reproduced.** When a worker raised, `f.result()` re-raised in the parent, and the
`with ProcessPoolExecutor` block exited through `shutdown(wait=True)`. With the default
`cancel_futures=False`, that runs every queued chunk to completion first, printing nothing.

That matches the owner's trace and the silent hours: about 70 chunks at about 12 minutes
of worker time each. In this workspace, a first version of the fix showed one more defect.
`shutdown()` forgets the executor's process table, so workers looked up after it were
never terminated, and the interpreter then waited for them at exit. The fix takes the
process list first.

**Now** (`parallel_observe.observe_parallel`):
- **Results:** finished chunks are handed to the cache before any error is raised, so
  every completed checkpoint is kept.
- **On the first failure:** a `STOP:` line names the sessions, their dates and the
  worker's own exception. Queued chunks are cancelled, running workers are terminated (then
  killed if needed), and `ObservationWorkerError` carries the worker's traceback.
- **Ctrl-C or any parent-side error:** the same shutdown, never a wait for the queue.
- **CLI:** `research.py observe` turns the error into
  `STOP: observing sessions a..b (dates) failed in a worker: ...`, with the traceback's
  last lines and the number of chunks kept.
- **Timing (test p1):** with a 600-second chunk still running, the build stops within
  seconds, no worker process remains, and the lock is released.
- **Heartbeat:** `heartbeat: observed n/N sessions (c/C chunks) in s; r running on w
  workers; about m min left | no chunk finished yet; worker peak memory x GiB | not yet
  known` is printed every `--heartbeat` seconds (default 60). The serial path reports at
  least once a session.

## 4. Memory with six workers

The previous worker figure (0.94–0.95 GiB, in the memory hotfix and the readiness report)
was wrong: it was `ru_maxrss` of the children. On Linux that keeps the parent's resident
size from before `exec`, so a spawned worker reports the parent's memory. A worker now
reports its own high-water mark (`VmHWM` where /proc exists; `ru_maxrss`, an upper bound,
elsewhere).

Measured on the full-size synthetic mixed panel: 2,264 sessions, 6,792,000 quotes,
2,716,800 of them American, 278,064 contracts (`calendar-hotfix-10a/benchmarks.jsonl`):

| | Value |
|---|---|
| A worker, holding only the market skeleton (39 MiB pickled): fresh process | 0.07 GiB interpreter, 0.46 GiB after the skeleton; observing a late session adds nothing (no pricing table is kept in memo mode) |
| Six workers at once, one late session each | each worker's `VmHWM` 0.46 GiB; main 0.96 GiB; **all seven processes 4.08 GiB** (sampled every 10 s) |
| Two workers | 88.9 ms of CPU per American quote |

A worker's memory is the skeleton, about 1.5 KiB per contract. So on a 16 GB Mac, six
workers use about a quarter of physical memory at this panel's size. The owner's panel may
have more contracts; that count is not reported here, and it sets each worker's size.

The default is therefore computed from the loaded market (`research.py safe_workers`):
- two cores left free, and at most 6 workers;
- the main process's measured peak + 0.5 GiB, plus N × (0.10 GiB + 2 KiB per contract),
  must fit in 50% of physical memory.

The line `parallel observation: N worker(s): ...` prints the arithmetic, `--workers`
overrides it, and the heartbeat reports the workers' actual peak once a chunk has finished.

For a 16 GB Mac with 10 or more cores, the rule gives (test w1):
- 278,064 contracts: **6**;
- 600,000 contracts: **5**;
- 1,200,000 contracts: **2**.

The remaining 70 chunks (about 1,380 sessions) at the owner's measured 37.6 s of CPU per
session take about 2.4 h with 6 workers, 2.9 h with 5 and 3.6 h with 4.

## 5. The 44 cached chunks: an explicit, tested migration

The cache key binds the code fingerprint, so the hotfix's key differs, and the 44 chunks
are never read under the new key without proof. `research.py observe --migrate-from <dir>`
(`obs_cache.migrate`) accepts only caches built by a code listed in `MIGRATE_FROM`, which
names exactly 523c56a: fingerprint `df6b8e156b15...` over its 173 `.py` files. It then
checks:

1. **Integrity:** the old cache's key.json hashes to its directory name; its manifest is
   its own; every chunk's sha256, size and sessions match.
2. **Key:** the old key equals the new one in every field but `code` (format, chunk size,
   lock, vintage, panel, inputs, protocol, sessions).
3. **Structure, per cached session:** no quote was excluded by the calendar rules, every
   quote's expiry is a session, and the cached contract numbers, bids, asks, masks and
   spots are bitwise equal to the market's.
4. **Values:** one session per chunk, the one with the most American quotes, is observed
   afresh by the new code and must be bitwise identical.
5. **Copy:** the chunks are copied byte for byte into the new key's cache, the old cache is
   left untouched, and `migration.json` records every check. The new cache is then used
   with all its normal checks, so no fingerprint check is bypassed.

**Why the reuse is sound.** Every observation of the hotfix code equals 523c56a's
whenever no quote's expiry is a closed day:
- the settlement time of a session expiry is computed exactly as before;
- exclusions remove only quotes the old code could not observe;
- contract numbering is unchanged;
- the executor changes no value.

A chunk 523c56a completed contains no such quote, because it would have raised. Checks 3
and 4 verify this rather than assume it.

**Rehearsed with the real old code** (`calendar-hotfix-10a/rehearsal.txt`, script
`rehearse.py.txt`, run as a Python script):
1. On a synthetic panel with contracts listed to expire 2018-12-05, 523c56a's own code,
   checked out as a worktree, failed with `ValueError: 2018-12-05 is not a session`,
   leaving 48 of 50 chunks.
2. The hotfix migrated all 48 after the five checks (re-observation 3 s) and built the
   remaining 2.
3. The completed cache was bitwise identical to an uncached observation by the hotfix
   code, across all 996 sessions.

Tests m1–m4 refuse the following, and write nothing in each case:
- an unknown code;
- a key that differs in more than the code;
- a damaged chunk;
- a consistently altered observation with a valid sha256, caught by the re-observation;
- a non-empty target;
- a key.json that does not hash to its directory;
- a chunk over sessions the calendar rules changed.

## 6. Tests

`tests/integration/test_calendar_10a.py` (18 tests):
- **e1, e2:** the classification of every kind of non-session expiry; recorded closures
  are XNYS ad hoc closures with sources; point-in-time settlement times and year
  fractions; sessions and early closes are unchanged.
- **r1:** the 2018-12-05 regression. The contracts are observed, with the expected time
  to settlement before and after the announcement. The day index is unchanged. Forecasts
  use their origin's knowledge.
- **x1, x2:** exclusions without renumbering; the preflight's counts equal the market's;
  `pass`, `excluding` and `stop` (dividend conflict, quote after expiry); the shareable
  report holds counts only.
- **p1–p3:**
  - a worker exception stops the build within seconds, keeps the finished chunk and leaves
    no process;
  - heartbeats come before any chunk has finished, in parallel and serially;
  - an interrupted parallel build stops cleanly and resumes, identical to uncached
    observation.
- **m1–m4:** migration and its refusals; the CLI's `--status` listing of old caches;
  `--migrate-from`; the actionable STOP message on a worker failure.
- **w1:** the memory-safe worker rule.

The readiness test c8 now gives its `observe` step a panel path, since the preflight
reads the panel. It parses `--status`'s new JSON (`current`, `other_directories`), and its
assertions are unchanged. No tolerance was loosened and no expected value changed.

## 7. Gates

Local, on this branch (base 523c56a), Python 3.12 (2 cores, 2026-12-25 22:44–23:37 UTC):
- `ruff check .`: all checks passed;
- `ruff format --check .`: 393 files already formatted;
- `mypy` (strict): no issues in 197 source files;
- `pytest`: 1393 passed (1375 before, plus the 18 calendar-hotfix tests), 34 deselected;
- `pytest -m reference`: 107 passed;
- `pytest -m benchmark`: 27 passed.

Two existing tests were adjusted for the deliberate change, with their assertions kept:
- **readiness c8:** a panel path for the preflight, and the new `--status` JSON;
- **memory m1:** its whole-table reference loader (866eceb's) now applies the same
  documented exclusion, with new assertions that exactly the fixture's two Saturday-expiry
  quotes are excluded while the contract keeps its number and day index.

No tolerance was loosened, no test removed and no benchmark value changed. CI on Python
3.12 and 3.13: the PR's checks, recorded in the PR description.
