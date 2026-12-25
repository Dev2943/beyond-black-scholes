# Phase 10A memory hotfix: verification report (owner's smoke run, 2026-12-24)

**The owner's report.** Panel construction completed on the 16 GB Mac:
- 6,768,856 panel rows; 2,264 price and curve sessions;
- 39 valid SPY dividends, 3 excluded for invalid declaration dates;
- no late-published rows; holdout sealed.

The smoke test then ran 76 minutes with one core at 100% and no output, and swap reached
20,017 MB.

No download, normalization or panel rebuild was needed: none of the defects is in the
data. The holdout was not opened, and no model was added.

## 1. Causes (reproduced on 866eceb)

| # | cause | evidence |
|---|---|---|
| M1 | `RealMarket.from_panel` read the whole panel (`pq.read_table`) and made a Python dict per row (`to_pylist`), then a second list of 6.8M dates | peak memory 1.17 / 2.19 / 4.20 GiB for 0.76 / 1.51 / 3.02M rows (fresh processes, 866eceb): linear, about **1.36 GiB per million rows, ~9.2 GiB extrapolated for 6.79M** (~400 s). Not run at full size: this workspace has 7 GB |
| M2 | smoke built the FULL market (all 2,264 sessions) to observe 260 | `research.py` at 866eceb |
| M3 | the American table cache kept every table: one per American quote observed, ~15 KiB of arrays each, never released | ~2.7M SPY quotes in a panel of this size: ~40 GiB if kept |
| M4 | no progress output during loading or observation | — |
| R1 | **CPU (not memory):** an American quote's implied volatility needs its own pricing table (8 finite-difference solves): **90.7 ms of CPU each** (measured, one core). Observation of every session dominates any run on SPY | 24,000 SPY quotes in 2,177 s |

The 76 silent minutes fit M1 + M2 (loading ~9 GiB of Python objects on a 16 GB machine,
then swapping), followed by M3 and R1 (observing 260 sessions of SPY quotes).

## 2. Corrections (forecast semantics unchanged)

- **M1, bounded-memory ingestion:** the panel is read one row group (one session) at a
  time, only the 13 columns the market uses, into numpy arrays.
  - Contracts are dictionary-encoded per row group, and a `ContractSpec` is made once per
    contract.
  - Holdout rows are refused over the whole file before anything is built, from the row
    group statistics, or the date column where there are none.
  - The result equals the old loader exactly: tested against the old algorithm as an
    oracle on a panel with every awkward case (multi-session row groups, nulls, a
    non-session date, out-of-order row groups, a contract first seen later in the file,
    an expiry after the period), and on a 756,000-row panel between processes on 866eceb
    and now.
- **M2, smoke loads only its sessions:** `from_panel(through=...)` builds an exact prefix.
  It equals `from_panel(...).truncated(t)`: the same sessions, quotes, spots, curves,
  contract numbers, day indices (taken on the full development calendar) and dividends
  public by then (L1 point-in-time). The row groups after `through` are not read when the
  file is in date order, as `prepare_panel` writes it. Otherwise every row group numbers
  contracts, so numbering never depends on file order.
- **M3, bounded table cache:** a table is a deterministic function of its key, so the
  cache changes cost, never values.
  - `max_tables` keeps at most 4,096 tables, least recently used first out. An origin's
    American targets (27 SPY ones under the protocol) are built once and shared by every
    method.
  - `memo_observations`: an observation keeps only its inverted implied volatility, or
    the failure, keyed by a 16-byte digest of every input (contract, strike, side, day,
    dividend schedule, rate, tau, yield, mid, spot): **158 bytes per American quote
    instead of ~15 KiB.** An identical re-observation gets the identical value; this is
    what keeps the leakage checks' re-observation of the days before each origin cheap
    (1.3 s instead of ~170 s in the test). Any differing input, which is what a leak
    would look like, is recomputed.
  - Memoized failures are counted again, as a rebuild would be.
  - The synthetic studies keep the old unbounded cache by default.
- **R1, exact parallel observation (`--workers`):** observing a session depends only on
  information up to it. Sessions are observed in separate processes, each holding the
  market truncated at its last session with all other quote blocks emptied.
  - Workers start with `spawn`, the macOS default, so no process holding numerical
    libraries is forked.
  - Results equal serial observation exactly (tested, surfaces included). Workers return
    their memo entries for the parent's leakage re-observation.
  - Tasks are sized to the job (at least 4 per worker), so no worker idles. A first
    version used fixed 20-session chunks; the benchmark above ran as a single chunk,
    which is why it gives the one-core cost.
  - Default workers: CPU cores − 2, at most 6, and only as many as fit in 60% of physical memory at 1 GiB each (the benchmark's worker peak was 0.94 GiB).
- **M4, progress:** the loader reports every ~5% of row groups with peak memory.
  Observation reports about every minute with an estimate of the time left, and so do the
  leakage re-observations. Every line is time-stamped. Smoke prints its observation time
  per American quote, and projects one evaluation run's observation time from it and the
  panel's American quote count.

Governed runs (`real_research`) use the bounded cache and the workers. Neither is part of
the binding, because neither changes a value.

## 2b. Found by the benchmark: a GARCH overflow ended the run

The fold benchmark's first attempt crashed in `fit_garch`: `math.exp` in the likelihood
overflowed when the Nelder-Mead search wandered to an extreme parameter (the synthetic
SPX returns have constant volatility, so the ARCH weight goes to zero). An `OverflowError`
was not caught as a fit failure, so it ended `evaluate`. On 866eceb this reproduces on 2
of 20 constant-volatility return series. It would have ended a governed run on any fold
where it happened.
- **Fix:** the likelihood scores the overflowing region as infeasible (1e12), as it
  already did for a non-positive variance path, so every value it returned before is
  unchanged. A fit that ends outside the region is a `ValueError`.
- **Defence in depth:** `_fit_all` records any `ArithmeticError` as a fit failure, and the
  forecast loop gives ERROR statuses: never a crashed run.

## 3. Measured benchmarks (synthetic panel the owner's size; this workspace: 2 cores, 7 GB)

Panel: 2,264 sessions × 3,000 rows = 6,792,000 rows (the owner's: 6,768,856). SPX has
1,800 rows a session and SPY (American) 1,200: 2,716,800 American quotes; 278,064
contracts. Each step ran in a fresh process; figures are peak `ru_maxrss`.

| step | before (866eceb) | after |
|---|---|---|
| load the full panel | ~9.2 GiB, ~400 s (extrapolated from 4.20 GiB at 3.02M rows) | **0.89 GiB, 19 s** |
| load the smoke prefix (260 sessions) | the full panel, as above | **0.28 GiB, 3 s** |
| observe smoke sessions | tables kept: ~15 KiB per American quote | main 0.24 GiB, worker 0.22 GiB; memo 158 B per American quote |
| American observation | 90.7 ms of CPU each | unchanged (exact); divided by the workers |
| full observation set (2,264 sessions; European-only panel, 6.79M quotes) | — | main process **1.27 GiB** with the market and every observation in memory; workers ≤ 0.94 GiB each; 2,270 s with 2 workers (0.67 ms of CPU per European quote) |
| one walk-forward fold (65 origins, 10 registered methods, 200 draws, on top of the full observation set) | — | **no increase** of the 1.27 GiB peak; 42 s (0.6 s an origin, 25 SPX targets an origin); results 19 KB an origin |

**Projected full development evaluation on the Mac (16 GB), 6 workers:**

| | memory |
|---|---|
| market | ~0.9 GiB |
| observations of 2,264 sessions | ~0.35 GiB (151 KB a session) |
| American memo | ~0.40 GiB |
| target tables | ≤ 0.06 GiB (4,096 × 15 KiB) |
| fold working set and results (~1,500 origins × ~40 KB) | ~0.1 GiB |
| observation workers (only while observing) | 6 × ~0.5 GiB |
| **total peak** | **~7.3 GiB while observing with 6 workers** (1.7 + 6 × 0.94), **~1.8 GiB while forecasting**: within 16 GB with room for macOS. The default worker count is memory-aware (60% of RAM at 1 GiB each), so a smaller Mac gets fewer |

**Runtime is the real constraint (R1).** At 90.7 ms of CPU per American quote, observing
the 2.7M SPY quotes of a panel this size is ~68 CPU-hours: ~11 hours with 6 workers, if
the Mac's cores match this workspace's (Apple cores are often faster). The smoke test
measures this on the Mac and prints the projection for the real panel. Each evaluation run
(H1, then H5) observes once; resuming an interrupted run observes again before reusing the
completed folds. Forecasting adds ~1.5 hours a horizon: 0.6 s an origin, plus ~2.4 s of SPY target tables (27 targets × 90 ms), over ~1,500 origins. The leakage checks add ~2 hours: they re-observe the sessions before two origins twice, serially, with the memo serving every American value, at ~0.67 ms per European quote. **No option below has been taken; each is the
owner's decision:**
1. **Share one observation pass between H1 and H5, and between resumptions** (exact:
   observations do not depend on the horizon). This halves the observation time; it needs
   a cache keyed by the binding. Not implemented in this hotfix.
2. **More workers** on a machine with more cores.
3. **A protocol choice before registration:** fewer SPY calibration rows per session (the
   calibration cap is 6 expiries; a strike cap would cut observation time
   proportionally). That changes the experiment, so it is not made here.

## 4. The three excluded SPY dividends (item 7)

**What is known.** The adapter excluded 3 SPY distribution rows whose declaration date is
invalid (the undocumented 1900-01-01 placeholder, or another date outside the calendar).
They were not re-dated (hotfix H2). 39 SPY dividends were kept. Counted together that is
42 rows, while SPY paid about 40 quarterly dividends over the window read (2014–2023). So
some of the 3 may be vendor duplicates of dividends that were kept on the same ex-date.
This hotfix counts that directly: `dividends_excluded_declaration` in the input report
says how many of the excluded rows have a kept dividend on the same ex-date (nothing lost)
and how many do not. The private file `data/wrds/research/real/dividend-issues.local.txt`
lists their ex-dates and amounts.

**What an excluded dividend does** (from the code, for each one that is not a duplicate):
- **Pricing and implied volatility of SPY options** expiring after its ex-date, valued
  before it: the dividend schedule uses known declared dividends, plus ex-dates projected
  from the median spacing of the last five known ex-dates at the last declared amount
  (`expected_ex_dates`, `dividend_schedule`). So the missing dividend is still projected,
  at about the right date and at the previous quarter's amount. The difference is confined
  to the ~20–30 sessions between its declaration and its ex-date. It is the
  quarter-on-quarter change of SPY's dividend (typically a few percent of ~0.45% of the
  price), and at most a day or two of ex-date timing.
- **Returns** (`adjusted_returns`, `_window_returns`): the ex-day return is not
  dividend-adjusted, so one spurious drop of ~0.45% (about half a daily standard deviation
  of SPY) enters GARCH, historical joint and the ML features. That is one return in 2,264.
- **SPX is unaffected**, since SPX uses the index yield.

**Assessment.** If all 3 are duplicates, nothing is lost and no sensitivity analysis is
needed. If some are genuine dividends, the effect is small and local: under ~90 SPY
sessions in total, through a projected rather than a declared amount, plus three return
observations. It is not a reason to delay the evaluation, and the conventions stay as
registered.

**Recommendation.** Before registration, the owner reads the shareable count:
- **no dividend lost:** proceed;
- **one to three lost:** proceed, and add a pre-registered secondary analysis: the SPY
  comparisons repeated without the origins in the 30 sessions before each lost
  dividend's ex-date. That is a few percent of SPY origins; it is reported beside the
  primary result and never used for selection. Implementing it is a small, separate change
  that needs approval.

## 5. Tests and gates

`tests/integration/test_memory_10a.py`: 14 tests, all passing. 13 fail on 866eceb
(`memory-hotfix-10a/tests-on-866eceb.txt`; the synthetic-panel generator copied in as test
infrastructure). The one that passes there is the loader-equality test, which compares
against the old algorithm itself. Measurements: `memory-hotfix-10a/benchmarks.jsonl`;
harness: `scripts/real/benchmark_memory.py`; old-loader runner and GARCH reproduction:
`memory-hotfix-10a/*.txt`.

- **Local gate** (a27f1a2, the code merged; later commits are this report only): ruff,
  format and mypy --strict clean (191 files); 1348 passed (default), 107 (`-m reference`),
  27 (`-m benchmark`).
- **Genuine CI** on Python 3.12 and 3.13 on the merged head: recorded from the job logs in
  the PR merge comment.
