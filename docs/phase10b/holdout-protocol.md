# Phase 10B: pre-registered final-holdout protocol (HOLDOUT-10B-v1)

**Status: PREPARED, not executed.** The holdout (2024-01 to the end of the data, expected
2025-08) is sealed. Nothing in this document, its code or its tests has read a holdout
file. Opening the holdout needs the owner's explicit approval, recorded in the registry,
and happens once.

The machine-readable part is `configs/real/holdout-protocol.toml`. Its hash is inside
every holdout registration and its full content inside the freeze manifest, so a change
after the freeze refuses the opening. This document gives the reasoning behind each rule.

## 1. What is being tested, and what is not

The development evaluation (Phase 10A: REAL-10A-DEV2-H1 and -H5, both VALID) promoted no
advanced model. For both exercise styles, the deployed configuration is the **frozen-IV
benchmark fallback**. Frozen IV is a benchmark, not a promoted model, and every report
labels it that way.

The holdout therefore answers three questions, fixed now:

1. **HB1 (primary).** Out of sample, does the deployed configuration (frozen IV) still beat
   the other registered benchmark (probabilistic persistence) on CRPS per half-spread?
   The comparison runs per style (European, American) and horizon (h = 1, 5), as 4 tests
   with Holm over the 4.
2. **HB2 (secondary).** Does the development finding replicate? This compares every
   development candidate (8 models) against both benchmarks, per style and horizon, with
   Holm per horizon. It is a replication check and never a selection.
3. **HB3 (criteria).** Is the deployed configuration calibrated and available? It needs:
   - 80% coverage in [0.75, 0.85];
   - every PIT decile in [0.05, 0.15];
   - numerical and error statuses at most 1% of eligible targets;
   - a lookahead counter of zero.

**HB4 (descriptive)** re-applies the development selection criteria (acceptance protocol
§6) on the holdout, per candidate and condition. A candidate that would pass there is
**not promoted**. Promotion on holdout evidence would make the holdout a second
development set. Any change needs a new prospective registration on data that excludes
this holdout.

**Not tested:** fair-value accuracy, trading profit, or any model not in the development
registration.

## 2. Frozen development selection

`holdout.py draft` rebuilds the selection from the two VALID development runs. It uses the
same `check_selection_runs` and `select` as `select_models.py`, and its output is frozen
into the registration:

- `holdout.deployed`: per style, the deployed method and its kind (`benchmark_fallback`),
  `promoted = false`, and the failed candidates;
- `holdout.selection_report_sha256`: the hash of the selection report;
- `holdout.development_runs`: both experiment IDs and their registration hashes;
- `runtime`: the development methods, draws, benchmark methods, window, test size and
  origin step, all copied unchanged.

The registration is refused if a candidate is not among the development methods, or if
the selection is anything other than what `select` produced. The withdrawn original H5
run and every other experiment record stay in the registry, untouched.

## 3. Period, coverage and the August 2025 boundary

- **Start:** the first XNYS session of 2024-01 (the protocol's `holdout_start`).
- **End:** the last XNYS session of the last month that contains quotes, read from the
  verified acquisition and normalization manifests. It is never assumed. The owner's
  verified coverage says 2025-08. If the manifests disagree, `draft` and `status` report
  it, and nothing is overridden.
- **The empty 2025 partitions** after August are not holdout. They are not opened and
  not evaluated.
- **Short months** are months with fewer trade dates than sessions, net of early closes.
  They are listed in the plan and the report, and never filled.
- **Last h sessions:** an origin is evaluated only if its target session t + h is inside
  the period. The last h sessions have no target. They are counted (`coverage_boundary`)
  and never extrapolated past the data.
- **Development end:** training never uses a holdout target before that target's origin.

## 4. Chronology and leakage

Each holdout fold works as follows:

- Training expands from the first session to the fold's origin, with the development
  purge and an embargo of h (`holdout_walk_forward`).
- Test blocks of 63 sessions start at the first holdout session.
- Every candidate is refitted per fold with its development hyperparameters. Nothing is
  tuned.
- The L1, L2 and L6 leakage checks re-observe altered markets from scratch at two
  registered origins (the 63rd and 252nd holdout sessions). They never use the cache.
- The ML audit runs on every evaluated fold and at those origins.
- Dividends enter only from the session they became public. The SPY declaration rule is
  applied unchanged. Any dividend lost to it inside the holdout gets its own secondary
  family.

## 5. Binding and one-time opening

Before anything opens, every step checks:

1. **Registration.** It is in the hash-chained registry, unchanged (`check_unchanged`).
2. **Freeze manifest.** It is rebuilt from the current checkout and must equal the frozen
   one. That covers models, hyperparameters, ML constants, features, preprocessing
   source, protocol conventions, sample rules, tests, the evaluation protocol, code and
   lock, the development selection and this protocol.
3. **Binding.** It must be identical:
   - code and lock;
   - dataset vintage;
   - holdout months fingerprint;
   - development panel hash;
   - both protocol hashes.
4. **Approval.** The owner's approval must be recorded after the freeze, with a statement
   that names the holdout.

`execute` then logs `holdout_execution_started`, which is the single opening.

**It cannot be reopened.** The seal belongs to the **period**, not to the experiment ID
(`period_id`, from the start, end and months fingerprint). A new experiment ID, a new
lock file, a restart, a new guard object, or another vintage overlapping the same months
is refused once the period is locked or opened (`assert_period_unopened`).

**The same pipeline as development.** The holdout uses the development loaders
(`prepare_panel`, `RealMarket.from_panel`) and observation code **unchanged**. With the
registered protocol they never open a holdout month. The only route to the holdout is
`unsealed_protocol`, an in-memory view of the protocol whose development period runs to the
plan's last session. It is returned only for the live `HoldoutAccess` of this period's
single opening, re-checked against the lock and the registry. A look-alike access object,
a frozen-but-unopened lock, another period's access, or a closed result are all refused
before any holdout month is read. The protocol file and its hash do not change.

The cache-migration digest (`obs_cache.MIGRATE_FROM`) proves byte for byte that every file
outside the declared ones equals the code of the development runs. 10B adds only new files
and an opt-in fold path in `forecast_eval`.

**Failures are preserved.**

| case | what happens |
|---|---|
| a crash | `record_failure` logs it. `resume` continues only under the identical manifest and binding. Otherwise the execution is closed as INCOMPLETE (`close`) and never re-run. |
| a failed mandatory check | The result is recorded as INVALID, with no performance numbers. |
| a VALID result | It is recorded once. A second execution is refused (`HoldoutReuseError`). |
| an abandoned freeze before opening | Allowed with a reason. It is kept as `.abandoned` and logged. The replacement registration is again subject to the period seal. |

Run `holdout.py anchor` to print the registry head and the period's event hashes. Post
them publicly (for example as a PR comment) at the freeze and after the result, so that
any later rewrite of the local registry can be detected.

## 6. Statistics (fixed)

- **Loss:** CRPS per half-spread of the target's quote. It uses matched genuine
  targets only (fallbacks are counted, never scored) and date-level weighting.
- **Test:** two-sided Diebold-Mariano with a rectangular HAC at lag h − 1, α = 0.05.
- **Holm:** applied over HB1 (4 members) and separately per horizon over HB2.
  Untestable members stay in their family with p = 1.
- **Power:** at least 250 effective dates per comparison. Below that, the result is
  flagged **underpowered**. With about 20 months, h = 1 has roughly 400 effective dates.
  h = 5 has about 80 (non-overlapping), so **every h = 5 comparison will be underpowered,
  whatever its outcome**. This was declared before opening, not discovered after.
- **Economic threshold:** at least a 10% relative improvement and at least 0.25
  half-spreads.

**HB1 outcome**, per style:

| outcome | condition |
|---|---|
| SUPPORTED | Holm-rejected with frozen IV better at h = 1, and not rejected in the other direction at h = 5 |
| CONTRADICTED | Holm-rejected with frozen IV worse at h = 1 or at h = 5 |
| NOT ESTABLISHED | anything else |

## 7. Validity and reporting

**VALID** requires every mandatory check to RUN and PASS at both horizons:

- leakage at the two registered origins;
- ML audits;
- complete HB1 and HB2 families;
- selection evidence counters;
- every target inside the coverage;
- the observation cache verified on recomputed sessions.

**INVALID** is recorded with no performance number. **INCOMPLETE** is recorded when an
execution cannot finish under its binding. Every outcome is reported, including
NOT ESTABLISHED, CONTRADICTED, INVALID and INCOMPLETE.

The shareable summary holds aggregates only:

- tests (p, Holm p, effective dates, mean difference);
- HB1 classes;
- HB3 criteria;
- HB4 conditions;
- counts and coverage.

It never holds rows, target dates, prices, identifiers or the registry, and
`assert_shareable` checks it before it is written.

**Platform consequence:** none automatic. The platform keeps frozen IV labelled as a
benchmark. A CONTRADICTED outcome or a calibration failure is published as a limitation,
not acted on by retuning.
