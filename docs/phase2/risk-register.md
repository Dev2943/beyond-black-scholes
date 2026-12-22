# Risk and open-issue register after Phase 2

This supersedes the status columns of `docs/phase1d/risk-register.md` for the items listed.
Blockers are in `docs/phase2/sources.md`.

## New in Phase 2

| ID | Risk / issue | Evidence | Severity | Proposed action |
|---|---|---|---|---|
| R-2-01 | FD accuracy at fixed `space_steps` degrades as σ√T grows. With σ√T ≥ 1.4 and 1600 nodes the price error reaches 3.9e-2 (still converging at second order) | harness H-2 | Medium (usage) | Phase 2V: let FDConfig size the grid by `log_step`, or scale nodes with σ√T; document in the API |
| R-2-02 | Policy iteration reaches its iteration cap on near-exact ties (deep ITM American call, r = q = 0) | harness H-8, p37 | **Decided (review)**: the status is retained and the criteria are unchanged. Where exercise is provably never optimal, an analytic identity with provenance is used (ADR-0018 §3); the LCP path still reports NOT_CONVERGED | Closed |
| R-2-03 | Uniform CN-R4 time error converges at order ≈ 1.25 for American options | time-stepping T-1, T-2 | **Decided (review)**: `time_grid="auto"` → graded for American contracts without cash dividends at ≥ 200 steps; explicit uniform kept for historical work (ADR-0018 §4) | Closed |
| R-2-04 | Adaptive steps with cash dividends: second order, but with a ~14× larger error constant; cause not isolated | time-stepping T-5 | Low (opt-in feature) | Investigate the post-jump restart (dt0, Rannacher placement) before recommending adaptive with dividends |
| R-2-05 | Double-continuation boundaries (r < q < 0 call) are checked only against a finer grid of the same method; there is no independent reference | boundary.md §3 | Low | Extend the integral-equation reference to the two-boundary case, or find a published table |
| R-2-06 | Five LS Table 1 rows (σ = 0.4, T = 2) are not reproduced within rounding: the printed FD values exceed two agreeing lattices by 1.2–5.8e-3 | sources.md S-3 | Low (registered as provisional; values unchanged) | Phase 2V: an independent Bermudan PDE (exercise only at the dates) as a third method |
| R-2-07 | Sub-grid boundary uncertainty is conservative (bands 3–30× wider than the realised error) | boundary.md §3 | Low | Calibrate the estimator against the integral-equation reference if sharper bands are needed |
| R-2-08 | Lattice Greeks near the free boundary (deep ITM American put) miss the Greek tolerance at 1600 steps | harness H-5, p04 | Low | Use the PDE for Greeks near the boundary, or smoothed lattices (out of scope) |
| R-2-09 | The integral-equation reference rests on a standard representation whose papers were not obtained (L-IE) | sources.md | Low | Obtain Kim (1990) or Carr–Jarrow–Myneni (1992) to close the citation; the numerics are checked |
| R-2-12 | **Fixed (Phase 2 patch)**: the generator screen assumed fully paid cash dividends; puts were wrongly rejected as BELOW_BOUND (reviewer reproduction S = K = 20, D = 15) | review of e91bf96 | Was medium | Capped-dividend screening and model bounds, upper-bound screen, natural-versus-injected labels (ADR-0018 §1); 11 regression cases |
| R-2-13 | **Fixed (Phase 2 patch)**: failed or non-finite secondary engines (LR) could enter a truth or harness reference unchecked | review of e91bf96 | Was medium | Status and finiteness checks; failures recorded, never used (ADR-0018 §2) |
| R-2-14 | **Fixed (review 2, finding 4)**: the American call screening upper bound S was invalid for q < 0 | reviewer reproduction S = 100, K = 1, q = −0.1 | Was medium | Upper bound S·max(1, e^{−qT}); unchanged for q ≥ 0 (ADR-0018 amendment) |
| R-2-11 | Synthetic chains are bit-reproducible only on the same machine. Across machines they are reproducible to 1e-9 absolute (noise-level fields differ) | CI run on 63d579f; baseline revision 2 | Low | Keep the absolute-rounded hash; never compare exact hashes across machines |
| R-2-10 | The regression baseline fails CI whenever `uv.lock` changes (by design) | ADR-0017 | Process | Regenerate with `make_baseline.py --reason` in the same pull request as a dependency change |

## Carried over (status after Phase 2)

| ID | Item | Status |
|---|---|---|
| B-2 | LR 1996 journal version | Open, non-blocking |
| B-7 | WRDS / OptionMetrics access | Open; needed from Phase 4. Not needed for Phase 2 or 2V |
| B-11 | BAW source | **Resolved** |
| B-12 | LS Table 1 transcription | **Resolved** (R-2-06 is new) |
| Phase 1D negative-price handling | ROUNDING_NEGATIVE / NUMERICAL_FAILURE classification | In force; dividend-jump undershoot removed by the PCHIP default (ADR-0016) |

## Deferred (documented, not blocking Phase 2V; per review of e91bf96)

- B-2, Leisen–Reimer 1996 journal verification.
- R-2-06, the five provisional LS Table 1 rows.
- R-2-05, an independent reference for the negative-rate double-continuation boundary.
- R-2-01, grid sizing for long-maturity, high-volatility contracts.
- Further pricing-engine performance work.
