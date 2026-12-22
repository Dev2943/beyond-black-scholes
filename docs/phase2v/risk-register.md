# Risk and open-issue register after Phase 2V

This register is added on top of `docs/phase2/risk-register.md`; that file's deferred items
stay deferred.

| ID | Risk / issue | Evidence | Severity | Action |
|---|---|---|---|---|
| R-2V-01 | Holm FWER about 0.061 at T = 500 with the confirmed DM policy. It marginally fails the 0.05 + 2 s.e. bound, because component tests run at about 0.055 | `inference.md`, v3 | Medium | Real-data protocol: use a longer sample (≥ 5 years) or accept and state the realised FWER; re-run the size study at the actual T |
| R-2V-02 | At h = 20 with 500 dates the block bootstrap over-rejects (0.10); DM is 0.067 | v2, v3 | Medium | Prefer DM at h = 20; require ≥ 5 years for 20-day claims (`data-requirements.md`) |
| R-2V-03 | Bootstrap CI coverage is 0.926 against a nominal 0.95 (h = 5, block 3h) | v3 | Low | Report bootstrap intervals as approximate; consider stationary-bootstrap or larger blocks when the real T is known |
| R-2V-04 | The size and power studies use one data-generating process (MA(h − 1) common factor, iid idiosyncratic noise). Real loss differentials may have heavier tails, volatility clustering or cross-underlying dependence | design | Medium | Repeat the size study on block-resampled real development differentials (the `simulated_power` pattern) before any claim |
| R-2V-05 | The leakage suite audits what pipelines report: a pipeline that hides a bypass of the PIT view from its audit trail and whose output does not depend on future data cannot be caught (no leak in effect, but also no audit) | design | Low | Real-data pipelines must read only through `PITView`; code review rule; L1/L2 still catch any bypass that changes outputs |
| R-2V-06 | Holdout protection is local. A consistent rewrite of the registry, lock and hashes is detectable only through git history | `governance.py` docstring | Low (process) | Commit and push the registration and lock before opening; open only from a clean, pushed commit |
| R-2V-07 | Open-interest availability uses the conservative next-open rule; each vendor's actual convention is unknown | handover §3 | Low | Confirm per vendor at the purchase gate |
| R-2V-08 | Vendor revision vintages are unknown for every candidate source | handover §2 | Medium | Label datasets "vintage unknown" when applicable (supported) and restrict claims |
| R-2V-09 | Empirical data access (B-7) is still pending; every Phase 2V result is synthetic | — | High (schedule) | `data-requirements.md` routes A–D; start forward collection if WRDS is not confirmed |
| R-2V-10 | Process: two commits (9727919, d2b040c) misstated that a config edit had been made. The cause was an aborted edit script chained to the commit | `inference.md` | Low (fixed) | Fix recorded in b3cda49. Edits are now verified before every commit, never chained to them |
