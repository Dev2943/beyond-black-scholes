# Phase 8 risk register

| id | risk | severity | mitigation / status |
|---|---|---|---|
| R-8-01 | **Synthetic worlds favour some designs.** `sv` is a Heston world, so g_heston's Q model is the true family there (its parameters are still calibrated); `sticky_strike` is not | High if read as a real-world ranking | results are read as "does the method discriminate and at what cost", never as which model is right in markets; g_heston is reported separately per world |
| R-8-02 | **The LSC state is a low-order approximation** of the smile; wings and term structure beyond a log-linear slope are not modelled | Medium | the scenario volatility is anchored to each contract's own volatility, so only the state's CHANGE matters; LSC residuals are a Phase 9 candidate |
| R-8-03 | **Heston identification:** κ and θ trade off (EXP-8 `sv`: κ 3.5, θ 0.032 against the true Q values 2.5 and 0.04; ρ −0.67 and ξ 0.51 close). In `sticky_strike`, where Heston is misspecified, κ reached its upper bound 15 | Medium | the median of 5 calibrations; structural parameters fixed per market; the filtered state absorbs level errors; diagnostics reported |
| R-8-04 | **g_heston cannot price American contracts** (no validated 2D Heston American engine) | Medium: half the universe | explicit ABSTAIN, counted in availability; the selection rule judges it on the targets it is meant for |
| R-8-05 | **Real-data cost not yet measured:** American tables per origin and target date on about 54 contracts per day over 9 years | Medium | the panel is small by design; tables are cached and shared; the first `evaluate` run reports cost; batch on the Mac |
| R-8-06 | **One constant index dividend yield** (2015–2017 mean) for SPX on real data | Medium for long-dated or deep contracts | a registered approximation; a day-dependent yield (like `rate_on`) is the next interface step if the validation shows parity errors |
| R-8-07 | **SPX AM and SPXW PM settlement pooled** under one underlying label | Low with at least 5 days to expiry | settlement is a contract attribute in the normalized data; a stratum can separate them |
| R-8-08 | **Regime strata use terciles over the evaluated sample** (reporting only) | Low | no method sees them; the definition (trailing 21-day realized volatility) is observable and works the same on real data |
| R-8-09 | **Seven of ten Phase 8 sources are unread** | Medium | open verification tasks (`sources.md`); no claim rests on their contents |
| R-8-10 | **Model selection on synthetic data can mislead** | High if used for production | the registered rule makes synthetic justification necessary, not sufficient; production needs the real protocol and the Phase 10 holdout (`product-notes.md`) |
| R-8-11 | **The `rate_on` interface addition** could change Phase 7 results | Low | markets without it keep their constant rate; the American table key now includes the rate, with identical values for the synthetic markets; the full suite passes |
| R-8-12 | **Liquidity stratum degenerate** on the common sample: every common target's half-spread exceeds the pre-set 0.05 threshold | Low (descriptive) | reported as found; a real-data registration should set the threshold from the training distribution of half-spreads |
| R-8-13 | **Common sample European-only** because g_heston abstains on American contracts | Medium for the strata tables | the primary tests are pairwise matched (American contracts included wherever both methods forecast them); own-genuine tables include them |
| R-8-14 | **Engineering smoke before registration** (seed 99, 400 days) printed performance tables before EXP-8 was registered | Low | the specification, the selection rule and the family generator predate the smoke; the strongest benchmark followed the specification's rule from R2; disclosed |
| R-8-15 | **No G method justified** on synthetic data | – (a finding) | reported as such; the platform keeps the benchmark forecasts (`product-notes.md`) |

