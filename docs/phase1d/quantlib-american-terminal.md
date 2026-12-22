# QuantLib 1.40 binomial American engine: terminal payoff skipped on some step counts

**Status: source-level cause identified and reproduced independently.** It is still described as
an *observed discrepancy in QuantLib 1.40*. It has not been reported upstream, and it is not
claimed as a confirmed bug, since QuantLib's authors may regard the behaviour differently. The
mechanism below is what the source does.

## Phase 1C observation

American put S = 100, K = 90, 182 days (ACT/365F), r = −1%, q = −0.5%, σ = 18%,
`BinomialVanillaEngine("crr", 500)`:
- QuantLib American 1.426250, *below* its own European 1.430018, which violates
  American ≥ European;
- QuantLib FD and amopt both give American = European = 1.429481. With r < q < 0 a put has no
  early exercise, so this is the correct answer.

## Findings (Phase 1D)

1. **Not specific to negative rates.** For the same contract with r = +1%, q = +0.5%, n = 500,
   QuantLib gives American 1.323380 against European 1.323523. A scan over n = 2..800 found
   American < European in 86 of 86 "short-grid" step counts for the negative-rate case, 50 of 86
   for the positive-rate case and 7 of 54 for a 1-year maturity. There were **no** anomalies on
   any other step count (`scripts/phase1d/quantlib_american_terminal.py`).
2. **Mechanism (source).**
   - `DiscretizedVanillaOption::postAdjustValuesImpl` applies the American exercise condition
     only if `now <= stoppingTimes_[1] && now >= stoppingTimes_[0]`, an exact floating-point
     comparison. The European branch uses `isOnTime`, which tolerates rounding (`close_enough`).
   - `stoppingTimes_[1] = grid.closestTime(T)`. Because `TimeGrid(T, n)` builds its times as
     `(T/n)*i`, that is `(T/n)*n`.
   - The lattice starts the asset at `t = T` exactly (`initialize(lattice, maturity)`).
   - So whenever `(T/n)*n` rounds below T (by one ulp, for example −5.55e-17 at n = 500), the
     American condition is **not applied at the terminal date**. The terminal values stay at 0
     from `reset()`, and exercise is first applied one step earlier.
3. **Independent reproduction.** A numpy log-drift CRR lattice written separately, with the
   terminal payoff omitted (values 0 at T, then exercise from t_{n−1} down), reproduces QuantLib's
   American NPV on every short-grid n. The maximum difference over n = 2..800 is 1.4e-11–2.6e-11.
   With the payoff included, the same lattice reproduces QuantLib on every other n, to the same
   accuracy.
4. **Why it was visible only with negative rates in Phase 1C.** With r < q < 0 the put has no
   early-exercise premium to offset the lost terminal step, so every affected n shows
   American < European. With positive rates the premium often hides it, but the price is still
   wrong by roughly one step's worth of time value.

## Consequences for amopt

- amopt's lattices apply the terminal payoff unconditionally (`_tree.induct`). amopt is not
  affected.
- QuantLib American binomial values are used as references **only on step counts where QuantLib's
  grid ends exactly at T**. `tests/reference/test_lr_quantlib.py::_grid_ends_at_T` asserts this.
  The existing Phase 1C CRR comparison was already confined to such step counts: the only
  short-grid pairs, 182 days with n = 500 and 1000, belong to the excluded case.
- Regression test: `test_quantlib_american_terminal_payoff_mechanism` checks the subset property,
  the reproduction and amopt's American = European on the Phase 1C case.
