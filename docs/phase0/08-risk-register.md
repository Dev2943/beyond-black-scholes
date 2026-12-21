# Risk and unresolved-issues register

| # | Issue | Type | Impact | Mitigation / next action | Owner | Status |
|---|---|---|---|---|---|---|
| 1 | Perplexity research documents, corrections, blueprint and ChatGPT reviews have **not been provided** | Input | Can't reconcile their 13-phase roadmap, reproduce 11.6617, or check their formulas | Supply the documents; Phase 0 roadmap marked "pending reconciliation" | Dev | Open |
| 2 | Leisen-Reimer Peizer-Pratt constants not verified against the published paper | Math | A wrong constant silently degrades convergence | Get the 1996 PDF via the UMass library; implementation blocked until then | Dev → Claude | Open |
| 3 | PSOR convergence theory assumes symmetry; the BS operator isn't symmetric | Math | Possible non-convergence or wrong stopping | Cite the non-symmetric M-matrix result or symmetrise; cross-check with Brennan-Schwartz and penalty methods | Claude | Open |
| 4 | Rannacher start-up step count not verified | Math | Γ oscillation or lost order | Read Rannacher (1984) or a verified secondary source before Phase 2 | Claude | Open |
| 5 | Discrete-dividend model choice (escrowed vs jump) not made | Math/ADR | Different prices and IVs; inconsistent surfaces | ADR in Phase 2, before any real-data pricing | Dev + Claude | Open |
| 6 | European surface doesn't identify American dynamics (correction 10) | Research design | Hidden model risk in Architecture G | Every American price names its dynamic model; compare at least two | Claude | Recorded |
| 7 | WRDS/OptionMetrics access pending; retention after graduation unknown | Data | Phases 6–10 on real data may be impossible | Branch A first; ask the WRDS questions in 07-data-register.md | Dev | Open |
| 8 | Forward-collected data source and its terms not chosen | Data/legal | Short real-data window unavailable | Choose a source whose terms permit storage; register it before collecting | Dev | Open |
| 9 | Options-panel inference: cross-sectional and serial dependence (correction 12) | Statistics | Overstated significance | Clustered/HAC errors by date and contract, block bootstrap, Diebold-Mariano with HAC; specify in the Phase 6 ADR | Claude | Planned |
| 10 | Holdout contamination (correction 11) | Research integrity | Invalid out-of-sample claims | Holdout dates fixed in config with `holdout_locked`; holdout evaluated once; access logged in the manifest | Both | Planned |
| 11 | Trading Lab cannot account for options | Integration | Option P&L in the Lab would be wrong | Option P&L stays in amopt; Lab gets only underlying-level signals | Claude | Decided |
| 12 | Lab README overstates (C++23 is conditional; Eigen must be installed first) | Documentation | Reviewer confusion | Optional README fix in the Lab, with your approval | Dev | Open |
| 13 | bsm-pricer README and the explainer page say every Greek is FD-checked; theta and rho aren't | Documentation | Inaccurate public claim | Add the two FD tests or fix the wording (small PR, with your approval) | Dev | Open |
| 14 | bsm-pricer IV small-premium bug is public | Correctness | Wrong IVs for deep-OTM/short-dated options | Fix in bsm-pricer separately or note it in its README (with your approval) | Dev | Open |
| 15 | Cross-platform numerical reproducibility not established | Reproducibility | Results may differ in the last bits across OS/BLAS | ADR-0005 scope; manifests record versions; compare to tolerances | Claude | Recorded |
| 16 | amopt repo not yet on GitHub, so CI is unexercised | Process | CI config untested remotely | Create the repo (public or private: your decision, ADR-0006) and push | Dev | Open |
| 17 | 2-core workspace | Performance | Slow convergence studies | Profile before any C++/Numba (implementation principle); mark long studies `slow` | Claude | Recorded |
