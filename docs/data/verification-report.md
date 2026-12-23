# Data pipeline (PR #9) verification report: WRDS v2 acquisition, eligibility, sample workflows

**Verdict: PASS for the code and the simulated tests; CONDITIONAL for real use.** It is
conditional on two things:
- the first `full` parts on your Mac, which confirm memory and throughput against the WRDS
  server itself (R-5-32);
- the vendor-dictionary confirmation of the zero-curve unit, still outstanding.

No WRDS connection was made here and no licensed data was used.

## What was verified, and how

| claim | evidence |
|---|---|
| the installed client concatenates chunks over a client-side cursor (v1 risk) | `wrds` 3.5.0 source read; measured on a local PostgreSQL 16 with the client's own engine: 3,409 MiB for 2M rows (2,622 MiB with `scripts/wrds/check_streaming.py`) |
| server-side streaming needs an explicit transaction on that engine | measured: AUTOCOMMIT refuses a named cursor; REPEATABLE READ works |
| v2 streaming memory is bounded by the chunk, not the result | 534 MiB (100k chunks) and 361 MiB (50k) for 2M rows; 309–310 MiB at 0.2M, 1M and 2M rows |
| one schema across chunks, empty results typed | adapter test on PostgreSQL (all-null first chunk, numeric → double) |
| interruption, retry, resume, lock, low disk, memory limit, corruption, duplicates, window and schema drift, reconciliation, vintage acceptance, v1 → v2 migration with every gate re-required | 13 tests against simulated WRDS responses (`tests/integration/test_optionmetrics_acquisition.py`) |
| processing is incremental and bounded by the trading day | test; measured 469 MiB (20k rows/day) and 1,117 MiB (60k rows/day) |
| eligibility keeps every reason and differs by purpose | `tests/integration/test_sample_research.py` |
| the research workflows run end to end and share only aggregates | dry run on a simulated OptionMetrics-shaped sample: own IVs (European and American), vendor comparison, surfaces under three filter variants, model calibration, cost and memory; `assert_shareable` passes |
| the existing gates are unchanged | the authorization, retention, discovery, sample-validation and approval tests pass unmodified; the plan test was updated for monthly parts (a deliberate specification change) |

## Gates and CI

| gate | local | CI on bf5f2f4 (3.12.3 and 3.13.14) |
|---|---|---|
| ruff, format, mypy --strict | clean (154 files) | clean |
| default suite | 1139 passed | 1139 passed |
| `-m reference` | 107 passed | 107 passed |
| `-m benchmark` | 27 passed | 27 passed |

CI runs: push 51222248790, pull request 51222275170. The interpreter versions and counts were
read from the job logs.

## Open items for the owner

1. Merge decision for PR #9 (not merged).
2. Run `migrate-sample`, `validate`, `estimate` and `approve` under the new hash
   (`docs/phase5/optionmetrics.md` §A–C), then `full`.
3. The vendor-dictionary confirmation of the zero-curve unit.
