# Refined implementation roadmap (Task 0.7)

**Reconciliation status:** Perplexity's 13-phase roadmap was **not provided** with the Phase 0 instructions, so this plan was built from the master instructions and the twelve corrections. When the document arrives, each of its phases will be mapped to the phases below and every difference recorded here.

**Ordering principle.** Correctness on synthetic data first; real data only after access is confirmed; every advanced model must beat a simpler one on a pre-registered metric before the next layer is built on it. **Stop/go decisions are yours**; a "stop" is a valid research outcome, not a failure.

---

### Phase 1: European foundations and lattices (synthetic only)
* **Prerequisites:** Phase 0 approved; Leisen-Reimer constants verified against the published paper (register R4). If that slips, ship CRR first and keep LR blocked.
* **Math:** R1, R2, R3, R4 at status `V-SRC`/`V-NUM`.
* **Deliverables:** `pricing/bsm.py` (vectorised price and Greeks with q, explicit theta convention); a robust IV solver (normalised-price, "not identifiable" result); `pricing/lattice.py` (CRR, LR, Richardson extrapolation, American early exercise, continuous yield).
* **Verification:** `make check`; convergence-order study (`pytest -m slow`) fitting log-error vs log-n.
* **Independent benchmarks:** the 50-digit closed form; old `bsm-pricer` as an oracle in its valid range; QuantLib engines; American put S=36/K=40 promoted to `independently_reproduced` only when amopt's own LR/CRR + Richardson agree with QuantLib FD.
* **Acceptance:** all five Greeks finite-difference-tested; IV round trip on premiums down to 1e-300 relative; CRR order ≈ 1 and LR (odd n) order ≈ 2 for Europeans, measured; no universal tolerance.
* **Stop/go:** go to Phase 2 when the American put agrees across ≥ 2 independent methods to a tolerance set by their observed convergence.
* **Risks:** LR source verification (register R4); p ∉ (0, 1) for extreme parameters.

### Phase 2: American finite differences and discrete dividends
* **Prerequisites:** Phase 1; ADR on the discrete-dividend model (escrowed vs jump; R8).
* **Math:** R5, R6 (with the non-symmetry question resolved), R7 (step count verified), R8.
* **Deliverables:** log-space Crank-Nicolson with Rannacher start-up; LCP solvers (PSOR, Brennan-Schwartz, penalty) cross-checked; free-boundary extraction; dividend jump conditions.
* **Verification:** separate space and time refinement studies; Γ smoothness tests; solver agreement.
* **Benchmarks:** Phase 1 trees with the same dividend model; QuantLib FD with matching conventions.
* **Acceptance:** PDE and tree agree within the combined discretisation error estimates; free boundary monotone; zero-dividend limits recovered.
* **Stop/go:** go once American prices are trustworthy for BSM dynamics with dividends.
* **Risks:** PSOR convergence; dividend-date handling at grid boundaries.

### Phase 3: European stochastic models (correction 8, part 1)
* **Prerequisites:** Phase 1 (Phase 2 not required).
* **Math:** Merton (R9) verified against the paper; Heston and Bates checked against their sources (R10).
* **Deliverables:** Merton series; characteristic-function pricing (Heston, Merton, optionally Bates) with a numerically stable formulation; Monte Carlo engines as independent checks; synthetic parameter-recovery experiments.
* **Benchmarks:** reproduce or reject Perplexity's 11.6617 by series, transform and Monte Carlo.
* **Acceptance:** three methods agree per model within stated errors; parameter recovery reported with identifiability limits (synthetic parameter recovery and in-sample calibration are reported separately).
* **Stop/go:** carry a model forward only if it fits synthetic and branch-A surfaces materially better than BSM-with-term-structure on held-out strikes.

### Phase 4: Volatility surfaces
* **Prerequisites:** Phases 1–3; dividend ADR; a decision on de-Americanisation (R2 open question).
* **Deliverables:** surface construction from quotes; parametric fits (e.g. SVI/SSVI, sources to verify); arbitrage **diagnostics** on finite grids, explicitly labelled as not proving global absence of arbitrage (correction 5).
* **Acceptance:** held-out cross-sectional pricing error (leave strikes/maturities out) reported against simple interpolation baselines.
* **Stop/go:** decide which surface representation feeds Architecture G.

### Phase 5: American pricing under stochastic dynamics (conditional; correction 8, part 2)
* **Prerequisites:** Phase 3 showed a model worth carrying; Phase 2 solvers.
* **Deliverables, one model per task:** Merton American by PIDE (or lattice with jumps); Heston American by 2-D PDE or least-squares Monte Carlo with dual upper bounds; Bates only if both prior tasks succeed.
* **Acceptance:** per-model convergence studies; lower/upper bound gaps for Monte Carlo; correction 10's model naming in every output.
* **Stop/go:** skip a model whose European version didn't earn its place in Phase 3.

### Phase 6: Market Data Engine on real data (gated by data access)
* **Prerequisites:** a branch-A source chosen and registered, and/or WRDS approval with licence terms recorded (data register).
* **Deliverables:** adapters implementing `VendorAdapter`; a point-in-time store (Parquet/DuckDB, added to the lock here); data-quality reports; dividends with both clocks.
* **Acceptance:** `visible_at` correctness on real records; licence checks pass; nothing licensed in git.
* **Stop/go:** without real data, Phases 7–10 run on synthetic markets only and are reported as such.

### Phase 7: Forecasting baselines
* **Deliverables:** strong simple benchmarks: random walk for prices and IV surfaces; HAR-RV and GARCH-family models for realized volatility; IV-surface factor models; carry. Proper scoring rules for probabilistic forecasts.
* **Inference (correction 12):** errors clustered by date and contract, block bootstrap, HAC Diebold-Mariano; the specification is fixed in an ADR before any results are seen.
* **Acceptance:** baselines reproducible from manifests; the holdout is never touched.

### Phase 8: Architecture G
* **Deliverables:** P-measure joint scenarios that **explicitly use the realized-volatility forecasts** (correction 6), mapped to risk-neutral dynamics consistent with the chosen pricing model; American repricing under each scenario; predictive distributions; an ML model as an **independent** forecasting benchmark, not only a residual corrector (correction 7); model averaging only if justified out of sample.
* **Acceptance:** each component's contribution measured by ablation against Phase 7 baselines.
* **Stop/go:** if Architecture G does not beat the baselines, that negative result is reported and Phases 9–10 use the best baseline.

### Phase 9: Hedging effectiveness
* **Deliverables:** delta and delta-vega hedging under competing models, with transaction costs; hedging-error distributions.
* **Acceptance:** model differences tested with dependence-aware inference.

### Phase 10: Cost-adjusted simulated trading and the single holdout evaluation
* **Deliverables:** realistic execution assumptions (spreads, sizes, fees); simulated P&L only, no real-money trading; **one** pre-registered evaluation on the locked holdout (correction 11).
* **Acceptance:** every reported number traceable to a manifest.

### Phase 11: Predictive Trading Lab integration
* **Deliverables:** versioned signal export in `amopt.integration`; a small loader app in the Lab repo calling `StoredPredictionSource::add` (**needs your approval**: new code in that repo, engine untouched).
* **Acceptance:** replay of an exported file is bit-identical across two runs in the Lab.

### Phase 12: Write-up and reproducibility package
Report, figures from public or synthetic data only (licence checks), and a reproduction guide.

**Cross-cutting:** performance work (Numba, then C++) only after profiling identifies a bottleneck that blocks a phase; same-platform determinism re-checked after every dependency upgrade.
