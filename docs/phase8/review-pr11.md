# PR #11 corrective review (Phase 8): findings, reproductions, fixes

Review received 2026-12-23 (owner's "Phase 8 Corrective Review and Phase 9 Approval", §1),
against PR #11 at 19c8aeb (CI run 51324257628). Each finding was reproduced on 19c8aeb
before it was fixed; the evidence is in `review-pr11/reproduction-on-19c8aeb.txt`. Regression
tests are in `tests/integration/test_pr11_review.py` unless stated otherwise.

**Nothing here touched real data.** Every result is synthetic. No WRDS connection was made.

## Summary

| | finding | reproduced on 19c8aeb | fix | regression tests |
|---|---|---|---|---|
| A | future interest rates in repricing | yes: IndexError reading day t + h from a truncated market | the origin's curve, frozen, at each target's maturity; repricing takes its rate explicitly | `test_a_*`: day-varying rate, future rates removed (L1) and perturbed (L2) |
| B | future realized ex-dividend dates | yes: L1 and L2 FAIL at origin 134 | announced, published-schedule and forecast ex-dates separated; realized dates for reporting only | `test_b_*`: future amounts, declaration dates and ex-dates removed and perturbed |
| C | target retrieval tied to origin eligibility | yes: SPY calls quoted on 2023-03-13 missing on 03-14 | three masks: origin eligibility, calibration rows, target retrieval by persistent identity | `test_c_*` |
| D | contract conventions and time | yes (by absence): no session axis, no settlement-aware time | root, settlement, expiry timestamp, identity kept; XNYS session axis; Actual/365 to settlement | `test_d_*`, `test_phase8.py` real-data test |
| E | rate convention and Heston numerics | yes: `log(1 + pct/100)` at 30 days; `h.data.rate` = 0 on real data; extrapolation; `nansum` filter | percent continuous zero rate interpolated to maturity; rate-free forward-moneyness table, no filling, no extrapolation, all-finite filter, NUMERICAL status | `test_e_*`; `test_phase8.py` |
| F | real-data governance | yes (by inspection): no leakage check or inference in `evaluate`, parameters in code, overwrites | `amopt.validation.real_research.run_registered` | `test_f_*` |

## A. Future interest rates (critical)

**Defect.** `engine.reprice` called `rate_at(data, t + h)`, and the American tables were keyed
on `table_rate(mk, t + h)`. On a market with a day-dependent rate (every real market),
the forecast at t used the rate observed on t + h.

**Fix.** A forecast uses information at t only:
- `History.rate(day, tau)` gives the zero rate observed on `day` at maturity `tau`. It raises
  `LookaheadError` for any day after the cutoff.
- Scenario repricing uses **the origin's curve, frozen**, at each target's remaining maturity
  at t + h: `r_fc = h.rate(t, tau_target)`. This is the registered point-in-time rate forecast
  (a random walk in the curve). No registered alternative rate forecast exists; adding one
  is a Phase 9 candidate, not a change here.
- `engine.reprice(c, S, sig, *, tau, rate, q, table)` takes every pricing input explicitly and
  has no access to the market. `table_rate` was removed.

The leakage wrapper in the tests gives a synthetic market a day-varying rate
(0.03 + 0.015 sin(day/25)); L1 deletes every future rate and L2 perturbs them.

## B. Future dividends (critical)

**Defect.** `RealMarket.ex_calendar` returned every realized ex-date, including ex-dates
not yet declared at the origin, and `dividend_schedule` used them.

**Fix.** The market interface separates four kinds of dividend information:

| kind | where | used for forecasting |
|---|---|---|
| declared (amount, ex-date, declaration date) | `dividends(u)`, filtered by `History` to declarations at or before t | yes |
| a published ex-dividend schedule known on `as_of` | `scheduled_ex_dates(u, as_of)`; synthetic markets publish their quarterly schedule from day 0 (a documented design assumption); `RealMarket` returns None (no verified source of a published schedule) | yes |
| forecast ex-dates | `History.expected_ex_dates`: without a schedule, future ex-dates are extrapolated from ex-dates known at t (median spacing of the last five) | yes |
| realized ex-dates | `realized_ex_dates(u)` | **no**: ex-post reporting strata only |

Undeclared amounts follow the Phase 7 rule (the last declared amount).

**Missing declaration dates.** IvyDB gives the declaration date "if available". A row without
one is treated as known **from the session of its ex-date**, never earlier. This is the
conservative convention: such a dividend is unknown to any forecast made before its ex-date.
The number of such rows is counted in `RealMarket.params["dividends_without_declaration_date"]`.
It is not validated against an outside source, because no such source has been read; if the
count is large, a sensitivity run with these dividends excluded is required (R-8-18).

A declared dividend becomes known at the **session after** its declaration date (consistent
with the next-session-open availability of Phase 5).

## C. Target selection

**Defect.** The panel kept only rows that passed the origin rules on each day, so a target
contract that later became in the money, or whose spread widened, was missing on the target
date. That made a missing target look like a sampling exclusion.

**Fix.** Each row carries two flags, and retrieval is a third rule:
- `origin_ok`: passes the registered origin universe rules that day;
- `calib_ok`: usable for surface calibration (two-sided, spread and maturity rules,
  |ln(K/S)/√T| ≤ `calib_max_abs_m`);
- retention: every quote of a contract that was origin-eligible in the last
  `retain_sessions` (20) sessions is kept, so targets are retrieved by persistent
  `contract_id` whatever their moneyness then.

`fe.universe()` uses `origin_ok` only. Surfaces are fitted on `calib_ok` rows only. The
evaluator reports `excluded_target_not_quoted` (genuinely missing quotes at the target date)
separately from the eligibility rules.

## D. Contract conventions and time

- **Identity:** the panel keeps root, AM/PM settlement, multiplier, exercise style and
  `contract_id`. Expiry buckets are (label, expiry, settlement), so SPX (AM) and SPXW (PM)
  expiring on the same date are never pooled (closes R-8-07).
- **Trading-day horizons:** the day axis of `RealMarket` is the XNYS session calendar
  (`exchange_calendars`, already a dependency) from the start to the validation end. A
  session without data is an empty block, so a missing observation date cannot shorten a
  horizon: t + h is always h exchange sessions later.
- **Pricing time:** Actual/365 calendar time from the observation (15:59 ET) to settlement:
  the open of the expiry date for AM-settled contracts, its close for PM-settled ones
  (`year_fraction`; tested: PM − AM = 6.5 h).
- **Three times are distinguished:** the observation time (IvyDB snapshot, 15:59 ET), the
  vendor publication time (`published_ts`, the next session's open, approved in Phase 5),
  and the forecast origin (the next session's open). A row whose `published_ts` is after
  the origin is excluded and counted.
- **Vendor revisions:** IvyDB history may contain revisions after first publication. The
  protocol requires `acknowledge_vendor_revisions = true`. Results are conditional on the
  downloaded vintage, which the acquisition manifest records in UTC.

## E. Rates and Heston

**Rate convention.** The IvyDB US Reference Manual v5.0 defines the Zero_Curve rate as
continuously compounded, Actual/365, linearly interpolated between the two nearest curve
points. The owner confirmed that the unit is percent. `zero_rate(curve, tau)` returns
`percent / 100`, interpolated linearly in days to each contract's maturity and flat beyond the
curve's ends. 19c8aeb used `log(1 + pct/100)` at the 30-day point.

**Index dividend yield.** The manual describes the Index_Dividend rate as a continuously
compounded annualized yield implied from put-call parity, but does not state its unit. The
script now checks the unit from the values (percent if the median lies in 0.2–10, a decimal if
it lies in 0.002–0.1) and stops otherwise. It never assumes a unit.

**Heston on real data.** Calibration, the table and its cache key read `h.data.rate`, which
was 0 for `RealMarket`. Now:
- the IV table is built at r = q = 0 over forward moneyness z = ln(K/F)/√T. Under Heston the
  implied volatility at a given forward moneyness and maturity does not depend on r or q (they
  only scale the forward and the discount factor), so the table is applied with each day's own
  forward;
- calibration uses each day's rate at the median quoted maturity; the cache key holds every
  pricing input (days, spots, rates, yields, contract ids, IVs, maturities) and the table
  version.

**Numerics.**
- **No filling:** a node whose price or implied volatility is not identified stays NaN.
  Previously missing nodes were filled across z by `np.interp`.
- **No extrapolation:** `fill_value = NaN`. At 19c8aeb the table returned 0.199 at z = 5 and
  0.471 at v = 0.5, both outside its domain.
- **Filter:** a candidate variance counts only if the table is finite at every quote. At
  19c8aeb `np.nansum` scored candidates on candidate-dependent subsets of quotes and picked a
  partly-NaN candidate (reproduced: v = 0.0102). A day with no complete candidate is NaN,
  counted in `filter_failures`.
- **Statuses:** a target whose scenario lookups are not all finite is NUMERICAL, never
  clipped or filled.
- **Variance domain.** Found while testing the fix: the old floor v = 0.002 censored 12
  filtered training days on the `sv` test market, and 5.9% of 5-day scenario variances fell
  below it (minimum 4e-5); extrapolation had hidden both. The domain is now [1e-5, 1] with
  the same log spacing (39 nodes; about 17 s per table instead of 10 s). Days pinned at the
  domain edge are counted in `filter_at_domain_edge`.

**One test expectation changed, deliberately.** `test_every_g_method_forecasts_genuinely_and_finitely`
asserted that every g_heston target at the test origin is GENUINE. That held at 19c8aeb only
because the table extrapolated. With extrapolation removed, 2 of 50 deep-wing targets have
scenario draws outside the domain and are NUMERICAL. The test now requires g_heston statuses
in {GENUINE, NUMERICAL}, at least 90% GENUINE, NUMERICAL exactly where a draw is not finite,
and non-negative GENUINE forecasts. The other G methods keep the strict all-GENUINE
assertion. The filter test (`test_the_heston_filter_recovers_a_known_variance`) now builds
its quotes in forward moneyness, the table's coordinate; its 2% tolerance is unchanged.

## F. Real-data governance

`scripts/phase8/real_data_research.py evaluate --registration <toml>` now goes through
`amopt.validation.real_research.run_registered`, which:
1. refuses an unregistered experiment or one whose file changed since registration;
2. reads the runtime parameters (horizon, draws, windows, origin step, methods, leakage
   origins, pairs, styles) **from the registration's `[real_data]` section** and refuses if the
   run differs, including the sha256 of the panel, of its supporting inputs (spots,
   dividends, curves, yields) and of the protocol;
3. runs the evaluation, **the L1/L2/L6 leakage checks** at the registered origins, and **the
   registered DM tests with Holm** for all targets and **separately for European and
   American targets**;
4. writes a new timestamped run directory and never overwrites one; a second run needs
   `--rerun-reason` (at least 20 characters), which is logged;
5. marks the run **VALID only if every leakage check passes**. An INVALID run's shareable
   summary carries its status and the failed checks, but no performance number;
6. checks every shareable file with `assert_shareable` and logs the run in the registry.

`smoke` observes the first 260 sessions (`--sessions`) and fits once. It reports
availability, failures, timing and peak memory only; no target is scored. `fingerprints` prints the three hashes to copy into a
registration before it is registered.

XSP stays supported. It is in the protocol as an underlying with `include = false`, so it is
excluded from the first registered experiment without code changes. The 2024–2025 holdout
months are never opened.

## Effect on earlier synthetic results

The corrected code was compared with a clean 19c8aeb checkout on
`generate("sticky_strike", n_days=320, holdout=20, seed=5)`: eleven methods (persistence,
persistence_dist, frozen_iv, sticky_strike, sticky_moneyness, historical_joint, garch, pca,
har_rv, g_lsc_var, g_lsc_boot), 50 draws, h = 5, origins 270 and 285. **Every forecast, every
status and every observed implied volatility is bit-identical.** Synthetic markets have a
constant rate and a schedule that is public by construction, so the corrections change
nothing there.

Consequences:
- **Phase 7 (EXP-7-SYN, R2) and the Phase 8 results for the non-Heston methods stand.**
- **g_heston's Phase 8 numbers are superseded** (table, filter and domain changed). EXP-8-SYN
  is preserved unchanged. A fresh replication, **EXP-8-SYN-R1** (seed 23, same design,
  hypotheses, thresholds and benchmarks, plus the per-style DM tests as secondary S7), was
  registered on 2026-12-23 at 16:36:01 UTC, before any seed-23 market existed. It ran from
  16:53 to 18:05 UTC; results are in `data/r1/` and `studies-r1.md`.

## R1 outcome (synthetic, seed 23)

- **Validity:** every L1, L2 and L6 check passed for every method at origins 600 and 900, at
  h = 1, 5 and 20, in both worlds.
- **Selection rule:** no G method qualifies, which confirms EXP-8. Every Holm-rejected
  primary difference is a G method doing WORSE than frozen IV or GARCH in `sv`, except
  g_lsc_boot against frozen IV in `sticky_strike` at h = 1 (−0.061 CRPS per half-spread),
  which is better. None beats GARCH anywhere.
- **The corrected g_heston is numerically fragile.** Without filling and extrapolation, it is
  NUMERICAL on most targets:

  | world, h | eligible | genuine | numerical | abstain (American) |
  |---|---|---|---|---|
  | sv, 1 | 47,499 | 15,111 | 20,677 | 11,711 |
  | sv, 5 | 43,125 | 6,616 | 26,277 | 10,232 |
  | sticky_strike, 1 | 50,056 | 3,826 | 33,397 | 12,833 |
  | sticky_strike, 5 | 45,541 | 225 | 34,017 | 11,299 |

  The causes recorded in the fit diagnostics:
  - 41–43% of the table's nodes are unidentified, because the Heston price is below
    floating-point precision there (deep out of the money relative to the variance);
  - in the last fold, 9 (`sv`) and 41 (`sticky_strike`) filtered days are pinned at the
    variance domain's edge.

  A target is NUMERICAL as soon as one of its 200 scenarios reaches such a node. Where it is
  genuine, g_heston is worse than frozen IV and GARCH in `sv` (h = 5: +6.3 and +6.8 CRPS
  per half-spread, Holm p < 1e-12).
- **EXP-8's g_heston numbers depended on the filling and extrapolation that the review
  removed.** They are superseded, and g_heston is not justified under either version.
- **Not changed after seeing R1:** a price-space table, which would represent an
  unidentified node as "price at its bound" instead of an implied volatility, is the
  natural repair. It would be a new method and needs its own registration (R-8-24). R1 is
  reported as it ran.
