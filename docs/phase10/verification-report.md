# Phase 10 preparation: verification report

**Verdict: PREPARED, awaiting review.** The real-data development workflow (10A), the
statistical acceptance and model-selection protocol, the locked-holdout infrastructure
(10B, tested on synthetic fixtures only) and the platform specification are complete and
tested.
- **No real-market result exists.** The development-period evaluation waits for the owner
  to run, register and authorize it on his Mac.
- **The real holdout is sealed and unopened.**
- No WRDS access, credentials or licensed data were used here.

**Branch:** `phase-10-prep`, from main after PR #12 was merged. **The Phase 10 PR is open
and NOT merged.** Phase 11 has not started.

## 1. Deliverables (approval §9)

| # | deliverable | where |
|---|---|---|
| 1 | PR #12 corrective patch and conditional merge | `docs/phase9/review-pr12.md`; `docs/phase9/verification-report.md` §8; replication EXP-9-SYN-R1 VALID with no ML method promoted; PR #12 merged (f3249a7) |
| 2 | exact Mac commands for verification, reconciliation and processing | `mac-commands.md` §1 (already completed by the owner: 80,628,011 rows, 78,294,164 normalized quotes, 132 months to 2025-08) |
| 3 | validated real-data registration templates and commands | `amopt.validation.real_registration` (drafts validated before writing); `scripts/real/research.py draft / register / authorize`; `docs/real-data/workflow.md` |
| 4 | Phase 10A development-evaluation workflow | `mac-commands.md` §2–§7: quality report, resumable panel, smoke, registration, resumable governed evaluation, selection report |
| 5 | synthetic end-to-end verification of the 10B safeguards | `amopt.validation.holdout_workflow`; `tests/integration/test_phase10b.py` |
| 6 | statistical acceptance and model-selection protocol | `acceptance-protocol.md`; `amopt.validation.model_selection`; `tests/integration/test_phase10a.py` |
| 7 | platform architecture specification | `platform-architecture.md` |
| 8 | roadmap and risk register | `docs/roadmap.md` row 10; `risk-register.md` |
| 9 | genuine remote CI logs | §6 |
| 10 | an open Phase 10 PR and this report | PR #13; §6 |

## 2. Phase 10A: what was built

- **Readiness** (`amopt.data.readiness`, `scripts/real/readiness.py`):
  - the estimate check against the owner's records (approved specification hash; 80,628,011
    rows);
  - a bounded-memory quality and coverage report, vectorized per row group, which never
    opens holdout months.
- **Resumable panel** (`real_data.prepare_panel`): one part per month with a checkpoint
  chain (input hash, settings key, retention state in and out). An interrupted build resumes
  after the last completed month; a changed input invalidates the chain. Tested: an
  interrupted-and-resumed build equals an uninterrupted one.
- **Resumable governed evaluation** (`forecast_eval.evaluate(checkpoint=...)`,
  `real_research.run_registered(resume=...)`): checkpoints per fold under the run's binding.
  A resumption needs an incomplete run directory with the identical binding and is logged.
  Tested: resumed results equal uninterrupted ones; a different binding reuses nothing.
- **Calibration-row cap** (protocol v4): calibration rows come from the 6 nearest expiry
  buckets per underlying. Daily SPXW expiries would otherwise keep thousands of rows per
  session. Decided before any real result, for memory and surface-fit cost.
- **Partial 2025 coverage:** the holdout is 2024-01 to 2025-08 (20 months), from file
  names only (`holdout_months`, `holdout_sessions`). The drafts state it.
- **Model selection** (`model_selection.select`): the acceptance protocol, applied
  mechanically per style, with every condition and value reported.
- **Fixed along the way:** the evaluator summed the per-origin "latest read" diagnostics
  across origins. It now keeps their maximum (`_merge_fails`). In PR #12's outputs the
  value is a sum of non-positive numbers, so its sign, the only thing the audit relies on,
  was already correct.

## 3. Statistical acceptance (summary; full text in `acceptance-protocol.md`)

- Five separate acceptance tracks: three pricing tracks, and forecasting split into
  European and American.
- Selection needs, at h = 1 and h = 5:
  - Holm rejection against both benchmarks;
  - powered comparisons (at least 250 effective dates; MDE at most the economic threshold);
  - an economic improvement of at least the larger of 10% of the better benchmark's CRPS
    and 0.25 half-spreads;
  - availability of at least 95% of frozen IV's targets;
  - at most 1% NUMERICAL or ERROR statuses;
  - 80% coverage in [0.75, 0.85] and PIT deciles in [0.05, 0.15];
  - sign stability in at least 2/3 of years;
  - forecast time at most 20× frozen IV's.
- The Phase 2V limits (Holm FWER 6.1%, DM size about 0.07) are stated.
- Transaction-cost-aware analysis is a separate component.
- Negative findings are reported; the platform then uses the better benchmark.

## 4. Phase 10B: locked holdout (synthetic only)

`holdout_workflow.LockedHoldout` builds on the Phase 2V `HoldoutLock` and `HoldoutGuard`.
The tests (synthetic fixture, 250-day holdout) show:
- holdout rows are inaccessible before opening;
- opening is refused without the owner's recorded approval;
- retuning is refused and logged (a changed GBDT hyperparameter; a changed feature set);
- a protocol amendment after the freeze is refused;
- the lock opens once, rows are served once, and one result is recorded once;
- a tampered lock file is detected;
- the development readers never open holdout months (unreadable placeholder files).

The real holdout is not opened, and its evaluation needs the owner's separate explicit
approval after development-period selection.

## 5. Platform

`platform-architecture.md` specifies:
- provider-independent market-data ports;
- the pricing and forecasting services and the API;
- model eligibility from registered experiments and the holdout;
- caching and latency targets; evaluation history;
- the licensing requirements (WRDS is never a platform feed);
- explicit abstention and labelled fallbacks.

The platform stays useful with benchmarks only. Nothing is deployed.

## 6. Gates, CI and PR

**PR #12** merged (f3249a7) after its corrective gates passed. CI runs 51516652552 and
51516660248 at 1a26c0c showed 1246 / 107 / 27 passed on Python 3.12.3 and 3.13.14. The
evidence is in the PR #12 comment and `docs/phase9/verification-report.md` §8.

**Phase 10 branch at 5259ec8:**
- local gate: ruff, format and mypy --strict clean (186 files); 1268 passed (default), 107
  (`-m reference`), 27 (`-m benchmark`);
- genuine CI, from the job logs:

| run | event | Python | default | reference | benchmark | mypy |
|---|---|---|---|---|---|---|
| 51521690090 | push | 3.12.3 | 1268 passed | 107 | 27 | 186 files clean |
| 51521690090 | push | 3.13.14 | 1268 passed | 107 | 27 | 186 files clean |
| 51521724248 | pull_request | 3.12.3 | 1268 passed | 107 | 27 | 186 files clean |
| 51521724248 | pull_request | 3.13.14 | 1268 passed | 107 | 27 | 186 files clean |

This report is the only later change, and it is documentation only.

**PR #13** (`phase-10-prep` → `main`): **open, NOT merged**, awaiting the owner's review.
