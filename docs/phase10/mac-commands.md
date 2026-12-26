# Phase 10A: exact commands on your Mac (dataset ready → development-period evaluation)

> **After the H5 fold-audit correction (2026-12-26): follow
> [`h5-fold-audit.md`](h5-fold-audit.md) §4.** It withdraws the INVALID H5 run, migrates
> your complete observation cache, and re-registers and re-evaluates both horizons under
> the prefix `REAL-10A-DEV2`. The sections below remain the reference for each step.

For your existing clone `~/beyond-black-scholes-wrds`, on main after the Phase 10A calendar
and parallel-execution hotfix (`docs/phase10/calendar-hotfix-10a.md`: expiries on closed
days, the calendar preflight, fail-fast parallel observation with heartbeats, memory-safe
workers, and the migration of your 44 cached chunks). It followed the research readiness
change (`docs/phase10/readiness-10a.md`: the shared observation cache, the calibration
uncertainty report, HAR-RV and the SPY dividend sensitivity analysis), which followed the memory hotfix (`docs/phase10/memory-hotfix-10a.md`), the Phase 10A hotfix
(`docs/phase10/hotfix-10a.md`) and the PR #13 review (`docs/phase10/review-pr13.md`).
**Run the commands exactly as written, without `-P`.**
The hotfix renamed the model-selection script to `scripts/real/select_models.py`: the old
`select.py` shadowed Python's `select` module and broke every script in `scripts/real/` on
macOS.

**Status of your data (your report of 2026-12-23):**
- acquisition, deep verification, reconciliation and normalization are complete;
- 80,628,011 rows downloaded, equal to the estimate;
- 79,031,536 raw option quotes; 78,294,164 normalized; 737,372 excluded (99.07% retained);
- 132 monthly partitions (2015-01 to 2025-12). September to December 2025 are empty: the
  data covers **January 2015 to August 2025**.

**Your panel is built** (your report of 2026-12-24): 6,768,856 rows, 2,264 sessions, 39
SPY dividends kept and 3 excluded, no late-published rows. **Do not rebuild it.** Your
smoke test (your report of 2026-12-25) is done too, and 44 of the cache's 114 chunks were
built before the 2018-12-05 failure. Skip §2–§4 and continue at **§5a**. None of the memory
hotfix, the readiness change or the calendar hotfix alters the panel's contents. The
calendar hotfix decides how the panel's existing expiry dates settle; it does not rewrite
them.

No further download or normalization is needed, and none of the steps below repeats one.

## 0. One code version for the whole sequence

Every command runs **from the clone's top folder**: relative paths below are relative to
it. A registration binds the exact code, lock and inputs, so run every step on the same
checkout:

```bash
cd ~/beyond-black-scholes-wrds
git status --short             # must print nothing: data/ and artifacts/ are git-ignored
git fetch origin
git switch main
git pull --ff-only origin main
uv sync --locked --all-groups   # the same command as CI and the README
export UV_SYSTEM_CERTS=1       # if your network needs it, as for the acquisition
```

If `git status --short` lists files, stop and send me the list (file names only). An old
`scripts/real/select.py` must not remain: `git pull` removes it, and
`ls scripts/real/select.py` should then say "No such file or directory". If it still
exists, run `rm scripts/real/select.py`.

If you pull new code after registering, the binding no longer matches and `evaluate`
refuses. Re-run §5b (a new cache for the new code) and §6 with a NEW experiment prefix (e.g. `--prefix REAL-10A-DEV2`). The
registry keeps the old one.

**The sealed holdout** is every month from 2024-01 that actually contains quotes: **2024-01
to 2025-08 (20 months)**. That comes from the verified acquisition and normalization
manifests, not from file names, so the four empty 2025 partitions are not holdout. No step
below opens a holdout file. The development evaluation uses 2015-01-02 to 2023-12-29.

## 1. Already done (for the record; do not repeat)

```bash
uv run --no-sync python scripts/wrds/optionmetrics_pull.py verify --mode full --deep
uv run --no-sync python scripts/wrds/optionmetrics_pull.py reconcile --mode full
uv run --no-sync python scripts/wrds/optionmetrics_pull.py process --mode full
```

## 2. Coverage, estimate and data quality (seconds, then about 10–20 minutes)

```bash
uv run --no-sync python scripts/real/readiness.py coverage
uv run --no-sync python scripts/real/readiness.py estimate-check
uv run --no-sync python scripts/real/readiness.py quality
```

- **`coverage`** reads only `data/wrds/full/manifest.json` and
  `data/wrds/normalized/manifest.json`. For every month it checks that the normalized month
  was made from the verified download part (same sha256 and row count), and that every
  partition file has a manifest entry. It should end with two lines:
  - `coverage: 2015-01 to 2025-08 (128 months with quotes; empty: 2025-09, 2025-10, 2025-11, 2025-12)`;
  - `sessions: ... XNYS sessions, ... downloaded dates; 21 early-close sessions have no
    quotes by the approved rule; short months: none ...`.

  The 21 expected early-close sessions are 17 in 2015–2023 and 4 in the sealed months
  (calendar and manifest counts only). If that number differs, it alone is not a reason to
  stop: the `quality` reconciliation below is the check. The manifests count DOWNLOADED dates, so they can show a month short but
  cannot prove that every session has quotes; `quality` checks that on the development
  months. **If `coverage` stops, or reports other months or a short month, stop here and send
  me `data/wrds/reports/shareable/coverage/<stamp>.json`** (counts only).
- **`estimate-check`** compares the estimate with your records (specification
  `24f6186f…e7d3`, 80,628,011 rows).
- **`quality`** reads the 108 development months one trading day at a time and never opens
  a holdout month. It splits the sessions without quotes into early-close sessions (every
  quote excluded by the approved rule, since the vendor's quote time is undocumented) and
  unexplained ones, and reconciles them with the coverage manifests. Your 17 sessions
  without quotes should be the 17 early closes of 2015–2023. Expect
  `sessions without quotes: 17 = 17 early-close (excluded by the approved rule) + 0 unexplained; coverage manifests: 17 early-close`.
  **If any session is unexplained, it stops: send me the shareable quality report.** Its
  outputs:
  - private: `data/wrds/reports/local/quality/<stamp>.json`;
  - shareable (counts only): `data/wrds/reports/shareable/quality/<stamp>.json`.

## 3. Research panel construction (resumable; bounded memory)

```bash
uv run --no-sync python scripts/real/research.py prepare --zero-unit percent
```

- **Inputs:** spots, dividends, the zero curve (`percent`, as you confirmed) and the SPX
  index yield, through the validated adapters, for 2015–2023 only.
- **Processing:** the 108 development months, one trading day at a time, applying:
  - the universe;
  - the contract exclusions (adjusted, non-standard multiplier, exercise mismatch,
    unknown settlement);
  - the publication-time rule.
- **Dividends:** a declaration date outside the calendar range, such as IvyDB's undocumented
  1900-01-01 placeholder, or more than 366 days before the ex-date counts as NO
  declaration date. The dividend is excluded and counted, and never given another date
  (the registered rule, protocol v5). The printed input report shows
  `dividends_excluded`, `dividends_excluded_by_underlying` and `dividends_flagged`. **Please
  send me those three lines** (counts only). If SPY has more than a few exclusions, we
  discuss a sensitivity run before any evaluation (risk R-8-18).
- **Output:** one part per month with a checkpoint, under
  `data/wrds/research/real/panel.parquet.parts/`, then `data/wrds/research/real/panel.parquet`
  and `inputs-report.json`.
- **If interrupted,** run the same command again. It reuses every completed month whose
  input, settings and incoming state are unchanged. Your earlier attempt crashed while
  reading the supporting inputs, before any panel month was written, so nothing needs
  cleaning up.

## 4. Computational smoke test (no forecast performance)

First the dividend counts (seconds; it also writes a private list of the excluded
dividends, which you should not send):

```bash
uv run --no-sync python scripts/real/research.py fingerprints --zero-unit percent
```

Its first line is a count-only dividend summary:
`dividends kept: {...}; excluded for their declaration date: 3, of which N have a kept
dividend on the same ex-date (no dividend lost) and M do not (details, private: ...)`.
**Send me that line** (it has counts only). The private details file,
`data/wrds/research/real/dividend-issues.local.txt`, lists the ex-dates and amounts. Read
it yourself if you like (`cat` it), but do not send it.

Then the smoke test:

```bash
uv run --no-sync python scripts/real/research.py smoke --zero-unit percent --sessions 260
```

- It loads **only the first 260 sessions**: an exact prefix of the market, about 0.3 GiB
  and a few seconds.
- It observes them in parallel, with **CPU cores − 2 workers** (at most 6; `--workers N`
  overrides; the default also keeps within 60% of your memory). Each worker uses up to
  about 1 GiB.
- It then fits all 24 implemented methods once. **No target is scored.**
- Every line is time-stamped. Observation reports about once a minute with the time left.

**Expect it to take a while.** Each American (SPY) quote needs its own pricing table,
about 0.09 s of CPU; on the synthetic benchmark of your panel's size that is about 8
CPU-hours for 260 sessions, so about 1.3 hours with 6 workers. Your Mac may well be faster
per core. At the end it prints:
- `observed 260 sessions in ... s: ... ms of CPU per American quote`;
- `projection for one evaluation run (... American quotes): about ... h with N worker(s)`,
  which is the observation time of each `evaluate` run on your real panel;
- the fit seconds and peak memory.

**Please send me its whole output.** It contains no prices or dates. Activity Monitor
should show the Python processes together well under 8 GB, and swap should not grow. If
it grows, stop the run (Ctrl-C) and send me the last lines.

## 5. Shared observation cache (once; resumable)

Observation is the slow part of an evaluation run (your smoke projection: about 4.5 hours
with 6 workers). It is the same for H1 and H5 and for any resumption, so it is computed
**once** and stored. Build it first (it needs no registration, so you can review the
drafts of §6 while it runs).

### 5a. Resuming your interrupted build (the 44 chunks of 523c56a)

Your build at 523c56a stopped at the contracts listed to expire on 2018-12-05, the
unscheduled closure for President George H. W. Bush's national day of mourning. The
hotfix settles them by the exchanges' published rule. Your 44 chunks
(`e0926a751770a2c62c787c46`) were built by 523c56a's code, so their key differs from the
new code's. They can be reused only through the explicit, checked migration.

1. Look first (computes nothing; about a minute for the calendar preflight):

   ```bash
   uv run --no-sync python scripts/real/research.py observe --zero-unit percent --status
   ```

   It prints the `calendar preflight:` line, every resolved or unresolved expiry
   convention, then JSON. Check that `other_directories` lists `e0926a751770a2c62c787c46`
   with `"chunks": 44` and `"migratable_code": true`. **Send me the preflight lines** (counts
   and expiry dates only).

2. Migrate and continue, in one command:

   ```bash
   caffeinate -i uv run --no-sync python scripts/real/research.py observe --zero-unit percent \
       --migrate-from e0926a751770a2c62c787c46
   ```

   Before carrying any chunk over, the migration checks that:
   - the old cache is intact: its key, manifest, sha256 values, sizes and sessions;
   - its key equals the new one in everything but the code;
   - in every cached session, no quote was excluded and every quote's expiry is a session;
   - the cached quotes, masks and spots equal the market's;
   - one session per chunk, re-observed with the new code, is bitwise identical (44
     sessions, a few minutes).

   The chunks are then copied byte for byte into the new cache. The old directory is left
   untouched, and `migration.json` records every check. The build then continues with the
   remaining 70 chunks, under the cache's normal checks.

   **If the build is interrupted after the migration** (Ctrl-C, sleep, power), run the
   same command again. It reports `migration from e0926a751770a2c62c787c46 already done`
   and resumes the build; every finished chunk is reused.

   - **If `migratable_code` is false**, or the migration stops with `STOP: observation
     cache: ... not one this code can migrate from` (your 523c56a checkout differed from
     the published code, for example an extra `.py` file under `scripts/`), nothing is
     reused. Run the plain command of 5b instead; it rebuilds all 114 chunks.
   - Once the new cache is complete, you may delete `data/wrds/research/real/observations/
     e0926a751770a2c62c787c46`.

### 5b. Building or resuming the cache

```bash
caffeinate -i uv run --no-sync python scripts/real/research.py observe --zero-unit percent
```

- **Calendar preflight first.** Every (root, expiry, settlement) of the panel is
  classified before any observation, and the line `calendar preflight: ... status ...` is
  printed:
  - `pass`: every expiry resolved;
  - `excluding`: some quotes have an expiry on a closed day with no documented rule. They
    are excluded, never shifted, and listed as `unresolved, excluded:`;
  - `stop`: an assumption of the rules is violated; the run stops before observing.

  The full report is private (`data/wrds/reports/local/calendar_preflight.json`), and the
  counts are shareable (`data/wrds/reports/shareable/calendar_preflight.json`).
- **Workers are memory-safe by default.** The line `parallel observation: N worker(s):
  ...` shows the arithmetic: main process + N × (0.10 GiB + 2 KiB per contract) within 50%
  of physical memory, at most 6, leaving 2 cores free. `--workers N` overrides it; the
  results do not depend on it.
- **A heartbeat every minute**, even when no chunk has finished:
  `heartbeat: observed ... sessions (... chunks) in ... s; ... running on ... workers; ...;
  worker peak memory ... GiB` (`--heartbeat SECONDS` changes the interval).
- **A failing worker stops the run at once.** It prints `STOP: observing sessions a..b
  (dates) failed in a worker: <error>`, the last lines of the worker's traceback, and how
  many chunks are kept. Queued chunks are cancelled and the workers terminated; nothing
  runs on silently. **Send me that STOP message**, then rerun the same command once the
  cause is fixed: every finished chunk is reused.
- Each finished chunk is written atomically (temporary file, fsync, rename), with its
  sha256 in a manifest. Progress lines give the chunks done and the time left.
- At the end it prints `observation cache complete: 2,264 sessions, ... MiB at
  data/wrds/research/real/observations/<key>; built or resumed in ... s (... chunks computed,
  ... reused, ... repaired); loads in ... s; sessions [..., ...] verified identical in ... s;
  peak memory ... GiB`. **Send me that line** (no prices or dates).
- **If interrupted** (Ctrl-C, sleep, power), run the same command again. Every completed
  chunk is reused; at most the chunks in progress (one per worker) are recomputed.
- **State without computing anything:**

  ```bash
  uv run --no-sync python scripts/real/research.py observe --zero-unit percent --status
  ```

- **If it stops with `STOP: observation cache: ...`,** a chunk failed its checks (a
  damaged or replaced file). Recompute only the failing chunks, then send me the STOP line:

  ```bash
  caffeinate -i uv run --no-sync python scripts/real/research.py observe --zero-unit percent --repair
  ```

The cache is **private**: it lives under `data/` (git-ignored) and is derived from your
licensed data, so never send or commit it. It is bound to the exact code, lock, dataset
vintage, panel, supporting inputs and protocol. After a `git pull` that changes the code,
the old cache is simply not used (a new key, a new directory): you may delete the old
directory, and `--status` shows the current one. Expect a few hundred MiB on disk (see
`docs/phase10/readiness-10a.md` §2).

## 6. Experiment registration (your review and explicit authorization)

```bash
uv run --no-sync python scripts/real/research.py fingerprints --zero-unit percent
uv run --no-sync python scripts/real/research.py draft --zero-unit percent --prefix REAL-10A-DEV
```

`draft` prints
`registering the SPY dividend sensitivity analysis: N lost ex-date(s) in the period, window L
sessions before each, plus the horizon`. With your 3 SPY dividends lost to invalid
declaration dates, N should be 3. It is a secondary, retrospective analysis registered
BEFORE any evaluation, the same in both files (`[sensitivity.spy_dividends]`); see
`docs/phase10/readiness-10a.md` §5. HAR-RV is not in the drafts: there is no intraday
realized-variance series, so it is unavailable, and a registration that names it is
refused.

`draft` writes `configs/real/drafts/REAL-10A-DEV-H1.toml` and `REAL-10A-DEV-H5.toml`.
These files are **private and git-ignored**. Each is validated before it is written, and
contains:
- 32 primary hypotheses: 8 candidates × 2 benchmarks × 2 styles;
- Holm over the family, and the economic threshold;
- two leakage-audit origins;
- the binding: code, lock, dataset vintage, panel, inputs and protocol fingerprints;
- the holdout statement, with the coverage from the manifests and its fingerprint;
- the SPY dividend sensitivity section (its lost ex-dates are in these private files only).

Review both files. Then register them, and authorize **the files you reviewed**. Each
authorization records the registration's sha256, so a later amendment needs a new one:

```bash
uv run --no-sync python scripts/real/research.py register --registration configs/real/drafts/REAL-10A-DEV-H1.toml
uv run --no-sync python scripts/real/research.py register --registration configs/real/drafts/REAL-10A-DEV-H5.toml
uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV-H1 \
    --registration configs/real/drafts/REAL-10A-DEV-H1.toml \
    --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV-H1 on 2015-2023"
uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV-H5 \
    --registration configs/real/drafts/REAL-10A-DEV-H5.toml \
    --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV-H5 on 2015-2023"
```

The registry is `artifacts/real/registry.jsonl` (private, git-ignored, hash-chained).

## 7. Development-period evaluation (2015–2023; resumable)

Run the two horizons one after the other, not at the same time. Each run loads the full
market (about 1 GiB) and the observation cache of §5. It checks every chunk, and
recomputes two cached sessions from scratch to confirm they are identical. Any missing
chunk is built first, so a run never uses an incomplete cache. Then it forecasts fold by
fold, with progress lines.
Expected peak memory: see `docs/phase10/memory-hotfix-10a.md` §3, well within 16 GB.

```bash
uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV-H1.toml
uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV-H5.toml
```

Before reading any target, each run checks:
- its registration and its consistency;
- your authorization of this exact registration;
- the leakage origins;
- the binding.

It then runs:
- the walk-forward: an expanding 756-session window, 63-session test blocks and an embargo
  of h, with every fold refitted;
- the leakage checks, which re-observe their altered markets from scratch and never
  read the cache;
- the ML audit of every fold;
- the DM tests with Holm over the 32-member family;
- the SPY dividend sensitivity analysis: the same tests without the SPY rows in the
  registered windows, Holm-adjusted as its own family, reported separately and never
  used for selection.

VALID also requires every method's recorded counters (forecast time, lookahead).

Each fold is checkpointed. **If interrupted**, find the run's directory and resume it:

```bash
ls data/wrds/reports/local/REAL-10A-DEV-H1/
uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV-H1.toml \
    --resume data/wrds/reports/local/REAL-10A-DEV-H1/<stamp>
```

`<stamp>` is the directory name `ls` printed, for example `20261226T140512123456Z`. A
relative path is taken from the current folder (the clone), and an absolute path also
works. Completed folds are reused only under the identical binding, and the resumption is
logged. A resumed run takes its observations from the cache, not from a new observation.
Leave the Mac plugged in, with sleep disabled (`caffeinate -i` before the command keeps it
awake, for example `caffeinate -i uv run --no-sync python scripts/real/research.py evaluate ...`).
`--no-obs-cache` observes directly instead of using the cache (the original path; about
4.5 hours more per run).
- results (private): `data/wrds/reports/local/REAL-10A-DEV-H<h>/<stamp>/results.json`.
  It includes `observations` (cache key, chunks computed or reused, load and verification
  times) and `sensitivity`;
- summary (shareable): `data/wrds/reports/shareable/REAL-10A-DEV-H<h>/<stamp>.json`
  (status, and the aggregate tests only if VALID; the sensitivity's counts and tests
  without any date).

## 8. Model-selection report

```bash
uv run --no-sync python scripts/real/select_models.py \
    --h1 data/wrds/reports/local/REAL-10A-DEV-H1/<stamp-of-the-h1-run> \
    --h5 data/wrds/reports/local/REAL-10A-DEV-H5/<stamp-of-the-h5-run>
```

Before selecting anything, it checks that each run:
- is the registry's recorded, VALID result of its current, authorized registration;
- was evaluated at the horizon it is given for;
- carries its selection evidence.

It also checks that the two runs share code, lock, dataset vintage, inputs and protocol
settings. Otherwise it stops and lists every problem.

It then applies `docs/phase10/acceptance-protocol.md` separately to European and American
contracts:
- genuine forecasts only (fallbacks are reported, never counted);
- economic improvements and rankings on matched targets with date-level weighting;
- a missing measurement fails its criterion.

A negative finding is a valid outcome: the platform then uses the better benchmark. The
sensitivity analysis plays no part in selection: it tells us whether the primary
conclusions for SPY depend on the sessions around the three lost dividends.

## What to send me

Only files under `data/wrds/reports/shareable/` (coverage, quality, run summaries,
selection, calendar preflight), the printed smoke summary, the `calendar preflight` lines,
any `STOP` message, the `migration:` lines and the `observation cache complete` line. Never the
drafts, the registry, the observation cache or anything under `data/wrds/reports/local/`. **The holdout (Phase 10B) stays sealed**: opening it needs your
separate explicit approval after model selection, and it is evaluated once.
