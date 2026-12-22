# Phase 4 verification report: market-data infrastructure

**Verdict: CONDITIONAL PASS.**

The provider-independent infrastructure is complete. Every one of the twelve roadmap items, the
forward-collection pipeline and the Phase 2V integration is implemented and tested, on synthetic
data and on hand-written samples. It is conditional for three reasons:

1. **No market data was acquired.** Every quote source needs an account or a payment, and needs
   your approval (gate G0).
2. **No adapter has been checked against a real response** (gate G1).
3. A few product rules are recorded but not yet verified against the exchange (R-4-03).

Nothing here is evidence about markets.

Branch `phase-4`, based on `phase-2v` (PR #5) and kept separate from PR #4 and PR #5.

## Data actually acquired, kept separate from everything else

| kind | what | where | committed? |
|---|---|---|---|
| **Observed market data** | **none** | (none) | (none) |
| Synthetic | 600 option quotes, 20 underlying snapshots, 8 dividends, 40 rate points (`synthetic_chains`, seed 20260302, 10 sessions from 2026-03-02) | `artifacts/phase4/store` (git-ignored) | only summaries: `docs/phase4/data/synthetic_*` |
| Sample (hand-written) | Massive, Tradier and Cboe EOD fixtures in their documented shapes, values invented | `tests/fixtures/phase4/` | yes (own work, `sample_fixtures`) |

## The twelve items

| # | item | implementation | evidence |
|---|---|---|---|
| 1 | Standardized option-chain and contract schema | `data/schema.py` (six tables; generated column list in `schema.md`) | round trip of every field incl. enums; validation of terms, clocks and corrections (`test_phase4_schema_contracts`, `test_phase4_store`) |
| 2 | Provider-independent ingestion adapters | `data/adapters/protocol.py` (fetch / normalize split, product table, `build_quote`); Massive, Tradier, Cboe EOD file | 12 adapter tests: normalization, the same contract from two providers gives one id, bad rows become issues, credentials checked before any call and kept out of URLs, HTTP status classes |
| 3 | Point-in-time handling of all five timestamps | `AvailabilityPolicy`; `data/pit_bridge.py` mapping table; OI from the next session's open | dividend amount invisible before its declaration; OI across Thanksgiving; corporate action visible when announced, applied when effective; L1-L9 on the market schema |
| 4 | Persistent contract identifiers | `data/contracts.py` (OCC symbology, id from terms, adjustment generations, fungible merge, persistence) | split keeps the id; pre-split terms after the effective date refused; save/load; fungible series share an id |
| 5 | Quote-quality screening with rejection reasons | `data/quality.py` (10 reject, 6 flag reasons, all recorded); `validation/data_quality.py` arbitrage bounds at the underlying bid and ask | each reason triggered; bound check rejects impossible quotes and accepts quotes inside the underlying spread |
| 6 | Corporate actions and contract adjustments | `data/corporate_actions.py` (whole splits by rule; everything else from the OCC memo) | 2:1, 3:1 (OCC precision), 3:2 refused without a memo, reverse split and special dividend with the memo |
| 7 | Dividend announcement and ex-date records | `DividendRow` keeps `schedule_published_ts` and `declaration_ts` apart; `data/dividends.py` | the vendor-field trap reproduced and blocked; forecasts used only when allowed and flagged; declared beats forecast |
| 8 | Rate and carry inputs | `data/carry.py` (Treasury par curve, conversion, interpolation, conservative publication; parity forward; dividend-equivalent yield) | parity recovers D, F, r and q exactly from BSM prices; refuses American; thin or absurd chains reported |
| 9 | Trading calendar (actual exchange calendar, holidays, DST) | `data/calendar.py` on `exchange_calendars` XNYS; product hours | **2026 and 2027 holidays and early closes equal the NYSE-published list**; UTC close moves at both DST changes; options close 16:15 / 13:15; SPXW expiring 16:00 |
| 10 | Parquet storage and efficient queries | `data/store.py` (content-addressed immutable files, partition pruning, column selection, pushed-down filters, dedup, conflicts) | pruning and filters; duplicates skipped; conflicts refused; corrections as new rows; earlier files untouched |
| 11 | Dataset manifests, fingerprints and licensing controls | `data/datasets.py`, `data/licensing.py` (+ provenance), `data/licences.toml` | fingerprint independent of order and file split; tamper detected; written once; licence, provenance and git-path refusals; **holdout lock bound to the manifest fingerprint** |
| 12 | Reproducible data-quality report | `python -m amopt.data.audit` (JSON + Markdown, no wall-clock content, SHA-256 printed) | two runs byte-identical; synthetic banner; the committed synthetic report regenerates identically (`scripts/phase4/synthetic_sample.py`) |

## Forward collection pipeline

`python -m amopt.data.collect run | health`, implemented in `data/collect.py`. Instructions are in
`docs/phase4/collection.md`.

- **Scheduling:** the snapshot is due at 15:45 ET, or 12:45 ET on early-close days; holidays are skipped.
- **Licence gate:** the licence is checked before any fetch.
- **Retries:** transient failures are retried with capped exponential backoff and seeded jitter; permanent ones stop at once.
- **Idempotence:** deterministic snapshot ids, a check of the log, and store deduplication.
- **Missing-data logging:** an empty chain, a missing underlying, more than half of open interest missing, expiries that disappeared before their date, a row-count drop above 30%.
- **Monitoring:** an append-only JSON-lines log, and a GREEN/AMBER/RED health report computed on calendar sessions.
- **Tests:** 8, covering each of these behaviours.

**Not run against any provider**, because none is approved.

## Phase 2V validation integrated

| component | what | evidence |
|---|---|---|
| Folds | `session_folds`: walk-forward folds over exchange sessions | used by the leakage tests below |
| Targets | `contract_targets`: published when the evaluation quote was; missing ones counted, never filled; expired ones excluded; mixed provenance refused | `test_contract_targets` |
| Research store | `research_store`: the Phase 2V `PITStore` built from stored rows | used by the leakage tests below |
| Integration probe | `MidCarryProbe`: **not a model**; it returns origin mids and fits one declared transform, so the leakage suite has something to audit (L6 included) | see the rows below |
| Clean probe | passes L1-L9 | `test_leakage_suite_on_the_market_schema` |
| Target leak | caught by L7 | same test |
| Evaluation-quote leak | caught by L1, L2 and L5 | same test |
| Transform fitted on evaluation-period quotes | caught by L6 | same test |
| Holdout | the lock definition carries the dataset-manifest fingerprint; a changed vintage is refused | `test_holdout_lock_binds_to_the_dataset_manifest` |

## The comparative objective

`validation/comparative.py` provides:
- observed European and American legs, matched by session, tenor and ln(K/F) against each underlying's own forward;
- tenor, moneyness and liquidity buckets;
- carry: the rate, SPX's parity-implied yield, SPY's dividend-equivalent yield and their difference;
- the **model-implied** early-exercise premium (`eep_model`, FD American minus FD European at the matched SPX volatility, with SPY's dividends);
- contract-level future targets with matched origin and evaluation sessions (above).

Pairs are built only from legs of the same provenance; mixing observed and synthetic legs raises.
On synthetic chains the outputs behave as they should:
- 30 of 30 contracts are paired per session;
- `eep_model` is never negative;
- the SPX-implied volatility recovers the generating smile;
- deep in-the-money calls with an ex-date before expiry carry a premium above 1, and out-of-the-money calls almost none.

Synthetic counterfactuals are labelled and are never presented as observations. **No forecasting
model was built or tuned.**

## Gate results

| gate | command | result |
|---|---|---|
| lint | `ruff check .`, `ruff format --check .` | pass |
| types | `mypy` (strict; src + tests) | pass (108 files) |
| default suite | `pytest` | **875 passed**, 34 deselected (includes 82 new Phase 4 tests) |
| reference + benchmark | `pytest -m "reference or benchmark"` | 108 passed |
| regression baseline | `scripts/phase2/make_baseline.py` for the lock change | revision 4: 106 entries, **0 changed**, 0 accuracy regressions |
| layering | `tests/integration/test_layering.py` | pass: `data` imports only `core`; `pricing` touches no vendor or I/O library |
| CI | remote, both interpreters | see the PR description (verified in the job logs) |

## Not done, and why

- **No live collection, and no real response checked against its adapter.** The workspace cannot reach the providers, and none is approved (G0, G1).
- **No ThetaData, Schwab or IBKR adapters.** Their fields were not verified in this session; I did not write adapters to fields I had not read.
- **No Treasury or dividend downloader.** The parsers and records exist; the download has to run on your machine. Treasury's reuse terms are still to confirm.
- **Product rules recorded with `verified=False`** (R-4-03).

## Deliverables

- **Code:** `src/amopt/data/` (schema, contracts, calendar, quality, carry, dividends, corporate_actions, store, datasets, pit_bridge, collect, audit, adapters/) and `src/amopt/validation/` (data_quality, synthetic_chains, market_pipeline, comparative).
- **Documents:**
  - `docs/phase4/providers.md` (investigation and options for approval);
  - `collection.md` (instructions and commands);
  - `licensing-register.md` and `data/licences.toml`;
  - `schema.md` (generated);
  - `risk-register.md`;
  - `data/synthetic_*` (synthetic quality report, manifest and matched-panel summary);
  - ADR-0021;
  - `docs/roadmap.md` (dependencies updated).
- **Scripts:** `scripts/phase4/synthetic_sample.py` and `scripts/phase4/schema_doc.py`.

Phase 5 has not been started.

## Addendum: review 3 correction (European parity grouping)

ChatGPT's audit of PR #6 found that `comparative.match_panel` grouped European chains by expiry
date only. I reproduced it before changing anything: exact BSM chains for SPXW and XSP with one
expiry produced a pooled regression that reported `ok=True` with forward 4859, while the true
forwards were 6008 and 600.8.

**The fix** (`ParityGroup`, `parity_groups`, `parity_fits`, `settlement_utc`): one regression per
compatible group, where a group has a single value of each of the following.
- provenance, dataset and snapshot (with its session);
- underlying, root and contract specification (settlement type, multiplier, deliverable, adjustment);
- expiry and the **actual settlement instant**: standard SPX is AM-settled at the open of the expiry date; SPXW, XSP and ETF options settle at the expiring-series close.

A group holding two quotes for one (strike, right) raises an error instead of overwriting. Each
European control class (underlying, root, AM/PM) is matched and summarised separately, and the
American spot is taken from each quote's own snapshot.

**Regression tests:** `tests/integration/test_phase4_parity_groups.py` (7 tests, on mixed SPX (AM), SPXW (PM) and XSP chains).
- The pooled fit is never a valid estimate.
- Each group recovers its own true forward and discount to 1e-9.
- AM and PM series expiring the same date settle 6.5 hours apart and form different groups.
- Seven kinds of incompatibility each separate the groups.
- Duplicates raise.
- Two snapshots of one instrument are fitted separately.
- `match_panel` tags every pair with its own control.

The default suite now has 882 passed. The synthetic panel summary was regenerated (now per control).
