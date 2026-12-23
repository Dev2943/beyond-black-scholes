# Phase 8 replication EXP-8-SYN-R1 (after the PR #11 review), seed 23 (SYNTHETIC)

> **Synthetic markets only.** These tables show whether the methods and the evaluation discriminate between known dynamics; they say nothing about real-market forecasting performance. Protocol v2: fixed universe, per-target statuses, matched genuine targets in every test, Holm over the whole registered family.

Registrations (sha256): EXP-8-SYN-R1-H1 `3ece72b23c4c`, EXP-8-SYN-R1-H20 `037f24dcc8a6`, EXP-8-SYN-R1-H5 `99f25a2096f3`. Market seed 23; fingerprints: sticky_strike `c7ad8fb81a12`, sv `b9871d4cee6b`. Python 3.12.3, numpy 2.5.5.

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
| sv | g_lsc_var | frozen_iv | 44,915 | 748 | 748.000 | 0.138 | 2e-06 | 3.2e-05 | yes |  |
| sv | g_lsc_var_pu | frozen_iv | 44,915 | 748 | 748.000 | 0.143 | 1.7e-07 | 3e-06 | yes |  |
| sv | g_lsc_boot | frozen_iv | 44,915 | 748 | 748.000 | 0.073 | 0.00019 | 0.002 | yes |  |
| sv | g_mix | frozen_iv | 44,915 | 748 | 748.000 | 0.094 | 9e-06 | 0.00013 | yes |  |
| sv | g_heston | frozen_iv | 14,973 | 343 | 343.000 | 0.918 | 0.000 | 0.000 | yes |  |
| sv | g_lsc_var | garch | 46,877 | 748 | 748.000 | 0.179 | 2.9e-06 | 4.4e-05 | yes |  |
| sv | g_lsc_var_pu | garch | 46,877 | 748 | 748.000 | 0.188 | 1.4e-06 | 2.3e-05 | yes |  |
| sv | g_lsc_boot | garch | 46,877 | 748 | 748.000 | 0.138 | 0.001 | 0.011 | yes |  |
| sv | g_mix | garch | 46,877 | 748 | 748.000 | 0.147 | 6.5e-05 | 0.00085 | yes |  |
| sv | g_heston | garch | 15,111 | 343 | 343.000 | 0.831 | 0.000 | 0.000 | yes |  |
| sticky_strike | g_lsc_var | frozen_iv | 48,522 | 748 | 748.000 | -0.003 | 0.904 | 1.000 | no |  |
| sticky_strike | g_lsc_var_pu | frozen_iv | 48,522 | 748 | 748.000 | 0.005 | 0.853 | 1.000 | no |  |
| sticky_strike | g_lsc_boot | frozen_iv | 48,522 | 748 | 748.000 | -0.061 | 0.002 | 0.015 | yes |  |
| sticky_strike | g_mix | frozen_iv | 48,522 | 748 | 748.000 | -0.053 | 0.011 | 0.086 | no |  |
| sticky_strike | g_heston | frozen_iv | 3,816 | 83 | 83.000 | 0.087 | 0.523 | 1.000 | no |  |
| sticky_strike | g_lsc_var | garch | 49,476 | 748 | 748.000 | 0.093 | 0.021 | 0.144 | no |  |
| sticky_strike | g_lsc_var_pu | garch | 49,476 | 748 | 748.000 | 0.101 | 0.009 | 0.080 | no |  |
| sticky_strike | g_lsc_boot | garch | 49,476 | 748 | 748.000 | 0.034 | 0.265 | 1.000 | no |  |
| sticky_strike | g_mix | garch | 49,476 | 748 | 748.000 | 0.041 | 0.206 | 1.000 | no |  |
| sticky_strike | g_heston | garch | 3,826 | 83 | 83.000 | 0.00079 | 0.995 | 1.000 | no |  |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 34,660 | 748.000 | 0.158 | 5.1e-07 | 8.7e-06 | yes |
| sv | g_lsc_var_pu | frozen_iv | 34,660 | 748.000 | 0.169 | 2.4e-07 | 4.4e-06 | yes |
| sv | g_lsc_boot | frozen_iv | 34,660 | 748.000 | 0.085 | 0.00043 | 0.006 | yes |
| sv | g_mix | frozen_iv | 34,660 | 748.000 | 0.114 | 1.6e-05 | 0.00025 | yes |
| sv | g_heston | frozen_iv | 14,973 | 343.000 | 0.918 | 0.000 | 0.000 | yes |
| sv | g_lsc_var | garch | 35,788 | 748.000 | 0.174 | 0.00026 | 0.004 | yes |
| sv | g_lsc_var_pu | garch | 35,788 | 748.000 | 0.186 | 0.00013 | 0.002 | yes |
| sv | g_lsc_boot | garch | 35,788 | 748.000 | 0.118 | 0.015 | 0.148 | no |
| sv | g_mix | garch | 35,788 | 748.000 | 0.136 | 0.002 | 0.025 | yes |
| sv | g_heston | garch | 15,111 | 343.000 | 0.831 | 0.000 | 0.000 | yes |
| sticky_strike | g_lsc_var | frozen_iv | 36,526 | 748.000 | 0.002 | 0.967 | 1.000 | no |
| sticky_strike | g_lsc_var_pu | frozen_iv | 36,526 | 748.000 | 0.014 | 0.725 | 1.000 | no |
| sticky_strike | g_lsc_boot | frozen_iv | 36,526 | 748.000 | -0.082 | 0.00082 | 0.010 | yes |
| sticky_strike | g_mix | frozen_iv | 36,526 | 748.000 | -0.068 | 0.015 | 0.148 | no |
| sticky_strike | g_heston | frozen_iv | 3,816 | 83.000 | 0.087 | 0.523 | 1.000 | no |
| sticky_strike | g_lsc_var | garch | 37,223 | 748.000 | 0.093 | 0.092 | 0.643 | no |
| sticky_strike | g_lsc_var_pu | garch | 37,223 | 748.000 | 0.106 | 0.044 | 0.353 | no |
| sticky_strike | g_lsc_boot | garch | 37,223 | 748.000 | 0.012 | 0.751 | 1.000 | no |
| sticky_strike | g_mix | garch | 37,223 | 748.000 | 0.025 | 0.559 | 1.000 | no |
| sticky_strike | g_heston | garch | 3,826 | 83.000 | 0.00079 | 0.995 | 1.000 | no |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 10,255 | 739.000 | 0.113 | 0.002 | 0.024 | yes |
| sv | g_lsc_var_pu | frozen_iv | 10,255 | 739.000 | 0.113 | 0.00014 | 0.002 | yes |
| sv | g_lsc_boot | frozen_iv | 10,255 | 739.000 | 0.061 | 0.00011 | 0.002 | yes |
| sv | g_mix | frozen_iv | 10,255 | 739.000 | 0.071 | 0.00013 | 0.002 | yes |
| sv | g_heston | frozen_iv | 0 | – | – | – | 1.000 | no |
| sv | g_lsc_var | garch | 11,089 | 695.000 | 0.124 | 3.3e-07 | 6.3e-06 | yes |
| sv | g_lsc_var_pu | garch | 11,089 | 695.000 | 0.129 | 1.8e-07 | 3.7e-06 | yes |
| sv | g_lsc_boot | garch | 11,089 | 695.000 | 0.117 | 1.1e-06 | 1.9e-05 | yes |
| sv | g_mix | garch | 11,089 | 695.000 | 0.114 | 7.9e-07 | 1.4e-05 | yes |
| sv | g_heston | garch | 0 | – | – | – | 1.000 | no |
| sticky_strike | g_lsc_var | frozen_iv | 11,996 | 737.000 | -0.013 | 0.470 | 1.000 | no |
| sticky_strike | g_lsc_var_pu | frozen_iv | 11,996 | 737.000 | -0.010 | 0.591 | 1.000 | no |
| sticky_strike | g_lsc_boot | frozen_iv | 11,996 | 737.000 | -0.040 | 0.006 | 0.078 | no |
| sticky_strike | g_mix | frozen_iv | 11,996 | 737.000 | -0.040 | 0.012 | 0.132 | no |
| sticky_strike | g_heston | frozen_iv | 0 | – | – | – | 1.000 | no |
| sticky_strike | g_lsc_var | garch | 12,253 | 704.000 | 0.064 | 0.023 | 0.210 | no |
| sticky_strike | g_lsc_var_pu | garch | 12,253 | 704.000 | 0.067 | 0.015 | 0.151 | no |
| sticky_strike | g_lsc_boot | garch | 12,253 | 704.000 | 0.044 | 0.072 | 0.580 | no |
| sticky_strike | g_mix | garch | 12,253 | 704.000 | 0.043 | 0.080 | 0.580 | no |
| sticky_strike | g_heston | garch | 0 | – | – | – | 1.000 | no |

### DGP `sv`, h = 1: 47,499 eligible targets, 14,973 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 47,499 | 47,499 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 47,499 | 47,499 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 47,499 | 44,969 | 0 | 2,530 | 0 | 0 | 0 | 0 | 0.947 |
| sticky_strike | 47,499 | 46,877 | 428 | 194 | 0 | 0 | 0 | 0 | 0.987 |
| sticky_moneyness | 47,499 | 46,877 | 428 | 194 | 0 | 0 | 0 | 0 | 0.987 |
| historical_joint | 47,499 | 46,877 | 428 | 194 | 0 | 0 | 0 | 0 | 0.987 |
| garch | 47,499 | 46,877 | 428 | 194 | 0 | 0 | 0 | 0 | 0.987 |
| g_lsc_var | 47,499 | 47,415 | 0 | 84 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_var_pu | 47,499 | 47,415 | 0 | 84 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_boot | 47,499 | 47,415 | 0 | 84 | 0 | 0 | 0 | 0 | 0.998 |
| g_mix | 47,499 | 47,415 | 0 | 84 | 0 | 0 | 0 | 0 | 0.998 |
| g_heston | 47,499 | 15,111 | 0 | 0 | 20,677 | 11,711 | 0 | 0 | 0.318 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 47,499 | – | 7.538 | 14.038 | 0.144 | – | – | – | – |
| persistence_dist | 47,499 | 5.532 | 7.433 | 14.268 | 0.141 | 0.527 | 0.817 | 0.950 | 24.580 |
| frozen_iv | 44,969 | 5.529 | 7.481 | 14.958 | 0.141 | 0.505 | 0.821 | 0.963 | 28.178 |
| sticky_strike | 46,877 | 5.428 | 7.363 | 14.713 | 0.141 | 0.502 | 0.821 | 0.963 | 27.593 |
| sticky_moneyness | 46,877 | 5.494 | 7.371 | 14.725 | 0.141 | 0.491 | 0.793 | 0.940 | 26.779 |
| historical_joint | 46,877 | 5.411 | 7.328 | 15.684 | 0.139 | 0.552 | 0.856 | 0.970 | 29.985 |
| garch | 46,877 | 5.399 | 7.330 | 14.076 | 0.146 | 0.462 | 0.752 | 0.884 | 22.889 |
| g_lsc_var | 47,415 | 5.527 | 7.460 | 15.359 | 0.139 | 0.548 | 0.852 | 0.971 | 30.698 |
| g_lsc_var_pu | 47,415 | 5.536 | 7.468 | 15.433 | 0.139 | 0.553 | 0.855 | 0.972 | 30.938 |
| g_lsc_boot | 47,415 | 5.484 | 7.396 | 15.436 | 0.140 | 0.553 | 0.860 | 0.973 | 30.969 |
| g_mix | 47,415 | 5.495 | 7.423 | 15.277 | 0.141 | 0.561 | 0.861 | 0.972 | 30.834 |
| g_heston | 15,111 | 6.657 | 8.478 | 20.775 | 0.122 | 0.616 | 0.926 | 0.993 | 47.927 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 14,973 | 5.778 | 7.888 | 13.693 |
| g_heston | 14,973 | 6.704 | 8.537 | 20.869 |
| g_lsc_boot | 14,973 | 5.820 | 7.954 | 14.047 |
| g_lsc_var | 14,973 | 5.878 | 8.035 | 14.155 |
| g_lsc_var_pu | 14,973 | 5.891 | 8.053 | 14.200 |
| g_mix | 14,973 | 5.861 | 8.046 | 14.145 |
| garch | 14,973 | 5.870 | 7.986 | 12.968 |
| historical_joint | 14,973 | 5.753 | 7.926 | 13.914 |
| persistence | 14,973 | – | 8.151 | 12.698 |
| persistence_dist | 14,973 | 5.929 | 8.038 | 12.823 |
| sticky_moneyness | 14,973 | 5.935 | 7.997 | 13.840 |
| sticky_strike | 14,973 | 5.827 | 7.983 | 13.822 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 47,305 | 0.009 | 5.382 | 7.307 |
| historical_joint | 47,305 | 0.009 | 5.395 | 7.306 |
| sticky_moneyness | 47,305 | 0.009 | 5.477 | 7.348 |
| sticky_strike | 47,305 | 0.009 | 5.412 | 7.340 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 3,836 | 4,595 | 5,112 | 4,359 | 4,350 | 4,708 | 4,654 | 4,488 | 4,869 | 3,998 |
| g_heston | 701 | 1,650 | 2,256 | 1,756 | 1,932 | 1,901 | 1,818 | 1,606 | 1,131 | 360 |
| g_lsc_boot | 3,197 | 4,647 | 5,680 | 5,154 | 5,461 | 5,674 | 4,979 | 4,874 | 4,554 | 3,195 |
| g_lsc_var | 3,381 | 4,660 | 5,578 | 5,298 | 5,275 | 5,441 | 4,964 | 4,781 | 4,629 | 3,408 |
| g_lsc_var_pu | 3,371 | 4,600 | 5,444 | 5,323 | 5,475 | 5,527 | 4,996 | 4,716 | 4,663 | 3,300 |
| g_mix | 3,238 | 4,644 | 5,623 | 5,232 | 5,423 | 5,522 | 4,963 | 4,908 | 4,686 | 3,176 |
| garch | 5,729 | 4,311 | 4,817 | 4,101 | 4,583 | 4,523 | 4,198 | 4,330 | 4,621 | 5,664 |
| historical_joint | 3,370 | 4,355 | 5,615 | 5,205 | 5,120 | 5,365 | 4,885 | 5,048 | 4,724 | 3,190 |
| persistence_dist | 4,135 | 4,514 | 5,134 | 4,779 | 4,904 | 5,286 | 5,082 | 4,794 | 4,487 | 4,384 |
| sticky_moneyness | 4,756 | 4,541 | 5,211 | 4,477 | 4,472 | 4,763 | 4,639 | 4,513 | 4,792 | 4,713 |
| sticky_strike | 4,023 | 4,843 | 5,428 | 4,566 | 4,505 | 4,835 | 4,841 | 4,676 | 5,025 | 4,135 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 14,973 | 5.929 | 5.778 | 5.827 | 5.935 | 5.753 | 5.870 | 5.878 | 5.891 | 5.820 | 5.861 | 6.704 |
| maturity=11-25d | 3,137 | 7.023 | 6.834 | 6.913 | 6.996 | 6.853 | 6.905 | 6.938 | 6.957 | 6.879 | 6.945 | 7.829 |
| maturity=<=10d | 706 | 9.853 | 9.762 | 9.768 | 9.773 | 9.538 | 9.445 | 9.794 | 9.836 | 9.857 | 9.820 | 10.670 |
| maturity=>25d | 11,130 | 5.372 | 5.228 | 5.271 | 5.393 | 5.203 | 5.352 | 5.330 | 5.340 | 5.265 | 5.304 | 6.136 |
| moneyness=atm | 12,049 | 6.512 | 6.402 | 6.454 | 6.570 | 6.371 | 6.477 | 6.473 | 6.487 | 6.437 | 6.471 | 7.419 |
| moneyness=near | 2,903 | 3.542 | 3.221 | 3.257 | 3.336 | 3.220 | 3.383 | 3.442 | 3.452 | 3.291 | 3.360 | 3.780 |
| moneyness=otm_far | 21 | 1.255 | 1.245 | 1.245 | 1.245 | 1.281 | 1.250 | 1.222 | 1.214 | 1.221 | 1.236 | 1.242 |
| regime=calm | 6,167 | 5.080 | 4.980 | 5.032 | 5.150 | 5.009 | 4.988 | 5.122 | 5.150 | 5.063 | 5.112 | 6.074 |
| regime=normal | 5,761 | 6.196 | 6.004 | 6.063 | 6.169 | 5.977 | 6.184 | 6.014 | 6.011 | 6.042 | 6.031 | 6.965 |
| regime=stressed | 3,045 | 7.143 | 6.967 | 6.992 | 7.083 | 6.835 | 7.063 | 7.150 | 7.165 | 6.930 | 7.053 | 7.487 |
| style=european | 14,973 | 5.929 | 5.778 | 5.827 | 5.935 | 5.753 | 5.870 | 5.878 | 5.891 | 5.820 | 5.861 | 6.704 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 6.100 | 780 |
| frozen_iv | 0.010 | 6,510 |
| sticky_strike | 0.010 | 7,016 |
| sticky_moneyness | 0.000 | 8,078 |
| historical_joint | 0.010 | 14,688 |
| garch | 33.740 | 8,265 |
| g_lsc_var | 0.040 | 8,494 |
| g_lsc_var_pu | 0.300 | 8,089 |
| g_lsc_boot | 0.010 | 8,359 |
| g_mix | 0.040 | 8,282 |
| g_heston | 40.520 | 23,611 |
| (shared) training panel | 0.560 | – |
| (shared) American tables | – | 12,632 |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 47,415 | 0.009 | 0.824 |  |
| g_lsc_var_pu | persistence | 47,415 | 0.010 | 0.796 |  |
| g_lsc_boot | persistence | 47,415 | -0.068 | 0.047 |  |
| g_mix | persistence | 47,415 | -0.043 | 0.172 |  |
| g_heston | persistence | 15,111 | 0.373 | 1.7e-05 |  |
| frozen_iv | persistence | 44,969 | -0.189 | 2.7e-09 |  |

Secondary: parameter and model uncertainty, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 47,415 | 0.005 | 0.382 |  |
| g_mix | g_lsc_var | 47,415 | -0.037 | 0.050 |  |
| g_mix | g_lsc_boot | 47,415 | 0.012 | 0.463 |  |

### DGP `sticky_strike`, h = 1: 50,056 eligible targets, 3,816 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 50,056 | 50,056 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 50,056 | 50,056 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 50,056 | 48,625 | 0 | 1,431 | 0 | 0 | 0 | 0 | 0.971 |
| sticky_strike | 50,056 | 49,476 | 445 | 135 | 0 | 0 | 0 | 0 | 0.988 |
| sticky_moneyness | 50,056 | 49,476 | 445 | 135 | 0 | 0 | 0 | 0 | 0.988 |
| historical_joint | 50,056 | 49,476 | 445 | 135 | 0 | 0 | 0 | 0 | 0.988 |
| garch | 50,056 | 49,476 | 445 | 135 | 0 | 0 | 0 | 0 | 0.988 |
| g_lsc_var | 50,056 | 49,922 | 0 | 134 | 0 | 0 | 0 | 0 | 0.997 |
| g_lsc_var_pu | 50,056 | 49,922 | 0 | 134 | 0 | 0 | 0 | 0 | 0.997 |
| g_lsc_boot | 50,056 | 49,922 | 0 | 134 | 0 | 0 | 0 | 0 | 0.997 |
| g_mix | 50,056 | 49,922 | 0 | 134 | 0 | 0 | 0 | 0 | 0.997 |
| g_heston | 50,056 | 3,826 | 0 | 0 | 33,397 | 12,833 | 0 | 0 | 0.076 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 50,056 | – | 7.761 | 14.248 | 0.124 | – | – | – | – |
| persistence_dist | 50,056 | 5.657 | 7.629 | 14.085 | 0.122 | 0.488 | 0.787 | 0.936 | 22.068 |
| frozen_iv | 48,625 | 5.600 | 7.523 | 14.204 | 0.118 | 0.466 | 0.742 | 0.908 | 22.705 |
| sticky_strike | 49,476 | 5.533 | 7.430 | 14.054 | 0.120 | 0.468 | 0.744 | 0.909 | 22.508 |
| sticky_moneyness | 49,476 | 5.568 | 7.428 | 14.000 | 0.121 | 0.467 | 0.739 | 0.901 | 22.234 |
| historical_joint | 49,476 | 5.461 | 7.451 | 14.476 | 0.124 | 0.482 | 0.782 | 0.933 | 24.789 |
| garch | 49,476 | 5.450 | 7.383 | 13.872 | 0.123 | 0.503 | 0.751 | 0.902 | 21.955 |
| g_lsc_var | 49,922 | 5.510 | 7.538 | 14.772 | 0.124 | 0.483 | 0.787 | 0.929 | 25.393 |
| g_lsc_var_pu | 49,922 | 5.519 | 7.550 | 14.845 | 0.122 | 0.485 | 0.789 | 0.932 | 25.602 |
| g_lsc_boot | 49,922 | 5.448 | 7.450 | 14.525 | 0.123 | 0.488 | 0.792 | 0.935 | 25.156 |
| g_mix | 49,922 | 5.459 | 7.483 | 14.630 | 0.124 | 0.490 | 0.790 | 0.935 | 25.225 |
| g_heston | 3,826 | 6.778 | 9.292 | 18.279 | 0.090 | 0.502 | 0.794 | 0.958 | 34.698 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 3,816 | 6.693 | 9.152 | 16.166 |
| g_heston | 3,816 | 6.791 | 9.311 | 18.302 |
| g_lsc_boot | 3,816 | 6.480 | 9.047 | 16.514 |
| g_lsc_var | 3,816 | 6.566 | 9.222 | 16.828 |
| g_lsc_var_pu | 3,816 | 6.603 | 9.258 | 16.925 |
| g_mix | 3,816 | 6.553 | 9.262 | 16.660 |
| garch | 3,816 | 6.791 | 9.127 | 15.715 |
| historical_joint | 3,816 | 6.604 | 9.260 | 16.733 |
| persistence | 3,816 | – | 9.652 | 16.160 |
| persistence_dist | 3,816 | 6.993 | 9.481 | 16.019 |
| sticky_moneyness | 3,816 | 6.752 | 9.150 | 16.090 |
| sticky_strike | 3,816 | 6.693 | 9.149 | 16.183 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 49,921 | 0.009 | 5.433 | 7.363 |
| historical_joint | 49,921 | 0.009 | 5.446 | 7.432 |
| sticky_moneyness | 49,921 | 0.009 | 5.553 | 7.408 |
| sticky_strike | 49,921 | 0.009 | 5.517 | 7.410 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 6,045 | 4,232 | 4,942 | 4,601 | 4,218 | 4,443 | 4,771 | 4,178 | 4,860 | 6,335 |
| g_heston | 314 | 309 | 434 | 446 | 338 | 292 | 440 | 419 | 368 | 466 |
| g_lsc_boot | 4,999 | 5,275 | 5,127 | 4,674 | 4,949 | 5,227 | 4,406 | 5,157 | 4,891 | 5,217 |
| g_lsc_var | 5,001 | 5,143 | 5,189 | 4,761 | 4,828 | 4,764 | 4,580 | 4,999 | 5,222 | 5,435 |
| g_lsc_var_pu | 5,010 | 5,038 | 5,164 | 4,815 | 4,924 | 4,782 | 4,572 | 4,978 | 5,267 | 5,372 |
| g_mix | 4,877 | 5,287 | 5,186 | 4,760 | 4,943 | 4,911 | 4,642 | 5,072 | 4,898 | 5,346 |
| garch | 6,123 | 3,772 | 4,436 | 4,905 | 4,866 | 5,127 | 5,057 | 4,916 | 4,223 | 6,051 |
| historical_joint | 5,154 | 5,101 | 4,935 | 4,649 | 4,949 | 5,020 | 4,732 | 4,739 | 4,781 | 5,416 |
| persistence_dist | 5,138 | 5,118 | 5,135 | 4,770 | 4,844 | 5,101 | 4,935 | 4,607 | 5,060 | 5,348 |
| sticky_moneyness | 6,254 | 4,111 | 5,074 | 4,657 | 4,291 | 4,628 | 4,853 | 4,227 | 4,895 | 6,486 |
| sticky_strike | 6,089 | 4,263 | 5,071 | 4,685 | 4,289 | 4,622 | 4,838 | 4,276 | 4,961 | 6,382 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 3,816 | 6.993 | 6.693 | 6.693 | 6.752 | 6.604 | 6.791 | 6.566 | 6.603 | 6.480 | 6.553 | 6.791 |
| maturity=11-25d | 1,002 | 7.354 | 6.923 | 6.917 | 6.967 | 6.941 | 7.024 | 6.887 | 6.917 | 6.848 | 6.816 | 7.124 |
| maturity=<=10d | 205 | 16.206 | 15.272 | 15.303 | 15.400 | 15.254 | 15.384 | 15.368 | 15.616 | 14.861 | 15.373 | 14.942 |
| maturity=>25d | 2,609 | 6.131 | 5.930 | 5.931 | 5.990 | 5.796 | 6.027 | 5.752 | 5.775 | 5.681 | 5.760 | 6.023 |
| moneyness=atm | 2,780 | 7.010 | 6.894 | 6.886 | 6.934 | 6.786 | 6.971 | 6.750 | 6.785 | 6.670 | 6.744 | 6.951 |
| moneyness=near | 1,013 | 7.068 | 6.254 | 6.279 | 6.369 | 6.215 | 6.416 | 6.169 | 6.212 | 6.069 | 6.139 | 6.467 |
| moneyness=otm_far | 23 | 1.750 | 1.665 | 1.689 | 1.678 | 1.818 | 1.573 | 1.839 | 1.892 | 1.723 | 1.783 | 1.770 |
| regime=calm | 1,338 | 6.705 | 6.425 | 6.427 | 6.491 | 6.472 | 6.694 | 6.354 | 6.373 | 6.345 | 6.445 | 6.727 |
| regime=normal | 1,509 | 7.316 | 6.914 | 6.922 | 6.992 | 6.762 | 6.969 | 6.744 | 6.781 | 6.563 | 6.641 | 6.827 |
| regime=stressed | 969 | 6.889 | 6.718 | 6.704 | 6.740 | 6.543 | 6.649 | 6.584 | 6.644 | 6.539 | 6.566 | 6.825 |
| style=european | 3,816 | 6.993 | 6.693 | 6.693 | 6.752 | 6.604 | 6.791 | 6.566 | 6.603 | 6.480 | 6.553 | 6.791 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 6.220 | 799 |
| frozen_iv | 0.010 | 6,987 |
| sticky_strike | 0.000 | 7,262 |
| sticky_moneyness | 0.000 | 8,270 |
| historical_joint | 0.010 | 15,104 |
| garch | 29.440 | 8,618 |
| g_lsc_var | 0.040 | 8,762 |
| g_lsc_var_pu | 0.280 | 8,371 |
| g_lsc_boot | 0.010 | 8,643 |
| g_mix | 0.040 | 8,594 |
| g_heston | 44.010 | 23,835 |
| (shared) training panel | 0.550 | – |
| (shared) American tables | – | 12,226 |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 49,922 | -0.135 | 0.003 |  |
| g_lsc_var_pu | persistence | 49,922 | -0.129 | 0.003 |  |
| g_lsc_boot | persistence | 49,922 | -0.216 | 1e-12 |  |
| g_mix | persistence | 49,922 | -0.190 | 4.8e-08 |  |
| g_heston | persistence | 3,826 | -0.341 | 0.082 |  |
| frozen_iv | persistence | 48,625 | -0.258 | 7.3e-14 |  |

Secondary: parameter and model uncertainty, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 49,922 | 0.009 | 0.043 |  |
| g_mix | g_lsc_var | 49,922 | -0.048 | 0.004 |  |
| g_mix | g_lsc_boot | 49,922 | 0.006 | 0.699 |  |

## Horizon 5

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 41,279 | 740 | 275.122 | 0.443 | 0.00056 | 0.006 | yes |  |
| sv | g_lsc_var_pu | frozen_iv | 41,279 | 740 | 255.416 | 0.540 | 6.9e-05 | 0.0009 | yes |  |
| sv | g_lsc_boot | frozen_iv | 41,279 | 740 | 482.795 | 0.277 | 2e-09 | 3.5e-08 | yes |  |
| sv | g_mix | frozen_iv | 41,279 | 740 | 344.627 | 0.327 | 0.0002 | 0.002 | yes |  |
| sv | g_heston | frozen_iv | 6,598 | 170 | 65.474 | 6.337 | 1.9e-14 | 3.7e-13 | yes |  |
| sv | g_lsc_var | garch | 42,685 | 740 | 243.866 | 0.930 | 7.5e-08 | 1e-06 | yes |  |
| sv | g_lsc_var_pu | garch | 42,685 | 740 | 226.442 | 1.025 | 1.9e-08 | 2.9e-07 | yes |  |
| sv | g_lsc_boot | garch | 42,685 | 740 | 306.021 | 0.735 | 3.7e-09 | 6e-08 | yes |  |
| sv | g_mix | garch | 42,685 | 740 | 285.144 | 0.793 | 2.9e-09 | 4.9e-08 | yes |  |
| sv | g_heston | garch | 6,616 | 170 | 61.720 | 6.791 | 3.3e-14 | 6.3e-13 | yes |  |
| sticky_strike | g_lsc_var | frozen_iv | 44,561 | 740 | 216.243 | 0.181 | 0.299 | 1.000 | no |  |
| sticky_strike | g_lsc_var_pu | frozen_iv | 44,561 | 740 | 201.018 | 0.217 | 0.247 | 1.000 | no |  |
| sticky_strike | g_lsc_boot | frozen_iv | 44,561 | 740 | 487.815 | 0.036 | 0.512 | 1.000 | no |  |
| sticky_strike | g_mix | frozen_iv | 44,561 | 740 | 322.932 | 0.062 | 0.562 | 1.000 | no |  |
| sticky_strike | g_heston | frozen_iv | 224 | 6 | – | – | – | 1.000 | no | too few dates for the lag |
| sticky_strike | g_lsc_var | garch | 45,086 | 740 | 187.730 | 0.434 | 0.054 | 0.406 | no |  |
| sticky_strike | g_lsc_var_pu | garch | 45,086 | 740 | 179.015 | 0.470 | 0.045 | 0.406 | no |  |
| sticky_strike | g_lsc_boot | garch | 45,086 | 740 | 309.771 | 0.300 | 0.012 | 0.122 | no |  |
| sticky_strike | g_mix | garch | 45,086 | 740 | 230.380 | 0.317 | 0.050 | 0.406 | no |  |
| sticky_strike | g_heston | garch | 225 | 6 | – | – | – | 1.000 | no | too few dates for the lag |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 32,196 | 238.453 | 0.770 | 0.00033 | 0.004 | yes |
| sv | g_lsc_var_pu | frozen_iv | 32,196 | 222.208 | 0.893 | 6.4e-05 | 0.00077 | yes |
| sv | g_lsc_boot | frozen_iv | 32,196 | 462.098 | 0.474 | 2.6e-12 | 4.6e-11 | yes |
| sv | g_mix | frozen_iv | 32,196 | 315.213 | 0.568 | 2.2e-05 | 0.00029 | yes |
| sv | g_heston | frozen_iv | 6,598 | 65.474 | 6.337 | 1.9e-14 | 3.7e-13 | yes |
| sv | g_lsc_var | garch | 32,893 | 226.480 | 1.368 | 8e-08 | 1.1e-06 | yes |
| sv | g_lsc_var_pu | garch | 32,893 | 213.409 | 1.486 | 1.1e-08 | 1.7e-07 | yes |
| sv | g_lsc_boot | garch | 32,893 | 302.423 | 1.072 | 1.2e-10 | 2.1e-09 | yes |
| sv | g_mix | garch | 32,893 | 270.367 | 1.159 | 5.3e-10 | 8.5e-09 | yes |
| sv | g_heston | garch | 6,616 | 61.720 | 6.791 | 3.3e-14 | 6.3e-13 | yes |
| sticky_strike | g_lsc_var | frozen_iv | 33,859 | 194.960 | 0.395 | 0.173 | 0.894 | no |
| sticky_strike | g_lsc_var_pu | frozen_iv | 33,859 | 184.266 | 0.449 | 0.149 | 0.894 | no |
| sticky_strike | g_lsc_boot | frozen_iv | 33,859 | 458.100 | 0.088 | 0.277 | 1.000 | no |
| sticky_strike | g_mix | frozen_iv | 33,859 | 286.334 | 0.166 | 0.329 | 1.000 | no |
| sticky_strike | g_heston | frozen_iv | 224 | – | – | – | 1.000 | no |
| sticky_strike | g_lsc_var | garch | 34,242 | 170.747 | 0.719 | 0.037 | 0.269 | no |
| sticky_strike | g_lsc_var_pu | garch | 34,242 | 164.031 | 0.773 | 0.032 | 0.269 | no |
| sticky_strike | g_lsc_boot | garch | 34,242 | 294.903 | 0.449 | 0.007 | 0.067 | no |
| sticky_strike | g_mix | garch | 34,242 | 209.702 | 0.506 | 0.030 | 0.269 | no |
| sticky_strike | g_heston | garch | 225 | – | – | – | 1.000 | no |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 9,083 | 411.509 | 0.117 | 0.043 | 0.599 | no |
| sv | g_lsc_var_pu | frozen_iv | 9,083 | 369.558 | 0.185 | 0.006 | 0.089 | no |
| sv | g_lsc_boot | frozen_iv | 9,083 | 444.772 | 0.075 | 0.020 | 0.301 | no |
| sv | g_mix | frozen_iv | 9,083 | 388.023 | 0.090 | 0.076 | 0.985 | no |
| sv | g_heston | frozen_iv | 0 | – | – | – | 1.000 | no |
| sv | g_lsc_var | garch | 9,792 | 253.235 | 0.414 | 1.7e-05 | 0.00032 | yes |
| sv | g_lsc_var_pu | garch | 9,792 | 228.350 | 0.460 | 1.8e-05 | 0.00033 | yes |
| sv | g_lsc_boot | garch | 9,792 | 267.809 | 0.383 | 2.2e-05 | 0.00037 | yes |
| sv | g_mix | garch | 9,792 | 264.686 | 0.398 | 5.1e-06 | 0.0001 | yes |
| sv | g_heston | garch | 0 | – | – | – | 1.000 | no |
| sticky_strike | g_lsc_var | frozen_iv | 10,702 | 312.572 | -0.014 | 0.851 | 1.000 | no |
| sticky_strike | g_lsc_var_pu | frozen_iv | 10,702 | 275.419 | 0.005 | 0.949 | 1.000 | no |
| sticky_strike | g_lsc_boot | frozen_iv | 10,702 | 504.262 | -0.006 | 0.863 | 1.000 | no |
| sticky_strike | g_mix | frozen_iv | 10,702 | 432.299 | -0.026 | 0.614 | 1.000 | no |
| sticky_strike | g_heston | frozen_iv | 0 | – | – | – | 1.000 | no |
| sticky_strike | g_lsc_var | garch | 10,844 | 261.343 | 0.120 | 0.276 | 1.000 | no |
| sticky_strike | g_lsc_var_pu | garch | 10,844 | 243.278 | 0.131 | 0.258 | 1.000 | no |
| sticky_strike | g_lsc_boot | garch | 10,844 | 313.059 | 0.136 | 0.094 | 1.000 | no |
| sticky_strike | g_mix | garch | 10,844 | 287.555 | 0.114 | 0.213 | 1.000 | no |
| sticky_strike | g_heston | garch | 0 | – | – | – | 1.000 | no |

### DGP `sv`, h = 5: 43,125 eligible targets, 6,598 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 43,125 | 43,125 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 43,125 | 43,125 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 43,125 | 41,328 | 0 | 1,797 | 0 | 0 | 0 | 0 | 0.958 |
| sticky_strike | 43,125 | 42,685 | 361 | 79 | 0 | 0 | 0 | 0 | 0.990 |
| sticky_moneyness | 43,125 | 42,685 | 361 | 79 | 0 | 0 | 0 | 0 | 0.990 |
| historical_joint | 43,125 | 42,685 | 361 | 79 | 0 | 0 | 0 | 0 | 0.990 |
| garch | 43,125 | 42,685 | 361 | 79 | 0 | 0 | 0 | 0 | 0.990 |
| g_lsc_var | 43,125 | 43,061 | 0 | 64 | 0 | 0 | 0 | 0 | 0.999 |
| g_lsc_var_pu | 43,125 | 43,061 | 0 | 64 | 0 | 0 | 0 | 0 | 0.999 |
| g_lsc_boot | 43,125 | 43,061 | 0 | 64 | 0 | 0 | 0 | 0 | 0.999 |
| g_mix | 43,125 | 43,061 | 0 | 64 | 0 | 0 | 0 | 0 | 0.999 |
| g_heston | 43,125 | 6,616 | 0 | 0 | 26,277 | 10,232 | 0 | 0 | 0.153 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 43,125 | – | 21.133 | 49.951 | 0.068 | – | – | – | – |
| persistence_dist | 43,125 | 14.172 | 19.646 | 52.311 | 0.064 | 0.521 | 0.814 | 0.947 | 63.260 |
| frozen_iv | 41,328 | 14.219 | 18.660 | 55.057 | 0.069 | 0.501 | 0.820 | 0.946 | 73.786 |
| sticky_strike | 42,685 | 13.973 | 18.340 | 54.366 | 0.071 | 0.503 | 0.821 | 0.946 | 72.456 |
| sticky_moneyness | 42,685 | 14.024 | 18.288 | 54.200 | 0.070 | 0.494 | 0.797 | 0.933 | 70.488 |
| historical_joint | 42,685 | 14.221 | 18.827 | 56.298 | 0.066 | 0.539 | 0.834 | 0.949 | 76.240 |
| garch | 42,685 | 13.411 | 18.016 | 52.188 | 0.067 | 0.482 | 0.753 | 0.902 | 61.898 |
| g_lsc_var | 43,061 | 14.488 | 19.025 | 55.967 | 0.069 | 0.600 | 0.857 | 0.942 | 82.614 |
| g_lsc_var_pu | 43,061 | 14.582 | 19.141 | 56.774 | 0.066 | 0.605 | 0.861 | 0.945 | 84.593 |
| g_lsc_boot | 43,061 | 14.296 | 18.887 | 56.744 | 0.071 | 0.550 | 0.847 | 0.954 | 78.661 |
| g_mix | 43,061 | 14.351 | 18.868 | 56.395 | 0.072 | 0.581 | 0.853 | 0.949 | 81.343 |
| g_heston | 6,616 | 19.763 | 24.327 | 81.048 | 0.056 | 0.655 | 0.932 | 0.995 | 151.481 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 6,598 | 13.188 | 17.386 | 46.641 |
| g_heston | 6,598 | 19.810 | 24.387 | 81.159 |
| g_lsc_boot | 6,598 | 13.462 | 17.652 | 48.243 |
| g_lsc_var | 6,598 | 14.021 | 18.376 | 48.937 |
| g_lsc_var_pu | 6,598 | 14.169 | 18.644 | 49.802 |
| g_mix | 6,598 | 13.783 | 18.112 | 48.793 |
| garch | 6,598 | 12.737 | 17.182 | 40.740 |
| historical_joint | 6,598 | 13.364 | 17.709 | 48.018 |
| persistence | 6,598 | – | 19.868 | 39.155 |
| persistence_dist | 6,598 | 13.409 | 18.607 | 39.954 |
| sticky_moneyness | 6,598 | 13.298 | 17.430 | 46.358 |
| sticky_strike | 6,598 | 13.259 | 17.496 | 46.869 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 43,046 | 0.008 | 13.373 | 17.969 |
| historical_joint | 43,046 | 0.008 | 14.177 | 18.774 |
| sticky_moneyness | 43,046 | 0.008 | 13.982 | 18.238 |
| sticky_strike | 43,046 | 0.008 | 13.932 | 18.290 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 3,498 | 4,271 | 4,133 | 3,960 | 4,199 | 4,567 | 4,261 | 3,937 | 4,666 | 3,836 |
| g_heston | 309 | 799 | 1,061 | 997 | 955 | 913 | 649 | 498 | 313 | 122 |
| g_lsc_boot | 3,204 | 4,189 | 4,790 | 4,709 | 4,811 | 5,358 | 4,614 | 4,061 | 4,088 | 3,237 |
| g_lsc_var | 3,035 | 3,596 | 4,705 | 4,766 | 5,708 | 6,010 | 4,848 | 4,051 | 3,336 | 3,006 |
| g_lsc_var_pu | 2,921 | 3,502 | 4,869 | 4,807 | 5,621 | 5,969 | 5,019 | 4,146 | 3,305 | 2,902 |
| g_mix | 3,115 | 3,737 | 4,880 | 4,736 | 5,383 | 5,608 | 4,701 | 4,105 | 3,711 | 3,085 |
| garch | 5,305 | 3,486 | 3,770 | 3,807 | 3,974 | 4,544 | 4,361 | 4,122 | 4,197 | 5,119 |
| historical_joint | 3,479 | 3,894 | 4,904 | 4,359 | 4,921 | 5,111 | 4,206 | 4,273 | 4,031 | 3,507 |
| persistence_dist | 3,867 | 4,003 | 4,545 | 4,313 | 4,664 | 4,768 | 4,477 | 4,208 | 4,246 | 4,034 |
| sticky_moneyness | 4,323 | 4,303 | 3,874 | 3,968 | 4,368 | 4,584 | 4,352 | 3,960 | 4,757 | 4,196 |
| sticky_strike | 3,683 | 4,504 | 4,193 | 4,161 | 4,364 | 4,760 | 4,404 | 4,035 | 4,741 | 3,840 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 6,598 | 13.409 | 13.188 | 13.259 | 13.298 | 13.364 | 12.737 | 14.021 | 14.169 | 13.462 | 13.783 | 19.810 |
| maturity=11-25d | 1,079 | 18.217 | 18.094 | 18.249 | 18.125 | 18.333 | 17.401 | 19.220 | 19.467 | 18.467 | 18.983 | 24.539 |
| maturity=<=10d | 21 | 54.592 | 51.209 | 51.608 | 50.722 | 52.013 | 44.995 | 51.914 | 52.991 | 51.897 | 52.064 | 60.625 |
| maturity=>25d | 5,498 | 12.308 | 12.080 | 12.134 | 12.208 | 12.242 | 11.698 | 12.857 | 12.981 | 12.333 | 12.616 | 18.726 |
| moneyness=atm | 5,418 | 14.857 | 14.772 | 14.831 | 14.886 | 14.957 | 14.233 | 15.545 | 15.701 | 15.026 | 15.347 | 21.987 |
| moneyness=near | 1,177 | 6.774 | 5.928 | 6.052 | 6.020 | 6.063 | 5.880 | 7.039 | 7.149 | 6.289 | 6.612 | 9.835 |
| moneyness=otm_far | 3 | 2.228 | 1.687 | 1.687 | 1.687 | 1.661 | 1.670 | 1.892 | 1.947 | 1.721 | 1.762 | 1.750 |
| regime=calm | 2,941 | 10.784 | 10.795 | 10.824 | 10.864 | 10.702 | 9.998 | 11.266 | 11.465 | 11.018 | 11.149 | 17.863 |
| regime=normal | 2,557 | 13.562 | 13.145 | 13.186 | 13.132 | 13.632 | 12.890 | 14.468 | 14.603 | 13.458 | 14.103 | 21.092 |
| regime=stressed | 1,100 | 20.071 | 19.688 | 19.941 | 20.190 | 19.858 | 19.703 | 20.352 | 20.391 | 20.004 | 20.082 | 22.040 |
| style=european | 6,598 | 13.409 | 13.188 | 13.259 | 13.298 | 13.364 | 12.737 | 14.021 | 14.169 | 13.462 | 13.783 | 19.810 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 4.810 | 731 |
| frozen_iv | 0.010 | 5,368 |
| sticky_strike | 0.000 | 5,762 |
| sticky_moneyness | 0.000 | 6,616 |
| historical_joint | 0.010 | 11,927 |
| garch | 29.350 | 6,972 |
| g_lsc_var | 0.040 | 6,670 |
| g_lsc_var_pu | 0.260 | 6,766 |
| g_lsc_boot | 0.010 | 6,800 |
| g_mix | 0.030 | 6,941 |
| g_heston | 0.160 | 17,999 |
| (shared) training panel | 0.200 | – |
| (shared) American tables | – | 45,723 |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 43,061 | -1.399 | 1.2e-07 |  |
| g_lsc_var_pu | persistence | 43,061 | -1.280 | 5.4e-06 |  |
| g_lsc_boot | persistence | 43,061 | -1.526 | 3.9e-23 |  |
| g_mix | persistence | 43,061 | -1.522 | 1.9e-15 |  |
| g_heston | persistence | 6,616 | 4.118 | 0.00013 |  |
| frozen_iv | persistence | 41,328 | -2.060 | 6e-27 |  |

Secondary: parameter and model uncertainty, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 43,061 | 0.093 | 0.004 |  |
| g_mix | g_lsc_var | 43,061 | -0.116 | 0.061 |  |
| g_mix | g_lsc_boot | 43,061 | 0.042 | 0.580 |  |

### DGP `sticky_strike`, h = 5: 45,541 eligible targets, 224 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 45,541 | 45,541 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 45,541 | 45,541 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 45,541 | 44,664 | 0 | 877 | 0 | 0 | 0 | 0 | 0.981 |
| sticky_strike | 45,541 | 45,086 | 411 | 44 | 0 | 0 | 0 | 0 | 0.990 |
| sticky_moneyness | 45,541 | 45,086 | 411 | 44 | 0 | 0 | 0 | 0 | 0.990 |
| historical_joint | 45,541 | 45,086 | 411 | 44 | 0 | 0 | 0 | 0 | 0.990 |
| garch | 45,541 | 45,086 | 411 | 44 | 0 | 0 | 0 | 0 | 0.990 |
| g_lsc_var | 45,541 | 45,432 | 0 | 109 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_var_pu | 45,541 | 45,432 | 0 | 109 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_boot | 45,541 | 45,432 | 0 | 109 | 0 | 0 | 0 | 0 | 0.998 |
| g_mix | 45,541 | 45,432 | 0 | 109 | 0 | 0 | 0 | 0 | 0.998 |
| g_heston | 45,541 | 225 | 0 | 0 | 34,017 | 11,299 | 0 | 0 | 0.005 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 45,541 | – | 23.048 | 55.897 | 0.057 | – | – | – | – |
| persistence_dist | 45,541 | 15.253 | 21.166 | 53.978 | 0.057 | 0.487 | 0.789 | 0.938 | 59.560 |
| frozen_iv | 44,664 | 14.439 | 19.232 | 54.991 | 0.053 | 0.461 | 0.758 | 0.916 | 65.476 |
| sticky_strike | 45,086 | 14.317 | 19.069 | 54.789 | 0.054 | 0.466 | 0.760 | 0.917 | 65.126 |
| sticky_moneyness | 45,086 | 14.378 | 19.030 | 54.459 | 0.054 | 0.462 | 0.757 | 0.910 | 64.131 |
| historical_joint | 45,086 | 14.417 | 19.563 | 57.581 | 0.060 | 0.484 | 0.783 | 0.932 | 71.444 |
| garch | 45,086 | 14.043 | 18.812 | 53.530 | 0.059 | 0.483 | 0.758 | 0.901 | 60.942 |
| g_lsc_var | 45,432 | 14.508 | 19.713 | 58.785 | 0.055 | 0.527 | 0.797 | 0.926 | 73.460 |
| g_lsc_var_pu | 45,432 | 14.542 | 19.744 | 59.587 | 0.056 | 0.534 | 0.805 | 0.933 | 75.249 |
| g_lsc_boot | 45,432 | 14.349 | 19.533 | 57.209 | 0.062 | 0.486 | 0.794 | 0.938 | 71.583 |
| g_mix | 45,432 | 14.365 | 19.547 | 58.121 | 0.057 | 0.510 | 0.796 | 0.933 | 73.532 |
| g_heston | 225 | 25.564 | 32.891 | 100.863 | 0.058 | 0.618 | 0.858 | 0.969 | 153.801 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 224 | 21.811 | 26.096 | 80.669 |
| g_heston | 224 | 25.668 | 33.037 | 101.088 |
| g_lsc_boot | 224 | 21.854 | 28.131 | 88.263 |
| g_lsc_var | 224 | 23.822 | 29.298 | 92.808 |
| g_lsc_var_pu | 224 | 24.352 | 28.851 | 95.056 |
| g_mix | 224 | 22.895 | 28.629 | 95.695 |
| garch | 224 | 21.169 | 28.059 | 84.597 |
| historical_joint | 224 | 22.773 | 29.190 | 91.804 |
| persistence | 224 | – | 31.724 | 74.230 |
| persistence_dist | 224 | 21.402 | 28.883 | 72.065 |
| sticky_moneyness | 224 | 22.035 | 26.070 | 80.141 |
| sticky_strike | 224 | 21.873 | 26.163 | 80.874 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 45,497 | 0.009 | 13.994 | 18.751 |
| historical_joint | 45,497 | 0.009 | 14.369 | 19.495 |
| sticky_moneyness | 45,497 | 0.009 | 14.330 | 18.967 |
| sticky_strike | 45,497 | 0.009 | 14.270 | 19.005 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 5,366 | 4,206 | 4,047 | 3,437 | 3,967 | 4,281 | 4,855 | 4,492 | 4,731 | 5,282 |
| g_heston | 20 | 27 | 11 | 42 | 46 | 25 | 15 | 5 | 26 | 8 |
| g_lsc_boot | 4,482 | 4,592 | 5,133 | 3,946 | 4,287 | 4,449 | 4,522 | 4,645 | 4,655 | 4,721 |
| g_lsc_var | 4,168 | 3,776 | 4,402 | 4,604 | 4,607 | 5,023 | 5,120 | 4,382 | 4,449 | 4,901 |
| g_lsc_var_pu | 4,028 | 3,631 | 4,533 | 4,515 | 4,753 | 5,203 | 5,278 | 4,488 | 4,327 | 4,676 |
| g_mix | 4,333 | 4,051 | 4,750 | 4,401 | 4,375 | 4,932 | 4,842 | 4,663 | 4,301 | 4,784 |
| garch | 5,439 | 3,785 | 3,408 | 4,069 | 4,066 | 4,691 | 5,022 | 4,668 | 4,590 | 5,348 |
| historical_joint | 4,750 | 4,355 | 4,657 | 3,980 | 4,418 | 4,434 | 4,430 | 4,725 | 4,486 | 4,851 |
| persistence_dist | 4,786 | 4,648 | 4,761 | 4,303 | 4,423 | 4,615 | 4,394 | 4,383 | 4,592 | 4,636 |
| sticky_moneyness | 5,446 | 4,238 | 3,967 | 3,515 | 3,972 | 4,305 | 5,023 | 4,505 | 4,787 | 5,328 |
| sticky_strike | 5,324 | 4,274 | 4,070 | 3,516 | 3,995 | 4,342 | 5,005 | 4,510 | 4,741 | 5,309 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 224 | 21.402 | 21.811 | 21.873 | 22.035 | 22.773 | 21.169 | 23.822 | 24.352 | 21.854 | 22.895 | 25.668 |
| maturity=11-25d | 42 | 16.958 | 18.178 | 18.174 | 18.211 | 18.759 | 17.485 | 20.931 | 22.048 | 18.956 | 20.207 | 27.371 |
| maturity=<=10d | 8 | 69.398 | 75.485 | 76.604 | 77.307 | 81.643 | 74.148 | 82.552 | 79.811 | 72.926 | 74.144 | 66.424 |
| maturity=>25d | 174 | 20.268 | 20.220 | 20.250 | 20.416 | 21.036 | 19.623 | 21.820 | 22.358 | 20.205 | 21.187 | 23.383 |
| moneyness=atm | 190 | 20.265 | 21.301 | 21.318 | 21.449 | 22.147 | 20.671 | 23.886 | 24.569 | 21.279 | 22.841 | 26.677 |
| moneyness=near | 34 | 27.759 | 24.658 | 24.973 | 25.307 | 26.275 | 23.953 | 23.465 | 23.137 | 25.065 | 23.199 | 20.029 |
| regime=calm | 180 | 15.389 | 15.668 | 15.657 | 15.712 | 16.389 | 15.377 | 18.530 | 19.570 | 16.062 | 18.058 | 23.004 |
| regime=stressed | 44 | 46.002 | 46.939 | 47.302 | 47.901 | 48.892 | 44.864 | 45.469 | 43.914 | 45.546 | 42.683 | 36.566 |
| style=european | 224 | 21.402 | 21.811 | 21.873 | 22.035 | 22.773 | 21.169 | 23.822 | 24.352 | 21.854 | 22.895 | 25.668 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 1 |
| persistence_dist | 4.660 | 744 |
| frozen_iv | 0.010 | 5,779 |
| sticky_strike | 0.000 | 5,961 |
| sticky_moneyness | 0.000 | 6,845 |
| historical_joint | 0.010 | 12,336 |
| garch | 25.210 | 7,265 |
| g_lsc_var | 0.040 | 6,942 |
| g_lsc_var_pu | 0.250 | 7,054 |
| g_lsc_boot | 0.010 | 7,065 |
| g_mix | 0.030 | 7,070 |
| g_heston | 0.160 | 18,019 |
| (shared) training panel | 0.180 | – |
| (shared) American tables | – | 47,136 |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 45,432 | -2.262 | 9.3e-08 |  |
| g_lsc_var_pu | persistence | 45,432 | -2.221 | 2.5e-07 |  |
| g_lsc_boot | persistence | 45,432 | -2.422 | 3.2e-19 |  |
| g_mix | persistence | 45,432 | -2.390 | 1.9e-12 |  |
| g_heston | persistence | 225 | – | – | too few dates for the lag |
| frozen_iv | persistence | 44,664 | -2.823 | 2e-20 |  |

Secondary: parameter and model uncertainty, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 45,432 | 0.035 | 0.362 |  |
| g_mix | g_lsc_var | 45,432 | -0.110 | 0.190 |  |
| g_mix | g_lsc_boot | 45,432 | 0.013 | 0.893 |  |

## Horizon 20 (provisional)

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 6,361 | 169 | 60.026 | 2.091 | 0.220 | 1.000 | no |  |
| sv | g_lsc_var_pu | frozen_iv | 6,361 | 169 | 68.972 | 2.442 | 0.155 | 1.000 | no |  |
| sv | g_lsc_boot | frozen_iv | 6,361 | 169 | 45.474 | 1.475 | 4.5e-05 | 0.0008 | yes |  |
| sv | g_mix | frozen_iv | 6,361 | 169 | 66.442 | 1.426 | 0.164 | 1.000 | no |  |
| sv | g_heston | frozen_iv | 393 | 19 | 151.436 | 14.344 | 2.6e-09 | 5.3e-08 | yes |  |
| sv | g_lsc_var | garch | 6,390 | 169 | 49.841 | 3.342 | 0.062 | 0.675 | no |  |
| sv | g_lsc_var_pu | garch | 6,390 | 169 | 56.485 | 3.699 | 0.036 | 0.556 | no |  |
| sv | g_lsc_boot | garch | 6,390 | 169 | 67.771 | 2.554 | 0.006 | 0.109 | no |  |
| sv | g_mix | garch | 6,390 | 169 | 51.451 | 2.560 | 0.036 | 0.556 | no |  |
| sv | g_heston | garch | 393 | 19 | 81.653 | 15.380 | 7.1e-08 | 1.4e-06 | yes |  |
| sticky_strike | g_lsc_var | frozen_iv | 6,902 | 169 | 51.730 | 0.541 | 0.780 | 1.000 | no |  |
| sticky_strike | g_lsc_var_pu | frozen_iv | 6,902 | 169 | 54.344 | 0.165 | 0.938 | 1.000 | no |  |
| sticky_strike | g_lsc_boot | frozen_iv | 6,902 | 169 | 70.993 | 0.475 | 0.186 | 1.000 | no |  |
| sticky_strike | g_mix | frozen_iv | 6,902 | 169 | 63.324 | 0.400 | 0.737 | 1.000 | no |  |
| sticky_strike | g_heston | frozen_iv | 0 | 0 | – | – | – | 1.000 | no | too few matched targets |
| sticky_strike | g_lsc_var | garch | 6,890 | 169 | 46.172 | 4.177 | 0.048 | 0.572 | no |  |
| sticky_strike | g_lsc_var_pu | garch | 6,890 | 169 | 47.315 | 3.830 | 0.061 | 0.675 | no |  |
| sticky_strike | g_lsc_boot | garch | 6,890 | 169 | 53.256 | 3.937 | 0.038 | 0.556 | no |  |
| sticky_strike | g_mix | garch | 6,890 | 169 | 48.918 | 3.948 | 0.035 | 0.556 | no |  |
| sticky_strike | g_heston | garch | 0 | 0 | – | – | – | 1.000 | no | too few matched targets |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 5,255 | 60.646 | 4.006 | 0.182 | 1.000 | no |
| sv | g_lsc_var_pu | frozen_iv | 5,255 | 71.180 | 4.477 | 0.137 | 1.000 | no |
| sv | g_lsc_boot | frozen_iv | 5,255 | 45.404 | 2.719 | 3.7e-05 | 0.00067 | yes |
| sv | g_mix | frozen_iv | 5,255 | 65.622 | 2.723 | 0.124 | 1.000 | no |
| sv | g_heston | frozen_iv | 393 | 151.436 | 14.344 | 2.6e-09 | 5.3e-08 | yes |
| sv | g_lsc_var | garch | 5,269 | 49.690 | 5.664 | 0.070 | 0.735 | no |
| sv | g_lsc_var_pu | garch | 5,269 | 58.400 | 6.130 | 0.045 | 0.591 | no |
| sv | g_lsc_boot | garch | 5,269 | 67.958 | 4.386 | 0.003 | 0.046 | yes |
| sv | g_mix | garch | 5,269 | 49.263 | 4.386 | 0.033 | 0.525 | no |
| sv | g_heston | garch | 393 | 81.653 | 15.380 | 7.1e-08 | 1.4e-06 | yes |
| sticky_strike | g_lsc_var | frozen_iv | 5,570 | 46.236 | 0.895 | 0.769 | 1.000 | no |
| sticky_strike | g_lsc_var_pu | frozen_iv | 5,570 | 48.527 | 0.342 | 0.919 | 1.000 | no |
| sticky_strike | g_lsc_boot | frozen_iv | 5,570 | 72.720 | 0.980 | 0.117 | 1.000 | no |
| sticky_strike | g_mix | frozen_iv | 5,570 | 55.322 | 0.861 | 0.624 | 1.000 | no |
| sticky_strike | g_heston | frozen_iv | 0 | – | – | – | 1.000 | no |
| sticky_strike | g_lsc_var | garch | 5,581 | 43.874 | 6.528 | 0.054 | 0.644 | no |
| sticky_strike | g_lsc_var_pu | garch | 5,581 | 44.655 | 5.969 | 0.067 | 0.735 | no |
| sticky_strike | g_lsc_boot | garch | 5,581 | 49.684 | 6.617 | 0.038 | 0.552 | no |
| sticky_strike | g_mix | garch | 5,581 | 47.592 | 6.505 | 0.037 | 0.552 | no |
| sticky_strike | g_heston | garch | 0 | – | – | – | 1.000 | no |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | g_lsc_var | frozen_iv | 1,106 | 66.334 | 0.104 | 0.818 | 1.000 | no |
| sv | g_lsc_var_pu | frozen_iv | 1,106 | 66.162 | 0.329 | 0.501 | 1.000 | no |
| sv | g_lsc_boot | frozen_iv | 1,106 | 79.284 | 0.207 | 0.087 | 1.000 | no |
| sv | g_mix | frozen_iv | 1,106 | 80.842 | 0.112 | 0.719 | 1.000 | no |
| sv | g_heston | frozen_iv | 0 | – | – | – | 1.000 | no |
| sv | g_lsc_var | garch | 1,121 | 51.157 | 0.274 | 0.580 | 1.000 | no |
| sv | g_lsc_var_pu | garch | 1,121 | 53.207 | 0.512 | 0.340 | 1.000 | no |
| sv | g_lsc_boot | garch | 1,121 | 66.308 | 0.437 | 0.295 | 1.000 | no |
| sv | g_mix | garch | 1,121 | 57.721 | 0.303 | 0.467 | 1.000 | no |
| sv | g_heston | garch | 0 | – | – | – | 1.000 | no |
| sticky_strike | g_lsc_var | frozen_iv | 1,332 | 67.516 | 0.749 | 0.053 | 0.951 | no |
| sticky_strike | g_lsc_var_pu | frozen_iv | 1,332 | 75.352 | 0.614 | 0.092 | 1.000 | no |
| sticky_strike | g_lsc_boot | frozen_iv | 1,332 | 90.121 | -0.055 | 0.616 | 1.000 | no |
| sticky_strike | g_mix | frozen_iv | 1,332 | 79.184 | 0.341 | 0.181 | 1.000 | no |
| sticky_strike | g_heston | frozen_iv | 0 | – | – | – | 1.000 | no |
| sticky_strike | g_lsc_var | garch | 1,309 | 60.950 | 1.493 | 0.029 | 0.552 | no |
| sticky_strike | g_lsc_var_pu | garch | 1,309 | 65.065 | 1.390 | 0.027 | 0.534 | no |
| sticky_strike | g_lsc_boot | garch | 1,309 | 50.651 | 0.848 | 0.158 | 1.000 | no |
| sticky_strike | g_mix | garch | 1,309 | 57.624 | 1.168 | 0.066 | 1.000 | no |
| sticky_strike | g_heston | garch | 0 | – | – | – | 1.000 | no |

### DGP `sv`, h = 20: 6,473 eligible targets, 393 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,473 | 6,473 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,473 | 6,473 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,473 | 6,369 | 0 | 104 | 0 | 0 | 0 | 0 | 0.984 |
| sticky_strike | 6,473 | 6,390 | 70 | 13 | 0 | 0 | 0 | 0 | 0.987 |
| sticky_moneyness | 6,473 | 6,390 | 70 | 13 | 0 | 0 | 0 | 0 | 0.987 |
| historical_joint | 6,473 | 6,390 | 70 | 13 | 0 | 0 | 0 | 0 | 0.987 |
| garch | 6,473 | 6,390 | 70 | 13 | 0 | 0 | 0 | 0 | 0.987 |
| g_lsc_var | 6,473 | 6,460 | 0 | 13 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_var_pu | 6,473 | 6,460 | 0 | 13 | 0 | 0 | 0 | 0 | 0.998 |
| g_lsc_boot | 6,473 | 6,460 | 0 | 13 | 0 | 0 | 0 | 0 | 0.998 |
| g_mix | 6,473 | 6,460 | 0 | 13 | 0 | 0 | 0 | 0 | 0.998 |
| g_heston | 6,473 | 393 | 0 | 0 | 4,876 | 1,204 | 0 | 0 | 0.061 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,473 | – | 70.783 | 192.728 | 0.035 | – | – | – | – |
| persistence_dist | 6,473 | 40.372 | 57.924 | 207.853 | 0.023 | 0.521 | 0.790 | 0.926 | 179.460 |
| frozen_iv | 6,369 | 38.985 | 52.706 | 192.008 | 0.026 | 0.524 | 0.767 | 0.892 | 180.768 |
| sticky_strike | 6,390 | 39.272 | 52.988 | 193.019 | 0.025 | 0.523 | 0.765 | 0.891 | 180.176 |
| sticky_moneyness | 6,390 | 38.825 | 51.692 | 191.267 | 0.027 | 0.512 | 0.740 | 0.873 | 174.017 |
| historical_joint | 6,390 | 40.450 | 53.852 | 203.114 | 0.027 | 0.540 | 0.769 | 0.906 | 195.973 |
| garch | 6,390 | 37.578 | 48.924 | 208.308 | 0.024 | 0.485 | 0.783 | 0.932 | 213.350 |
| g_lsc_var | 6,460 | 41.505 | 52.653 | 220.509 | 0.020 | 0.560 | 0.857 | 0.957 | 273.492 |
| g_lsc_var_pu | 6,460 | 41.985 | 52.573 | 232.764 | 0.021 | 0.592 | 0.880 | 0.962 | 293.601 |
| g_lsc_boot | 6,460 | 40.885 | 53.710 | 214.018 | 0.033 | 0.539 | 0.786 | 0.918 | 212.091 |
| g_mix | 6,460 | 40.663 | 53.259 | 212.209 | 0.029 | 0.551 | 0.837 | 0.950 | 240.218 |
| g_heston | 393 | 53.518 | 69.823 | 244.064 | 0.010 | 0.494 | 0.850 | 0.985 | 369.882 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 393 | 36.779 | 51.694 | 171.086 |
| g_heston | 393 | 53.518 | 69.823 | 244.064 |
| g_lsc_boot | 393 | 39.452 | 49.285 | 180.390 |
| g_lsc_var | 393 | 46.975 | 63.672 | 215.553 |
| g_lsc_var_pu | 393 | 46.982 | 63.200 | 220.707 |
| g_mix | 393 | 43.501 | 58.058 | 203.693 |
| garch | 393 | 35.183 | 47.668 | 169.419 |
| historical_joint | 393 | 38.643 | 51.683 | 174.289 |
| persistence | 393 | – | 68.569 | 164.470 |
| persistence_dist | 393 | 37.946 | 55.133 | 168.233 |
| sticky_moneyness | 393 | 35.503 | 49.987 | 166.777 |
| sticky_strike | 393 | 36.835 | 51.602 | 171.502 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,460 | 0.011 | 37.371 | 48.703 |
| historical_joint | 6,460 | 0.011 | 40.198 | 53.536 |
| sticky_moneyness | 6,460 | 0.011 | 38.598 | 51.423 |
| sticky_strike | 6,460 | 0.011 | 39.040 | 52.706 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 657 | 462 | 504 | 585 | 773 | 851 | 648 | 489 | 575 | 825 |
| g_heston | 40 | 44 | 51 | 38 | 19 | 51 | 43 | 49 | 40 | 18 |
| g_lsc_boot | 637 | 472 | 625 | 599 | 803 | 890 | 621 | 493 | 591 | 729 |
| g_lsc_var | 425 | 606 | 750 | 722 | 719 | 777 | 760 | 586 | 635 | 480 |
| g_lsc_var_pu | 357 | 614 | 721 | 820 | 725 | 825 | 817 | 623 | 561 | 397 |
| g_mix | 473 | 578 | 696 | 758 | 690 | 766 | 737 | 552 | 664 | 546 |
| garch | 594 | 571 | 574 | 670 | 542 | 666 | 594 | 708 | 692 | 779 |
| historical_joint | 650 | 477 | 551 | 632 | 808 | 844 | 642 | 447 | 532 | 807 |
| persistence_dist | 652 | 641 | 656 | 602 | 648 | 871 | 666 | 527 | 530 | 680 |
| sticky_moneyness | 795 | 425 | 457 | 543 | 752 | 876 | 661 | 485 | 558 | 838 |
| sticky_strike | 684 | 471 | 497 | 579 | 791 | 873 | 641 | 483 | 567 | 804 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| half_spread=wide | 393 | 37.946 | 36.779 | 36.835 | 35.503 | 38.643 | 35.183 | 46.975 | 46.982 | 39.452 | 43.501 | 53.518 |
| maturity=>25d | 393 | 37.946 | 36.779 | 36.835 | 35.503 | 38.643 | 35.183 | 46.975 | 46.982 | 39.452 | 43.501 | 53.518 |
| moneyness=atm | 356 | 40.359 | 39.434 | 39.480 | 38.066 | 41.382 | 37.659 | 50.130 | 50.167 | 42.195 | 46.477 | 57.290 |
| moneyness=near | 37 | 14.730 | 11.229 | 11.384 | 10.844 | 12.281 | 11.355 | 16.623 | 16.338 | 13.055 | 14.858 | 17.229 |
| regime=calm | 129 | 29.037 | 26.599 | 26.201 | 25.044 | 28.699 | 24.115 | 31.747 | 33.520 | 28.044 | 29.791 | 43.758 |
| regime=normal | 192 | 36.003 | 37.738 | 37.765 | 36.572 | 38.154 | 37.845 | 54.535 | 53.887 | 40.497 | 47.185 | 60.617 |
| regime=stressed | 72 | 59.086 | 52.457 | 53.404 | 51.393 | 57.761 | 47.914 | 54.101 | 52.690 | 57.103 | 58.238 | 52.075 |
| style=european | 393 | 37.946 | 36.779 | 36.835 | 35.503 | 38.643 | 35.183 | 46.975 | 46.982 | 39.452 | 43.501 | 53.518 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 2.740 | 158 |
| frozen_iv | 0.000 | 830 |
| sticky_strike | 0.000 | 851 |
| sticky_moneyness | 0.000 | 1,014 |
| historical_joint | 0.010 | 1,820 |
| garch | 23.230 | 1,172 |
| g_lsc_var | 0.030 | 1,091 |
| g_lsc_var_pu | 0.210 | 1,116 |
| g_lsc_boot | 0.010 | 1,016 |
| g_mix | 0.030 | 1,090 |
| g_heston | 27.740 | 2,850 |
| (shared) training panel | 0.160 | – |
| (shared) American tables | – | 39,471 |

Secondary: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 6,460 | -11.187 | 0.00026 |  |
| g_lsc_var_pu | persistence | 6,460 | -11.268 | 0.00018 |  |
| g_lsc_boot | persistence | 6,460 | -10.649 | 1.4e-06 |  |
| g_mix | persistence | 6,460 | -10.736 | 2.6e-05 |  |
| g_heston | persistence | 393 | -3.673 | 0.605 |  |
| frozen_iv | persistence | 6,369 | -11.721 | 3.6e-06 |  |

Secondary: parameter and model uncertainty, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 6,460 | 0.351 | 0.255 |  |
| g_mix | g_lsc_var | 6,460 | -0.655 | 0.386 |  |
| g_mix | g_lsc_boot | 6,460 | -0.061 | 0.957 |  |

### DGP `sticky_strike`, h = 20: 6,965 eligible targets, 0 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,965 | 6,965 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,965 | 6,965 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,965 | 6,929 | 0 | 36 | 0 | 0 | 0 | 0 | 0.995 |
| sticky_strike | 6,965 | 6,890 | 74 | 1 | 0 | 0 | 0 | 0 | 0.989 |
| sticky_moneyness | 6,965 | 6,890 | 74 | 1 | 0 | 0 | 0 | 0 | 0.989 |
| historical_joint | 6,965 | 6,890 | 74 | 1 | 0 | 0 | 0 | 0 | 0.989 |
| garch | 6,965 | 6,890 | 74 | 1 | 0 | 0 | 0 | 0 | 0.989 |
| g_lsc_var | 6,965 | 6,938 | 0 | 27 | 0 | 0 | 0 | 0 | 0.996 |
| g_lsc_var_pu | 6,965 | 6,938 | 0 | 27 | 0 | 0 | 0 | 0 | 0.996 |
| g_lsc_boot | 6,965 | 6,938 | 0 | 27 | 0 | 0 | 0 | 0 | 0.996 |
| g_mix | 6,965 | 6,938 | 0 | 27 | 0 | 0 | 0 | 0 | 0.996 |
| g_heston | 6,965 | 0 | 0 | 0 | 5,581 | 1,384 | 0 | 0 | 0.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,965 | – | 87.188 | 262.033 | 0.027 | – | – | – | – |
| persistence_dist | 6,965 | 47.917 | 70.776 | 264.346 | 0.024 | 0.494 | 0.831 | 0.957 | 217.631 |
| frozen_iv | 6,929 | 44.970 | 56.405 | 248.218 | 0.032 | 0.447 | 0.793 | 0.912 | 217.557 |
| sticky_strike | 6,890 | 44.757 | 56.042 | 247.805 | 0.031 | 0.448 | 0.796 | 0.912 | 217.966 |
| sticky_moneyness | 6,890 | 44.798 | 55.674 | 246.338 | 0.032 | 0.448 | 0.791 | 0.908 | 214.201 |
| historical_joint | 6,890 | 46.761 | 61.764 | 257.549 | 0.040 | 0.458 | 0.817 | 0.931 | 229.846 |
| garch | 6,890 | 40.693 | 53.848 | 237.222 | 0.023 | 0.530 | 0.808 | 0.941 | 210.395 |
| g_lsc_var | 6,938 | 45.682 | 60.978 | 251.122 | 0.029 | 0.514 | 0.829 | 0.927 | 244.157 |
| g_lsc_var_pu | 6,938 | 45.232 | 59.826 | 253.483 | 0.028 | 0.551 | 0.845 | 0.947 | 257.286 |
| g_lsc_boot | 6,938 | 45.683 | 60.063 | 255.116 | 0.035 | 0.459 | 0.811 | 0.938 | 228.885 |
| g_mix | 6,938 | 45.656 | 60.375 | 253.728 | 0.025 | 0.511 | 0.816 | 0.936 | 238.746 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,964 | 0.011 | 40.447 | 53.527 |
| historical_joint | 6,964 | 0.011 | 46.459 | 61.358 |
| sticky_moneyness | 6,964 | 0.011 | 44.516 | 55.325 |
| sticky_strike | 6,964 | 0.011 | 44.476 | 55.690 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 635 | 614 | 694 | 496 | 543 | 630 | 679 | 898 | 954 | 786 |
| g_lsc_boot | 622 | 629 | 714 | 652 | 525 | 737 | 622 | 838 | 931 | 668 |
| g_lsc_var | 478 | 577 | 639 | 654 | 685 | 780 | 745 | 758 | 930 | 692 |
| g_lsc_var_pu | 440 | 522 | 650 | 699 | 686 | 848 | 832 | 753 | 879 | 629 |
| g_mix | 559 | 532 | 712 | 667 | 639 | 741 | 722 | 813 | 852 | 701 |
| garch | 633 | 448 | 606 | 606 | 603 | 653 | 937 | 828 | 894 | 682 |
| historical_joint | 592 | 702 | 700 | 562 | 565 | 769 | 599 | 799 | 955 | 647 |
| persistence_dist | 648 | 672 | 768 | 667 | 682 | 670 | 685 | 830 | 832 | 511 |
| sticky_moneyness | 637 | 588 | 670 | 485 | 583 | 609 | 645 | 937 | 948 | 788 |
| sticky_strike | 622 | 584 | 703 | 494 | 572 | 626 | 651 | 919 | 944 | 775 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | sticky_strike | sticky_moneyness | historical_joint | garch | g_lsc_var | g_lsc_var_pu | g_lsc_boot | g_mix | g_heston |
|---|---|---|---|---|---|---|---|---|---|---|---|---|

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 3.000 | 166 |
| frozen_iv | 0.000 | 901 |
| sticky_strike | 0.000 | 919 |
| sticky_moneyness | 0.000 | 1,075 |
| historical_joint | 0.010 | 1,930 |
| garch | 21.850 | 1,262 |
| g_lsc_var | 0.040 | 1,169 |
| g_lsc_var_pu | 0.220 | 1,188 |
| g_lsc_boot | 0.010 | 1,070 |
| g_mix | 0.030 | 1,162 |
| g_heston | 33.460 | 2,973 |
| (shared) training panel | 0.160 | – |
| (shared) American tables | – | 42,302 |

Secondary: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var | persistence | 6,938 | -17.690 | 9.7e-05 |  |
| g_lsc_var_pu | persistence | 6,938 | -18.579 | 4.3e-05 |  |
| g_lsc_boot | persistence | 6,938 | -18.782 | 1.5e-11 |  |
| g_mix | persistence | 6,938 | -18.442 | 2.7e-08 |  |
| g_heston | persistence | 0 | – | – | too few matched targets |
| frozen_iv | persistence | 6,929 | -20.901 | 9.1e-14 |  |

Secondary: parameter and model uncertainty, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| g_lsc_var_pu | g_lsc_var | 6,938 | -0.382 | 0.364 |  |
| g_mix | g_lsc_var | 6,938 | -0.135 | 0.874 |  |
| g_mix | g_lsc_boot | 6,938 | -0.072 | 0.941 |  |

## Early-exercise premium (synthetic counterfactuals; never targets)

DGP `sv`:

| group | n | median /hs | p90 /hs |
|---|---|---|---|
| ETF|listed american|call|atm|div_before_expiry=False | 230 | 0.000 | 0.000 |
| ETF|listed american|call|atm|div_before_expiry=True | 225 | 0.224 | 1.280 |
| ETF|listed american|call|near|div_before_expiry=False | 57 | 0.000 | 0.000 |
| ETF|listed american|call|near|div_before_expiry=True | 31 | 0.752 | 1.100 |
| ETF|listed american|call|otm_far|div_before_expiry=False | 4 | 0.000 | 0.000 |
| ETF|listed american|put|atm|div_before_expiry=False | 220 | 0.167 | 0.857 |
| ETF|listed american|put|atm|div_before_expiry=True | 234 | 0.217 | 0.688 |
| ETF|listed american|put|near|div_before_expiry=False | 31 | 0.222 | 0.397 |
| ETF|listed american|put|near|div_before_expiry=True | 24 | 0.012 | 0.326 |
| ETF|listed american|put|otm_far|div_before_expiry=False | 4 | 0.052 | 0.074 |
| IDX|listed european|call|atm|div_before_expiry=False | 1,304 | 0.000 | 3e-11 |
| IDX|listed european|call|near|div_before_expiry=False | 396 | 0.000 | 5.9e-10 |
| IDX|listed european|call|otm_far|div_before_expiry=False | 35 | 0.000 | 3.4e-12 |
| IDX|listed european|put|atm|div_before_expiry=False | 1,340 | 0.245 | 1.012 |
| IDX|listed european|put|near|div_before_expiry=False | 400 | 0.069 | 0.667 |
| IDX|listed european|put|otm_far|div_before_expiry=False | 15 | 0.051 | 0.156 |

DGP `sticky_strike`:

| group | n | median /hs | p90 /hs |
|---|---|---|---|
| ETF|listed american|call|atm|div_before_expiry=False | 241 | 0.000 | 0.000 |
| ETF|listed american|call|atm|div_before_expiry=True | 242 | 0.229 | 0.886 |
| ETF|listed american|call|near|div_before_expiry=False | 95 | 0.000 | 0.000 |
| ETF|listed american|call|near|div_before_expiry=True | 49 | 0.532 | 0.968 |
| ETF|listed american|call|otm_far|div_before_expiry=False | 11 | 0.000 | 0.000 |
| ETF|listed american|call|otm_far|div_before_expiry=True | 2 | 0.503 | 0.541 |
| ETF|listed american|put|atm|div_before_expiry=False | 235 | 0.144 | 0.466 |
| ETF|listed american|put|atm|div_before_expiry=True | 240 | 0.154 | 0.361 |
| ETF|listed american|put|near|div_before_expiry=False | 64 | 0.051 | 0.324 |
| ETF|listed american|put|near|div_before_expiry=True | 43 | 0.038 | 0.212 |
| ETF|listed american|put|otm_far|div_before_expiry=False | 10 | 0.056 | 0.123 |
| IDX|listed european|call|atm|div_before_expiry=False | 1,251 | 5.1e-13 | 2.2e-06 |
| IDX|listed european|call|near|div_before_expiry=False | 548 | 0.000 | 3.8e-07 |
| IDX|listed european|call|otm_far|div_before_expiry=False | 65 | 0.000 | 1.5e-08 |
| IDX|listed european|put|atm|div_before_expiry=False | 1,251 | 0.152 | 0.394 |
| IDX|listed european|put|near|div_before_expiry=False | 497 | 0.076 | 0.268 |
| IDX|listed european|put|otm_far|div_before_expiry=False | 49 | 0.095 | 0.218 |

