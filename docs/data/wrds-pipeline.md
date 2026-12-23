# WRDS full-acquisition pipeline (v2): bounded memory, partitions, resume, integrity

Scope: the OptionMetrics IvyDB US full acquisition (2015–2025, SPY / SPX / XSP), run on the
owner's Mac (16 GiB RAM, 273 GiB free). Nothing here ran against WRDS: every measurement below
is against a **local PostgreSQL 16** (the `pgserver` package) with the **installed WRDS client's
own engine**, or against simulated WRDS responses in the tests. No licensed data was used.

## 1. What the installed client actually does (verified, not assumed)

Installed versions checked: `wrds` 3.5.0, SQLAlchemy 2.0.59, psycopg2-binary 2.9.13, pandas
2.2.3. Reading `wrds/sql.py`:

- `Connection.raw_sql(sql, chunksize=500000, return_iter=False, ...)` calls
  `pandas.read_sql_query(..., chunksize=...)`. Unless `return_iter=True`, it **concatenates
  every chunk** into one DataFrame (`pd.concat` in a loop).
- The SQLAlchemy engine is created with `isolation_level="AUTOCOMMIT"` and without
  `stream_results`. psycopg2 therefore uses a **client-side cursor**: libpq receives the whole
  result before pandas sees the first chunk.

The v1 pipeline called `raw_sql(sql)` on **annual** parts, about 7.2 million option rows per
year on average.

Measured peak resident memory, 2,000,000 option-like rows (21 columns), the client's own
engine:

| read path | peak RSS | depends on the result size? |
|---|---|---|
| `raw_sql(sql)` (v1) | **3,409 MiB** | yes |
| `raw_sql(sql, chunksize=250000, return_iter=True)` | 1,972 MiB | yes (785 MiB at 1M rows) |
| server-side cursor (`stream_results=True`) on the AUTOCOMMIT engine | **fails**: "can't use a named cursor outside of transactions" | – |
| server-side cursor inside `REPEATABLE READ`, 50k-row chunks, pandas | 326 MiB | **no** (309 / 310 MiB at 0.2M / 1M rows) |
| **v2 `stream_engine`** (server-side cursor, pandas-free rows → Arrow → zstd Parquet), 100k chunks | **534 MiB** | no |
| v2 `stream_engine`, 50k chunks | 361 MiB | no |

`scripts/wrds/check_streaming.py` reproduces this on a 15-column variant of the table:
`raw_sql` 2,622 MiB against `stream_engine` 419 MiB, with the same 2M rows. Memory scales
with row width, which is why the two tables give different absolute numbers.

At about 7 million rows, an annual v1 part would have needed roughly 12 GiB, close to the
Mac's 16 GiB. The v2 path is bounded by the chunk size.

The adapter test also confirmed:
- one Arrow schema across chunks, from the PostgreSQL type OIDs, even when the first chunk is
  all-null in a numeric column;
- an empty result yields one empty table with the schema;
- 2M rows stream in 19 s, against 30 s through pandas.

## 2. Design

| requirement | how |
|---|---|
| bounded memory | `iter_sql`: server-side cursor in a REPEATABLE READ transaction, `fetchmany(chunk_rows)`, rows → Arrow without pandas (`amopt.data.adapters.wrds_stream`), one Parquet row group per chunk |
| chunk size | default **100,000** rows (measured peak about 0.5–0.6 GiB); hard maximum 250,000 (about 1.2 GiB through pandas); `--chunk-rows` to lower it |
| partitions | **option prices by calendar month** (132 parts); every other dated dataset by year (small: the largest, volatility surfaces, is about 100k rows a year). Parts tile each year exactly, contiguous with no overlap (tested) |
| why monthly when memory no longer depends on part size | resume granularity and the cost of a failure: a monthly part is about 0.6M rows on average (1.5–2M in recent years), minutes to download |
| compression | zstd level 3 (2.4× smaller than snappy on the test table, same speed) |
| incremental and streaming queries | each part is one streamed query. `process` reads only the `date` column of a month in full, then assembles each trade date from the row groups containing it, **one row group decoded at a time**, and writes that day as its own row group before reading the next (§7) |
| retry and resume | transient errors (connection reset, timeout, `OperationalError`) retry a part from a clean temporary file (delays 10, 60, 300 s, reconnecting); other errors stop at once. A finished part is never downloaded again; an interrupted one restarts |
| file integrity | temporary file → fsync → read back (row count) → the checked file's sha256 journalled in the manifest (`pending`) → atomic rename → directory fsync → manifest entry with sha256, rows, bytes, schema hash, SQL hash. A crash after the rename is completed on resume only if the file matches its journal; otherwise it is quarantined (§7) |
| no duplicate or incomplete parts | an exclusive kernel `flock` on `.download.lock` (released by the OS when the holder exits or dies, so neither an empty pid file nor pid reuse can mislead it); `process` has its own lock. Leftover `.tmp` files are removed; any other file the manifest cannot vouch for stops the run until `recover` moves it to quarantine. `(optionid, date)` uniqueness is checked with one packed int64 per row (§7) |
| progress, throughput, disk | per part: rows (and the estimate), MiB, seconds, total %, rows/s, ETA, peak RSS, free disk. Before each part, free disk must cover 2 GiB plus 2× the estimated bytes still to come (the measured bytes/row once known) |
| resource monitoring | peak RSS after every part; above `--max-rss-gib` (default 6) the run stops after the part, with progress kept |
| reconciliation | `reconcile` compares downloaded rows per part with `estimate.json`. `MATCH`, or `DIFFERENCES` listed per part. A difference (for example a vendor vintage change) is accepted only by `reconcile --accept "REASON" --name NAME`, bound to the hash of the differences: a later change invalidates it |
| preserve the validated sample | `migrate-sample` (§4) keeps every sample file byte-for-byte and the old manifest as `manifest.v1.json` |

## 3. Why the specification hash changes

The partitioning is now a field of `AcquisitionSpec` (`partitioning =
"v2:option_price=monthly,dated=annual"`). It is part of the specification hash because it
decides which parts `estimate` counts, `approve` binds to and `full` downloads. So **your
estimate (hash 669712…) and any approval are for the v1 specification and no longer apply.**
None of the gates was weakened: authorization, retention, discovery age, sample validation,
specification-hash approval and the approval-chain checks are unchanged and are re-run under
the new hash.

## 4. Migrating the validated sample (no re-download)

`migrate-sample` refuses unless all of the following hold:
1. the sample manifest belongs to `spec.legacy_v1_sha256()`, the hash the v1 code computed for
   the same secids and settings;
2. the discovery is the current one;
3. every sample part verifies (sha256 and row count);
4. every sample part's SQL is identical under the v2 plan (the sample window did not change).

It then:
- copies the old manifest to `manifest.v1.json` and writes the new one with a
  `migrated_from` record;
- moves `estimate.json`, `reports/validation_record.json` and `APPROVED_FULL.json` aside with a
  `.v1` suffix.

So `validate`, `estimate` and `approve` must run again, and approval needs the NEW hash; the old
one is refused (tested). If anything does not match, it refuses and tells you to download the
sample again. The 5.4 MiB sample takes minutes to re-download.

## 5. Storage and memory estimates for the full run (not guarantees)

| item | estimate | basis |
|---|---|---|
| raw full download | **about 1.5–2.5 GiB** | your sample: 5.4 MiB for 186,058 option rows plus the auxiliary tables, about 30 B/row (pandas default snappy); × 79.0M option rows ≈ 2.2 GiB; zstd typically 20–40% smaller. Recent years have more rows per day than 2023 |
| normalized quotes + screen rows + side files | **about 5–8 GiB** | normalized quotes are about 2.25× the raw part on the test month; rejections are a fraction |
| free disk required at the start | about 11.5 GiB (falls as parts complete) | 2 GiB + 2 × 79M rows × 64 B/row (the prior), then measured density |
| peak memory, download | **about 0.5–0.6 GiB** at 100k chunks | measured (§1) |
| peak memory, `process` | **about 0.2–0.8 GiB** (0.56 GiB measured at 100k rows per day; about 0.8 GiB if the largest real day has 150k rows), set by the largest trading day, independent of the month's length and order | measured (§7): 205–207 MiB at 20k rows per day, 373–376 MiB at 60k (5 or 22 days, ordered or shuffled), 559 MiB at 100k |
| download time | not measurable here | WRDS throughput is unknown; the run prints rows/s and the ETA after each part |
| processing time | about 3,300–3,600 rows/s here, so about 6–7 h for 79M rows, once; incremental afterwards | measured 118 s for 440k rows and 368–400 s for 1.32M rows (one core; the Mac is likely faster) |

## 6. Tests (simulated WRDS responses)

`tests/integration/test_optionmetrics_acquisition.py`, "full-acquisition hardening":
- type mapping and the all-null chunk;
- monthly parts tiling the years, and the changed hash;
- streaming into row groups;
- a transient failure mid-part retried from a clean file;
- exhausted retries leaving nothing half-written, and the resume;
- non-transient errors not retried;
- a killed run (stale lock, half-written part) and a concurrent run (live lock);
- low disk;
- the memory limit, with progress kept;
- duplicates, window violations and schema drift;
- reconciliation, including a simulated vintage change and the acceptance rule;
- the v1 → v2 migration with every gate re-required, and its refusals;
- incremental, day-bounded `process`.

`tests/integration/test_pr9_review.py` (the review corrections, §7): recomputation after a
change of security prices, option info, dividends, settings, output schema or the previous
month's terms; the implementation-file list; a live lock with an empty pid file; a dead
holder's lock under pid reuse; a crash between finalizing a part and the manifest, resumed;
a damaged interrupted commit quarantined; orphaned, corrupted and foreign files refused,
then recovered; recovery refused during a download; duplicates across chunks with packed
keys; contract identity across months; the dependency record.

## 7. Corrections after the external review of PR #9 (at ad7cfbc)

Each finding was reproduced on ad7cfbc before it was fixed
(`docs/data/pr9-review/reproduction-on-ad7cfbc.txt`). The regression tests are in
`tests/integration/test_pr9_review.py`; the memory numbers come from
`scripts/wrds/measure_processing.py` (synthetic rows, fake WRDS, normalization in a fresh
subprocess, so the numbers are processing alone; acquisition memory is §1).

### A. Processing memory

| rows per trading day | trading days in the month | ad7cfbc peak RSS | now | now, rows shuffled across row groups |
|---|---|---|---|---|
| 20,000 | 5 | 264 MiB | 205 MiB | – |
| 20,000 | 22 | 468 MiB | 207 MiB | – |
| 60,000 | 5 | 536 MiB | 373 MiB | – |
| 60,000 | 22 | **1,113 MiB** | **373 MiB** | 376 MiB (368 s against 400 s ordered) |
| 100,000 | 22 | not run | 559 MiB | – |

At ad7cfbc, memory grew with the number of days in the month: the whole part was read, and
every day's output was held until the month ended. The documentation then said "bounded by
the trading day"; **that claim was wrong**. Now:
- only the `date` column is read in full (4 bytes per row);
- each day is assembled from its row groups, one row group decoded at a time;
- each day is written at once.

Memory depends on the largest trading day, not on the month or on row order. It is not
constant in the size of a day: a day's rows become Python records during normalization
(about 4–5 KiB per row of the largest day here, on top of about 120 MiB). The largest real trading day is unknown until the download;
`process` prints rows per month, and the Mac's activity monitor shows the peak.

### B. Cache invalidation

A month is reused only if its recorded `dependencies` equal the current ones exactly:
- the sha256 of every part it reads or may depend on: its option-price month, its year's
  security prices, option info, security names, and every dividend part up to its year;
- the specification and discovery hashes, the secids, the mode, dataset id and provenance;
- the output schemas;
- the implementation: every module that shapes the output, the two acquisition helpers it
  calls, and pyarrow's version;
- the previous month's `optionid_terms` sha256, because the boundary check reads it.

Otherwise the month is recomputed, and the run says which dependency changed. Months processed
by ad7cfbc have no dependency record, so they are all recomputed once. The regression tests
show a legitimate replacement of each kind of input forcing recomputation:
- security prices, option info, dividends, settings, schema;
- the previous month's terms (a multiplier change in February re-checks March's boundary);
- the implementation-file list.

### C. Download integrity

| issue | at ad7cfbc | now |
|---|---|---|
| duplicate detection memory | all keys of the part as an Arrow table, then a hash group-by: measured 194 MiB extra at 2M keys | one packed int64 per row (`optionid << 20 | days since 1970`), sorted once at the end: 16 bytes per row at peak, measured 56 MiB extra at 2M keys (with the module import); keys that cannot be packed losslessly use the exact method |
| concurrent start | the lock file was created, THEN the pid written; a second run reading the empty file took the live lock as stale and also ran (reproduced) | kernel `flock`; the empty file is held by the kernel, so the second run refuses |
| pid reuse | a dead holder's pid, reused by an unrelated process, kept the lock forever (reproduced) | `flock` dies with its holder |
| crash between finalizing a part and the manifest update | the next run refused the finished file as "unexpected", with no recovery but manual deletion (reproduced) | two-phase commit: `pending` entry with the checked file's sha256 → rename → recorded. On resume the commit is completed if the file matches its journal, quarantined if it does not, and the part downloaded again if the rename never happened |
| orphaned, incomplete, corrupted or foreign files | stop with "remove it or move it aside" | stop with a pointer to `recover`. Under the lock, `recover` moves every file the manifest cannot vouch for to `<mode>/quarantine/<UTC time>/`, drops the entries of failed parts and records the action (`recoveries`). It never deletes and never touches a verified part; the next download refetches |
| contract identity across monthly boundaries | per-month maps; boundary term changes detected from side files | unchanged and now tested: unchanged terms keep the same contract id across months, a deliverable change (multiplier) gives a new id and is counted at the month start, and that count is recomputed when the previous month changes (B) |

No protection was weakened:
- every existing gate, check and test still applies;
- the one behavioural change to an existing test is deliberate (a pid written into a file is
  no longer a lock).

`verify` now also reports interrupted commits and orphan files, and tells a running download
from a lock file left by a killed one.

### Recovery procedure

1. Do not delete or move anything by hand.
2. Run `verify --mode full` and read what it reports.
3. Run `recover --mode full --name ... --reason ...`. Files go to quarantine; the manifest
   records what moved and why.
4. Run `verify --mode full` again; the only remaining problems should be "not downloaded".
5. Run `full`: it refetches exactly those parts. Then run `verify --mode full --deep`.
6. Keep the quarantine until the new parts verify; deleting it afterwards is your decision.
