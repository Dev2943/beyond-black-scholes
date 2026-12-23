# Phase 7 protocol-v2 replication EXP-7-SYN-R2, seed 13 (SYNTHETIC)

> **Synthetic markets only.** These tables show whether the methods and the evaluation discriminate between known dynamics; they say nothing about real-market forecasting performance. Protocol v2: fixed universe, per-target statuses, matched genuine targets in every test, Holm over the whole registered family.

Registrations (sha256): EXP-7-SYN-R2-H1 `b1cd32db8e29`, EXP-7-SYN-R2-H20 `846c211210cc`, EXP-7-SYN-R2-H5 `6aeb9c52f615`. Market seed 13; fingerprints: sticky_strike `8a905c7de7ab`, sv `fd499c23bc22`. Python 3.12.3, numpy 2.5.5.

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
| sv | frozen_iv | persistence_dist | 42,801 | 748 | 748.000 | -0.150 | 3.3e-14 | 3.9e-13 | yes |  |
| sv | sticky_strike | frozen_iv | 42,305 | 748 | 748.000 | 0.085 | 0.000 | 0.000 | yes |  |
| sv | sticky_moneyness | frozen_iv | 42,305 | 748 | 748.000 | 0.175 | 0.000 | 0.000 | yes |  |
| sv | historical_joint | frozen_iv | 42,305 | 748 | 748.000 | 0.118 | 5.4e-10 | 5.4e-09 | yes |  |
| sv | garch | frozen_iv | 42,305 | 748 | 748.000 | 0.080 | 0.00067 | 0.005 | yes |  |
| sv | pca | frozen_iv | 42,305 | 748 | 748.000 | 0.187 | 0.000 | 0.000 | yes |  |
| sv | var | frozen_iv | 42,305 | 748 | 748.000 | 0.270 | 0.000 | 0.000 | yes |  |
| sv | har_rv | frozen_iv | 42,305 | 748 | 748.000 | -0.054 | 0.060 | 0.213 | no |  |
| sticky_strike | frozen_iv | persistence_dist | 47,099 | 748 | 748.000 | -0.139 | 1.8e-13 | 2e-12 | yes |  |
| sticky_strike | sticky_strike | frozen_iv | 46,725 | 748 | 748.000 | -0.006 | 0.007 | 0.041 | yes |  |
| sticky_strike | sticky_moneyness | frozen_iv | 46,725 | 748 | 748.000 | 0.018 | 2.6e-09 | 2.3e-08 | yes |  |
| sticky_strike | historical_joint | frozen_iv | 46,725 | 748 | 748.000 | -0.069 | 0.00068 | 0.005 | yes |  |
| sticky_strike | garch | frozen_iv | 46,725 | 748 | 748.000 | -0.048 | 0.053 | 0.213 | no |  |
| sticky_strike | pca | frozen_iv | 46,725 | 748 | 748.000 | 0.004 | 0.892 | 0.892 | no |  |
| sticky_strike | var | frozen_iv | 46,577 | 748 | 748.000 | 0.025 | 0.368 | 0.736 | no |  |
| sticky_strike | har_rv | frozen_iv | 46,725 | 748 | 748.000 | -0.063 | 0.014 | 0.069 | no |  |

### DGP `sv`, h = 1: 46,001 eligible targets, 42,305 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 46,001 | 46,001 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 46,001 | 46,001 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 46,001 | 42,801 | 0 | 3,200 | 0 | 0 | 0 | 0 | 0.930 |
| sticky_strike | 46,001 | 45,227 | 496 | 278 | 0 | 0 | 0 | 0 | 0.983 |
| sticky_moneyness | 46,001 | 45,227 | 496 | 278 | 0 | 0 | 0 | 0 | 0.983 |
| historical_joint | 46,001 | 45,227 | 496 | 278 | 0 | 0 | 0 | 0 | 0.983 |
| garch | 46,001 | 45,227 | 496 | 278 | 0 | 0 | 0 | 0 | 0.983 |
| pca | 46,001 | 45,227 | 0 | 774 | 0 | 0 | 0 | 0 | 0.983 |
| var | 46,001 | 45,227 | 0 | 774 | 0 | 0 | 0 | 0 | 0.983 |
| har_rv | 46,001 | 45,227 | 496 | 278 | 0 | 0 | 0 | 0 | 0.983 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 46,001 | – | 7.022 | 13.647 | 0.186 | – | – | – | – |
| persistence_dist | 46,001 | 5.258 | 6.967 | 13.678 | 0.179 | 0.532 | 0.803 | 0.940 | 22.006 |
| frozen_iv | 42,801 | 5.265 | 7.036 | 14.224 | 0.175 | 0.503 | 0.784 | 0.920 | 23.504 |
| sticky_strike | 45,227 | 5.178 | 6.951 | 14.168 | 0.180 | 0.497 | 0.782 | 0.918 | 22.791 |
| sticky_moneyness | 45,227 | 5.289 | 6.965 | 14.205 | 0.180 | 0.486 | 0.753 | 0.885 | 21.950 |
| historical_joint | 45,227 | 5.201 | 7.073 | 14.562 | 0.181 | 0.545 | 0.825 | 0.941 | 25.527 |
| garch | 45,227 | 5.205 | 6.985 | 14.176 | 0.176 | 0.462 | 0.744 | 0.880 | 20.702 |
| pca | 45,227 | 5.258 | 7.009 | 14.306 | 0.179 | 0.514 | 0.781 | 0.912 | 23.212 |
| var | 45,227 | 5.364 | 7.183 | 14.770 | 0.165 | 0.506 | 0.766 | 0.903 | 22.955 |
| har_rv | 45,227 | 5.051 | 6.940 | 13.985 | 0.182 | 0.492 | 0.782 | 0.920 | 22.354 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 42,305 | 5.291 | 7.074 | 14.293 |
| garch | 42,305 | 5.424 | 7.276 | 14.615 |
| har_rv | 42,305 | 5.261 | 7.227 | 14.417 |
| historical_joint | 42,305 | 5.409 | 7.366 | 15.009 |
| pca | 42,305 | 5.472 | 7.300 | 14.748 |
| persistence | 42,305 | – | 7.384 | 14.171 |
| persistence_dist | 42,305 | 5.515 | 7.323 | 14.203 |
| sticky_moneyness | 42,305 | 5.506 | 7.252 | 14.645 |
| sticky_strike | 42,305 | 5.388 | 7.238 | 14.606 |
| var | 42,305 | 5.584 | 7.481 | 15.228 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 45,723 | 0.011 | 5.180 | 6.952 |
| har_rv | 45,723 | 0.011 | 5.025 | 6.907 |
| historical_joint | 45,723 | 0.011 | 5.178 | 7.039 |
| sticky_moneyness | 45,723 | 0.011 | 5.264 | 6.930 |
| sticky_strike | 45,723 | 0.011 | 5.155 | 6.917 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 4,620 | 3,967 | 4,112 | 3,930 | 4,301 | 5,079 | 4,361 | 3,993 | 3,977 | 4,461 |
| garch | 5,718 | 4,206 | 4,634 | 3,874 | 4,323 | 4,619 | 4,156 | 3,895 | 4,109 | 5,693 |
| har_rv | 5,135 | 4,397 | 4,732 | 4,098 | 4,483 | 4,925 | 4,431 | 4,219 | 4,244 | 4,563 |
| historical_joint | 4,169 | 3,969 | 5,053 | 4,413 | 5,434 | 5,527 | 4,615 | 4,388 | 4,063 | 3,596 |
| pca | 4,910 | 4,065 | 4,582 | 4,348 | 5,004 | 5,555 | 4,472 | 3,704 | 3,784 | 4,803 |
| persistence_dist | 4,283 | 4,137 | 4,522 | 4,507 | 5,003 | 5,666 | 4,948 | 4,187 | 4,140 | 4,608 |
| sticky_moneyness | 5,600 | 4,022 | 4,316 | 4,101 | 4,549 | 5,012 | 4,405 | 3,755 | 4,023 | 5,444 |
| sticky_strike | 4,915 | 4,265 | 4,557 | 4,118 | 4,606 | 5,092 | 4,494 | 4,080 | 4,300 | 4,800 |
| var | 5,313 | 3,973 | 4,350 | 4,239 | 4,653 | 5,229 | 4,657 | 3,801 | 3,934 | 5,078 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | pca | var | har_rv |
|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 4,618 | 3.336 | 3.334 | 3.384 | 3.399 | 3.470 | 3.296 | 3.504 | 3.518 | 3.245 |
| american_exdiv_in_horizon=False | 8,786 | 3.774 | 3.732 | 3.771 | 3.805 | 3.819 | 3.704 | 3.900 | 3.934 | 3.630 |
| american_exdiv_in_horizon=True | 135 | 4.576 | 4.309 | 4.315 | 4.342 | 4.463 | 4.402 | 4.418 | 4.433 | 4.392 |
| american_put | 4,303 | 4.269 | 4.177 | 4.203 | 4.258 | 4.214 | 4.164 | 4.340 | 4.395 | 4.067 |
| half_spread=tight | 5,995 | 4.195 | 4.134 | 4.190 | 4.240 | 4.236 | 4.144 | 4.373 | 4.416 | 4.060 |
| half_spread=wide | 36,310 | 5.733 | 5.483 | 5.586 | 5.715 | 5.602 | 5.635 | 5.653 | 5.776 | 5.459 |
| maturity=11-25d | 10,249 | 5.926 | 5.709 | 5.827 | 5.920 | 5.873 | 5.807 | 5.950 | 6.093 | 5.633 |
| maturity=<=10d | 4,105 | 8.521 | 8.102 | 8.164 | 8.192 | 8.222 | 7.958 | 8.146 | 8.253 | 7.826 |
| maturity=>25d | 27,951 | 4.922 | 4.726 | 4.819 | 4.960 | 4.825 | 4.911 | 4.903 | 5.005 | 4.748 |
| moneyness=atm | 34,907 | 5.997 | 5.776 | 5.882 | 5.999 | 5.907 | 5.909 | 5.973 | 6.095 | 5.745 |
| moneyness=near | 7,048 | 3.327 | 3.082 | 3.137 | 3.263 | 3.135 | 3.218 | 3.188 | 3.252 | 3.058 |
| moneyness=otm_far | 350 | 1.483 | 1.490 | 1.493 | 1.493 | 1.535 | 1.440 | 1.500 | 1.521 | 1.382 |
| style=american | 8,921 | 3.786 | 3.741 | 3.779 | 3.813 | 3.829 | 3.715 | 3.907 | 3.941 | 3.641 |
| style=european | 33,384 | 5.977 | 5.706 | 5.818 | 5.958 | 5.831 | 5.880 | 5.890 | 6.022 | 5.694 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | – |
| persistence_dist | 4.100 | – |
| frozen_iv | 0.010 | – |
| sticky_strike | 0.000 | – |
| sticky_moneyness | 0.000 | – |
| historical_joint | 0.010 | – |
| garch | 28.320 | – |
| pca | 0.070 | – |
| var | 0.100 | – |
| har_rv | 0.970 | – |
| (shared) training panel | – | – |
| (shared) American tables | – | – |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| frozen_iv | persistence | 42,801 | -0.213 | 3.2e-11 |  |
| persistence_dist | persistence | 46,001 | -0.037 | 7.2e-12 |  |

Secondary: with fallbacks, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| sticky_strike | frozen_iv | 42,801 | 0.076 | 0.000 |  |
| sticky_moneyness | frozen_iv | 42,801 | 0.162 | 0.000 |  |
| historical_joint | frozen_iv | 42,801 | 0.110 | 1.5e-09 |  |
| garch | frozen_iv | 42,801 | 0.064 | 0.005 |  |
| har_rv | frozen_iv | 42,801 | -0.069 | 0.015 |  |

### DGP `sticky_strike`, h = 1: 49,046 eligible targets, 46,577 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 49,046 | 49,046 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 49,046 | 49,046 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 49,046 | 47,099 | 0 | 1,947 | 0 | 0 | 0 | 0 | 0.960 |
| sticky_strike | 49,046 | 48,524 | 374 | 148 | 0 | 0 | 0 | 0 | 0.989 |
| sticky_moneyness | 49,046 | 48,524 | 374 | 148 | 0 | 0 | 0 | 0 | 0.989 |
| historical_joint | 49,046 | 48,524 | 374 | 148 | 0 | 0 | 0 | 0 | 0.989 |
| garch | 49,046 | 48,524 | 374 | 148 | 0 | 0 | 0 | 0 | 0.989 |
| pca | 49,046 | 48,524 | 0 | 522 | 0 | 0 | 0 | 0 | 0.989 |
| var | 49,046 | 48,353 | 0 | 693 | 0 | 0 | 0 | 0 | 0.986 |
| har_rv | 49,046 | 48,524 | 374 | 148 | 0 | 0 | 0 | 0 | 0.989 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 49,046 | – | 7.807 | 15.080 | 0.143 | – | – | – | – |
| persistence_dist | 49,046 | 5.747 | 7.645 | 14.945 | 0.140 | 0.463 | 0.767 | 0.929 | 20.920 |
| frozen_iv | 47,099 | 5.682 | 7.636 | 14.910 | 0.138 | 0.399 | 0.693 | 0.872 | 19.717 |
| sticky_strike | 48,524 | 5.567 | 7.482 | 14.610 | 0.141 | 0.402 | 0.696 | 0.874 | 19.364 |
| sticky_moneyness | 48,524 | 5.597 | 7.482 | 14.581 | 0.141 | 0.401 | 0.693 | 0.867 | 19.167 |
| historical_joint | 48,524 | 5.477 | 7.491 | 15.035 | 0.144 | 0.453 | 0.739 | 0.918 | 22.353 |
| garch | 48,524 | 5.533 | 7.502 | 14.849 | 0.142 | 0.474 | 0.760 | 0.904 | 22.150 |
| pca | 48,524 | 5.527 | 7.511 | 14.520 | 0.131 | 0.428 | 0.718 | 0.900 | 20.719 |
| var | 48,353 | 5.576 | 7.577 | 14.742 | 0.133 | 0.426 | 0.720 | 0.895 | 20.658 |
| har_rv | 48,524 | 5.512 | 7.460 | 14.609 | 0.141 | 0.464 | 0.748 | 0.892 | 21.269 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 46,577 | 5.706 | 7.669 | 14.971 |
| garch | 46,577 | 5.664 | 7.679 | 15.110 |
| har_rv | 46,577 | 5.643 | 7.635 | 14.864 |
| historical_joint | 46,577 | 5.602 | 7.666 | 15.298 |
| pca | 46,577 | 5.655 | 7.687 | 14.773 |
| persistence | 46,577 | – | 8.033 | 15.407 |
| persistence_dist | 46,577 | 5.909 | 7.862 | 15.268 |
| sticky_moneyness | 46,577 | 5.729 | 7.657 | 14.835 |
| sticky_strike | 46,577 | 5.697 | 7.657 | 14.865 |
| var | 46,577 | 5.696 | 7.742 | 14.977 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 48,898 | 0.008 | 5.519 | 7.483 |
| har_rv | 48,898 | 0.008 | 5.498 | 7.440 |
| historical_joint | 48,898 | 0.008 | 5.464 | 7.471 |
| sticky_moneyness | 48,898 | 0.008 | 5.582 | 7.462 |
| sticky_strike | 48,898 | 0.008 | 5.552 | 7.462 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 7,218 | 4,852 | 4,041 | 3,114 | 4,396 | 4,122 | 3,418 | 4,119 | 4,758 | 7,061 |
| garch | 5,590 | 4,862 | 4,731 | 4,099 | 5,252 | 5,253 | 4,420 | 3,998 | 4,451 | 5,868 |
| har_rv | 6,028 | 4,611 | 4,284 | 3,895 | 5,009 | 5,357 | 4,581 | 3,883 | 4,903 | 5,973 |
| historical_joint | 6,209 | 4,876 | 4,803 | 3,738 | 4,477 | 4,931 | 4,430 | 4,313 | 4,525 | 6,222 |
| pca | 5,907 | 4,390 | 4,239 | 3,770 | 4,016 | 4,523 | 4,248 | 4,670 | 5,195 | 7,566 |
| persistence_dist | 5,677 | 5,168 | 4,877 | 4,158 | 4,520 | 4,957 | 4,547 | 4,520 | 5,072 | 5,550 |
| sticky_moneyness | 7,426 | 4,999 | 4,145 | 3,239 | 4,563 | 4,255 | 3,517 | 4,254 | 4,799 | 7,327 |
| sticky_strike | 7,355 | 5,024 | 4,192 | 3,240 | 4,546 | 4,258 | 3,539 | 4,265 | 4,867 | 7,238 |
| var | 6,292 | 4,752 | 4,257 | 3,651 | 4,039 | 4,580 | 4,237 | 4,452 | 5,014 | 7,079 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | pca | var | har_rv |
|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 5,609 | 3.428 | 3.362 | 3.362 | 3.361 | 3.423 | 3.353 | 3.560 | 3.523 | 3.347 |
| american_exdiv_in_horizon=False | 10,762 | 3.943 | 3.925 | 3.926 | 3.937 | 3.918 | 3.876 | 4.007 | 3.989 | 3.870 |
| american_exdiv_in_horizon=True | 114 | 4.641 | 4.579 | 4.568 | 4.589 | 4.560 | 4.389 | 4.698 | 4.882 | 4.655 |
| american_put | 5,267 | 4.507 | 4.539 | 4.539 | 4.564 | 4.460 | 4.444 | 4.498 | 4.505 | 4.445 |
| half_spread=tight | 7,745 | 4.255 | 4.209 | 4.209 | 4.225 | 4.194 | 4.162 | 4.327 | 4.301 | 4.158 |
| half_spread=wide | 38,832 | 6.239 | 6.005 | 5.994 | 6.029 | 5.883 | 5.963 | 5.920 | 5.975 | 5.939 |
| maturity=11-25d | 12,072 | 6.043 | 5.775 | 5.779 | 5.809 | 5.765 | 5.761 | 5.782 | 5.830 | 5.726 |
| maturity=<=10d | 5,127 | 9.085 | 8.471 | 8.382 | 8.408 | 8.352 | 8.257 | 8.323 | 8.438 | 8.299 |
| maturity=>25d | 29,378 | 5.299 | 5.196 | 5.195 | 5.228 | 5.056 | 5.171 | 5.138 | 5.163 | 5.145 |
| moneyness=atm | 34,524 | 6.208 | 6.093 | 6.080 | 6.108 | 5.986 | 6.046 | 6.024 | 6.100 | 6.018 |
| moneyness=near | 11,239 | 5.250 | 4.766 | 4.768 | 4.812 | 4.662 | 4.737 | 4.761 | 4.698 | 4.735 |
| moneyness=otm_far | 814 | 2.326 | 2.317 | 2.298 | 2.309 | 2.340 | 2.233 | 2.393 | 2.353 | 2.275 |
| style=american | 10,876 | 3.950 | 3.932 | 3.932 | 3.944 | 3.925 | 3.881 | 4.014 | 3.999 | 3.879 |
| style=european | 35,701 | 6.505 | 6.247 | 6.235 | 6.273 | 6.113 | 6.207 | 6.155 | 6.214 | 6.180 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | – |
| persistence_dist | 4.370 | – |
| frozen_iv | 0.000 | – |
| sticky_strike | 0.000 | – |
| sticky_moneyness | 0.000 | – |
| historical_joint | 0.010 | – |
| garch | 25.230 | – |
| pca | 0.070 | – |
| var | 0.100 | – |
| har_rv | 1.020 | – |
| (shared) training panel | – | – |
| (shared) American tables | – | – |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| frozen_iv | persistence | 47,099 | -0.258 | 1.5e-22 |  |
| persistence_dist | persistence | 49,046 | -0.123 | 4.6e-49 |  |

Secondary: with fallbacks, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| sticky_strike | frozen_iv | 47,099 | -0.006 | 0.003 |  |
| sticky_moneyness | frozen_iv | 47,099 | 0.017 | 6e-10 |  |
| historical_joint | frozen_iv | 47,099 | -0.065 | 0.001 |  |
| garch | frozen_iv | 47,099 | -0.048 | 0.050 |  |
| har_rv | frozen_iv | 47,099 | -0.063 | 0.013 |  |

## Horizon 5

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | frozen_iv | persistence_dist | 39,235 | 740 | 223.109 | -0.628 | 7.3e-07 | 9.5e-06 | yes |  |
| sv | sticky_strike | frozen_iv | 38,810 | 740 | 293.547 | 0.046 | 3.3e-08 | 4.6e-07 | yes |  |
| sv | sticky_moneyness | frozen_iv | 38,810 | 740 | 260.770 | 0.292 | 0.000 | 0.000 | yes |  |
| sv | historical_joint | frozen_iv | 38,810 | 740 | 503.196 | 0.366 | 1.8e-11 | 2.8e-10 | yes |  |
| sv | garch | frozen_iv | 38,810 | 740 | 338.998 | -0.080 | 0.387 | 0.820 | no |  |
| sv | pca | frozen_iv | 38,810 | 740 | 288.404 | 0.380 | 5.2e-05 | 0.00052 | yes |  |
| sv | var | frozen_iv | 38,810 | 740 | 226.046 | 0.679 | 2e-05 | 0.00022 | yes |  |
| sv | har_rv | frozen_iv | 38,810 | 740 | 254.282 | 0.132 | 0.436 | 0.820 | no |  |
| sticky_strike | frozen_iv | persistence_dist | 43,208 | 740 | 222.876 | -0.587 | 1.1e-05 | 0.00013 | yes |  |
| sticky_strike | sticky_strike | frozen_iv | 42,883 | 740 | 192.107 | -0.011 | 0.273 | 0.820 | no |  |
| sticky_strike | sticky_moneyness | frozen_iv | 42,883 | 740 | 149.970 | 0.046 | 0.011 | 0.071 | no |  |
| sticky_strike | historical_joint | frozen_iv | 42,883 | 740 | 360.413 | -0.295 | 0.00026 | 0.002 | yes |  |
| sticky_strike | garch | frozen_iv | 42,883 | 740 | 348.818 | -0.275 | 0.008 | 0.067 | no |  |
| sticky_strike | pca | frozen_iv | 42,883 | 740 | 195.114 | -0.489 | 0.010 | 0.071 | no |  |
| sticky_strike | var | frozen_iv | 42,770 | 740 | 206.392 | -0.273 | 0.141 | 0.562 | no |  |
| sticky_strike | har_rv | frozen_iv | 42,883 | 740 | 339.091 | -0.272 | 0.022 | 0.112 | no |  |

### DGP `sv`, h = 5: 41,663 eligible targets, 38,810 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 41,663 | 41,663 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 41,663 | 41,663 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 41,663 | 39,235 | 0 | 2,428 | 0 | 0 | 0 | 0 | 0.942 |
| sticky_strike | 41,663 | 41,080 | 425 | 158 | 0 | 0 | 0 | 0 | 0.986 |
| sticky_moneyness | 41,663 | 41,080 | 425 | 158 | 0 | 0 | 0 | 0 | 0.986 |
| historical_joint | 41,663 | 41,080 | 425 | 158 | 0 | 0 | 0 | 0 | 0.986 |
| garch | 41,663 | 41,080 | 425 | 158 | 0 | 0 | 0 | 0 | 0.986 |
| pca | 41,663 | 41,080 | 0 | 583 | 0 | 0 | 0 | 0 | 0.986 |
| var | 41,663 | 41,080 | 0 | 583 | 0 | 0 | 0 | 0 | 0.986 |
| har_rv | 41,663 | 41,080 | 425 | 158 | 0 | 0 | 0 | 0 | 0.986 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 41,663 | – | 19.073 | 46.371 | 0.092 | – | – | – | – |
| persistence_dist | 41,663 | 13.037 | 17.969 | 46.818 | 0.079 | 0.561 | 0.823 | 0.944 | 57.486 |
| frozen_iv | 39,235 | 12.592 | 16.466 | 47.520 | 0.093 | 0.562 | 0.807 | 0.917 | 64.267 |
| sticky_strike | 41,080 | 12.266 | 16.064 | 46.681 | 0.097 | 0.565 | 0.808 | 0.918 | 62.387 |
| sticky_moneyness | 41,080 | 12.585 | 16.211 | 47.044 | 0.098 | 0.550 | 0.773 | 0.884 | 60.372 |
| historical_joint | 41,080 | 12.624 | 16.455 | 49.868 | 0.092 | 0.607 | 0.847 | 0.944 | 71.423 |
| garch | 41,080 | 12.144 | 15.850 | 48.384 | 0.090 | 0.511 | 0.764 | 0.894 | 57.610 |
| pca | 41,080 | 12.588 | 16.436 | 47.826 | 0.092 | 0.568 | 0.792 | 0.914 | 62.469 |
| var | 41,080 | 12.989 | 17.194 | 49.088 | 0.076 | 0.531 | 0.766 | 0.895 | 59.707 |
| har_rv | 41,080 | 12.398 | 16.680 | 48.849 | 0.095 | 0.512 | 0.813 | 0.936 | 65.108 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 38,810 | 12.663 | 16.566 | 47.763 |
| garch | 38,810 | 12.605 | 16.443 | 49.730 |
| har_rv | 38,810 | 12.883 | 17.324 | 50.209 |
| historical_joint | 38,810 | 13.094 | 17.080 | 51.251 |
| pca | 38,810 | 13.061 | 17.064 | 49.154 |
| persistence | 38,810 | – | 20.042 | 47.977 |
| persistence_dist | 38,810 | 13.641 | 18.857 | 48.439 |
| sticky_moneyness | 38,810 | 13.063 | 16.832 | 48.349 |
| sticky_strike | 38,810 | 12.726 | 16.677 | 47.976 |
| var | 38,810 | 13.483 | 17.852 | 50.452 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 41,505 | 0.010 | 12.076 | 15.765 |
| har_rv | 41,505 | 0.010 | 12.323 | 16.583 |
| historical_joint | 41,505 | 0.010 | 12.557 | 16.361 |
| sticky_moneyness | 41,505 | 0.010 | 12.518 | 16.120 |
| sticky_strike | 41,505 | 0.010 | 12.203 | 15.974 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 3,687 | 3,035 | 4,126 | 4,046 | 4,413 | 4,944 | 4,507 | 3,971 | 2,753 | 3,753 |
| garch | 4,883 | 3,259 | 3,772 | 3,640 | 4,474 | 4,862 | 4,259 | 3,791 | 3,456 | 4,684 |
| har_rv | 3,948 | 4,674 | 4,768 | 3,905 | 4,657 | 4,933 | 3,674 | 3,655 | 3,324 | 3,542 |
| historical_joint | 3,327 | 3,198 | 4,380 | 4,682 | 5,249 | 5,566 | 5,194 | 3,852 | 2,751 | 2,881 |
| pca | 4,310 | 3,330 | 3,830 | 4,069 | 5,450 | 5,752 | 4,374 | 3,129 | 2,764 | 4,072 |
| persistence_dist | 3,662 | 3,714 | 3,901 | 3,855 | 4,783 | 5,392 | 5,262 | 4,024 | 3,495 | 3,575 |
| sticky_moneyness | 4,648 | 2,970 | 4,094 | 4,295 | 4,658 | 5,071 | 4,409 | 3,785 | 2,605 | 4,545 |
| sticky_strike | 3,884 | 3,195 | 4,287 | 4,331 | 4,722 | 5,160 | 4,661 | 4,144 | 2,842 | 3,854 |
| var | 5,020 | 3,208 | 3,670 | 3,876 | 4,459 | 4,873 | 4,905 | 3,708 | 2,909 | 4,452 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | pca | var | har_rv |
|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 4,157 | 7.345 | 7.469 | 7.475 | 7.531 | 7.715 | 7.355 | 7.751 | 7.698 | 7.319 |
| american_exdiv_in_horizon=False | 7,176 | 8.039 | 7.978 | 7.978 | 8.063 | 8.190 | 7.879 | 8.195 | 8.151 | 7.657 |
| american_exdiv_in_horizon=True | 710 | 9.925 | 9.969 | 9.965 | 10.010 | 10.135 | 10.047 | 9.987 | 9.970 | 9.631 |
| american_put | 3,729 | 9.172 | 8.925 | 8.917 | 9.026 | 9.089 | 8.876 | 9.031 | 9.002 | 8.409 |
| half_spread=tight | 5,172 | 8.828 | 8.728 | 8.723 | 8.843 | 8.917 | 8.657 | 8.981 | 8.936 | 8.400 |
| half_spread=wide | 33,638 | 14.382 | 13.268 | 13.341 | 13.712 | 13.736 | 13.212 | 13.689 | 14.182 | 13.572 |
| maturity=11-25d | 9,517 | 16.155 | 14.967 | 15.089 | 15.333 | 15.656 | 14.890 | 15.642 | 16.241 | 14.645 |
| maturity=<=10d | 2,183 | 21.292 | 19.816 | 19.774 | 19.806 | 20.364 | 19.466 | 19.619 | 20.307 | 18.496 |
| maturity=>25d | 27,110 | 12.143 | 11.278 | 11.329 | 11.723 | 11.609 | 11.250 | 11.627 | 11.966 | 11.812 |
| moneyness=atm | 32,742 | 14.916 | 13.906 | 13.974 | 14.335 | 14.385 | 13.825 | 14.351 | 14.817 | 14.103 |
| moneyness=near | 5,978 | 6.835 | 6.013 | 6.049 | 6.260 | 6.177 | 6.079 | 6.160 | 6.344 | 6.365 |
| moneyness=otm_far | 90 | 2.221 | 2.163 | 2.164 | 2.167 | 2.599 | 2.006 | 2.234 | 2.319 | 1.895 |
| style=american | 7,886 | 8.209 | 8.157 | 8.157 | 8.238 | 8.365 | 8.074 | 8.356 | 8.315 | 7.835 |
| style=european | 30,924 | 15.027 | 13.812 | 13.891 | 14.293 | 14.300 | 13.760 | 14.261 | 14.801 | 14.170 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | – |
| persistence_dist | 4.380 | – |
| frozen_iv | 0.010 | – |
| sticky_strike | 0.000 | – |
| sticky_moneyness | 0.000 | – |
| historical_joint | 0.010 | – |
| garch | 31.110 | – |
| pca | 0.080 | – |
| var | 0.110 | – |
| har_rv | 1.090 | – |
| (shared) training panel | – | – |
| (shared) American tables | – | – |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| frozen_iv | persistence | 39,235 | -2.418 | 9.8e-19 |  |
| persistence_dist | persistence | 41,663 | -0.785 | 1.4e-20 |  |

Secondary: with fallbacks, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| sticky_strike | frozen_iv | 39,235 | 0.041 | 9.4e-08 |  |
| sticky_moneyness | frozen_iv | 39,235 | 0.275 | 0.000 |  |
| historical_joint | frozen_iv | 39,235 | 0.355 | 7.3e-12 |  |
| garch | frozen_iv | 39,235 | -0.090 | 0.319 |  |
| har_rv | frozen_iv | 39,235 | 0.059 | 0.704 |  |

### DGP `sticky_strike`, h = 5: 44,562 eligible targets, 42,770 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 44,562 | 44,562 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 44,562 | 44,562 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 44,562 | 43,208 | 0 | 1,354 | 0 | 0 | 0 | 0 | 0.970 |
| sticky_strike | 44,562 | 44,163 | 325 | 74 | 0 | 0 | 0 | 0 | 0.991 |
| sticky_moneyness | 44,562 | 44,163 | 325 | 74 | 0 | 0 | 0 | 0 | 0.991 |
| historical_joint | 44,562 | 44,163 | 325 | 74 | 0 | 0 | 0 | 0 | 0.991 |
| garch | 44,562 | 44,163 | 325 | 74 | 0 | 0 | 0 | 0 | 0.991 |
| pca | 44,562 | 44,163 | 0 | 399 | 0 | 0 | 0 | 0 | 0.991 |
| var | 44,562 | 44,031 | 0 | 531 | 0 | 0 | 0 | 0 | 0.988 |
| har_rv | 44,562 | 44,163 | 325 | 74 | 0 | 0 | 0 | 0 | 0.991 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 44,562 | – | 24.514 | 60.128 | 0.057 | – | – | – | – |
| persistence_dist | 44,562 | 16.260 | 22.454 | 59.245 | 0.056 | 0.420 | 0.720 | 0.904 | 55.070 |
| frozen_iv | 43,208 | 15.685 | 20.928 | 56.008 | 0.061 | 0.366 | 0.634 | 0.826 | 51.980 |
| sticky_strike | 44,163 | 15.461 | 20.628 | 55.429 | 0.063 | 0.370 | 0.636 | 0.827 | 51.223 |
| sticky_moneyness | 44,163 | 15.535 | 20.597 | 55.254 | 0.062 | 0.370 | 0.634 | 0.820 | 50.679 |
| historical_joint | 44,163 | 15.100 | 20.898 | 56.926 | 0.064 | 0.400 | 0.680 | 0.877 | 58.162 |
| garch | 44,163 | 15.146 | 20.362 | 58.668 | 0.066 | 0.463 | 0.731 | 0.886 | 62.308 |
| pca | 44,163 | 14.697 | 19.931 | 54.900 | 0.065 | 0.433 | 0.690 | 0.863 | 56.979 |
| var | 44,031 | 14.984 | 20.319 | 55.042 | 0.062 | 0.419 | 0.665 | 0.850 | 54.765 |
| har_rv | 44,163 | 15.116 | 20.391 | 56.050 | 0.057 | 0.444 | 0.703 | 0.868 | 57.766 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 42,770 | 15.753 | 21.011 | 56.262 |
| garch | 42,770 | 15.414 | 20.720 | 59.542 |
| har_rv | 42,770 | 15.378 | 20.750 | 56.877 |
| historical_joint | 42,770 | 15.368 | 21.272 | 57.769 |
| pca | 42,770 | 14.949 | 20.271 | 55.705 |
| persistence | 42,770 | – | 25.127 | 61.279 |
| persistence_dist | 42,770 | 16.636 | 22.984 | 60.378 |
| sticky_moneyness | 42,770 | 15.815 | 20.962 | 56.066 |
| sticky_strike | 42,770 | 15.738 | 20.994 | 56.245 |
| var | 42,770 | 15.229 | 20.650 | 55.781 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 44,488 | 0.007 | 15.097 | 20.300 |
| har_rv | 44,488 | 0.007 | 15.068 | 20.332 |
| historical_joint | 44,488 | 0.007 | 15.052 | 20.834 |
| sticky_moneyness | 44,488 | 0.007 | 15.485 | 20.534 |
| sticky_strike | 44,488 | 0.007 | 15.411 | 20.566 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 7,626 | 4,022 | 3,614 | 2,530 | 2,932 | 3,872 | 3,168 | 3,374 | 4,066 | 8,004 |
| garch | 5,788 | 3,739 | 3,834 | 3,611 | 4,233 | 4,790 | 4,093 | 4,054 | 4,102 | 5,919 |
| har_rv | 6,228 | 3,752 | 3,457 | 3,704 | 4,089 | 4,262 | 3,871 | 3,867 | 4,252 | 6,681 |
| historical_joint | 6,678 | 4,696 | 3,879 | 3,281 | 3,559 | 3,851 | 3,510 | 3,192 | 4,275 | 7,242 |
| pca | 5,638 | 3,596 | 3,558 | 3,240 | 3,838 | 4,491 | 4,045 | 3,649 | 4,162 | 7,946 |
| persistence_dist | 6,040 | 4,789 | 4,486 | 3,697 | 3,767 | 3,670 | 3,660 | 3,736 | 4,475 | 6,242 |
| sticky_moneyness | 7,812 | 4,049 | 3,602 | 2,644 | 3,019 | 3,990 | 3,285 | 3,492 | 4,100 | 8,170 |
| sticky_strike | 7,781 | 4,082 | 3,648 | 2,614 | 3,041 | 3,952 | 3,301 | 3,500 | 4,142 | 8,102 |
| var | 6,627 | 3,509 | 3,371 | 3,163 | 3,822 | 4,110 | 3,772 | 3,785 | 3,876 | 7,996 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | pca | var | har_rv |
|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 5,021 | 8.493 | 8.080 | 8.087 | 8.069 | 8.154 | 8.001 | 8.151 | 8.136 | 7.951 |
| american_exdiv_in_horizon=False | 8,988 | 9.418 | 9.349 | 9.343 | 9.366 | 9.205 | 9.116 | 9.187 | 9.225 | 9.096 |
| american_exdiv_in_horizon=True | 703 | 11.274 | 11.041 | 11.043 | 11.047 | 10.872 | 10.574 | 10.931 | 11.073 | 10.925 |
| american_put | 4,670 | 10.692 | 10.968 | 10.949 | 11.014 | 10.587 | 10.533 | 10.563 | 10.675 | 10.604 |
| half_spread=tight | 6,741 | 10.083 | 9.877 | 9.867 | 9.901 | 9.681 | 9.646 | 9.729 | 9.770 | 9.650 |
| half_spread=wide | 36,029 | 17.863 | 16.852 | 16.837 | 16.922 | 16.432 | 16.493 | 15.926 | 16.250 | 16.449 |
| maturity=11-25d | 11,314 | 18.185 | 16.575 | 16.594 | 16.657 | 16.405 | 16.285 | 15.832 | 16.212 | 16.197 |
| maturity=<=10d | 2,669 | 31.181 | 30.013 | 29.947 | 29.983 | 29.690 | 29.523 | 29.458 | 29.899 | 29.471 |
| maturity=>25d | 28,787 | 14.679 | 14.108 | 14.085 | 14.171 | 13.632 | 13.763 | 13.257 | 13.482 | 13.749 |
| moneyness=atm | 32,741 | 17.719 | 17.192 | 17.170 | 17.243 | 16.780 | 16.843 | 16.411 | 16.745 | 16.783 |
| moneyness=near | 9,629 | 13.444 | 11.313 | 11.323 | 11.416 | 11.002 | 11.002 | 10.398 | 10.502 | 11.042 |
| moneyness=otm_far | 400 | 4.885 | 4.861 | 4.857 | 4.859 | 4.838 | 4.661 | 4.878 | 4.907 | 4.729 |
| style=american | 9,691 | 9.553 | 9.472 | 9.466 | 9.488 | 9.326 | 9.221 | 9.314 | 9.359 | 9.229 |
| style=european | 33,079 | 18.712 | 17.593 | 17.576 | 17.669 | 17.138 | 17.228 | 16.600 | 16.948 | 17.179 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | – |
| persistence_dist | 4.520 | – |
| frozen_iv | 0.010 | – |
| sticky_strike | 0.000 | – |
| sticky_moneyness | 0.000 | – |
| historical_joint | 0.010 | – |
| garch | 28.440 | – |
| pca | 0.080 | – |
| var | 0.110 | – |
| har_rv | 1.100 | – |
| (shared) training panel | – | – |
| (shared) American tables | – | – |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| frozen_iv | persistence | 43,208 | -2.831 | 3.4e-43 |  |
| persistence_dist | persistence | 44,562 | -1.502 | 3.3e-51 |  |

Secondary: with fallbacks, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| sticky_strike | frozen_iv | 43,208 | -0.011 | 0.233 |  |
| sticky_moneyness | frozen_iv | 43,208 | 0.043 | 0.011 |  |
| historical_joint | frozen_iv | 43,208 | -0.292 | 0.00022 |  |
| garch | frozen_iv | 43,208 | -0.277 | 0.007 |  |
| har_rv | frozen_iv | 43,208 | -0.275 | 0.020 |  |

## Horizon 20 (provisional)

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | frozen_iv | persistence_dist | 6,063 | 169 | 52.237 | -3.874 | 0.00057 | 0.009 | yes |  |
| sv | sticky_strike | frozen_iv | 6,010 | 169 | 62.589 | -0.170 | 0.038 | 0.301 | no |  |
| sv | sticky_moneyness | frozen_iv | 6,010 | 169 | 59.477 | 0.363 | 0.014 | 0.151 | no |  |
| sv | historical_joint | frozen_iv | 6,010 | 169 | 98.975 | 0.730 | 0.005 | 0.068 | no |  |
| sv | garch | frozen_iv | 6,010 | 169 | 79.179 | 0.389 | 0.454 | 0.518 | no |  |
| sv | pca | frozen_iv | 6,010 | 169 | 66.574 | 1.506 | 0.028 | 0.277 | no |  |
| sv | var | frozen_iv | 6,010 | 169 | 84.366 | 1.955 | 0.013 | 0.151 | no |  |
| sv | har_rv | frozen_iv | 6,010 | 169 | 40.275 | 3.015 | 0.093 | 0.465 | no |  |
| sticky_strike | frozen_iv | persistence_dist | 6,810 | 169 | 59.121 | -2.854 | 0.051 | 0.348 | no |  |
| sticky_strike | sticky_strike | frozen_iv | 6,759 | 169 | 88.448 | -0.267 | 6.1e-05 | 0.00097 | yes |  |
| sticky_strike | sticky_moneyness | frozen_iv | 6,759 | 169 | 64.517 | -0.161 | 0.101 | 0.465 | no |  |
| sticky_strike | historical_joint | frozen_iv | 6,759 | 169 | 114.715 | 0.427 | 0.111 | 0.465 | no |  |
| sticky_strike | garch | frozen_iv | 6,759 | 169 | 66.036 | -1.064 | 0.259 | 0.518 | no |  |
| sticky_strike | pca | frozen_iv | 6,759 | 169 | 57.424 | -3.015 | 0.011 | 0.141 | no |  |
| sticky_strike | var | frozen_iv | 6,759 | 169 | 52.872 | -3.473 | 0.050 | 0.348 | no |  |
| sticky_strike | har_rv | frozen_iv | 6,759 | 169 | 76.577 | -1.797 | 0.029 | 0.277 | no |  |

### DGP `sv`, h = 20: 6,244 eligible targets, 6,010 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,244 | 6,244 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,244 | 6,244 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,244 | 6,063 | 0 | 181 | 0 | 0 | 0 | 0 | 0.971 |
| sticky_strike | 6,244 | 6,174 | 53 | 17 | 0 | 0 | 0 | 0 | 0.989 |
| sticky_moneyness | 6,244 | 6,174 | 53 | 17 | 0 | 0 | 0 | 0 | 0.989 |
| historical_joint | 6,244 | 6,174 | 53 | 17 | 0 | 0 | 0 | 0 | 0.989 |
| garch | 6,244 | 6,174 | 53 | 17 | 0 | 0 | 0 | 0 | 0.989 |
| pca | 6,244 | 6,174 | 0 | 70 | 0 | 0 | 0 | 0 | 0.989 |
| var | 6,244 | 6,174 | 0 | 70 | 0 | 0 | 0 | 0 | 0.989 |
| har_rv | 6,244 | 6,174 | 53 | 17 | 0 | 0 | 0 | 0 | 0.989 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,244 | – | 67.772 | 176.489 | 0.034 | – | – | – | – |
| persistence_dist | 6,244 | 38.026 | 56.704 | 184.646 | 0.028 | 0.486 | 0.796 | 0.941 | 163.386 |
| frozen_iv | 6,063 | 32.822 | 42.630 | 171.406 | 0.037 | 0.478 | 0.763 | 0.912 | 193.350 |
| sticky_strike | 6,174 | 32.151 | 41.852 | 168.557 | 0.036 | 0.477 | 0.762 | 0.914 | 188.822 |
| sticky_moneyness | 6,174 | 32.945 | 42.356 | 169.918 | 0.038 | 0.458 | 0.728 | 0.879 | 183.956 |
| historical_joint | 6,174 | 33.455 | 44.872 | 176.084 | 0.031 | 0.490 | 0.795 | 0.928 | 204.332 |
| garch | 6,174 | 32.796 | 41.720 | 185.031 | 0.044 | 0.515 | 0.777 | 0.931 | 199.726 |
| pca | 6,174 | 34.285 | 44.103 | 184.228 | 0.041 | 0.543 | 0.792 | 0.904 | 202.136 |
| var | 6,174 | 34.744 | 46.207 | 185.751 | 0.034 | 0.510 | 0.769 | 0.888 | 193.158 |
| har_rv | 6,174 | 36.642 | 47.954 | 187.622 | 0.042 | 0.516 | 0.776 | 0.924 | 205.527 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 6,010 | 32.934 | 42.756 | 172.100 |
| garch | 6,010 | 33.377 | 42.416 | 187.471 |
| har_rv | 6,010 | 37.335 | 48.824 | 190.109 |
| historical_joint | 6,010 | 34.051 | 45.649 | 178.400 |
| pca | 6,010 | 34.914 | 44.872 | 186.666 |
| persistence | 6,010 | – | 69.638 | 179.761 |
| persistence_dist | 6,010 | 38.980 | 58.188 | 188.067 |
| sticky_moneyness | 6,010 | 33.536 | 43.088 | 172.155 |
| sticky_strike | 6,010 | 32.720 | 42.570 | 170.774 |
| var | 6,010 | 35.381 | 47.025 | 188.209 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,227 | 0.009 | 32.687 | 41.608 |
| har_rv | 6,227 | 0.009 | 36.510 | 47.797 |
| historical_joint | 6,227 | 0.009 | 33.338 | 44.742 |
| sticky_moneyness | 6,227 | 0.009 | 32.835 | 42.236 |
| sticky_strike | 6,227 | 0.009 | 32.048 | 41.736 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 617 | 605 | 534 | 471 | 568 | 721 | 615 | 532 | 609 | 791 |
| garch | 630 | 511 | 458 | 543 | 701 | 745 | 691 | 591 | 580 | 724 |
| har_rv | 730 | 594 | 608 | 599 | 688 | 756 | 601 | 503 | 460 | 635 |
| historical_joint | 522 | 621 | 615 | 608 | 599 | 666 | 636 | 598 | 592 | 717 |
| pca | 624 | 434 | 571 | 626 | 725 | 737 | 748 | 561 | 491 | 657 |
| persistence_dist | 625 | 609 | 617 | 533 | 567 | 645 | 679 | 656 | 678 | 635 |
| sticky_moneyness | 786 | 568 | 489 | 450 | 544 | 715 | 621 | 544 | 598 | 859 |
| sticky_strike | 646 | 599 | 541 | 479 | 549 | 726 | 635 | 561 | 645 | 793 |
| var | 693 | 451 | 590 | 539 | 629 | 675 | 624 | 665 | 591 | 717 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | pca | var | har_rv |
|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 540 | 15.099 | 15.444 | 15.439 | 15.458 | 15.631 | 15.915 | 16.911 | 16.664 | 16.068 |
| american_exdiv_in_horizon=False | 649 | 14.399 | 13.560 | 13.560 | 13.643 | 13.863 | 13.700 | 13.904 | 13.718 | 13.227 |
| american_exdiv_in_horizon=True | 325 | 20.201 | 20.768 | 20.738 | 20.791 | 20.805 | 21.262 | 22.299 | 21.980 | 20.989 |
| american_put | 434 | 17.873 | 16.614 | 16.597 | 16.738 | 16.861 | 16.608 | 16.448 | 16.239 | 15.505 |
| half_spread=tight | 571 | 17.164 | 16.302 | 16.289 | 16.421 | 16.538 | 16.573 | 17.110 | 16.855 | 16.145 |
| half_spread=wide | 5,439 | 41.270 | 34.680 | 34.445 | 35.333 | 35.890 | 35.141 | 36.783 | 37.325 | 39.560 |
| maturity=11-25d | 489 | 49.523 | 41.257 | 41.196 | 41.344 | 42.829 | 43.608 | 44.546 | 44.927 | 41.584 |
| maturity=>25d | 5,521 | 38.046 | 32.197 | 31.969 | 32.844 | 33.274 | 32.471 | 34.061 | 34.535 | 36.959 |
| moneyness=atm | 5,405 | 42.183 | 35.563 | 35.333 | 36.214 | 36.806 | 36.058 | 37.731 | 38.271 | 40.052 |
| moneyness=near | 605 | 10.360 | 9.448 | 9.375 | 9.613 | 9.441 | 9.427 | 9.747 | 9.556 | 13.064 |
| style=american | 974 | 16.335 | 15.965 | 15.955 | 16.028 | 16.179 | 16.223 | 16.705 | 16.474 | 15.817 |
| style=european | 5,036 | 43.359 | 36.216 | 35.962 | 36.922 | 37.508 | 36.695 | 38.436 | 39.037 | 41.497 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | – |
| persistence_dist | 2.840 | – |
| frozen_iv | 0.010 | – |
| sticky_strike | 0.000 | – |
| sticky_moneyness | 0.000 | – |
| historical_joint | 0.010 | – |
| garch | 27.530 | – |
| pca | 0.070 | – |
| var | 0.100 | – |
| har_rv | 0.950 | – |
| (shared) training panel | – | – |
| (shared) American tables | – | – |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| frozen_iv | persistence | 6,063 | -17.569 | 2.9e-13 |  |
| persistence_dist | persistence | 6,244 | -7.493 | 1.3e-15 |  |

Secondary: with fallbacks, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| sticky_strike | frozen_iv | 6,063 | -0.150 | 0.056 |  |
| sticky_moneyness | frozen_iv | 6,063 | 0.367 | 0.012 |  |
| historical_joint | frozen_iv | 6,063 | 0.717 | 0.006 |  |
| garch | frozen_iv | 6,063 | 0.381 | 0.450 |  |
| har_rv | frozen_iv | 6,063 | 2.602 | 0.115 |  |

### DGP `sticky_strike`, h = 20: 6,850 eligible targets, 6,759 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,850 | 6,850 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,850 | 6,850 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,850 | 6,810 | 0 | 40 | 0 | 0 | 0 | 0 | 0.994 |
| sticky_strike | 6,850 | 6,796 | 51 | 3 | 0 | 0 | 0 | 0 | 0.992 |
| sticky_moneyness | 6,850 | 6,796 | 51 | 3 | 0 | 0 | 0 | 0 | 0.992 |
| historical_joint | 6,850 | 6,796 | 51 | 3 | 0 | 0 | 0 | 0 | 0.992 |
| garch | 6,850 | 6,796 | 51 | 3 | 0 | 0 | 0 | 0 | 0.992 |
| pca | 6,850 | 6,796 | 0 | 54 | 0 | 0 | 0 | 0 | 0.992 |
| var | 6,850 | 6,796 | 0 | 54 | 0 | 0 | 0 | 0 | 0.992 |
| har_rv | 6,850 | 6,796 | 51 | 3 | 0 | 0 | 0 | 0 | 0.992 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,850 | – | 93.434 | 256.293 | 0.017 | – | – | – | – |
| persistence_dist | 6,850 | 50.267 | 74.387 | 252.826 | 0.021 | 0.410 | 0.712 | 0.894 | 192.903 |
| frozen_iv | 6,810 | 45.972 | 61.108 | 212.440 | 0.027 | 0.368 | 0.618 | 0.814 | 153.579 |
| sticky_strike | 6,796 | 45.459 | 60.413 | 211.529 | 0.024 | 0.375 | 0.623 | 0.816 | 153.012 |
| sticky_moneyness | 6,796 | 45.613 | 60.288 | 211.084 | 0.024 | 0.374 | 0.617 | 0.808 | 150.882 |
| historical_joint | 6,796 | 46.442 | 63.512 | 219.293 | 0.027 | 0.369 | 0.648 | 0.821 | 162.909 |
| garch | 6,796 | 44.467 | 58.746 | 229.678 | 0.021 | 0.454 | 0.708 | 0.874 | 210.020 |
| pca | 6,796 | 41.387 | 55.878 | 206.376 | 0.028 | 0.417 | 0.706 | 0.854 | 179.127 |
| var | 6,796 | 40.763 | 55.529 | 197.809 | 0.030 | 0.390 | 0.679 | 0.848 | 165.331 |
| har_rv | 6,796 | 43.358 | 59.006 | 224.301 | 0.016 | 0.414 | 0.697 | 0.875 | 193.146 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 6,759 | 46.066 | 61.225 | 213.150 |
| garch | 6,759 | 44.667 | 59.007 | 230.303 |
| har_rv | 6,759 | 43.553 | 59.269 | 224.912 |
| historical_joint | 6,759 | 46.654 | 63.802 | 219.890 |
| pca | 6,759 | 41.571 | 56.129 | 206.937 |
| persistence | 6,759 | – | 94.264 | 257.926 |
| persistence_dist | 6,759 | 50.640 | 74.973 | 254.436 |
| sticky_moneyness | 6,759 | 45.820 | 60.559 | 211.659 |
| sticky_strike | 6,759 | 45.666 | 60.684 | 212.105 |
| var | 6,759 | 40.943 | 55.776 | 198.346 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,847 | 0.007 | 44.375 | 58.635 |
| har_rv | 6,847 | 0.007 | 43.286 | 58.921 |
| historical_joint | 6,847 | 0.007 | 46.346 | 63.381 |
| sticky_moneyness | 6,847 | 0.007 | 45.523 | 60.179 |
| sticky_strike | 6,847 | 0.007 | 45.371 | 60.303 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 1,236 | 471 | 498 | 443 | 485 | 609 | 491 | 486 | 747 | 1,344 |
| garch | 830 | 548 | 493 | 554 | 595 | 662 | 649 | 717 | 620 | 1,128 |
| har_rv | 857 | 618 | 447 | 522 | 648 | 497 | 599 | 704 | 727 | 1,177 |
| historical_joint | 1,065 | 684 | 485 | 491 | 570 | 555 | 447 | 389 | 808 | 1,302 |
| pca | 806 | 631 | 475 | 462 | 647 | 575 | 585 | 649 | 791 | 1,175 |
| persistence_dist | 923 | 721 | 739 | 606 | 587 | 537 | 488 | 537 | 694 | 1,018 |
| sticky_moneyness | 1,212 | 454 | 494 | 452 | 509 | 585 | 519 | 482 | 732 | 1,357 |
| sticky_strike | 1,196 | 481 | 486 | 455 | 518 | 581 | 521 | 469 | 751 | 1,338 |
| var | 918 | 632 | 432 | 452 | 566 | 626 | 528 | 648 | 754 | 1,240 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | pca | var | har_rv |
|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 638 | 19.112 | 17.499 | 17.457 | 17.425 | 17.804 | 17.169 | 17.047 | 16.884 | 17.219 |
| american_exdiv_in_horizon=False | 848 | 19.143 | 18.725 | 18.684 | 18.703 | 18.905 | 18.716 | 18.254 | 18.305 | 18.253 |
| american_exdiv_in_horizon=True | 402 | 21.244 | 20.976 | 21.012 | 21.043 | 20.985 | 20.227 | 20.577 | 20.455 | 20.443 |
| american_put | 612 | 20.555 | 21.482 | 21.493 | 21.572 | 21.419 | 21.322 | 21.038 | 21.199 | 20.770 |
| half_spread=tight | 792 | 18.535 | 17.319 | 17.269 | 17.319 | 17.324 | 17.459 | 17.128 | 17.086 | 17.102 |
| half_spread=wide | 5,967 | 54.901 | 49.882 | 49.435 | 49.603 | 50.547 | 48.278 | 44.816 | 44.110 | 47.064 |
| maturity=11-25d | 583 | 79.764 | 72.008 | 71.821 | 71.816 | 72.026 | 69.993 | 71.533 | 67.836 | 70.558 |
| maturity=>25d | 6,176 | 47.891 | 43.617 | 43.197 | 43.366 | 44.259 | 42.276 | 38.743 | 38.405 | 41.004 |
| moneyness=atm | 5,663 | 54.020 | 49.991 | 49.504 | 49.669 | 50.577 | 48.551 | 45.107 | 44.552 | 47.296 |
| moneyness=near | 1,090 | 33.293 | 25.864 | 25.912 | 26.014 | 26.464 | 24.679 | 23.370 | 22.367 | 24.292 |
| moneyness=otm_far | 6 | 11.211 | 11.173 | 11.173 | 11.173 | 11.461 | 9.854 | 11.013 | 9.218 | 10.797 |
| style=american | 1,250 | 19.818 | 19.449 | 19.433 | 19.456 | 19.574 | 19.202 | 19.001 | 18.997 | 18.957 |
| style=european | 5,509 | 57.633 | 52.105 | 51.618 | 51.802 | 52.798 | 50.445 | 46.693 | 45.923 | 49.134 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | – |
| persistence_dist | 2.560 | – |
| frozen_iv | 0.000 | – |
| sticky_strike | 0.000 | – |
| sticky_moneyness | 0.000 | – |
| historical_joint | 0.010 | – |
| garch | 23.140 | – |
| pca | 0.070 | – |
| var | 0.090 | – |
| har_rv | 0.860 | – |
| (shared) training panel | – | – |
| (shared) American tables | – | – |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| frozen_iv | persistence | 6,810 | -21.841 | 3.2e-23 |  |
| persistence_dist | persistence | 6,850 | -13.044 | 7.9e-18 |  |

Secondary: with fallbacks, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| sticky_strike | frozen_iv | 6,810 | -0.260 | 6.3e-05 |  |
| sticky_moneyness | frozen_iv | 6,810 | -0.161 | 0.097 |  |
| historical_joint | frozen_iv | 6,810 | 0.402 | 0.140 |  |
| garch | frozen_iv | 6,810 | -0.971 | 0.272 |  |
| har_rv | frozen_iv | 6,810 | -1.749 | 0.027 |  |

## Early-exercise premium (synthetic counterfactuals; never targets)

DGP `sv`:

| group | n | median /hs | p90 /hs |
|---|---|---|---|
| ETF|listed american|call|atm|div_before_expiry=False | 220 | 0.000 | 0.000 |
| ETF|listed american|call|atm|div_before_expiry=True | 219 | 0.144 | 0.810 |
| ETF|listed american|call|near|div_before_expiry=False | 33 | 0.000 | 0.000 |
| ETF|listed american|call|near|div_before_expiry=True | 21 | 0.511 | 0.632 |
| ETF|listed american|call|otm_far|div_before_expiry=False | 5 | 0.000 | 0.000 |
| ETF|listed american|put|atm|div_before_expiry=False | 207 | 0.308 | 1.656 |
| ETF|listed american|put|atm|div_before_expiry=True | 224 | 0.327 | 1.216 |
| ETF|listed american|put|near|div_before_expiry=False | 29 | 0.288 | 0.574 |
| ETF|listed american|put|near|div_before_expiry=True | 12 | 0.100 | 0.392 |
| ETF|listed american|put|otm_far|div_before_expiry=False | 7 | 0.048 | 0.090 |
| ETF|listed american|put|otm_far|div_before_expiry=True | 1 | 0.163 | 0.163 |
| IDX|listed european|call|atm|div_before_expiry=False | 1,309 | 0.000 | 0.000 |
| IDX|listed european|call|near|div_before_expiry=False | 330 | 0.000 | 6.1e-14 |
| IDX|listed european|call|otm_far|div_before_expiry=False | 22 | 0.000 | 0.000 |
| IDX|listed european|put|atm|div_before_expiry=False | 1,375 | 0.332 | 1.348 |
| IDX|listed european|put|near|div_before_expiry=False | 315 | 0.073 | 0.758 |
| IDX|listed european|put|otm_far|div_before_expiry=False | 12 | 0.069 | 0.130 |

DGP `sticky_strike`:

| group | n | median /hs | p90 /hs |
|---|---|---|---|
| ETF|listed american|call|atm|div_before_expiry=False | 252 | 0.000 | 0.000 |
| ETF|listed american|call|atm|div_before_expiry=True | 228 | 0.314 | 1.345 |
| ETF|listed american|call|near|div_before_expiry=False | 76 | 0.000 | 0.000 |
| ETF|listed american|call|near|div_before_expiry=True | 39 | 0.630 | 1.439 |
| ETF|listed american|call|otm_far|div_before_expiry=False | 11 | 0.000 | 0.000 |
| ETF|listed american|call|otm_far|div_before_expiry=True | 2 | 0.881 | 0.886 |
| ETF|listed american|put|atm|div_before_expiry=False | 248 | 0.197 | 0.585 |
| ETF|listed american|put|atm|div_before_expiry=True | 225 | 0.202 | 0.535 |
| ETF|listed american|put|near|div_before_expiry=False | 51 | 0.074 | 0.554 |
| ETF|listed american|put|near|div_before_expiry=True | 40 | 0.160 | 0.345 |
| ETF|listed american|put|otm_far|div_before_expiry=False | 3 | 0.046 | 0.056 |
| IDX|listed european|call|atm|div_before_expiry=False | 1,271 | 0.000 | 3.8e-09 |
| IDX|listed european|call|near|div_before_expiry=False | 506 | 0.000 | 1.1e-08 |
| IDX|listed european|call|otm_far|div_before_expiry=False | 45 | 0.000 | 2.1e-08 |
| IDX|listed european|put|atm|div_before_expiry=False | 1,267 | 0.189 | 0.478 |
| IDX|listed european|put|near|div_before_expiry=False | 474 | 0.114 | 0.466 |
| IDX|listed european|put|otm_far|div_before_expiry=False | 39 | 0.052 | 0.221 |

