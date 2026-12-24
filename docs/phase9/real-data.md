# Phase 9 real-data workflow (prepared, not run on real data)

> **Superseded (PR #12 audit C, 2026-12-24).** The real-data commands, paths and
> registration instructions on this page are replaced by `docs/real-data/workflow.md`
> (`scripts/real/research.py`; registry `artifacts/real/registry.jsonl`; reports under
> `data/wrds/reports/{local,shareable}/<experiment>/`). The page is kept as the Phase 9 record.


**Nothing here has run on real data.** No WRDS connection was made and no licensed data was
read. The workflow reuses the governed Phase 8 entry point (`docs/phase8/real-data.md`).
Phase 9 adds the ML methods to it, and an ML audit that every registered run must pass.

## 1. Synthetic dry run (done)

`scripts/phase9/experiments.py --smoke` runs the full Phase 9 code on two 420-day synthetic
markets (seed 98, registered experiments untouched). It prints no performance number.
Result on 2026-12-23 (2-core cloud workspace):

| item | sv | sticky_strike |
|---|---|---|
| L1/L2/L6 leakage checks, h = 1, 5, 20 | pass | pass |
| ML audit L3, L4, L5, L7, L8, L9, h = 1, 5, 20 | pass | pass |
| ML fit failures | none | none |
| generation / evaluation (all horizons) | 717 s / 220 s | 685 s / 254 s |
| total ML fit time per method over all folds, h = 1 | 0.1–7.4 s | 0.1–3.7 s |
| peak resident memory | 0.39 GiB | 0.40 GiB |

## 2. Compute and storage estimates for the real panel (to be measured)

These figures are **estimates** scaled from the dry run. The real smoke step (§3) measures
them before any evaluation.

| quantity | basis | estimate |
|---|---|---|
| sessions, 2015 to the validation end | XNYS calendar | about 2,260 |
| origin targets per session | protocol (3 expiries × 9 strikes × 2 underlyings) | about 54 |
| ML training rows in the last fold | sessions × targets | about 120,000 |
| feature matrix, last fold | 120,000 × 36 × 8 bytes | about 35 MB |
| GBDT bin matrix | 120,000 × about 60 columns × 1 byte | about 7 MB |
| one GBDT fit at 120,000 rows | dry run 2–3 s at about 7,000 rows; linear in rows | 30–60 s |
| GBDT fits per registered horizon | (2,260 − 756) / 63 ≈ 24 folds × 5 GBDT-based methods | about 120, so 1–2 h per horizon |
| peak memory | observations, American tables (R-8-05) and the above | 2–4 GiB (well inside 16 GiB) |
| private panel | about 150,000–250,000 rows of Parquet | tens of MB |
| private per-target results | rows × methods, JSON | a few hundred MB per run |
| shareable aggregates | availability, scores, tests | under 1 MB |

## 3. Small real-data smoke test (owner, local)

```bash
uv run --no-sync python scripts/phase8/real_data_research.py prepare
uv run --no-sync python scripts/phase8/real_data_research.py smoke --sessions 260
```

`smoke` fits the benchmarks, the G methods and every Phase 9 ML method on the first 260
sessions. It reports availability, failures, fit seconds and peak memory. **No target is
scored**, so no real-market outcome is examined.

## 4. Fully registered historical workflow

1. `fingerprints`: the sha256 of the panel, its inputs and the protocol.
2. Write `configs/phase9/REAL-9-H1.toml` (and H5): copy `EXP-9-SYN-H1.toml` and set:
   - `evaluation_track = "future_forecast"` and `price_provenance = "observed_market"`;
   - no synthetic disclaimer;
   - the initial window (756) and test size (63) of the real protocol;
   - a `[real_data]` section, for example:

   ```toml
   [real_data]
   horizon = 1
   n_draws = 200
   initial_window = 756
   test_size = 63
   origin_step = 1
   methods = ["persistence", "persistence_dist", "frozen_iv", "garch", "g_lsc_boot",
              "ml_direct_ridge", "ml_direct_quad", "ml_direct_gbdt", "ml_direct_gbdt_c",
              "ml_direct_gbdt_noscale", "ml_resid_ridge", "ml_resid_gbdt", "ml_state_ridge",
              "ml_ens"]
   leakage_origins = ["2019-06-03", "2021-06-01"]
   pairs = [["ml_direct_ridge", "persistence_dist"], ["ml_direct_ridge", "frozen_iv"]]  # ... all 21
   styles = ["all", "european", "american"]
   panel_sha256 = "<from fingerprints>"
   inputs_sha256 = "<from fingerprints>"
   protocol_sha256 = "<from fingerprints>"
   ```
3. Register it. Then run:
   `evaluate --registration configs/phase9/REAL-9-H1.toml`.
   `run_registered` checks the registration, the runtime and the fingerprints. It runs the
   evaluation, the L1/L2/L6 checks, **the ML audit**, and DM/Holm for all targets and per
   style. A run is VALID only if every leakage check and the ML audit pass. It never
   overwrites a run.
4. **Aggregate-only outputs:** only `data/wrds/reports/shareable/phase9/` (checked by
   `assert_shareable`) may leave the Mac. Per-target rows, the panel and raw data stay
   private.

## 5. On real data, unlike synthetic

- **Volume and open interest exist.** The two optional features (`log_volume`,
  `log_open_interest`) are not used in the first registration. Adding them needs the L3
  rule on `oi_date` and a new registration.
- **Vendor IV and Greeks exist in IvyDB.** They are never features (L9). Our own inversion
  is used.
- **The 2024–2025 holdout stays sealed** (Phase 10, with the owner's approval).
