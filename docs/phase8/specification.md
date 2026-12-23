# Phase 8 specification: joint option-price forecasting with Architecture G

**Question.** Can future observed option prices be predicted more accurately than by simple
benchmarks, by jointly modelling the underlying and the implied-volatility surface under P and
repricing contracts with validated engines?

Phase 8 answers this on synthetic markets with registered experiments. For real markets it
prepares a registered, bounded-memory entry point and makes no claim (`real-data.md`).

## 1. Reconciliation with the roadmap

| source | requirement | how Phase 8 meets it |
|---|---|---|
| roadmap row 8 | "Architecture G (P-dynamics → Q-repricing)"; reproducible under a seed; passes the leakage tests | §2–§3; registered experiments under fixed seeds; protocol-v2 leakage checks (L1, L2, L6 with fitted-state fingerprints) pass for every method |
| ADR-0027 | P scenarios of Q-model state variables, then Q repricing, through the Phase 7 interface | `g_heston` (Q state: Heston variance) and the LSC family (state: the surface's level, skew, curvature, term slope) produce scenarios of (spot, state); repricing uses the Phase 7 engine |
| owner, Phase 8 approval §4 | real-world underlying dynamics; IV level/skew/curvature dynamics; joint dependence; multi-horizon scenarios; risk-neutral repricing conditional on scenarios; American early exercise; announced cash dividends; European and American distributions; forecast and model uncertainty | §2 (state, dynamics, dependence through joint residuals), §3 (repricing with the dividend-aware American FD tables), §4 (predictive distributions, parameter uncertainty, model averaging) |
| owner §4 | existing engines where appropriate; no model assumed to belong in production | BSM (European), FD1D with dividends (American tables), Heston by COS (the G-Heston smile). Not used, with reasons in §6: CRR and Leisen-Reimer (redundant with FD for American repricing at this cost); Merton and Bates (no dynamic state beyond Heston's that the synthetic markets identify); local volatility (a Q model with no P state). §5 gives the selection rule |
| owner §5 | horizons 1 and 5 primary, 20 provisional; the benchmarks; American and European; strata by maturity, moneyness, liquidity, style, horizon and regime; the six price kinds kept distinct | §5; strata in protocol v2 plus regime (§5.3); §7 lists the price kinds |
| owner §6 | a real-data entry point with bounded memory; eligibility, splits, point in time, costs and targets defined before any real result | `real-data.md`, `configs/phase8/REAL-8-protocol.toml`, `amopt.forecasting.real_data`, `scripts/phase8/real_data_research.py` |
| owner §7 | product notes: latency, model selection, live-data licensing; no frontend | `product-notes.md` |

## 2. State and P-dynamics

**LSC state.** For underlying u on day d, least squares over that day's implied volatilities
(`amopt.forecasting.lsc`):

    log σ(m, τ) = a + b·m + c·m² + d·log(τ/τ_ref),   m = ln(K/S)/√τ,   τ_ref = 21 trading days

The state x_d = (a, b, c, d) is level, skew, curvature and term slope. It is identified only
with at least 6 volatilities on at least 2 expiries and a design condition number of at most
10⁶. Otherwise the day has no state.

**Joint dynamics** of Z_d = [r_d, x_d], where r is the dividend-adjusted log return:

- **g_lsc_var.** A VAR(1) per underlying, Z_d = c + A Z_{d−1} + e_d, fitted by OLS on training
  days with a state on both d and d−1 for every underlying. It is refused unless max |eig A| < 1.
  Scenarios iterate h steps with residuals bootstrapped from ONE training day shared by all
  underlyings. The dependence between returns and level/skew/curvature changes (leverage),
  and between underlyings, therefore comes from the joint residual draw.
- **g_lsc_var_pu.** As g_lsc_var, plus parameter uncertainty: 20 residual-bootstrap
  re-estimations of (c, A), keeping the stable ones. Each scenario uses one of them (Kilian
  1998, listed in `sources.md`).
- **g_lsc_boot.** A joint block bootstrap of training h-day windows of (Σr, Δx). It does not
  condition on today's state; it is the nonparametric counterpart of the VAR.
- **g_mix.** Model averaging with equal weights: half the scenarios from g_lsc_var, half from
  g_lsc_boot.
- **g_heston (Architecture G with a Q state).** Heston's structural parameters (κ, θ, ξ, ρ)
  are calibrated with the Phase 6 calibrator on the European quotes of five training days
  spread over days 22–240 (median of the successful fits). They are then fixed for the
  market; every fold's fit cutoff lies after day 240. The variance state v_d is filtered
  each day by least squares against a COS-built Heston implied-volatility table: 160 grid
  points with parabolic refinement. P-dynamics: a VAR(1) of [r, log v] with a residual
  bootstrap.

**Multi-horizon.** Every method simulates h daily steps; h = 1, 5 and 20 use the same
model, refitted per fold.

## 3. Repricing (risk-neutral, conditional on each scenario)

For a target with strike K, the scenario volatility is anchored to the contract's own implied
volatility at the origin:

    σ' = σ_own(t) · exp( L(x', m', τ') − L(x_t, m_t, τ_t) )

L is the model's log-volatility: the LSC function, or the log of the Heston table. Anchoring
keeps the contract's persistent residual from the model. Without an identifiable own
volatility, σ' = exp(L(x', m', τ')).

Prices then come from the Phase 7 engine:
- **European:** Black-Scholes with the index yield.
- **American:** the dividend-aware FD1D tables, which include early exercise and the cash
  dividends known at the origin: declared amounts exactly; ex-dates of a published schedule
  or, without one, forecast from the ex-dates known at the origin, at the last declared
  amount. Realized future ex-dates are never used (PR #11 review B).

**Rates (corrected after the PR #11 review, finding A).** Every pricing input is known at the
origin. Observation uses each day's zero curve at each contract's maturity. Scenario
repricing uses **the origin's curve, frozen**, at the target's remaining maturity at t + h;
the forecast never reads a rate observed after t. `engine.reprice` takes the rate, yield,
maturity and table as explicit arguments.

**g_heston abstains on American contracts.** No American pricer under 2D Heston dynamics has
been validated (Phase 6 postponed 2D ADI), and imposing the European Heston smile on
American quotes would be the de-Americanization hypothesis H-ARCH-1, not a validated engine.
Abstentions are counted in its availability; they are not hidden.

**Interface change.** Real data needs a day-dependent rate curve. A market may provide
`rate_on(day, tau)` (the curve observed on `day`, read through `History.rate`, which refuses
any day after the cutoff) and `years(...)` (settlement-aware calendar time). Markets
without them, which includes every synthetic market, keep their constant rate and
trading-day time. The dividend interface separates `scheduled_ex_dates(u, as_of)` (a
published schedule; None on real data) from `realized_ex_dates(u)` (reporting only).
The corrected code reproduces every Phase 7 and non-Heston Phase 8 forecast bit for bit on
synthetic markets (`review-pr11.md`).

**G-Heston table (corrected, finding E).** Implied volatility over (log v, T in years,
z = ln(K/F)/√T), built at r = q = 0 (under Heston the implied volatility at a forward
moneyness does not depend on r or q) and applied with each day's own forward. v ∈ [1e-5, 1]
(39 log-spaced nodes), T from 1 to 120 trading days, z ∈ [−6, 6]. Unidentified nodes stay NaN;
lookups outside the domain are NaN; a target with any non-finite scenario is NUMERICAL. The
variance filter counts a candidate only if the table is finite at every quote.

## 4. Forecast distributions and uncertainty

Every method returns N = 200 joint scenarios per origin. The predictive distribution of each
contract's price is the repriced sample: European and American alike, always for the
observed contract.

- **Forecast uncertainty** is the spread of that sample.
- **Parameter uncertainty** is g_lsc_var_pu against g_lsc_var.
- **Model uncertainty** is g_mix against its components. A secondary DM test makes each of
  these comparisons.

## 5. Evaluation (protocol v2; `configs/phase8/EXP-8-SYN-H*.toml`)

1. **Synthetic markets.** The two Phase 7 P-worlds (`sv`, `sticky_strike`) with a fresh seed
   (17; replication R1 after the PR #11 review: seed 23, `EXP-8-SYN-R1-H*.toml`): 1,250 days,
   the last 250 sealed. American ETF with announced cash dividends;
   European index.
2. **Methods.**
   - The benchmarks: persistence (point), persistence_dist, frozen_iv, sticky_strike,
     sticky_moneyness (equal to sticky-delta here) and historical_joint.
   - The strongest validated Phase 7 benchmark: the method with the lowest mean CRPS on its
     own genuine forecasts in EXP-7-SYN-R2, averaged over both worlds at h = 1 and 5. It is
     fixed in the registration before the Phase 8 markets exist. **Outcome: garch** (9.507;
     then pca 9.518, har_rv 9.519, historical_joint 9.601, sticky_strike 9.618, var 9.728,
     sticky_moneyness 9.751, frozen_iv 9.806, persistence_dist 10.076). Each method is
     averaged on its own genuine sample, as the rule says; the top three are within 0.13% of
     each other.
   - The five G methods.
3. **Strata.** Exercise style, moneyness, maturity, liquidity (half-spread above or below
   0.05) and ex-dividend in horizon. Regime: terciles of the trailing 21-day realized
   volatility at the origin, an observable quantity that is equally defined on real data.
4. **Primary family per horizon (20 hypotheses).** In each world, each G method against
   frozen_iv and against the strongest Phase 7 benchmark: two-sided DM on CRPS per
   half-spread over matched genuine targets, Holm over the whole family. Untestable members
   stay in the family.
5. **Secondary.**
   - point losses against point persistence;
   - parameter and model uncertainty (§4);
   - availability, calibration (PIT deciles, 50/80/95% coverage) and the strata;
   - runtime: fit seconds and forecast milliseconds per method;
   - the early-exercise premium study;
   - identification diagnostics: VAR eigenvalues, stable refits, Heston calibrations.
6. **Selection rule** (registered). A G method is "justified on synthetic data" only if:
   - it beats BOTH frozen_iv and the strongest Phase 7 benchmark (Holm-rejected, negative
     mean difference) at h = 1 AND h = 5 in BOTH worlds;
   - its genuine coverage is at least 95% of frozen IV's on the targets it is meant for;
   - its forecast time per origin is at most 20 times frozen_iv's.

   Anything else is reported as not justified. Synthetic justification is necessary, not
   sufficient: production use needs the real-data protocol and the Phase 10 holdout.

## 6. Engines not used, and why

| engine | reason |
|---|---|
| CRR, Leisen-Reimer | American repricing already uses FD1D tables with discrete dividends (validated in Phases 1D and 6). A lattice would add cost (per scenario and target) without a different model |
| Merton, Bates | jumps under Q add parameters that the synthetic markets do not identify from one day's smile; Bates nests Heston and tied it in Phase 6 S5. Their P-state would be the same variance |
| local volatility (SSVI-LV) | a Q model fitted to one day's surface. It has no state whose P-dynamics could be forecast without refitting, so it falls outside Architecture G |
| 2D Heston ADI | not validated (Phase 6 postponement); hence g_heston's American abstention |

## 7. The price kinds (never pooled)

| kind | where | used as a target? |
|---|---|---|
| current observed market price | the origin's bid/ask/mid | no (input) |
| current theoretical fair value | a Q-model price at the origin (Phase 5–6) | no |
| future predicted market price | a method's predictive sample at t + h | forecast |
| predictive distribution | the 200-scenario sample, with PIT and coverage | forecast |
| counterfactual European or American value | the early-exercise premium study (synthetic counterfactuals) | **never** |
| model-implied early-exercise premium | American minus European under matched inputs | **never** |

The target is always the observed (here, simulated observed) mid at t + h.
