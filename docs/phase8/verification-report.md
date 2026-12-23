# Phase 8 verification report: Architecture G against simple benchmarks (SYNTHETIC)

**Verdict: CONDITIONAL PASS.** The framework is complete and valid. Every leakage check
passed for every method, the registered experiments ran as registered, and the real-data
entry point is ready. **No Architecture G method is justified** by the registered selection
rule. That is a finding, not a failure of the phase. Conditions are in §8.

> **Synthetic markets only.** Two simulated P-worlds; nothing here is market data. The results
> show what the methods do against known dynamics. They say nothing about real-market
> performance, and no real-market superiority is claimed. No WRDS data was accessed.

**Branch:** `phase-8`, rebased onto main at d90236b (PR #9 and PR #10 merged).

## 1. Deliverables

| # | deliverable | where |
|---|---|---|
| 1 | PR #9 corrective patch and merge | main 693547b; `docs/data/wrds-pipeline.md` §7, `docs/data/verification-report.md` |
| 2 | PR #10 corrective patch and merge | main d90236b; `docs/phase7/review-pr10.md`, `docs/phase7/verification-report.md` §11 |
| 3 | Updated Mac WRDS instructions | `docs/phase5/optionmetrics.md` A–E and recovery |
| 4 | Mathematical specification and source register | `specification.md` (reconciled with the roadmap and ADR-0027); `sources.md` S8-1..S8-10 (seven not read: open verification tasks) |
| 5 | Synthetic implementation | `amopt.forecasting.lsc`, `arch_g` (five G methods), `real_data`; the `engine.rate_at` hook; the evaluator's regime and liquidity strata and per-method timing |
| 6 | Pre-registered experiments and reproducible results | `configs/phase8/EXP-8-SYN-H{1,5,20}.toml`, registered 2026-12-23 10:26:58 UTC before any seed-17 market existed (`registry.jsonl`); `scripts/phase8/experiments.py`; `data/` |
| 7 | Accuracy, availability and runtime benchmarks | `studies.md` (rendered by `scripts/report_v2.py`) |
| 8 | Regression tests and CI | `tests/integration/test_phase8.py` (7); §9 |
| 9 | Risk register and roadmap | `risk-register.md` R-8-01..R-8-15; `docs/roadmap.md` row 8 |
| 10 | Open PR and this report | §9 |

Also delivered: `real-data.md` and `configs/phase8/REAL-8-protocol.toml` (the real-data
protocol, fixed before any real result) and `product-notes.md` (latency, model-selection
criteria, live-data licensing).

## 2. Validity

- **Leakage:** every L1 (future deleted), L2 (future perturbed) and L6 (training-only fit)
  check passed for all twelve configured methods, at origins 600 and 900, at h = 1, 5 and 20,
  in both worlds. No method was untestable.
- **Fits and holdout:** no fit failed on any fold, and no origin or target entered the
  sealed holdout.
- **Benchmark choice:** the strongest validated Phase 7 benchmark was fixed by the
  registered rule from EXP-7-SYN-R2 before registration: **garch**.

## 3. Primary results (CRPS per half-spread, matched genuine targets; Holm over 20)

Negative = the G method is better. Bold = rejected at 5% after Holm.

| G method | `sv` h = 1 vs frozen | vs garch | `sv` h = 5 vs frozen | vs garch | `sticky_strike` h = 1 vs frozen | vs garch | `sticky_strike` h = 5 vs frozen | vs garch |
|---|---|---|---|---|---|---|---|---|
| g_lsc_var | **+0.334** | **+0.441** | **+0.845** | **+1.628** | −0.054 | −0.041 | −0.053 | +0.101 |
| g_lsc_var_pu | **+0.335** | **+0.444** | **+0.857** | **+1.642** | −0.046 | −0.035 | −0.025 | +0.132 |
| g_lsc_boot | **+0.059** | **+0.203** | **+0.310** | **+1.131** | **−0.072** | −0.052 | −0.068 | +0.115 |
| g_mix | **+0.165** | **+0.291** | **+0.457** | **+1.254** | **−0.063** | −0.048 | −0.146 | +0.015 |
| g_heston (European only) | +0.063 | **+0.119** | **+0.705** | **+1.562** | −0.099 | **−0.128** | +0.171 | +0.205 |

At h = 20 (provisional):
- every LSC method is significantly worse than both benchmarks in `sv`;
- nothing is rejected in `sticky_strike`.

The Holm-adjusted p-values, matched sample sizes and effective numbers of dates are in
`studies.md`.

**Selection rule (registered):** a G method must beat BOTH benchmarks at h = 1 AND h = 5 in
BOTH worlds. **No G method qualifies.** The nearest are g_lsc_boot and g_mix, which beat frozen
IV only in `sticky_strike` at h = 1.

## 4. Reading

1. **In the stochastic-volatility world, modelling the joint dynamics of the smile made
   forecasts worse.**
   - Every LSC method loses to frozen IV and to GARCH at both horizons. The two VAR variants
     lose most (+0.33 to +0.34 and +0.85 to +0.86 half-spreads).
   - The unconditional block bootstrap loses least, which suggests that the VAR's
     conditional mean of the smile state adds error.
   - **g_heston** is in its own model family here (its calibrated parameters are κ 3.5,
     θ 0.032, ξ 0.51, ρ −0.67, against the true Q values κ 2.5, θ 0.04). Even so, it is not
     better than frozen IV at h = 1 and is worse at h = 5, so knowing the right family is
     not enough.
2. **In the sticky-strike world the G methods help a little at h = 1**: −0.05 to −0.10
   half-spreads against frozen IV, significant only for the bootstrap and the mixture. G-Heston
   beats GARCH on European targets. Nothing is significant at h = 5.
3. **Calibration is the G methods' one consistent advantage.** Their 95% intervals cover
   92–95%, against 89–93% for frozen IV and GARCH; GARCH under-covers most (0.89–0.91). That
   is a secondary, descriptive finding.
4. **Parameter uncertainty changes nothing measurable.** g_lsc_var_pu against g_lsc_var:
   p 0.74 and 0.84 in `sv`, 0.05 and 0.33 in `sticky_strike`.
   **Model averaging helps against the weaker component:** g_mix beats g_lsc_var in `sv`
   (−0.15 and −0.36), but not the bootstrap.
5. **Regime strata** (descriptive, on the common European sample): g_heston does relatively
   best in the stressed tercile and worst in the calm one in both worlds at h = 5.
   At h = 5, GARCH leads frozen IV in `sv` in every regime.

## 5. Availability and cost

| | genuine coverage | notes |
|---|---|---|
| persistence, persistence_dist | 100% | |
| frozen_iv | 95–98% | missing input where the own IV is not identifiable |
| sticky rules, historical joint, garch | 98.7–99.6% | |
| LSC methods | 99.8–100% | missing input only where the day's LSC state is not identified |
| g_heston | 66–72% | **abstains on every American (ETF) target** (10,000–13,000 per horizon), plus 1,800–4,300 missing inputs where the day's variance filter failed |

**Cost** (`studies.md`):
- Forecasting time is dominated by shared repricing: Black-Scholes and the American tables.
  Building the tables, reported separately, took 7–8 s at h = 1 and 34–36 s at h = 5.
- Per-method forecast time over all origins: 3.7–5.6 s for frozen IV, the sticky rules,
  GARCH and the LSC methods; 8–10 s for historical joint and g_heston. That is at most 2.5
  times frozen IV, within the registered 20× bound.
- Fits: g_heston calibrates once per market, about 18 s, and is cached afterwards. GARCH's
  QMLE takes 17–32 s over all folds. The LSC fits take well under a second.

**Every G method passes the cost criterion.** None passes the accuracy criterion.

## 6. What this means for the platform

Under the registered rule (`product-notes.md` §2), nothing from Phase 8 becomes a displayed
forecast. Frozen IV, against probabilistic persistence, remains the forecast to beat.

The real-data protocol is ready for the question these synthetic worlds cannot answer: whether
real surfaces have predictable joint dynamics that these methods capture.

## 7. Limitations

1. **Synthetic only;** two worlds, one parameter set each, one seed (17).
2. **The common sample is European-only,** because g_heston abstains on American contracts,
   so the strata tables cover the index only. Primary tests use pairwise matched targets, so
   every other comparison includes American contracts.
3. **The liquidity stratum is degenerate on the common sample:** every common target's
   half-spread exceeds the 0.05 threshold. The threshold was fixed before the run and is
   reported as found (R-8-12).
4. **Heston identification:** κ reached its upper bound (15) in the `sticky_strike` world,
   where Heston is misspecified; in `sv`, κ and θ trade off (R-8-03).
5. **Engineering smoke before registration:** the smoke run on a separate market (seed 99,
   400 days) printed performance tables at 04:43 local time, before the registration at
   05:26. The specification, the selection rule and the hypothesis family were written
   earlier (the family generator was written before the smoke ran). The strongest benchmark
   was fixed from R2 by the specification's rule. No hypothesis or threshold was set from the
   smoke's numbers (R-8-14).
6. **Inference limits from Phase 2V:** Holm FWER 6.1%; DM size 0.068 at h = 1; h = 20
   provisional.
7. **Seven of ten sources are unread** (`sources.md`).
8. **Not built:** a Q-model American pricer under stochastic volatility (2D ADI); a distinct
   sticky-delta rule; Merton or Bates states; local-volatility dynamics (specification §6).

## 8. Why CONDITIONAL

- everything is synthetic;
- the evidence is one seed;
- the real-data protocol is prepared but not run (it waits for your processed download and
  your registration);
- seven sources are unread.

A PASS for any forecasting claim needs the registered real-data study and the Phase 10
holdout.

## 9. CI and PR

- **PR #11** (`phase-8` → `main`): open, **not merged**. Phase 9 has not started.
- **Local gate:** ruff, format and mypy --strict clean (170 files); 1190 passed (default), 107
  (`-m reference`), 27 (`-m benchmark`).
- **CI on 6f2f541:** push 51322459151, pull request 51322506556. Both succeeded on Python
  3.12.3 and 3.13.14 with the same counts, read from the job logs.

## 10. PR #11 corrective review (2026-12-23)

Findings A–F were each reproduced on 19c8aeb before fixing (`review-pr11/reproduction-on-19c8aeb.txt`).
Fixes, regression tests and their effect are in `review-pr11.md`.

| | finding | fixed by | regression tests |
|---|---|---|---|
| A | future rates in repricing | the frozen origin curve; `History.rate` refuses later days; explicit `reprice` inputs | `test_a_*` (day-varying rate deleted and perturbed) |
| B | realized future ex-dates | declared / scheduled / forecast / realized dividend dates separated | `test_b_*` (amounts, declaration dates, ex-dates) |
| C | target retrieval | origin, calibration and retention masks; retrieval by contract identity | `test_c_*` |
| D | conventions and time | root, settlement, identity; XNYS session axis; Actual/365 to the AM or PM settlement; observation, publication and origin times; vendor revisions acknowledged | `test_d_*`, `test_phase8.py` |
| E | rate convention, Heston numerics | percent continuous zero rate at maturity; rate-free forward-moneyness table, no filling or extrapolation, all-finite filter, NUMERICAL statuses, a wider variance domain | `test_e_*`, `test_phase8.py` (one assertion changed openly; review §E) |
| F | real-data governance | `real_research.run_registered` (registered runtime and fingerprints, leakage and per-style inference, no overwrite, VALID only if every check passes); a full dry run of the script on the fake WRDS fixtures | `test_f_*` |

**Effect on earlier synthetic results.** Every non-Heston forecast, status and observation is
bit-identical to a clean 19c8aeb checkout on a synthetic market. Phase 7 and the
non-Heston Phase 8 results stand. g_heston's EXP-8 numbers are superseded.

**Replication EXP-8-SYN-R1** (seed 23; registered 16:36:01 UTC before its markets existed;
`studies-r1.md`):
- every leakage check passed;
- no G method meets the selection rule (EXP-8's conclusion holds);
- the corrected g_heston is NUMERICAL on most targets (R-8-24).

**Real data:** still nothing has run on real data. The entry point, the protocol (v2) and
the governance are ready (`real-data.md`).

**Local gate after the corrections:** ruff, format and mypy --strict clean (172 files); 1202
passed (default), 107 (`-m reference`), 27 (`-m benchmark`). CI: see §11.

## 11. CI after the corrective patch

- **CI on ca44566:** push 51406876198, pull request 51406886772. Both succeeded on Python
  3.12.3 and 3.13.14 with the local counts (1202 default, 107 reference, 27 benchmark; mypy
  clean on 172 files), read from the job logs.
- **PR #11** is merged under the owner's conditional approval of 2026-12-23 once these
  conditions hold. Phase 9 starts from the updated main.
