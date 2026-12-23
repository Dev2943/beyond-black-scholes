# Phase 9 ML and hybrid experiments EXP-9-SYN, seed 29 (SYNTHETIC)

> **Synthetic markets only.** These tables show whether the methods and the evaluation discriminate between known dynamics; they say nothing about real-market forecasting performance. Protocol v2: fixed universe, per-target statuses, matched genuine targets in every test, Holm over the whole registered family.

Registrations (sha256): EXP-9-SYN-H1 `3d524acaec4b`, EXP-9-SYN-H20 `249e9324f53b`, EXP-9-SYN-H5 `e2c6fe6c21da`. Market seed 29; fingerprints: sticky_strike `70a7ee4eaeef`, sv `ccdee7edbaff`. Python 3.12.3, numpy 2.5.5.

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
| sv | ml_direct_ridge | persistence_dist | 46,982 | 748 | 748.000 | -0.104 | 0.005 | 0.090 | no |  |
| sv | ml_direct_ridge | frozen_iv | 44,108 | 748 | 748.000 | 0.045 | 0.300 | 1.000 | no |  |
| sv | ml_direct_ridge | garch | 46,196 | 748 | 748.000 | 0.006 | 0.851 | 1.000 | no |  |
| sv | ml_direct_quad | persistence_dist | 46,982 | 748 | 748.000 | -0.114 | 0.002 | 0.033 | yes |  |
| sv | ml_direct_quad | frozen_iv | 44,108 | 748 | 748.000 | 0.035 | 0.413 | 1.000 | no |  |
| sv | ml_direct_quad | garch | 46,196 | 748 | 748.000 | -0.004 | 0.909 | 1.000 | no |  |
| sv | ml_direct_gbdt | persistence_dist | 46,982 | 748 | 748.000 | -0.110 | 0.003 | 0.071 | no |  |
| sv | ml_direct_gbdt | frozen_iv | 44,108 | 748 | 748.000 | 0.038 | 0.379 | 1.000 | no |  |
| sv | ml_direct_gbdt | garch | 46,196 | 748 | 748.000 | 0.003 | 0.926 | 1.000 | no |  |
| sv | ml_resid_ridge | persistence_dist | 44,108 | 748 | 748.000 | -0.137 | 1.7e-10 | 5.2e-09 | yes |  |
| sv | ml_resid_ridge | frozen_iv | 44,108 | 748 | 748.000 | 0.008 | 0.651 | 1.000 | no |  |
| sv | ml_resid_ridge | garch | 43,584 | 748 | 748.000 | -0.022 | 0.492 | 1.000 | no |  |
| sv | ml_resid_gbdt | persistence_dist | 44,108 | 748 | 748.000 | -0.123 | 1.1e-07 | 3.1e-06 | yes |  |
| sv | ml_resid_gbdt | frozen_iv | 44,108 | 748 | 748.000 | 0.023 | 0.216 | 1.000 | no |  |
| sv | ml_resid_gbdt | garch | 43,584 | 748 | 748.000 | -0.006 | 0.866 | 1.000 | no |  |
| sv | ml_state_ridge | persistence_dist | 44,025 | 748 | 748.000 | -0.057 | 0.085 | 1.000 | no |  |
| sv | ml_state_ridge | frozen_iv | 44,025 | 748 | 748.000 | 0.095 | 0.005 | 0.090 | no |  |
| sv | ml_state_ridge | garch | 43,584 | 748 | 748.000 | 0.077 | 0.042 | 0.712 | no |  |
| sv | ml_ens | persistence_dist | 46,982 | 748 | 748.000 | -0.134 | 0.00014 | 0.003 | yes |  |
| sv | ml_ens | frozen_iv | 44,108 | 748 | 748.000 | 0.014 | 0.736 | 1.000 | no |  |
| sv | ml_ens | garch | 46,196 | 748 | 748.000 | -0.022 | 0.498 | 1.000 | no |  |
| sticky_strike | ml_direct_ridge | persistence_dist | 48,096 | 748 | 748.000 | 0.218 | 1.6e-05 | 0.00043 | yes |  |
| sticky_strike | ml_direct_ridge | frozen_iv | 45,658 | 748 | 748.000 | 0.424 | 5.5e-14 | 2.1e-12 | yes |  |
| sticky_strike | ml_direct_ridge | garch | 47,514 | 748 | 748.000 | 0.455 | 2.2e-16 | 9.3e-15 | yes |  |
| sticky_strike | ml_direct_quad | persistence_dist | 48,096 | 748 | 748.000 | 0.203 | 7e-05 | 0.002 | yes |  |
| sticky_strike | ml_direct_quad | frozen_iv | 45,658 | 748 | 748.000 | 0.408 | 6.6e-13 | 2.4e-11 | yes |  |
| sticky_strike | ml_direct_quad | garch | 47,514 | 748 | 748.000 | 0.438 | 2.4e-15 | 1e-13 | yes |  |
| sticky_strike | ml_direct_gbdt | persistence_dist | 48,096 | 748 | 748.000 | 0.167 | 0.00045 | 0.011 | yes |  |
| sticky_strike | ml_direct_gbdt | frozen_iv | 45,658 | 748 | 748.000 | 0.376 | 3.3e-12 | 1.1e-10 | yes |  |
| sticky_strike | ml_direct_gbdt | garch | 47,514 | 748 | 748.000 | 0.399 | 1.9e-14 | 7.6e-13 | yes |  |
| sticky_strike | ml_resid_ridge | persistence_dist | 45,658 | 748 | 748.000 | -0.191 | 7.3e-14 | 2.7e-12 | yes |  |
| sticky_strike | ml_resid_ridge | frozen_iv | 45,658 | 748 | 748.000 | 0.009 | 0.647 | 1.000 | no |  |
| sticky_strike | ml_resid_ridge | garch | 45,247 | 748 | 748.000 | 0.044 | 0.096 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | persistence_dist | 45,658 | 748 | 748.000 | -0.183 | 2.1e-11 | 6.6e-10 | yes |  |
| sticky_strike | ml_resid_gbdt | frozen_iv | 45,658 | 748 | 748.000 | 0.018 | 0.429 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | garch | 45,247 | 748 | 748.000 | 0.058 | 0.038 | 0.675 | no |  |
| sticky_strike | ml_state_ridge | persistence_dist | 45,592 | 748 | 748.000 | 0.414 | 3e-06 | 8.5e-05 | yes |  |
| sticky_strike | ml_state_ridge | frozen_iv | 45,592 | 748 | 748.000 | 0.617 | 1e-12 | 3.5e-11 | yes |  |
| sticky_strike | ml_state_ridge | garch | 45,247 | 748 | 748.000 | 0.634 | 8.3e-13 | 2.9e-11 | yes |  |
| sticky_strike | ml_ens | persistence_dist | 48,096 | 748 | 748.000 | 0.169 | 0.00052 | 0.012 | yes |  |
| sticky_strike | ml_ens | frozen_iv | 45,658 | 748 | 748.000 | 0.377 | 7.2e-12 | 2.3e-10 | yes |  |
| sticky_strike | ml_ens | garch | 47,514 | 748 | 748.000 | 0.405 | 3.6e-14 | 1.4e-12 | yes |  |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 35,439 | 748.000 | -0.186 | 3.2e-05 | 0.00083 | yes |
| sv | ml_direct_ridge | frozen_iv | 34,172 | 748.000 | 0.090 | 0.091 | 1.000 | no |
| sv | ml_direct_ridge | garch | 35,439 | 748.000 | -0.010 | 0.825 | 1.000 | no |
| sv | ml_direct_quad | persistence_dist | 35,439 | 748.000 | -0.205 | 3.5e-06 | 9.8e-05 | yes |
| sv | ml_direct_quad | frozen_iv | 34,172 | 748.000 | 0.070 | 0.175 | 1.000 | no |
| sv | ml_direct_quad | garch | 35,439 | 748.000 | -0.028 | 0.507 | 1.000 | no |
| sv | ml_direct_gbdt | persistence_dist | 35,439 | 748.000 | -0.192 | 2.7e-05 | 0.00072 | yes |
| sv | ml_direct_gbdt | frozen_iv | 34,172 | 748.000 | 0.083 | 0.116 | 1.000 | no |
| sv | ml_direct_gbdt | garch | 35,439 | 748.000 | -0.015 | 0.729 | 1.000 | no |
| sv | ml_resid_ridge | persistence_dist | 34,172 | 748.000 | -0.249 | 6.6e-16 | 2.5e-14 | yes |
| sv | ml_resid_ridge | frozen_iv | 34,172 | 748.000 | 0.027 | 0.263 | 1.000 | no |
| sv | ml_resid_ridge | garch | 34,172 | 748.000 | -0.076 | 0.041 | 0.863 | no |
| sv | ml_resid_gbdt | persistence_dist | 34,172 | 748.000 | -0.230 | 5.1e-12 | 1.7e-10 | yes |
| sv | ml_resid_gbdt | frozen_iv | 34,172 | 748.000 | 0.046 | 0.054 | 1.000 | no |
| sv | ml_resid_gbdt | garch | 34,172 | 748.000 | -0.058 | 0.147 | 1.000 | no |
| sv | ml_state_ridge | persistence_dist | 34,172 | 748.000 | -0.144 | 0.002 | 0.045 | yes |
| sv | ml_state_ridge | frozen_iv | 34,172 | 748.000 | 0.133 | 0.004 | 0.085 | no |
| sv | ml_state_ridge | garch | 34,172 | 748.000 | 0.029 | 0.569 | 1.000 | no |
| sv | ml_ens | persistence_dist | 35,439 | 748.000 | -0.222 | 2.4e-07 | 6.9e-06 | yes |
| sv | ml_ens | frozen_iv | 34,172 | 748.000 | 0.053 | 0.300 | 1.000 | no |
| sv | ml_ens | garch | 35,439 | 748.000 | -0.046 | 0.263 | 1.000 | no |
| sticky_strike | ml_direct_ridge | persistence_dist | 35,901 | 748.000 | 0.104 | 0.061 | 1.000 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 34,703 | 748.000 | 0.454 | 4.8e-13 | 1.6e-11 | yes |
| sticky_strike | ml_direct_ridge | garch | 35,901 | 748.000 | 0.495 | 4.4e-16 | 1.7e-14 | yes |
| sticky_strike | ml_direct_quad | persistence_dist | 35,901 | 748.000 | 0.074 | 0.196 | 1.000 | no |
| sticky_strike | ml_direct_quad | frozen_iv | 34,703 | 748.000 | 0.423 | 3.3e-11 | 1.1e-09 | yes |
| sticky_strike | ml_direct_quad | garch | 35,901 | 748.000 | 0.465 | 4.4e-14 | 1.6e-12 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 35,901 | 748.000 | 0.027 | 0.598 | 1.000 | no |
| sticky_strike | ml_direct_gbdt | frozen_iv | 34,703 | 748.000 | 0.377 | 5.5e-11 | 1.7e-09 | yes |
| sticky_strike | ml_direct_gbdt | garch | 35,901 | 748.000 | 0.418 | 4.1e-14 | 1.5e-12 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 34,703 | 748.000 | -0.329 | 1.2e-21 | 4.8e-20 | yes |
| sticky_strike | ml_resid_ridge | frozen_iv | 34,703 | 748.000 | 0.019 | 0.453 | 1.000 | no |
| sticky_strike | ml_resid_ridge | garch | 34,703 | 748.000 | 0.068 | 0.027 | 0.603 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 34,703 | 748.000 | -0.310 | 4e-16 | 1.6e-14 | yes |
| sticky_strike | ml_resid_gbdt | frozen_iv | 34,703 | 748.000 | 0.038 | 0.197 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | garch | 34,703 | 748.000 | 0.087 | 0.011 | 0.247 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 34,703 | 748.000 | -0.340 | 1.2e-16 | 4.9e-15 | yes |
| sticky_strike | ml_state_ridge | frozen_iv | 34,703 | 748.000 | 0.008 | 0.803 | 1.000 | no |
| sticky_strike | ml_state_ridge | garch | 34,703 | 748.000 | 0.057 | 0.116 | 1.000 | no |
| sticky_strike | ml_ens | persistence_dist | 35,901 | 748.000 | 0.031 | 0.556 | 1.000 | no |
| sticky_strike | ml_ens | frozen_iv | 34,703 | 748.000 | 0.380 | 1.4e-10 | 4.3e-09 | yes |
| sticky_strike | ml_ens | garch | 35,901 | 748.000 | 0.422 | 1.5e-13 | 5.3e-12 | yes |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 11,543 | 748.000 | -0.022 | 0.482 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 9,936 | 748.000 | 0.00063 | 0.987 | 1.000 | no |
| sv | ml_direct_ridge | garch | 10,757 | 683.000 | 0.050 | 0.090 | 1.000 | no |
| sv | ml_direct_quad | persistence_dist | 11,543 | 748.000 | -0.024 | 0.434 | 1.000 | no |
| sv | ml_direct_quad | frozen_iv | 9,936 | 748.000 | -0.00096 | 0.979 | 1.000 | no |
| sv | ml_direct_quad | garch | 10,757 | 683.000 | 0.049 | 0.092 | 1.000 | no |
| sv | ml_direct_gbdt | persistence_dist | 11,543 | 748.000 | -0.028 | 0.387 | 1.000 | no |
| sv | ml_direct_gbdt | frozen_iv | 9,936 | 748.000 | -0.008 | 0.833 | 1.000 | no |
| sv | ml_direct_gbdt | garch | 10,757 | 683.000 | 0.050 | 0.103 | 1.000 | no |
| sv | ml_resid_ridge | persistence_dist | 9,936 | 748.000 | -0.026 | 0.093 | 1.000 | no |
| sv | ml_resid_ridge | frozen_iv | 9,936 | 748.000 | -0.011 | 0.443 | 1.000 | no |
| sv | ml_resid_ridge | garch | 9,412 | 683.000 | 0.040 | 0.127 | 1.000 | no |
| sv | ml_resid_gbdt | persistence_dist | 9,936 | 748.000 | -0.016 | 0.316 | 1.000 | no |
| sv | ml_resid_gbdt | frozen_iv | 9,936 | 748.000 | -0.001 | 0.941 | 1.000 | no |
| sv | ml_resid_gbdt | garch | 9,412 | 683.000 | 0.048 | 0.079 | 1.000 | no |
| sv | ml_state_ridge | persistence_dist | 9,853 | 735.000 | 0.028 | 0.303 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 9,853 | 735.000 | 0.045 | 0.093 | 1.000 | no |
| sv | ml_state_ridge | garch | 9,412 | 683.000 | 0.112 | 0.00017 | 0.005 | yes |
| sv | ml_ens | persistence_dist | 11,543 | 748.000 | -0.046 | 0.124 | 1.000 | no |
| sv | ml_ens | frozen_iv | 9,936 | 748.000 | -0.025 | 0.479 | 1.000 | no |
| sv | ml_ens | garch | 10,757 | 683.000 | 0.029 | 0.296 | 1.000 | no |
| sticky_strike | ml_direct_ridge | persistence_dist | 12,195 | 748.000 | 0.332 | 4e-09 | 1.2e-07 | yes |
| sticky_strike | ml_direct_ridge | frozen_iv | 10,955 | 748.000 | 0.394 | 1.1e-10 | 3.8e-09 | yes |
| sticky_strike | ml_direct_ridge | garch | 11,613 | 702.000 | 0.431 | 1.4e-12 | 5.5e-11 | yes |
| sticky_strike | ml_direct_quad | persistence_dist | 12,195 | 748.000 | 0.332 | 1.9e-09 | 6.1e-08 | yes |
| sticky_strike | ml_direct_quad | frozen_iv | 10,955 | 748.000 | 0.393 | 5.5e-11 | 1.9e-09 | yes |
| sticky_strike | ml_direct_quad | garch | 11,613 | 702.000 | 0.434 | 3.1e-13 | 1.3e-11 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 12,195 | 748.000 | 0.308 | 8e-08 | 2.3e-06 | yes |
| sticky_strike | ml_direct_gbdt | frozen_iv | 10,955 | 748.000 | 0.375 | 3.4e-09 | 1.1e-07 | yes |
| sticky_strike | ml_direct_gbdt | garch | 11,613 | 702.000 | 0.407 | 4.9e-11 | 1.8e-09 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 10,955 | 748.000 | -0.054 | 0.006 | 0.149 | no |
| sticky_strike | ml_resid_ridge | frozen_iv | 10,955 | 748.000 | -0.00036 | 0.983 | 1.000 | no |
| sticky_strike | ml_resid_ridge | garch | 10,544 | 702.000 | 0.033 | 0.153 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 10,955 | 748.000 | -0.056 | 0.003 | 0.084 | no |
| sticky_strike | ml_resid_gbdt | frozen_iv | 10,955 | 748.000 | -0.003 | 0.877 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | garch | 10,544 | 702.000 | 0.030 | 0.181 | 1.000 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 10,889 | 739.000 | 1.183 | 3.8e-12 | 1.4e-10 | yes |
| sticky_strike | ml_state_ridge | frozen_iv | 10,889 | 739.000 | 1.235 | 2.3e-13 | 9.7e-12 | yes |
| sticky_strike | ml_state_ridge | garch | 10,544 | 702.000 | 1.295 | 4.2e-13 | 1.7e-11 | yes |
| sticky_strike | ml_ens | persistence_dist | 12,195 | 748.000 | 0.308 | 9.1e-08 | 2.6e-06 | yes |
| sticky_strike | ml_ens | frozen_iv | 10,955 | 748.000 | 0.374 | 3.8e-09 | 1.2e-07 | yes |
| sticky_strike | ml_ens | garch | 11,613 | 702.000 | 0.411 | 4.6e-11 | 1.7e-09 | yes |

### DGP `sv`, h = 1: 46,982 eligible targets, 43,584 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 46,982 | 46,982 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 46,982 | 46,982 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 46,982 | 44,108 | 0 | 2,874 | 0 | 0 | 0 | 0 | 0.939 |
| garch | 46,982 | 46,196 | 524 | 262 | 0 | 0 | 0 | 0 | 0.983 |
| g_lsc_boot | 46,982 | 46,846 | 0 | 136 | 0 | 0 | 0 | 0 | 0.997 |
| ml_direct_ridge | 46,982 | 46,982 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 46,982 | 46,982 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 46,982 | 46,982 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 46,982 | 46,982 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 46,982 | 46,982 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 46,982 | 44,108 | 0 | 2,874 | 0 | 0 | 0 | 0 | 0.939 |
| ml_resid_gbdt | 46,982 | 44,108 | 0 | 2,874 | 0 | 0 | 0 | 0 | 0.939 |
| ml_state_ridge | 46,982 | 44,025 | 0 | 2,957 | 0 | 0 | 0 | 0 | 0.937 |
| ml_ens | 46,982 | 46,982 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 46,982 | – | 7.276 | 14.563 | 0.183 | – | – | – | – |
| persistence_dist | 46,982 | 5.478 | 7.228 | 14.584 | 0.178 | 0.491 | 0.787 | 0.937 | 21.358 |
| frozen_iv | 44,108 | 5.476 | 7.219 | 15.425 | 0.173 | 0.457 | 0.762 | 0.930 | 22.892 |
| garch | 46,196 | 5.360 | 7.137 | 15.546 | 0.181 | 0.422 | 0.718 | 0.879 | 20.844 |
| g_lsc_boot | 46,846 | 5.366 | 7.129 | 15.905 | 0.181 | 0.545 | 0.835 | 0.953 | 26.927 |
| ml_direct_ridge | 46,982 | 5.341 | 7.176 | 14.994 | 0.173 | 0.512 | 0.783 | 0.906 | 25.192 |
| ml_direct_quad | 46,982 | 5.326 | 7.158 | 14.948 | 0.173 | 0.511 | 0.783 | 0.906 | 24.984 |
| ml_direct_gbdt | 46,982 | 5.334 | 7.195 | 15.037 | 0.174 | 0.520 | 0.788 | 0.916 | 25.331 |
| ml_direct_gbdt_c | 46,982 | 5.308 | 7.195 | 16.067 | 0.174 | 0.520 | 0.788 | 0.916 | 24.728 |
| ml_direct_gbdt_noscale | 46,982 | 5.663 | 7.258 | 14.639 | 0.173 | 0.483 | 0.783 | 0.931 | 20.740 |
| ml_resid_ridge | 44,108 | 5.490 | 7.276 | 15.755 | 0.175 | 0.499 | 0.801 | 0.940 | 25.423 |
| ml_resid_gbdt | 44,108 | 5.502 | 7.280 | 15.797 | 0.176 | 0.498 | 0.799 | 0.939 | 25.335 |
| ml_state_ridge | 44,025 | 5.594 | 7.524 | 16.110 | 0.167 | 0.510 | 0.799 | 0.932 | 26.256 |
| ml_ens | 46,982 | 5.306 | 7.154 | 14.892 | 0.177 | 0.516 | 0.791 | 0.916 | 25.122 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 43,584 | 5.492 | 7.243 | 15.492 |
| g_lsc_boot | 43,584 | 5.526 | 7.363 | 16.027 |
| garch | 43,584 | 5.561 | 7.400 | 15.970 |
| ml_direct_gbdt | 43,584 | 5.569 | 7.511 | 15.548 |
| ml_direct_gbdt_c | 43,584 | 5.541 | 7.510 | 16.621 |
| ml_direct_gbdt_noscale | 43,584 | 5.899 | 7.577 | 15.131 |
| ml_direct_quad | 43,584 | 5.559 | 7.468 | 15.455 |
| ml_direct_ridge | 43,584 | 5.575 | 7.488 | 15.503 |
| ml_ens | 43,584 | 5.540 | 7.467 | 15.397 |
| ml_resid_gbdt | 43,584 | 5.518 | 7.302 | 15.866 |
| ml_resid_ridge | 43,584 | 5.506 | 7.299 | 15.824 |
| ml_state_ridge | 43,584 | 5.609 | 7.544 | 16.166 |
| persistence | 43,584 | – | 7.601 | 15.055 |
| persistence_dist | 43,584 | 5.714 | 7.547 | 15.076 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 46,720 | 0.011 | 5.343 | 7.117 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 4,794 | 4,643 | 4,727 | 3,869 | 3,402 | 3,772 | 4,252 | 4,440 | 4,651 | 5,558 |
| g_lsc_boot | 3,711 | 4,583 | 5,361 | 4,939 | 5,071 | 5,378 | 4,937 | 4,487 | 4,524 | 3,855 |
| garch | 6,128 | 4,580 | 4,431 | 3,734 | 3,867 | 4,272 | 4,025 | 3,614 | 4,802 | 6,743 |
| ml_direct_gbdt | 4,712 | 4,187 | 4,740 | 4,563 | 5,344 | 5,275 | 4,729 | 4,171 | 4,203 | 5,058 |
| ml_direct_gbdt_c | 4,712 | 4,187 | 4,740 | 4,563 | 5,344 | 5,275 | 4,729 | 4,171 | 4,203 | 5,058 |
| ml_direct_gbdt_noscale | 4,914 | 4,787 | 4,907 | 4,262 | 4,780 | 4,566 | 4,515 | 4,486 | 4,678 | 5,087 |
| ml_direct_quad | 4,841 | 4,178 | 4,705 | 4,474 | 5,294 | 5,118 | 4,596 | 4,330 | 4,272 | 5,174 |
| ml_direct_ridge | 4,917 | 4,203 | 4,731 | 4,576 | 5,237 | 5,040 | 4,636 | 4,261 | 4,283 | 5,098 |
| ml_ens | 4,707 | 4,210 | 4,855 | 4,592 | 5,219 | 5,215 | 4,714 | 4,201 | 4,281 | 4,988 |
| ml_resid_gbdt | 4,125 | 4,327 | 4,944 | 4,333 | 4,398 | 4,357 | 4,228 | 4,231 | 4,559 | 4,606 |
| ml_resid_ridge | 4,104 | 4,410 | 4,972 | 4,416 | 4,214 | 4,473 | 4,291 | 4,256 | 4,480 | 4,492 |
| ml_state_ridge | 4,375 | 4,076 | 4,901 | 4,273 | 4,565 | 4,621 | 4,500 | 4,287 | 4,080 | 4,347 |
| persistence_dist | 4,748 | 4,694 | 5,091 | 4,713 | 4,721 | 4,650 | 4,338 | 4,383 | 4,609 | 5,035 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 4,946 | 3.676 | 3.678 | 3.624 | 3.767 | 3.673 | 3.677 | 3.654 | 3.650 | 3.787 | 3.664 | 3.664 | 3.776 | 3.647 |
| american_exdiv_in_horizon=False | 9,260 | 4.020 | 3.996 | 3.938 | 4.037 | 4.004 | 4.004 | 4.001 | 3.990 | 4.090 | 3.971 | 3.976 | 4.067 | 3.981 |
| american_exdiv_in_horizon=True | 152 | 5.033 | 4.750 | 5.139 | 4.940 | 5.033 | 5.000 | 5.177 | 5.161 | 5.255 | 4.909 | 4.907 | 4.976 | 5.063 |
| american_put | 4,466 | 4.434 | 4.373 | 4.327 | 4.366 | 4.406 | 4.399 | 4.426 | 4.407 | 4.466 | 4.344 | 4.354 | 4.420 | 4.389 |
| half_spread=tight | 5,765 | 4.431 | 4.371 | 4.354 | 4.440 | 4.406 | 4.396 | 4.407 | 4.389 | 4.492 | 4.344 | 4.353 | 4.499 | 4.382 |
| half_spread=wide | 37,819 | 5.909 | 5.663 | 5.745 | 5.692 | 5.753 | 5.737 | 5.746 | 5.717 | 6.114 | 5.683 | 5.696 | 5.778 | 5.716 |
| maturity=11-25d | 10,680 | 5.847 | 5.583 | 5.633 | 5.627 | 5.770 | 5.751 | 5.762 | 5.727 | 6.036 | 5.609 | 5.608 | 5.676 | 5.722 |
| maturity=<=10d | 4,290 | 9.291 | 8.765 | 8.719 | 8.883 | 9.222 | 9.223 | 9.202 | 9.055 | 10.435 | 8.726 | 8.764 | 8.817 | 9.160 |
| maturity=>25d | 28,614 | 5.128 | 4.968 | 5.060 | 4.985 | 4.955 | 4.938 | 4.953 | 4.945 | 5.168 | 4.985 | 4.998 | 5.102 | 4.928 |
| moneyness=atm | 33,804 | 6.224 | 6.042 | 6.112 | 6.069 | 6.100 | 6.082 | 6.093 | 6.070 | 6.437 | 6.071 | 6.082 | 6.111 | 6.065 |
| moneyness=near | 9,126 | 4.121 | 3.737 | 3.811 | 3.778 | 3.918 | 3.907 | 3.915 | 3.869 | 4.182 | 3.698 | 3.714 | 3.996 | 3.877 |
| moneyness=otm_far | 654 | 1.555 | 1.575 | 1.506 | 1.883 | 1.575 | 1.577 | 1.572 | 1.572 | 2.077 | 1.567 | 1.567 | 2.137 | 1.561 |
| regime=calm | 14,186 | 4.309 | 4.189 | 4.219 | 4.264 | 4.004 | 4.001 | 4.056 | 4.045 | 4.421 | 4.227 | 4.272 | 4.043 | 4.015 |
| regime=normal | 14,655 | 5.752 | 5.475 | 5.682 | 5.497 | 5.574 | 5.565 | 5.536 | 5.520 | 5.985 | 5.491 | 5.501 | 5.627 | 5.548 |
| regime=stressed | 14,743 | 7.027 | 6.764 | 6.732 | 6.770 | 7.087 | 7.053 | 7.058 | 7.003 | 7.236 | 6.753 | 6.734 | 7.097 | 6.998 |
| style=american | 9,412 | 4.036 | 4.008 | 3.958 | 4.051 | 4.021 | 4.020 | 4.020 | 4.009 | 4.109 | 3.986 | 3.991 | 4.081 | 3.999 |
| style=european | 34,172 | 6.176 | 5.901 | 6.002 | 5.932 | 6.003 | 5.983 | 5.996 | 5.963 | 6.392 | 5.925 | 5.939 | 6.029 | 5.964 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 2 |
| persistence_dist | 3.950 | 743 |
| frozen_iv | 0.000 | 4,421 |
| garch | 30.160 | 5,885 |
| g_lsc_boot | 0.010 | 6,219 |
| ml_direct_ridge | 14.540 | 6,028 |
| ml_direct_quad | 17.590 | 906 |
| ml_direct_gbdt | 73.020 | 1,490 |
| ml_direct_gbdt_c | 71.600 | 1,499 |
| ml_direct_gbdt_noscale | 73.480 | 1,474 |
| ml_resid_ridge | 11.000 | 4,500 |
| ml_resid_gbdt | 174.060 | 6,862 |
| ml_state_ridge | 0.930 | 5,360 |
| ml_ens | 73.960 | 1,521 |
| (shared) training panel | 0.440 | – |
| (shared) American tables | – | 8,992 |

Secondary S2: ablations, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 46,982 | 0.266 | 8.9e-16 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 46,982 | -0.020 | 7.5e-10 |  |
| ml_direct_quad | ml_direct_ridge | 46,982 | -0.010 | 0.050 |  |
| ml_direct_gbdt | ml_direct_ridge | 46,982 | -0.005 | 0.643 |  |
| ml_ens | ml_direct_ridge | 46,982 | -0.030 | 9.3e-05 |  |
| ml_ens | ml_direct_gbdt | 46,982 | -0.025 | 0.003 |  |
| ml_resid_gbdt | ml_resid_ridge | 44,108 | 0.014 | 0.127 |  |

Secondary S3: against the strongest G method, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 46,846 | -0.063 | 0.179 |  |
| ml_direct_quad | g_lsc_boot | 46,846 | -0.071 | 0.119 |  |
| ml_direct_gbdt | g_lsc_boot | 46,846 | -0.065 | 0.165 |  |
| ml_resid_ridge | g_lsc_boot | 44,025 | -0.031 | 0.115 |  |
| ml_resid_gbdt | g_lsc_boot | 44,025 | -0.017 | 0.393 |  |
| ml_state_ridge | g_lsc_boot | 44,025 | 0.055 | 0.067 |  |
| ml_ens | g_lsc_boot | 46,846 | -0.091 | 0.046 |  |

Secondary S4: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 46,982 | -0.066 | 0.013 |  |
| ml_direct_quad | persistence | 46,982 | -0.079 | 0.003 |  |
| ml_direct_gbdt | persistence | 46,982 | -0.050 | 0.107 |  |
| ml_resid_ridge | persistence | 44,108 | -0.209 | 9.2e-12 |  |
| ml_resid_gbdt | persistence | 44,108 | -0.200 | 5.4e-10 |  |
| ml_state_ridge | persistence | 44,025 | -0.001 | 0.978 |  |
| ml_ens | persistence | 46,982 | -0.083 | 0.0005 |  |

### DGP `sticky_strike`, h = 1: 48,096 eligible targets, 45,247 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 48,096 | 48,096 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 48,096 | 48,096 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 48,096 | 45,658 | 0 | 2,438 | 0 | 0 | 0 | 0 | 0.949 |
| garch | 48,096 | 47,514 | 411 | 171 | 0 | 0 | 0 | 0 | 0.988 |
| g_lsc_boot | 48,096 | 47,984 | 0 | 112 | 0 | 0 | 0 | 0 | 0.998 |
| ml_direct_ridge | 48,096 | 48,096 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 48,096 | 48,096 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 48,096 | 48,096 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 48,096 | 48,096 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 48,096 | 48,096 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 48,096 | 45,658 | 0 | 2,438 | 0 | 0 | 0 | 0 | 0.949 |
| ml_resid_gbdt | 48,096 | 45,658 | 0 | 2,438 | 0 | 0 | 0 | 0 | 0.949 |
| ml_state_ridge | 48,096 | 45,592 | 0 | 2,504 | 0 | 0 | 0 | 0 | 0.948 |
| ml_ens | 48,096 | 48,096 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 48,096 | – | 7.613 | 14.984 | 0.153 | – | – | – | – |
| persistence_dist | 48,096 | 5.650 | 7.496 | 14.931 | 0.151 | 0.484 | 0.780 | 0.937 | 21.179 |
| frozen_iv | 45,658 | 5.557 | 7.493 | 14.930 | 0.141 | 0.468 | 0.746 | 0.909 | 21.927 |
| garch | 47,514 | 5.362 | 7.194 | 14.546 | 0.154 | 0.478 | 0.748 | 0.906 | 21.471 |
| g_lsc_boot | 47,984 | 5.330 | 7.290 | 15.253 | 0.151 | 0.508 | 0.804 | 0.948 | 24.913 |
| ml_direct_ridge | 48,096 | 5.815 | 7.458 | 15.186 | 0.143 | 0.527 | 0.760 | 0.894 | 27.399 |
| ml_direct_quad | 48,096 | 5.793 | 7.424 | 14.896 | 0.140 | 0.525 | 0.759 | 0.894 | 27.419 |
| ml_direct_gbdt | 48,096 | 5.751 | 7.447 | 15.100 | 0.145 | 0.518 | 0.753 | 0.892 | 26.241 |
| ml_direct_gbdt_c | 48,096 | 5.709 | 7.446 | 15.879 | 0.145 | 0.518 | 0.753 | 0.892 | 25.416 |
| ml_direct_gbdt_noscale | 48,096 | 5.848 | 7.537 | 14.946 | 0.144 | 0.489 | 0.785 | 0.937 | 21.515 |
| ml_resid_ridge | 45,658 | 5.570 | 7.551 | 16.487 | 0.143 | 0.513 | 0.798 | 0.937 | 25.585 |
| ml_resid_gbdt | 45,658 | 5.580 | 7.549 | 15.603 | 0.144 | 0.515 | 0.797 | 0.936 | 25.818 |
| ml_state_ridge | 45,592 | 5.831 | 7.892 | 16.675 | 0.136 | 0.502 | 0.785 | 0.928 | 26.942 |
| ml_ens | 48,096 | 5.755 | 7.420 | 15.054 | 0.144 | 0.524 | 0.760 | 0.895 | 26.788 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 45,247 | 5.573 | 7.512 | 14.977 |
| g_lsc_boot | 45,247 | 5.497 | 7.523 | 15.589 |
| garch | 45,247 | 5.532 | 7.417 | 14.877 |
| ml_direct_gbdt | 45,247 | 5.956 | 7.717 | 15.518 |
| ml_direct_gbdt_c | 45,247 | 5.912 | 7.716 | 16.323 |
| ml_direct_gbdt_noscale | 45,247 | 6.046 | 7.811 | 15.358 |
| ml_direct_quad | 45,247 | 5.999 | 7.690 | 15.307 |
| ml_direct_ridge | 45,247 | 6.022 | 7.729 | 15.606 |
| ml_ens | 45,247 | 5.960 | 7.688 | 15.472 |
| ml_resid_gbdt | 45,247 | 5.596 | 7.569 | 15.653 |
| ml_resid_ridge | 45,247 | 5.586 | 7.572 | 16.543 |
| ml_state_ridge | 45,247 | 5.839 | 7.902 | 16.699 |
| persistence | 45,247 | – | 7.897 | 15.398 |
| persistence_dist | 45,247 | 5.857 | 7.772 | 15.344 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 47,925 | 0.009 | 5.350 | 7.180 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 5,550 | 4,649 | 3,857 | 4,540 | 4,555 | 4,286 | 4,227 | 3,421 | 4,733 | 5,840 |
| g_lsc_boot | 4,606 | 4,906 | 5,189 | 4,662 | 5,178 | 5,057 | 4,823 | 4,426 | 4,470 | 4,667 |
| garch | 5,878 | 3,686 | 4,914 | 4,127 | 4,946 | 5,081 | 4,021 | 4,496 | 4,426 | 5,939 |
| ml_direct_gbdt | 6,024 | 3,622 | 4,210 | 4,295 | 5,578 | 6,233 | 4,787 | 3,512 | 4,124 | 5,711 |
| ml_direct_gbdt_c | 6,024 | 3,622 | 4,210 | 4,295 | 5,578 | 6,233 | 4,787 | 3,512 | 4,124 | 5,711 |
| ml_direct_gbdt_noscale | 4,966 | 4,907 | 5,062 | 4,370 | 4,696 | 5,161 | 4,847 | 4,312 | 4,594 | 5,181 |
| ml_direct_quad | 5,777 | 3,583 | 4,191 | 4,326 | 5,460 | 6,567 | 4,885 | 3,781 | 3,856 | 5,670 |
| ml_direct_ridge | 5,931 | 3,556 | 4,288 | 4,338 | 5,632 | 6,638 | 4,732 | 3,593 | 3,871 | 5,517 |
| ml_ens | 5,854 | 3,562 | 4,207 | 4,409 | 5,524 | 6,350 | 4,826 | 3,714 | 4,061 | 5,589 |
| ml_resid_gbdt | 4,417 | 4,415 | 4,795 | 4,734 | 5,178 | 4,869 | 4,293 | 3,932 | 4,366 | 4,659 |
| ml_resid_ridge | 4,510 | 4,454 | 4,914 | 4,661 | 4,996 | 4,884 | 4,429 | 3,938 | 4,327 | 4,545 |
| ml_state_ridge | 4,624 | 4,608 | 4,363 | 4,457 | 5,008 | 4,875 | 4,509 | 3,926 | 4,235 | 4,987 |
| persistence_dist | 5,134 | 5,064 | 4,976 | 4,525 | 4,737 | 4,863 | 4,667 | 4,234 | 4,622 | 5,274 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 5,603 | 3.515 | 3.484 | 3.473 | 3.576 | 3.789 | 3.786 | 3.783 | 3.763 | 3.687 | 3.512 | 3.509 | 4.687 | 3.776 |
| american_exdiv_in_horizon=False | 10,390 | 4.138 | 4.083 | 4.053 | 4.115 | 4.462 | 4.464 | 4.438 | 4.393 | 4.246 | 4.080 | 4.079 | 5.220 | 4.441 |
| american_exdiv_in_horizon=True | 154 | 3.288 | 3.112 | 3.091 | 3.357 | 3.886 | 3.940 | 3.736 | 3.690 | 3.382 | 3.144 | 3.127 | 3.783 | 3.752 |
| american_put | 4,941 | 4.817 | 4.733 | 4.681 | 4.702 | 5.208 | 5.215 | 5.159 | 5.085 | 4.852 | 4.695 | 4.697 | 5.779 | 5.173 |
| half_spread=tight | 6,208 | 4.614 | 4.512 | 4.488 | 4.569 | 4.983 | 4.989 | 4.957 | 4.884 | 4.706 | 4.519 | 4.518 | 6.239 | 4.961 |
| half_spread=wide | 39,039 | 6.055 | 5.742 | 5.698 | 5.645 | 6.188 | 6.160 | 6.115 | 6.075 | 6.259 | 5.756 | 5.767 | 5.775 | 6.119 |
| maturity=11-25d | 11,516 | 5.949 | 5.604 | 5.591 | 5.567 | 6.141 | 6.126 | 6.083 | 6.028 | 6.152 | 5.651 | 5.640 | 5.965 | 6.081 |
| maturity=<=10d | 4,806 | 9.360 | 8.582 | 8.407 | 8.604 | 10.091 | 10.049 | 10.006 | 9.795 | 10.510 | 8.580 | 8.577 | 9.372 | 10.018 |
| maturity=>25d | 28,925 | 5.238 | 5.061 | 5.031 | 4.953 | 5.299 | 5.276 | 5.233 | 5.220 | 5.262 | 5.063 | 5.082 | 5.201 | 5.238 |
| moneyness=atm | 34,877 | 6.206 | 5.988 | 5.933 | 5.898 | 6.445 | 6.423 | 6.391 | 6.351 | 6.428 | 6.002 | 6.011 | 6.304 | 6.392 |
| moneyness=near | 9,628 | 4.910 | 4.371 | 4.379 | 4.316 | 4.805 | 4.780 | 4.696 | 4.637 | 4.950 | 4.380 | 4.389 | 4.444 | 4.712 |
| moneyness=otm_far | 742 | 1.733 | 1.679 | 1.650 | 1.970 | 1.979 | 1.899 | 1.841 | 1.838 | 2.285 | 1.689 | 1.692 | 2.082 | 1.882 |
| regime=calm | 14,811 | 5.165 | 5.027 | 4.949 | 4.979 | 5.577 | 5.567 | 5.524 | 5.468 | 5.406 | 5.098 | 5.115 | 5.550 | 5.543 |
| regime=normal | 15,389 | 6.010 | 5.702 | 5.644 | 5.611 | 6.072 | 6.088 | 6.017 | 5.981 | 6.235 | 5.665 | 5.670 | 5.825 | 6.003 |
| regime=stressed | 15,047 | 6.381 | 5.978 | 5.991 | 5.890 | 6.411 | 6.334 | 6.319 | 6.278 | 6.482 | 5.986 | 5.992 | 6.136 | 6.326 |
| style=american | 10,544 | 4.125 | 4.069 | 4.039 | 4.104 | 4.454 | 4.456 | 4.428 | 4.383 | 4.233 | 4.066 | 4.065 | 5.199 | 4.431 |
| style=european | 34,703 | 6.383 | 6.030 | 5.985 | 5.920 | 6.499 | 6.468 | 6.420 | 6.376 | 6.596 | 6.048 | 6.060 | 6.033 | 6.425 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 2 |
| persistence_dist | 4.320 | 781 |
| frozen_iv | 0.000 | 5,429 |
| garch | 20.860 | 7,005 |
| g_lsc_boot | 0.010 | 7,419 |
| ml_direct_ridge | 14.320 | 7,165 |
| ml_direct_quad | 18.000 | 1,078 |
| ml_direct_gbdt | 65.890 | 1,426 |
| ml_direct_gbdt_c | 66.060 | 1,436 |
| ml_direct_gbdt_noscale | 65.550 | 1,419 |
| ml_resid_ridge | 11.410 | 5,513 |
| ml_resid_gbdt | 95.880 | 6,976 |
| ml_state_ridge | 0.980 | 6,641 |
| ml_ens | 71.540 | 1,539 |
| (shared) training panel | 0.420 | – |
| (shared) American tables | – | 10,245 |

Secondary S2: ablations, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 48,096 | 0.013 | 0.775 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 48,096 | -0.042 | 2.7e-11 |  |
| ml_direct_quad | ml_direct_ridge | 48,096 | -0.015 | 0.063 |  |
| ml_direct_gbdt | ml_direct_ridge | 48,096 | -0.051 | 0.001 |  |
| ml_ens | ml_direct_ridge | 48,096 | -0.048 | 4.9e-05 |  |
| ml_ens | ml_direct_gbdt | 48,096 | 0.002 | 0.744 |  |
| ml_resid_gbdt | ml_resid_ridge | 45,658 | 0.008 | 0.406 |  |

Secondary S3: against the strongest G method, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 47,984 | 0.439 | 2.2e-16 |  |
| ml_direct_quad | g_lsc_boot | 47,984 | 0.423 | 2.2e-15 |  |
| ml_direct_gbdt | g_lsc_boot | 47,984 | 0.387 | 1.3e-14 |  |
| ml_resid_ridge | g_lsc_boot | 45,592 | 0.044 | 0.024 |  |
| ml_resid_gbdt | g_lsc_boot | 45,592 | 0.053 | 0.013 |  |
| ml_state_ridge | g_lsc_boot | 45,592 | 0.652 | 1.4e-14 |  |
| ml_ens | g_lsc_boot | 47,984 | 0.390 | 2.8e-14 |  |

Secondary S4: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 48,096 | -0.099 | 0.00023 |  |
| ml_direct_quad | persistence | 48,096 | -0.118 | 7.5e-05 |  |
| ml_direct_gbdt | persistence | 48,096 | -0.105 | 0.00041 |  |
| ml_resid_ridge | persistence | 45,658 | -0.228 | 1.5e-11 |  |
| ml_resid_gbdt | persistence | 45,658 | -0.222 | 1.4e-09 |  |
| ml_state_ridge | persistence | 45,592 | 0.531 | 1.4e-06 |  |
| ml_ens | persistence | 48,096 | -0.128 | 8.3e-06 |  |

## Horizon 5

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 42,655 | 740 | 210.863 | 0.178 | 0.292 | 1.000 | no |  |
| sv | ml_direct_ridge | frozen_iv | 40,561 | 740 | 187.865 | 1.143 | 3.3e-06 | 0.00011 | yes |  |
| sv | ml_direct_ridge | garch | 42,091 | 740 | 207.642 | 1.357 | 5.6e-10 | 2.2e-08 | yes |  |
| sv | ml_direct_quad | persistence_dist | 42,655 | 740 | 205.565 | 0.141 | 0.406 | 1.000 | no |  |
| sv | ml_direct_quad | frozen_iv | 40,561 | 740 | 188.850 | 1.106 | 5.4e-06 | 0.00018 | yes |  |
| sv | ml_direct_quad | garch | 42,091 | 740 | 204.377 | 1.320 | 1.6e-09 | 6.2e-08 | yes |  |
| sv | ml_direct_gbdt | persistence_dist | 42,655 | 740 | 222.543 | 0.263 | 0.156 | 1.000 | no |  |
| sv | ml_direct_gbdt | frozen_iv | 40,561 | 740 | 197.961 | 1.231 | 7.5e-07 | 2.7e-05 | yes |  |
| sv | ml_direct_gbdt | garch | 42,091 | 740 | 213.056 | 1.442 | 1.8e-10 | 7.2e-09 | yes |  |
| sv | ml_resid_ridge | persistence_dist | 40,561 | 740 | 179.696 | -0.737 | 0.0006 | 0.018 | yes |  |
| sv | ml_resid_ridge | frozen_iv | 40,561 | 740 | 208.940 | 0.212 | 0.083 | 0.918 | no |  |
| sv | ml_resid_ridge | garch | 40,137 | 740 | 235.669 | 0.439 | 0.006 | 0.099 | no |  |
| sv | ml_resid_gbdt | persistence_dist | 40,561 | 740 | 186.304 | -0.776 | 0.00028 | 0.009 | yes |  |
| sv | ml_resid_gbdt | frozen_iv | 40,561 | 740 | 306.725 | 0.172 | 0.063 | 0.762 | no |  |
| sv | ml_resid_gbdt | garch | 40,137 | 740 | 254.070 | 0.409 | 0.007 | 0.099 | no |  |
| sv | ml_state_ridge | persistence_dist | 40,491 | 740 | 162.344 | -0.194 | 0.491 | 1.000 | no |  |
| sv | ml_state_ridge | frozen_iv | 40,491 | 740 | 157.936 | 0.761 | 0.003 | 0.056 | no |  |
| sv | ml_state_ridge | garch | 40,137 | 740 | 167.250 | 1.024 | 0.00057 | 0.018 | yes |  |
| sv | ml_ens | persistence_dist | 42,655 | 740 | 261.724 | 0.052 | 0.738 | 1.000 | no |  |
| sv | ml_ens | frozen_iv | 40,561 | 740 | 212.748 | 1.021 | 1.2e-05 | 0.00039 | yes |  |
| sv | ml_ens | garch | 42,091 | 740 | 248.912 | 1.231 | 4.2e-10 | 1.7e-08 | yes |  |
| sticky_strike | ml_direct_ridge | persistence_dist | 43,633 | 740 | 108.150 | 8.837 | 0.005 | 0.088 | no |  |
| sticky_strike | ml_direct_ridge | frozen_iv | 41,829 | 740 | 108.271 | 10.049 | 0.002 | 0.043 | yes |  |
| sticky_strike | ml_direct_ridge | garch | 43,170 | 740 | 112.127 | 10.773 | 0.002 | 0.046 | yes |  |
| sticky_strike | ml_direct_quad | persistence_dist | 43,633 | 740 | 110.826 | 8.096 | 0.004 | 0.065 | no |  |
| sticky_strike | ml_direct_quad | frozen_iv | 41,829 | 740 | 110.863 | 9.281 | 0.001 | 0.028 | yes |  |
| sticky_strike | ml_direct_quad | garch | 43,170 | 740 | 114.400 | 9.934 | 0.001 | 0.030 | yes |  |
| sticky_strike | ml_direct_gbdt | persistence_dist | 43,633 | 740 | 105.458 | 7.967 | 0.003 | 0.060 | no |  |
| sticky_strike | ml_direct_gbdt | frozen_iv | 41,829 | 740 | 105.938 | 9.189 | 0.00087 | 0.025 | yes |  |
| sticky_strike | ml_direct_gbdt | garch | 43,170 | 740 | 113.121 | 9.870 | 0.001 | 0.032 | yes |  |
| sticky_strike | ml_resid_ridge | persistence_dist | 41,829 | 740 | 123.129 | 0.454 | 0.437 | 1.000 | no |  |
| sticky_strike | ml_resid_ridge | frozen_iv | 41,829 | 740 | 120.768 | 1.563 | 0.006 | 0.099 | no |  |
| sticky_strike | ml_resid_ridge | garch | 41,465 | 740 | 124.931 | 1.918 | 0.00087 | 0.025 | yes |  |
| sticky_strike | ml_resid_gbdt | persistence_dist | 41,829 | 740 | 105.178 | 10.060 | 0.151 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | frozen_iv | 41,829 | 740 | 105.299 | 11.169 | 0.110 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | garch | 41,465 | 740 | 105.120 | 11.488 | 0.101 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | persistence_dist | 41,767 | 740 | 154.891 | 0.133 | 0.646 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | frozen_iv | 41,767 | 740 | 167.597 | 1.248 | 4.8e-09 | 1.8e-07 | yes |  |
| sticky_strike | ml_state_ridge | garch | 41,465 | 740 | 167.780 | 1.556 | 1.9e-11 | 7.9e-10 | yes |  |
| sticky_strike | ml_ens | persistence_dist | 43,633 | 740 | 103.909 | 7.567 | 0.007 | 0.099 | no |  |
| sticky_strike | ml_ens | frozen_iv | 41,829 | 740 | 104.197 | 8.775 | 0.002 | 0.049 | yes |  |
| sticky_strike | ml_ens | garch | 43,170 | 740 | 110.185 | 9.478 | 0.003 | 0.056 | no |  |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 32,565 | 204.715 | 0.208 | 0.374 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 31,763 | 179.740 | 1.946 | 9.3e-08 | 3.3e-06 | yes |
| sv | ml_direct_ridge | garch | 32,565 | 197.311 | 1.988 | 3.8e-10 | 1.6e-08 | yes |
| sv | ml_direct_quad | persistence_dist | 32,565 | 195.036 | 0.152 | 0.528 | 1.000 | no |
| sv | ml_direct_quad | frozen_iv | 31,763 | 178.978 | 1.888 | 1.9e-07 | 6.5e-06 | yes |
| sv | ml_direct_quad | garch | 32,565 | 192.480 | 1.932 | 1.5e-09 | 5.9e-08 | yes |
| sv | ml_direct_gbdt | persistence_dist | 32,565 | 211.541 | 0.278 | 0.282 | 1.000 | no |
| sv | ml_direct_gbdt | frozen_iv | 31,763 | 187.218 | 2.013 | 3.8e-08 | 1.4e-06 | yes |
| sv | ml_direct_gbdt | garch | 32,565 | 202.403 | 2.057 | 3e-10 | 1.3e-08 | yes |
| sv | ml_resid_ridge | persistence_dist | 31,763 | 177.287 | -1.350 | 5.7e-05 | 0.002 | yes |
| sv | ml_resid_ridge | frozen_iv | 31,763 | 177.435 | 0.370 | 0.073 | 0.800 | no |
| sv | ml_resid_ridge | garch | 31,763 | 211.638 | 0.456 | 0.046 | 0.601 | no |
| sv | ml_resid_gbdt | persistence_dist | 31,763 | 183.928 | -1.401 | 2.3e-05 | 0.00074 | yes |
| sv | ml_resid_gbdt | frozen_iv | 31,763 | 260.023 | 0.319 | 0.035 | 0.489 | no |
| sv | ml_resid_gbdt | garch | 31,763 | 239.712 | 0.405 | 0.049 | 0.601 | no |
| sv | ml_state_ridge | persistence_dist | 31,763 | 163.244 | -0.516 | 0.225 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 31,763 | 154.867 | 1.204 | 0.002 | 0.042 | yes |
| sv | ml_state_ridge | garch | 31,763 | 166.369 | 1.291 | 0.002 | 0.044 | yes |
| sv | ml_ens | persistence_dist | 32,565 | 259.188 | -0.004 | 0.984 | 1.000 | no |
| sv | ml_ens | frozen_iv | 31,763 | 201.324 | 1.732 | 3.3e-07 | 1.1e-05 | yes |
| sv | ml_ens | garch | 32,565 | 232.340 | 1.776 | 4e-10 | 1.6e-08 | yes |
| sticky_strike | ml_direct_ridge | persistence_dist | 32,957 | 112.632 | 11.782 | 0.007 | 0.109 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 32,115 | 112.829 | 13.867 | 0.002 | 0.042 | yes |
| sticky_strike | ml_direct_ridge | garch | 32,957 | 113.139 | 14.084 | 0.001 | 0.038 | yes |
| sticky_strike | ml_direct_quad | persistence_dist | 32,957 | 115.642 | 10.492 | 0.006 | 0.103 | no |
| sticky_strike | ml_direct_quad | frozen_iv | 32,115 | 115.816 | 12.559 | 0.001 | 0.032 | yes |
| sticky_strike | ml_direct_quad | garch | 32,957 | 116.167 | 12.794 | 0.00092 | 0.027 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 32,957 | 112.810 | 10.435 | 0.005 | 0.103 | no |
| sticky_strike | ml_direct_gbdt | frozen_iv | 32,115 | 113.217 | 12.520 | 0.001 | 0.032 | yes |
| sticky_strike | ml_direct_gbdt | garch | 32,957 | 113.702 | 12.736 | 0.0009 | 0.027 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 32,115 | 123.977 | 0.679 | 0.479 | 1.000 | no |
| sticky_strike | ml_resid_ridge | frozen_iv | 32,115 | 121.302 | 2.649 | 0.005 | 0.103 | no |
| sticky_strike | ml_resid_ridge | garch | 32,115 | 122.937 | 3.009 | 0.001 | 0.038 | yes |
| sticky_strike | ml_resid_gbdt | persistence_dist | 32,115 | 105.618 | 19.305 | 0.155 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | frozen_iv | 32,115 | 105.693 | 21.275 | 0.117 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | garch | 32,115 | 105.662 | 21.634 | 0.111 | 1.000 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 32,115 | 163.808 | -0.489 | 0.235 | 1.000 | no |
| sticky_strike | ml_state_ridge | frozen_iv | 32,115 | 170.751 | 1.481 | 9.1e-07 | 3e-05 | yes |
| sticky_strike | ml_state_ridge | garch | 32,115 | 173.339 | 1.841 | 4.4e-09 | 1.7e-07 | yes |
| sticky_strike | ml_ens | persistence_dist | 32,957 | 109.365 | 9.947 | 0.011 | 0.160 | no |
| sticky_strike | ml_ens | frozen_iv | 32,115 | 109.660 | 12.020 | 0.003 | 0.051 | no |
| sticky_strike | ml_ens | garch | 32,957 | 110.075 | 12.249 | 0.002 | 0.044 | yes |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 10,090 | 227.567 | 0.148 | 0.247 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 8,798 | 219.533 | 0.341 | 0.025 | 0.370 | no |
| sv | ml_direct_ridge | garch | 9,526 | 221.927 | 0.695 | 1.6e-06 | 5.9e-05 | yes |
| sv | ml_direct_quad | persistence_dist | 10,090 | 232.381 | 0.130 | 0.290 | 1.000 | no |
| sv | ml_direct_quad | frozen_iv | 8,798 | 224.450 | 0.323 | 0.030 | 0.413 | no |
| sv | ml_direct_quad | garch | 9,526 | 227.212 | 0.682 | 1.2e-06 | 4.5e-05 | yes |
| sv | ml_direct_gbdt | persistence_dist | 10,090 | 235.460 | 0.249 | 0.078 | 0.879 | no |
| sv | ml_direct_gbdt | frozen_iv | 8,798 | 229.031 | 0.450 | 0.005 | 0.098 | no |
| sv | ml_direct_gbdt | garch | 9,526 | 227.826 | 0.808 | 9.7e-08 | 3.9e-06 | yes |
| sv | ml_resid_ridge | persistence_dist | 8,798 | 201.678 | -0.123 | 0.264 | 1.000 | no |
| sv | ml_resid_ridge | frozen_iv | 8,798 | 464.127 | 0.053 | 0.249 | 1.000 | no |
| sv | ml_resid_ridge | garch | 8,374 | 273.763 | 0.382 | 0.00038 | 0.013 | yes |
| sv | ml_resid_gbdt | persistence_dist | 8,798 | 205.267 | -0.152 | 0.166 | 1.000 | no |
| sv | ml_resid_gbdt | frozen_iv | 8,798 | 554.960 | 0.025 | 0.538 | 1.000 | no |
| sv | ml_resid_gbdt | garch | 8,374 | 284.760 | 0.348 | 0.00081 | 0.027 | yes |
| sv | ml_state_ridge | persistence_dist | 8,728 | 172.390 | 0.120 | 0.494 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 8,728 | 172.629 | 0.293 | 0.073 | 0.879 | no |
| sv | ml_state_ridge | garch | 8,374 | 180.066 | 0.654 | 0.00065 | 0.022 | yes |
| sv | ml_ens | persistence_dist | 10,090 | 251.958 | 0.109 | 0.394 | 1.000 | no |
| sv | ml_ens | frozen_iv | 8,798 | 240.955 | 0.310 | 0.042 | 0.551 | no |
| sv | ml_ens | garch | 9,526 | 258.624 | 0.666 | 1.1e-06 | 4.4e-05 | yes |
| sticky_strike | ml_direct_ridge | persistence_dist | 10,676 | 111.040 | 5.891 | 0.003 | 0.076 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 9,714 | 111.402 | 6.230 | 0.002 | 0.059 | no |
| sticky_strike | ml_direct_ridge | garch | 10,213 | 108.174 | 5.852 | 0.003 | 0.076 | no |
| sticky_strike | ml_direct_quad | persistence_dist | 10,676 | 113.588 | 5.699 | 0.002 | 0.047 | yes |
| sticky_strike | ml_direct_quad | frozen_iv | 9,714 | 113.699 | 6.003 | 0.001 | 0.035 | yes |
| sticky_strike | ml_direct_quad | garch | 10,213 | 111.096 | 5.734 | 0.002 | 0.043 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 10,676 | 107.204 | 5.500 | 0.001 | 0.038 | yes |
| sticky_strike | ml_direct_gbdt | frozen_iv | 9,714 | 107.996 | 5.858 | 0.00082 | 0.027 | yes |
| sticky_strike | ml_direct_gbdt | garch | 10,213 | 105.425 | 5.432 | 0.001 | 0.031 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 9,714 | 138.204 | 0.229 | 0.323 | 1.000 | no |
| sticky_strike | ml_resid_ridge | frozen_iv | 9,714 | 139.254 | 0.477 | 0.019 | 0.317 | no |
| sticky_strike | ml_resid_ridge | garch | 9,350 | 132.632 | 0.714 | 0.001 | 0.038 | yes |
| sticky_strike | ml_resid_gbdt | persistence_dist | 9,714 | 117.746 | 0.815 | 0.084 | 0.879 | no |
| sticky_strike | ml_resid_gbdt | frozen_iv | 9,714 | 116.146 | 1.063 | 0.019 | 0.317 | no |
| sticky_strike | ml_resid_gbdt | garch | 9,350 | 109.686 | 1.325 | 0.006 | 0.116 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 9,652 | 165.278 | 0.749 | 0.00034 | 0.012 | yes |
| sticky_strike | ml_state_ridge | frozen_iv | 9,652 | 196.629 | 1.003 | 1.1e-09 | 4.7e-08 | yes |
| sticky_strike | ml_state_ridge | garch | 9,350 | 174.423 | 1.206 | 1.5e-10 | 6.1e-09 | yes |
| sticky_strike | ml_ens | persistence_dist | 10,676 | 106.967 | 5.186 | 0.004 | 0.076 | no |
| sticky_strike | ml_ens | frozen_iv | 9,714 | 107.582 | 5.531 | 0.002 | 0.059 | no |
| sticky_strike | ml_ens | garch | 10,213 | 104.923 | 5.121 | 0.003 | 0.071 | no |

### DGP `sv`, h = 5: 42,655 eligible targets, 40,137 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 42,655 | 42,655 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 42,655 | 42,655 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 42,655 | 40,561 | 0 | 2,094 | 0 | 0 | 0 | 0 | 0.951 |
| garch | 42,655 | 42,091 | 424 | 140 | 0 | 0 | 0 | 0 | 0.987 |
| g_lsc_boot | 42,655 | 42,566 | 0 | 89 | 0 | 0 | 0 | 0 | 0.998 |
| ml_direct_ridge | 42,655 | 42,655 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 42,655 | 42,655 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 42,655 | 42,655 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 42,655 | 42,655 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 42,655 | 42,655 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 42,655 | 40,561 | 0 | 2,094 | 0 | 0 | 0 | 0 | 0.951 |
| ml_resid_gbdt | 42,655 | 40,561 | 0 | 2,094 | 0 | 0 | 0 | 0 | 0.951 |
| ml_state_ridge | 42,655 | 40,491 | 0 | 2,164 | 0 | 0 | 0 | 0 | 0.949 |
| ml_ens | 42,655 | 42,655 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 42,655 | – | 21.983 | 61.692 | 0.080 | – | – | – | – |
| persistence_dist | 42,655 | 15.365 | 21.171 | 71.447 | 0.074 | 0.487 | 0.778 | 0.928 | 60.254 |
| frozen_iv | 40,561 | 14.502 | 18.948 | 62.326 | 0.078 | 0.420 | 0.749 | 0.924 | 62.502 |
| garch | 42,091 | 13.976 | 18.559 | 64.653 | 0.077 | 0.433 | 0.714 | 0.875 | 58.080 |
| g_lsc_boot | 42,566 | 14.362 | 19.043 | 63.427 | 0.083 | 0.509 | 0.797 | 0.939 | 69.394 |
| ml_direct_ridge | 42,655 | 15.626 | 20.811 | 68.306 | 0.069 | 0.448 | 0.691 | 0.847 | 64.106 |
| ml_direct_quad | 42,655 | 15.570 | 20.670 | 68.051 | 0.069 | 0.446 | 0.686 | 0.844 | 63.952 |
| ml_direct_gbdt | 42,655 | 15.707 | 20.948 | 68.769 | 0.069 | 0.456 | 0.689 | 0.853 | 65.118 |
| ml_direct_gbdt_c | 42,655 | 15.544 | 20.940 | 72.715 | 0.069 | 0.456 | 0.689 | 0.853 | 61.624 |
| ml_direct_gbdt_noscale | 42,655 | 16.180 | 21.338 | 64.553 | 0.067 | 0.477 | 0.767 | 0.927 | 57.042 |
| ml_resid_ridge | 40,561 | 14.782 | 19.250 | 65.719 | 0.079 | 0.470 | 0.778 | 0.923 | 69.766 |
| ml_resid_gbdt | 40,561 | 14.731 | 19.227 | 64.894 | 0.076 | 0.471 | 0.779 | 0.924 | 69.535 |
| ml_state_ridge | 40,491 | 15.553 | 20.391 | 67.979 | 0.069 | 0.484 | 0.749 | 0.877 | 77.208 |
| ml_ens | 42,655 | 15.433 | 20.621 | 66.585 | 0.070 | 0.450 | 0.697 | 0.864 | 63.486 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 40,137 | 14.564 | 19.033 | 62.625 |
| g_lsc_boot | 40,137 | 14.848 | 19.704 | 65.176 |
| garch | 40,137 | 14.420 | 19.139 | 66.159 |
| ml_direct_gbdt | 40,137 | 16.333 | 21.783 | 70.806 |
| ml_direct_gbdt_c | 40,137 | 16.160 | 21.775 | 74.878 |
| ml_direct_gbdt_noscale | 40,137 | 16.801 | 22.195 | 66.447 |
| ml_direct_quad | 40,137 | 16.188 | 21.485 | 70.068 |
| ml_direct_ridge | 40,137 | 16.248 | 21.637 | 70.331 |
| ml_ens | 40,137 | 16.048 | 21.440 | 68.557 |
| ml_resid_gbdt | 40,137 | 14.795 | 19.315 | 65.207 |
| ml_resid_ridge | 40,137 | 14.847 | 19.340 | 66.037 |
| ml_state_ridge | 40,137 | 15.613 | 20.466 | 68.255 |
| persistence | 40,137 | – | 22.886 | 63.512 |
| persistence_dist | 40,137 | 15.955 | 22.023 | 73.567 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 42,515 | 0.010 | 13.915 | 18.484 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 4,542 | 4,367 | 3,957 | 3,226 | 3,132 | 3,300 | 3,809 | 4,055 | 4,725 | 5,448 |
| g_lsc_boot | 3,963 | 4,059 | 4,461 | 4,162 | 4,382 | 4,545 | 4,346 | 3,941 | 4,209 | 4,498 |
| garch | 5,422 | 3,815 | 3,723 | 3,445 | 3,720 | 3,584 | 3,942 | 3,636 | 4,355 | 6,449 |
| ml_direct_gbdt | 6,709 | 3,560 | 3,416 | 3,368 | 4,514 | 4,630 | 3,856 | 3,034 | 3,181 | 6,387 |
| ml_direct_gbdt_c | 6,709 | 3,560 | 3,416 | 3,368 | 4,514 | 4,630 | 3,856 | 3,034 | 3,181 | 6,387 |
| ml_direct_gbdt_noscale | 4,752 | 4,429 | 4,188 | 3,813 | 4,463 | 4,104 | 4,168 | 3,669 | 4,056 | 5,013 |
| ml_direct_quad | 6,767 | 3,629 | 3,483 | 3,295 | 4,173 | 4,256 | 4,073 | 3,260 | 3,280 | 6,439 |
| ml_direct_ridge | 6,731 | 3,591 | 3,596 | 3,394 | 4,183 | 4,286 | 3,995 | 3,177 | 3,406 | 6,296 |
| ml_ens | 6,503 | 3,652 | 3,527 | 3,477 | 4,181 | 4,189 | 4,029 | 3,339 | 3,526 | 6,232 |
| ml_resid_gbdt | 4,045 | 4,064 | 4,373 | 3,546 | 3,764 | 3,919 | 3,876 | 3,840 | 4,363 | 4,771 |
| ml_resid_ridge | 4,111 | 4,209 | 4,283 | 3,435 | 3,782 | 3,933 | 3,895 | 3,899 | 4,298 | 4,716 |
| ml_state_ridge | 4,903 | 3,427 | 3,981 | 3,653 | 3,857 | 4,260 | 3,940 | 3,946 | 3,364 | 5,160 |
| persistence_dist | 4,390 | 4,377 | 4,472 | 4,126 | 4,151 | 4,389 | 4,072 | 3,782 | 4,002 | 4,894 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 4,477 | 8.951 | 9.080 | 8.749 | 9.295 | 9.360 | 9.341 | 9.445 | 9.399 | 9.437 | 9.161 | 9.098 | 9.352 | 9.334 |
| american_exdiv_in_horizon=False | 7,642 | 9.517 | 9.359 | 9.025 | 9.443 | 9.731 | 9.702 | 9.829 | 9.749 | 9.772 | 9.411 | 9.376 | 9.774 | 9.675 |
| american_exdiv_in_horizon=True | 732 | 12.871 | 12.520 | 12.168 | 12.549 | 13.865 | 13.729 | 14.194 | 14.044 | 13.174 | 12.454 | 12.473 | 12.764 | 14.016 |
| american_put | 3,897 | 10.797 | 10.272 | 9.932 | 10.196 | 10.934 | 10.872 | 11.089 | 10.959 | 10.796 | 10.269 | 10.277 | 10.821 | 10.881 |
| half_spread=tight | 4,981 | 10.220 | 9.910 | 9.627 | 9.945 | 10.494 | 10.438 | 10.653 | 10.511 | 10.512 | 9.959 | 9.921 | 10.417 | 10.476 |
| half_spread=wide | 35,156 | 16.767 | 15.224 | 15.099 | 15.542 | 17.063 | 17.003 | 17.138 | 16.960 | 17.692 | 15.540 | 15.486 | 16.350 | 16.838 |
| maturity=11-25d | 10,039 | 17.538 | 15.908 | 15.493 | 16.248 | 18.391 | 18.377 | 18.372 | 18.003 | 18.994 | 16.221 | 16.132 | 17.068 | 17.996 |
| maturity=<=10d | 2,261 | 34.154 | 29.034 | 28.717 | 30.350 | 37.248 | 37.400 | 37.875 | 37.137 | 40.526 | 29.605 | 29.553 | 31.138 | 37.345 |
| maturity=>25d | 27,837 | 13.906 | 12.904 | 12.872 | 13.083 | 13.769 | 13.676 | 13.848 | 13.792 | 14.083 | 13.153 | 13.114 | 13.828 | 13.616 |
| moneyness=atm | 32,015 | 17.662 | 16.291 | 16.111 | 16.566 | 18.101 | 18.033 | 18.186 | 18.017 | 18.685 | 16.625 | 16.563 | 17.306 | 17.893 |
| moneyness=near | 7,830 | 9.415 | 7.893 | 7.903 | 8.132 | 9.123 | 9.092 | 9.208 | 9.014 | 9.533 | 7.979 | 7.964 | 9.035 | 8.957 |
| moneyness=otm_far | 292 | 4.199 | 4.171 | 3.722 | 6.516 | 4.109 | 4.129 | 4.174 | 4.174 | 5.103 | 4.151 | 4.151 | 6.431 | 3.978 |
| regime=calm | 13,058 | 10.207 | 9.309 | 8.832 | 9.466 | 9.278 | 9.269 | 9.287 | 9.178 | 9.856 | 9.500 | 9.608 | 8.840 | 9.294 |
| regime=normal | 13,495 | 15.094 | 13.950 | 14.099 | 14.148 | 15.598 | 15.658 | 15.898 | 15.772 | 16.501 | 14.264 | 14.322 | 14.748 | 15.716 |
| regime=stressed | 13,584 | 22.336 | 20.225 | 20.110 | 20.716 | 23.592 | 23.365 | 23.538 | 23.257 | 23.775 | 20.567 | 20.250 | 22.985 | 22.872 |
| style=american | 8,374 | 9.810 | 9.635 | 9.300 | 9.715 | 10.093 | 10.054 | 10.210 | 10.125 | 10.070 | 9.677 | 9.647 | 10.035 | 10.054 |
| style=european | 31,763 | 17.575 | 15.864 | 15.770 | 16.201 | 17.870 | 17.805 | 17.947 | 17.751 | 18.576 | 16.211 | 16.152 | 17.084 | 17.629 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 3.160 | 684 |
| frozen_iv | 0.000 | 3,744 |
| garch | 27.040 | 5,025 |
| g_lsc_boot | 0.010 | 4,786 |
| ml_direct_ridge | 11.550 | 4,970 |
| ml_direct_quad | 14.740 | 755 |
| ml_direct_gbdt | 98.660 | 1,775 |
| ml_direct_gbdt_c | 97.800 | 1,754 |
| ml_direct_gbdt_noscale | 98.390 | 1,744 |
| ml_resid_ridge | 9.060 | 3,826 |
| ml_resid_gbdt | 155.420 | 5,739 |
| ml_state_ridge | 0.790 | 4,422 |
| ml_ens | 78.610 | 1,834 |
| (shared) training panel | 0.140 | – |
| (shared) American tables | – | 32,019 |

Secondary S2: ablations, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 42,655 | 0.323 | 0.007 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 42,655 | -0.124 | 1.1e-12 |  |
| ml_direct_quad | ml_direct_ridge | 42,655 | -0.037 | 0.369 |  |
| ml_direct_gbdt | ml_direct_ridge | 42,655 | 0.085 | 0.378 |  |
| ml_ens | ml_direct_ridge | 42,655 | -0.126 | 0.130 |  |
| ml_ens | ml_direct_gbdt | 42,655 | -0.211 | 0.003 |  |
| ml_resid_gbdt | ml_resid_ridge | 40,561 | -0.040 | 0.725 |  |

Secondary S3: against the strongest G method, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 42,566 | 0.889 | 0.00019 |  |
| ml_direct_quad | g_lsc_boot | 42,566 | 0.853 | 0.00031 |  |
| ml_direct_gbdt | g_lsc_boot | 42,566 | 0.976 | 4.4e-05 |  |
| ml_resid_ridge | g_lsc_boot | 40,491 | 0.011 | 0.931 |  |
| ml_resid_gbdt | g_lsc_boot | 40,491 | -0.029 | 0.750 |  |
| ml_state_ridge | g_lsc_boot | 40,491 | 0.559 | 0.021 |  |
| ml_ens | g_lsc_boot | 42,566 | 0.763 | 0.00064 |  |

Secondary S4: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 42,655 | -0.870 | 2.5e-05 |  |
| ml_direct_quad | persistence | 42,655 | -0.971 | 3.6e-06 |  |
| ml_direct_gbdt | persistence | 42,655 | -0.737 | 0.002 |  |
| ml_resid_ridge | persistence | 40,561 | -2.444 | 3.4e-12 |  |
| ml_resid_gbdt | persistence | 40,561 | -2.455 | 1.1e-12 |  |
| ml_state_ridge | persistence | 40,491 | -1.561 | 3.6e-05 |  |
| ml_ens | persistence | 42,655 | -0.974 | 1.2e-06 |  |

### DGP `sticky_strike`, h = 5: 43,633 eligible targets, 41,465 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 43,633 | 43,633 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 43,633 | 43,633 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 43,633 | 41,829 | 0 | 1,804 | 0 | 0 | 0 | 0 | 0.959 |
| garch | 43,633 | 43,170 | 364 | 99 | 0 | 0 | 0 | 0 | 0.989 |
| g_lsc_boot | 43,633 | 43,550 | 0 | 83 | 0 | 0 | 0 | 0 | 0.998 |
| ml_direct_ridge | 43,633 | 43,633 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 43,633 | 43,633 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 43,633 | 43,633 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 43,633 | 43,633 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 43,633 | 43,633 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 43,633 | 41,829 | 0 | 1,804 | 0 | 0 | 0 | 0 | 0.959 |
| ml_resid_gbdt | 43,633 | 41,829 | 0 | 1,804 | 0 | 0 | 0 | 0 | 0.959 |
| ml_state_ridge | 43,633 | 41,767 | 0 | 1,866 | 0 | 0 | 0 | 0 | 0.957 |
| ml_ens | 43,633 | 43,633 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 43,633 | – | 23.937 | 61.514 | 0.063 | – | – | – | – |
| persistence_dist | 43,633 | 16.183 | 22.486 | 60.489 | 0.062 | 0.475 | 0.767 | 0.928 | 59.360 |
| frozen_iv | 41,829 | 15.081 | 20.045 | 60.110 | 0.059 | 0.457 | 0.760 | 0.897 | 68.806 |
| garch | 43,170 | 14.410 | 19.338 | 58.905 | 0.066 | 0.463 | 0.728 | 0.897 | 61.260 |
| g_lsc_boot | 43,550 | 14.832 | 20.190 | 62.140 | 0.064 | 0.496 | 0.797 | 0.935 | 74.899 |
| ml_direct_ridge | 43,633 | 26.597 | 25.787 | 77.195 | 0.050 | 0.511 | 0.716 | 0.848 | 171.320 |
| ml_direct_quad | 43,633 | 25.665 | 25.176 | 79.510 | 0.052 | 0.507 | 0.727 | 0.858 | 164.569 |
| ml_direct_gbdt | 43,633 | 25.356 | 25.036 | 76.908 | 0.056 | 0.520 | 0.727 | 0.864 | 163.978 |
| ml_direct_gbdt_c | 43,633 | 21.372 | 23.674 | 154.503 | 0.056 | 0.520 | 0.727 | 0.864 | 119.948 |
| ml_direct_gbdt_noscale | 43,633 | 17.332 | 23.129 | 62.476 | 0.055 | 0.480 | 0.771 | 0.929 | 60.373 |
| ml_resid_ridge | 41,829 | 17.184 | 22.732 | 107.482 | 0.058 | 0.522 | 0.808 | 0.936 | 96.007 |
| ml_resid_gbdt | 41,829 | 31.881 | 23.801 | 739.995 | 0.056 | 0.526 | 0.802 | 0.929 | 257.535 |
| ml_state_ridge | 41,767 | 16.349 | 21.398 | 66.782 | 0.058 | 0.481 | 0.751 | 0.869 | 81.442 |
| ml_ens | 43,633 | 24.944 | 24.280 | 73.235 | 0.053 | 0.528 | 0.745 | 0.883 | 166.150 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 41,465 | 15.120 | 20.099 | 60.334 |
| g_lsc_boot | 41,465 | 15.236 | 20.754 | 63.530 |
| garch | 41,465 | 14.819 | 19.880 | 60.071 |
| ml_direct_gbdt | 41,465 | 26.144 | 25.837 | 78.795 |
| ml_direct_gbdt_c | 41,465 | 22.028 | 24.430 | 158.293 |
| ml_direct_gbdt_noscale | 41,465 | 17.886 | 23.925 | 64.012 |
| ml_direct_quad | 41,465 | 26.460 | 25.970 | 81.469 |
| ml_direct_ridge | 41,465 | 27.433 | 26.626 | 79.099 |
| ml_ens | 41,465 | 25.714 | 25.047 | 75.039 |
| ml_resid_gbdt | 41,465 | 32.066 | 23.885 | 743.233 |
| ml_resid_ridge | 41,465 | 17.242 | 22.809 | 107.928 |
| ml_state_ridge | 41,465 | 16.381 | 21.440 | 66.989 |
| persistence | 41,465 | – | 24.795 | 63.030 |
| persistence_dist | 41,465 | 16.728 | 23.264 | 61.974 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 43,534 | 0.008 | 14.373 | 19.291 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 4,785 | 4,326 | 3,982 | 3,603 | 3,696 | 3,869 | 4,103 | 4,296 | 4,114 | 5,055 |
| g_lsc_boot | 4,311 | 4,313 | 5,052 | 3,910 | 4,463 | 4,498 | 4,352 | 4,152 | 4,225 | 4,274 |
| garch | 5,720 | 3,539 | 3,618 | 3,911 | 3,840 | 4,218 | 4,333 | 4,238 | 3,924 | 5,829 |
| ml_direct_gbdt | 6,358 | 3,230 | 2,858 | 3,226 | 5,431 | 6,965 | 4,166 | 2,935 | 3,076 | 5,388 |
| ml_direct_gbdt_c | 6,358 | 3,230 | 2,858 | 3,226 | 5,431 | 6,965 | 4,166 | 2,935 | 3,076 | 5,388 |
| ml_direct_gbdt_noscale | 4,941 | 4,538 | 4,483 | 3,839 | 3,994 | 4,646 | 4,416 | 3,848 | 4,094 | 4,834 |
| ml_direct_quad | 6,077 | 3,305 | 2,960 | 3,168 | 5,141 | 6,675 | 4,355 | 2,787 | 3,466 | 5,699 |
| ml_direct_ridge | 6,594 | 3,083 | 2,945 | 3,042 | 5,040 | 6,811 | 4,559 | 2,801 | 3,090 | 5,668 |
| ml_ens | 5,780 | 3,272 | 3,140 | 3,313 | 5,245 | 6,978 | 4,474 | 2,999 | 3,247 | 5,185 |
| ml_resid_gbdt | 3,949 | 4,196 | 4,353 | 4,498 | 4,639 | 4,459 | 4,202 | 3,965 | 3,348 | 4,220 |
| ml_resid_ridge | 3,849 | 4,436 | 4,463 | 4,492 | 4,313 | 4,310 | 4,516 | 4,029 | 3,407 | 4,014 |
| ml_state_ridge | 4,889 | 3,797 | 4,244 | 3,416 | 4,211 | 4,482 | 4,060 | 3,620 | 3,677 | 5,371 |
| persistence_dist | 4,882 | 4,587 | 4,696 | 4,073 | 4,264 | 4,198 | 3,942 | 3,853 | 4,010 | 5,128 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 5,010 | 8.990 | 9.105 | 8.825 | 9.283 | 13.559 | 13.501 | 13.350 | 11.903 | 9.396 | 9.567 | 10.178 | 9.959 | 13.081 |
| american_exdiv_in_horizon=False | 8,593 | 10.265 | 10.029 | 9.836 | 10.091 | 15.854 | 15.748 | 15.317 | 13.378 | 10.453 | 10.481 | 11.024 | 10.959 | 14.992 |
| american_exdiv_in_horizon=True | 757 | 9.536 | 9.008 | 8.872 | 9.196 | 17.299 | 17.381 | 18.352 | 14.422 | 9.847 | 10.065 | 11.598 | 10.093 | 17.694 |
| american_put | 4,340 | 11.610 | 10.918 | 10.834 | 10.867 | 18.755 | 18.625 | 18.116 | 15.262 | 11.567 | 11.465 | 12.100 | 11.962 | 17.669 |
| half_spread=tight | 5,309 | 10.837 | 10.317 | 10.124 | 10.358 | 17.461 | 17.314 | 17.060 | 14.241 | 10.995 | 11.089 | 12.056 | 11.442 | 16.646 |
| half_spread=wide | 36,156 | 17.593 | 15.826 | 15.509 | 15.952 | 28.897 | 27.803 | 27.478 | 23.171 | 18.897 | 18.145 | 35.005 | 17.106 | 27.045 |
| maturity=11-25d | 10,769 | 19.500 | 17.062 | 16.690 | 17.226 | 34.457 | 33.330 | 32.691 | 26.619 | 21.224 | 18.967 | 30.572 | 18.511 | 32.043 |
| maturity=<=10d | 2,485 | 28.434 | 26.435 | 25.771 | 27.285 | 47.953 | 46.880 | 46.882 | 40.185 | 37.949 | 27.235 | 40.698 | 29.512 | 46.833 |
| maturity=>25d | 28,211 | 14.639 | 13.383 | 13.140 | 13.415 | 22.944 | 22.039 | 21.819 | 18.676 | 14.844 | 15.703 | 31.877 | 14.411 | 21.438 |
| moneyness=atm | 32,979 | 17.965 | 16.565 | 16.216 | 16.638 | 29.040 | 28.150 | 27.892 | 23.653 | 19.420 | 18.728 | 30.668 | 17.967 | 27.364 |
| moneyness=near | 8,108 | 12.307 | 9.783 | 9.667 | 9.881 | 21.790 | 20.468 | 19.908 | 16.127 | 12.230 | 11.835 | 39.083 | 10.383 | 19.845 |
| moneyness=otm_far | 378 | 3.557 | 3.566 | 3.428 | 7.803 | 8.299 | 7.486 | 7.461 | 6.809 | 5.351 | 3.533 | 3.533 | 6.668 | 7.589 |
| regime=calm | 13,568 | 12.590 | 12.477 | 11.812 | 12.619 | 18.293 | 18.447 | 19.585 | 16.986 | 13.785 | 14.602 | 38.881 | 13.946 | 18.053 |
| regime=normal | 14,067 | 16.990 | 15.089 | 14.960 | 15.231 | 20.956 | 21.469 | 20.559 | 19.157 | 18.314 | 17.190 | 35.906 | 17.065 | 19.802 |
| regime=stressed | 13,830 | 20.521 | 17.746 | 17.626 | 17.808 | 42.988 | 39.397 | 38.261 | 29.895 | 21.472 | 19.885 | 21.476 | 18.074 | 39.243 |
| style=american | 9,350 | 10.206 | 9.946 | 9.758 | 10.018 | 15.971 | 15.880 | 15.563 | 13.462 | 10.404 | 10.448 | 11.070 | 10.889 | 15.211 |
| style=european | 32,115 | 18.627 | 16.627 | 16.293 | 16.755 | 30.770 | 29.540 | 29.225 | 24.522 | 20.064 | 19.220 | 38.179 | 17.980 | 28.772 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 3.030 | 705 |
| frozen_iv | 0.000 | 3,915 |
| garch | 17.310 | 5,155 |
| g_lsc_boot | 0.010 | 4,903 |
| ml_direct_ridge | 11.530 | 5,005 |
| ml_direct_quad | 14.580 | 751 |
| ml_direct_gbdt | 107.330 | 1,566 |
| ml_direct_gbdt_c | 106.010 | 1,555 |
| ml_direct_gbdt_noscale | 106.800 | 1,512 |
| ml_resid_ridge | 9.050 | 3,989 |
| ml_resid_gbdt | 78.540 | 4,988 |
| ml_state_ridge | 0.800 | 4,607 |
| ml_ens | 83.040 | 1,640 |
| (shared) training panel | 0.140 | – |
| (shared) American tables | – | 33,723 |

Secondary S2: ablations, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 43,633 | -7.099 | 0.008 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 43,633 | -3.410 | 0.007 |  |
| ml_direct_quad | ml_direct_ridge | 43,633 | -0.741 | 0.155 |  |
| ml_direct_gbdt | ml_direct_ridge | 43,633 | -0.869 | 0.383 |  |
| ml_ens | ml_direct_ridge | 43,633 | -1.270 | 0.028 |  |
| ml_ens | ml_direct_gbdt | 43,633 | -0.401 | 0.424 |  |
| ml_resid_gbdt | ml_resid_ridge | 41,829 | 9.606 | 0.140 |  |

Secondary S3: against the strongest G method, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 43,550 | 9.814 | 0.002 |  |
| ml_direct_quad | g_lsc_boot | 43,550 | 9.059 | 0.001 |  |
| ml_direct_gbdt | g_lsc_boot | 43,550 | 8.926 | 0.001 |  |
| ml_resid_ridge | g_lsc_boot | 41,767 | 1.468 | 0.010 |  |
| ml_resid_gbdt | g_lsc_boot | 41,767 | 11.065 | 0.114 |  |
| ml_state_ridge | g_lsc_boot | 41,767 | 1.142 | 1.3e-07 |  |
| ml_ens | g_lsc_boot | 43,550 | 8.530 | 0.003 |  |

Secondary S4: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 43,633 | 1.749 | 0.175 |  |
| ml_direct_quad | persistence | 43,633 | 1.275 | 0.197 |  |
| ml_direct_gbdt | persistence | 43,633 | 1.191 | 0.229 |  |
| ml_resid_ridge | persistence | 41,829 | -1.338 | 0.110 |  |
| ml_resid_gbdt | persistence | 41,829 | -0.638 | 0.609 |  |
| ml_state_ridge | persistence | 41,767 | -2.041 | 1.3e-07 |  |
| ml_ens | persistence | 43,633 | 0.592 | 0.555 |  |

## Horizon 20 (provisional)

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 6,417 | 169 | 41.345 | 10.202 | 0.078 | 1.000 | no |  |
| sv | ml_direct_ridge | frozen_iv | 6,294 | 169 | 39.404 | 15.605 | 0.017 | 0.531 | no |  |
| sv | ml_direct_ridge | garch | 6,320 | 169 | 39.830 | 17.421 | 0.006 | 0.221 | no |  |
| sv | ml_direct_quad | persistence_dist | 6,417 | 169 | 41.526 | 10.326 | 0.066 | 1.000 | no |  |
| sv | ml_direct_quad | frozen_iv | 6,294 | 169 | 40.371 | 15.738 | 0.012 | 0.407 | no |  |
| sv | ml_direct_quad | garch | 6,320 | 169 | 40.298 | 17.488 | 0.004 | 0.157 | no |  |
| sv | ml_direct_gbdt | persistence_dist | 6,417 | 169 | 42.768 | 13.832 | 0.013 | 0.417 | no |  |
| sv | ml_direct_gbdt | frozen_iv | 6,294 | 169 | 42.958 | 19.279 | 0.001 | 0.051 | no |  |
| sv | ml_direct_gbdt | garch | 6,320 | 169 | 42.659 | 21.209 | 0.00034 | 0.014 | yes |  |
| sv | ml_resid_ridge | persistence_dist | 6,294 | 169 | 61.598 | 3.827 | 0.644 | 1.000 | no |  |
| sv | ml_resid_ridge | frozen_iv | 6,294 | 169 | 62.785 | 9.162 | 0.244 | 1.000 | no |  |
| sv | ml_resid_ridge | garch | 6,208 | 169 | 64.375 | 10.992 | 0.163 | 1.000 | no |  |
| sv | ml_resid_gbdt | persistence_dist | 6,294 | 169 | 56.874 | 3.590 | 0.627 | 1.000 | no |  |
| sv | ml_resid_gbdt | frozen_iv | 6,294 | 169 | 57.141 | 8.926 | 0.204 | 1.000 | no |  |
| sv | ml_resid_gbdt | garch | 6,208 | 169 | 59.302 | 10.774 | 0.123 | 1.000 | no |  |
| sv | ml_state_ridge | persistence_dist | 6,280 | 169 | 39.803 | 1.918 | 0.622 | 1.000 | no |  |
| sv | ml_state_ridge | frozen_iv | 6,280 | 169 | 44.076 | 7.232 | 0.023 | 0.679 | no |  |
| sv | ml_state_ridge | garch | 6,208 | 169 | 43.720 | 8.693 | 0.015 | 0.472 | no |  |
| sv | ml_ens | persistence_dist | 6,417 | 169 | 41.753 | 8.596 | 0.068 | 1.000 | no |  |
| sv | ml_ens | frozen_iv | 6,294 | 169 | 41.662 | 14.057 | 0.006 | 0.217 | no |  |
| sv | ml_ens | garch | 6,320 | 169 | 41.203 | 15.751 | 0.002 | 0.069 | no |  |
| sticky_strike | ml_direct_ridge | persistence_dist | 6,605 | 169 | 85.546 | 59.548 | 0.115 | 1.000 | no |  |
| sticky_strike | ml_direct_ridge | frozen_iv | 6,491 | 169 | 84.180 | 67.174 | 0.082 | 1.000 | no |  |
| sticky_strike | ml_direct_ridge | garch | 6,537 | 169 | 104.355 | 93.348 | 0.138 | 1.000 | no |  |
| sticky_strike | ml_direct_quad | persistence_dist | 6,605 | 169 | 87.345 | 66.684 | 0.101 | 1.000 | no |  |
| sticky_strike | ml_direct_quad | frozen_iv | 6,491 | 169 | 85.838 | 74.284 | 0.073 | 1.000 | no |  |
| sticky_strike | ml_direct_quad | garch | 6,537 | 169 | 108.695 | 104.199 | 0.130 | 1.000 | no |  |
| sticky_strike | ml_direct_gbdt | persistence_dist | 6,605 | 169 | 97.919 | 80.395 | 0.179 | 1.000 | no |  |
| sticky_strike | ml_direct_gbdt | frozen_iv | 6,491 | 169 | 96.977 | 87.974 | 0.147 | 1.000 | no |  |
| sticky_strike | ml_direct_gbdt | garch | 6,537 | 169 | 116.238 | 133.199 | 0.200 | 1.000 | no |  |
| sticky_strike | ml_resid_ridge | persistence_dist | 6,491 | 169 | 44.674 | 7.078 | 0.384 | 1.000 | no |  |
| sticky_strike | ml_resid_ridge | frozen_iv | 6,491 | 169 | 43.355 | 14.404 | 0.097 | 1.000 | no |  |
| sticky_strike | ml_resid_ridge | garch | 6,428 | 169 | 43.976 | 18.962 | 0.104 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | persistence_dist | 6,491 | 169 | 42.895 | 44.345 | 0.135 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | frozen_iv | 6,491 | 169 | 42.676 | 51.670 | 0.085 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | garch | 6,428 | 169 | 44.572 | 66.050 | 0.119 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | persistence_dist | 6,482 | 169 | 41.454 | 0.742 | 0.854 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | frozen_iv | 6,482 | 169 | 49.702 | 8.319 | 0.00099 | 0.040 | yes |  |
| sticky_strike | ml_state_ridge | garch | 6,428 | 169 | 45.085 | 9.857 | 0.00014 | 0.006 | yes |  |
| sticky_strike | ml_ens | persistence_dist | 6,605 | 169 | 95.123 | 57.105 | 0.175 | 1.000 | no |  |
| sticky_strike | ml_ens | frozen_iv | 6,491 | 169 | 93.684 | 64.611 | 0.132 | 1.000 | no |  |
| sticky_strike | ml_ens | garch | 6,537 | 169 | 113.538 | 96.196 | 0.185 | 1.000 | no |  |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 5,212 | 42.392 | 16.164 | 0.081 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 5,186 | 39.763 | 25.477 | 0.017 | 0.513 | no |
| sv | ml_direct_ridge | garch | 5,212 | 40.203 | 27.712 | 0.008 | 0.264 | no |
| sv | ml_direct_quad | persistence_dist | 5,212 | 42.826 | 16.301 | 0.068 | 1.000 | no |
| sv | ml_direct_quad | frozen_iv | 5,186 | 40.743 | 25.616 | 0.011 | 0.367 | no |
| sv | ml_direct_quad | garch | 5,212 | 40.887 | 27.850 | 0.005 | 0.178 | no |
| sv | ml_direct_gbdt | persistence_dist | 5,212 | 43.885 | 21.886 | 0.012 | 0.394 | no |
| sv | ml_direct_gbdt | frozen_iv | 5,186 | 43.129 | 31.227 | 0.001 | 0.044 | yes |
| sv | ml_direct_gbdt | garch | 5,212 | 42.808 | 33.434 | 0.00041 | 0.017 | yes |
| sv | ml_resid_ridge | persistence_dist | 5,186 | 62.555 | 7.868 | 0.613 | 1.000 | no |
| sv | ml_resid_ridge | frozen_iv | 5,186 | 63.115 | 17.175 | 0.253 | 1.000 | no |
| sv | ml_resid_ridge | garch | 5,186 | 64.166 | 19.461 | 0.194 | 1.000 | no |
| sv | ml_resid_gbdt | persistence_dist | 5,186 | 57.576 | 7.273 | 0.595 | 1.000 | no |
| sv | ml_resid_gbdt | frozen_iv | 5,186 | 57.290 | 16.580 | 0.212 | 1.000 | no |
| sv | ml_resid_gbdt | garch | 5,186 | 58.957 | 18.866 | 0.151 | 1.000 | no |
| sv | ml_state_ridge | persistence_dist | 5,186 | 39.931 | 3.811 | 0.554 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 5,186 | 42.958 | 13.118 | 0.018 | 0.539 | no |
| sv | ml_state_ridge | garch | 5,186 | 41.808 | 15.404 | 0.008 | 0.268 | no |
| sv | ml_ens | persistence_dist | 5,212 | 42.822 | 13.508 | 0.071 | 1.000 | no |
| sv | ml_ens | frozen_iv | 5,186 | 41.774 | 22.842 | 0.006 | 0.207 | no |
| sv | ml_ens | garch | 5,212 | 41.380 | 25.056 | 0.002 | 0.081 | no |
| sticky_strike | ml_direct_ridge | persistence_dist | 5,320 | 92.374 | 101.217 | 0.135 | 1.000 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 5,270 | 90.727 | 114.214 | 0.098 | 1.000 | no |
| sticky_strike | ml_direct_ridge | garch | 5,320 | 90.393 | 116.828 | 0.092 | 1.000 | no |
| sticky_strike | ml_direct_quad | persistence_dist | 5,320 | 96.303 | 115.232 | 0.120 | 1.000 | no |
| sticky_strike | ml_direct_quad | frozen_iv | 5,270 | 94.513 | 128.214 | 0.090 | 1.000 | no |
| sticky_strike | ml_direct_quad | garch | 5,320 | 94.164 | 130.843 | 0.084 | 1.000 | no |
| sticky_strike | ml_direct_gbdt | persistence_dist | 5,320 | 107.269 | 138.784 | 0.200 | 1.000 | no |
| sticky_strike | ml_direct_gbdt | frozen_iv | 5,270 | 106.134 | 151.751 | 0.166 | 1.000 | no |
| sticky_strike | ml_direct_gbdt | garch | 5,320 | 105.930 | 154.395 | 0.159 | 1.000 | no |
| sticky_strike | ml_resid_ridge | persistence_dist | 5,270 | 44.644 | 14.348 | 0.371 | 1.000 | no |
| sticky_strike | ml_resid_ridge | frozen_iv | 5,270 | 42.949 | 27.122 | 0.112 | 1.000 | no |
| sticky_strike | ml_resid_ridge | garch | 5,270 | 42.278 | 30.035 | 0.081 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 5,270 | 42.911 | 87.558 | 0.137 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | frozen_iv | 5,270 | 42.657 | 100.333 | 0.091 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | garch | 5,270 | 42.591 | 103.246 | 0.082 | 1.000 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 5,270 | 42.101 | -0.869 | 0.893 | 1.000 | no |
| sticky_strike | ml_state_ridge | frozen_iv | 5,270 | 55.815 | 11.906 | 0.003 | 0.113 | no |
| sticky_strike | ml_state_ridge | garch | 5,270 | 49.830 | 14.818 | 0.0002 | 0.008 | yes |
| sticky_strike | ml_ens | persistence_dist | 5,320 | 103.838 | 98.065 | 0.197 | 1.000 | no |
| sticky_strike | ml_ens | frozen_iv | 5,270 | 102.142 | 110.926 | 0.152 | 1.000 | no |
| sticky_strike | ml_ens | garch | 5,320 | 101.869 | 113.676 | 0.142 | 1.000 | no |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 1,205 | 43.290 | 4.240 | 0.082 | 0.963 | no |
| sv | ml_direct_ridge | frozen_iv | 1,108 | 42.746 | 5.733 | 0.026 | 0.552 | no |
| sv | ml_direct_ridge | garch | 1,108 | 37.364 | 6.553 | 0.018 | 0.459 | no |
| sv | ml_direct_quad | persistence_dist | 1,205 | 42.196 | 4.350 | 0.077 | 0.963 | no |
| sv | ml_direct_quad | frozen_iv | 1,108 | 43.070 | 5.860 | 0.022 | 0.506 | no |
| sv | ml_direct_quad | garch | 1,108 | 37.276 | 6.734 | 0.014 | 0.412 | no |
| sv | ml_direct_gbdt | persistence_dist | 1,205 | 46.107 | 5.779 | 0.019 | 0.459 | no |
| sv | ml_direct_gbdt | frozen_iv | 1,108 | 47.099 | 7.332 | 0.004 | 0.144 | no |
| sv | ml_direct_gbdt | garch | 1,108 | 40.345 | 8.057 | 0.004 | 0.126 | no |
| sv | ml_resid_ridge | persistence_dist | 1,108 | 50.330 | -0.214 | 0.873 | 1.000 | no |
| sv | ml_resid_ridge | frozen_iv | 1,108 | 65.039 | 1.149 | 0.112 | 0.963 | no |
| sv | ml_resid_ridge | garch | 1,022 | 53.861 | 1.728 | 0.089 | 0.963 | no |
| sv | ml_resid_gbdt | persistence_dist | 1,108 | 52.111 | -0.092 | 0.947 | 1.000 | no |
| sv | ml_resid_gbdt | frozen_iv | 1,108 | 64.879 | 1.271 | 0.123 | 0.963 | no |
| sv | ml_resid_gbdt | garch | 1,022 | 55.539 | 1.862 | 0.087 | 0.963 | no |
| sv | ml_state_ridge | persistence_dist | 1,094 | 49.673 | 0.162 | 0.914 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 1,094 | 72.702 | 1.571 | 0.067 | 0.963 | no |
| sv | ml_state_ridge | garch | 1,022 | 52.312 | 2.396 | 0.039 | 0.730 | no |
| sv | ml_ens | persistence_dist | 1,205 | 45.667 | 3.684 | 0.074 | 0.963 | no |
| sv | ml_ens | frozen_iv | 1,108 | 46.722 | 5.271 | 0.011 | 0.327 | no |
| sv | ml_ens | garch | 1,108 | 39.325 | 5.939 | 0.009 | 0.283 | no |
| sticky_strike | ml_direct_ridge | persistence_dist | 1,285 | 62.463 | 17.878 | 0.028 | 0.555 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 1,221 | 62.637 | 20.135 | 0.016 | 0.415 | no |
| sticky_strike | ml_direct_ridge | garch | 1,217 | 115.810 | 15.716 | 0.002 | 0.082 | no |
| sticky_strike | ml_direct_quad | persistence_dist | 1,285 | 60.798 | 18.135 | 0.025 | 0.551 | no |
| sticky_strike | ml_direct_quad | frozen_iv | 1,221 | 60.404 | 20.354 | 0.015 | 0.412 | no |
| sticky_strike | ml_direct_quad | garch | 1,217 | 93.005 | 16.689 | 0.006 | 0.203 | no |
| sticky_strike | ml_direct_gbdt | persistence_dist | 1,285 | 55.343 | 22.006 | 0.061 | 0.963 | no |
| sticky_strike | ml_direct_gbdt | frozen_iv | 1,221 | 55.880 | 24.198 | 0.043 | 0.739 | no |
| sticky_strike | ml_direct_gbdt | garch | 1,217 | 108.662 | 16.811 | 0.008 | 0.271 | no |
| sticky_strike | ml_resid_ridge | persistence_dist | 1,221 | 64.067 | -0.191 | 0.834 | 1.000 | no |
| sticky_strike | ml_resid_ridge | frozen_iv | 1,221 | 101.781 | 1.686 | 0.003 | 0.106 | no |
| sticky_strike | ml_resid_ridge | garch | 1,158 | 70.964 | 1.830 | 0.015 | 0.413 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 1,221 | 68.284 | 1.131 | 0.275 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | frozen_iv | 1,221 | 69.972 | 3.008 | 0.001 | 0.042 | yes |
| sticky_strike | ml_resid_gbdt | garch | 1,158 | 67.326 | 3.119 | 0.001 | 0.058 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 1,212 | 43.759 | 3.206 | 0.067 | 0.963 | no |
| sticky_strike | ml_state_ridge | frozen_iv | 1,212 | 46.392 | 4.980 | 0.00016 | 0.007 | yes |
| sticky_strike | ml_state_ridge | garch | 1,158 | 44.126 | 5.343 | 0.0003 | 0.012 | yes |
| sticky_strike | ml_ens | persistence_dist | 1,285 | 57.975 | 16.144 | 0.060 | 0.963 | no |
| sticky_strike | ml_ens | frozen_iv | 1,221 | 58.370 | 18.296 | 0.038 | 0.730 | no |
| sticky_strike | ml_ens | garch | 1,217 | 111.526 | 12.967 | 0.008 | 0.271 | no |

### DGP `sv`, h = 20: 6,417 eligible targets, 6,208 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,417 | 6,417 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,417 | 6,417 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,417 | 6,294 | 0 | 123 | 0 | 0 | 0 | 0 | 0.981 |
| garch | 6,417 | 6,320 | 86 | 11 | 0 | 0 | 0 | 0 | 0.985 |
| g_lsc_boot | 6,417 | 6,400 | 0 | 17 | 0 | 0 | 0 | 0 | 0.997 |
| ml_direct_ridge | 6,417 | 6,417 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 6,417 | 6,417 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 6,417 | 6,417 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 6,417 | 6,417 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 6,417 | 6,417 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 6,417 | 6,294 | 0 | 123 | 0 | 0 | 0 | 0 | 0.981 |
| ml_resid_gbdt | 6,417 | 6,294 | 0 | 123 | 0 | 0 | 0 | 0 | 0.981 |
| ml_state_ridge | 6,417 | 6,280 | 0 | 137 | 0 | 0 | 0 | 0 | 0.979 |
| ml_ens | 6,417 | 6,417 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,417 | – | 90.663 | 273.826 | 0.029 | – | – | – | – |
| persistence_dist | 6,417 | 54.039 | 81.066 | 316.535 | 0.023 | 0.444 | 0.754 | 0.919 | 212.667 |
| frozen_iv | 6,294 | 47.175 | 59.458 | 271.964 | 0.026 | 0.415 | 0.725 | 0.907 | 237.866 |
| garch | 6,320 | 44.808 | 57.591 | 281.318 | 0.039 | 0.395 | 0.713 | 0.894 | 218.966 |
| g_lsc_boot | 6,400 | 49.164 | 65.113 | 283.271 | 0.032 | 0.450 | 0.768 | 0.914 | 241.267 |
| ml_direct_ridge | 6,417 | 68.892 | 78.870 | 328.202 | 0.034 | 0.477 | 0.643 | 0.761 | 328.562 |
| ml_direct_quad | 6,417 | 68.971 | 77.825 | 315.721 | 0.035 | 0.484 | 0.640 | 0.759 | 323.956 |
| ml_direct_gbdt | 6,417 | 73.437 | 87.572 | 335.434 | 0.026 | 0.480 | 0.624 | 0.737 | 313.141 |
| ml_direct_gbdt_c | 6,417 | 69.306 | 87.380 | 411.737 | 0.026 | 0.480 | 0.624 | 0.737 | 259.689 |
| ml_direct_gbdt_noscale | 6,417 | 64.300 | 86.601 | 314.359 | 0.027 | 0.460 | 0.687 | 0.841 | 203.568 |
| ml_resid_ridge | 6,294 | 62.291 | 80.624 | 637.453 | 0.027 | 0.413 | 0.728 | 0.888 | 341.563 |
| ml_resid_gbdt | 6,294 | 61.461 | 78.981 | 589.002 | 0.029 | 0.422 | 0.727 | 0.894 | 335.975 |
| ml_state_ridge | 6,280 | 58.306 | 70.574 | 319.450 | 0.031 | 0.496 | 0.685 | 0.776 | 261.875 |
| ml_ens | 6,417 | 66.258 | 76.537 | 310.542 | 0.030 | 0.460 | 0.634 | 0.770 | 302.938 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 6,208 | 47.441 | 59.760 | 273.693 |
| g_lsc_boot | 6,208 | 50.141 | 66.422 | 287.457 |
| garch | 6,208 | 45.416 | 58.349 | 283.829 |
| ml_direct_gbdt | 6,208 | 75.190 | 89.607 | 340.861 |
| ml_direct_gbdt_c | 6,208 | 70.925 | 89.410 | 418.469 |
| ml_direct_gbdt_noscale | 6,208 | 65.801 | 88.636 | 319.346 |
| ml_direct_quad | 6,208 | 70.628 | 79.637 | 320.836 |
| ml_direct_ridge | 6,208 | 70.533 | 80.688 | 333.516 |
| ml_ens | 6,208 | 67.834 | 78.302 | 315.565 |
| ml_resid_gbdt | 6,208 | 61.916 | 79.561 | 592.997 |
| ml_resid_ridge | 6,208 | 62.758 | 81.226 | 641.787 |
| ml_state_ridge | 6,208 | 58.716 | 71.064 | 321.224 |
| persistence | 6,208 | – | 92.877 | 278.248 |
| persistence_dist | 6,208 | 55.203 | 82.924 | 321.628 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,406 | 0.013 | 44.564 | 57.300 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 766 | 498 | 625 | 516 | 470 | 524 | 559 | 652 | 730 | 954 |
| g_lsc_boot | 612 | 712 | 617 | 577 | 600 | 591 | 566 | 585 | 709 | 831 |
| garch | 787 | 580 | 502 | 444 | 499 | 486 | 479 | 642 | 895 | 1,006 |
| ml_direct_gbdt | 1,087 | 344 | 412 | 410 | 1,028 | 857 | 452 | 222 | 298 | 1,307 |
| ml_direct_gbdt_c | 1,087 | 344 | 412 | 410 | 1,028 | 857 | 452 | 222 | 298 | 1,307 |
| ml_direct_gbdt_noscale | 1,034 | 498 | 591 | 562 | 703 | 622 | 534 | 474 | 434 | 965 |
| ml_direct_quad | 1,095 | 383 | 469 | 449 | 927 | 864 | 477 | 259 | 305 | 1,189 |
| ml_direct_ridge | 1,052 | 398 | 452 | 452 | 933 | 837 | 466 | 292 | 313 | 1,222 |
| ml_ens | 1,050 | 404 | 448 | 487 | 824 | 744 | 467 | 365 | 344 | 1,284 |
| ml_resid_gbdt | 749 | 604 | 701 | 546 | 477 | 528 | 518 | 732 | 490 | 949 |
| ml_resid_ridge | 750 | 655 | 660 | 496 | 497 | 519 | 525 | 731 | 526 | 935 |
| ml_state_ridge | 857 | 433 | 481 | 553 | 628 | 761 | 659 | 476 | 338 | 1,094 |
| persistence_dist | 728 | 684 | 705 | 629 | 593 | 535 | 463 | 596 | 655 | 829 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 598 | 18.846 | 20.247 | 19.521 | 21.137 | 24.639 | 25.644 | 25.917 | 24.864 | 22.761 | 21.348 | 21.174 | 21.032 | 24.279 |
| american_exdiv_in_horizon=False | 674 | 20.137 | 19.587 | 18.996 | 19.979 | 25.286 | 25.886 | 26.165 | 24.973 | 22.541 | 20.873 | 20.720 | 21.223 | 24.162 |
| american_exdiv_in_horizon=True | 348 | 27.916 | 25.542 | 24.867 | 25.816 | 34.855 | 34.179 | 36.797 | 34.515 | 29.089 | 26.943 | 27.406 | 28.119 | 34.602 |
| american_put | 424 | 28.342 | 23.543 | 23.074 | 23.136 | 34.052 | 33.034 | 35.243 | 32.958 | 27.606 | 25.184 | 25.567 | 27.153 | 32.565 |
| half_spread=tight | 543 | 20.156 | 18.378 | 17.825 | 18.351 | 26.587 | 26.646 | 27.532 | 25.217 | 22.008 | 19.935 | 20.302 | 20.083 | 25.336 |
| half_spread=wide | 5,665 | 58.562 | 50.227 | 48.061 | 53.188 | 74.745 | 74.844 | 79.758 | 75.306 | 69.998 | 66.862 | 65.905 | 62.419 | 71.907 |
| maturity=11-25d | 474 | 97.114 | 78.300 | 76.817 | 82.309 | 117.291 | 116.581 | 126.962 | 116.494 | 102.159 | 80.423 | 80.682 | 92.108 | 118.552 |
| maturity=>25d | 5,734 | 51.738 | 44.890 | 42.821 | 47.482 | 66.667 | 66.830 | 70.910 | 67.158 | 62.795 | 61.297 | 60.364 | 55.956 | 63.641 |
| moneyness=atm | 5,333 | 59.687 | 51.646 | 49.531 | 54.599 | 77.010 | 77.333 | 82.401 | 77.740 | 72.267 | 66.589 | 66.168 | 64.021 | 74.093 |
| moneyness=near | 868 | 27.939 | 21.752 | 20.280 | 22.871 | 31.072 | 29.816 | 31.270 | 29.405 | 26.398 | 39.485 | 36.050 | 26.357 | 29.713 |
| moneyness=otm_far | 7 | 19.865 | 29.311 | 27.562 | 34.849 | 28.456 | 23.379 | 27.187 | 27.187 | 25.222 | 29.561 | 29.564 | 29.770 | 26.552 |
| regime=calm | 2,057 | 32.520 | 23.576 | 22.117 | 23.897 | 25.417 | 25.305 | 33.445 | 32.387 | 30.522 | 25.258 | 27.738 | 20.455 | 26.763 |
| regime=normal | 2,069 | 55.676 | 57.098 | 53.672 | 59.714 | 68.676 | 71.993 | 76.557 | 74.497 | 74.024 | 99.585 | 92.016 | 71.342 | 70.922 |
| regime=stressed | 2,082 | 77.142 | 61.423 | 60.232 | 66.557 | 116.952 | 114.051 | 115.075 | 105.450 | 92.484 | 63.209 | 65.771 | 83.971 | 105.343 |
| style=american | 1,022 | 22.786 | 21.614 | 20.995 | 21.966 | 28.544 | 28.710 | 29.786 | 28.222 | 24.771 | 22.940 | 22.997 | 23.571 | 27.717 |
| style=european | 5,186 | 61.591 | 52.531 | 50.229 | 55.693 | 78.807 | 78.889 | 84.138 | 79.340 | 73.887 | 70.604 | 69.586 | 65.642 | 75.740 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 2.200 | 133 |
| frozen_iv | 0.000 | 698 |
| garch | 25.180 | 1,003 |
| g_lsc_boot | 0.000 | 850 |
| ml_direct_ridge | 8.740 | 925 |
| ml_direct_quad | 7.960 | 186 |
| ml_direct_gbdt | 42.020 | 344 |
| ml_direct_gbdt_c | 41.470 | 340 |
| ml_direct_gbdt_noscale | 41.220 | 343 |
| ml_resid_ridge | 5.040 | 714 |
| ml_resid_gbdt | 66.620 | 1,151 |
| ml_state_ridge | 0.690 | 793 |
| ml_ens | 36.800 | 323 |
| (shared) training panel | 0.120 | – |
| (shared) American tables | – | 33,645 |

Secondary S2: ablations, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 6,417 | -7.118 | 0.124 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 6,417 | -2.919 | 0.056 |  |
| ml_direct_quad | ml_direct_ridge | 6,417 | 0.124 | 0.882 |  |
| ml_direct_gbdt | ml_direct_ridge | 6,417 | 3.630 | 0.035 |  |
| ml_ens | ml_direct_ridge | 6,417 | -1.606 | 0.385 |  |
| ml_ens | ml_direct_gbdt | 6,417 | -5.237 | 1.3e-05 |  |
| ml_resid_gbdt | ml_resid_ridge | 6,294 | -0.237 | 0.879 |  |

Secondary S3: against the strongest G method, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 6,400 | 13.767 | 0.031 |  |
| ml_direct_quad | g_lsc_boot | 6,400 | 13.907 | 0.023 |  |
| ml_direct_gbdt | g_lsc_boot | 6,400 | 17.444 | 0.003 |  |
| ml_resid_ridge | g_lsc_boot | 6,280 | 7.359 | 0.355 |  |
| ml_resid_gbdt | g_lsc_boot | 6,280 | 7.245 | 0.313 |  |
| ml_state_ridge | g_lsc_boot | 6,280 | 5.445 | 0.083 |  |
| ml_ens | g_lsc_boot | 6,400 | 12.185 | 0.014 |  |

Secondary S4: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 6,417 | -8.328 | 0.051 |  |
| ml_direct_quad | persistence | 6,417 | -8.930 | 0.028 |  |
| ml_direct_gbdt | persistence | 6,417 | -1.762 | 0.677 |  |
| ml_resid_ridge | persistence | 6,294 | -8.983 | 0.456 |  |
| ml_resid_gbdt | persistence | 6,294 | -9.524 | 0.363 |  |
| ml_state_ridge | persistence | 6,280 | -14.828 | 7.6e-05 |  |
| ml_ens | persistence | 6,417 | -9.716 | 0.00069 |  |

### DGP `sticky_strike`, h = 20: 6,605 eligible targets, 6,428 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,605 | 6,605 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,605 | 6,605 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,605 | 6,491 | 0 | 114 | 0 | 0 | 0 | 0 | 0.983 |
| garch | 6,605 | 6,537 | 63 | 5 | 0 | 0 | 0 | 0 | 0.990 |
| g_lsc_boot | 6,605 | 6,594 | 0 | 11 | 0 | 0 | 0 | 0 | 0.998 |
| ml_direct_ridge | 6,605 | 6,605 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 6,605 | 6,605 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 6,605 | 6,605 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 6,605 | 6,605 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 6,605 | 6,605 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 6,605 | 6,491 | 0 | 114 | 0 | 0 | 0 | 0 | 0.983 |
| ml_resid_gbdt | 6,605 | 6,491 | 0 | 114 | 0 | 0 | 0 | 0 | 0.983 |
| ml_state_ridge | 6,605 | 6,482 | 0 | 123 | 0 | 0 | 0 | 0 | 0.981 |
| ml_ens | 6,605 | 6,605 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,605 | – | 106.644 | 344.370 | 0.020 | – | – | – | – |
| persistence_dist | 6,605 | 64.193 | 94.690 | 388.390 | 0.023 | 0.473 | 0.760 | 0.923 | 269.880 |
| frozen_iv | 6,491 | 54.375 | 72.663 | 327.520 | 0.018 | 0.444 | 0.747 | 0.901 | 272.860 |
| garch | 6,537 | 51.556 | 67.173 | 319.731 | 0.017 | 0.393 | 0.701 | 0.872 | 242.724 |
| g_lsc_boot | 6,594 | 55.572 | 73.154 | 336.815 | 0.026 | 0.470 | 0.766 | 0.909 | 285.672 |
| ml_direct_ridge | 6,605 | 148.436 | 127.569 | 498.666 | 0.015 | 0.581 | 0.724 | 0.808 | 1013.764 |
| ml_direct_quad | 6,605 | 159.195 | 164.983 | 1043.229 | 0.020 | 0.591 | 0.737 | 0.821 | 1076.045 |
| ml_direct_gbdt | 6,605 | 177.880 | 251.926 | 2708.591 | 0.020 | 0.562 | 0.715 | 0.808 | 1110.760 |
| ml_direct_gbdt_c | 6,605 | 111.870 | 175.944 | 1224.528 | 0.021 | 0.562 | 0.715 | 0.808 | 536.630 |
| ml_direct_gbdt_noscale | 6,605 | 69.991 | 100.766 | 373.326 | 0.015 | 0.478 | 0.772 | 0.918 | 273.283 |
| ml_resid_ridge | 6,491 | 77.827 | 84.352 | 841.671 | 0.014 | 0.494 | 0.830 | 0.936 | 580.894 |
| ml_resid_gbdt | 6,491 | 133.709 | 168.067 | 1772.082 | 0.016 | 0.507 | 0.821 | 0.923 | 903.331 |
| ml_state_ridge | 6,482 | 64.200 | 77.570 | 362.058 | 0.016 | 0.428 | 0.654 | 0.748 | 325.832 |
| ml_ens | 6,605 | 144.832 | 162.994 | 1772.291 | 0.024 | 0.584 | 0.765 | 0.892 | 1065.766 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 6,428 | 54.711 | 73.091 | 329.081 |
| g_lsc_boot | 6,428 | 56.710 | 74.612 | 341.097 |
| garch | 6,428 | 52.307 | 68.125 | 322.424 |
| ml_direct_gbdt | 6,428 | 180.836 | 256.031 | 2745.362 |
| ml_direct_gbdt_c | 6,428 | 113.546 | 178.159 | 1240.527 |
| ml_direct_gbdt_noscale | 6,428 | 71.421 | 102.863 | 378.341 |
| ml_direct_quad | 6,428 | 162.281 | 168.102 | 1057.405 |
| ml_direct_ridge | 6,428 | 151.146 | 130.071 | 505.381 |
| ml_ens | 6,428 | 147.320 | 165.879 | 1796.340 |
| ml_resid_gbdt | 6,428 | 134.760 | 169.312 | 1780.732 |
| ml_resid_ridge | 6,428 | 78.354 | 84.845 | 845.764 |
| ml_state_ridge | 6,428 | 64.559 | 77.963 | 363.544 |
| persistence | 6,428 | – | 109.002 | 349.018 |
| persistence_dist | 6,428 | 65.538 | 96.691 | 393.627 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,600 | 0.010 | 51.287 | 66.852 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 727 | 603 | 620 | 476 | 547 | 568 | 649 | 691 | 724 | 886 |
| g_lsc_boot | 689 | 740 | 601 | 511 | 523 | 632 | 734 | 698 | 651 | 815 |
| garch | 793 | 632 | 560 | 504 | 411 | 424 | 630 | 735 | 701 | 1,147 |
| ml_direct_gbdt | 930 | 368 | 415 | 810 | 735 | 912 | 805 | 398 | 294 | 938 |
| ml_direct_gbdt_c | 930 | 368 | 415 | 810 | 735 | 912 | 805 | 398 | 294 | 938 |
| ml_direct_gbdt_noscale | 729 | 758 | 723 | 684 | 590 | 607 | 634 | 577 | 560 | 743 |
| ml_direct_quad | 835 | 287 | 433 | 577 | 1,116 | 1,045 | 695 | 425 | 296 | 896 |
| ml_direct_ridge | 900 | 315 | 328 | 465 | 1,070 | 1,169 | 734 | 392 | 313 | 919 |
| ml_ens | 687 | 451 | 543 | 788 | 856 | 1,019 | 670 | 430 | 322 | 839 |
| ml_resid_gbdt | 519 | 752 | 783 | 676 | 654 | 687 | 594 | 528 | 683 | 615 |
| ml_resid_ridge | 449 | 741 | 796 | 579 | 632 | 694 | 629 | 564 | 776 | 631 |
| ml_state_ridge | 894 | 444 | 588 | 495 | 472 | 626 | 578 | 622 | 428 | 1,335 |
| persistence_dist | 736 | 658 | 716 | 593 | 643 | 677 | 618 | 574 | 567 | 823 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 635 | 22.916 | 23.135 | 22.673 | 23.975 | 35.141 | 36.836 | 37.664 | 32.722 | 24.612 | 24.701 | 26.835 | 28.056 | 33.864 |
| american_exdiv_in_horizon=False | 772 | 27.792 | 26.798 | 26.483 | 27.230 | 39.273 | 41.907 | 41.454 | 34.971 | 27.654 | 27.964 | 29.177 | 31.852 | 38.297 |
| american_exdiv_in_horizon=True | 386 | 20.444 | 17.637 | 17.554 | 17.945 | 42.413 | 39.909 | 41.606 | 36.088 | 21.003 | 20.588 | 22.087 | 21.579 | 36.271 |
| american_put | 523 | 28.290 | 24.484 | 24.519 | 24.330 | 46.608 | 46.590 | 46.169 | 38.527 | 26.439 | 26.482 | 26.788 | 28.879 | 42.184 |
| half_spread=tight | 568 | 21.027 | 19.599 | 19.273 | 19.746 | 36.251 | 37.228 | 37.508 | 30.893 | 22.662 | 21.968 | 23.564 | 23.759 | 33.884 |
| half_spread=wide | 5,860 | 69.853 | 58.114 | 55.509 | 60.293 | 162.282 | 174.403 | 194.729 | 121.558 | 76.147 | 83.819 | 145.538 | 68.513 | 158.315 |
| maturity=11-25d | 548 | 99.871 | 77.640 | 78.861 | 79.458 | 375.143 | 426.411 | 579.633 | 198.599 | 110.644 | 101.898 | 131.600 | 97.423 | 422.406 |
| maturity=>25d | 5,880 | 62.339 | 52.574 | 49.832 | 54.590 | 130.270 | 137.665 | 143.670 | 105.619 | 67.765 | 76.160 | 135.055 | 61.496 | 121.683 |
| moneyness=atm | 5,527 | 71.504 | 60.368 | 57.514 | 62.527 | 157.193 | 169.665 | 180.826 | 110.901 | 78.417 | 81.039 | 123.710 | 71.460 | 150.006 |
| moneyness=near | 897 | 29.026 | 20.080 | 20.431 | 21.093 | 114.046 | 116.850 | 180.352 | 130.138 | 28.572 | 62.137 | 203.386 | 22.288 | 130.596 |
| moneyness=otm_far | 4 | 10.483 | 4.322 | 4.563 | 6.347 | 114.159 | 148.172 | 304.417 | 47.755 | 13.059 | 5.230 | 13.885 | 8.112 | 186.210 |
| regime=calm | 2,099 | 30.136 | 29.882 | 26.497 | 30.791 | 58.951 | 57.446 | 55.952 | 47.915 | 42.002 | 40.450 | 75.493 | 46.658 | 47.547 |
| regime=normal | 2,187 | 75.682 | 69.629 | 68.665 | 70.671 | 108.677 | 109.380 | 101.710 | 91.119 | 90.897 | 78.621 | 110.974 | 83.710 | 96.453 |
| regime=stressed | 2,142 | 89.873 | 63.810 | 60.896 | 67.854 | 284.850 | 319.025 | 384.002 | 200.758 | 80.365 | 115.225 | 217.123 | 62.547 | 297.025 |
| style=american | 1,158 | 25.343 | 23.744 | 23.507 | 24.135 | 40.320 | 41.241 | 41.505 | 35.344 | 25.437 | 25.506 | 26.814 | 28.428 | 37.622 |
| style=european | 5,270 | 74.371 | 61.515 | 58.635 | 63.868 | 175.498 | 188.878 | 211.452 | 130.730 | 81.525 | 89.966 | 158.480 | 72.498 | 171.424 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 2.230 | 149 |
| frozen_iv | 0.000 | 748 |
| garch | 17.150 | 1,077 |
| g_lsc_boot | 0.010 | 934 |
| ml_direct_ridge | 9.570 | 996 |
| ml_direct_quad | 8.390 | 199 |
| ml_direct_gbdt | 56.270 | 446 |
| ml_direct_gbdt_c | 55.650 | 447 |
| ml_direct_gbdt_noscale | 56.760 | 444 |
| ml_resid_ridge | 5.420 | 778 |
| ml_resid_gbdt | 49.180 | 1,169 |
| ml_state_ridge | 0.760 | 885 |
| ml_ens | 44.890 | 442 |
| (shared) training panel | 0.130 | – |
| (shared) American tables | – | 38,033 |

Secondary S2: ablations, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 6,605 | -76.906 | 0.195 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 6,605 | -45.955 | 0.181 |  |
| ml_direct_quad | ml_direct_ridge | 6,605 | 7.136 | 0.248 |  |
| ml_direct_gbdt | ml_direct_ridge | 6,605 | 20.847 | 0.357 |  |
| ml_ens | ml_direct_ridge | 6,605 | -2.443 | 0.678 |  |
| ml_ens | ml_direct_gbdt | 6,605 | -23.290 | 0.191 |  |
| ml_resid_gbdt | ml_resid_ridge | 6,491 | 37.266 | 0.102 |  |

Secondary S3: against the strongest G method, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 6,594 | 87.877 | 0.147 |  |
| ml_direct_quad | g_lsc_boot | 6,594 | 98.545 | 0.138 |  |
| ml_direct_gbdt | g_lsc_boot | 6,594 | 126.106 | 0.208 |  |
| ml_resid_ridge | g_lsc_boot | 6,482 | 15.038 | 0.160 |  |
| ml_resid_gbdt | g_lsc_boot | 6,482 | 57.144 | 0.118 |  |
| ml_state_ridge | g_lsc_boot | 6,482 | 6.925 | 0.008 |  |
| ml_ens | g_lsc_boot | 6,594 | 90.386 | 0.196 |  |

Secondary S4: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 6,605 | 14.400 | 0.493 |  |
| ml_direct_quad | persistence | 6,605 | 39.732 | 0.320 |  |
| ml_direct_gbdt | persistence | 6,605 | 100.627 | 0.320 |  |
| ml_resid_ridge | persistence | 6,491 | -16.044 | 0.00015 |  |
| ml_resid_gbdt | persistence | 6,491 | 34.925 | 0.417 |  |
| ml_state_ridge | persistence | 6,482 | -19.122 | 0.002 |  |
| ml_ens | persistence | 6,605 | 38.629 | 0.412 |  |

## Early-exercise premium (synthetic counterfactuals; never targets)

