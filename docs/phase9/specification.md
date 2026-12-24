# Phase 9 specification: machine-learning and hybrid option-price forecasts

**Question.** Do machine-learning and hybrid models forecast future option prices better than
the strongest simple benchmarks, for American and European options?

**Status of evidence.** Everything here runs on synthetic markets only. No real-market
result exists, and none will be produced before a real-data protocol and experiment are
registered by the owner (`real-data.md`).

## 1. Reconciliation with the roadmap

| source | requirement | where it is met |
|---|---|---|
| roadmap row 9 | "ML residuals and averaging, only after G is evaluated without them"; acceptance "each component passes ablation" | G was evaluated without ML in Phase 8 (EXP-8-SYN; R1 after the PR #11 review). Residual models (§2.3) and averaging (§2.5) are here; every component has a registered ablation (secondary S2) |
| REQ-L10 | "ML only after G" | as above |
| Phase 9 approval §4 | priorities 1–6 (regularized linear and nonlinear baselines; GBDT where justified; residual learning on validated engines; joint returns and surface changes; quantile or distributional forecasts; ensembles selected on training and validation data only); no neural network unless justified | §2, §4 |
| §5 | point-in-time features with explicit availability policies; no fabricated intraday or order-book data | §3, `amopt.forecasting.features` |
| §6 | direct, state-then-repricing and benchmark-plus-residual architectures; cost, calibration, failures, interpretability, accuracy; optional constraints, never silent clipping | §2, §5 |
| §7 | h = 1 and 5 primary, 20 provisional; walk-forward with nested selection; training-only preprocessing; L1–L9; fixed universes; matched comparisons; calibration; pre-registration; failed results preserved; holdout untouched | §4, §6, `configs/phase9/EXP-9-SYN-H*.toml` |
| §8 | 16 GiB Mac: a synthetic dry run, compute and storage estimates, a small real-data smoke test, a registered historical workflow, aggregate-only results | `real-data.md` |
| §9 | product objective | `product-notes.md` |

**The original scope was "ML residuals and averaging".** The approval widened it to direct
and state-then-repricing architectures as well. Both are included, but the roadmap's order
is kept: the residual and pooled forms are built on the benchmarks and validated engines,
not instead of them.

## 2. Architectures and methods

All methods return N = 200 joint draws per origin under the protocol-v2 interface. Units:
h-day mid changes in origin half-spreads (direct), or log implied volatilities (residual).

### 2.1 Direct price-change prediction
y = (mid[t+h] − mid[t]) / half[t]. A location-scale model gives the predictive distribution:

    y | x = μ(x) + exp(s(x)) · ε,

- μ is ridge (`ml_direct_ridge`), ridge on a quadratic basis of eight core features
  (`ml_direct_quad`), or histogram gradient boosting (`ml_direct_gbdt`);
- s is a ridge model (penalty 0.01 on standardized features) of log|residual| on the inner
  validation block;
- ε is drawn from the standardized inner-validation residuals.

Residuals come from rows the mean model did not see (split-conformal in spirit). Draws are
prices: mid[t] + half[t] · y. The evaluator scores them as drawn (`Draws.price`): no
repricing and no clipping.

**Constraints (§6; corrected after the PR #12 audit E).** The direct models use only
**partial bounds**: the part of the option's price bounds that is known at the origin.
- **Non-negativity:** a price is at least 0.
- **A put's upper bound under the frozen origin curve:** K e^{−rτ'} for a European put and K
  for an American put, with τ' the maturity left at t + h. When r < 0 the European bound is
  ABOVE K, because a European put can then be worth more than its strike; the American
  bound stays K, since immediate exercise caps it. The European bound is conditional on the
  frozen-rate convention: if rates move, the true bound moves with them.

The **full, scenario-dependent bounds** are NOT imposed, because they depend on S at t + h
and the discount factor at t + h, which are unknown at t. These include a call at most S,
a call at least S − K·DF, and American values at least the intrinsic value.

The evaluator counts unconstrained draws outside the partial bounds
(`bound_violation_draws`). The registered constrained variant `ml_direct_gbdt_c` projects
draws onto the partial bounds; this projection is **not arbitrage enforcement** and is not
described as such. Its ablation against `ml_direct_gbdt` (S2) measures what the projection
does. The repricing architectures (§2.2, §2.3) obtain every bound from the validated
engines instead. No registered result is clipped or tuned retrospectively.

### 2.2 State forecasting, then risk-neutral repricing
`ml_state_ridge` forecasts the h-day change of each underlying's LSC surface state (level,
skew, curvature, term; Phase 8) by ridge regression on twelve underlying features. Draws are
**joint**: one inner-validation day supplies both the underlying's h-day return and the
state's residual vector, so return–surface co-movement is kept (priority 4). Repricing is
as in Architecture G, with the validated engines:

    σ' = σ_own · exp(L(x', m', τ') − L(x_t, m_t, τ_t)).

### 2.3 Benchmark plus ML residual on a validated engine
`ml_resid_ridge` and `ml_resid_gbdt` learn the change of the contract's own log implied
volatility. Frozen IV is the case where that change is zero. Scenario spots are
bootstrapped as for frozen IV, and every draw is repriced by Black-Scholes or the
dividend-aware American tables, so engine bounds and early exercise hold by construction.

### 2.4 Quantile and distributional forecasts
Every ML method is distributional (§2.1). `ml_direct_gbdt_noscale` (a constant scale) is
the ablation that tests whether modelling the scale helps. Linear quantile regression was
considered and not registered: on 10⁴–10⁵ training rows per fold, its linear-programming
fit costs more than the location-scale model, and it gives no joint draws across targets.

### 2.5 Ensembles
`ml_ens` is a linear pool (a mixture of draws) of:
- an unconditional member (inner-training changes, which is probabilistic persistence in
  these units);
- the ridge location-scale model;
- the GBDT location-scale model.

Weights lie on a 0.1 simplex grid and minimize CRPS on the inner validation block. The
members are the inner-training fits, so the weights are chosen on data the members did not
see.

## 3. Features (`amopt.forecasting.features.FEATURES`)

Each feature declares its group, source and availability. Everything is computed from
History(t) and the snapshots up to day t, so it is available at the origin (the next
session's open).

| group | features | availability |
|---|---|---|
| returns, historical volatility | 1-, 5-, 21-day returns; 5-, 21-, 63-day realized volatility (dividend-adjusted, dividends known at t) | closing spots up to t |
| implied-volatility surface | LSC level, skew, curvature, term; 1- and 5-day level changes | snapshots of t, t − 1, t − 5 |
| contract | forward moneyness, time to expiry and after h, call, American, own log IV, intrinsic share | contract terms; the snapshot of t; the zero curve of t |
| Greeks | delta, γS²σ²T, vega·σ/price, h-day theta in half-spreads (European Black-Scholes at our own IV; European-equivalent for American contracts) | as above |
| liquidity | relative spread, log half-spread, log mid; volume and open interest **only where the market supplies them** (none in synthetic markets: never fabricated; open interest only with an as-of date before t, L3) | the snapshot of t |
| rates, dividends | zero rate at maturity; PV of dividends to expiry and dividends in (t, t + h], over S | the curve of t; dividends declared by t, ex-dates declared, scheduled or forecast (PR #11 review B) |
| model outputs | surface (LSC) value minus the European value at own IV; own IV minus 21-day realized volatility; early-exercise premium (American quote minus its European value at the same IV), in half-spreads | as above |

No vendor implied volatility or Greek is used (L9). No intraday or order-book data is used.

## 4. Learners and nested selection (`amopt.forecasting.learners`)

- **Preprocessing:** fitted on training rows only. Missing values get the training median
  plus a missing indicator; values are winsorized at the training 1%/99% and standardized.
- **Ridge:** closed form, with the intercept unpenalized; λ ∈ {1e-4, …, 10} by inner
  validation MSE.
- **GBDT:** squared loss, 32 training-quantile bins, depth 3, learning rate 0.05, at least 50
  rows per leaf, L2 penalty 1, row subsampling 0.8, at most 300 trees. Early stopping (30
  trees of patience) on the inner validation block picks the tree count, and the model is
  refitted on all training rows at that count. Written in numpy (about 150 lines, unit
  tested); this avoids a scikit-learn dependency, which the project's minimal-dependency
  policy would otherwise need justified.
- **Nested selection:** in each walk-forward fold, training origins s satisfy s + h ≤ cutoff.
  The last quarter of training origin days forms the inner validation block, and
  inner-training rows end h days before it. Penalties, tree counts, scale models, residual
  pools and ensemble weights come from this split; the mean models are then refitted on all
  training rows.
- **Fixed, not tuned:** every hyperparameter above, the feature set, and the minimum sample
  sizes (2,000 training rows; 120 state rows per underlying) are fixed in the code before
  registration.

**Why no neural network.** None is registered. A neural network is justified only if
flexible but simpler learners show structure that they cannot capture. That requires GBDT
to beat ridge (S2) AND ridge-based models to beat the benchmarks. Without that evidence, a
network adds cost, variance and tuning freedom (architecture, optimizer, early stopping)
that the nested design would have to control, with no expected gain. The condition is
recorded for Phase 10 planning: it is not an automatic next step.

## 5. What is compared (registered)

- **Benchmarks:** persistence (point), probabilistic persistence, frozen IV, and GARCH, the
  strongest Phase 7/8 method. GARCH has the lowest mean own-genuine CRPS per half-spread in
  EXP-8-SYN at h = 1 and 5 over both worlds (10.016) among methods with full coverage; the
  strongest Architecture G method, g_lsc_boot (10.381), is compared in S3. Both were fixed
  from EXP-8-SYN before any Phase 9 market existed.
- **Primary family:** seven candidates (`ml_direct_ridge`, `ml_direct_quad`,
  `ml_direct_gbdt`, `ml_resid_ridge`, `ml_resid_gbdt`, `ml_state_ridge`, `ml_ens`) × three
  benchmarks (persistence_dist, frozen_iv, garch) × two worlds = 42 two-sided DM tests on
  CRPS per half-spread over matched genuine targets, Holm over all 42, per horizon.
- **Secondary:** S1 per exercise style; S2 ablations; S3 against g_lsc_boot; S4 point
  accuracy; S5 calibration; S6 availability, failures and bound violations; S7 cost; S8
  interpretability; S9 the promotion rule.
- **Promotion rule (S9):** a method is promoted on synthetic data only if it beats all three
  benchmarks (Holm-rejected, negative mean difference) at h = 1 and h = 5 in both worlds,
  with:
  - genuine coverage of at least 95% of frozen IV's;
  - 80% interval coverage in [0.75, 0.85];
  - numerical and error statuses on at most 1% of targets;
  - forecast time at most 20× frozen IV's.

  Promotion on synthetic data is necessary, never sufficient, for a real-data claim.

## 6. Validity controls

- **L1, L2, L6** (`forecast_eval.leakage_checks`) for every configured method, ML included:
  future deleted and future perturbed (rates, dividend amounts, declaration dates and
  ex-dates included, after the PR #11 review), and fits on truncated data.
- **L3, L4, L5, L7, L8, L9** (`validation.ml_audit`) for every ML method:
  - L3: open interest only with an earlier as-of date;
  - L4: the dividend policy;
  - L5: no contract listed after the origin;
  - L7: no target among the features, by name and by value (|corr| < 0.999 over training rows);
  - L8: training ends at least h before the origin;
  - L9: no vendor IV or Greeks.
- Fixed universe, per-target statuses, matched genuine comparisons, Holm over the registered
  family, failed results preserved, and the sealed 250-day holdout untouched (protocol v2).
- The registrations (`configs/phase9/EXP-9-SYN-H{1,5,20}.toml`) precede the seed-29 markets.
  The dry run (`--smoke`, seed 98) also runs after registration and prints no performance
  number (lesson R-8-14).
