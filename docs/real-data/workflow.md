# Real-data research workflow (local, on the owner's Mac)

One workflow for every real-data experiment from the PR #12 corrections on. It replaces the
separate Phase 8 and Phase 9 entry points, whose paths and instructions disagreed (PR #12
audit C). **Nothing in this repository connects to WRDS, reads a password, or redistributes
licensed data.** The sealed 2024–2025 holdout is never read by this workflow.

Entry point: `scripts/real/research.py`.
- Protocol: `configs/real/protocol.toml` (v5).
- Registry: `artifacts/real/registry.jsonl` (private, git-ignored).
- Generated drafts: `configs/real/drafts/` (private, git-ignored).
- Private outputs (git-ignored):
  - panel: `data/wrds/research/real/panel.parquet` and `inputs-report.json`;
  - per-run results: `data/wrds/reports/local/<experiment>/<stamp>/results.json`.
- Shareable aggregates: `data/wrds/reports/shareable/<experiment>/<stamp>.json`, checked by
  `assert_shareable`.

The full-download verification, reconciliation and processing steps are in
`docs/phase10/mac-commands.md` (Phase 10A).

Memory and runtime (Phase 10A memory hotfix, `docs/phase10/memory-hotfix-10a.md`): the panel
is read in bounded memory; `smoke` loads only its sessions; `smoke` and `evaluate` observe
sessions in parallel (`--workers N`; identical results; default CPU cores − 2, at most 6,
within 60% of memory) and print time-stamped progress.

Research readiness (Phase 10A, `docs/phase10/readiness-10a.md`):
- `observe` builds the shared observation cache once, for every horizon and resumption.
  Its chunks are atomic and checksummed, bound to the code, lock, vintage and input
  fingerprints, and resumable. `evaluate` loads it, verifies two sessions against a fresh
  computation and records both; the leakage checks never read it.
- HAR-RV is unavailable on real data: there is no intraday realized-variance series, and
  none is fabricated.
- `draft` pre-registers the SPY dividend sensitivity analysis when dividends are lost.
- Calibration reports unidentified parameters instead of NaN correlations.

Calendar and parallel-execution hotfix (Phase 10A, `docs/phase10/calendar-hotfix-10a.md`):
- **Calendar preflight:** `smoke`, `observe` and `evaluate` first classify every expiry of
  the panel. 2018-12-05 settles by its published rule, point in time; any other expiry on
  a closed day is excluded and reported, never shifted.
- **Fail fast:** a worker's exception stops parallel observation at once. Finished chunks
  are kept, and a heartbeat comes every minute.
- **Workers:** the default count is memory-safe, computed from the loaded market.
- **Migration:** `observe --migrate-from <dir>` carries a 523c56a cache's chunks over after
  checking them.

Run every command from the clone's top folder. Relative paths (`--registration`,
`--resume`, the selection run directories) are taken from the current folder.

## Steps

```bash
# 0. the data's coverage from the verified manifests (no quote file opened)
uv run --no-sync python scripts/real/readiness.py coverage
# 1. the research panel (bounded memory: one trading day at a time; holdout months never opened)
uv run --no-sync python scripts/real/research.py prepare --zero-unit percent
# 2. computational smoke test: fits EVERY implemented method (the protocol-v2 benchmarks, all
#    Architecture G methods and all Phase 9 ML methods) once on the first 260 sessions;
#    prints availability, failures, fit seconds and peak memory; scores no target
uv run --no-sync python scripts/real/research.py smoke --zero-unit percent
# 3. the binding (code, lock, dataset vintage, panel/inputs/protocol fingerprints)
uv run --no-sync python scripts/real/research.py fingerprints --zero-unit percent
# 3b. the shared observation cache (once; rerun to resume; --status; --repair)
uv run --no-sync python scripts/real/research.py observe --zero-unit percent
# 4. validated registration drafts, H1 and H5 (complete: every hypothesis and comparison;
#    plus the pre-registered SPY dividend sensitivity section when dividends are lost)
uv run --no-sync python scripts/real/research.py draft --zero-unit percent --prefix REAL-10A-DEV
#    -> configs/real/drafts/REAL-10A-DEV-H1.toml and -H5.toml (NOT registered)
# 5. review the drafts; then register each (refused unless consistent)
uv run --no-sync python scripts/real/research.py register --registration configs/real/drafts/REAL-10A-DEV-H1.toml
# 6. the owner's explicit authorization of the reviewed file (records its sha256)
uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV-H1 \
    --registration configs/real/drafts/REAL-10A-DEV-H1.toml \
    --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV-H1 on 2015-2023"
# 7. the governed evaluation (add --resume <run directory> to resume an interrupted run)
uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
    --registration configs/real/drafts/REAL-10A-DEV-H1.toml
# 8. model selection from the h = 1 and h = 5 runs (inputs checked first)
uv run --no-sync python scripts/real/select_models.py --h1 <h1 run directory> --h5 <h5 run directory>
```

## What the drafts contain

`amopt.validation.real_registration.draft` writes, for each horizon:
- `price_provenance = "observed_market"`, the only real-data value the validator accepts;
- every primary hypothesis: candidate × benchmark × exercise style. By default there are 8
  candidates (GARCH, historical joint, sticky strike, sticky moneyness, g_lsc_boot, the two
  Phase 9 residual models, ridge direct), 2 benchmarks (probabilistic persistence, frozen
  IV) and both styles, so 32 hypotheses. Each has a structured `[[runtime.comparisons]]`
  entry, and they form the Holm family;
- the secondary analyses: calibration, availability, point accuracy, the transaction-cost
  component and cost;
- inference settings by horizon (HAC lag h − 1; bootstrap block max(3h, 5));
- the registered economic-relevance threshold (`docs/phase10/acceptance-protocol.md`);
- `[runtime]`: methods, horizon, styles, draws, benchmark-id mapping, code and lock
  hashes, dataset vintage, and the fingerprints of the panel, inputs and protocol;
- `[runtime.real]`: initial window 756, test size 63, origin step 1, and two leakage-audit
  origins inside the evaluation period.

A draft is written only if `validate_runtime` and `check_leakage_origins` accept it. The
other implemented models remain available: add them to `DraftConfig.candidates`.

## What `evaluate` refuses (before reading any target)

- an unregistered or changed registration;
- a registration that `validate_runtime` rejects:
  - duplicate or missing hypotheses;
  - comparisons without a hypothesis;
  - unsupported methods;
  - a benchmark that disagrees with its id;
  - styles or horizons that disagree with the registration;
- `price_provenance` other than `observed_market`;
- no owner authorization of the CURRENT registration: the authorization must name its
  sha256 and come after its latest registration or amendment;
- fewer than two distinct leakage origins, or an origin outside the evaluation period;
- any difference in code, lock, vintage, seeds or input fingerprints;
- a repeated run without a re-run reason (each run writes a new directory).

## When a run is VALID

**Every mandatory check must have run and passed:**
- L1/L2/L6 leakage at every registered origin;
- the ML audit at those origins and on every evaluated fold, with runtime access evidence;
- a complete inference family of the registered size, where an untestable comparison stays
  in it with p = 1;
- the selection evidence: every method's `forecast_ms` and `lookahead` counters, persisted
  in `results.json` with the horizon and the rows;
- with the cache: `observations_verified` (every chunk checked; two sessions recomputed
  and identical);
- with a sensitivity section: `sensitivity_as_registered` (the inputs still lose exactly
  the registered dividends).

Otherwise the run is INVALID. Its shareable summary names the checks that did not run or
failed and carries no performance number.

## Conventions (through the validated adapters; PR #12 audit D)

| input | rule |
|---|---|
| spot | `normalize_security_prices`: official close; a negative close is the bid/ask average, used as the mid only when low/high carry the bid and ask, otherwise no spot that session (no origin; counted) |
| dividends | `normalize_distributions`: declared USD cash dividends (regular and special), public from the open of the session after the declaration date. Excluded and counted: cancelled, projected, non-cash (corporate-action review), approx flag, non-USD, no declaration date, ex-date not a session |
| zero curve | `normalize_zero_curve` with the owner-confirmed unit `percent`; continuously compounded, Actual/365; the origin's curve is frozen for scenarios |
| index yield | `normalize_vendor_analytics`; unit checked from the values, stop if unclear |
| contracts | persistent `contract_id`; AM/PM settlement kept apart; excluded and counted: adjusted contracts (non-standard deliverable), multipliers other than 100, an exercise style disagreeing with the protocol, unknown settlement |
| availability | quotes published after the origin (the next session's open) are excluded and counted |

The earlier Phase 8 convention, "a dividend without a declaration date is known from its
ex-date", contradicted the approved adapter rule (exclude it) and was removed. The ex-date
forecaster still projects regular quarterly ex-dates from the ex-dates known at the origin.
