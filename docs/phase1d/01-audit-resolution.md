# Phase 1D Step 1: audit corrections to the CRR lattice

**Commit:** 020c062 "Phase 1D Step 1: CRR audit corrections", branch phase-1d.

**Remote CI:** run 50949214799, green. The job logs show:
- `expected Python 3.12; running 3.12.3` and `expected Python 3.13; running 3.13.14`, both
  before and after the checks;
- in both jobs: ruff clean, mypy clean (43 files), 241 / 41 / 9 tests passed (default /
  reference / benchmark).

That run was finished before any Phase 1D work began, as the instructions required.

| # | Audit finding | Reproduced on a951b11 | Fix | Regression test(s) |
|---|---|---|---|---|
| 1 | LOG_DRIFT minimum steps used σ⁴, and an unbounded search hid it | Yes. For T = 1, r = 0.5, q = 0, σ = 0.05 the formula gave c ≈ 39,800; the search then walked down to the correct n = 100 | Closed form n > (r − q − σ²/2)² T/σ², with the ratio \|drift\|/σ formed first, so that σ = 1e-200 gives c = ∞ and not a division by zero. Verification is bounded to n₀ ± 3; c ≥ 10⁷ or non-finite → infeasible. The EXACT branch's former 1e15 cap is replaced by the same `MAX_LATTICE_STEPS` = 10⁷ rule | `test_log_drift_min_steps_uses_sigma_squared` (4 cases); `test_low_vol_high_carry_requirement_is_bounded` (σ = 1e-3, 1e-5, 1e-200; < 0.05 s) |
| 2 | Uncaught OverflowError (σ = 1000, n = 1) and ZeroDivisionError (σ = 1e-200, n = 1) | Yes, both | `lattice_domain_issue` is checked before any exponential: n ≤ 10⁷, σ√dt ≤ 700, ln S + σ√(Tn) ≤ 700. Infeasible step requirements → new `INFEASIBLE_STEPS` | `test_unsupported_inputs_give_statuses_not_exceptions`. σ = 1000 → OUT_OF_DOMAIN; σ = 1e-200 → INFEASIBLE_STEPS |
| 3 | Richardson / 2n lattice gave inf while the base price was OK (σ = 20, n = 900) | Yes, value_2n = inf | Every auxiliary lattice (2n refinement, Greek bumps, European twin) is validated on its own. A failure returns `None` plus a reason and never invalidates the base price | `test_failed_refinement_does_not_invalidate_base_price`, `test_bumped_greek_failure_is_reported` |
| 4 | Negative-rate call (T = 2, r = −10%, q = −5%, n = 400): 361 dates flagged "disconnected" | Yes. Inspection shows one bounded interval per date, e.g. [121.9, 181.1] at i = 300 | Region shapes are classified (lower tail, upper tail, bounded interval, all nodes, multiple segments). A bounded interval is a legitimate double continuation region (Battauz, De Donno & Sbuelz 2015). `disconnected_dates` counts only multiple segments; `double_continuation_expected` is flagged from r, q | `test_negative_rate_call_has_bounded_exercise_interval` (multi-segment 0, bounded 361); `test_standard_put_region_is_lower_tail` |
| 5 | NaN delta/gamma/theta on a 2-step lattice | Yes | The terminal level is stored when n ≤ 2. Availability is reported per Greek | `test_two_and_three_step_greeks_available`, `test_one_step_greeks_report_unavailability` |

The derivation (corrected crr-math.md §5, new §3.6) is in docs/phase1c/crr-math.md. All Phase 1C
tests were preserved. No tolerance was loosened and no benchmark was changed in Step 1.
