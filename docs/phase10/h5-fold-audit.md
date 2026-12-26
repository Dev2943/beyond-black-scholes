# Phase 10A: H5 fold-audit correction

**Your report (2026-12-26).** Both development-period evaluations ran on 8596ba7. H1 was
VALID; H5 was INVALID. Every mandatory H5 check ran, and all passed except `ml_fold_audit`.
Folds 20, 21 and 23 of the 24 audited failed L5 with `no_targets_at_origin`. No H5
performance result was examined, and none was examined for this correction.

## 1. The defect, reproduced on 8596ba7

`forecast_eval.evaluate` audited each fold's ML fit once, and decided control L5 (no
contract listed after the origin) from the targets of the fold's FIRST test origin only,
`f.test[0]`. That had two consequences:

1. **False failure (your H5 run).** If the first origin had no eligible target, L5 failed
   with `no_targets_at_origin`, although the fold's other origins were testable. A session
   with no two-sided quote does that: the 17 early-close sessions of 2015–2023 have no
   quotes by the approved rule. Fold boundaries that fall on such a session are
   plausible, but this was not checked against your data, which this session cannot read.
   §4 has a preview that checks it on your Mac before any run.
2. **Missed violations (latent).** A target listed after a LATER origin of a fold was never
   examined. The audit could pass a fold with a genuine future-listing leak.

Both were reproduced on unmodified 8596ba7 before the fix:
[`h5-fold-audit/reproduction-on-8596ba7.txt`](h5-fold-audit/reproduction-on-8596ba7.txt).
On the old code, the later-origin leak's fold reads `'all_pass': True`.

## 2. The correction

`amopt.validation.ml_audit.ml_fold_audit` replaces the first-origin check inside
`evaluate`:

- **Every evaluated origin.** L5 is decided over the eligible forecast targets of every
  origin the fold actually forecasts (`f.test[::origin_step]`), from the same
  `forecast_eval.universe` the forecasts use (`fold_listing`).
- **Empty origins are recorded, not failed.** An origin with no eligible target is listed
  in the fold's evidence (`l5.empty_origins`). A target listed after its own origin is a
  violation at whichever origin it appears (`l5.violations`), and an empty first origin
  cannot hide one.
- **A wholly untestable fold fails.** If no evaluated origin of a fold has any eligible
  target, L5 cannot be tested. The fold fails with
  `fold_untestable:no_eligible_target_at_any_evaluated_origin` (status `untestable`, kept
  apart from `leak`). The run is then INVALID, matching the registrations' failure
  criterion ("a mandatory check did not run, failed or was untestable").
- **Every other control is unchanged.** L3, L4, L7, L8 and L9 still come from the fold's
  fit diagnostics. L8 is checked against the fold's first evaluated origin, the strictest
  choice, as before. `ml_audit` itself (one origin, used for the registered leakage-audit
  origins) is unchanged. So are the L1/L2/L6 leakage checks, the inference (DM, Holm over
  the registered family), the thresholds and the selection protocol.
- **The run requires the new evidence.** `ml_fold_audit` counts as RUN only if every fold
  has its per-origin L5 evidence. An audit in the old format cannot make a run VALID.

The fold audit in `results.json` now lists every fold, plus `untestable_folds`,
`leak_folds` and the number of empty origins (session indices only, in the private local
file). The shareable summary is unchanged.

**Regression tests.** `tests/integration/test_h5_fold_audit.py` covers:
- an empty first origin with later eligible origins;
- several empty origins, the first among them;
- a wholly empty fold;
- a genuine leak at a later origin, at the first origin, and behind an empty first origin;
- the audit functions themselves (fast unit tests).

`tests/integration/test_h5_governance.py` covers the withdrawal, the re-registration check,
the preview, the evidence requirement and the migration.

## 3. The governed re-run

**Both horizons must be re-registered and re-evaluated.** The reasons:

- A registration binds the code fingerprint (`runtime_spec.code_sha256`, over every `.py`
  under `src/` and `scripts/`). The correction changes it, from `2331dff2…` (8596ba7) to
  this code's, so `evaluate` refuses both existing registrations.
- Model selection (`check_selection_runs`) requires the H1 and H5 runs to share code. The
  VALID H1 run on 8596ba7 cannot be paired with an H5 run on the corrected code.

The procedure follows the one already documented for a code change
(`docs/phase10/mac-commands.md` §0): a **new experiment prefix**, `REAL-10A-DEV2`, rather
than amendments. The original experiments stay exactly as recorded:

- `REAL-10A-DEV-H5`: its run stays recorded as INVALID, and a `withdrawal` entry is
  appended to the registry. `check_selection_runs` refuses a withdrawn run.
- `REAL-10A-DEV-H1`: its VALID run stays on record. It is superseded, not withdrawn: it was
  valid under its code, and it can never be paired with a run on other code.

**What may differ.** `scripts/real/rerun.py compare` checks that each new draft equals the
old experiment's current registration in every field except `experiment_id` and
`runtime.code_sha256`. That covers hypotheses, methods, splits, inference, thresholds, seeds,
inputs, the holdout statement and the sensitivity analysis. Since the forecasting and
evaluation code are unchanged, the H1 re-run computes the same forecasts as the original
H1 run. Only its fold-audit record gains the per-origin evidence.

**The observation cache is preserved and migrated.** The cache key includes the code
fingerprint, so the corrected code looks for a new cache directory. The 392 MiB cache built
on 8596ba7 is carried over by the existing checked migration (`obs_cache.migrate`), with
a new source entry for 8596ba7. That entry does not use the 523c56a entry's calendar
refusals: 8596ba7 already applied today's calendar rules. Instead it proves three things:

- every code file except the five this correction changes is byte-identical to 8596ba7's
  (a digest, `code_sha256_except`, also pinned by a test);
- the cached quotes, masks and spots equal the market's;
- one session per chunk, re-observed with the corrected code, is bitwise identical.

The chunks are copied byte for byte; the old directory is not touched. Then every load
checks every chunk's sha256, and every run re-verifies two sessions from scratch.

Files changed: `src/amopt/validation/{ml_audit,forecast_eval,real_research,obs_cache}.py`
and the new `scripts/real/rerun.py`. Observation, pricing, calendar, market construction,
forecasting methods, registration drafting and the research CLI are unchanged.

## 4. Exact commands on your Mac

Run everything from the clone's top folder, on one checkout, after this PR is merged.
Nothing below downloads data, rebuilds the panel, opens a run's results or reads the
holdout.

### 4.1 Update

```bash
cd ~/beyond-black-scholes-wrds
git status --short             # must print nothing
git fetch origin
git switch main
git pull --ff-only origin main
uv sync --locked --all-groups
export UV_SYSTEM_CERTS=1       # if your network needs it
```

### 4.2 Withdraw the H5 run (registry only)

```bash
uv run --no-sync python scripts/real/rerun.py runs --experiment REAL-10A-DEV-H5
```

This prints the recorded runs (directory, status) from the registry. Copy the `run_dir`
stamp of the INVALID run, then:

```bash
uv run --no-sync python scripts/real/rerun.py withdraw --experiment REAL-10A-DEV-H5 \
    --run-dir data/wrds/reports/local/REAL-10A-DEV-H5/<stamp> \
    --name "Dev Golakiya" \
    --reason "INVALID on 8596ba7: ml_fold_audit checked L5 only at each fold's first origin (H5 fold-audit defect); withdrawn"
```

### 4.3 Migrate the observation cache

```bash
uv run --no-sync python scripts/real/research.py observe --zero-unit percent --status
```

`other_directories` should list your 8596ba7 cache with `"code": "2331dff2c555"`,
`"chunks": 114`, `"complete": true` and `"migratable_code": true`. Note its `dir` (24
characters), then:

```bash
caffeinate -i uv run --no-sync python scripts/real/research.py observe --zero-unit percent \
    --migrate-from <dir>
```

It prints `migration: 114 chunks intact and structurally identical; re-observing 114
sessions`, then `migration: 114 chunks carried into …`. After that it prints the usual
`observation cache complete: 2,264 sessions … (0 chunks computed, 114 reused …); sessions
[…] verified identical`. **Send me those lines** (counts only). Re-observing 114 sessions
takes minutes, not hours. The new directory takes about 392 MiB more disk; keep the old one
until both re-runs are VALID.

- If it stops with `… differs from 2331dff2c555… in more than the files the migration was
  written for`, or `not one this code can migrate from`, your checkout is not this PR's
  main. Send me the line; do not rebuild yet.
- Re-running the same command after an interruption reports `migration … already done` and
  continues.

### 4.4 New drafts and the faithfulness check

```bash
uv run --no-sync python scripts/real/research.py fingerprints --zero-unit percent
uv run --no-sync python scripts/real/research.py draft --zero-unit percent --prefix REAL-10A-DEV2
uv run --no-sync python scripts/real/rerun.py compare --old-experiment REAL-10A-DEV-H1 \
    --registration configs/real/drafts/REAL-10A-DEV2-H1.toml
uv run --no-sync python scripts/real/rerun.py compare --old-experiment REAL-10A-DEV-H5 \
    --registration configs/real/drafts/REAL-10A-DEV2-H5.toml
```

Each `compare` must print `… equals the current registration of … in every field except the
experiment id and the code fingerprint`. If either stops, send me its field list and do not
register.

### 4.5 Fold-audit preview (no forecast, no outcome)

```bash
uv run --no-sync python scripts/real/rerun.py preview --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV2-H5.toml
uv run --no-sync python scripts/real/rerun.py preview --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV2-H1.toml
```

Each prints, per fold, the evaluated origins, those with eligible targets, the empty ones,
the targets checked and any violations. These are counts from the origins' quotes only:
nothing is fitted or scored. Expect `"untestable_folds": []` and `"leak_folds": []`, with a
few empty origins at H5 (folds 20, 21 and 23 among them). **Send me both outputs.** If either
list is not empty, it ends with a WARNING: stop there, before registering.

### 4.6 Register, authorize, evaluate

```bash
uv run --no-sync python scripts/real/research.py register --registration configs/real/drafts/REAL-10A-DEV2-H1.toml
uv run --no-sync python scripts/real/research.py register --registration configs/real/drafts/REAL-10A-DEV2-H5.toml
uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV2-H1 \
    --registration configs/real/drafts/REAL-10A-DEV2-H1.toml \
    --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV2-H1 on 2015-2023 under the corrected fold audit"
uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV2-H5 \
    --registration configs/real/drafts/REAL-10A-DEV2-H5.toml \
    --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV2-H5 on 2015-2023 under the corrected fold audit"
caffeinate -i uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV2-H1.toml
caffeinate -i uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV2-H5.toml
```

Run the two evaluations one after the other. Each is new, so no `--rerun-reason` is needed,
and each resumes with `--resume` as in `mac-commands.md` §7. **Send me each run's status
line and its `checks_ran` / `checks_passed`** from the shareable summary
`data/wrds/reports/shareable/REAL-10A-DEV2-H<h>/<stamp>.json`. Model selection
(`mac-commands.md` §8) then uses the two `REAL-10A-DEV2` run directories.

## 5. Verification

- The defect reproduced on 8596ba7 first.
- Local, Python 3.12: ruff (lint and format), mypy (strict) and the default test suite;
  results in the PR.
- The new tests, including the slow end-to-end scenarios, passed.
- CI on Python 3.12 and 3.13: see the PR.
