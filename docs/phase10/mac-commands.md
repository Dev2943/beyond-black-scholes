# Phase 10A: exact commands on your Mac (dataset ready → development-period evaluation)

**Status of your data (your report of 2026-12-23):**
- acquisition, deep verification, reconciliation and normalization are complete;
- 80,628,011 rows downloaded, equal to the estimate;
- 79,031,536 raw option quotes; 78,294,164 normalized; 737,372 excluded (99.07% retained);
- 132 monthly partitions, covering January 2015 to August 2025.

Nothing in §1 needs to be repeated, and no further download or normalization is needed.

**One code version for the whole sequence.** A registration binds the exact code, lock
and inputs (`[runtime]`). Run every step below on the **same** checkout. Use the Phase 10
branch until it is merged, because it adds panel and evaluation resumability:

```bash
cd ~/path/to/beyond-black-scholes
git fetch origin
git switch phase-10-prep      # or: main, once Phase 10 is merged
uv sync --frozen --all-extras
export UV_SYSTEM_CERTS=1      # if your network needs it, as for the acquisition
```

If you pull new code after registering, the binding no longer matches and `evaluate`
refuses. Re-run `fingerprints` and `draft`, and register a NEW experiment id (e.g.
`--prefix REAL-10A-DEV2`). The registry keeps the old one.

**The sealed holdout.** The protocol seals every month from 2024-01. Your download covers
it to 2025-08, so the holdout is **2024-01 to 2025-08 (20 months; the last may be
partial)**, not two full years. The development workflow never opens those files. The
drafts state the holdout from the file NAMES only, and Phase 10B freezes these
sessions. The development evaluation uses 2015-01-02 to 2023-12-29.

## 1. Already done (for the record; do not repeat)

```bash
uv run --no-sync python scripts/wrds/optionmetrics_pull.py verify --mode full --deep
uv run --no-sync python scripts/wrds/optionmetrics_pull.py reconcile --mode full
uv run --no-sync python scripts/wrds/optionmetrics_pull.py process --mode full
```

Optional, a quick extra check of the estimate against your records (approved specification
`24f6186f…e7d3`, 80,628,011 rows). It reads one JSON file:

```bash
uv run --no-sync python scripts/real/readiness.py estimate-check
```

## 2. Data quality and coverage report (about 10–20 minutes)

```bash
uv run --no-sync python scripts/real/readiness.py quality
```

The report reads the 108 development months one trading day at a time, with a few columns
only. It lists the 20 holdout months by name without opening them. Per month and root it
gives rows, two-sided quotes, adjusted contracts, non-standard multipliers, unknown
settlement and exercise styles, plus sessions without quotes and the screen reasons.
- private: `data/wrds/reports/local/quality/<stamp>.json`;
- shareable (counts only): `data/wrds/reports/shareable/quality/<stamp>.json`.

## 3. Research panel construction (resumable; bounded memory)

```bash
uv run --no-sync python scripts/real/research.py prepare --zero-unit percent
```

- **Inputs:** spots, dividends, the zero curve (`percent`, as you confirmed) and the SPX
  index yield, read through the validated adapters for 2015–2023 only.
- **Processing:** the 108 development months, one trading day at a time, applying the
  universe, the contract exclusions (adjusted, non-standard multiplier, exercise mismatch,
  unknown settlement) and the publication-time rule.
- **Output:** one part per month, with a checkpoint, under
  `data/wrds/research/real/panel.parquet.parts/`, then the panel
  `data/wrds/research/real/panel.parquet` and `inputs-report.json`.
- **If interrupted,** run the same command again: it reuses every completed month whose
  input, settings and incoming state are unchanged.
- **It prints:** one line per month, the exclusion counts and the supporting-input report
  (dividends kept and excluded by reason, curve sessions, the yield unit check).

## 4. Computational smoke test (no forecast performance)

```bash
uv run --no-sync python scripts/real/research.py smoke --zero-unit percent --sessions 260
```

It fits all 24 implemented methods once on the first 260 sessions: the 10 protocol-v2
benchmarks, 5 Architecture G and 9 Phase 9 ML methods. It prints the fit failures, fit
seconds, peak memory and the market's input report. **No target is scored.** Please
send me its output: it contains no prices.

## 5. Experiment registration (your review and explicit authorization)

```bash
uv run --no-sync python scripts/real/research.py fingerprints --zero-unit percent
uv run --no-sync python scripts/real/research.py draft --zero-unit percent --prefix REAL-10A-DEV
```

`draft` writes `configs/real/drafts/REAL-10A-DEV-H1.toml` and `-H5.toml`, each validated
before it is written:
- 32 primary hypotheses: 8 candidates × 2 benchmarks × 2 styles;
- Holm over the family; the secondary analyses; the economic threshold (the larger of 10%
  of the better benchmark's CRPS and 0.25 half-spreads);
- two leakage-audit origins;
- the binding: code, lock, dataset vintage, panel, inputs and protocol fingerprints.

Review both files. Then:

```bash
uv run --no-sync python scripts/real/research.py register --registration configs/real/drafts/REAL-10A-DEV-H1.toml
uv run --no-sync python scripts/real/research.py register --registration configs/real/drafts/REAL-10A-DEV-H5.toml
uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV-H1 \
    --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV-H1 on 2015-2023"
uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV-H5 \
    --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV-H5 on 2015-2023"
```

The registry is `artifacts/real/registry.jsonl` (private, hash-chained).

## 6. Development-period evaluation (2015–2023; resumable)

```bash
uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV-H1.toml
uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV-H5.toml
```

Before reading any target, each run checks its registration, consistency, your
authorization, the leakage-origin configuration and the binding. It then runs:
- the chronological walk-forward: an expanding window of 756 sessions, quarterly
  (63-session) test blocks and an embargo of h, with every fold refitted;
- the leakage checks at the registered origins;
- the ML audit of every fold;
- the DM tests with Holm over the 32-member family.

Each fold is checkpointed in the run directory. **If interrupted**, resume with:

```bash
uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV-H1.toml \
    --resume data/wrds/reports/local/REAL-10A-DEV-H1/<stamp>
```

Completed folds are reused only under the identical binding, and the resumption is
logged. Expect several hours per horizon; the smoke step's fit seconds give a better
estimate.
- results (private): `data/wrds/reports/local/REAL-10A-DEV-H<h>/<stamp>/results.json`;
- summary (shareable): `data/wrds/reports/shareable/REAL-10A-DEV-H<h>/<stamp>.json`, with
  status and, only if VALID, the aggregate scores and tests.

## 7. Model-selection report

```bash
uv run --no-sync python scripts/real/select.py \
    --h1 data/wrds/reports/local/REAL-10A-DEV-H1/<stamp> \
    --h5 data/wrds/reports/local/REAL-10A-DEV-H5/<stamp>
```

This applies `docs/phase10/acceptance-protocol.md` separately to European and American
contracts. The criteria are statistical, power (MDE), economic, availability, reliability,
calibration, stability and cost. A negative finding is a valid outcome: the platform then
uses the better benchmark.

## What to send me

Only files under `data/wrds/reports/shareable/` (quality, run summaries, selection) and
the printed smoke summary. **The holdout (Phase 10B) stays sealed**: opening it needs your
separate explicit approval after model selection, and it is evaluated once.
