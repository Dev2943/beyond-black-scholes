# Phase 7 specification: forecasting benchmarks (P-measure), European and American

**Status: implemented on synthetic data; not run on market data.** Every Phase 7 number comes
from simulated markets with known dynamics. Nothing here is, or is reported as, real-market
forecasting performance.

## 0. Principles

1. **P and Q are separate** (ADR-0027).
   - Forecasting methods describe how the underlying and the implied-volatility surface evolve
     under the real-world measure P, estimated from history. Every component declares
     `measure = "P"`, and `require_p` refuses Q objects.
   - Q appears only in *repricing*: a scenario's spot and implied volatilities are priced by
     the same engines for every method.
   - Calibrated Q dynamics combined with P (Architecture G) are Phase 8.
2. **Genuinely simple benchmarks, identical observations.** Every method is scored on the same
   targets: a target counts only if every method available in the fold forecast it. The two
   reference benchmarks are persistence (the last mid) and frozen implied volatility with time
   decay.
3. **Registered first.** `configs/phase7/EXP-7-SYN-H{1,5,20}.toml` (h = 1 and 5 primary,
   h = 20 provisional) were registered in the hash-chained registry before any result was
   computed. They are checked unchanged after the run, and the results' hash is logged.
4. **Point in time.**
   - Methods see a market only through `History` (refuses later days). Dividends come through
     one PIT schedule rule. Implied volatilities are our own; no vendor value is used.
   - L1, L2 and L6 checks rerun forecasts on truncated, perturbed and training-only data.
5. **The holdout stays sealed.** The last 250 days of each market are generated but never an
   origin or a target.

## 1. Synthetic markets (`amopt.validation.synthetic_market`)

**Two data-generating processes with different smile dynamics**, so that no rule wins by
construction of one world:

| | `sv` (A) | `sticky_strike` (B) |
|---|---|---|
| state | Heston variance under P: κ 4, θ 0.03, ξ 0.5, ρ −0.7, drift 7% | log ATM vol AR(1): mean ln 0.18, φ 0.985, sd 0.06, corr −0.7 with returns; jumps −5% (p = 0.003/day) with a vol spike |
| realized vs implied | implied from Heston-Q (κ 2.5, θ 0.04): a variance premium | realized vol = 0.85 × ATM implied |
| smile dynamics | scale-invariant in K/S *given the variance state*; the variance moves with returns (ρ = −0.7), so the realised dynamics are **not** sticky-moneyness (see the correction below) | fixed in strike space relative to a reference spot reset every 21 days: **sticky-strike between resets** |
| intraday | 78 steps a day (realized variance exists; provenance "intraday") | 78 steps a day |

> **Correction (2026-12-22, after the registered run).** This table originally described DGP A
> as "sticky-moneyness by construction". That is wrong. A Heston implied volatility is a
> function of K/S, τ *and* the variance state; the state is negatively correlated with returns,
> so after a spot move the smile at fixed K/S also moves. Neither smile rule is correct by
> construction in DGP A, and in the results sticky-moneyness is worse than frozen IV there. The
> registrations do not depend on this wording (no hypothesis is directional and none names a
> "home" rule), so nothing registered changes. DGP B remains sticky-strike between resets.

**Sticky-delta equals sticky-moneyness in this implementation (found in the results, proof
in docs/phase7/verification-report.md §4).** With a surface indexed by m = ln(K/S)/√τ and
d1 = −m/σ + ½σ√τ, the sticky-delta fixed point is m* = m′ for every draw, so P4 reproduces
P3. Both are kept and reported as registered.

**Underlyings and contracts (both processes):**
- **INDEX:** European options, continuous yield 1.5%. 3 live monthly expiries (listed 63
  trading days ahead), 9 strikes each, calls and puts.
- **ETF:** American options. Moves with the index plus 0.05% daily tracking noise and pays
  **quarterly cash dividends** on a public schedule. Each amount is declared 21 trading days
  before its ex-date, with a 3% surprise. 2 live expiries (listed 42 days ahead), 5 strikes
  each.

**Quotes:**
- Model mid ± max(tick, 2% of mid), rounded outward to the tick (0.05 index, 0.01 ETF). Bids
  below one tick are 0.
- American mids come from the repricing tables (§3), at the dividend information of that day.

**Size:** 1,250 trading days per market (5 years): 250 initial, about 750 evaluated, and a
sealed 250-day holdout. Seed 7.

## 2. Methods (`amopt.forecasting.methods`)

At origin t and horizon h, each method produces N = 200 joint scenarios of (spot of every
underlying at t + h, implied volatility of every target). Scenario spots subtract the cash
dividends with ex-dates in (t, t + h], from the schedule known at t.

| method | spot | implied volatility at t + h |
|---|---|---|
| persistence | – (the last mid, a point mass) | – |
| frozen_iv | bootstrap of historical h-day dividend-adjusted log returns (windows ending by the fit cutoff) | the contract's own IV at t (maturity shortens by h) |
| sticky_strike | same draws | σ_t(ln(K/S_t)/√τ′, τ′) |
| sticky_moneyness | same draws | σ_t(ln(K/S′)/√τ′, τ′) |
| sticky_delta | same draws | σ′ = σ_t(m*, τ′), with m* having today's d1 equal to the scenario d1 (fixed point; non-convergence counted) |
| historical_joint | the same historical windows | sticky-moneyness × exp(the window's change of the log-IV grid) |
| garch | GARCH(1,1) QMLE, filtered historical simulation | sticky-moneyness × exp(β Δ ln σ_GARCH), β from training |
| pca | joint bootstrap of daily return and PC residuals; PC scores AR(1) | sticky-moneyness × exp(PC reconstruction of the grid change) |
| var | VAR(p) on [return, PC1–3], BIC lag ≤ 3, residual-vector bootstrap; **only if stable** (largest companion eigenvalue < 1), else "not justified" for that fold | as pca, from the VAR's paths |
| har_rv | normal with the HAR-RV (log, direct h-step) variance; standardized returns resampled from r/√RV | sticky-moneyness × exp(β Δ predicted ln RV / 2) |

**Shared definitions:**
- **Surface** (`amopt.forecasting.surface`): per expiry a quadratic in m = ln(K/S)/√τ,
  linear in total variance between expiries, flat outside; m is clamped to ±2.5.
- **Grid:** m ∈ {−1.5 … 1.5} (7 nodes) × τ ∈ {10, 21, 42} trading days.
- **Draws:** the frozen and sticky rules and historical_joint use the same bootstrap windows.
  Every method gets the same random stream per (h, t).

**Fitting:**
- Parameters are estimated on data up to the fold's fit cutoff: the last training origin + h,
  which lies before the test block minus the embargo.
- The state at the origin uses data up to the origin.
- Refits happen every 21 days (one per fold).

## 3. Repricing (`amopt.forecasting.engine`, `amopt.forecasting.american_table`)

- **European:** Black–Scholes with the known carry.
- **American with cash dividends:** tables of V(S, σ), one per (contract, valuation date,
  dividend schedule).
  - Each node is a 1D FD solve (ADR-0014 model A, Phase 1D safeguards) on a grid centred on
    the strike: static contract information, so no post-origin data enters through the grid.
  - 8 log-spaced volatility nodes in [0.05, 1.2]; linear in ln S, cubic Lagrange in ln σ;
    out-of-range σ is clamped and counted.
  - **Accuracy (measured):** max |error| 0.0105 against a 1201×400 FD solve on strikes
    near 40; American IVs invert through the same table, to 1e-8.
  - The synthetic market's own American quotes come from these tables, so forecasts and
    targets share one pricing function.

## 4. Evaluation (`amopt.validation.forecast_eval`)

**Folds:** expanding walk-forward, initial 250 days, 21-day test blocks, embargo h, 250-day
sealed holdout. Every origin is evaluated at h = 1 and 5, every 5th at h = 20 (provisional).

**Targets:**
- every contract quoted two-sided at t, with an identifiable IV and expiring after t + h;
- scored at the mid of its two-sided quote at t + h;
- targets not quoted at t + h are counted, and that selection is reported.

**Losses (scale-free):**
- **primary:** CRPS of the predictive sample ÷ the target half-spread;
- **secondary:** MAE and RMSE of the predictive mean ÷ half-spread; dollar MAE and RMSE by
  underlying; 80% and 95% central-interval coverage; the share of point forecasts inside
  [bid, ask].

**Strata:** exercise style (index European versus ETF American, different underlyings,
stated), moneyness, maturity, American call/put, ex-dividend inside the horizon.

**Inference:**
- date-level aggregation (Phase 2V);
- Diebold–Mariano, rectangular kernel at lag h − 1, HLN correction, two-sided;
- Holm across each registration's 18 primary hypotheses (9 comparisons × 2 processes);
- Phase 2V-D: Holm at this sample size is not validated at 5% (6.1% measured), and
  h = 20 inference is provisional.

**Early-exercise premium under matched inputs:** American minus European at the same IV,
spot, rate and dividends, both by the same FD. The European leg of a listed American contract
is a synthetic counterfactual, reported separately. The table error of the American mids is
reported beside it.

**Cost, failures and identification:**
- cost: fit and forecast seconds;
- failures: fit failures with reasons, surface fallbacks, table clamps, non-finite draws;
- identification: PCA explained variance, VAR lag and largest eigenvalue, GARCH persistence,
  HAR R².

## 5. What Phase 7 does not do

- No real-data forecasting: that waits for the full acquisition, and the five-day sample
  cannot support it.
- No Phase 8: P–Q linkage (Architecture G) and Q-calibrated scenario dynamics.
- No holdout opening.
- No economic-value claims and no claim that any method forecasts real markets better.
