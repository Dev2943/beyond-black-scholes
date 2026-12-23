# Product notes for the public platform (recorded in Phase 8; no frontend work)

The platform's purpose is demonstrated predictive accuracy, numerical reliability and
usability, not the number of models.

## 1. Latency

Measured per method in the Phase 8 runs: fit seconds per fold, and forecast milliseconds per
origin for a universe of about 37 contracts. The tables are in the verification report.

| operation | where the time goes | consequence for serving |
|---|---|---|
| observation (IVs) | American IV inversion through FD tables, about 70 ms per table build, then cached | precompute per contract and day; cache across requests |
| European repricing | closed-form Black-Scholes, vectorised over 200 scenarios | negligible |
| American repricing | FD1D table per (contract, target date, dividend schedule), then interpolation | build tables in a batch after the close, not per request |
| g_heston calibration | Phase 6 calibrator on 5 days, plus a COS-built smile table (about 20 s once per market) | a nightly job, never per request |
| LSC VAR methods | OLS and a residual bootstrap: milliseconds | can be per request |

**Rule:** anything above about 100 ms per contract runs as a scheduled batch after the close;
a request reads stored predictive distributions.

## 2. Model-selection criteria (for what the platform shows as a forecast)

A forecasting method is shown as a forecast only if all of the following hold:
1. It passed the protocol-v2 leakage checks with no untestable member.
2. On REAL data, in a registered study, it beats frozen IV and the strongest simpler
   benchmark on CRPS per half-spread at h = 1 and h = 5, Holm-adjusted, on the validation
   period. It then does so again on the sealed holdout in Phase 10, without retuning.
3. Its genuine coverage, that is the share of contracts it actually forecasts, is reported
   next to it. Fallbacks and abstentions are shown as such, never as the model's forecasts.
4. Its predictive intervals are calibrated (PIT and 50/80/95% coverage within registered
   tolerances).
5. It is cheaper than the batch window allows (§1).

Until a method meets these, the platform shows the benchmark forecasts (frozen IV, with
persistence for reference) and theoretical values clearly labelled as such. Synthetic
results (Phases 7–8) never qualify a method by themselves.

## 3. Live-data licensing (to resolve before any public forecast)

- **WRDS / OptionMetrics** is an academic research licence. Its rows are never served, and
  results derived from it are published only if its terms allow (`data/licences.toml`).
- A public platform needs a **separately licensed** live or delayed options feed (chains,
  quotes, underlying, dividends, rates) whose terms allow redistribution of derived values.
  The candidates and their status are in `docs/phase4/providers.md`; none is purchased.
- **SPX index values** are licensed separately from options data (S&P/Cboe). Showing an index
  level or an index-derived forecast needs that licence, or a parity-implied forward labelled
  as such.
- Each displayed number carries its provenance: observed, model value, forecast,
  counterfactual or synthetic.
