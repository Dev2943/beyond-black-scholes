# Reconciled roadmap (after Phase 1A/1B; status updated after Phase 7)

**What this reconciles:**
- amopt's Phase 0 roadmap (12 phases);
- Perplexity Part 5 §4 (phases 0–12, the "13-phase roadmap");
- Perplexity Part 1 (phases 0–8, superseded by Part 5);
- the consolidated review's milestone split (1A/1B now, then 1C, then 1D after source
  verification).

The full conflict list is in `docs/phase1ab/01-research-reconciliation.md` §2.

**Principles adopted from Part 5:**
- the validation harness comes before any tuning (D14);
- models run on synthetic data in parallel with data work;
- QuantLib is a reference only (D15);
- the pricing engine is independent of vendors (D17);
- engine integration is export-only until audited (D19).

**Kept from amopt Phase 0:**
- package names (ADR-0002 addendum);
- TOML configs;
- the benchmark lock;
- the stop/go decision always rests with Dev.

**Dependency graph:**

```
P0 → P1A/1B → P1C → P1D → P2 → P2V ─┬─> P4 (data) → P5 (surfaces) ──┐
                                     └─> P6 (dynamic models, synthetic first) → P7 → P8 → P9 → P10
P10 → P11 (Lab export) ; any → P12 (report)
```

| Phase | Content | Prerequisites | Acceptance (summary) | Status |
|---|---|---|---|---|
| 0 | Audit, environment, skeleton, registers | — | CONDITIONAL PASS | done |
| **1A** | European BSM with q: prices, five Greeks, regimes, statuses | 0 | QuantLib + mpmath + FD; conditioning-aware errors | done; audit corrections in Phase 1C patch |
| **1B** | Robust IV: three solvers, statuses, identifiability, bid/ask; Merton benchmark script | 1A | 0 false successes; old bug reproduced and fixed | done; audit corrections in Phase 1C patch |
| **1C** | CRR lattice (European + American), contract-level `Pricer` protocol, Z1–Z5 registered; audit patch for 1A/1B | 1A/1B approved | `docs/phase1c/verification-report.md` | done (conditionally approved; Step 1 corrections in Phase 1D) |
| **1D** | Leisen-Reimer; American FD PDE (θ-scheme, Rannacher, LCP by policy iteration with a checked M-matrix); discrete cash dividends (ADR-0014, FD only); CRR audit corrections. BAW still blocked on its source (B-11) | B-2 (working paper + implementation), B-3 (by policy iteration), B-4, B-5 resolved | PDE, LR and QuantLib FD agree within 1.9e-7; American put benchmark promoted (revision 3) | done (approved, merged in PR #3) (`docs/phase1d/verification-report.md`) |
| **2** | Numerical validation: unified harness (BSM, CRR, LR, PDE, BAW), convergence studies on 176 predefined synthetic cases, PDE time grids (uniform / graded / Forsyth–Vetzal adaptive), boundary validation against an independent integral equation, dividend-jump interpolation choice (PCHIP), seeded synthetic generator, regression baselines; BAW verified and implemented; LS Table 1 verified | 1C–1D | all failing cases listed, none hidden; independence enforced | done (conditionally approved; corrective patches in PR #4, incl. review-2 negative-carry call bound) (`docs/phase2/verification-report.md`) |
| **2V** | Research validation framework: five-timestamp PIT store; walk-forward splits (expanding/rolling, purge, embargo, nested, locked holdout); L1–L9 leakage suite with 13 injected leaks; metrics with separated evaluation tracks and price provenance; date-level DM-HAC, date-block bootstrap, Holm, MDE/power with size/power validation; pre-registration, hash-chained registry, single-use holdout lock | 2 (synthetic data) | every active injected leak caught; nominal size at h ≤ 5 | done (conditionally approved; review-2 corrections in PR #5: holdout persistence, L6 on the training fold, exact metric pooling, lag h − 1; Holm FWER 0.061 not accepted as validated) (`docs/phase2v/verification-report.md`) |
| **4** | Market data: schema `amopt.chain.v1`, provider-independent adapters (Massive, Tradier, Cboe EOD file), five-timestamp PIT bridge, persistent contract ids, quality screening with reasons, OCC-memo corporate actions, dividend schedule vs declaration, Treasury rates and parity carry, XNYS exchange calendar, Parquet store, manifests/fingerprints/licence controls, reproducible quality report, forward collection with health monitoring; Phase 2V integration; matched European-American panel | 2V | synthetic and sample tests pass; real data waits for G0 (provider approval) and G1 (fields checked on the first real response) | **done, awaiting review** (CONDITIONAL PASS; no market data acquired) (`docs/phase4/verification-report.md`) |
| **5** | Surfaces: OptionMetrics (IvyDB US via WRDS) adapter and sample-first acquisition (ADR-0022); American IV with bounds, identifiability, bid-ask intervals and engine-error propagation; de-Americanization as hypothesis H-ARCH-1 (ADR-0023); raw SVI, SVI-JW, SSVI with Gatheral-Jacquier guarantees, finite-grid butterfly/calendar checks, Lemma 5.1 interpolation, penalised/constrained calibration vs flat and quadratic benchmarks (ADR-0024); `SurfaceSnapshot` per exercise style; three registered synthetic studies | 2, 4 (or synthetic) | synthetic recovery within noise; zero grid violations for the arbitrage controls | **done, awaiting review** (CONDITIONAL PASS; corrective review done; no real data processed) (`docs/phase5/verification-report.md`) |
| **6** | Dynamic models under Q: Merton, Heston (Albrecher form), Bates, SSVI local volatility; COS and Gil-Pelaez European pricing; Monte Carlo (exact, full-truncation Euler, QE; antithetics, control variate); LSM; 1D PIDE / local-vol FD with American LCP; calibration with identification diagnostics; four registered synthetic studies (ADR-0025, ADR-0026) | 2; 5 (synthetic) | European methods agree to 1e-8 and with QuantLib; LSM brackets against FD references; QE unbiased within 3 SE; correct models fit inside the band | **done; audit corrections applied** (CONDITIONAL PASS; synthetic only; 2D Heston ADI and LSM dual bound postponed by the owner; cash dividends under every model; no model promoted by EXP-6-SYN-005) (`docs/phase6/verification-report.md`, `docs/phase6/audit-resolution.md`) |
| **7** | Forecasting benchmarks under P, European and American: persistence, frozen IV, sticky strike / moneyness / delta, historical joint simulation, GARCH, PCA, VAR (where stable), HAR-RV (intraday RV only); one repricing engine (Black-Scholes; dividend-aware American tables); two synthetic P-worlds; registered h = 1, 5 (primary) and 20 (provisional); walk-forward with purge and embargo, sealed holdout, L1/L2/L6 checks; DM + Holm (ADR-0027) | 2V, 5, 6 | all benchmarks on the same draws and identical targets; leakage checks pass; holdout untouched | **done on synthetic data; review corrections applied** (CONDITIONAL PASS; protocol v2 after the PR #10 review, replication EXP-7-SYN-R2 with every leakage check passing; the registered `sv` results withdrawn after a leakage-check defect, replaced by a prospectively registered replication with every check passing; no real data) (`docs/phase7/verification-report.md`) |
| 8 | Architecture G (P-dynamics → Q-repricing): LSC state VAR, parameter uncertainty, joint bootstrap, model averaging, Heston-state G; real-data entry point with a registered protocol; product notes | 6, 7 | reproducible under a seed; passes leakage tests | **done on synthetic data; PR #11 corrective review applied** (CONDITIONAL PASS; every leakage check passed in EXP-8 and the registered replication R1; no G method justified by the registered rule; the corrected G-Heston is mostly NUMERICAL (R-8-24); real-data protocol v2 and governed entry point prepared, not run) (`docs/phase8/verification-report.md` §10) |
| 9 | ML and hybrid forecasts after G was evaluated without them (reconciled with the Phase 9 approval): regularized linear and quadratic baselines, histogram GBDT, residual learning on frozen IV repriced by the validated engines, LSC state forecasts drawn jointly with returns, location-scale distributions, a validation-weighted pool; point-in-time features; L1–L9 | 8 | each component has a registered ablation; promotion only by the registered rule | **done on synthetic data, awaiting review** (CONDITIONAL PASS; every leakage check and ML audit passed; no ML method promoted; residual models beat probabilistic persistence but not frozen IV or GARCH; PR #12 audit findings A–E reproduced and corrected; prospective replication EXP-9-SYN-R1 (seed 31) VALID with no ML method promoted; real-data workflow prepared, not run) (`docs/phase9/verification-report.md` §8) |
| 10 | Split by the Phase 10 approval. **10A:** real-data development-period evaluation (2015–2023) with a resumable bounded-memory workflow, validated registrations, the statistical acceptance and model-selection protocol (five tracks; relative 10% threshold with a 0.25 half-spread floor; power and MDE). **10B:** locked-holdout infrastructure (freeze, approval, single opening and evaluation), tested on synthetic fixtures only; the real holdout is 2024-01 to 2025-08 (the download ends in August 2025) | 2V, 8, 9 | report either way; no retuning; the real holdout is opened only with the owner's separate approval | **prepared; PR #13 review findings F1–F6 corrected** (`docs/phase10/verification-report.md` §7); **hotfix after the first real run on the Mac** (`docs/phase10/hotfix-10a.md`: script rename, placeholder dividend dates, coverage reconciliation); **memory hotfix after the first smoke run** (`docs/phase10/memory-hotfix-10a.md`: streaming panel ingestion, smoke prefix, bounded table cache, exact parallel observation, GARCH overflow); **research readiness after the smoke run** (`docs/phase10/readiness-10a.md`: shared resumable observation cache, calibration uncertainty reporting, HAR-RV unavailable on real data, pre-registered SPY dividend sensitivity analysis); **calendar and parallel-execution hotfix** (`docs/phase10/calendar-hotfix-10a.md`: expiries on closed days settled point in time or excluded, calendar preflight, fail-fast observation with heartbeats, memory-safe workers, tested migration of the owner's 44 cached chunks); **H5 fold-audit correction** (`docs/phase10/h5-fold-audit.md`: L5 over every evaluated origin, untestable folds fail explicitly; H5 run INVALID and withdrawn; both horizons re-registered as `REAL-10A-DEV2` under the corrected code; verified migration of the complete cache); **10A complete (owner's report, 2026-12-27):** REAL-10A-DEV2-H1 and -H5 VALID; no advanced model met the promotion criteria; frozen IV stays the benchmark fallback for both styles (`docs/phase10b/phase10a-verification-report.md`, completed 2026-12-28 from the owner's aggregate-only `report_10a.py` output: individual h = 1 improvements over frozen IV of at most 1.94% CRPS, against the registered 10% economic threshold; every candidate worse than frozen IV at h = 5; frozen IV's own 80% coverage 71.5–73.8%, below the registered 75%, disclosed as a benchmark limitation). **10B prepared, not executed:** pre-registered protocol HOLDOUT-10B-v2 (`docs/phase10b/holdout-protocol.md`; v2 corrects audit findings F1–F5 before any registration: zero-curve unit bound, capped power rule and per-horizon HB1 outcomes, secondary analyses S1–S6, development data safeguards, process-exclusive crash-safe lifecycle, `docs/phase10b/corrective-audit.md`), period-level seal, single opening through the unchanged development loaders, synthetic validation (`docs/phase10b/synthetic-validation.md`); the holdout stays sealed until the owner's explicit approval |
| 11 | Trading Lab: versioned export only; options accounting stays in amopt | 10; Lab audit (done in Phase 0) | Lab-side replay is bit-identical | planned |
| 12 | Report and dashboard | any | — | n/a now |

**Data dependencies** (updated after Phase 4):
- Phases 0–2V and 6 need no historical data.
- Phase 4's infrastructure is built and tested without data.

**Gates that must clear before any real-data claim:**
- **G0 (access):** you approve a source (`docs/phase4/providers.md`), and its terms are recorded in
  `data/licences.toml`. Forward collection needs one of options 1–2; history needs option 4
  (UMass WRDS) or option 5.
- **G1 (fields):** the first licensed response is checked against its adapter's mapping (field
  meanings, timestamps, open-interest date). Nothing from that source is used before G1.
- **G3 (European control):** SPX/XSP coverage and licence are confirmed with the chosen source. The
  SPX leg uses the parity forward, so no index-level licence is needed.
- **G4 (power):** the effective sample size required is computed from development-period
  dependence and the MDE (`inference.mde`), with five years of history as a planning target
  only. 1- and 5-day horizons are primary; 20-day is provisional.

**Phase by phase:**
- Phase 5 (surfaces) is done on synthetic chains. Its real-data acceptance needs G0 (WRDS account: approved 2026-12-22; licence entry still `pending`), G1 (the sample pull checked by `scripts/wrds/validate_sample.py`) and G3 (SPX/XSP coverage in IvyDB).
- Phases 7, 8 and 10 need G0, G1 and G4, plus enough forward-collected or historical sessions
  for G4.
- The locked holdout (Phase 10) is defined on a dataset manifest fingerprint
  (`amopt.data.datasets`), so it binds to one data vintage.
- Until the gates clear, every phase runs on synthetic markets, labelled as such.
- **No historical options data is fabricated, and no empirical forecasting performance is
  claimed.**

## Explicit requirement: European–American comparative research (added after Phase 2 review)

The final project must forecast **both European and American option prices and compare their
performance**. This is a requirement of Phases 7 (forecast benchmarks), 8 (Architecture G),
10 (locked-holdout evaluation) and 12 (report and presentation). The comparison must include:

- actual market price against predicted price, for each exercise style;
- European against American exercise, with identical volatility inputs where the comparison
  is about exercise (handover Part 4: "European control");
- early-exercise premiums (model-implied; never presented as observed);
- forecast accuracy by horizon (1, 5, 20 days), by moneyness and by maturity;
- dividend effects (announced dividends only, unless a registered experiment enables forecasts);
- predictive uncertainty (coverage, sharpness, CRPS);
- performance against simple and established benchmarks (frozen IV, sticky strike, sticky
  delta, sticky moneyness, historical simulation).

**Provenance rule**:
- Genuine observed market prices (`observed_market`) are always distinguished from synthetic
  European or American counterfactual prices (`synthetic_counterfactual`), for example a
  European model price for a listed American contract.
- The evaluation framework refuses to pool them (`metrics.combine`), and registrations record
  the provenance.

Phase 2V provides the structure for this (exercise style and provenance on every result, plus
evaluation tracks). No forecasting model is implemented before its phase is approved. Data
needs for the comparison are in `docs/phase2v/data-requirements.md`.

## Product objective (recorded in the Phase 5 corrective review; no frontend work yet)

The end product is a **free, publicly accessible options pricing and forecasting platform**,
not only a research repository. Users should be able to:

1. select actual listed American and European option contracts;
2. compare observed market prices with model-implied fair values;
3. compare American and European pricing under consistent assumptions;
4. forecast future option prices, principally at 1-day and 5-day horizons;
5. inspect predictive intervals and confidence limits;
6. compare classical models, advanced stochastic models and validated forecasting methods;
7. understand Greeks, implied volatility, early-exercise premiums and dividend effects;
8. eventually paper-trade and evaluate strategies through the Predictive Trading Lab
   integration (Phase 11; export only).

**Requirements that follow:**
- **Fair value is not a forecast.** A model price under risk-neutral dynamics (Phases 5–6) is
  shown as theoretical value. A forecast of a future price comes from real-world dynamics
  (Phases 7–8) with a predictive distribution, and its accuracy is measured out of sample. The
  interface must label which one is shown.
- **No assumed superiority.** A more complex model is preferred only when a pre-registered
  out-of-sample study against simple benchmarks (frozen IV, sticky strike / delta / moneyness,
  historical simulation) shows it (Phase 2V governance, Phase 10 holdout). The result is
  reported either way.
- **Data for the public platform** must come from an appropriately licensed live or delayed
  market-data source, or from user-provided inputs. WRDS / OptionMetrics is a historical
  research source under academic terms: its rows are never served by the platform, and
  derived results are published only if the terms allow it (`data/licences.toml`).
- **Observed and counterfactual prices stay labelled**: observed market prices, model fair
  values, de-Americanized European equivalents and synthetic prices are never pooled or shown
  as one another (Phase 2V provenance rule; `SurfaceSnapshot`; `CalPoint.price_kind`).
- **Frontend implementation is out of scope** until the models and the evaluation it would
  display exist (Phase 12).

