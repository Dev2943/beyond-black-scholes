# Phase 10A hotfix: verification report (owner's first real-data run, 2026-12-24)

The owner's first real-data run on his Mac, on main at de57cfd, revealed two bugs and one
discrepancy between reports. Each was **reproduced on a clean checkout of de57cfd before it
was corrected**:
- outputs: `hotfix-10a/reproduction-on-de57cfd.txt`;
- scripts: `hotfix-10a/*.txt`.

Each correction has regression tests in `tests/integration/test_hotfix_10a.py`: 14 of the
18 fail on de57cfd, and all pass now (see Gates). Everything uses synthetic fixtures only:
- no download, normalization or WRDS access;
- the real holdout was not opened;
- no forecasting model was added, and Phase 11 has not started.

**The owner's local results** (not re-checked here; this workspace has no licensed data):
- reconciliation MATCH; 80,628,011 rows; 78,294,164 normalized quotes;
- coverage 2015-01 to 2025-08; 108 development months opened; 2,247 trading dates;
- 17 missing sessions; no mixed-date row groups; holdout sealed.

## H1: `scripts/real/select.py` shadowed the standard library's `select`

**Cause.** `python scripts/real/<script>.py` puts `scripts/real/` first on `sys.path`.
pandas imports `subprocess`, which imports `selectors`, which imports `select`. That
resolved to the script itself, giving the circular import
`partially initialized module 'selectors' has no attribute 'SelectSelector'`.

This broke **every** script in that folder (`readiness.py` and `research.py` too), not
only `select.py`. That is why `python -P` (which keeps the script folder off `sys.path`)
worked.

**Why CI missed it.** On the Linux interpreters here and in CI, `select` is compiled into
Python (`sys.builtin_module_names`), and built-in modules take precedence over `sys.path`.
On macOS builds `select` is a file in `lib-dynload`, found after the script folder.

**Reproduction.** A launcher (`hotfix-10a/macos_like_launcher.txt`) resolves built-in
standard-library names through `sys.path` first, as macOS does. On de57cfd all three
scripts then fail with the error above. With `select.py` moved aside, they start.

**Correction.**
- The script is renamed `scripts/real/select_models.py`, and the documentation is updated.
  `review-pr13.md` keeps the old name as history, with a note.
- New tests:
  - no file under `scripts/` may be named after a standard-library module;
  - every `scripts/real/*.py` is run as a subprocess with `--help`, exactly as documented
    and without `-P`, both plainly and under the macOS import order;
  - a control test shows that check fails when a folder holds a `select.py`.

## H2: placeholder dividend declaration dates

**Cause.** `normalize_distributions` passed the declaration date straight to the trading
calendar. A 1900-01-01 value raised `CalendarCoverageError` outside the calendar range
2010–2028.

**Investigation.** The IvyDB Reference Manual v5.0 describes the Distribution declaration
date as given "if available". Its Missing Values section covers implied volatilities
(-99.99) and documents **no** missing-value code for dates. 1900-01-01 is therefore an
undocumented placeholder, not a date.

There was also a second defect. If the calendar had covered 1900, the dividend would have
become public at the calendar's first session, **years before its ex-date: lookahead**.
The reproduction shows this with a wider calendar: a dividend public 10,663 days early.

**Correction** (no date is ever invented):
- A declaration date outside the calendar range, or more than 366 days before the ex-date,
  counts as **no declaration date**. The registered rule then applies: the dividend is
  excluded and counted (reasons: *declaration date invalid* or *declaration date
  implausible*), with a local issue line.
- A declaration date after the ex-date is kept, public only from the session after it
  (never earlier), and counted in `flagged`.
- An out-of-range ex-date excludes the row instead of crashing.
- Out-of-range record and payment dates are recorded only, so they become unknown and are
  counted.
- Valid declarations keep their availability exactly: public from the open of the next
  session.
- The supporting-input report (`prepare` prints it) gains `dividends_excluded_by_underlying`
  and `dividends_flagged`.
- `configs/real/protocol.toml` states the rule (**protocol v5**; no experiment had been
  registered).
- **Open:** whether these exclusions matter depends on how many SPY dividends are affected.
  The owner's count decides whether a sensitivity run is needed before reporting (R-8-18).

## H3: the coverage report showed no short month, the quality report 17 missing sessions

**Cause.** The two reports measure different things:
- the normalization manifest's `trade_dates`, which coverage compared with the XNYS
  sessions, counts the distinct dates in the **download**, including dates whose rows
  normalization then excluded entirely;
- the quality report counts sessions with at least one **normalized** quote.

So coverage could only ever show a month short; it could not prove that every session had
quotes. Yet its record called the last month "complete".

**Explanation of the 17.** XNYS has exactly 17 early-close sessions in 2015–2023, and
2,264 = 2,247 + 17 sessions. The approved Phase 4 rule excludes every quote on an
early-close session, because the vendor's quote time is undocumented then. Those sessions
are downloaded (so the manifest counts them) and then have no quotes.

This workspace cannot see the owner's dates. The corrected `quality` step therefore
classifies them on the Mac and stops if any is not an early close. The fixture
reproduction gives the owner's figures exactly: 2,247 sessions with quotes, 17 without,
and no short month.

**Correction:**
- `Coverage` no longer claims completeness. `last_month_complete` is replaced by
  `last_month_short`. The record states downloaded dates against XNYS sessions, and that
  sessions are checked by `quality`.
- Coverage counts the early-close sessions excluded by rule, from the manifest's exclusion
  reasons and the calendar. No quote file is opened.
- The quality report splits sessions without quotes into `early_close` and `unexplained`.
  The `quality` step reconciles them with the coverage manifests, prints
  `sessions without quotes: N = E early-close (excluded by the approved rule) + U unexplained`,
  and **stops if any is unexplained**.

Early-close sessions provide no origins and no scored targets in the evaluation. A target
that falls on one is unquoted and excluded (counted as `excluded_target_not_quoted`).

## Gates

- **Local** (8263f29, the code merged; later commits are this report only): ruff, format
  and mypy --strict clean (188 files); 1332 passed (default), 107 (`-m reference`), 27
  (`-m benchmark`).
- **The hotfix tests:** 18, all passing now. On de57cfd, 14 fail. The 4 that pass there do
  so by design:
  - the three plain-subprocess starts: on Linux `select` is compiled in, so they guard the
    documented command on every platform rather than reproduce the macOS failure, which
    the macOS-order tests do;
  - the control that shows the macOS-order check detects a shadow, which does not depend
    on the repository's code.
- **Genuine CI** on Python 3.12 and 3.13, on the merged head: recorded from the job logs in
  the PR #14 merge comment.
