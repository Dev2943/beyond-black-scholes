# Risk and open-issue register after Phase 2V

This register is added on top of `docs/phase2/risk-register.md`; that file's deferred items
stay deferred.

| ID | Risk / issue | Evidence | Severity | Action |
|---|---|---|---|---|
| R-2V-01 | Holm FWER 0.061, 95% interval [0.051, 0.072], at T = 500: **not a validated 5% procedure** (review 2 decision) | `inference.md`, v3 and review 2 | Medium | Re-validate on block-resampled real development differentials at the real T before any family-wise claim; no claim from synthetic experiments |
| R-2V-02 | At h = 20 with 500 dates the block bootstrap over-rejects (0.10); DM is 0.067 | v2, v3 | Medium | Prefer DM at h = 20; require ≥ 5 years for 20-day claims (`data-requirements.md`) |
| R-2V-03 | Bootstrap CI coverage is 0.926 against a nominal 0.95 (h = 5, block 3h) | v3 | Low | Report bootstrap intervals as approximate; consider stationary-bootstrap or larger blocks when the real T is known |
| R-2V-04 | The size and power studies use one data-generating process (MA(h − 1) common factor, iid idiosyncratic noise). Real loss differentials may have heavier tails, volatility clustering or cross-underlying dependence | design | Medium | Repeat the size study on block-resampled real development differentials (the `simulated_power` pattern) before any claim |
| R-2V-05 | The leakage suite audits what pipelines report: a pipeline that hides a bypass of the PIT view from its audit trail and whose output does not depend on future data cannot be caught (no leak in effect, but also no audit) | design | Low | Real-data pipelines must read only through `PITView`; code review rule; L1/L2 still catch any bypass that changes outputs |
| R-2V-06 | Holdout protection is local. A consistent rewrite of the registry, lock and hashes is detectable only through git history | `governance.py` docstring | Low (process) | Commit and push the registration and lock before opening; open only from a clean, pushed commit |
| R-2V-07 | Open-interest availability uses the conservative next-open rule; each vendor's actual convention is unknown | handover §3 | Low | Confirm per vendor at the purchase gate |
| R-2V-08 | Vendor revision vintages are unknown for every candidate source | handover §2 | Medium | Label datasets "vintage unknown" when applicable (supported) and restrict claims |
| R-2V-09 | Empirical data access (B-7) is still pending; every Phase 2V result is synthetic | — | High (schedule) | `data-requirements.md` routes A–D; start forward collection if WRDS is not confirmed |
| R-2V-10 | Process: two commits (9727919, d2b040c) misstated that a config edit had been made. The cause was an aborted edit script chained to the commit | `inference.md` | Low (fixed) | Fix recorded in b3cda49. Edits are now verified before every commit, never chained to them |
| R-2V-11 | **Fixed (review 2, finding 1)**: holdout consumption was held in memory; a new guard re-served the holdout and accepted arbitrary dates | reviewer reproduction (dates [3, 4]) | Was high | Consumption persisted in the registry; dates and dataset bound to the definition; nonce key; current-protocol opening; at most one opening per experiment |
| R-2V-12 | **Fixed (review 2, finding 2)**: L6 compared with a rerun on data truncated at the origin, which missed evaluation and purged/embargoed data already published | reviewer reproduction (mean 34.33 vs 1.5) | Was high | L6 requires the training fold; declared fit records must be eligible; a refit on a training-only store must reproduce every parameter; 3 new adversarial leaks |
| R-2V-13 | **Fixed (review 2, finding 3)**: combine averaged RMSE, median and IV metrics by counts | reviewer reproduction (RMSE 5 vs 7.071) | Was medium | Sufficient statistics; the median is refused without observation errors; IV pools on identifiable counts; American IV refused; matched comparisons, missing predictions refused |
| R-2V-14 | DM at h = 1 with the automatic lag was oversized (0.068, interval [0.057, 0.080]) | review 2 analysis | Low (fixed) | Default lag h − 1 at every h (lag 0 at h = 1) |
