# Phase 10B: exact commands on your Mac

Every command runs from the clone's top folder (`~/beyond-black-scholes-wrds`). Steps 1–2
read only the development results and the manifests. **No step before §6 reads a holdout
file.** §6 needs your explicit approval and opens the holdout once.

The protocol is `docs/phase10b/holdout-protocol.md`. Read it before §4: once frozen, it can
no longer change for this period.

## 0. Code version

```bash
cd ~/beyond-black-scholes-wrds
git status --short          # must print nothing (data/ and artifacts/ are git-ignored)
git fetch origin
```

- **For §1 (the 10A aggregate report) only**, you may use the PR branch before it is
  merged. The report reads nothing new and changes nothing:
  ```bash
  git switch phase-10b-holdout-prep && git pull --ff-only origin phase-10b-holdout-prep
  uv sync --locked --all-groups
  ```
- **For §2 onwards**, use `main` after you have approved and merged the Phase 10B PR. The
  registration binds the exact code, so every later step must run on that same commit:
  ```bash
  git switch main && git pull --ff-only origin main
  uv sync --locked --all-groups
  git rev-parse --short HEAD   # note it; every later step must print the same
  ```

If your network needs it, run `export UV_SYSTEM_CERTS=1` as before.

## 1. Phase 10A aggregate verification report (aggregates only; minutes)

```bash
ls data/wrds/reports/local/REAL-10A-DEV2-H1/ data/wrds/reports/local/REAL-10A-DEV2-H5/
uv run --no-sync python scripts/real/report_10a.py \
    --h1 data/wrds/reports/local/REAL-10A-DEV2-H1/<stamp-of-the-VALID-h1-run> \
    --h5 data/wrds/reports/local/REAL-10A-DEV2-H5/<stamp-of-the-VALID-h5-run>
```

It applies the same checks as `select_models.py`: the runs must be VALID, current,
authorized and consistent. It then writes
`data/wrds/reports/shareable/report-10a/<stamp>.json`, which contains only:

- per-method matched CRPS;
- every DM test with its MDE;
- calibration;
- availability and fallback counts;
- lookahead and time counters;
- folds, empty origins and excluded targets;
- per-candidate pass/fail by condition;
- the SPY dividend sensitivity tests;
- power under both rules for every test (the development rule and the holdout's capped
  rule), with a count of the tests where they differ;
- the absolute error of the median and the losses beyond one half-spread (Phase 10A S3/S4),
  computed from the recorded rows.

The file is checked by `assert_shareable`. **Send me that file**, and I will complete the
10A report's numerical sections from it.

## 2. Status and draft (manifests only)

```bash
uv run --no-sync python scripts/real/holdout.py status
uv run --no-sync python scripts/real/holdout.py draft --experiment REAL-10B-HOLDOUT \
    --zero-unit percent \
    --h1 data/wrds/reports/local/REAL-10A-DEV2-H1/<stamp-of-the-VALID-h1-run> \
    --h5 data/wrds/reports/local/REAL-10A-DEV2-H5/<stamp-of-the-VALID-h5-run>
```

`--zero-unit percent` is required. Any other unit stops at once.

**`status`** prints:

- the plan from the verified manifests: first and last session, number of sessions,
  months, short months;
- the period state (expected: `sealed`);
- every holdout event already recorded.

Check that the months run from 2024-01 to 2025-08 (20 months). If they do not, stop and
send me the printed `plan` and `months` lines.

**`draft`** first runs the **checks before the opening**. They read manifests and
development data only:

- the last month against 2025-08;
- the development panel and protocol against the VALID runs' hashes;
- the development supporting inputs, rebuilt with the percent unit, against the VALID
  runs' `inputs_sha256`. This takes a few minutes.

If one fails, it prints `STOP` and writes nothing. If only the last month differs, check
the manifests and re-run with `--coverage-differs`. The plan follows the manifests.

Then it rebuilds the development selection and writes two private files:

- `configs/real/drafts/REAL-10B-HOLDOUT.toml`;
- its freeze manifest, under `artifacts/real/holdout/`.

It prints a short summary. Check that:

- the deployed configuration is `frozen_iv (benchmark_fallback)` for both styles;
- HB1 has 4 members;
- HB2 has 32 members per horizon;
- `zero_curve_unit` is `percent`, and `before_opening_checks` is `passed`.

Send me the printed summary. It holds counts and hashes only.

## 3. Register (your review)

Read the draft. Then:

```bash
REG=configs/real/drafts/REAL-10B-HOLDOUT.toml
uv run --no-sync python scripts/real/holdout.py register --registration $REG
```

## 4. Freeze (seals the period for every experiment ID)

```bash
uv run --no-sync python scripts/real/holdout.py freeze --registration $REG
uv run --no-sync python scripts/real/holdout.py anchor --registration $REG
```

`freeze` rebuilds the manifest from this checkout and refuses if anything changed since the
draft. Then the period is locked: no other experiment ID, vintage or restart can touch it.

Send me the `anchor` output (hashes only). I will post it on the PR as a public timestamp
of the freeze.

To change something before the opening, retire the freeze with a reason. The abandoned
freeze is kept and logged:

```bash
uv run --no-sync python scripts/real/holdout.py abandon --registration $REG \
    --name "Dev Golakiya" --reason "<at least 20 characters: why>"
```

Then draft and register a NEW experiment ID. It is again checked against the period seal.
Ask me before doing this.

## 5. Approval (your explicit decision)

```bash
uv run --no-sync python scripts/real/holdout.py approve --registration $REG \
    --name "Dev Golakiya" \
    --statement "I approve the single opening of the Phase 10B holdout under REAL-10B-HOLDOUT"
```

The statement must name the holdout.

## 6. Execution: THE SINGLE OPENING (hours; resumable)

Plug the Mac in and keep it awake:

```bash
caffeinate -i uv run --no-sync python scripts/real/holdout.py execute \
    --registration $REG --zero-unit percent
```

Before opening, it checks:

- the registration;
- the rebuilt freeze manifest;
- the binding (code, lock, vintage, holdout months, development panel, both protocols, the
  percent unit);
- the checks before the opening again (a few minutes);
- your approval.

It then logs the opening and does the following:

1. Builds the holdout panel `data/wrds/research/real/holdout/panel.parquet`, covering 2015
   to the last holdout session, with the **unchanged** development loaders. It uses the
   same inputs and estimated index yield as development. This takes about as long as your
   §3 panel build in Phase 10A, plus about 20%.
2. **Validates the new data before any observation.** The calendar preflight of the
   holdout panel must not stop. The market must exclude exactly the preflight's rows. Its
   holdout sessions must equal the plan's. A failure stops here, and the stop is recorded.
3. Builds a new observation cache `data/wrds/research/real/observations-holdout/`. The
   inputs differ from development, so nothing is migrated. This takes about as long as
   your §5b build, plus about 20%.
4. Evaluates h = 1 and h = 5 fold by fold, then the hypotheses and the secondary analyses
   S1–S6. Each fold is checkpointed.

**Run only one holdout command at a time.** While `execute` runs, it holds an exclusive lock
on the registry. Any other holdout command, in another Terminal window or on the same
registry, prints `STOP: another process is running a holdout step` and does nothing. If the
Mac sleeps or the process is killed, the lock is released and you can resume.

It writes:

- private results: `data/wrds/reports/local/holdout/REAL-10B-HOLDOUT/<stamp>/results.json`;
- the shareable summary: `data/wrds/reports/shareable/holdout/REAL-10B-HOLDOUT-<stamp>.json`.

The result is recorded once in the registry.

**If it stops**, the failure is recorded and the command prints the exact `resume` line:

```bash
caffeinate -i uv run --no-sync python scripts/real/holdout.py resume \
    --registration $REG --zero-unit percent \
    --exec-dir data/wrds/reports/local/holdout/REAL-10B-HOLDOUT/<stamp>
```

Resuming works only on the same commit, settings, data and unit. Resuming a finished
execution is refused. If resuming is impossible, close the execution as INCOMPLETE. It is
preserved and never re-run. The same applies if the opening itself was interrupted before
the execution started:

```bash
uv run --no-sync python scripts/real/holdout.py close --registration $REG \
    --name "Dev Golakiya" --reason "<why it cannot finish>"
```

## 7. After the result

```bash
uv run --no-sync python scripts/real/holdout.py anchor --registration $REG
```

Send me:

- the shareable summary;
- the `anchor` output;
- any `STOP` line.

Never send the drafts, the registry, the lock, the holdout panel, the observation caches or
anything under `data/wrds/reports/local/`.

## If the registry reports an interrupted write

`TamperError: the registry's last entry is incomplete (an interrupted write)` means the
Mac lost power or crashed during an append. Nothing more is recorded until it is resolved.
**Do not edit the file.** Send me the message and your latest `anchor` output. The fix is
to compare the file against the published anchor hashes, by hand, and keep a record of
what was done. Nothing is repaired automatically.
