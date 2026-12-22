# Reconciled roadmap (after Phase 1A/1B; status updated after Phase 2)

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
| **2** | Numerical validation: unified harness (BSM, CRR, LR, PDE, BAW), convergence studies on 176 predefined synthetic cases, PDE time grids (uniform / graded / Forsyth–Vetzal adaptive), boundary validation against an independent integral equation, dividend-jump interpolation choice (PCHIP), seeded synthetic generator, regression baselines; BAW verified and implemented; LS Table 1 verified | 1C–1D | all failing cases listed, none hidden; independence enforced | done (conditionally approved; corrective patch in PR #4) (`docs/phase2/verification-report.md`) |
| **2V** | Research validation framework: five-timestamp PIT store; walk-forward splits (expanding/rolling, purge, embargo, nested, locked holdout); L1–L9 leakage suite with 13 injected leaks; metrics with separated evaluation tracks and price provenance; date-level DM-HAC, date-block bootstrap, Holm, MDE/power with size/power validation; pre-registration, hash-chained registry, single-use holdout lock | 2 (synthetic data) | every active injected leak caught; nominal size at h ≤ 5 | **done, awaiting review** (`docs/phase2v/verification-report.md`) |
| 4 | Market data: point-in-time store with five timestamps (event, published, ingested, revised, effective), quality filters, carry, corporate actions, licence controls | 2V; data access for real vendors | synthetic and forward-collected data first; vendor adapters wait for gate G1 | partly built (two clocks); blocked on B-7 for vendor data |
| 5 | Surfaces: de-Americanisation as hypothesis H-ARCH-1, SVI/SSVI with Gatheral-Jacquier constraints, projection, SPX/XSP European control | 2, 4 (or synthetic) | zero violations after projection; synthetic recovery within noise | planned |
| 6 | Dynamic models, European first: Heston, Merton (pricer), Bates; local vol; the American version under each; H-DYN dispersion study | 2; Andersen / COS sources read | per-model Monte Carlo agreement; postpone Bates if Heston and Merton fail | planned |
| 7 | Forecast benchmarks under identical scenarios (frozen IV, sticky variants, historical joint simulation, GARCH; HAR-RV needs intraday data; PCA, VAR) | 2V, 5 | all benchmarks run on the same draws | planned |
| 8 | Architecture G (P-dynamics → Q-repricing) | 6, 7 | reproducible under a seed; passes leakage tests | planned |
| 9 | ML residuals and averaging, only after G is evaluated without them | 8 | each component passes ablation | conditional |
| 10 | Locked-holdout evaluation; five separate acceptance tracks; provisional 10% threshold | 2V, 8 (9) | report either way; no retuning | planned |
| 11 | Trading Lab: versioned export only; options accounting stays in amopt | 10; Lab audit (done in Phase 0) | Lab-side replay is bit-identical | planned |
| 12 | Report and dashboard | any | — | n/a now |

**Data dependencies:**
- Phases 0–2V and 6 need no historical data.
- Phases 4, 5, 7, 8 and 10 need historical or forward-collected chains to make any real-data
  claim. Until then they run on synthetic markets and are labelled as such.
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
