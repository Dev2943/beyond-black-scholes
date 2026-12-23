# Quote flags, eligibility and filter sensitivity (after the first real sample)

## The finding: 186,058 quotes accepted with 14,374 zero bids and 10,771 wide spreads

**These flags are intentional non-fatal warnings, not a screening defect.** The Phase 4 screen
(`amopt.data.quality`) gives each reason a severity:
- **reject**: missing or non-positive ask, negative bid, crossed, expired, stale, future
  timestamp, missing or out-of-sync underlying, outside the model-free bounds;
- **flag**: zero bid, locked, wide spread, non-standard deliverable, missing open interest,
  missing carry.

A zero bid or a wide spread is a true fact about the market. Deleting such quotes would bias
every liquidity, cost and executable-price result, so the screen keeps them and records the
reason.

The investigation also found **three real gaps**, now addressed:

1. **No model-free bound check in `validate_sample`.** The bound check needs carry inputs and
   lives in the validation layer (`amopt.validation.data_quality.bound_check`). Sample
   validation never applied it, so "accepted" meant structurally valid, not price-consistent.
   The research workflows apply eligibility on top, and the bound check is available through
   `extra_rejects`.
2. **Rules that cannot fire on end-of-day data.** OptionMetrics rows are end-of-day snapshots
   whose quote and retrieval times coincide, and the underlying close is paired with the same
   snapshot, so `stale_quote` and `underlying_desync` can never fire. They are structural, not
   evidence of quality. The research summary reports quality from the data itself (spread
   quantiles, zero-bid, open-interest and volume shares by root, missing vendor IV by maturity
   and moneyness).
3. **No experiment-specific eligibility.** "Accepted by the screen" was being read as "usable
   for everything". It is now decided per purpose and variant (`amopt.validation.eligibility`)
   with every reason kept.

The 11.83% missing vendor IV is not a reason to exclude a quote: the project computes its own
European and American implied volatilities, and the vendor's value is used only for
diagnostics (leakage control L9).

## Eligibility criteria (base variant; strict and loose for sensitivity)

| rule | calibration | forecasting | executable |
|---|---|---|---|
| not rejected by the screen | required | required | required |
| bid > 0 | required (loose too) | required (loose: no) | required |
| relative spread (ask − bid)/mid | ≤ 0.5 (strict 0.25, loose 1.0) | ≤ 1.0 (strict 0.5, loose none) | no cap (strict 0.5) |
| mid ≥ | 0.05 (strict 0.10, loose 0.01) | 0.05 (strict 0.10, loose 0) | – |
| days to expiry ≥ | 7 (strict 14, loose 2) | 2 and the horizon + 1 | – |
| standard deliverable | required | required (loose: no) | required |
| out of the money only | yes (loose: no) | no | no |
| open interest > 0 | strict only | strict only | required (loose: no) |
| volume ≥ 1 | – | – | strict only |

Why each purpose differs:
- **Calibration** needs two-sided prices whose relative error is small: a tick-wide quote
  near zero has a huge IV error, and short-dated quotes are dominated by microstructure.
- **Forecasting** needs a contract that outlives the horizon and a two-sided price at its own
  time. Requiring the target to be observable conditions on target-date information. That
  selection is reported and never used to choose models.
- **Executable** evaluation measures the spread itself, so the spread is not capped.

Each experiment fixes its variant in its registration before it runs. Strict and loose are run
beside it to show whether conclusions depend on the filter.

## Where it runs

- `scripts/wrds/research_sample.py`: the eligibility counts per purpose × variant, with every
  reason and the quotes excluded by exactly one reason, in the shareable summary.
- The surface calibration is repeated under all three variants (quotes used, success, IV
  RMSE).
