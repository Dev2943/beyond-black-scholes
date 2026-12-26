# Phase 10A — final research readiness and observation caching

The owner's request of 2026-12-25 followed the smoke test on 8725489:
- 260 sessions, 725,059 quotes, 258,105 of them American;
- observation 1,628 s with 6 workers, fitting 262 s, main-process peak 0.48 GiB;
- a projected observation time of about 4.5 h per horizon;
- 24 methods, of which only HAR-RV failed ("no realized-variance series");
- a `RuntimeWarning: invalid value encountered in sqrt` at `calibrate.py:240`.

No target was scored, and the holdout stayed sealed.

This change makes the development evaluation ready to run. It does not run it, examine any
real forecast, open the holdout or begin Phase 11. No WRDS data was read in this work. Every
number below comes from synthetic panels (`amopt.validation.synthetic_panel`) the size of
the owner's.

| Item | Outcome |
|---|---|
| 1. Shared observation cache | built: once for H1, H5 and every resumption; atomic, checksummed, bound, verified; bitwise identical to uncached observation |
| 2. Calibration warning | reproduced on 8725489; root cause: a rank-deficient Jacobian; uncertainty now reported explicitly; no effect on any forecast |
| 3. HAR-RV | unchanged and unavailable on real data; now refused at registration with the reason |
| 4. SPY dividend sensitivity | pre-registered, separate, retrospective, Holm within; primary experiment unchanged |
| 5. Completion | gates on 3.12 and 3.13 (§7); Mac commands in `mac-commands.md` §5–§8 |

## 1. The shared observation cache

**What is cached.** The output of `forecast_eval.observe_all` for the development sessions:
one `DayObs` per session (quotes, our implied volatilities, fitted surfaces, failure
counts). For American quotes, the implied-volatility memo comes with it: the exact values
the leakage re-observation looks up. Observation does not depend on the horizon, the
seeds or the number of workers (`observe` is deterministic; tested in the memory
hotfix). So one pass serves both registered horizons and every resumption.

**Nothing about the methodology changes.** Every session is observed exactly as before,
with all its calibration rows; no sample is reduced and no method is altered. The cache
only stores what the computation produced.

**Layout** (`data/wrds/research/real/observations/<key[:24]>/`, under the git-ignored
`data/`):
- `key.json`: the binding the cache belongs to;
- `chunk-AAAAA-BBBBB.pkl`: 20 sessions each, `{first, end, obs, memo, built, failures}`;
- `manifest.json`: each chunk's sha256 and size, and `complete`;
- `build.lock`: the builder's process id, present only while building.

**The key** (`CacheKey.from_binding`) is a sha256 over:
- the cache format and chunk size;
- the code, lock and dataset vintage fingerprints of the run's binding;
- the panel, supporting-inputs and protocol fingerprints;
- the market's holdout start and its first and last session.

Seeds and the horizon are deliberately left out (they do not enter observation), so H1
and H5 share one key. Any change to the code, the lock, the data or the inputs gives
another key, hence another directory: a stale cache is never read. If `key.json` itself
does not match the directory's key, the cache is refused as stale.

**Writes are atomic.** Each chunk and the manifest are written to a temporary file,
fsynced, renamed into place, and the directory is fsynced. A crash leaves either the old
state or the new one, never a partial file. A rerun removes leftover temporary files.

**Resumption.** `build` computes only the chunks missing from the manifest. Chunks are
fixed spans of 20 sessions, so the worker count may change between attempts. An
interruption loses at most the chunks in progress, one per worker: about 12 minutes of
each worker's time at the owner's measured rate (20 sessions at about 37 s of CPU each).

**Concurrent builders.** Only one builder may hold the lock. A lock whose process is
dead is taken over; a live one stops the second builder.

**Corruption.** `load` checks, for every chunk:
- that the file exists and its size and sha256 match the manifest;
- that it holds exactly its span's sessions;
- that each observation's session equals its position.

It also checks that the manifest is complete and covers every session. Any failure is a
`CacheError`, and a governed run stops before evaluating (`STOP: observation cache: ...`).
`observe --repair` recomputes only the chunks that fail, never the good ones.

**Verification on every use.** After loading, two sessions with American quotes, near
one third and two thirds of the period, are recomputed with a fresh, memo-free table
cache and compared bitwise with the cached ones. The run records `observations_verified`
as a mandatory check, and `results.json["observations"]` holds:
- the source and key, and the chunks computed, reused or repaired;
- the build, load and verification times;
- the verified sessions.

**Leakage checks stay independent.** L1 (future deleted) and L2 (future perturbed)
re-observe their altered markets from scratch with `observe_all`; they never read the
cache. The memo they share serves an American implied volatility only for identical
inputs (contract, day, dividend schedule, rate, maturity, yield, mid price, spot: the
hashed key of `TableCache.american_iv`), exactly as without the cache. L6
compares fits, not observations. A cached observation that is wrong in a way that changes
a forecast therefore shows up as a leakage failure (test `test_c5_leakage_checks_...`).
Any bitwise difference at all is caught by the verification.

**Privacy.** The cache is derived from licensed data. It is written only under `data/`
(git-ignored; tested with `git check-ignore`), never copied to a shareable report, and
never committed.

### Equivalence (proof)

`tests/integration/test_readiness_10a.py`:
- **c1:** serial and 2-worker builds are bitwise `identical` to uncached `observe_all`,
  and the memo is merged;
- **c2:** an interrupted build resumes, reusing every finished chunk, and ends identical;
- **c3, c4:** corrupt, missing, replaced, stale and locked caches are all refused;
- **c5:** verification catches a one-value change; the leakage checks re-observe;
- **c6:** a governed run with the cache passes the evaluation exactly the observations an
  uncached run passes; a second run reuses every chunk with the same key; a corrupt chunk
  stops the run before evaluation;
- **c7:** the cache path is git-ignored;
- **c8:** the `observe` CLI step builds, resumes and reports.

The benchmark below also compares the cached observations with a fresh uncached
observation.

## 2. Measured time savings, storage and memory

`scripts/real/benchmark_memory.py cache` (2 cores, 7 GB, Python 3.12; JSON lines in
`readiness-10a/benchmarks.jsonl`):

| Panel | Sessions | Quotes (American) | Build | Rerun (reuse) | Load | Verify (2 sessions) | Disk | Peak |
|---|---|---|---|---|---|---|---|---|
| European, the owner's panel size | 2,264 | 6,792,000 (0) | 1,512 s (114 chunks, 2 workers) | 1.05 s, 114 reused, 0 computed | 1.1 s | 2.5 s | 325 MiB | 0.98 GiB (main; see the correction below) |
| Mixed, first 10 sessions | 10 | 30,000 (12,000) | 1,042 s (1 chunk, so 1 worker busy) | 0.01 s, 1 reused | 0.0 s | 223 s (2,400 American quotes, serial) | 1.8 MiB (12,000 memo entries) | 0.23 GiB |

- **Equivalence at benchmark scale:** with `--compare`, the mixed prefix was also
  observed uncached (647 s, with the 10 sessions split over 2 workers), and the cached
  observations were bitwise `identical` to it (`"identical_to_uncached": true`).
- **Build time** equals the uncached observation time when every worker has a chunk: the
  full panel has 114 chunks. The cache adds only the writes and checksums, which are
  negligible beside observation. The mixed prefix is a single chunk, so only one worker
  was busy, which is why its build took longer than the 2-worker uncached run.
- **A rerun or a resumption with nothing missing** takes about a second: the manifest is
  checked and nothing is recomputed. Loading the full panel's observations takes 1.1 s.
- **Verification** costs what observing two sessions costs: seconds for European
  sessions, and about 93 ms per American quote here, serially.
- **Storage:** about 144 KiB per session for European quotes (325 MiB for 2,264
  sessions), and about 184 KiB per session with American quotes and their memo.
- **Correction (calendar hotfix, 2026-12-25).** The worker figure first given here
  ("worker 0.94") was `ru_maxrss` of the children. On Linux that keeps the parent's
  resident size from before `exec`, so it measured the main process, not a worker. A
  worker's own high-water mark (`VmHWM`) is 0.46 GiB on this panel's size
  (`docs/phase10/calendar-hotfix-10a.md` §5).
- **Memory:** the build accumulates nothing in the main process (`keep=False`), and the
  loaded observations need under 1 GiB for the full panel.

**Projection for the owner's Mac.** Take the smoke figure as given: about 4.5 h of
observation per horizon run with 6 workers.
- **Before:** H1 and H5 each observe, about 9 h in all. Every resumption observes again
  (another 4.5 h), and the smoke test's work is not reused.
- **Now:** `observe` builds once, about 4.5 h. H1 and H5 then each load the cache in
  seconds and verify two sessions; at about 37 s of CPU per session, that is 1–2
  minutes. A resumption does the same.
- **Saving:** about 4.5 h for the second horizon, and about 4.5 h for each resumption.
- **Storage:** about 0.3–0.4 GiB for the owner's 2,264 sessions (≈2,990 quotes a session, 36% American), from the per-session sizes above. Verification on the Mac: two sessions of about 990 American quotes at the measured 38 ms of CPU each (1,628 s × 6 workers / 258,105), about 1–2 minutes.

The leakage re-observations remain, by design: they must not read the cache. As before,
they reuse the exact American memo, which now comes from the cache.

## 3. The calibration warning

**Reproduced on 8725489** (`readiness-10a/repro_cov-on-8725489.txt`). Heston was fitted
to 8 quotes that carry only one or two independent pieces of information:

| Case | Condition number | sqrt warnings | NaN correlations |
|---|---|---|---|
| one strike, one maturity | 3.7e68 | 1 | 7 of 10 |
| two strikes, one maturity | 2.4e34 | 1 | 10 of 10 |
| one strike, two maturities | 1.6e36 | 0 | 0 of 10, but finite and meaningless |

All three fits reported `success=True`. Well-conditioned fits and flat smiles (condition
numbers up to 1.75e8) gave no warning, and their correlations are unchanged.

**Root cause.**
- When the quotes cannot separate the parameters, the Jacobian J is rank-deficient.
- `inv(JᵀJ)` then returns numerically arbitrary values; a negative diagonal makes
  `sqrt` produce NaN.
- The same arbitrariness can also produce finite correlations with no warning, which was
  worse, because nothing flagged them.

So the warning is not about the covariance formula itself. It is a symptom of
unidentified parameters.

**Fix** (`calibrate.parameter_uncertainty`). It first takes an SVD of J, with rank
tolerance `max(J.shape) · eps · s_max`:
- **rank below the number of parameters:** status `unidentified (rank r of p)`, no
  correlations, and the parameters with weight above 0.1 in the null space listed in
  `uncertainty_invalid`;
- **full rank:** `inv(JᵀJ)` as before; a singular matrix, or a non-positive or non-finite
  variance, gives `unidentified ... singular` or `invalid variance (names)`;
- **otherwise:** `identified`, with correlations computed exactly as before (test k1).

The warning is not suppressed: the invalid computation no longer happens, and the reason
is reported instead. `ModelFit` carries `uncertainty_status` and `uncertainty_invalid`.

**Forecast validity.**
- No forecasting code reads the correlations or the condition number (test k2). They feed
  only the Phase 6 calibration reports. So the NaNs never changed a forecast.
- G-Heston (`arch_g`) uses `success` and the parameters of its per-day fits: the
  registered median of fits. Unidentified parameters are a property of that registered
  method on days with few quotes.
- Changing that would change the forecasting methodology, which the request rules out
  unless it is justified. So the method is unchanged, and its diagnostics now report
  `unidentified_successful`, the number of successful fits with unidentified parameters.
  That makes the extent visible in the development results without altering them.
- An unidentified direction does not move prices at the calibration quotes, by
  definition. Away from those quotes it can. If the development results show many
  unidentified G-Heston fits, that is a finding to report for G-Heston, not a reason to
  retune.

## 4. HAR-RV

Unchanged behaviour, now explicit at every stage:
- `RealMarket.realized_variance` returns None: the panel has no intraday series, and none
  is fabricated.
- `HarMethod.fit` raises `har_rv: no realized-variance series for <u>`, recorded as a fit
  failure. The smoke test showed it; test h1 reproduces it with enough history that it is
  HAR-RV's own reason, not "too few training windows".
- Real registrations refuse `har_rv`, with the reason (`real_research.REAL_UNAVAILABLE`,
  test h1). The drafts never contain it.
- The synthetic Phase 9 experiments, which do have a realized-variance series, keep it.

## 5. The SPY dividend sensitivity analysis

**Situation.**
- 39 SPY dividends are kept.
- 3 are excluded because their declaration date is invalid (the 1900-01-01 placeholder;
  hotfix H2), and none of them has a kept dividend on the same ex-date.
- So the model's market does not know those three dividends.
- The primary experiment is unchanged, and no declaration date or dividend information
  is invented.

**Pre-registration.** `draft` writes `[sensitivity.spy_dividends]` into both
registrations, identically for H1 and H5 (tests s3 and s7), before any evaluation. The
section contains:
- the lost ex-dates (private files only);
- the window length L and its basis;
- the exclusion rule and what is not excluded;
- the family and the statement.

`evaluate` checks that the inputs still lose exactly the registered number of dividends.
The check is `sensitivity_as_registered`, mandatory when the section exists; otherwise
the run is INVALID (test s4).

**The window, justified.**
- A dividend matters to an American SPY valuation from the session it becomes public to
  its ex-date.
- The lost dividends' declaration dates are unknown. L is therefore the longest
  declaration lead observed among the kept SPY dividends, in sessions from the first
  public session to the ex-date. The median is recorded beside it.
- That is the widest public period the data itself shows. It is not tuned, and it is
  fixed before any result exists.
- **The horizon.** A row at origin t with horizon H uses sessions t to t + H: the origin
  observation and the target. It is excluded when that span meets [E − L, E] for a lost
  ex-date session E, that is when **E − L − H ≤ t ≤ E**. So the window is H sessions
  longer for H5 than for H1.
- Only SPY rows are excluded; SPX uses the index yield.
- Not excluded, and stated in the registration: the unadjusted ex-day return of each lost
  dividend, one return among the 2,264 sessions, which later fits keep.

**Inference.** The registered American-style primary comparisons are repeated on the
remaining rows, with Holm over this analysis's own family. The primary family and its
tests are untouched (test s2 checks the primary rows are byte-identical). The remaining
dates enter the DM test as one series across the gaps.

**Retrospective, not prospective.** The windows use information no forecaster had at the
forecast time: that these dividends are missing from the data. The primary results
measure prospective forecasting performance on the registered protocol. The sensitivity
analysis only shows whether the SPY conclusions depend on the sessions near the three
lost dividends. It is reported beside them, labelled retrospective, and never used for
model selection.

**Shareable output.** Kind, counts and the tests only; no date (test s4).

## 6. Mac commands

`docs/phase10/mac-commands.md`:
- §5: cache construction, `--status`, resumption by rerunning, `--repair`;
- §6: draft, which registers the sensitivity section, then register and authorize;
- §7: H1 and H5 evaluation using the cache, and resumption;
- §8: model selection.

Every documented `research.py` command is parsed by the script's own parser in test d1.

## 7. Gates

Local, on this branch (base 8725489), Python 3.12 (2 cores, 2026-12-25 08:42–09:34 UTC):
- `ruff check .`: all checks passed;
- `ruff format --check .`: 389 files already formatted;
- `mypy` (strict): no issues in 194 source files;
- `pytest`: 1375 passed (1348 before, plus the 27 readiness tests), 34 deselected;
- `pytest -m reference`: 107 passed;
- `pytest -m benchmark`: 27 passed.

No tolerance was loosened, no test was removed and no expected benchmark value changed.
CI on Python 3.12 and 3.13: the PR's checks, recorded in the PR description.
