# Data pipeline (PR #9) verification report: WRDS v2 acquisition, eligibility, sample workflows

**Verdict: PASS for the code and the simulated tests; CONDITIONAL for real use.** It is
conditional on the first `full` parts and the first `process` months on your Mac, which
confirm memory and throughput against the WRDS server and the real largest trading day
(R-5-32, R-5-34). The zero-curve unit is confirmed as percent (owner, 2026-12-23).

No WRDS connection was made here and no licensed data was used.

## What was verified, and how

| claim | evidence |
|---|---|
| the installed client concatenates chunks over a client-side cursor (v1 risk) | `wrds` 3.5.0 source read; measured on a local PostgreSQL 16 with the client's own engine: 3,409 MiB for 2M rows (2,622 MiB with `scripts/wrds/check_streaming.py`) |
| server-side streaming needs an explicit transaction on that engine | measured: AUTOCOMMIT refuses a named cursor; REPEATABLE READ works |
| v2 streaming memory is bounded by the chunk, not the result | 534 MiB (100k chunks) and 361 MiB (50k) for 2M rows; 309–310 MiB at 0.2M, 1M and 2M rows |
| one schema across chunks, empty results typed | adapter test on PostgreSQL (all-null first chunk, numeric → double) |
| interruption, retry, resume, lock, low disk, memory limit, corruption, duplicates, window and schema drift, reconciliation, vintage acceptance, v1 → v2 migration with every gate re-required | 13 tests against simulated WRDS responses (`tests/integration/test_optionmetrics_acquisition.py`) |
| ~~processing is incremental and bounded by the trading day~~ **withdrawn after the review**: memory grew with the month (264 → 468 MiB and 536 → 1,113 MiB for 5 → 22 days) | corrected; see "Review corrections" below |
| eligibility keeps every reason and differs by purpose | `tests/integration/test_sample_research.py` |
| the research workflows run end to end and share only aggregates | dry run on a simulated OptionMetrics-shaped sample: own IVs (European and American), vendor comparison, surfaces under three filter variants, model calibration, cost and memory; `assert_shareable` passes |
| the existing gates are unchanged | the authorization, retention, discovery, sample-validation and approval tests pass unmodified; the plan test was updated for monthly parts (a deliberate specification change) |

## Review corrections (external review of ad7cfbc)

All findings were reproduced before fixing (`docs/data/pr9-review/reproduction-on-ad7cfbc.txt`):
15 of 16 new tests failed on ad7cfbc. Of those, 11 were behavioural reproductions; 4 lacked
the new functions. The 16th, contract identity across months, already held. Details and
measurements are in `wrds-pipeline.md` §7.

| finding | verified now by |
|---|---|
| A. processing memory set by the largest trading day, not the month or row order | `scripts/wrds/measure_processing.py`: 373 MiB at 60k rows/day for 5 and for 22 days (was 536 / 1,113), 376 MiB with rows shuffled |
| B. a processed month is reused only if every dependency is unchanged | 7 regression tests (security prices, option info, dividends, settings, schema, previous month's terms, implementation files) and the recorded dependency set |
| C. duplicate detection memory | 16 B/row by construction; 56 MiB against 194 MiB extra at 2M keys, measured |
| C. concurrent start and pid reuse | kernel `flock`; tests with a live holder whose pid is not yet written, and a dead holder's reused pid |
| C. crash between finalization and manifest | two-phase commit; resumed when the file matches its journal, quarantined when it does not (2 tests) |
| C. orphaned, corrupted, foreign files | explicit `recover` to quarantine, never deleting, recorded, refused during a download (2 tests) |
| C. contract identity and deliverable changes across months | test: same terms keep the id; a multiplier change yields a new id and is counted at the month start |

Risks R-5-34..R-5-38 were added (`docs/phase5/risk-register.md`).

## Gates and CI

| gate | local | CI on bf5f2f4 (3.12.3 and 3.13.14) |
|---|---|---|
| ruff, format, mypy --strict | clean (154 files) | clean |
| default suite | 1139 passed | 1139 passed |
| `-m reference` | 107 passed | 107 passed |
| `-m benchmark` | 27 passed | 27 passed |

CI runs: push 51222248790, pull request 51222275170. The interpreter versions and counts were
read from the job logs.

**After the review corrections (70b79a2):**
- local gate: ruff, format and mypy --strict clean (155 files); 1155 passed (default), 107
  (`-m reference`), 27 (`-m benchmark`);
- CI: push 51283276131, pull request 51283282665. Both succeeded on Python 3.12.3 and
  3.13.14 with the same counts, read from the job logs.

## Open items for the owner

1. Merge decision for PR #9 (not merged).
2. Run `migrate-sample`, `validate`, `estimate` and `approve` under the new hash
   (`docs/phase5/optionmetrics.md` §A–C), then `full`.
3. Zero-curve unit: confirmed as percent by the owner (2026-12-23).
