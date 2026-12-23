# Phase 8 Architecture G experiments EXP-8-SYN, seed 17 (SYNTHETIC)

> **Synthetic markets only.** These tables show whether the methods and the evaluation discriminate between known dynamics; they say nothing about real-market forecasting performance. Protocol v2: fixed universe, per-target statuses, matched genuine targets in every test, Holm over the whole registered family.

Registrations (sha256): EXP-8-SYN-H1 `6e13e43f3ca6`, EXP-8-SYN-H20 `84c4a984a30d`, EXP-8-SYN-H5 `1ce27aa0bff8`. Market seed 17; fingerprints: sticky_strike `29c6d6b61c50`, sv `69e68123935f`. Python 3.12.3, numpy 2.5.5.

## Leakage checks

| DGP | h | origin | check | pass | untestable | differs |
|---|---|---|---|---|---|---|
| sv | 1 | 600 | L1_truncated | yes | – | – |
| sv | 1 | 600 | L2_perturbed | yes | – | – |
| sv | 1 | 600 | L6_fit_on_training_only | yes | – | – |
| sv | 1 | 900 | L1_truncated | yes | – | – |
| sv | 1 | 900 | L2_perturbed | yes | – | – |
| sv | 1 | 900 | L6_fit_on_training_only | yes | – | – |
| sv | 5 | 600 | L1_truncated | yes | – | – |
| sv | 5 | 600 | L2_perturbed | yes | – | – |
| sv | 5 | 600 | L6_fit_on_training_only | yes | – | – |
| sv | 5 | 900 | L1_truncated | yes | – | – |
| sv | 5 | 900 | L2_perturbed | yes | – | – |
| sv | 5 | 900 | L6_fit_on_training_only | yes | – | – |
| sv | 20 | 600 | L1_truncated | yes | – | – |
| sv | 20 | 600 | L2_perturbed | yes | – | – |
| sv | 20 | 600 | L6_fit_on_training_only | yes | – | – |
| sv | 20 | 900 | L1_truncated | yes | – | – |
| sv | 20 | 900 | L2_perturbed | yes | – | – |
| sv | 20 | 900 | L6_fit_on_training_only | yes | – | – |
| sticky_strike | 1 | 600 | L1_truncated | yes | – | – |
| sticky_strike | 1 | 600 | L2_perturbed | yes | – | – |
| sticky_strike | 1 | 600 | L6_fit_on_training_only | yes | – | – |
| sticky_strike | 1 | 900 | L1_truncated | yes | – | – |
| sticky_strike | 1 | 900 | L2_perturbed | yes | – | – |
| sticky_strike | 1 | 900 | L6_fit_on_training_only | yes | – | – |
| sticky_strike | 5 | 600 | L1_truncated | yes | – | – |
| sticky_strike | 5 | 600 | L2_perturbed | yes | – | – |
| sticky_strike | 5 | 600 | L6_fit_on_training_only | yes | – | – |
| sticky_strike | 5 | 900 | L1_truncated | yes | – | – |
| sticky_strike | 5 | 900 | L2_perturbed | yes | – | – |
| sticky_strike | 5 | 900 | L6_fit_on_training_only | yes | – | – |
| sticky_strike | 20 | 600 | L1_truncated | yes | – | – |
| sticky_strike | 20 | 600 | L2_perturbed | yes | – | – |
| sticky_strike | 20 | 600 | L6_fit_on_training_only | yes | – | – |
| sticky_strike | 20 | 900 | L1_truncated | yes | – | – |
| sticky_strike | 20 | 900 | L2_perturbed | yes | – | – |
| sticky_strike | 20 | 900 | L6_fit_on_training_only | yes | – | – |

## Horizon 1

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 45,429 | 748 | 748.000 | 0.334 | 1.2e-08 | 1.8e-07 | yes |  |
| sv | g_lsc_var_pu | frozen_iv | 45,429 | 748 | 748.000 | 0.335 | 1.1e-09 | 1.9e-08 | yes |  |
| sv | g_lsc_boot | frozen_iv | 45,429 | 748 | 748.000 | 0.059 | 0.004 | 0.032 | yes |  |
| sv | g_mix | frozen_iv | 45,429 | 748 | 748.000 | 0.165 | 2.8e-08 | 3.9e-07 | yes |  |
| sv | g_heston | frozen_iv | 32,998 | 697 | 697.000 | 0.063 | 0.046 | 0.265 | no |  |
| sv | g_lsc_var | garch | 47,242 | 748 | 748.000 | 0.441 | 5.6e-14 | 1e-12 | yes |  |
| sv | g_lsc_var_pu | garch | 47,242 | 748 | 748.000 | 0.444 | 1.6e-15 | 3e-14 | yes |  |
| sv | g_lsc_boot | garch | 47,242 | 748 | 748.000 | 0.203 | 1.2e-09 | 1.9e-08 | yes |  |
| sv | g_mix | garch | 47,242 | 748 | 748.000 | 0.291 | 1.3e-15 | 2.7e-14 | yes |  |
| sv | g_heston | garch | 33,940 | 697 | 697.000 | 0.119 | 0.003 | 0.027 | yes |  |
| sticky_strike | g_lsc_var | frozen_iv | 48,339 | 748 | 748.000 | -0.054 | 0.026 | 0.181 | no |  |
| sticky_strike | g_lsc_var_pu | frozen_iv | 48,339 | 748 | 748.000 | -0.046 | 0.063 | 0.265 | no |  |
| sticky_strike | g_lsc_boot | frozen_iv | 48,339 | 748 | 748.000 | -0.072 | 1.7e-05 | 0.00022 | yes |  |
| sticky_strike | g_mix | frozen_iv | 48,339 | 748 | 748.000 | -0.063 | 0.002 | 0.023 | yes |  |
| sticky_strike | g_heston | frozen_iv | 32,240 | 656 | 656.000 | -0.099 | 0.009 | 0.072 | no |  |
| sticky_strike | g_lsc_var | garch | 49,702 | 748 | 748.000 | -0.041 | 0.177 | 0.354 | no |  |
| sticky_strike | g_lsc_var_pu | garch | 49,702 | 748 | 748.000 | -0.035 | 0.245 | 0.354 | no |  |
| sticky_strike | g_lsc_boot | garch | 49,702 | 748 | 748.000 | -0.052 | 0.044 | 0.265 | no |  |
| sticky_strike | g_mix | garch | 49,702 | 748 | 748.000 | -0.048 | 0.065 | 0.265 | no |  |
| sticky_strike | g_heston | garch | 32,808 | 656 | 656.000 | -0.128 | 0.00041 | 0.005 | yes |  |

### DGP `sv`, h = 1: 47,846 eligible targets, 32,998 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 47,846 | 47,846 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 47,846 | 47,846 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 47,846 | 45,493 | 0 | 2,353 | 0 | 0 | 0 | 0 | 0.951 |
| sticky_strike | 47,846 | 47,242 | 398 | 206 | 0 | 0 | 0 | 0 | 0.987 |
| sticky_moneyness | 47,846 | 47,242 | 398 | 206 | 0 | 0 | 0 | 0 | 0.987 |
| historical_joint | 47,846 | 47,242 | 398 | 206 | 0 | 0 | 0 | 0 | 0.987 |
| garch | 47,846 | 47,242 | 398 | 206 | 0 | 0 | 0 | 0 | 0.987 |
| g_lsc_var | 47,846 | 47,728 | 0 | 118 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_var_pu | 47,846 | 47,728 | 0 | 118 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_boot | 47,846 | 47,728 | 0 | 118 | 0 | 0 | 0 | 0 | 0.998 |
| g_mix | 47,846 | 47,728 | 0 | 118 | 0 | 0 | 0 | 0 | 0.998 |
| g_heston | 47,846 | 33,940 | 0 | 2,015 | 0 | 11,891 | 0 | 0 | 0.709 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 47,846 | – | 7.709 | 14.113 | 0.157 | – | – | – | – |
| persistence_dist | 47,846 | 5.706 | 7.626 | 14.187 | 0.150 | 0.530 | 0.810 | 0.943 | 24.519 |
| frozen_iv | 45,493 | 5.758 | 7.602 | 15.395 | 0.153 | 0.493 | 0.784 | 0.931 | 27.363 |
| sticky_strike | 47,242 | 5.639 | 7.461 | 15.227 | 0.157 | 0.493 | 0.787 | 0.932 | 26.770 |
| sticky_moneyness | 47,242 | 5.682 | 7.473 | 15.264 | 0.157 | 0.484 | 0.770 | 0.922 | 26.261 |
| historical_joint | 47,242 | 5.743 | 7.584 | 18.709 | 0.153 | 0.551 | 0.827 | 0.945 | 29.974 |
| garch | 47,242 | 5.518 | 7.491 | 14.550 | 0.155 | 0.470 | 0.740 | 0.904 | 22.897 |
| g_lsc_var | 47,728 | 5.955 | 7.862 | 17.422 | 0.142 | 0.548 | 0.818 | 0.945 | 30.533 |
| g_lsc_var_pu | 47,728 | 5.956 | 7.869 | 17.475 | 0.144 | 0.552 | 0.821 | 0.946 | 31.000 |
| g_lsc_boot | 47,728 | 5.694 | 7.499 | 16.226 | 0.156 | 0.564 | 0.831 | 0.950 | 30.321 |
| g_mix | 47,728 | 5.796 | 7.659 | 16.761 | 0.146 | 0.555 | 0.828 | 0.951 | 30.679 |
| g_heston | 33,940 | 6.234 | 8.335 | 17.343 | 0.129 | 0.543 | 0.828 | 0.948 | 32.484 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 32,998 | 6.301 | 8.375 | 16.900 |
| g_heston | 32,998 | 6.356 | 8.500 | 17.577 |
| g_lsc_boot | 32,998 | 6.384 | 8.479 | 18.091 |
| g_lsc_var | 32,998 | 6.709 | 8.896 | 19.592 |
| g_lsc_var_pu | 32,998 | 6.702 | 8.904 | 19.607 |
| g_mix | 32,998 | 6.514 | 8.669 | 18.794 |
| garch | 32,998 | 6.237 | 8.467 | 16.477 |
| historical_joint | 32,998 | 6.453 | 8.587 | 21.334 |
| persistence | 32,998 | – | 8.841 | 16.077 |
| persistence_dist | 32,998 | 6.489 | 8.714 | 16.155 |
| sticky_moneyness | 32,998 | 6.372 | 8.441 | 17.000 |
| sticky_strike | 32,998 | 6.322 | 8.427 | 16.951 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 47,640 | 0.008 | 5.502 | 7.469 |
| historical_joint | 47,640 | 0.008 | 5.729 | 7.562 |
| sticky_moneyness | 47,640 | 0.008 | 5.667 | 7.451 |
| sticky_strike | 47,640 | 0.008 | 5.624 | 7.440 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 4,847 | 4,079 | 4,552 | 4,211 | 4,776 | 4,675 | 4,382 | 4,430 | 4,723 | 4,818 |
| g_heston | 2,828 | 3,088 | 3,750 | 3,350 | 3,919 | 3,906 | 3,849 | 3,131 | 3,243 | 2,876 |
| g_lsc_boot | 4,148 | 4,050 | 5,136 | 4,870 | 5,670 | 5,968 | 5,298 | 4,637 | 4,160 | 3,791 |
| g_lsc_var | 4,540 | 4,120 | 5,139 | 4,866 | 5,383 | 5,712 | 5,319 | 4,486 | 4,176 | 3,987 |
| g_lsc_var_pu | 4,415 | 4,109 | 5,094 | 4,896 | 5,485 | 5,811 | 5,251 | 4,551 | 4,174 | 3,942 |
| g_mix | 4,196 | 4,232 | 5,021 | 4,888 | 5,798 | 5,630 | 5,326 | 4,561 | 4,200 | 3,876 |
| garch | 5,805 | 4,109 | 4,314 | 4,231 | 4,656 | 4,596 | 4,439 | 4,680 | 4,148 | 6,264 |
| historical_joint | 4,120 | 4,214 | 4,939 | 4,833 | 5,523 | 5,786 | 5,045 | 4,578 | 4,299 | 3,905 |
| persistence_dist | 4,376 | 4,288 | 4,863 | 4,777 | 5,284 | 5,577 | 4,977 | 4,604 | 4,551 | 4,549 |
| sticky_moneyness | 5,317 | 4,208 | 4,623 | 4,364 | 4,846 | 4,771 | 4,482 | 4,365 | 4,867 | 5,399 |
| sticky_strike | 4,980 | 4,240 | 4,753 | 4,425 | 4,883 | 4,882 | 4,588 | 4,576 | 4,975 | 4,940 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 32,998 | 6.489 | 6.301 | 6.322 | 6.372 | 6.453 | 6.237 | 6.709 | 6.702 | 6.384 | 6.514 | 6.356 |
| maturity=11-25d | 7,305 | 7.532 | 7.252 | 7.265 | 7.301 | 7.525 | 7.163 | 7.733 | 7.732 | 7.375 | 7.533 | 7.356 |
| maturity=<=10d | 3,173 | 10.426 | 9.670 | 9.632 | 9.637 | 9.987 | 9.456 | 10.425 | 10.408 | 9.894 | 10.101 | 9.807 |
| maturity=>25d | 22,520 | 5.596 | 5.517 | 5.550 | 5.611 | 5.607 | 5.483 | 5.854 | 5.846 | 5.568 | 5.677 | 5.545 |
| moneyness=atm | 23,747 | 6.994 | 6.939 | 6.965 | 7.030 | 7.057 | 6.842 | 7.151 | 7.159 | 6.994 | 7.069 | 7.010 |
| moneyness=near | 8,661 | 5.412 | 4.851 | 4.861 | 4.874 | 5.097 | 4.878 | 5.801 | 5.752 | 4.988 | 5.279 | 4.865 |
| moneyness=otm_far | 590 | 1.974 | 1.884 | 1.885 | 1.885 | 2.052 | 1.840 | 2.252 | 2.270 | 2.307 | 2.287 | 1.909 |
| regime=calm | 9,774 | 5.415 | 5.419 | 5.478 | 5.541 | 5.586 | 5.291 | 5.599 | 5.624 | 5.513 | 5.564 | 5.558 |
| regime=normal | 11,483 | 6.267 | 5.994 | 6.012 | 6.085 | 6.137 | 6.031 | 6.191 | 6.193 | 6.095 | 6.154 | 6.120 |
| regime=stressed | 11,741 | 7.600 | 7.334 | 7.328 | 7.344 | 7.485 | 7.225 | 8.140 | 8.099 | 7.391 | 7.656 | 7.251 |
| style=european | 32,998 | 6.489 | 6.301 | 6.322 | 6.372 | 6.453 | 6.237 | 6.709 | 6.702 | 6.384 | 6.514 | 6.356 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 2.880 | 725 |
| frozen_iv | 0.000 | 3,686 |
| sticky_strike | 0.000 | 3,910 |
| sticky_moneyness | 0.000 | 4,558 |
| historical_joint | 0.010 | 8,302 |
| garch | 26.080 | 4,683 |
| g_lsc_var | 0.030 | 4,806 |
| g_lsc_var_pu | 0.180 | 4,532 |
| g_lsc_boot | 0.000 | 4,652 |
| g_mix | 0.020 | 4,637 |
| g_heston | 17.640 | 9,009 |
| (shared) training panel | 0.370 | – |
| (shared) American tables | – | 7,234 |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 47,728 | 0.205 | 0.003 |  |
| g_lsc_var_pu | persistence | 47,728 | 0.213 | 0.002 |  |
| g_lsc_boot | persistence | 47,728 | -0.145 | 7.5e-07 |  |
| g_mix | persistence | 47,728 | 0.002 | 0.951 |  |
| g_heston | persistence | 33,940 | -0.338 | 5.7e-13 |  |
| frozen_iv | persistence | 45,493 | -0.256 | 6.2e-19 |  |

Secondary: parameter and model uncertainty, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 47,728 | 0.002 | 0.742 |  |
| g_mix | g_lsc_var | 47,728 | -0.150 | 1e-05 |  |
| g_mix | g_lsc_boot | 47,728 | 0.089 | 6.9e-05 |  |

### DGP `sticky_strike`, h = 1: 49,935 eligible targets, 32,240 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 49,935 | 49,935 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 49,935 | 49,935 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 49,935 | 48,357 | 0 | 1,578 | 0 | 0 | 0 | 0 | 0.968 |
| sticky_strike | 49,935 | 49,702 | 183 | 50 | 0 | 0 | 0 | 0 | 0.995 |
| sticky_moneyness | 49,935 | 49,702 | 183 | 50 | 0 | 0 | 0 | 0 | 0.995 |
| historical_joint | 49,935 | 49,702 | 183 | 50 | 0 | 0 | 0 | 0 | 0.995 |
| garch | 49,935 | 49,702 | 183 | 50 | 0 | 0 | 0 | 0 | 0.995 |
| g_lsc_var | 49,935 | 49,916 | 0 | 19 | 0 | 0 | 0 | 0 | 1.000 |
| g_lsc_var_pu | 49,935 | 49,916 | 0 | 19 | 0 | 0 | 0 | 0 | 1.000 |
| g_lsc_boot | 49,935 | 49,916 | 0 | 19 | 0 | 0 | 0 | 0 | 1.000 |
| g_mix | 49,935 | 49,916 | 0 | 19 | 0 | 0 | 0 | 0 | 1.000 |
| g_heston | 49,935 | 32,808 | 0 | 4,323 | 0 | 12,804 | 0 | 0 | 0.657 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 49,935 | – | 7.694 | 13.518 | 0.135 | – | – | – | – |
| persistence_dist | 49,935 | 5.623 | 7.571 | 13.425 | 0.129 | 0.475 | 0.786 | 0.943 | 22.354 |
| frozen_iv | 48,357 | 5.511 | 7.433 | 13.440 | 0.131 | 0.435 | 0.730 | 0.902 | 21.869 |
| sticky_strike | 49,702 | 5.402 | 7.285 | 13.163 | 0.134 | 0.438 | 0.734 | 0.904 | 21.567 |
| sticky_moneyness | 49,702 | 5.428 | 7.285 | 13.145 | 0.134 | 0.438 | 0.729 | 0.897 | 21.404 |
| historical_joint | 49,702 | 5.319 | 7.353 | 13.701 | 0.133 | 0.460 | 0.778 | 0.934 | 24.203 |
| garch | 49,702 | 5.410 | 7.346 | 13.049 | 0.128 | 0.463 | 0.753 | 0.906 | 22.117 |
| g_lsc_var | 49,916 | 5.336 | 7.368 | 13.636 | 0.129 | 0.471 | 0.780 | 0.931 | 24.183 |
| g_lsc_var_pu | 49,916 | 5.341 | 7.376 | 13.774 | 0.129 | 0.477 | 0.783 | 0.934 | 24.410 |
| g_lsc_boot | 49,916 | 5.320 | 7.319 | 17.341 | 0.130 | 0.479 | 0.784 | 0.939 | 24.674 |
| g_mix | 49,916 | 5.330 | 7.340 | 14.942 | 0.130 | 0.472 | 0.785 | 0.935 | 24.535 |
| g_heston | 32,808 | 5.955 | 8.228 | 15.537 | 0.115 | 0.496 | 0.801 | 0.947 | 29.153 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 32,240 | 6.125 | 8.303 | 15.211 |
| g_heston | 32,240 | 6.024 | 8.324 | 15.665 |
| g_lsc_boot | 32,240 | 5.994 | 8.325 | 15.688 |
| g_lsc_var | 32,240 | 6.002 | 8.334 | 15.474 |
| g_lsc_var_pu | 32,240 | 6.001 | 8.331 | 15.509 |
| g_mix | 32,240 | 6.016 | 8.348 | 15.682 |
| garch | 32,240 | 6.156 | 8.352 | 14.927 |
| historical_joint | 32,240 | 6.006 | 8.370 | 15.494 |
| persistence | 32,240 | – | 8.829 | 15.517 |
| persistence_dist | 32,240 | 6.430 | 8.661 | 15.402 |
| sticky_moneyness | 32,240 | 6.151 | 8.284 | 15.067 |
| sticky_strike | 32,240 | 6.113 | 8.283 | 15.094 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 49,885 | 0.004 | 5.406 | 7.342 |
| historical_joint | 49,885 | 0.004 | 5.316 | 7.349 |
| sticky_moneyness | 49,885 | 0.004 | 5.427 | 7.282 |
| sticky_strike | 49,885 | 0.004 | 5.400 | 7.282 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 6,324 | 4,643 | 5,091 | 4,125 | 3,770 | 4,103 | 4,284 | 4,558 | 4,918 | 6,541 |
| g_heston | 2,897 | 3,336 | 3,671 | 2,829 | 3,057 | 3,454 | 3,564 | 3,137 | 3,348 | 3,515 |
| g_lsc_boot | 5,229 | 5,336 | 5,371 | 4,583 | 4,491 | 4,847 | 4,985 | 4,836 | 4,942 | 5,296 |
| g_lsc_var | 5,317 | 5,253 | 5,265 | 4,485 | 4,425 | 4,727 | 4,916 | 4,907 | 5,194 | 5,427 |
| g_lsc_var_pu | 5,226 | 5,295 | 5,186 | 4,558 | 4,416 | 4,833 | 4,933 | 4,907 | 5,198 | 5,364 |
| g_mix | 5,239 | 5,196 | 5,379 | 4,435 | 4,685 | 4,825 | 4,821 | 4,801 | 5,199 | 5,336 |
| garch | 5,774 | 4,666 | 5,457 | 4,372 | 4,363 | 4,879 | 4,541 | 4,884 | 4,454 | 6,312 |
| historical_joint | 5,498 | 5,223 | 5,434 | 4,270 | 4,512 | 4,666 | 4,820 | 4,596 | 5,360 | 5,323 |
| persistence_dist | 5,103 | 5,259 | 5,422 | 4,670 | 4,618 | 4,764 | 4,695 | 4,830 | 5,177 | 5,397 |
| sticky_moneyness | 6,523 | 4,626 | 5,235 | 4,346 | 3,952 | 4,238 | 4,382 | 4,683 | 4,964 | 6,753 |
| sticky_strike | 6,371 | 4,772 | 5,270 | 4,294 | 3,966 | 4,227 | 4,465 | 4,672 | 5,003 | 6,662 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 32,240 | 6.430 | 6.125 | 6.113 | 6.151 | 6.006 | 6.156 | 6.002 | 6.001 | 5.994 | 6.016 | 6.024 |
| maturity=11-25d | 7,560 | 7.359 | 6.966 | 6.963 | 7.001 | 6.913 | 6.967 | 6.833 | 6.834 | 6.858 | 6.871 | 6.845 |
| maturity=<=10d | 3,466 | 9.900 | 8.867 | 8.766 | 8.797 | 8.710 | 8.886 | 8.859 | 8.855 | 8.871 | 8.893 | 8.837 |
| maturity=>25d | 21,214 | 5.532 | 5.378 | 5.377 | 5.416 | 5.241 | 5.421 | 5.239 | 5.238 | 5.216 | 5.241 | 5.272 |
| moneyness=atm | 23,968 | 6.760 | 6.551 | 6.538 | 6.575 | 6.417 | 6.571 | 6.420 | 6.418 | 6.406 | 6.436 | 6.450 |
| moneyness=near | 7,830 | 5.649 | 5.040 | 5.032 | 5.074 | 4.957 | 5.107 | 4.908 | 4.911 | 4.931 | 4.925 | 4.937 |
| moneyness=otm_far | 442 | 2.376 | 2.246 | 2.229 | 2.229 | 2.300 | 2.217 | 2.663 | 2.701 | 2.511 | 2.533 | 2.237 |
| regime=calm | 9,525 | 6.309 | 6.009 | 5.994 | 6.030 | 5.883 | 6.120 | 5.915 | 5.909 | 5.885 | 5.922 | 5.994 |
| regime=normal | 12,182 | 6.466 | 6.116 | 6.104 | 6.145 | 5.997 | 6.151 | 5.969 | 5.973 | 5.985 | 6.000 | 6.059 |
| regime=stressed | 10,533 | 6.497 | 6.242 | 6.231 | 6.268 | 6.128 | 6.194 | 6.117 | 6.117 | 6.103 | 6.119 | 6.011 |
| style=european | 32,240 | 6.430 | 6.125 | 6.113 | 6.151 | 6.006 | 6.156 | 6.002 | 6.001 | 5.994 | 6.016 | 6.024 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 2.930 | 732 |
| frozen_iv | 0.000 | 3,918 |
| sticky_strike | 0.000 | 4,092 |
| sticky_moneyness | 0.000 | 4,765 |
| historical_joint | 0.010 | 8,602 |
| garch | 16.860 | 4,906 |
| g_lsc_var | 0.030 | 5,039 |
| g_lsc_var_pu | 0.180 | 4,731 |
| g_lsc_boot | 0.000 | 4,845 |
| g_mix | 0.020 | 4,842 |
| g_heston | 18.080 | 8,872 |
| (shared) training panel | 0.320 | – |
| (shared) American tables | – | 7,650 |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 49,916 | -0.225 | 2e-08 |  |
| g_lsc_var_pu | persistence | 49,916 | -0.213 | 1.9e-07 |  |
| g_lsc_boot | persistence | 49,916 | -0.272 | 7.5e-24 |  |
| g_mix | persistence | 49,916 | -0.253 | 2.6e-14 |  |
| g_heston | persistence | 32,808 | -0.502 | 2.2e-17 |  |
| frozen_iv | persistence | 48,357 | -0.306 | 5.8e-28 |  |

Secondary: parameter and model uncertainty, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 49,916 | 0.007 | 0.051 |  |
| g_mix | g_lsc_var | 49,916 | -0.007 | 0.625 |  |
| g_mix | g_lsc_boot | 49,916 | 0.007 | 0.610 |  |

## Horizon 5

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 41,668 | 740 | 201.378 | 0.845 | 3.1e-05 | 0.00046 | yes |  |
| sv | g_lsc_var_pu | frozen_iv | 41,668 | 740 | 194.911 | 0.857 | 3.1e-05 | 0.00046 | yes |  |
| sv | g_lsc_boot | frozen_iv | 41,668 | 740 | 298.921 | 0.310 | 7.2e-05 | 0.00087 | yes |  |
| sv | g_mix | frozen_iv | 41,668 | 740 | 297.489 | 0.457 | 5.4e-05 | 0.0007 | yes |  |
| sv | g_heston | frozen_iv | 30,576 | 689 | 229.233 | 0.705 | 0.002 | 0.023 | yes |  |
| sv | g_lsc_var | garch | 43,003 | 740 | 188.438 | 1.628 | 6.9e-10 | 1.2e-08 | yes |  |
| sv | g_lsc_var_pu | garch | 43,003 | 740 | 187.108 | 1.642 | 2.6e-10 | 5.2e-09 | yes |  |
| sv | g_lsc_boot | garch | 43,003 | 740 | 243.690 | 1.131 | 3.5e-10 | 6.6e-09 | yes |  |
| sv | g_mix | garch | 43,003 | 740 | 207.872 | 1.254 | 4.3e-10 | 7.7e-09 | yes |  |
| sv | g_heston | garch | 31,194 | 689 | 217.491 | 1.562 | 9.3e-08 | 1.5e-06 | yes |  |
| sticky_strike | g_lsc_var | frozen_iv | 44,422 | 740 | 237.550 | -0.053 | 0.768 | 1.000 | no |  |
| sticky_strike | g_lsc_var_pu | frozen_iv | 44,422 | 740 | 232.054 | -0.025 | 0.890 | 1.000 | no |  |
| sticky_strike | g_lsc_boot | frozen_iv | 44,422 | 740 | 378.432 | -0.068 | 0.115 | 1.000 | no |  |
| sticky_strike | g_mix | frozen_iv | 44,422 | 740 | 330.667 | -0.146 | 0.134 | 1.000 | no |  |
| sticky_strike | g_heston | frozen_iv | 29,803 | 648 | 189.600 | 0.171 | 0.540 | 1.000 | no |  |
| sticky_strike | g_lsc_var | garch | 45,293 | 740 | 257.336 | 0.101 | 0.572 | 1.000 | no |  |
| sticky_strike | g_lsc_var_pu | garch | 45,293 | 740 | 246.071 | 0.132 | 0.472 | 1.000 | no |  |
| sticky_strike | g_lsc_boot | garch | 45,293 | 740 | 261.726 | 0.115 | 0.383 | 1.000 | no |  |
| sticky_strike | g_mix | garch | 45,293 | 740 | 294.382 | 0.015 | 0.908 | 1.000 | no |  |
| sticky_strike | g_heston | garch | 30,103 | 648 | 171.281 | 0.205 | 0.470 | 1.000 | no |  |

### DGP `sv`, h = 5: 43,427 eligible targets, 30,576 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 43,427 | 43,427 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 43,427 | 43,427 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 43,427 | 41,728 | 0 | 1,699 | 0 | 0 | 0 | 0 | 0.961 |
| sticky_strike | 43,427 | 43,003 | 331 | 93 | 0 | 0 | 0 | 0 | 0.990 |
| sticky_moneyness | 43,427 | 43,003 | 331 | 93 | 0 | 0 | 0 | 0 | 0.990 |
| historical_joint | 43,427 | 43,003 | 331 | 93 | 0 | 0 | 0 | 0 | 0.990 |
| garch | 43,427 | 43,003 | 331 | 93 | 0 | 0 | 0 | 0 | 0.990 |
| g_lsc_var | 43,427 | 43,336 | 0 | 91 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_var_pu | 43,427 | 43,336 | 0 | 91 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_boot | 43,427 | 43,336 | 0 | 91 | 0 | 0 | 0 | 0 | 0.998 |
| g_mix | 43,427 | 43,336 | 0 | 91 | 0 | 0 | 0 | 0 | 0.998 |
| g_heston | 43,427 | 31,194 | 0 | 1,835 | 0 | 10,398 | 0 | 0 | 0.718 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 43,427 | – | 24.700 | 63.602 | 0.060 | – | – | – | – |
| persistence_dist | 43,427 | 16.750 | 23.155 | 64.396 | 0.056 | 0.482 | 0.773 | 0.927 | 66.180 |
| frozen_iv | 41,728 | 16.922 | 21.970 | 70.203 | 0.055 | 0.437 | 0.751 | 0.909 | 79.445 |
| sticky_strike | 43,003 | 16.579 | 21.537 | 69.328 | 0.058 | 0.441 | 0.753 | 0.911 | 77.830 |
| sticky_moneyness | 43,003 | 16.674 | 21.627 | 69.413 | 0.058 | 0.435 | 0.737 | 0.902 | 76.035 |
| historical_joint | 43,003 | 16.852 | 21.828 | 73.676 | 0.064 | 0.500 | 0.790 | 0.923 | 85.444 |
| garch | 43,003 | 15.689 | 21.038 | 66.310 | 0.060 | 0.451 | 0.716 | 0.888 | 68.242 |
| g_lsc_var | 43,336 | 17.582 | 22.482 | 75.321 | 0.058 | 0.570 | 0.813 | 0.921 | 94.396 |
| g_lsc_var_pu | 43,336 | 17.572 | 22.404 | 76.363 | 0.062 | 0.581 | 0.822 | 0.925 | 96.948 |
| g_lsc_boot | 43,336 | 17.011 | 22.096 | 74.270 | 0.058 | 0.501 | 0.789 | 0.925 | 87.054 |
| g_mix | 43,336 | 17.142 | 22.130 | 73.961 | 0.064 | 0.542 | 0.802 | 0.925 | 91.045 |
| g_heston | 31,194 | 19.396 | 25.127 | 83.913 | 0.053 | 0.562 | 0.819 | 0.925 | 108.576 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 30,576 | 19.069 | 24.838 | 79.654 |
| g_heston | 30,576 | 19.701 | 25.524 | 84.748 |
| g_lsc_boot | 30,576 | 19.715 | 25.670 | 86.015 |
| g_lsc_var | 30,576 | 20.288 | 25.938 | 86.695 |
| g_lsc_var_pu | 30,576 | 20.270 | 25.897 | 87.794 |
| g_mix | 30,576 | 19.814 | 25.626 | 85.353 |
| garch | 30,576 | 18.166 | 24.272 | 77.267 |
| historical_joint | 30,576 | 19.506 | 25.305 | 85.045 |
| persistence | 30,576 | – | 29.378 | 74.405 |
| persistence_dist | 30,576 | 19.610 | 27.302 | 75.304 |
| sticky_moneyness | 30,576 | 19.234 | 25.026 | 79.922 |
| sticky_strike | 30,576 | 19.126 | 24.910 | 79.817 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 43,334 | 0.008 | 15.649 | 20.988 |
| historical_joint | 43,334 | 0.008 | 16.814 | 21.773 |
| sticky_moneyness | 43,334 | 0.008 | 16.637 | 21.572 |
| sticky_strike | 43,334 | 0.008 | 16.543 | 21.483 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 4,829 | 4,330 | 3,787 | 3,530 | 3,522 | 4,153 | 3,635 | 4,008 | 4,524 | 5,410 |
| g_heston | 2,656 | 2,643 | 3,396 | 2,852 | 3,837 | 4,102 | 3,501 | 3,028 | 2,316 | 2,863 |
| g_lsc_boot | 4,608 | 4,287 | 4,152 | 3,991 | 4,396 | 5,122 | 4,164 | 4,130 | 4,148 | 4,338 |
| g_lsc_var | 3,936 | 3,590 | 4,162 | 4,241 | 5,722 | 5,916 | 5,022 | 3,561 | 3,183 | 4,003 |
| g_lsc_var_pu | 3,784 | 3,512 | 4,240 | 4,277 | 5,689 | 6,138 | 5,097 | 3,484 | 3,304 | 3,811 |
| g_mix | 4,283 | 3,845 | 4,200 | 4,144 | 5,137 | 5,440 | 4,649 | 4,030 | 3,444 | 4,164 |
| garch | 5,789 | 3,422 | 3,728 | 3,635 | 3,589 | 3,843 | 4,219 | 3,989 | 4,521 | 6,268 |
| historical_joint | 4,594 | 4,043 | 4,117 | 3,766 | 4,539 | 4,938 | 4,400 | 4,053 | 4,286 | 4,267 |
| persistence_dist | 4,648 | 4,097 | 4,271 | 3,755 | 4,277 | 4,854 | 4,030 | 4,094 | 4,329 | 5,072 |
| sticky_moneyness | 5,456 | 4,232 | 3,849 | 3,595 | 3,605 | 4,298 | 3,634 | 3,997 | 4,655 | 5,682 |
| sticky_strike | 5,026 | 4,393 | 3,941 | 3,644 | 3,604 | 4,398 | 3,701 | 4,241 | 4,582 | 5,473 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 30,576 | 19.610 | 19.069 | 19.126 | 19.234 | 19.506 | 18.166 | 20.288 | 20.270 | 19.715 | 19.814 | 19.701 |
| maturity=11-25d | 6,853 | 26.861 | 25.875 | 25.838 | 25.895 | 26.635 | 24.655 | 27.491 | 27.435 | 27.044 | 27.091 | 26.740 |
| maturity=<=10d | 1,697 | 33.871 | 31.727 | 31.735 | 31.829 | 32.400 | 29.737 | 33.842 | 34.167 | 33.876 | 33.341 | 32.756 |
| maturity=>25d | 22,026 | 16.255 | 15.977 | 16.066 | 16.192 | 16.294 | 15.255 | 17.003 | 16.971 | 16.344 | 16.508 | 16.505 |
| moneyness=atm | 22,737 | 21.675 | 21.511 | 21.565 | 21.732 | 21.886 | 20.412 | 22.717 | 22.732 | 22.024 | 22.200 | 22.341 |
| moneyness=near | 7,512 | 14.023 | 12.323 | 12.388 | 12.324 | 12.954 | 11.988 | 13.528 | 13.407 | 13.191 | 13.136 | 12.380 |
| moneyness=otm_far | 327 | 4.311 | 4.305 | 4.307 | 4.306 | 4.528 | 3.911 | 6.685 | 6.794 | 9.071 | 7.359 | 4.338 |
| regime=calm | 9,062 | 14.110 | 14.897 | 14.896 | 14.993 | 14.958 | 13.307 | 16.193 | 16.370 | 14.968 | 15.468 | 16.531 |
| regime=normal | 10,660 | 18.746 | 17.867 | 17.953 | 18.179 | 18.370 | 17.455 | 19.485 | 19.526 | 18.370 | 18.703 | 19.023 |
| regime=stressed | 10,854 | 25.049 | 23.735 | 23.809 | 23.812 | 24.417 | 22.921 | 24.496 | 24.258 | 25.000 | 24.535 | 23.015 |
| style=european | 30,576 | 19.610 | 19.069 | 19.126 | 19.234 | 19.506 | 18.166 | 20.288 | 20.270 | 19.715 | 19.814 | 19.701 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 1 |
| persistence_dist | 3.730 | 666 |
| frozen_iv | 0.000 | 4,333 |
| sticky_strike | 0.000 | 4,658 |
| sticky_moneyness | 0.000 | 5,301 |
| historical_joint | 0.010 | 9,592 |
| garch | 32.090 | 5,641 |
| g_lsc_var | 0.030 | 5,387 |
| g_lsc_var_pu | 0.220 | 5,421 |
| g_lsc_boot | 0.010 | 5,440 |
| g_mix | 0.030 | 5,482 |
| g_heston | 0.060 | 9,252 |
| (shared) training panel | 0.150 | – |
| (shared) American tables | – | 33,688 |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 43,336 | -1.449 | 7.6e-06 |  |
| g_lsc_var_pu | persistence | 43,336 | -1.494 | 1.5e-06 |  |
| g_lsc_boot | persistence | 43,336 | -1.814 | 2.4e-19 |  |
| g_mix | persistence | 43,336 | -1.755 | 3.6e-16 |  |
| g_heston | persistence | 31,194 | -3.661 | 1.7e-15 |  |
| frozen_iv | persistence | 41,728 | -2.322 | 1.3e-19 |  |

Secondary: parameter and model uncertainty, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 43,336 | 0.010 | 0.844 |  |
| g_mix | g_lsc_var | 43,336 | -0.364 | 0.00064 |  |
| g_mix | g_lsc_boot | 43,336 | 0.116 | 0.267 |  |

### DGP `sticky_strike`, h = 5: 45,473 eligible targets, 29,803 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 45,473 | 45,473 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 45,473 | 45,473 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 45,473 | 44,439 | 0 | 1,034 | 0 | 0 | 0 | 0 | 0.977 |
| sticky_strike | 45,473 | 45,293 | 165 | 15 | 0 | 0 | 0 | 0 | 0.996 |
| sticky_moneyness | 45,473 | 45,293 | 165 | 15 | 0 | 0 | 0 | 0 | 0.996 |
| historical_joint | 45,473 | 45,293 | 165 | 15 | 0 | 0 | 0 | 0 | 0.996 |
| garch | 45,473 | 45,293 | 165 | 15 | 0 | 0 | 0 | 0 | 0.996 |
| g_lsc_var | 45,473 | 45,455 | 0 | 18 | 0 | 0 | 0 | 0 | 1.000 |
| g_lsc_var_pu | 45,473 | 45,455 | 0 | 18 | 0 | 0 | 0 | 0 | 1.000 |
| g_lsc_boot | 45,473 | 45,455 | 0 | 18 | 0 | 0 | 0 | 0 | 1.000 |
| g_mix | 45,473 | 45,455 | 0 | 18 | 0 | 0 | 0 | 0 | 1.000 |
| g_heston | 45,473 | 30,103 | 0 | 4,098 | 0 | 11,272 | 0 | 0 | 0.662 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 45,473 | – | 22.359 | 53.993 | 0.057 | – | – | – | – |
| persistence_dist | 45,473 | 14.774 | 20.312 | 55.257 | 0.058 | 0.497 | 0.785 | 0.936 | 59.493 |
| frozen_iv | 44,439 | 13.749 | 18.388 | 48.653 | 0.059 | 0.456 | 0.725 | 0.893 | 57.102 |
| sticky_strike | 45,293 | 13.531 | 18.095 | 48.045 | 0.060 | 0.461 | 0.728 | 0.893 | 56.430 |
| sticky_moneyness | 45,293 | 13.610 | 18.123 | 48.034 | 0.060 | 0.461 | 0.725 | 0.887 | 56.076 |
| historical_joint | 45,293 | 13.447 | 18.202 | 49.078 | 0.061 | 0.477 | 0.755 | 0.922 | 61.029 |
| garch | 45,293 | 13.445 | 18.170 | 49.912 | 0.058 | 0.497 | 0.770 | 0.909 | 61.403 |
| g_lsc_var | 45,455 | 13.519 | 18.405 | 50.747 | 0.059 | 0.511 | 0.795 | 0.934 | 67.380 |
| g_lsc_var_pu | 45,455 | 13.561 | 18.435 | 51.369 | 0.059 | 0.523 | 0.802 | 0.938 | 68.907 |
| g_lsc_boot | 45,455 | 13.499 | 18.198 | 51.195 | 0.059 | 0.483 | 0.768 | 0.926 | 62.966 |
| g_mix | 45,455 | 13.416 | 18.195 | 50.641 | 0.058 | 0.507 | 0.787 | 0.938 | 66.123 |
| g_heston | 30,103 | 15.145 | 20.590 | 56.601 | 0.049 | 0.518 | 0.797 | 0.946 | 80.876 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 29,803 | 15.145 | 20.287 | 54.458 |
| g_heston | 29,803 | 15.253 | 20.737 | 56.879 |
| g_lsc_boot | 29,803 | 14.979 | 20.286 | 56.714 |
| g_lsc_var | 29,803 | 15.079 | 20.591 | 57.148 |
| g_lsc_var_pu | 29,803 | 15.139 | 20.626 | 57.679 |
| g_mix | 29,803 | 14.994 | 20.445 | 56.997 |
| garch | 29,803 | 15.101 | 20.434 | 55.561 |
| historical_joint | 29,803 | 14.998 | 20.379 | 55.422 |
| persistence | 29,803 | – | 25.581 | 58.847 |
| persistence_dist | 29,803 | 16.692 | 23.012 | 59.975 |
| sticky_moneyness | 29,803 | 15.215 | 20.255 | 54.296 |
| sticky_strike | 29,803 | 15.105 | 20.226 | 54.393 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 45,458 | 0.004 | 13.425 | 18.143 |
| historical_joint | 45,458 | 0.004 | 13.427 | 18.175 |
| sticky_moneyness | 45,458 | 0.004 | 13.589 | 18.096 |
| sticky_strike | 45,458 | 0.004 | 13.509 | 18.069 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 6,027 | 3,868 | 4,481 | 4,023 | 4,023 | 4,206 | 4,072 | 3,796 | 3,889 | 6,054 |
| g_heston | 2,607 | 2,817 | 3,004 | 2,990 | 2,885 | 3,359 | 3,548 | 2,719 | 2,780 | 3,394 |
| g_lsc_boot | 5,384 | 4,517 | 4,718 | 3,966 | 4,443 | 4,769 | 4,586 | 3,976 | 4,101 | 4,995 |
| g_lsc_var | 4,411 | 4,261 | 4,711 | 4,425 | 4,605 | 5,154 | 4,716 | 4,301 | 4,103 | 4,768 |
| g_lsc_var_pu | 4,231 | 4,277 | 4,694 | 4,602 | 4,623 | 5,195 | 4,791 | 4,386 | 4,070 | 4,586 |
| g_mix | 4,640 | 4,273 | 4,972 | 4,220 | 4,717 | 4,893 | 4,902 | 4,136 | 3,820 | 4,882 |
| garch | 4,922 | 4,156 | 4,424 | 4,475 | 4,310 | 4,722 | 4,648 | 4,342 | 3,968 | 5,326 |
| historical_joint | 5,706 | 4,494 | 4,324 | 3,931 | 4,453 | 4,628 | 4,553 | 4,175 | 3,823 | 5,206 |
| persistence_dist | 4,689 | 4,553 | 4,858 | 4,361 | 4,675 | 4,622 | 4,485 | 4,101 | 4,221 | 4,908 |
| sticky_moneyness | 6,167 | 3,826 | 4,594 | 4,154 | 4,121 | 4,326 | 4,194 | 3,794 | 3,926 | 6,191 |
| sticky_strike | 6,109 | 3,887 | 4,594 | 4,117 | 4,105 | 4,351 | 4,202 | 3,870 | 3,967 | 6,091 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 29,803 | 16.692 | 15.145 | 15.105 | 15.215 | 14.998 | 15.101 | 15.079 | 15.139 | 14.979 | 14.994 | 15.253 |
| maturity=11-25d | 7,186 | 20.927 | 18.092 | 18.041 | 18.146 | 18.197 | 18.078 | 17.939 | 18.072 | 17.943 | 17.912 | 18.157 |
| maturity=<=10d | 1,781 | 32.498 | 27.343 | 27.211 | 27.321 | 26.920 | 26.960 | 28.101 | 28.138 | 27.658 | 27.834 | 27.408 |
| maturity=>25d | 20,836 | 13.880 | 13.087 | 13.058 | 13.170 | 12.875 | 13.061 | 12.980 | 13.016 | 12.873 | 12.890 | 13.213 |
| moneyness=atm | 22,976 | 17.681 | 16.559 | 16.538 | 16.657 | 16.397 | 16.486 | 16.611 | 16.680 | 16.350 | 16.460 | 16.768 |
| moneyness=near | 6,632 | 13.606 | 10.563 | 10.453 | 10.536 | 10.456 | 10.623 | 10.057 | 10.087 | 10.438 | 10.174 | 10.324 |
| moneyness=otm_far | 195 | 5.098 | 4.490 | 4.474 | 4.473 | 4.597 | 4.303 | 5.387 | 5.358 | 7.792 | 6.130 | 4.501 |
| regime=calm | 8,773 | 12.630 | 11.888 | 11.867 | 11.936 | 11.841 | 11.677 | 12.274 | 12.393 | 11.892 | 12.060 | 12.851 |
| regime=normal | 11,285 | 17.868 | 16.446 | 16.431 | 16.571 | 16.117 | 16.565 | 16.252 | 16.299 | 16.148 | 16.213 | 16.828 |
| regime=stressed | 9,745 | 18.987 | 16.572 | 16.485 | 16.597 | 16.544 | 16.490 | 16.247 | 16.268 | 16.402 | 16.224 | 15.593 |
| style=european | 29,803 | 16.692 | 15.145 | 15.105 | 15.215 | 14.998 | 15.101 | 15.079 | 15.139 | 14.979 | 14.994 | 15.253 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 3.210 | 663 |
| frozen_iv | 0.000 | 4,341 |
| sticky_strike | 0.000 | 4,558 |
| sticky_moneyness | 0.000 | 5,152 |
| historical_joint | 0.010 | 9,321 |
| garch | 19.210 | 5,471 |
| g_lsc_var | 0.030 | 5,187 |
| g_lsc_var_pu | 0.200 | 5,242 |
| g_lsc_boot | 0.010 | 5,290 |
| g_mix | 0.030 | 5,354 |
| g_heston | 0.050 | 8,265 |
| (shared) training panel | 0.140 | – |
| (shared) American tables | – | 36,113 |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 45,455 | -2.804 | 8e-12 |  |
| g_lsc_var_pu | persistence | 45,455 | -2.794 | 3.6e-12 |  |
| g_lsc_boot | persistence | 45,455 | -2.936 | 5.4e-18 |  |
| g_mix | persistence | 45,455 | -2.978 | 4.1e-16 |  |
| g_heston | persistence | 30,103 | -4.603 | 8.9e-13 |  |
| frozen_iv | persistence | 44,439 | -3.032 | 2e-19 |  |

Secondary: parameter and model uncertainty, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 45,455 | 0.027 | 0.335 |  |
| g_mix | g_lsc_var | 45,455 | -0.081 | 0.390 |  |
| g_mix | g_lsc_boot | 45,455 | -0.091 | 0.397 |  |

## Horizon 20 (provisional)

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 6,465 | 169 | 67.758 | 4.431 | 0.002 | 0.029 | yes |  |
| sv | g_lsc_var_pu | frozen_iv | 6,465 | 169 | 65.492 | 5.407 | 0.00028 | 0.005 | yes |  |
| sv | g_lsc_boot | frozen_iv | 6,465 | 169 | 49.694 | 2.709 | 2.2e-05 | 0.00043 | yes |  |
| sv | g_mix | frozen_iv | 6,465 | 169 | 103.537 | 3.232 | 3.2e-06 | 6.4e-05 | yes |  |
| sv | g_heston | frozen_iv | 4,723 | 148 | 49.208 | 6.204 | 0.011 | 0.133 | no |  |
| sv | g_lsc_var | garch | 6,490 | 169 | 61.950 | 6.109 | 0.002 | 0.031 | yes |  |
| sv | g_lsc_var_pu | garch | 6,490 | 169 | 57.220 | 7.036 | 0.00069 | 0.012 | yes |  |
| sv | g_lsc_boot | garch | 6,490 | 169 | 66.370 | 4.181 | 0.001 | 0.022 | yes |  |
| sv | g_mix | garch | 6,490 | 169 | 61.974 | 4.819 | 0.002 | 0.029 | yes |  |
| sv | g_heston | garch | 4,735 | 148 | 39.142 | 7.892 | 0.019 | 0.204 | no |  |
| sticky_strike | g_lsc_var | frozen_iv | 6,940 | 169 | 46.812 | 2.040 | 0.345 | 1.000 | no |  |
| sticky_strike | g_lsc_var_pu | frozen_iv | 6,940 | 169 | 46.034 | 2.164 | 0.294 | 1.000 | no |  |
| sticky_strike | g_lsc_boot | frozen_iv | 6,940 | 169 | 64.085 | 0.344 | 0.257 | 1.000 | no |  |
| sticky_strike | g_mix | frozen_iv | 6,940 | 169 | 53.650 | 0.198 | 0.852 | 1.000 | no |  |
| sticky_strike | g_heston | frozen_iv | 4,923 | 148 | 43.415 | -3.043 | 0.432 | 1.000 | no |  |
| sticky_strike | g_lsc_var | garch | 6,974 | 169 | 51.131 | 4.102 | 0.083 | 0.663 | no |  |
| sticky_strike | g_lsc_var_pu | garch | 6,974 | 169 | 49.756 | 4.252 | 0.067 | 0.600 | no |  |
| sticky_strike | g_lsc_boot | garch | 6,974 | 169 | 61.929 | 2.491 | 0.038 | 0.376 | no |  |
| sticky_strike | g_mix | garch | 6,974 | 169 | 59.162 | 2.307 | 0.092 | 0.663 | no |  |
| sticky_strike | g_heston | garch | 4,927 | 148 | 44.733 | -0.247 | 0.931 | 1.000 | no |  |

### DGP `sv`, h = 20: 6,567 eligible targets, 4,723 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,567 | 6,567 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,567 | 6,567 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,567 | 6,473 | 0 | 94 | 0 | 0 | 0 | 0 | 0.986 |
| sticky_strike | 6,567 | 6,490 | 65 | 12 | 0 | 0 | 0 | 0 | 0.988 |
| sticky_moneyness | 6,567 | 6,490 | 65 | 12 | 0 | 0 | 0 | 0 | 0.988 |
| historical_joint | 6,567 | 6,490 | 65 | 12 | 0 | 0 | 0 | 0 | 0.988 |
| garch | 6,567 | 6,490 | 65 | 12 | 0 | 0 | 0 | 0 | 0.988 |
| g_lsc_var | 6,567 | 6,555 | 0 | 12 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_var_pu | 6,567 | 6,555 | 0 | 12 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_boot | 6,567 | 6,555 | 0 | 12 | 0 | 0 | 0 | 0 | 0.998 |
| g_mix | 6,567 | 6,555 | 0 | 12 | 0 | 0 | 0 | 0 | 0.998 |
| g_heston | 6,567 | 4,735 | 0 | 585 | 0 | 1,247 | 0 | 0 | 0.721 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,567 | – | 94.856 | 270.617 | 0.031 | – | – | – | – |
| persistence_dist | 6,567 | 53.509 | 78.141 | 275.010 | 0.018 | 0.445 | 0.740 | 0.895 | 224.264 |
| frozen_iv | 6,473 | 53.060 | 68.579 | 281.807 | 0.019 | 0.432 | 0.699 | 0.852 | 260.133 |
| sticky_strike | 6,490 | 53.724 | 69.434 | 283.182 | 0.019 | 0.429 | 0.693 | 0.848 | 259.641 |
| sticky_moneyness | 6,490 | 53.981 | 69.728 | 282.823 | 0.022 | 0.416 | 0.679 | 0.835 | 253.087 |
| historical_joint | 6,490 | 56.565 | 72.547 | 294.583 | 0.026 | 0.444 | 0.717 | 0.873 | 271.249 |
| garch | 6,490 | 51.274 | 67.488 | 286.580 | 0.028 | 0.409 | 0.739 | 0.899 | 258.697 |
| g_lsc_var | 6,555 | 58.679 | 76.121 | 332.014 | 0.028 | 0.549 | 0.803 | 0.918 | 352.136 |
| g_lsc_var_pu | 6,555 | 59.860 | 76.523 | 346.630 | 0.023 | 0.554 | 0.819 | 0.930 | 376.915 |
| g_lsc_boot | 6,555 | 56.824 | 73.461 | 298.237 | 0.023 | 0.444 | 0.715 | 0.872 | 274.850 |
| g_mix | 6,555 | 57.265 | 74.408 | 314.238 | 0.015 | 0.501 | 0.772 | 0.904 | 317.881 |
| g_heston | 4,735 | 66.907 | 87.537 | 349.443 | 0.011 | 0.538 | 0.809 | 0.925 | 403.193 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 4,723 | 61.075 | 78.699 | 304.303 |
| g_heston | 4,723 | 67.050 | 87.718 | 349.886 |
| g_lsc_boot | 4,723 | 66.611 | 85.907 | 326.681 |
| g_lsc_var | 4,723 | 67.284 | 87.668 | 357.159 |
| g_lsc_var_pu | 4,723 | 68.521 | 88.304 | 371.946 |
| g_mix | 4,723 | 66.147 | 86.236 | 339.085 |
| garch | 4,723 | 59.399 | 77.847 | 319.851 |
| historical_joint | 4,723 | 66.091 | 84.578 | 321.940 |
| persistence | 4,723 | – | 114.811 | 303.393 |
| persistence_dist | 4,723 | 63.789 | 93.729 | 307.259 |
| sticky_moneyness | 4,723 | 62.582 | 80.489 | 306.483 |
| sticky_strike | 4,723 | 62.202 | 80.117 | 306.855 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,555 | 0.010 | 50.959 | 67.119 |
| historical_joint | 6,555 | 0.010 | 56.221 | 72.120 |
| sticky_moneyness | 6,555 | 0.010 | 53.662 | 69.330 |
| sticky_strike | 6,555 | 0.010 | 53.407 | 69.039 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 853 | 595 | 476 | 511 | 501 | 560 | 671 | 525 | 714 | 1,067 |
| g_heston | 390 | 484 | 530 | 451 | 398 | 484 | 615 | 496 | 387 | 500 |
| g_lsc_boot | 912 | 625 | 512 | 506 | 533 | 596 | 739 | 594 | 617 | 921 |
| g_lsc_var | 542 | 554 | 683 | 623 | 602 | 810 | 874 | 685 | 449 | 733 |
| g_lsc_var_pu | 515 | 554 | 659 | 628 | 669 | 917 | 726 | 724 | 503 | 660 |
| g_mix | 670 | 584 | 740 | 496 | 589 | 669 | 817 | 651 | 538 | 801 |
| garch | 798 | 570 | 593 | 459 | 454 | 540 | 556 | 788 | 859 | 873 |
| historical_joint | 863 | 665 | 516 | 525 | 490 | 581 | 704 | 608 | 612 | 926 |
| persistence_dist | 791 | 676 | 613 | 523 | 534 | 620 | 690 | 554 | 674 | 892 |
| sticky_moneyness | 1,000 | 563 | 405 | 514 | 488 | 555 | 689 | 486 | 736 | 1,054 |
| sticky_strike | 897 | 603 | 479 | 498 | 486 | 557 | 689 | 519 | 698 | 1,064 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 4,723 | 63.789 | 61.075 | 62.202 | 62.582 | 66.091 | 59.399 | 67.284 | 68.521 | 66.611 | 66.147 | 67.050 |
| maturity=11-25d | 265 | 122.625 | 114.023 | 113.655 | 113.417 | 118.396 | 111.774 | 121.802 | 122.145 | 124.801 | 120.606 | 111.165 |
| maturity=>25d | 4,458 | 60.292 | 57.927 | 59.144 | 59.560 | 62.982 | 56.286 | 64.043 | 65.333 | 63.152 | 62.910 | 64.427 |
| moneyness=atm | 3,868 | 71.014 | 68.704 | 69.992 | 70.487 | 74.098 | 66.683 | 75.911 | 77.311 | 74.710 | 74.422 | 75.997 |
| moneyness=near | 850 | 31.240 | 26.688 | 27.091 | 26.948 | 30.014 | 26.576 | 28.401 | 28.903 | 30.107 | 28.847 | 26.710 |
| moneyness=otm_far | 5 | 8.076 | 4.636 | 4.636 | 4.636 | 5.295 | 4.488 | 3.449 | 3.681 | 7.395 | 5.274 | 3.388 |
| regime=calm | 1,250 | 42.661 | 45.190 | 44.415 | 44.488 | 44.894 | 40.498 | 54.957 | 57.459 | 45.250 | 48.436 | 55.651 |
| regime=normal | 1,718 | 67.368 | 65.235 | 66.371 | 67.211 | 69.590 | 62.132 | 72.131 | 72.206 | 70.614 | 71.968 | 74.319 |
| regime=stressed | 1,755 | 75.334 | 68.316 | 70.790 | 70.936 | 77.764 | 70.186 | 71.319 | 72.792 | 77.908 | 73.064 | 68.052 |
| style=european | 4,723 | 63.789 | 61.075 | 62.202 | 62.582 | 66.091 | 59.399 | 67.284 | 68.521 | 66.611 | 66.147 | 67.050 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 2.130 | 111 |
| frozen_iv | 0.000 | 712 |
| sticky_strike | 0.000 | 730 |
| sticky_moneyness | 0.000 | 854 |
| historical_joint | 0.010 | 1,482 |
| garch | 24.780 | 939 |
| g_lsc_var | 0.030 | 905 |
| g_lsc_var_pu | 0.180 | 908 |
| g_lsc_boot | 0.000 | 835 |
| g_mix | 0.020 | 902 |
| g_heston | 14.100 | 1,442 |
| (shared) training panel | 0.120 | – |
| (shared) American tables | – | 32,412 |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 6,555 | -11.342 | 0.001 |  |
| g_lsc_var_pu | persistence | 6,555 | -10.826 | 0.002 |  |
| g_lsc_boot | persistence | 6,555 | -14.028 | 3.9e-12 |  |
| g_mix | persistence | 6,555 | -12.885 | 2.1e-07 |  |
| g_heston | persistence | 4,735 | -27.098 | 1.8e-06 |  |
| frozen_iv | persistence | 6,473 | -17.476 | 3.9e-12 |  |

Secondary: parameter and model uncertainty, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 6,555 | 0.934 | 0.064 |  |
| g_mix | g_lsc_var | 6,555 | -1.137 | 0.216 |  |
| g_mix | g_lsc_boot | 6,555 | 0.505 | 0.558 |  |

### DGP `sticky_strike`, h = 20: 6,979 eligible targets, 4,923 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,979 | 6,979 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,979 | 6,979 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,979 | 6,940 | 0 | 39 | 0 | 0 | 0 | 0 | 0.994 |
| sticky_strike | 6,979 | 6,974 | 5 | 0 | 0 | 0 | 0 | 0 | 0.999 |
| sticky_moneyness | 6,979 | 6,974 | 5 | 0 | 0 | 0 | 0 | 0 | 0.999 |
| historical_joint | 6,979 | 6,974 | 5 | 0 | 0 | 0 | 0 | 0 | 0.999 |
| garch | 6,979 | 6,974 | 5 | 0 | 0 | 0 | 0 | 0 | 0.999 |
| g_lsc_var | 6,979 | 6,979 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| g_lsc_var_pu | 6,979 | 6,979 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| g_lsc_boot | 6,979 | 6,979 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| g_mix | 6,979 | 6,979 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| g_heston | 6,979 | 4,927 | 0 | 669 | 0 | 1,383 | 0 | 0 | 0.706 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,979 | – | 84.483 | 242.769 | 0.026 | – | – | – | – |
| persistence_dist | 6,979 | 46.503 | 67.817 | 227.350 | 0.024 | 0.505 | 0.794 | 0.927 | 183.424 |
| frozen_iv | 6,940 | 40.529 | 54.424 | 192.270 | 0.030 | 0.439 | 0.688 | 0.851 | 148.924 |
| sticky_strike | 6,974 | 39.767 | 53.337 | 189.959 | 0.031 | 0.443 | 0.692 | 0.852 | 147.595 |
| sticky_moneyness | 6,974 | 40.034 | 53.634 | 190.549 | 0.030 | 0.440 | 0.685 | 0.847 | 147.036 |
| historical_joint | 6,974 | 40.454 | 54.810 | 193.942 | 0.030 | 0.437 | 0.722 | 0.864 | 162.618 |
| garch | 6,974 | 37.593 | 48.513 | 209.429 | 0.029 | 0.499 | 0.788 | 0.918 | 211.578 |
| g_lsc_var | 6,979 | 42.834 | 55.531 | 236.663 | 0.026 | 0.524 | 0.800 | 0.889 | 219.597 |
| g_lsc_var_pu | 6,979 | 43.144 | 55.742 | 244.399 | 0.033 | 0.544 | 0.813 | 0.913 | 235.537 |
| g_lsc_boot | 6,979 | 40.747 | 55.032 | 197.717 | 0.031 | 0.440 | 0.732 | 0.868 | 163.069 |
| g_mix | 6,979 | 40.565 | 53.777 | 213.656 | 0.021 | 0.497 | 0.783 | 0.885 | 192.249 |
| g_heston | 4,927 | 42.511 | 56.262 | 215.604 | 0.025 | 0.517 | 0.786 | 0.928 | 242.893 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 4,923 | 45.878 | 60.940 | 219.512 |
| g_heston | 4,923 | 42.538 | 56.297 | 215.690 |
| g_lsc_boot | 4,923 | 46.342 | 62.428 | 226.822 |
| g_lsc_var | 4,923 | 49.004 | 62.970 | 271.330 |
| g_lsc_var_pu | 4,923 | 49.586 | 63.840 | 279.912 |
| g_mix | 4,923 | 46.496 | 61.577 | 245.159 |
| garch | 4,923 | 43.087 | 55.629 | 233.823 |
| historical_joint | 4,923 | 46.056 | 62.321 | 222.439 |
| persistence | 4,923 | – | 98.733 | 272.232 |
| persistence_dist | 4,923 | 53.075 | 77.893 | 254.845 |
| sticky_moneyness | 4,923 | 45.532 | 60.208 | 218.156 |
| sticky_strike | 4,923 | 45.185 | 59.903 | 217.682 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,979 | 0.00072 | 37.569 | 48.481 |
| historical_joint | 6,979 | 0.00072 | 40.427 | 54.771 |
| sticky_moneyness | 6,979 | 0.00072 | 40.007 | 53.596 |
| sticky_strike | 6,979 | 0.00072 | 39.740 | 53.299 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 1,003 | 580 | 592 | 641 | 490 | 654 | 678 | 532 | 635 | 1,135 |
| g_heston | 418 | 473 | 513 | 456 | 491 | 554 | 596 | 401 | 407 | 618 |
| g_lsc_boot | 931 | 724 | 639 | 586 | 524 | 667 | 735 | 536 | 726 | 911 |
| g_lsc_var | 639 | 595 | 597 | 715 | 723 | 805 | 856 | 578 | 727 | 744 |
| g_lsc_var_pu | 572 | 603 | 607 | 751 | 731 | 897 | 834 | 622 | 651 | 711 |
| g_mix | 716 | 673 | 618 | 616 | 698 | 742 | 818 | 622 | 709 | 767 |
| garch | 623 | 529 | 744 | 634 | 663 | 732 | 713 | 785 | 719 | 832 |
| historical_joint | 963 | 714 | 621 | 533 | 538 | 690 | 681 | 600 | 676 | 958 |
| persistence_dist | 695 | 749 | 734 | 686 | 717 | 776 | 689 | 602 | 621 | 710 |
| sticky_moneyness | 1,008 | 558 | 590 | 658 | 499 | 642 | 680 | 533 | 635 | 1,171 |
| sticky_strike | 995 | 572 | 576 | 663 | 497 | 649 | 706 | 528 | 658 | 1,130 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 4,923 | 53.075 | 45.878 | 45.185 | 45.532 | 46.056 | 43.087 | 49.004 | 49.586 | 46.342 | 46.496 | 42.538 |
| maturity=11-25d | 389 | 77.981 | 67.992 | 67.248 | 67.203 | 67.725 | 62.246 | 75.420 | 75.156 | 69.778 | 68.975 | 71.621 |
| maturity=>25d | 4,534 | 50.938 | 43.980 | 43.292 | 43.672 | 44.197 | 41.443 | 46.737 | 47.392 | 44.332 | 44.568 | 40.043 |
| moneyness=atm | 4,178 | 56.650 | 50.781 | 50.096 | 50.482 | 51.027 | 47.589 | 54.618 | 55.270 | 51.338 | 51.714 | 47.303 |
| moneyness=near | 745 | 33.024 | 18.382 | 17.641 | 17.768 | 18.177 | 17.839 | 17.522 | 17.710 | 18.325 | 17.237 | 15.818 |
| regime=calm | 1,455 | 31.254 | 29.393 | 29.091 | 29.155 | 29.249 | 27.169 | 31.960 | 31.758 | 29.908 | 29.084 | 34.894 |
| regime=normal | 1,844 | 41.648 | 35.340 | 35.028 | 35.369 | 34.815 | 36.228 | 39.881 | 41.644 | 35.074 | 38.049 | 39.390 |
| regime=stressed | 1,624 | 85.598 | 72.612 | 71.136 | 71.744 | 73.876 | 65.135 | 74.633 | 74.576 | 73.862 | 71.688 | 52.961 |
| style=european | 4,923 | 53.075 | 45.878 | 45.185 | 45.532 | 46.056 | 43.087 | 49.004 | 49.586 | 46.342 | 46.496 | 42.538 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 1.900 | 109 |
| frozen_iv | 0.000 | 693 |
| sticky_strike | 0.000 | 702 |
| sticky_moneyness | 0.000 | 840 |
| historical_joint | 0.010 | 1,457 |
| garch | 15.730 | 920 |
| g_lsc_var | 0.030 | 889 |
| g_lsc_var_pu | 0.180 | 895 |
| g_lsc_boot | 0.000 | 827 |
| g_mix | 0.020 | 893 |
| g_heston | 17.900 | 1,405 |
| (shared) training panel | 0.110 | – |
| (shared) American tables | – | 32,887 |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 6,979 | -19.463 | 7.6e-07 |  |
| g_lsc_var_pu | persistence | 6,979 | -19.455 | 2.2e-07 |  |
| g_lsc_boot | persistence | 6,979 | -19.890 | 2.1e-07 |  |
| g_mix | persistence | 6,979 | -20.871 | 1.1e-09 |  |
| g_heston | persistence | 4,927 | -42.471 | 3.4e-06 |  |
| frozen_iv | persistence | 6,940 | -20.476 | 6.4e-07 |  |

Secondary: parameter and model uncertainty, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 6,979 | 0.137 | 0.709 |  |
| g_mix | g_lsc_var | 6,979 | -1.808 | 0.122 |  |
| g_mix | g_lsc_boot | 6,979 | -0.142 | 0.896 |  |

## Early-exercise premium (synthetic counterfactuals; never targets)

DGP `sv`:

| group | n | median /hs | p90 /hs |
|---|---|---|---|
| ETF|listed american|call|atm|div_before_expiry=False | 223 | 0.000 | 0.000 |
| ETF|listed american|call|atm|div_before_expiry=True | 223 | 0.174 | 1.204 |
| ETF|listed american|call|near|div_before_expiry=False | 67 | 0.000 | 0.000 |
| ETF|listed american|call|near|div_before_expiry=True | 32 | 0.067 | 1.111 |
| ETF|listed american|call|otm_far|div_before_expiry=False | 1 | 0.000 | 0.000 |
| ETF|listed american|put|atm|div_before_expiry=False | 213 | 0.172 | 0.879 |
| ETF|listed american|put|atm|div_before_expiry=True | 228 | 0.225 | 0.809 |
| ETF|listed american|put|near|div_before_expiry=False | 54 | 0.191 | 0.465 |
| ETF|listed american|put|near|div_before_expiry=True | 29 | 0.153 | 0.295 |
| ETF|listed american|put|otm_far|div_before_expiry=False | 4 | 0.132 | 0.155 |
| ETF|listed american|put|otm_far|div_before_expiry=True | 1 | 0.119 | 0.119 |
| IDX|listed european|call|atm|div_before_expiry=False | 1,261 | 0.000 | 9.3e-10 |
| IDX|listed european|call|near|div_before_expiry=False | 464 | 0.000 | 2e-10 |
| IDX|listed european|call|otm_far|div_before_expiry=False | 33 | 0.000 | 5.7e-10 |
| IDX|listed european|put|atm|div_before_expiry=False | 1,283 | 0.219 | 0.989 |
| IDX|listed european|put|near|div_before_expiry=False | 447 | 0.105 | 0.544 |
| IDX|listed european|put|otm_far|div_before_expiry=False | 36 | 0.118 | 0.214 |

DGP `sticky_strike`:

| group | n | median /hs | p90 /hs |
|---|---|---|---|
| ETF|listed american|call|atm|div_before_expiry=False | 263 | 0.000 | 0.000 |
| ETF|listed american|call|atm|div_before_expiry=True | 249 | 0.175 | 0.910 |
| ETF|listed american|call|near|div_before_expiry=False | 63 | 0.000 | 0.000 |
| ETF|listed american|call|near|div_before_expiry=True | 30 | 0.166 | 0.929 |
| ETF|listed american|call|otm_far|div_before_expiry=False | 11 | 0.000 | 0.000 |
| ETF|listed american|call|otm_far|div_before_expiry=True | 1 | 0.532 | 0.532 |
| ETF|listed american|put|atm|div_before_expiry=False | 258 | 0.169 | 0.605 |
| ETF|listed american|put|atm|div_before_expiry=True | 247 | 0.168 | 0.485 |
| ETF|listed american|put|near|div_before_expiry=False | 60 | 0.153 | 0.456 |
| ETF|listed american|put|near|div_before_expiry=True | 22 | 0.182 | 0.253 |
| ETF|listed american|put|otm_far|div_before_expiry=False | 11 | 0.064 | 0.135 |
| IDX|listed european|call|atm|div_before_expiry=False | 1,340 | 0.000 | 1.2e-07 |
| IDX|listed european|call|near|div_before_expiry=False | 463 | 0.000 | 3.1e-09 |
| IDX|listed european|call|otm_far|div_before_expiry=False | 37 | 0.000 | 1.9e-12 |
| IDX|listed european|put|atm|div_before_expiry=False | 1,338 | 0.179 | 0.508 |
| IDX|listed european|put|near|div_before_expiry=False | 441 | 0.105 | 0.423 |
| IDX|listed european|put|otm_far|div_before_expiry=False | 48 | 0.095 | 0.188 |

