# Phase 9 replication EXP-9-SYN-R1 (seed 31; corrected code) (SYNTHETIC)

**Why this run exists.** The PR #12 corrections changed outputs: draw-time bound counts,
the fold audit and the runtime binding. So the owner's §4 required a prospective
replication registered before any data existed.
- EXP-9-SYN-R1-H1, -H5 and -H20 were registered at 01:49:39 UTC on 2026-12-24 and amended
  at 01:51:03 to re-bind the code hash after a runner fix. No seed-31 market existed then.
- The first attempt was killed at simulated day 875 by an environment restart, before it
  produced any result. Its log is kept outside the repository. The run was restarted
  unchanged and completed.
- Results are recorded in `docs/phase9/registry.jsonl`.
- **Every horizon and world is VALID:** leakage checks, ML audits and the audit of every
  evaluated fold (36, 36 and 34 folds) all passed.
- **Promotion rule S9** (`scripts/phase9/promotion.py docs/phase9/data/r1`): **no candidate
  is promoted.** The best is ml_resid_ridge, with 3 of the 12 required wins.
- The original EXP-9-SYN results (`studies.md`, `data/`) are preserved unchanged.

> **Synthetic markets only.** These tables show whether the methods and the evaluation discriminate between known dynamics; they say nothing about real-market forecasting performance. Protocol v2: fixed universe, per-target statuses, matched genuine targets in every test, Holm over the whole registered family.

Registrations (sha256): EXP-9-SYN-R1-H1 `1ea8797c5f0e`, EXP-9-SYN-R1-H20 `a990f48bce56`, EXP-9-SYN-R1-H5 `d9d37cdacd86`. Market seed 31; fingerprints: sticky_strike `0229eb140bba`, sv `3ea85f2fdd6c`. Python 3.12.3, numpy 2.5.5.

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
| sv | ml_direct_ridge | persistence_dist | 46,648 | 748 | 748.000 | 0.012 | 0.704 | 1.000 | no |  |
| sv | ml_direct_ridge | frozen_iv | 43,605 | 748 | 748.000 | 0.180 | 2.1e-06 | 5.6e-05 | yes |  |
| sv | ml_direct_ridge | garch | 46,095 | 748 | 748.000 | 0.116 | 0.003 | 0.053 | no |  |
| sv | ml_direct_quad | persistence_dist | 46,648 | 748 | 748.000 | 0.027 | 0.425 | 1.000 | no |  |
| sv | ml_direct_quad | frozen_iv | 43,605 | 748 | 748.000 | 0.195 | 6.3e-07 | 1.7e-05 | yes |  |
| sv | ml_direct_quad | garch | 46,095 | 748 | 748.000 | 0.131 | 0.0009 | 0.020 | yes |  |
| sv | ml_direct_gbdt | persistence_dist | 46,648 | 748 | 748.000 | 0.052 | 0.151 | 1.000 | no |  |
| sv | ml_direct_gbdt | frozen_iv | 43,605 | 748 | 748.000 | 0.222 | 7.8e-08 | 2.3e-06 | yes |  |
| sv | ml_direct_gbdt | garch | 46,095 | 748 | 748.000 | 0.157 | 0.00017 | 0.004 | yes |  |
| sv | ml_resid_ridge | persistence_dist | 43,605 | 748 | 748.000 | -0.126 | 2.6e-09 | 8.3e-08 | yes |  |
| sv | ml_resid_ridge | frozen_iv | 43,605 | 748 | 748.000 | 0.044 | 0.022 | 0.438 | no |  |
| sv | ml_resid_ridge | garch | 43,237 | 748 | 748.000 | -0.027 | 0.333 | 1.000 | no |  |
| sv | ml_resid_gbdt | persistence_dist | 43,605 | 748 | 748.000 | -0.128 | 7.9e-10 | 2.6e-08 | yes |  |
| sv | ml_resid_gbdt | frozen_iv | 43,605 | 748 | 748.000 | 0.042 | 0.024 | 0.458 | no |  |
| sv | ml_resid_gbdt | garch | 43,237 | 748 | 748.000 | -0.030 | 0.285 | 1.000 | no |  |
| sv | ml_state_ridge | persistence_dist | 43,585 | 748 | 748.000 | -0.120 | 9e-06 | 0.00023 | yes |  |
| sv | ml_state_ridge | frozen_iv | 43,585 | 748 | 748.000 | 0.051 | 0.048 | 0.822 | no |  |
| sv | ml_state_ridge | garch | 43,237 | 748 | 748.000 | -0.008 | 0.787 | 1.000 | no |  |
| sv | ml_ens | persistence_dist | 46,648 | 748 | 748.000 | 0.032 | 0.353 | 1.000 | no |  |
| sv | ml_ens | frozen_iv | 43,605 | 748 | 748.000 | 0.201 | 3.3e-07 | 9.1e-06 | yes |  |
| sv | ml_ens | garch | 46,095 | 748 | 748.000 | 0.135 | 0.0007 | 0.016 | yes |  |
| sticky_strike | ml_direct_ridge | persistence_dist | 47,613 | 748 | 748.000 | 0.038 | 0.169 | 1.000 | no |  |
| sticky_strike | ml_direct_ridge | frozen_iv | 44,919 | 748 | 748.000 | 0.235 | 1.3e-11 | 4.8e-10 | yes |  |
| sticky_strike | ml_direct_ridge | garch | 47,206 | 748 | 748.000 | 0.245 | 7.7e-13 | 3e-11 | yes |  |
| sticky_strike | ml_direct_quad | persistence_dist | 47,613 | 748 | 748.000 | 0.036 | 0.187 | 1.000 | no |  |
| sticky_strike | ml_direct_quad | frozen_iv | 44,919 | 748 | 748.000 | 0.233 | 1.6e-11 | 5.6e-10 | yes |  |
| sticky_strike | ml_direct_quad | garch | 47,206 | 748 | 748.000 | 0.242 | 5.9e-13 | 2.4e-11 | yes |  |
| sticky_strike | ml_direct_gbdt | persistence_dist | 47,613 | 748 | 748.000 | 0.017 | 0.522 | 1.000 | no |  |
| sticky_strike | ml_direct_gbdt | frozen_iv | 44,919 | 748 | 748.000 | 0.213 | 3.2e-10 | 1.1e-08 | yes |  |
| sticky_strike | ml_direct_gbdt | garch | 47,206 | 748 | 748.000 | 0.225 | 8.5e-12 | 3.2e-10 | yes |  |
| sticky_strike | ml_resid_ridge | persistence_dist | 44,919 | 748 | 748.000 | -0.199 | 1.1e-16 | 4.4e-15 | yes |  |
| sticky_strike | ml_resid_ridge | frozen_iv | 44,919 | 748 | 748.000 | -0.004 | 0.842 | 1.000 | no |  |
| sticky_strike | ml_resid_ridge | garch | 44,642 | 748 | 748.000 | 0.008 | 0.737 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | persistence_dist | 44,919 | 748 | 748.000 | -0.199 | 1e-16 | 4.3e-15 | yes |  |
| sticky_strike | ml_resid_gbdt | frozen_iv | 44,919 | 748 | 748.000 | -0.003 | 0.863 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | garch | 44,642 | 748 | 748.000 | 0.009 | 0.696 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | persistence_dist | 44,908 | 748 | 748.000 | -0.158 | 2.3e-08 | 6.9e-07 | yes |  |
| sticky_strike | ml_state_ridge | frozen_iv | 44,908 | 748 | 748.000 | 0.037 | 0.130 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | garch | 44,642 | 748 | 748.000 | 0.053 | 0.046 | 0.819 | no |  |
| sticky_strike | ml_ens | persistence_dist | 47,613 | 748 | 748.000 | -0.00023 | 0.993 | 1.000 | no |  |
| sticky_strike | ml_ens | frozen_iv | 44,919 | 748 | 748.000 | 0.196 | 7.2e-09 | 2.2e-07 | yes |  |
| sticky_strike | ml_ens | garch | 47,206 | 748 | 748.000 | 0.207 | 4.5e-10 | 1.5e-08 | yes |  |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 35,117 | 748.000 | -0.005 | 0.912 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 33,719 | 748.000 | 0.275 | 3.1e-08 | 7.6e-07 | yes |
| sv | ml_direct_ridge | garch | 35,117 | 748.000 | 0.135 | 0.006 | 0.121 | no |
| sv | ml_direct_quad | persistence_dist | 35,117 | 748.000 | 0.016 | 0.723 | 1.000 | no |
| sv | ml_direct_quad | frozen_iv | 33,719 | 748.000 | 0.296 | 8.2e-09 | 2.1e-07 | yes |
| sv | ml_direct_quad | garch | 35,117 | 748.000 | 0.157 | 0.002 | 0.050 | yes |
| sv | ml_direct_gbdt | persistence_dist | 35,117 | 748.000 | 0.052 | 0.293 | 1.000 | no |
| sv | ml_direct_gbdt | frozen_iv | 33,719 | 748.000 | 0.334 | 1.1e-09 | 3.3e-08 | yes |
| sv | ml_direct_gbdt | garch | 35,117 | 748.000 | 0.192 | 0.00043 | 0.010 | yes |
| sv | ml_resid_ridge | persistence_dist | 33,719 | 748.000 | -0.211 | 5.5e-13 | 2e-11 | yes |
| sv | ml_resid_ridge | frozen_iv | 33,719 | 748.000 | 0.067 | 0.005 | 0.103 | no |
| sv | ml_resid_ridge | garch | 33,719 | 748.000 | -0.073 | 0.038 | 0.573 | no |
| sv | ml_resid_gbdt | persistence_dist | 33,719 | 748.000 | -0.210 | 1.7e-13 | 6.4e-12 | yes |
| sv | ml_resid_gbdt | frozen_iv | 33,719 | 748.000 | 0.068 | 0.004 | 0.076 | no |
| sv | ml_resid_gbdt | garch | 33,719 | 748.000 | -0.072 | 0.033 | 0.565 | no |
| sv | ml_state_ridge | persistence_dist | 33,719 | 748.000 | -0.236 | 3.1e-10 | 9.3e-09 | yes |
| sv | ml_state_ridge | frozen_iv | 33,719 | 748.000 | 0.042 | 0.216 | 1.000 | no |
| sv | ml_state_ridge | garch | 33,719 | 748.000 | -0.098 | 0.016 | 0.289 | no |
| sv | ml_ens | persistence_dist | 35,117 | 748.000 | 0.023 | 0.624 | 1.000 | no |
| sv | ml_ens | frozen_iv | 33,719 | 748.000 | 0.303 | 4.3e-09 | 1.2e-07 | yes |
| sv | ml_ens | garch | 35,117 | 748.000 | 0.163 | 0.002 | 0.039 | yes |
| sticky_strike | ml_direct_ridge | persistence_dist | 35,584 | 748.000 | -0.031 | 0.394 | 1.000 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 34,242 | 748.000 | 0.306 | 5.9e-12 | 2e-10 | yes |
| sticky_strike | ml_direct_ridge | garch | 35,584 | 748.000 | 0.316 | 2.1e-13 | 7.7e-12 | yes |
| sticky_strike | ml_direct_quad | persistence_dist | 35,584 | 748.000 | -0.031 | 0.377 | 1.000 | no |
| sticky_strike | ml_direct_quad | frozen_iv | 34,242 | 748.000 | 0.306 | 3.9e-12 | 1.3e-10 | yes |
| sticky_strike | ml_direct_quad | garch | 35,584 | 748.000 | 0.316 | 7.7e-14 | 3e-12 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 35,584 | 748.000 | -0.050 | 0.147 | 1.000 | no |
| sticky_strike | ml_direct_gbdt | frozen_iv | 34,242 | 748.000 | 0.287 | 5.4e-11 | 1.7e-09 | yes |
| sticky_strike | ml_direct_gbdt | garch | 35,584 | 748.000 | 0.297 | 1.5e-12 | 5.3e-11 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 34,242 | 748.000 | -0.328 | 2.1e-22 | 8.6e-21 | yes |
| sticky_strike | ml_resid_ridge | frozen_iv | 34,242 | 748.000 | 0.008 | 0.765 | 1.000 | no |
| sticky_strike | ml_resid_ridge | garch | 34,242 | 748.000 | 0.028 | 0.335 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 34,242 | 748.000 | -0.327 | 1.5e-22 | 6.4e-21 | yes |
| sticky_strike | ml_resid_gbdt | frozen_iv | 34,242 | 748.000 | 0.009 | 0.725 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | garch | 34,242 | 748.000 | 0.029 | 0.300 | 1.000 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 34,242 | 748.000 | -0.372 | 1.4e-20 | 5.4e-19 | yes |
| sticky_strike | ml_state_ridge | frozen_iv | 34,242 | 748.000 | -0.036 | 0.287 | 1.000 | no |
| sticky_strike | ml_state_ridge | garch | 34,242 | 748.000 | -0.016 | 0.637 | 1.000 | no |
| sticky_strike | ml_ens | persistence_dist | 35,584 | 748.000 | -0.074 | 0.034 | 0.565 | no |
| sticky_strike | ml_ens | frozen_iv | 34,242 | 748.000 | 0.262 | 1.8e-09 | 5e-08 | yes |
| sticky_strike | ml_ens | garch | 35,584 | 748.000 | 0.272 | 8.4e-11 | 2.6e-09 | yes |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 11,531 | 748.000 | 0.030 | 0.221 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 9,886 | 748.000 | 0.085 | 0.003 | 0.062 | no |
| sv | ml_direct_ridge | garch | 10,978 | 701.000 | 0.096 | 0.00073 | 0.017 | yes |
| sv | ml_direct_quad | persistence_dist | 11,531 | 748.000 | 0.038 | 0.130 | 1.000 | no |
| sv | ml_direct_quad | frozen_iv | 9,886 | 748.000 | 0.093 | 0.002 | 0.033 | yes |
| sv | ml_direct_quad | garch | 10,978 | 701.000 | 0.105 | 0.00029 | 0.008 | yes |
| sv | ml_direct_gbdt | persistence_dist | 11,531 | 748.000 | 0.052 | 0.047 | 0.606 | no |
| sv | ml_direct_gbdt | frozen_iv | 9,886 | 748.000 | 0.109 | 0.00037 | 0.009 | yes |
| sv | ml_direct_gbdt | garch | 10,978 | 701.000 | 0.117 | 9.7e-05 | 0.003 | yes |
| sv | ml_resid_ridge | persistence_dist | 9,886 | 748.000 | -0.041 | 0.008 | 0.113 | no |
| sv | ml_resid_ridge | frozen_iv | 9,886 | 748.000 | 0.020 | 0.173 | 1.000 | no |
| sv | ml_resid_ridge | garch | 9,518 | 701.000 | 0.022 | 0.316 | 1.000 | no |
| sv | ml_resid_gbdt | persistence_dist | 9,886 | 748.000 | -0.045 | 0.003 | 0.062 | no |
| sv | ml_resid_gbdt | frozen_iv | 9,886 | 748.000 | 0.017 | 0.264 | 1.000 | no |
| sv | ml_resid_gbdt | garch | 9,518 | 701.000 | 0.018 | 0.408 | 1.000 | no |
| sv | ml_state_ridge | persistence_dist | 9,866 | 745.000 | -0.004 | 0.859 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 9,866 | 745.000 | 0.059 | 0.005 | 0.087 | no |
| sv | ml_state_ridge | garch | 9,518 | 701.000 | 0.068 | 0.005 | 0.080 | no |
| sv | ml_ens | persistence_dist | 11,531 | 748.000 | 0.041 | 0.103 | 1.000 | no |
| sv | ml_ens | frozen_iv | 9,886 | 748.000 | 0.098 | 0.00093 | 0.020 | yes |
| sv | ml_ens | garch | 10,978 | 701.000 | 0.105 | 0.00031 | 0.008 | yes |
| sticky_strike | ml_direct_ridge | persistence_dist | 12,029 | 748.000 | 0.107 | 4.9e-06 | 0.00016 | yes |
| sticky_strike | ml_direct_ridge | frozen_iv | 10,677 | 748.000 | 0.164 | 4.1e-09 | 1.6e-07 | yes |
| sticky_strike | ml_direct_ridge | garch | 11,622 | 713.000 | 0.168 | 2.1e-09 | 8.9e-08 | yes |
| sticky_strike | ml_direct_quad | persistence_dist | 12,029 | 748.000 | 0.103 | 7.7e-06 | 0.00024 | yes |
| sticky_strike | ml_direct_quad | frozen_iv | 10,677 | 748.000 | 0.160 | 8e-09 | 3.1e-07 | yes |
| sticky_strike | ml_direct_quad | garch | 11,622 | 713.000 | 0.163 | 3.4e-09 | 1.4e-07 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 12,029 | 748.000 | 0.084 | 0.00014 | 0.004 | yes |
| sticky_strike | ml_direct_gbdt | frozen_iv | 10,677 | 748.000 | 0.140 | 1.8e-07 | 6.6e-06 | yes |
| sticky_strike | ml_direct_gbdt | garch | 11,622 | 713.000 | 0.146 | 3.8e-08 | 1.5e-06 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 10,677 | 748.000 | -0.071 | 1.4e-05 | 0.00041 | yes |
| sticky_strike | ml_resid_ridge | frozen_iv | 10,677 | 748.000 | -0.016 | 0.262 | 1.000 | no |
| sticky_strike | ml_resid_ridge | garch | 10,400 | 713.000 | -0.016 | 0.350 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 10,677 | 748.000 | -0.071 | 1.2e-05 | 0.00036 | yes |
| sticky_strike | ml_resid_gbdt | frozen_iv | 10,677 | 748.000 | -0.016 | 0.255 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | garch | 10,400 | 713.000 | -0.016 | 0.343 | 1.000 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 10,666 | 746.000 | 0.049 | 0.024 | 0.330 | no |
| sticky_strike | ml_state_ridge | frozen_iv | 10,666 | 746.000 | 0.104 | 1.1e-07 | 4e-06 | yes |
| sticky_strike | ml_state_ridge | garch | 10,400 | 713.000 | 0.109 | 8.1e-07 | 2.8e-05 | yes |
| sticky_strike | ml_ens | persistence_dist | 12,029 | 748.000 | 0.074 | 0.0009 | 0.020 | yes |
| sticky_strike | ml_ens | frozen_iv | 10,677 | 748.000 | 0.130 | 1.3e-06 | 4.4e-05 | yes |
| sticky_strike | ml_ens | garch | 11,622 | 713.000 | 0.135 | 5.9e-07 | 2.1e-05 | yes |

### DGP `sv`, h = 1: 46,648 eligible targets, 43,237 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 46,648 | 46,648 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 46,648 | 46,648 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 46,648 | 43,605 | 0 | 3,043 | 0 | 0 | 0 | 0 | 0.935 |
| garch | 46,648 | 46,095 | 368 | 185 | 0 | 0 | 0 | 0 | 0.988 |
| g_lsc_boot | 46,648 | 46,626 | 0 | 22 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_ridge | 46,648 | 46,648 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 46,648 | 46,648 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 46,648 | 46,648 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 46,648 | 46,648 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 46,648 | 46,648 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 46,648 | 43,605 | 0 | 3,043 | 0 | 0 | 0 | 0 | 0.935 |
| ml_resid_gbdt | 46,648 | 43,605 | 0 | 3,043 | 0 | 0 | 0 | 0 | 0.935 |
| ml_state_ridge | 46,648 | 43,585 | 0 | 3,063 | 0 | 0 | 0 | 0 | 0.934 |
| ml_ens | 46,648 | 46,648 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 46,648 | – | 7.109 | 12.602 | 0.154 | – | – | – | – |
| persistence_dist | 46,648 | 5.217 | 7.027 | 12.746 | 0.152 | 0.527 | 0.819 | 0.947 | 23.252 |
| frozen_iv | 43,605 | 5.198 | 7.059 | 13.463 | 0.150 | 0.502 | 0.817 | 0.948 | 25.912 |
| garch | 46,095 | 5.121 | 6.947 | 12.838 | 0.149 | 0.451 | 0.734 | 0.881 | 20.625 |
| g_lsc_boot | 46,626 | 5.082 | 6.943 | 13.651 | 0.151 | 0.548 | 0.860 | 0.970 | 27.803 |
| ml_direct_ridge | 46,648 | 5.228 | 6.975 | 12.719 | 0.148 | 0.483 | 0.734 | 0.881 | 21.967 |
| ml_direct_quad | 46,648 | 5.247 | 6.990 | 12.727 | 0.145 | 0.484 | 0.735 | 0.880 | 22.145 |
| ml_direct_gbdt | 46,648 | 5.277 | 7.031 | 12.813 | 0.146 | 0.480 | 0.731 | 0.881 | 22.359 |
| ml_direct_gbdt_c | 46,648 | 5.249 | 7.029 | 13.198 | 0.146 | 0.480 | 0.731 | 0.881 | 21.806 |
| ml_direct_gbdt_noscale | 46,648 | 5.441 | 7.103 | 12.682 | 0.144 | 0.488 | 0.787 | 0.937 | 20.955 |
| ml_resid_ridge | 43,605 | 5.251 | 7.101 | 14.035 | 0.146 | 0.535 | 0.840 | 0.959 | 28.080 |
| ml_resid_gbdt | 43,605 | 5.253 | 7.118 | 13.704 | 0.147 | 0.532 | 0.836 | 0.957 | 27.804 |
| ml_state_ridge | 43,585 | 5.240 | 7.243 | 13.445 | 0.143 | 0.501 | 0.790 | 0.930 | 24.750 |
| ml_ens | 46,648 | 5.252 | 7.006 | 12.753 | 0.145 | 0.479 | 0.736 | 0.886 | 22.159 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 43,237 | 5.211 | 7.078 | 13.504 |
| g_lsc_boot | 43,237 | 5.265 | 7.195 | 13.921 |
| garch | 43,237 | 5.324 | 7.215 | 13.215 |
| ml_direct_gbdt | 43,237 | 5.509 | 7.336 | 13.246 |
| ml_direct_gbdt_c | 43,237 | 5.479 | 7.335 | 13.648 |
| ml_direct_gbdt_noscale | 43,237 | 5.663 | 7.413 | 13.109 |
| ml_direct_quad | 43,237 | 5.477 | 7.294 | 13.158 |
| ml_direct_ridge | 43,237 | 5.457 | 7.278 | 13.149 |
| ml_ens | 43,237 | 5.482 | 7.311 | 13.184 |
| ml_resid_gbdt | 43,237 | 5.266 | 7.138 | 13.746 |
| ml_resid_ridge | 43,237 | 5.265 | 7.121 | 14.079 |
| ml_state_ridge | 43,237 | 5.253 | 7.261 | 13.484 |
| persistence | 43,237 | – | 7.426 | 13.027 |
| persistence_dist | 43,237 | 5.444 | 7.337 | 13.177 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 46,463 | 0.008 | 5.108 | 6.931 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 3,940 | 4,344 | 4,755 | 4,484 | 4,089 | 4,470 | 4,451 | 4,082 | 5,123 | 3,867 |
| g_lsc_boot | 3,132 | 4,798 | 5,246 | 5,120 | 5,494 | 5,499 | 4,891 | 4,643 | 4,586 | 3,217 |
| garch | 5,916 | 4,355 | 4,230 | 4,112 | 4,250 | 4,396 | 3,945 | 4,077 | 4,602 | 6,212 |
| ml_direct_gbdt | 6,119 | 3,913 | 4,045 | 4,184 | 4,639 | 5,554 | 4,403 | 3,448 | 4,085 | 6,258 |
| ml_direct_gbdt_c | 6,119 | 3,913 | 4,045 | 4,184 | 4,639 | 5,554 | 4,403 | 3,448 | 4,085 | 6,258 |
| ml_direct_gbdt_noscale | 4,721 | 4,737 | 4,895 | 4,353 | 4,525 | 4,814 | 4,643 | 4,324 | 4,609 | 5,027 |
| ml_direct_quad | 6,041 | 4,015 | 4,066 | 4,135 | 4,729 | 5,461 | 4,615 | 3,444 | 3,974 | 6,168 |
| ml_direct_ridge | 5,978 | 3,969 | 4,037 | 4,073 | 4,824 | 5,521 | 4,490 | 3,408 | 4,067 | 6,281 |
| ml_ens | 6,089 | 4,085 | 4,106 | 4,113 | 4,650 | 5,447 | 4,445 | 3,481 | 4,194 | 6,038 |
| ml_resid_gbdt | 3,422 | 4,076 | 4,873 | 4,737 | 4,722 | 4,858 | 4,480 | 4,214 | 4,691 | 3,532 |
| ml_resid_ridge | 3,310 | 4,191 | 4,872 | 4,746 | 4,795 | 4,832 | 4,546 | 4,149 | 4,666 | 3,498 |
| ml_state_ridge | 4,305 | 4,199 | 4,512 | 4,165 | 4,431 | 4,942 | 4,313 | 3,890 | 4,136 | 4,692 |
| persistence_dist | 4,012 | 4,440 | 5,053 | 4,801 | 5,154 | 5,092 | 4,878 | 4,487 | 4,477 | 4,254 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 4,861 | 3.449 | 3.398 | 3.378 | 3.470 | 3.438 | 3.468 | 3.470 | 3.467 | 3.557 | 3.422 | 3.424 | 3.473 | 3.454 |
| american_exdiv_in_horizon=False | 9,382 | 3.739 | 3.671 | 3.678 | 3.720 | 3.771 | 3.782 | 3.796 | 3.788 | 3.841 | 3.694 | 3.691 | 3.739 | 3.782 |
| american_exdiv_in_horizon=True | 136 | 4.019 | 3.744 | 3.983 | 4.123 | 4.142 | 4.114 | 4.147 | 4.146 | 4.180 | 3.605 | 3.597 | 3.947 | 4.153 |
| american_put | 4,657 | 4.049 | 3.959 | 3.999 | 3.992 | 4.130 | 4.120 | 4.145 | 4.134 | 4.148 | 3.974 | 3.967 | 4.022 | 4.136 |
| half_spread=tight | 6,674 | 4.124 | 4.035 | 4.065 | 4.091 | 4.155 | 4.167 | 4.183 | 4.173 | 4.213 | 4.063 | 4.059 | 4.124 | 4.169 |
| half_spread=wide | 36,563 | 5.684 | 5.426 | 5.554 | 5.480 | 5.695 | 5.717 | 5.751 | 5.717 | 5.928 | 5.484 | 5.487 | 5.459 | 5.722 |
| maturity=11-25d | 10,437 | 5.860 | 5.603 | 5.703 | 5.655 | 5.917 | 5.940 | 5.979 | 5.934 | 6.128 | 5.682 | 5.656 | 5.586 | 5.948 |
| maturity=<=10d | 4,409 | 8.217 | 7.766 | 7.654 | 7.943 | 8.462 | 8.477 | 8.512 | 8.391 | 9.370 | 7.762 | 7.769 | 8.032 | 8.473 |
| maturity=>25d | 28,391 | 4.860 | 4.670 | 4.823 | 4.707 | 4.822 | 4.842 | 4.870 | 4.859 | 4.917 | 4.724 | 4.734 | 4.698 | 4.846 |
| moneyness=atm | 35,145 | 5.951 | 5.736 | 5.850 | 5.781 | 5.985 | 6.007 | 6.043 | 6.013 | 6.175 | 5.800 | 5.802 | 5.739 | 6.014 |
| moneyness=near | 7,564 | 3.361 | 3.034 | 3.154 | 3.089 | 3.281 | 3.293 | 3.308 | 3.274 | 3.531 | 3.046 | 3.044 | 3.143 | 3.286 |
| moneyness=otm_far | 528 | 1.467 | 1.437 | 1.409 | 2.133 | 1.497 | 1.499 | 1.485 | 1.485 | 2.091 | 1.440 | 1.440 | 3.108 | 1.493 |
| regime=calm | 14,138 | 4.738 | 4.612 | 4.663 | 4.707 | 4.493 | 4.504 | 4.543 | 4.537 | 4.934 | 4.701 | 4.717 | 4.532 | 4.540 |
| regime=normal | 14,483 | 5.261 | 4.988 | 5.149 | 5.032 | 5.372 | 5.384 | 5.427 | 5.382 | 5.479 | 5.085 | 5.077 | 5.122 | 5.392 |
| regime=stressed | 14,616 | 6.307 | 6.011 | 6.137 | 6.037 | 6.475 | 6.511 | 6.524 | 6.486 | 6.551 | 5.989 | 5.986 | 6.079 | 6.482 |
| style=american | 9,518 | 3.743 | 3.672 | 3.682 | 3.726 | 3.777 | 3.787 | 3.801 | 3.793 | 3.846 | 3.692 | 3.689 | 3.742 | 3.788 |
| style=european | 33,719 | 5.924 | 5.645 | 5.787 | 5.700 | 5.932 | 5.955 | 5.991 | 5.954 | 6.176 | 5.709 | 5.712 | 5.679 | 5.960 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 4.500 | 792 |
| frozen_iv | 0.010 | 5,838 |
| garch | 43.910 | 7,850 |
| g_lsc_boot | 0.010 | 8,439 |
| ml_direct_ridge | 18.050 | 7,405 |
| ml_direct_quad | 21.790 | 1,339 |
| ml_direct_gbdt | 80.810 | 1,593 |
| ml_direct_gbdt_c | 81.750 | 1,567 |
| ml_direct_gbdt_noscale | 79.610 | 1,436 |
| ml_resid_ridge | 14.450 | 5,967 |
| ml_resid_gbdt | 152.620 | 7,867 |
| ml_state_ridge | 1.210 | 7,461 |
| ml_ens | 99.620 | 1,737 |
| (shared) training panel | 0.560 | – |
| (shared) American tables | – | 10,980 |

Secondary S2: ablations, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 46,648 | 0.141 | 0.00011 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 46,648 | -0.021 | 1.8e-07 |  |
| ml_direct_quad | ml_direct_ridge | 46,648 | 0.015 | 2.5e-05 |  |
| ml_direct_gbdt | ml_direct_ridge | 46,648 | 0.040 | 1.3e-06 |  |
| ml_ens | ml_direct_ridge | 46,648 | 0.019 | 0.001 |  |
| ml_ens | ml_direct_gbdt | 46,648 | -0.020 | 0.002 |  |
| ml_resid_gbdt | ml_resid_ridge | 43,605 | -0.002 | 0.739 |  |

Secondary S3: against the strongest G method, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 46,626 | 0.097 | 0.016 |  |
| ml_direct_quad | g_lsc_boot | 46,626 | 0.112 | 0.006 |  |
| ml_direct_gbdt | g_lsc_boot | 46,626 | 0.137 | 0.002 |  |
| ml_resid_ridge | g_lsc_boot | 43,585 | -0.011 | 0.559 |  |
| ml_resid_gbdt | g_lsc_boot | 43,585 | -0.013 | 0.483 |  |
| ml_state_ridge | g_lsc_boot | 43,585 | -0.005 | 0.851 |  |
| ml_ens | g_lsc_boot | 46,626 | 0.116 | 0.005 |  |

Secondary S4: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 46,648 | -0.091 | 1e-06 |  |
| ml_direct_quad | persistence | 46,648 | -0.077 | 4.6e-05 |  |
| ml_direct_gbdt | persistence | 46,648 | -0.043 | 0.045 |  |
| ml_resid_ridge | persistence | 43,605 | -0.207 | 1.3e-12 |  |
| ml_resid_gbdt | persistence | 43,605 | -0.199 | 1.2e-11 |  |
| ml_state_ridge | persistence | 43,585 | -0.056 | 0.239 |  |
| ml_ens | persistence | 46,648 | -0.062 | 0.002 |  |

### DGP `sticky_strike`, h = 1: 47,613 eligible targets, 44,642 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 47,613 | 47,613 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 47,613 | 47,613 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 47,613 | 44,919 | 0 | 2,694 | 0 | 0 | 0 | 0 | 0.943 |
| garch | 47,613 | 47,206 | 277 | 130 | 0 | 0 | 0 | 0 | 0.991 |
| g_lsc_boot | 47,613 | 47,594 | 0 | 19 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_ridge | 47,613 | 47,613 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 47,613 | 47,613 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 47,613 | 47,613 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 47,613 | 47,613 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 47,613 | 47,613 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 47,613 | 44,919 | 0 | 2,694 | 0 | 0 | 0 | 0 | 0.943 |
| ml_resid_gbdt | 47,613 | 44,919 | 0 | 2,694 | 0 | 0 | 0 | 0 | 0.943 |
| ml_state_ridge | 47,613 | 44,908 | 0 | 2,705 | 0 | 0 | 0 | 0 | 0.943 |
| ml_ens | 47,613 | 47,613 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 47,613 | – | 6.995 | 15.367 | 0.172 | – | – | – | – |
| persistence_dist | 47,613 | 5.222 | 6.889 | 15.249 | 0.169 | 0.507 | 0.794 | 0.939 | 20.205 |
| frozen_iv | 44,919 | 5.146 | 6.933 | 15.225 | 0.160 | 0.469 | 0.744 | 0.915 | 19.515 |
| garch | 47,206 | 4.967 | 6.722 | 14.737 | 0.168 | 0.471 | 0.745 | 0.892 | 18.541 |
| g_lsc_boot | 47,594 | 4.905 | 6.689 | 15.218 | 0.170 | 0.517 | 0.809 | 0.953 | 22.855 |
| ml_direct_ridge | 47,613 | 5.233 | 6.944 | 15.455 | 0.160 | 0.498 | 0.752 | 0.897 | 22.736 |
| ml_direct_quad | 47,613 | 5.231 | 6.961 | 15.577 | 0.161 | 0.497 | 0.751 | 0.896 | 22.489 |
| ml_direct_gbdt | 47,613 | 5.212 | 6.904 | 15.520 | 0.167 | 0.500 | 0.753 | 0.897 | 22.481 |
| ml_direct_gbdt_c | 47,613 | 5.190 | 6.904 | 15.947 | 0.167 | 0.500 | 0.753 | 0.897 | 21.988 |
| ml_direct_gbdt_noscale | 47,613 | 5.417 | 6.953 | 15.227 | 0.166 | 0.490 | 0.788 | 0.937 | 19.565 |
| ml_resid_ridge | 44,919 | 5.144 | 6.963 | 16.197 | 0.158 | 0.526 | 0.809 | 0.947 | 23.966 |
| ml_resid_gbdt | 44,919 | 5.148 | 6.965 | 15.895 | 0.160 | 0.524 | 0.806 | 0.946 | 23.740 |
| ml_state_ridge | 44,908 | 5.138 | 7.019 | 15.702 | 0.158 | 0.498 | 0.790 | 0.927 | 22.951 |
| ml_ens | 47,613 | 5.190 | 6.878 | 15.368 | 0.165 | 0.501 | 0.757 | 0.900 | 22.633 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 44,642 | 5.155 | 6.944 | 15.261 |
| g_lsc_boot | 44,642 | 5.077 | 6.925 | 15.589 |
| garch | 44,642 | 5.147 | 6.961 | 15.112 |
| ml_direct_gbdt | 44,642 | 5.417 | 7.177 | 15.976 |
| ml_direct_gbdt_c | 44,642 | 5.393 | 7.177 | 16.418 |
| ml_direct_gbdt_noscale | 44,642 | 5.616 | 7.227 | 15.673 |
| ml_direct_quad | 44,642 | 5.437 | 7.237 | 16.035 |
| ml_direct_ridge | 44,642 | 5.438 | 7.219 | 15.909 |
| ml_ens | 44,642 | 5.394 | 7.149 | 15.819 |
| ml_resid_gbdt | 44,642 | 5.156 | 6.977 | 15.933 |
| ml_resid_ridge | 44,642 | 5.153 | 6.974 | 16.236 |
| ml_state_ridge | 44,642 | 5.146 | 7.030 | 15.737 |
| persistence | 44,642 | – | 7.275 | 15.818 |
| persistence_dist | 44,642 | 5.425 | 7.159 | 15.694 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 47,483 | 0.006 | 4.960 | 6.713 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 5,429 | 4,125 | 4,043 | 3,638 | 4,546 | 5,090 | 3,958 | 3,761 | 4,409 | 5,920 |
| g_lsc_boot | 4,359 | 4,518 | 5,035 | 4,260 | 5,126 | 5,898 | 4,910 | 4,440 | 4,505 | 4,543 |
| garch | 5,620 | 4,019 | 4,667 | 3,963 | 5,005 | 5,279 | 3,998 | 4,327 | 4,094 | 6,234 |
| ml_direct_gbdt | 5,726 | 3,851 | 4,535 | 4,444 | 5,150 | 5,232 | 4,562 | 4,107 | 4,136 | 5,870 |
| ml_direct_gbdt_c | 5,726 | 3,851 | 4,535 | 4,444 | 5,150 | 5,232 | 4,562 | 4,107 | 4,136 | 5,870 |
| ml_direct_gbdt_noscale | 4,782 | 4,826 | 4,968 | 4,446 | 4,753 | 4,815 | 4,730 | 4,399 | 4,767 | 5,127 |
| ml_direct_quad | 5,762 | 3,862 | 4,678 | 4,506 | 5,168 | 5,119 | 4,389 | 4,053 | 4,158 | 5,918 |
| ml_direct_ridge | 5,727 | 3,898 | 4,540 | 4,549 | 5,066 | 5,201 | 4,420 | 4,134 | 4,190 | 5,888 |
| ml_ens | 5,566 | 3,827 | 4,516 | 4,518 | 5,085 | 5,319 | 4,418 | 4,278 | 4,257 | 5,829 |
| ml_resid_gbdt | 4,258 | 4,026 | 4,660 | 4,155 | 5,350 | 5,266 | 4,543 | 4,028 | 4,301 | 4,332 |
| ml_resid_ridge | 4,167 | 4,001 | 4,692 | 4,113 | 5,272 | 5,256 | 4,682 | 4,103 | 4,390 | 4,243 |
| ml_state_ridge | 4,544 | 4,269 | 4,657 | 4,273 | 4,562 | 4,976 | 4,497 | 3,969 | 4,501 | 4,660 |
| persistence_dist | 4,687 | 4,442 | 4,707 | 4,419 | 4,948 | 5,536 | 4,687 | 4,571 | 4,667 | 4,949 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 5,584 | 3.093 | 3.056 | 3.071 | 3.128 | 3.213 | 3.206 | 3.181 | 3.178 | 3.248 | 3.081 | 3.074 | 3.233 | 3.174 |
| american_exdiv_in_horizon=False | 10,230 | 3.656 | 3.599 | 3.608 | 3.624 | 3.773 | 3.768 | 3.751 | 3.742 | 3.759 | 3.586 | 3.588 | 3.706 | 3.738 |
| american_exdiv_in_horizon=True | 170 | 2.650 | 2.683 | 2.538 | 2.783 | 2.852 | 2.828 | 2.894 | 2.885 | 2.776 | 2.569 | 2.552 | 2.809 | 2.876 |
| american_put | 4,816 | 4.274 | 4.197 | 4.193 | 4.170 | 4.390 | 4.387 | 4.383 | 4.366 | 4.316 | 4.136 | 4.147 | 4.223 | 4.360 |
| half_spread=tight | 6,717 | 4.034 | 3.943 | 3.968 | 3.975 | 4.140 | 4.135 | 4.116 | 4.102 | 4.122 | 3.929 | 3.931 | 4.093 | 4.101 |
| half_spread=wide | 37,925 | 5.672 | 5.369 | 5.356 | 5.272 | 5.668 | 5.667 | 5.647 | 5.622 | 5.881 | 5.370 | 5.374 | 5.333 | 5.623 |
| maturity=11-25d | 11,135 | 5.695 | 5.410 | 5.393 | 5.364 | 5.773 | 5.774 | 5.749 | 5.715 | 5.911 | 5.427 | 5.410 | 5.434 | 5.719 |
| maturity=<=10d | 4,853 | 8.726 | 7.943 | 7.849 | 7.952 | 9.086 | 9.122 | 9.095 | 8.990 | 9.764 | 7.918 | 7.936 | 8.076 | 9.031 |
| maturity=>25d | 28,654 | 4.761 | 4.583 | 4.593 | 4.478 | 4.689 | 4.681 | 4.664 | 4.659 | 4.800 | 4.578 | 4.587 | 4.538 | 4.652 |
| moneyness=atm | 35,884 | 5.738 | 5.496 | 5.482 | 5.410 | 5.770 | 5.768 | 5.751 | 5.735 | 5.954 | 5.498 | 5.499 | 5.475 | 5.727 |
| moneyness=near | 8,212 | 4.302 | 3.889 | 3.911 | 3.815 | 4.217 | 4.221 | 4.189 | 4.131 | 4.371 | 3.874 | 3.887 | 3.868 | 4.171 |
| moneyness=otm_far | 546 | 1.762 | 1.739 | 1.712 | 2.124 | 1.942 | 1.933 | 1.929 | 1.923 | 2.180 | 1.741 | 1.740 | 2.744 | 1.931 |
| regime=calm | 14,319 | 4.640 | 4.463 | 4.392 | 4.432 | 4.528 | 4.517 | 4.523 | 4.510 | 4.797 | 4.485 | 4.492 | 4.463 | 4.515 |
| regime=normal | 14,897 | 5.735 | 5.438 | 5.455 | 5.340 | 5.720 | 5.716 | 5.696 | 5.681 | 5.973 | 5.430 | 5.393 | 5.459 | 5.678 |
| regime=stressed | 15,426 | 5.855 | 5.523 | 5.550 | 5.421 | 6.009 | 6.021 | 5.976 | 5.935 | 6.033 | 5.505 | 5.545 | 5.479 | 5.936 |
| style=american | 10,400 | 3.640 | 3.584 | 3.590 | 3.610 | 3.758 | 3.753 | 3.737 | 3.728 | 3.742 | 3.570 | 3.571 | 3.692 | 3.724 |
| style=european | 34,242 | 5.967 | 5.632 | 5.619 | 5.522 | 5.948 | 5.948 | 5.927 | 5.899 | 6.186 | 5.634 | 5.638 | 5.588 | 5.901 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 1 |
| persistence_dist | 4.620 | 822 |
| frozen_iv | 0.010 | 6,199 |
| garch | 22.960 | 8,263 |
| g_lsc_boot | 0.010 | 8,836 |
| ml_direct_ridge | 17.140 | 7,796 |
| ml_direct_quad | 20.670 | 1,359 |
| ml_direct_gbdt | 84.660 | 1,748 |
| ml_direct_gbdt_c | 87.320 | 1,725 |
| ml_direct_gbdt_noscale | 86.610 | 1,646 |
| ml_resid_ridge | 14.260 | 6,364 |
| ml_resid_gbdt | 185.350 | 8,358 |
| ml_state_ridge | 1.180 | 7,954 |
| ml_ens | 105.490 | 1,899 |
| (shared) training panel | 0.520 | – |
| (shared) American tables | – | 8,899 |

Secondary S2: ablations, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 47,613 | 0.157 | 3.3e-09 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 47,613 | -0.017 | 8.5e-24 |  |
| ml_direct_quad | ml_direct_ridge | 47,613 | -0.002 | 0.739 |  |
| ml_direct_gbdt | ml_direct_ridge | 47,613 | -0.021 | 0.026 |  |
| ml_ens | ml_direct_ridge | 47,613 | -0.039 | 3.6e-09 |  |
| ml_ens | ml_direct_gbdt | 47,613 | -0.017 | 0.002 |  |
| ml_resid_gbdt | ml_resid_ridge | 44,919 | 0.00063 | 0.919 |  |

Secondary S3: against the strongest G method, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 47,594 | 0.254 | 7.3e-15 |  |
| ml_direct_quad | g_lsc_boot | 47,594 | 0.252 | 1.1e-14 |  |
| ml_direct_gbdt | g_lsc_boot | 47,594 | 0.233 | 3.8e-13 |  |
| ml_resid_ridge | g_lsc_boot | 44,908 | 0.035 | 0.059 |  |
| ml_resid_gbdt | g_lsc_boot | 44,908 | 0.036 | 0.047 |  |
| ml_state_ridge | g_lsc_boot | 44,908 | 0.076 | 0.00045 |  |
| ml_ens | g_lsc_boot | 47,594 | 0.216 | 1e-11 |  |

Secondary S4: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 47,613 | -0.029 | 0.144 |  |
| ml_direct_quad | persistence | 47,613 | -0.016 | 0.441 |  |
| ml_direct_gbdt | persistence | 47,613 | -0.064 | 0.00019 |  |
| ml_resid_ridge | persistence | 44,919 | -0.208 | 1.1e-11 |  |
| ml_resid_gbdt | persistence | 44,919 | -0.209 | 5.1e-12 |  |
| ml_state_ridge | persistence | 44,908 | -0.094 | 0.011 |  |
| ml_ens | persistence | 47,613 | -0.085 | 2.5e-06 |  |

## Horizon 5

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 42,302 | 740 | 112.082 | 0.579 | 0.341 | 0.861 | no |  |
| sv | ml_direct_ridge | frozen_iv | 39,977 | 740 | 114.628 | 1.262 | 0.035 | 0.351 | no |  |
| sv | ml_direct_ridge | garch | 41,909 | 740 | 116.484 | 1.410 | 0.016 | 0.237 | no |  |
| sv | ml_direct_quad | persistence_dist | 42,302 | 740 | 110.952 | 0.866 | 0.247 | 0.861 | no |  |
| sv | ml_direct_quad | frozen_iv | 39,977 | 740 | 112.453 | 1.558 | 0.037 | 0.351 | no |  |
| sv | ml_direct_quad | garch | 41,909 | 740 | 114.150 | 1.699 | 0.020 | 0.256 | no |  |
| sv | ml_direct_gbdt | persistence_dist | 42,302 | 740 | 111.464 | 1.625 | 0.021 | 0.256 | no |  |
| sv | ml_direct_gbdt | frozen_iv | 39,977 | 740 | 115.925 | 2.350 | 0.00071 | 0.021 | yes |  |
| sv | ml_direct_gbdt | garch | 41,909 | 740 | 116.951 | 2.524 | 0.00043 | 0.013 | yes |  |
| sv | ml_resid_ridge | persistence_dist | 39,977 | 740 | 165.078 | -0.431 | 0.006 | 0.125 | no |  |
| sv | ml_resid_ridge | frozen_iv | 39,977 | 740 | 328.930 | 0.255 | 0.003 | 0.070 | no |  |
| sv | ml_resid_ridge | garch | 39,669 | 740 | 206.531 | 0.428 | 0.006 | 0.125 | no |  |
| sv | ml_resid_gbdt | persistence_dist | 39,977 | 740 | 159.452 | -0.357 | 0.028 | 0.303 | no |  |
| sv | ml_resid_gbdt | frozen_iv | 39,977 | 740 | 296.205 | 0.328 | 0.00071 | 0.021 | yes |  |
| sv | ml_resid_gbdt | garch | 39,669 | 740 | 199.927 | 0.500 | 0.002 | 0.052 | no |  |
| sv | ml_state_ridge | persistence_dist | 39,957 | 740 | 145.181 | -0.526 | 0.058 | 0.462 | no |  |
| sv | ml_state_ridge | frozen_iv | 39,957 | 740 | 158.084 | 0.159 | 0.506 | 0.861 | no |  |
| sv | ml_state_ridge | garch | 39,669 | 740 | 169.395 | 0.304 | 0.215 | 0.861 | no |  |
| sv | ml_ens | persistence_dist | 42,302 | 740 | 112.704 | 1.204 | 0.058 | 0.462 | no |  |
| sv | ml_ens | frozen_iv | 39,977 | 740 | 117.319 | 1.902 | 0.002 | 0.052 | no |  |
| sv | ml_ens | garch | 41,909 | 740 | 122.613 | 2.113 | 0.001 | 0.029 | yes |  |
| sticky_strike | ml_direct_ridge | persistence_dist | 43,208 | 740 | 213.041 | 0.594 | 0.001 | 0.033 | yes |  |
| sticky_strike | ml_direct_ridge | frozen_iv | 41,164 | 740 | 218.768 | 1.649 | 1.1e-15 | 4.2e-14 | yes |  |
| sticky_strike | ml_direct_ridge | garch | 42,916 | 740 | 232.240 | 1.714 | 0.000 | 0.000 | yes |  |
| sticky_strike | ml_direct_quad | persistence_dist | 43,208 | 740 | 200.751 | 0.709 | 0.00013 | 0.004 | yes |  |
| sticky_strike | ml_direct_quad | frozen_iv | 41,164 | 740 | 194.473 | 1.766 | 1.6e-15 | 5.6e-14 | yes |  |
| sticky_strike | ml_direct_quad | garch | 42,916 | 740 | 213.871 | 1.829 | 0.000 | 0.000 | yes |  |
| sticky_strike | ml_direct_gbdt | persistence_dist | 43,208 | 740 | 204.472 | 0.718 | 0.00011 | 0.004 | yes |  |
| sticky_strike | ml_direct_gbdt | frozen_iv | 41,164 | 740 | 198.423 | 1.769 | 1.1e-15 | 4.2e-14 | yes |  |
| sticky_strike | ml_direct_gbdt | garch | 42,916 | 740 | 221.857 | 1.839 | 0.000 | 0.000 | yes |  |
| sticky_strike | ml_resid_ridge | persistence_dist | 41,164 | 740 | 185.486 | -0.688 | 0.00033 | 0.010 | yes |  |
| sticky_strike | ml_resid_ridge | frozen_iv | 41,164 | 740 | 229.054 | 0.330 | 0.015 | 0.237 | no |  |
| sticky_strike | ml_resid_ridge | garch | 40,922 | 740 | 202.730 | 0.449 | 0.007 | 0.130 | no |  |
| sticky_strike | ml_resid_gbdt | persistence_dist | 41,164 | 740 | 189.865 | -0.572 | 0.008 | 0.142 | no |  |
| sticky_strike | ml_resid_gbdt | frozen_iv | 41,164 | 740 | 258.979 | 0.446 | 0.002 | 0.055 | no |  |
| sticky_strike | ml_resid_gbdt | garch | 40,922 | 740 | 219.307 | 0.563 | 0.002 | 0.040 | yes |  |
| sticky_strike | ml_state_ridge | persistence_dist | 41,153 | 740 | 157.851 | -0.693 | 0.015 | 0.237 | no |  |
| sticky_strike | ml_state_ridge | frozen_iv | 41,153 | 740 | 163.925 | 0.325 | 0.141 | 0.706 | no |  |
| sticky_strike | ml_state_ridge | garch | 40,922 | 740 | 161.158 | 0.436 | 0.070 | 0.462 | no |  |
| sticky_strike | ml_ens | persistence_dist | 43,208 | 740 | 215.657 | 0.484 | 0.006 | 0.123 | no |  |
| sticky_strike | ml_ens | frozen_iv | 41,164 | 740 | 211.730 | 1.533 | 7.1e-14 | 2.5e-12 | yes |  |
| sticky_strike | ml_ens | garch | 42,916 | 740 | 234.256 | 1.602 | 2.2e-16 | 8.7e-15 | yes |  |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 32,223 | 118.221 | 0.358 | 0.608 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 31,253 | 120.056 | 1.589 | 0.023 | 0.322 | no |
| sv | ml_direct_ridge | garch | 32,223 | 122.468 | 1.726 | 0.009 | 0.177 | no |
| sv | ml_direct_quad | persistence_dist | 32,223 | 115.754 | 0.684 | 0.437 | 1.000 | no |
| sv | ml_direct_quad | frozen_iv | 31,253 | 116.952 | 1.913 | 0.030 | 0.353 | no |
| sv | ml_direct_quad | garch | 32,223 | 118.321 | 2.052 | 0.016 | 0.236 | no |
| sv | ml_direct_gbdt | persistence_dist | 32,223 | 116.422 | 1.795 | 0.033 | 0.353 | no |
| sv | ml_direct_gbdt | frozen_iv | 31,253 | 122.479 | 3.054 | 0.00024 | 0.008 | yes |
| sv | ml_direct_gbdt | garch | 32,223 | 121.220 | 3.163 | 0.00015 | 0.005 | yes |
| sv | ml_resid_ridge | persistence_dist | 31,253 | 156.648 | -0.867 | 0.00067 | 0.018 | yes |
| sv | ml_resid_ridge | frozen_iv | 31,253 | 280.967 | 0.358 | 0.008 | 0.159 | no |
| sv | ml_resid_ridge | garch | 31,253 | 191.198 | 0.522 | 0.014 | 0.228 | no |
| sv | ml_resid_gbdt | persistence_dist | 31,253 | 150.303 | -0.702 | 0.008 | 0.159 | no |
| sv | ml_resid_gbdt | frozen_iv | 31,253 | 237.835 | 0.523 | 0.001 | 0.034 | yes |
| sv | ml_resid_gbdt | garch | 31,253 | 177.708 | 0.687 | 0.003 | 0.073 | no |
| sv | ml_state_ridge | persistence_dist | 31,253 | 148.867 | -1.070 | 0.006 | 0.138 | no |
| sv | ml_state_ridge | frozen_iv | 31,253 | 161.837 | 0.155 | 0.634 | 1.000 | no |
| sv | ml_state_ridge | garch | 31,253 | 170.873 | 0.319 | 0.333 | 1.000 | no |
| sv | ml_ens | persistence_dist | 32,223 | 119.865 | 1.302 | 0.085 | 0.681 | no |
| sv | ml_ens | frozen_iv | 31,253 | 126.316 | 2.550 | 0.00063 | 0.018 | yes |
| sv | ml_ens | garch | 32,223 | 125.300 | 2.670 | 0.00031 | 0.009 | yes |
| sticky_strike | ml_direct_ridge | persistence_dist | 32,668 | 205.563 | 0.540 | 0.028 | 0.353 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 31,695 | 204.875 | 2.445 | 0.000 | 0.000 | yes |
| sticky_strike | ml_direct_ridge | garch | 32,668 | 215.208 | 2.512 | 0.000 | 0.000 | yes |
| sticky_strike | ml_direct_quad | persistence_dist | 32,668 | 190.649 | 0.775 | 0.003 | 0.074 | no |
| sticky_strike | ml_direct_quad | frozen_iv | 31,695 | 183.005 | 2.682 | 2.2e-16 | 8.2e-15 | yes |
| sticky_strike | ml_direct_quad | garch | 32,668 | 196.777 | 2.747 | 0.000 | 0.000 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 32,668 | 181.042 | 0.694 | 0.005 | 0.125 | no |
| sticky_strike | ml_direct_gbdt | frozen_iv | 31,695 | 176.239 | 2.600 | 2.2e-16 | 8.2e-15 | yes |
| sticky_strike | ml_direct_gbdt | garch | 32,668 | 195.122 | 2.667 | 0.000 | 0.000 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 31,695 | 177.892 | -1.452 | 6e-07 | 2.1e-05 | yes |
| sticky_strike | ml_resid_ridge | frozen_iv | 31,695 | 201.853 | 0.424 | 0.038 | 0.353 | no |
| sticky_strike | ml_resid_ridge | garch | 31,695 | 184.848 | 0.552 | 0.027 | 0.353 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 31,695 | 176.955 | -1.367 | 1.1e-05 | 0.00037 | yes |
| sticky_strike | ml_resid_gbdt | frozen_iv | 31,695 | 227.380 | 0.510 | 0.010 | 0.177 | no |
| sticky_strike | ml_resid_gbdt | garch | 31,695 | 195.308 | 0.638 | 0.009 | 0.177 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 31,695 | 163.888 | -1.495 | 0.00037 | 0.011 | yes |
| sticky_strike | ml_state_ridge | frozen_iv | 31,695 | 166.062 | 0.382 | 0.247 | 1.000 | no |
| sticky_strike | ml_state_ridge | garch | 31,695 | 163.094 | 0.510 | 0.159 | 0.954 | no |
| sticky_strike | ml_ens | persistence_dist | 32,668 | 199.691 | 0.351 | 0.129 | 0.906 | no |
| sticky_strike | ml_ens | frozen_iv | 31,695 | 192.127 | 2.252 | 3.8e-15 | 1.3e-13 | yes |
| sticky_strike | ml_ens | garch | 32,668 | 211.570 | 2.323 | 0.000 | 0.000 | yes |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 10,079 | 110.329 | 0.801 | 0.130 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 8,724 | 113.222 | 0.935 | 0.067 | 0.702 | no |
| sv | ml_direct_ridge | garch | 9,686 | 106.885 | 1.131 | 0.040 | 0.602 | no |
| sv | ml_direct_quad | persistence_dist | 10,079 | 110.171 | 1.048 | 0.095 | 0.853 | no |
| sv | ml_direct_quad | frozen_iv | 8,724 | 112.027 | 1.204 | 0.054 | 0.702 | no |
| sv | ml_direct_quad | garch | 9,686 | 105.868 | 1.390 | 0.034 | 0.549 | no |
| sv | ml_direct_gbdt | persistence_dist | 10,079 | 110.374 | 1.455 | 0.015 | 0.322 | no |
| sv | ml_direct_gbdt | frozen_iv | 8,724 | 113.206 | 1.645 | 0.005 | 0.137 | no |
| sv | ml_direct_gbdt | garch | 9,686 | 106.716 | 1.752 | 0.005 | 0.137 | no |
| sv | ml_resid_ridge | persistence_dist | 8,724 | 236.532 | 0.006 | 0.932 | 1.000 | no |
| sv | ml_resid_ridge | frozen_iv | 8,724 | 467.704 | 0.152 | 0.001 | 0.035 | yes |
| sv | ml_resid_ridge | garch | 8,416 | 256.617 | 0.279 | 0.00086 | 0.026 | yes |
| sv | ml_resid_gbdt | persistence_dist | 8,724 | 233.328 | -0.013 | 0.861 | 1.000 | no |
| sv | ml_resid_gbdt | frozen_iv | 8,724 | 565.716 | 0.134 | 0.001 | 0.039 | yes |
| sv | ml_resid_gbdt | garch | 8,416 | 269.402 | 0.256 | 0.002 | 0.042 | yes |
| sv | ml_state_ridge | persistence_dist | 8,704 | 154.503 | 0.013 | 0.942 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 8,704 | 169.601 | 0.162 | 0.330 | 1.000 | no |
| sv | ml_state_ridge | garch | 8,416 | 163.266 | 0.323 | 0.059 | 0.702 | no |
| sv | ml_ens | persistence_dist | 10,079 | 110.634 | 1.105 | 0.043 | 0.602 | no |
| sv | ml_ens | frozen_iv | 8,724 | 113.564 | 1.254 | 0.018 | 0.358 | no |
| sv | ml_ens | garch | 9,686 | 107.355 | 1.432 | 0.012 | 0.276 | no |
| sticky_strike | ml_direct_ridge | persistence_dist | 10,540 | 239.982 | 0.648 | 2.2e-05 | 0.00072 | yes |
| sticky_strike | ml_direct_ridge | frozen_iv | 9,469 | 248.568 | 0.853 | 7.4e-08 | 2.9e-06 | yes |
| sticky_strike | ml_direct_ridge | garch | 10,248 | 246.527 | 0.922 | 9.7e-09 | 3.9e-07 | yes |
| sticky_strike | ml_direct_quad | persistence_dist | 10,540 | 245.874 | 0.642 | 4.2e-07 | 1.5e-05 | yes |
| sticky_strike | ml_direct_quad | frozen_iv | 9,469 | 242.390 | 0.850 | 1.5e-09 | 6.1e-08 | yes |
| sticky_strike | ml_direct_quad | garch | 10,248 | 249.823 | 0.918 | 4.1e-11 | 1.7e-09 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 10,540 | 255.696 | 0.742 | 3.1e-05 | 0.00099 | yes |
| sticky_strike | ml_direct_gbdt | frozen_iv | 9,469 | 254.652 | 0.938 | 5.8e-07 | 2.1e-05 | yes |
| sticky_strike | ml_direct_gbdt | garch | 10,248 | 251.654 | 1.028 | 8.2e-08 | 3.1e-06 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 9,469 | 268.029 | 0.076 | 0.551 | 1.000 | no |
| sticky_strike | ml_resid_ridge | frozen_iv | 9,469 | 331.642 | 0.236 | 0.028 | 0.512 | no |
| sticky_strike | ml_resid_ridge | garch | 9,227 | 291.101 | 0.324 | 0.009 | 0.207 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 9,469 | 248.274 | 0.222 | 0.247 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | frozen_iv | 9,469 | 275.696 | 0.382 | 0.029 | 0.512 | no |
| sticky_strike | ml_resid_gbdt | garch | 9,227 | 253.427 | 0.479 | 0.012 | 0.276 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 9,458 | 159.607 | 0.096 | 0.573 | 1.000 | no |
| sticky_strike | ml_state_ridge | frozen_iv | 9,458 | 173.737 | 0.259 | 0.057 | 0.702 | no |
| sticky_strike | ml_state_ridge | garch | 9,227 | 167.772 | 0.332 | 0.021 | 0.391 | no |
| sticky_strike | ml_ens | persistence_dist | 10,540 | 251.482 | 0.616 | 0.00026 | 0.008 | yes |
| sticky_strike | ml_ens | frozen_iv | 9,469 | 253.572 | 0.815 | 4.3e-06 | 0.00014 | yes |
| sticky_strike | ml_ens | garch | 10,248 | 250.944 | 0.893 | 7e-07 | 2.5e-05 | yes |

### DGP `sv`, h = 5: 42,302 eligible targets, 39,669 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 42,302 | 42,302 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 42,302 | 42,302 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 42,302 | 39,977 | 0 | 2,325 | 0 | 0 | 0 | 0 | 0.945 |
| garch | 42,302 | 41,909 | 308 | 85 | 0 | 0 | 0 | 0 | 0.991 |
| g_lsc_boot | 42,302 | 42,280 | 0 | 22 | 0 | 0 | 0 | 0 | 0.999 |
| ml_direct_ridge | 42,302 | 42,302 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 42,302 | 42,302 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 42,302 | 42,302 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 42,302 | 42,302 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 42,302 | 42,302 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 42,302 | 39,977 | 0 | 2,325 | 0 | 0 | 0 | 0 | 0.945 |
| ml_resid_gbdt | 42,302 | 39,977 | 0 | 2,325 | 0 | 0 | 0 | 0 | 0.945 |
| ml_state_ridge | 42,302 | 39,957 | 0 | 2,345 | 0 | 0 | 0 | 0 | 0.945 |
| ml_ens | 42,302 | 42,302 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 42,302 | – | 19.687 | 47.676 | 0.075 | – | – | – | – |
| persistence_dist | 42,302 | 13.387 | 18.696 | 54.323 | 0.071 | 0.534 | 0.832 | 0.957 | 61.267 |
| frozen_iv | 39,977 | 12.875 | 17.199 | 52.289 | 0.076 | 0.494 | 0.837 | 0.969 | 71.379 |
| garch | 41,909 | 12.326 | 16.456 | 48.151 | 0.076 | 0.460 | 0.742 | 0.898 | 56.248 |
| g_lsc_boot | 42,280 | 12.861 | 17.302 | 52.956 | 0.076 | 0.552 | 0.865 | 0.976 | 74.431 |
| ml_direct_ridge | 42,302 | 13.955 | 17.507 | 45.437 | 0.067 | 0.506 | 0.745 | 0.881 | 70.157 |
| ml_direct_quad | 42,302 | 14.298 | 17.760 | 45.494 | 0.061 | 0.508 | 0.746 | 0.881 | 72.834 |
| ml_direct_gbdt | 42,302 | 15.128 | 18.915 | 48.104 | 0.066 | 0.507 | 0.731 | 0.862 | 73.558 |
| ml_direct_gbdt_c | 42,302 | 14.452 | 18.702 | 55.480 | 0.066 | 0.507 | 0.731 | 0.862 | 65.000 |
| ml_direct_gbdt_noscale | 42,302 | 15.025 | 20.229 | 49.796 | 0.061 | 0.473 | 0.784 | 0.935 | 53.733 |
| ml_resid_ridge | 39,977 | 13.146 | 17.350 | 56.167 | 0.078 | 0.535 | 0.864 | 0.977 | 78.643 |
| ml_resid_gbdt | 39,977 | 13.273 | 17.594 | 55.604 | 0.077 | 0.532 | 0.863 | 0.976 | 78.696 |
| ml_state_ridge | 39,957 | 13.015 | 17.526 | 48.691 | 0.077 | 0.487 | 0.764 | 0.912 | 62.140 |
| ml_ens | 42,302 | 14.697 | 18.846 | 47.981 | 0.068 | 0.509 | 0.751 | 0.896 | 72.830 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 39,669 | 12.924 | 17.266 | 52.477 |
| g_lsc_boot | 39,669 | 13.297 | 17.893 | 54.405 |
| garch | 39,669 | 12.767 | 17.030 | 49.435 |
| ml_direct_gbdt | 39,669 | 15.755 | 19.689 | 49.590 |
| ml_direct_gbdt_c | 39,669 | 15.040 | 19.463 | 57.208 |
| ml_direct_gbdt_noscale | 39,669 | 15.620 | 21.076 | 51.341 |
| ml_direct_quad | 39,669 | 14.886 | 18.478 | 46.897 |
| ml_direct_ridge | 39,669 | 14.524 | 18.218 | 46.840 |
| ml_ens | 39,669 | 15.305 | 19.629 | 49.464 |
| ml_resid_gbdt | 39,669 | 13.322 | 17.663 | 55.804 |
| ml_resid_ridge | 39,669 | 13.195 | 17.418 | 56.369 |
| ml_state_ridge | 39,669 | 13.062 | 17.591 | 48.853 |
| persistence | 39,669 | – | 20.558 | 49.160 |
| persistence_dist | 39,669 | 13.939 | 19.498 | 56.026 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 42,217 | 0.007 | 12.281 | 16.396 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 2,911 | 4,332 | 4,821 | 3,747 | 3,597 | 3,597 | 4,174 | 4,691 | 4,650 | 3,457 |
| g_lsc_boot | 2,644 | 4,316 | 5,350 | 4,439 | 4,657 | 4,651 | 4,514 | 4,597 | 4,196 | 2,916 |
| garch | 5,031 | 3,775 | 3,575 | 3,516 | 3,769 | 4,119 | 4,189 | 4,036 | 4,299 | 5,600 |
| ml_direct_gbdt | 5,752 | 2,858 | 3,210 | 3,359 | 4,391 | 5,523 | 4,741 | 3,433 | 3,503 | 5,532 |
| ml_direct_gbdt_c | 5,752 | 2,858 | 3,210 | 3,359 | 4,391 | 5,523 | 4,741 | 3,433 | 3,503 | 5,532 |
| ml_direct_gbdt_noscale | 4,409 | 4,400 | 4,260 | 3,593 | 4,085 | 4,080 | 4,251 | 4,169 | 4,472 | 4,583 |
| ml_direct_quad | 5,208 | 3,118 | 3,311 | 3,403 | 4,454 | 5,319 | 4,714 | 3,933 | 3,406 | 5,436 |
| ml_direct_ridge | 5,070 | 3,120 | 3,298 | 3,421 | 4,404 | 5,317 | 4,720 | 3,956 | 3,417 | 5,579 |
| ml_ens | 5,285 | 3,236 | 3,848 | 3,517 | 4,564 | 5,325 | 4,349 | 3,631 | 3,423 | 5,124 |
| ml_resid_gbdt | 2,292 | 4,227 | 4,693 | 3,947 | 4,325 | 4,396 | 4,352 | 4,214 | 4,507 | 3,024 |
| ml_resid_ridge | 2,292 | 4,199 | 4,746 | 3,958 | 4,337 | 4,482 | 4,343 | 4,223 | 4,388 | 3,009 |
| ml_state_ridge | 4,314 | 3,588 | 3,845 | 3,554 | 4,059 | 4,529 | 3,885 | 3,345 | 3,888 | 4,950 |
| persistence_dist | 3,309 | 4,050 | 4,609 | 4,490 | 4,629 | 4,637 | 4,414 | 4,284 | 4,226 | 3,654 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 4,338 | 8.110 | 7.957 | 7.756 | 8.104 | 8.941 | 9.246 | 9.663 | 9.057 | 8.293 | 8.053 | 8.044 | 8.015 | 9.379 |
| american_exdiv_in_horizon=False | 7,700 | 8.239 | 8.072 | 7.966 | 8.179 | 9.331 | 9.720 | 10.044 | 9.413 | 8.750 | 8.228 | 8.203 | 8.201 | 9.674 |
| american_exdiv_in_horizon=True | 716 | 9.723 | 9.614 | 9.403 | 9.685 | 10.313 | 10.231 | 10.679 | 10.526 | 10.154 | 9.622 | 9.565 | 10.303 | 10.423 |
| american_put | 4,078 | 8.637 | 8.464 | 8.441 | 8.523 | 9.919 | 10.314 | 10.561 | 9.987 | 9.483 | 8.659 | 8.612 | 8.769 | 10.120 |
| half_spread=tight | 5,792 | 9.028 | 8.831 | 8.718 | 8.940 | 10.164 | 10.542 | 10.854 | 10.159 | 9.539 | 9.012 | 8.980 | 9.030 | 10.468 |
| half_spread=wide | 33,877 | 14.778 | 13.624 | 13.460 | 14.041 | 15.269 | 15.629 | 16.593 | 15.874 | 16.660 | 13.910 | 14.065 | 13.751 | 16.132 |
| maturity=11-25d | 9,796 | 16.338 | 14.965 | 14.612 | 15.420 | 17.969 | 18.524 | 19.341 | 17.900 | 18.853 | 15.474 | 15.410 | 14.775 | 18.950 |
| maturity=<=10d | 2,323 | 24.056 | 21.671 | 21.156 | 23.313 | 26.140 | 26.824 | 26.425 | 25.343 | 30.451 | 21.939 | 21.877 | 24.141 | 26.038 |
| maturity=>25d | 27,550 | 12.233 | 11.461 | 11.404 | 11.697 | 12.319 | 12.586 | 13.580 | 13.154 | 13.220 | 11.647 | 11.859 | 11.519 | 13.104 |
| moneyness=atm | 33,102 | 15.385 | 14.362 | 14.165 | 14.665 | 15.904 | 16.249 | 17.265 | 16.539 | 17.176 | 14.676 | 14.822 | 14.369 | 16.792 |
| moneyness=near | 6,374 | 6.770 | 5.772 | 5.823 | 6.149 | 7.693 | 8.154 | 8.273 | 7.592 | 7.865 | 5.823 | 5.859 | 6.250 | 7.945 |
| moneyness=otm_far | 193 | 2.661 | 2.596 | 2.446 | 14.726 | 3.291 | 3.465 | 3.842 | 3.842 | 4.999 | 2.579 | 2.578 | 13.795 | 3.464 |
| regime=calm | 13,007 | 11.929 | 11.780 | 11.104 | 11.856 | 11.698 | 11.931 | 14.594 | 14.421 | 15.098 | 12.349 | 12.664 | 11.460 | 13.505 |
| regime=normal | 13,287 | 11.663 | 10.715 | 10.757 | 11.077 | 11.360 | 11.326 | 11.846 | 11.584 | 12.292 | 10.929 | 11.008 | 11.136 | 11.542 |
| regime=stressed | 13,375 | 18.154 | 16.231 | 16.382 | 16.902 | 20.415 | 21.297 | 20.767 | 19.075 | 19.434 | 16.268 | 16.261 | 16.534 | 20.796 |
| style=american | 8,416 | 8.365 | 8.203 | 8.088 | 8.307 | 9.415 | 9.764 | 10.098 | 9.508 | 8.869 | 8.347 | 8.319 | 8.380 | 9.738 |
| style=european | 31,253 | 15.440 | 14.195 | 14.027 | 14.640 | 15.899 | 16.266 | 17.278 | 16.529 | 17.438 | 14.500 | 14.670 | 14.323 | 16.805 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 4.720 | 840 |
| frozen_iv | 0.010 | 6,056 |
| garch | 43.960 | 8,135 |
| g_lsc_boot | 0.010 | 8,110 |
| ml_direct_ridge | 17.200 | 7,665 |
| ml_direct_quad | 19.800 | 1,283 |
| ml_direct_gbdt | 76.740 | 1,801 |
| ml_direct_gbdt_c | 75.220 | 1,817 |
| ml_direct_gbdt_noscale | 75.670 | 1,757 |
| ml_resid_ridge | 13.820 | 6,219 |
| ml_resid_gbdt | 193.280 | 8,633 |
| ml_state_ridge | 1.310 | 7,530 |
| ml_ens | 94.520 | 2,091 |
| (shared) training panel | 0.230 | – |
| (shared) American tables | – | 44,575 |

Secondary S2: ablations, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 42,302 | -0.256 | 0.666 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 42,302 | -0.532 | 0.054 |  |
| ml_direct_quad | ml_direct_ridge | 42,302 | 0.287 | 0.074 |  |
| ml_direct_gbdt | ml_direct_ridge | 42,302 | 1.046 | 0.015 |  |
| ml_ens | ml_direct_ridge | 42,302 | 0.624 | 0.021 |  |
| ml_ens | ml_direct_gbdt | 42,302 | -0.421 | 0.031 |  |
| ml_resid_gbdt | ml_resid_ridge | 39,977 | 0.073 | 0.162 |  |

Secondary S3: against the strongest G method, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 42,280 | 0.934 | 0.123 |  |
| ml_direct_quad | g_lsc_boot | 42,280 | 1.219 | 0.103 |  |
| ml_direct_gbdt | g_lsc_boot | 42,280 | 1.995 | 0.004 |  |
| ml_resid_ridge | g_lsc_boot | 39,957 | -0.018 | 0.848 |  |
| ml_resid_gbdt | g_lsc_boot | 39,957 | 0.056 | 0.597 |  |
| ml_state_ridge | g_lsc_boot | 39,957 | -0.118 | 0.614 |  |
| ml_ens | g_lsc_boot | 42,280 | 1.566 | 0.013 |  |

Secondary S4: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 42,302 | -1.450 | 3.9e-05 |  |
| ml_direct_quad | persistence | 42,302 | -1.211 | 0.001 |  |
| ml_direct_gbdt | persistence | 42,302 | -0.191 | 0.754 |  |
| ml_resid_ridge | persistence | 39,977 | -2.065 | 3.2e-14 |  |
| ml_resid_gbdt | persistence | 39,977 | -1.915 | 6.2e-12 |  |
| ml_state_ridge | persistence | 39,957 | -1.975 | 3.1e-06 |  |
| ml_ens | persistence | 42,302 | -0.328 | 0.517 |  |

### DGP `sticky_strike`, h = 5: 43,208 eligible targets, 40,922 common; 36 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 43,208 | 43,208 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 43,208 | 43,208 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 43,208 | 41,164 | 0 | 2,044 | 0 | 0 | 0 | 0 | 0.953 |
| garch | 43,208 | 42,916 | 242 | 50 | 0 | 0 | 0 | 0 | 0.993 |
| g_lsc_boot | 43,208 | 43,194 | 0 | 14 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_ridge | 43,208 | 43,208 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 43,208 | 43,208 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 43,208 | 43,208 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 43,208 | 43,208 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 43,208 | 43,208 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 43,208 | 41,164 | 0 | 2,044 | 0 | 0 | 0 | 0 | 0.953 |
| ml_resid_gbdt | 43,208 | 41,164 | 0 | 2,044 | 0 | 0 | 0 | 0 | 0.953 |
| ml_state_ridge | 43,208 | 41,153 | 0 | 2,055 | 0 | 0 | 0 | 0 | 0.952 |
| ml_ens | 43,208 | 43,208 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 43,208 | – | 19.382 | 48.463 | 0.081 | – | – | – | – |
| persistence_dist | 43,208 | 13.115 | 18.087 | 47.813 | 0.069 | 0.502 | 0.799 | 0.946 | 52.544 |
| frozen_iv | 41,164 | 12.052 | 16.174 | 43.829 | 0.076 | 0.465 | 0.763 | 0.907 | 53.410 |
| garch | 42,916 | 11.589 | 15.583 | 43.152 | 0.077 | 0.480 | 0.771 | 0.914 | 50.464 |
| g_lsc_boot | 43,194 | 11.685 | 15.822 | 44.908 | 0.081 | 0.509 | 0.810 | 0.942 | 59.067 |
| ml_direct_ridge | 43,208 | 13.724 | 17.935 | 47.406 | 0.071 | 0.479 | 0.714 | 0.851 | 59.974 |
| ml_direct_quad | 43,208 | 13.889 | 18.132 | 48.802 | 0.072 | 0.486 | 0.718 | 0.853 | 61.105 |
| ml_direct_gbdt | 43,208 | 13.839 | 18.158 | 49.501 | 0.072 | 0.487 | 0.720 | 0.859 | 60.771 |
| ml_direct_gbdt_c | 43,208 | 13.593 | 18.150 | 53.953 | 0.072 | 0.487 | 0.720 | 0.859 | 56.678 |
| ml_direct_gbdt_noscale | 43,208 | 14.072 | 18.817 | 47.688 | 0.070 | 0.497 | 0.789 | 0.940 | 51.273 |
| ml_resid_ridge | 41,164 | 12.410 | 16.754 | 52.042 | 0.073 | 0.509 | 0.799 | 0.935 | 63.053 |
| ml_resid_gbdt | 41,164 | 12.536 | 16.864 | 49.686 | 0.075 | 0.510 | 0.800 | 0.929 | 63.089 |
| ml_state_ridge | 41,153 | 12.417 | 16.725 | 45.149 | 0.066 | 0.480 | 0.767 | 0.910 | 60.778 |
| ml_ens | 43,208 | 13.544 | 17.790 | 47.828 | 0.072 | 0.489 | 0.728 | 0.870 | 60.412 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 40,922 | 12.088 | 16.223 | 43.949 |
| g_lsc_boot | 40,922 | 12.039 | 16.296 | 45.935 |
| garch | 40,922 | 11.984 | 16.110 | 44.162 |
| ml_direct_gbdt | 40,922 | 14.376 | 18.878 | 50.830 |
| ml_direct_gbdt_c | 40,922 | 14.117 | 18.870 | 55.403 |
| ml_direct_gbdt_noscale | 40,922 | 14.588 | 19.568 | 48.965 |
| ml_direct_quad | 40,922 | 14.433 | 18.851 | 50.113 |
| ml_direct_ridge | 40,922 | 14.255 | 18.642 | 48.678 |
| ml_ens | 40,922 | 14.066 | 18.488 | 49.110 |
| ml_resid_gbdt | 40,922 | 12.574 | 16.914 | 49.825 |
| ml_resid_ridge | 40,922 | 12.447 | 16.803 | 52.187 |
| ml_state_ridge | 40,922 | 12.451 | 16.769 | 45.267 |
| persistence | 40,922 | – | 20.178 | 49.764 |
| persistence_dist | 40,922 | 13.620 | 18.808 | 49.096 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 43,158 | 0.006 | 11.557 | 15.542 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 4,459 | 3,750 | 4,149 | 3,626 | 3,805 | 3,978 | 3,825 | 4,039 | 4,368 | 5,165 |
| g_lsc_boot | 3,679 | 4,042 | 4,902 | 4,043 | 4,376 | 4,572 | 4,607 | 4,208 | 4,393 | 4,372 |
| garch | 4,568 | 3,811 | 3,967 | 3,632 | 4,245 | 4,656 | 3,972 | 4,271 | 4,675 | 5,119 |
| ml_direct_gbdt | 6,032 | 3,616 | 3,561 | 3,369 | 4,565 | 5,605 | 4,198 | 3,157 | 3,176 | 5,929 |
| ml_direct_gbdt_c | 6,032 | 3,616 | 3,561 | 3,369 | 4,565 | 5,605 | 4,198 | 3,157 | 3,176 | 5,929 |
| ml_direct_gbdt_noscale | 4,469 | 4,261 | 4,312 | 3,876 | 4,495 | 4,939 | 4,065 | 4,174 | 4,175 | 4,442 |
| ml_direct_quad | 6,037 | 3,530 | 3,596 | 3,376 | 4,558 | 5,854 | 3,873 | 3,110 | 3,268 | 6,006 |
| ml_direct_ridge | 5,968 | 3,326 | 3,514 | 3,316 | 4,358 | 5,883 | 3,836 | 3,220 | 3,527 | 6,260 |
| ml_ens | 5,522 | 3,417 | 3,670 | 3,450 | 4,374 | 5,523 | 4,222 | 3,487 | 3,461 | 6,082 |
| ml_resid_gbdt | 3,762 | 4,035 | 4,402 | 3,948 | 4,178 | 4,380 | 4,053 | 4,190 | 3,872 | 4,344 |
| ml_resid_ridge | 3,873 | 3,917 | 4,499 | 3,929 | 4,140 | 4,326 | 4,054 | 4,205 | 3,949 | 4,272 |
| ml_state_ridge | 4,451 | 3,692 | 4,310 | 3,758 | 3,734 | 4,070 | 4,155 | 4,183 | 3,772 | 5,028 |
| persistence_dist | 4,248 | 4,114 | 4,285 | 3,874 | 4,224 | 4,857 | 4,480 | 4,461 | 4,394 | 4,271 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 5,016 | 6.953 | 6.895 | 6.805 | 6.993 | 7.824 | 7.715 | 7.690 | 7.615 | 7.409 | 7.150 | 7.356 | 7.250 | 7.625 |
| american_exdiv_in_horizon=False | 8,471 | 7.985 | 7.777 | 7.721 | 7.808 | 8.656 | 8.660 | 8.771 | 8.626 | 8.289 | 7.994 | 8.165 | 8.049 | 8.608 |
| american_exdiv_in_horizon=True | 756 | 8.416 | 8.391 | 8.171 | 8.445 | 9.545 | 9.399 | 9.361 | 9.246 | 8.995 | 8.501 | 8.694 | 8.587 | 9.392 |
| american_put | 4,211 | 9.291 | 8.937 | 8.892 | 8.894 | 9.807 | 9.917 | 10.164 | 9.942 | 9.463 | 9.091 | 9.222 | 9.097 | 9.920 |
| half_spread=tight | 5,809 | 8.736 | 8.419 | 8.345 | 8.431 | 9.519 | 9.540 | 9.626 | 9.414 | 9.062 | 8.722 | 8.967 | 8.760 | 9.449 |
| half_spread=wide | 35,113 | 14.428 | 12.695 | 12.586 | 12.636 | 15.039 | 15.242 | 15.161 | 14.896 | 15.502 | 13.064 | 13.171 | 13.062 | 14.830 |
| maturity=11-25d | 10,513 | 15.467 | 13.344 | 13.258 | 13.313 | 16.474 | 16.797 | 16.727 | 16.303 | 17.176 | 13.811 | 13.821 | 13.780 | 16.237 |
| maturity=<=10d | 2,550 | 23.089 | 19.668 | 19.099 | 20.581 | 27.939 | 28.685 | 28.506 | 27.869 | 29.372 | 19.651 | 19.741 | 20.383 | 27.756 |
| maturity=>25d | 27,859 | 12.057 | 10.920 | 10.852 | 10.776 | 12.166 | 12.236 | 12.195 | 12.034 | 12.258 | 11.273 | 11.448 | 11.224 | 11.994 |
| moneyness=atm | 33,828 | 14.587 | 13.155 | 13.038 | 13.036 | 15.414 | 15.610 | 15.554 | 15.277 | 15.710 | 13.498 | 13.652 | 13.467 | 15.220 |
| moneyness=near | 6,871 | 9.223 | 7.155 | 7.112 | 7.173 | 8.923 | 9.013 | 8.949 | 8.779 | 9.409 | 7.602 | 7.604 | 7.512 | 8.757 |
| moneyness=otm_far | 223 | 2.454 | 2.305 | 2.262 | 10.686 | 2.749 | 2.872 | 2.744 | 2.744 | 3.913 | 2.313 | 2.302 | 10.597 | 2.689 |
| regime=calm | 13,137 | 11.881 | 11.166 | 10.914 | 11.186 | 12.116 | 12.123 | 12.197 | 11.952 | 12.791 | 11.402 | 11.601 | 11.131 | 12.195 |
| regime=normal | 13,652 | 15.362 | 13.971 | 13.860 | 13.796 | 16.491 | 16.720 | 16.740 | 16.298 | 16.417 | 14.162 | 14.346 | 14.388 | 16.294 |
| regime=stressed | 14,133 | 13.555 | 11.126 | 11.167 | 11.134 | 14.084 | 14.370 | 14.117 | 14.024 | 14.492 | 11.763 | 11.767 | 11.807 | 13.654 |
| style=american | 9,227 | 8.020 | 7.827 | 7.758 | 7.860 | 8.729 | 8.720 | 8.819 | 8.677 | 8.346 | 8.036 | 8.208 | 8.093 | 8.672 |
| style=european | 31,695 | 15.251 | 13.328 | 13.215 | 13.255 | 15.864 | 16.096 | 15.993 | 15.701 | 16.405 | 13.732 | 13.845 | 13.720 | 15.637 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 1 |
| persistence_dist | 4.520 | 897 |
| frozen_iv | 0.010 | 6,610 |
| garch | 26.310 | 8,869 |
| g_lsc_boot | 0.010 | 8,726 |
| ml_direct_ridge | 17.190 | 8,380 |
| ml_direct_quad | 21.630 | 1,462 |
| ml_direct_gbdt | 85.160 | 1,806 |
| ml_direct_gbdt_c | 86.150 | 1,801 |
| ml_direct_gbdt_noscale | 86.110 | 1,737 |
| ml_resid_ridge | 14.530 | 6,823 |
| ml_resid_gbdt | 118.900 | 8,332 |
| ml_state_ridge | 1.390 | 8,216 |
| ml_ens | 103.020 | 1,939 |
| (shared) training panel | 0.260 | – |
| (shared) American tables | – | 40,160 |

Secondary S2: ablations, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 43,208 | 0.042 | 0.836 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 43,208 | -0.220 | 0.002 |  |
| ml_direct_quad | ml_direct_ridge | 43,208 | 0.115 | 0.070 |  |
| ml_direct_gbdt | ml_direct_ridge | 43,208 | 0.124 | 0.148 |  |
| ml_ens | ml_direct_ridge | 43,208 | -0.111 | 0.101 |  |
| ml_ens | ml_direct_gbdt | 43,208 | -0.235 | 1.4e-05 |  |
| ml_resid_gbdt | ml_resid_ridge | 41,164 | 0.116 | 0.207 |  |

Secondary S3: against the strongest G method, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 43,194 | 1.576 | 1.2e-13 |  |
| ml_direct_quad | g_lsc_boot | 43,194 | 1.690 | 4.7e-13 |  |
| ml_direct_gbdt | g_lsc_boot | 43,194 | 1.700 | 1.8e-13 |  |
| ml_resid_ridge | g_lsc_boot | 41,153 | 0.352 | 0.004 |  |
| ml_resid_gbdt | g_lsc_boot | 41,153 | 0.466 | 0.00074 |  |
| ml_state_ridge | g_lsc_boot | 41,153 | 0.344 | 0.094 |  |
| ml_ens | g_lsc_boot | 43,194 | 1.465 | 8.7e-12 |  |

Secondary S4: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 43,208 | -1.075 | 1.5e-08 |  |
| ml_direct_quad | persistence | 43,208 | -0.921 | 2.7e-07 |  |
| ml_direct_gbdt | persistence | 43,208 | -0.867 | 6.4e-10 |  |
| ml_resid_ridge | persistence | 41,164 | -2.265 | 2.8e-14 |  |
| ml_resid_gbdt | persistence | 41,164 | -2.150 | 1.3e-10 |  |
| ml_state_ridge | persistence | 41,153 | -2.265 | 9.8e-07 |  |
| ml_ens | persistence | 43,208 | -1.157 | 1.1e-13 |  |

## Horizon 20 (provisional)

Primary family (CRPS per half-spread, candidate minus benchmark; negative = candidate better; matched genuine targets; Holm over the whole family):

| DGP | candidate | benchmark | targets | dates | eff. dates | mean diff | p | p (Holm) | reject | note |
|---|---|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 6,328 | 169 | 42.423 | 0.513 | 0.824 | 1.000 | no |  |
| sv | ml_direct_ridge | frozen_iv | 6,181 | 169 | 42.970 | 2.379 | 0.252 | 1.000 | no |  |
| sv | ml_direct_ridge | garch | 6,262 | 169 | 44.432 | 5.058 | 0.021 | 0.569 | no |  |
| sv | ml_direct_quad | persistence_dist | 6,328 | 169 | 40.503 | 4.459 | 0.118 | 1.000 | no |  |
| sv | ml_direct_quad | frozen_iv | 6,181 | 169 | 44.687 | 6.426 | 0.012 | 0.339 | no |  |
| sv | ml_direct_quad | garch | 6,262 | 169 | 41.505 | 8.946 | 0.002 | 0.052 | no |  |
| sv | ml_direct_gbdt | persistence_dist | 6,328 | 169 | 39.257 | 3.959 | 0.252 | 1.000 | no |  |
| sv | ml_direct_gbdt | frozen_iv | 6,181 | 169 | 39.835 | 5.928 | 0.092 | 1.000 | no |  |
| sv | ml_direct_gbdt | garch | 6,262 | 169 | 38.558 | 8.338 | 0.021 | 0.569 | no |  |
| sv | ml_resid_ridge | persistence_dist | 6,181 | 169 | 84.742 | 25.412 | 0.114 | 1.000 | no |  |
| sv | ml_resid_ridge | frozen_iv | 6,181 | 169 | 90.926 | 27.338 | 0.075 | 1.000 | no |  |
| sv | ml_resid_ridge | garch | 6,127 | 169 | 79.696 | 31.235 | 0.061 | 1.000 | no |  |
| sv | ml_resid_gbdt | persistence_dist | 6,181 | 169 | 33.862 | 21.105 | 0.202 | 1.000 | no |  |
| sv | ml_resid_gbdt | frozen_iv | 6,181 | 169 | 34.673 | 23.031 | 0.144 | 1.000 | no |  |
| sv | ml_resid_gbdt | garch | 6,127 | 169 | 34.476 | 29.495 | 0.116 | 1.000 | no |  |
| sv | ml_state_ridge | persistence_dist | 6,181 | 169 | 37.256 | -2.133 | 0.532 | 1.000 | no |  |
| sv | ml_state_ridge | frozen_iv | 6,181 | 169 | 38.367 | -0.206 | 0.944 | 1.000 | no |  |
| sv | ml_state_ridge | garch | 6,127 | 169 | 38.912 | 1.978 | 0.507 | 1.000 | no |  |
| sv | ml_ens | persistence_dist | 6,328 | 169 | 42.597 | 3.261 | 0.282 | 1.000 | no |  |
| sv | ml_ens | frozen_iv | 6,181 | 169 | 42.087 | 5.226 | 0.099 | 1.000 | no |  |
| sv | ml_ens | garch | 6,262 | 169 | 42.225 | 7.786 | 0.012 | 0.339 | no |  |
| sticky_strike | ml_direct_ridge | persistence_dist | 6,521 | 169 | 47.238 | 18.246 | 0.002 | 0.052 | no |  |
| sticky_strike | ml_direct_ridge | frozen_iv | 6,387 | 169 | 56.490 | 23.088 | 1.2e-05 | 0.00041 | yes |  |
| sticky_strike | ml_direct_ridge | garch | 6,463 | 169 | 52.627 | 24.280 | 7.2e-06 | 0.00027 | yes |  |
| sticky_strike | ml_direct_quad | persistence_dist | 6,521 | 169 | 47.555 | 18.392 | 0.002 | 0.049 | yes |  |
| sticky_strike | ml_direct_quad | frozen_iv | 6,387 | 169 | 56.775 | 23.165 | 9.9e-06 | 0.00036 | yes |  |
| sticky_strike | ml_direct_quad | garch | 6,463 | 169 | 53.263 | 24.518 | 6.5e-06 | 0.00025 | yes |  |
| sticky_strike | ml_direct_gbdt | persistence_dist | 6,521 | 169 | 52.776 | 17.791 | 0.00021 | 0.007 | yes |  |
| sticky_strike | ml_direct_gbdt | frozen_iv | 6,387 | 169 | 63.768 | 22.623 | 5.7e-07 | 2.3e-05 | yes |  |
| sticky_strike | ml_direct_gbdt | garch | 6,463 | 169 | 60.649 | 24.106 | 1.1e-07 | 4.8e-06 | yes |  |
| sticky_strike | ml_resid_ridge | persistence_dist | 6,387 | 169 | 43.434 | -2.840 | 0.237 | 1.000 | no |  |
| sticky_strike | ml_resid_ridge | frozen_iv | 6,387 | 169 | 56.299 | 1.702 | 0.267 | 1.000 | no |  |
| sticky_strike | ml_resid_ridge | garch | 6,342 | 169 | 52.296 | 2.689 | 0.165 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | persistence_dist | 6,387 | 169 | 42.798 | -3.163 | 0.107 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | frozen_iv | 6,387 | 169 | 56.749 | 1.379 | 0.204 | 1.000 | no |  |
| sticky_strike | ml_resid_gbdt | garch | 6,342 | 169 | 49.488 | 2.377 | 0.095 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | persistence_dist | 6,383 | 169 | 36.906 | -3.664 | 0.238 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | frozen_iv | 6,383 | 169 | 42.972 | 0.873 | 0.706 | 1.000 | no |  |
| sticky_strike | ml_state_ridge | garch | 6,342 | 169 | 39.846 | 1.651 | 0.558 | 1.000 | no |  |
| sticky_strike | ml_ens | persistence_dist | 6,521 | 169 | 56.702 | 14.659 | 0.00037 | 0.012 | yes |  |
| sticky_strike | ml_ens | frozen_iv | 6,387 | 169 | 68.107 | 19.441 | 8.9e-07 | 3.5e-05 | yes |  |
| sticky_strike | ml_ens | garch | 6,463 | 169 | 64.923 | 20.755 | 1.2e-07 | 4.9e-06 | yes |  |

Secondary S7, **european** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 5,125 | 45.451 | -0.919 | 0.799 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 5,085 | 47.093 | 2.229 | 0.478 | 1.000 | no |
| sv | ml_direct_ridge | garch | 5,125 | 50.089 | 6.566 | 0.037 | 0.956 | no |
| sv | ml_direct_quad | persistence_dist | 5,125 | 43.438 | 5.094 | 0.236 | 1.000 | no |
| sv | ml_direct_quad | frozen_iv | 5,085 | 47.205 | 8.290 | 0.035 | 0.956 | no |
| sv | ml_direct_quad | garch | 5,125 | 45.953 | 12.579 | 0.002 | 0.074 | no |
| sv | ml_direct_gbdt | persistence_dist | 5,125 | 41.035 | 6.161 | 0.277 | 1.000 | no |
| sv | ml_direct_gbdt | frozen_iv | 5,085 | 41.867 | 9.441 | 0.103 | 1.000 | no |
| sv | ml_direct_gbdt | garch | 5,125 | 40.766 | 13.646 | 0.020 | 0.551 | no |
| sv | ml_resid_ridge | persistence_dist | 5,085 | 86.040 | 49.905 | 0.111 | 1.000 | no |
| sv | ml_resid_ridge | frozen_iv | 5,085 | 91.311 | 53.078 | 0.079 | 1.000 | no |
| sv | ml_resid_ridge | garch | 5,085 | 88.185 | 57.450 | 0.063 | 1.000 | no |
| sv | ml_resid_gbdt | persistence_dist | 5,085 | 33.973 | 41.906 | 0.196 | 1.000 | no |
| sv | ml_resid_gbdt | frozen_iv | 5,085 | 34.630 | 45.079 | 0.147 | 1.000 | no |
| sv | ml_resid_gbdt | garch | 5,085 | 34.274 | 49.451 | 0.119 | 1.000 | no |
| sv | ml_state_ridge | persistence_dist | 5,085 | 38.643 | -4.558 | 0.367 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 5,085 | 39.808 | -1.385 | 0.744 | 1.000 | no |
| sv | ml_state_ridge | garch | 5,085 | 40.097 | 2.988 | 0.478 | 1.000 | no |
| sv | ml_ens | persistence_dist | 5,125 | 46.075 | 4.925 | 0.329 | 1.000 | no |
| sv | ml_ens | frozen_iv | 5,085 | 46.089 | 8.215 | 0.118 | 1.000 | no |
| sv | ml_ens | garch | 5,125 | 46.118 | 12.410 | 0.015 | 0.432 | no |
| sticky_strike | ml_direct_ridge | persistence_dist | 5,247 | 47.658 | 27.960 | 0.002 | 0.052 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 5,191 | 58.000 | 37.372 | 2.3e-06 | 8.4e-05 | yes |
| sticky_strike | ml_direct_ridge | garch | 5,247 | 52.614 | 38.063 | 4.1e-06 | 0.00014 | yes |
| sticky_strike | ml_direct_quad | persistence_dist | 5,247 | 47.699 | 28.300 | 0.001 | 0.042 | yes |
| sticky_strike | ml_direct_quad | frozen_iv | 5,191 | 58.138 | 37.694 | 1.5e-06 | 5.8e-05 | yes |
| sticky_strike | ml_direct_quad | garch | 5,247 | 52.841 | 38.404 | 3.3e-06 | 0.00012 | yes |
| sticky_strike | ml_direct_gbdt | persistence_dist | 5,247 | 51.398 | 27.664 | 0.0003 | 0.010 | yes |
| sticky_strike | ml_direct_gbdt | frozen_iv | 5,191 | 62.049 | 37.075 | 2e-07 | 8e-06 | yes |
| sticky_strike | ml_direct_gbdt | garch | 5,247 | 57.244 | 37.768 | 1.7e-07 | 6.9e-06 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 5,191 | 46.135 | -6.300 | 0.112 | 1.000 | no |
| sticky_strike | ml_resid_ridge | frozen_iv | 5,191 | 56.473 | 2.920 | 0.294 | 1.000 | no |
| sticky_strike | ml_resid_ridge | garch | 5,191 | 51.699 | 3.845 | 0.250 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 5,191 | 46.233 | -6.577 | 0.036 | 0.956 | no |
| sticky_strike | ml_resid_gbdt | frozen_iv | 5,191 | 54.810 | 2.642 | 0.195 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | garch | 5,191 | 49.216 | 3.567 | 0.149 | 1.000 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 5,191 | 37.315 | -8.523 | 0.083 | 1.000 | no |
| sticky_strike | ml_state_ridge | frozen_iv | 5,191 | 42.739 | 0.696 | 0.854 | 1.000 | no |
| sticky_strike | ml_state_ridge | garch | 5,191 | 40.120 | 1.621 | 0.715 | 1.000 | no |
| sticky_strike | ml_ens | persistence_dist | 5,247 | 56.090 | 22.802 | 0.00046 | 0.015 | yes |
| sticky_strike | ml_ens | frozen_iv | 5,191 | 68.622 | 32.166 | 1.4e-07 | 5.7e-06 | yes |
| sticky_strike | ml_ens | garch | 5,247 | 62.575 | 32.906 | 1e-07 | 4.2e-06 | yes |

Secondary S7, **american** targets only (the same comparisons; Holm within this style's family):

| DGP | candidate | benchmark | targets | eff. dates | mean diff | p | p (Holm) | reject |
|---|---|---|---|---|---|---|---|---|
| sv | ml_direct_ridge | persistence_dist | 1,203 | 40.862 | 1.944 | 0.115 | 1.000 | no |
| sv | ml_direct_ridge | frozen_iv | 1,096 | 42.177 | 2.528 | 0.030 | 0.726 | no |
| sv | ml_direct_ridge | garch | 1,137 | 39.837 | 3.306 | 0.010 | 0.275 | no |
| sv | ml_direct_quad | persistence_dist | 1,203 | 37.263 | 3.824 | 0.032 | 0.738 | no |
| sv | ml_direct_quad | frozen_iv | 1,096 | 39.955 | 4.563 | 0.005 | 0.156 | no |
| sv | ml_direct_quad | garch | 1,137 | 36.404 | 5.068 | 0.006 | 0.174 | no |
| sv | ml_direct_gbdt | persistence_dist | 1,203 | 43.193 | 1.758 | 0.183 | 1.000 | no |
| sv | ml_direct_gbdt | frozen_iv | 1,096 | 45.591 | 2.414 | 0.064 | 1.000 | no |
| sv | ml_direct_gbdt | garch | 1,137 | 40.662 | 3.035 | 0.037 | 0.768 | no |
| sv | ml_resid_ridge | persistence_dist | 1,096 | 49.992 | 0.919 | 0.294 | 1.000 | no |
| sv | ml_resid_ridge | frozen_iv | 1,096 | 82.485 | 1.598 | 0.005 | 0.156 | no |
| sv | ml_resid_ridge | garch | 1,042 | 56.925 | 2.042 | 0.021 | 0.537 | no |
| sv | ml_resid_gbdt | persistence_dist | 1,096 | 44.687 | 0.304 | 0.720 | 1.000 | no |
| sv | ml_resid_gbdt | frozen_iv | 1,096 | 74.470 | 0.984 | 0.042 | 0.840 | no |
| sv | ml_resid_gbdt | garch | 1,042 | 48.922 | 1.399 | 0.084 | 1.000 | no |
| sv | ml_state_ridge | persistence_dist | 1,096 | 35.871 | 0.292 | 0.880 | 1.000 | no |
| sv | ml_state_ridge | frozen_iv | 1,096 | 36.496 | 0.972 | 0.580 | 1.000 | no |
| sv | ml_state_ridge | garch | 1,042 | 34.819 | 1.580 | 0.385 | 1.000 | no |
| sv | ml_ens | persistence_dist | 1,203 | 44.058 | 1.596 | 0.161 | 1.000 | no |
| sv | ml_ens | frozen_iv | 1,096 | 43.162 | 2.236 | 0.056 | 1.000 | no |
| sv | ml_ens | garch | 1,137 | 42.596 | 2.912 | 0.019 | 0.502 | no |
| sticky_strike | ml_direct_ridge | persistence_dist | 1,274 | 50.117 | 8.533 | 0.004 | 0.136 | no |
| sticky_strike | ml_direct_ridge | frozen_iv | 1,196 | 56.613 | 8.804 | 0.002 | 0.085 | no |
| sticky_strike | ml_direct_ridge | garch | 1,216 | 49.456 | 9.490 | 0.002 | 0.064 | no |
| sticky_strike | ml_direct_quad | persistence_dist | 1,274 | 49.272 | 8.483 | 0.005 | 0.158 | no |
| sticky_strike | ml_direct_quad | frozen_iv | 1,196 | 54.495 | 8.635 | 0.003 | 0.112 | no |
| sticky_strike | ml_direct_quad | garch | 1,216 | 48.343 | 9.441 | 0.002 | 0.085 | no |
| sticky_strike | ml_direct_gbdt | persistence_dist | 1,274 | 64.539 | 7.918 | 0.00033 | 0.013 | yes |
| sticky_strike | ml_direct_gbdt | frozen_iv | 1,196 | 75.085 | 8.172 | 0.00019 | 0.008 | yes |
| sticky_strike | ml_direct_gbdt | garch | 1,216 | 65.309 | 8.755 | 9.7e-05 | 0.004 | yes |
| sticky_strike | ml_resid_ridge | persistence_dist | 1,196 | 38.566 | 0.619 | 0.520 | 1.000 | no |
| sticky_strike | ml_resid_ridge | frozen_iv | 1,196 | 74.332 | 0.484 | 0.142 | 1.000 | no |
| sticky_strike | ml_resid_ridge | garch | 1,151 | 47.720 | 1.355 | 0.034 | 0.742 | no |
| sticky_strike | ml_resid_gbdt | persistence_dist | 1,196 | 37.730 | 0.250 | 0.784 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | frozen_iv | 1,196 | 130.269 | 0.115 | 0.509 | 1.000 | no |
| sticky_strike | ml_resid_gbdt | garch | 1,151 | 47.647 | 0.972 | 0.079 | 1.000 | no |
| sticky_strike | ml_state_ridge | persistence_dist | 1,192 | 39.020 | 0.958 | 0.479 | 1.000 | no |
| sticky_strike | ml_state_ridge | frozen_iv | 1,192 | 49.264 | 0.863 | 0.355 | 1.000 | no |
| sticky_strike | ml_state_ridge | garch | 1,151 | 41.696 | 1.632 | 0.147 | 1.000 | no |
| sticky_strike | ml_ens | persistence_dist | 1,274 | 66.453 | 6.515 | 0.00077 | 0.029 | yes |
| sticky_strike | ml_ens | frozen_iv | 1,196 | 73.194 | 6.716 | 0.001 | 0.037 | yes |
| sticky_strike | ml_ens | garch | 1,216 | 65.659 | 7.376 | 0.00024 | 0.010 | yes |

### DGP `sv`, h = 20: 6,328 eligible targets, 6,127 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,328 | 6,181 | 0 | 147 | 0 | 0 | 0 | 0 | 0.977 |
| garch | 6,328 | 6,262 | 54 | 12 | 0 | 0 | 0 | 0 | 0.990 |
| g_lsc_boot | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_ridge | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 6,328 | 6,181 | 0 | 147 | 0 | 0 | 0 | 0 | 0.977 |
| ml_resid_gbdt | 6,328 | 6,181 | 0 | 147 | 0 | 0 | 0 | 0 | 0.977 |
| ml_state_ridge | 6,328 | 6,181 | 0 | 147 | 0 | 0 | 0 | 0 | 0.977 |
| ml_ens | 6,328 | 6,328 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,328 | – | 71.418 | 194.254 | 0.035 | – | – | – | – |
| persistence_dist | 6,328 | 42.631 | 62.934 | 264.630 | 0.025 | 0.567 | 0.865 | 0.974 | 219.347 |
| frozen_iv | 6,181 | 40.431 | 50.905 | 236.555 | 0.023 | 0.588 | 0.904 | 0.990 | 280.347 |
| garch | 6,262 | 36.492 | 48.265 | 209.154 | 0.022 | 0.411 | 0.776 | 0.929 | 203.704 |
| g_lsc_boot | 6,328 | 42.490 | 54.989 | 247.691 | 0.027 | 0.592 | 0.896 | 0.987 | 292.366 |
| ml_direct_ridge | 6,328 | 42.273 | 49.934 | 161.906 | 0.020 | 0.488 | 0.759 | 0.867 | 238.352 |
| ml_direct_quad | 6,328 | 47.403 | 55.859 | 171.454 | 0.019 | 0.449 | 0.705 | 0.833 | 225.851 |
| ml_direct_gbdt | 6,328 | 47.935 | 55.596 | 172.880 | 0.021 | 0.465 | 0.711 | 0.841 | 226.909 |
| ml_direct_gbdt_c | 6,328 | 44.358 | 52.187 | 197.845 | 0.021 | 0.465 | 0.711 | 0.841 | 188.810 |
| ml_direct_gbdt_noscale | 6,328 | 46.956 | 69.298 | 205.042 | 0.020 | 0.487 | 0.801 | 0.944 | 194.513 |
| ml_resid_ridge | 6,181 | 83.632 | 72.784 | 1261.651 | 0.024 | 0.611 | 0.934 | 0.994 | 698.899 |
| ml_resid_gbdt | 6,181 | 75.409 | 62.210 | 1155.120 | 0.026 | 0.599 | 0.934 | 0.992 | 767.046 |
| ml_state_ridge | 6,181 | 39.718 | 49.943 | 200.907 | 0.029 | 0.462 | 0.680 | 0.798 | 185.000 |
| ml_ens | 6,328 | 46.724 | 58.248 | 207.305 | 0.024 | 0.480 | 0.781 | 0.929 | 236.514 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 6,127 | 40.621 | 51.124 | 237.561 |
| g_lsc_boot | 6,127 | 43.411 | 56.147 | 251.623 |
| garch | 6,127 | 37.044 | 48.963 | 211.402 |
| ml_direct_gbdt | 6,127 | 49.042 | 56.825 | 175.612 |
| ml_direct_gbdt_c | 6,127 | 45.357 | 53.306 | 200.982 |
| ml_direct_gbdt_noscale | 6,127 | 48.008 | 70.900 | 208.301 |
| ml_direct_quad | 6,127 | 48.420 | 56.988 | 174.132 |
| ml_direct_ridge | 6,127 | 43.166 | 50.920 | 164.433 |
| ml_ens | 6,127 | 47.794 | 59.549 | 210.576 |
| ml_resid_gbdt | 6,127 | 75.905 | 62.534 | 1160.191 |
| ml_resid_ridge | 6,127 | 84.201 | 73.191 | 1267.192 |
| ml_state_ridge | 6,127 | 39.925 | 50.183 | 201.764 |
| persistence | 6,127 | – | 73.145 | 197.327 |
| persistence_dist | 6,127 | 43.559 | 64.345 | 268.831 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,316 | 0.009 | 36.336 | 48.068 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 272 | 493 | 642 | 590 | 669 | 777 | 833 | 847 | 745 | 313 |
| g_lsc_boot | 364 | 540 | 655 | 615 | 766 | 849 | 738 | 834 | 696 | 271 |
| garch | 638 | 592 | 547 | 506 | 386 | 445 | 602 | 746 | 1,062 | 738 |
| ml_direct_gbdt | 958 | 415 | 392 | 355 | 493 | 764 | 795 | 677 | 625 | 854 |
| ml_direct_gbdt_c | 958 | 415 | 392 | 355 | 493 | 764 | 795 | 677 | 625 | 854 |
| ml_direct_gbdt_noscale | 518 | 614 | 655 | 594 | 600 | 610 | 648 | 631 | 743 | 715 |
| ml_direct_quad | 952 | 357 | 367 | 348 | 521 | 665 | 713 | 882 | 627 | 896 |
| ml_direct_ridge | 715 | 371 | 442 | 428 | 553 | 718 | 769 | 861 | 670 | 801 |
| ml_ens | 717 | 686 | 661 | 519 | 592 | 653 | 623 | 647 | 596 | 634 |
| ml_resid_gbdt | 216 | 518 | 715 | 625 | 689 | 827 | 788 | 926 | 705 | 172 |
| ml_resid_ridge | 215 | 492 | 746 | 705 | 662 | 823 | 822 | 874 | 664 | 178 |
| ml_state_ridge | 849 | 375 | 492 | 448 | 741 | 723 | 531 | 421 | 485 | 1,116 |
| persistence_dist | 458 | 584 | 701 | 659 | 753 | 767 | 684 | 749 | 599 | 374 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 555 | 19.294 | 17.736 | 17.660 | 18.481 | 20.002 | 21.394 | 21.284 | 20.199 | 18.520 | 18.588 | 18.002 | 18.722 | 21.155 |
| american_exdiv_in_horizon=False | 703 | 18.749 | 17.986 | 17.363 | 18.523 | 20.734 | 23.362 | 20.529 | 19.717 | 18.849 | 19.511 | 18.774 | 18.969 | 20.284 |
| american_exdiv_in_horizon=True | 339 | 19.509 | 18.567 | 18.618 | 19.085 | 22.727 | 22.685 | 22.437 | 21.603 | 19.273 | 20.485 | 19.854 | 20.754 | 22.809 |
| american_put | 487 | 18.657 | 18.675 | 17.898 | 18.963 | 22.956 | 25.134 | 20.997 | 20.480 | 19.520 | 21.241 | 20.405 | 20.493 | 21.048 |
| half_spread=tight | 641 | 17.914 | 17.736 | 17.003 | 18.278 | 20.665 | 22.852 | 20.780 | 19.627 | 18.453 | 19.709 | 18.857 | 19.034 | 20.621 |
| half_spread=wide | 5,486 | 46.556 | 43.295 | 39.386 | 46.347 | 45.796 | 51.408 | 52.345 | 48.364 | 51.461 | 91.736 | 82.571 | 42.366 | 50.969 |
| maturity=11-25d | 482 | 63.617 | 53.951 | 51.822 | 57.773 | 55.569 | 61.124 | 70.558 | 67.448 | 66.803 | 68.196 | 58.117 | 53.522 | 70.558 |
| maturity=>25d | 5,645 | 41.847 | 39.483 | 35.783 | 42.184 | 42.107 | 47.336 | 47.205 | 43.471 | 46.403 | 85.567 | 77.424 | 38.764 | 45.851 |
| moneyness=atm | 5,466 | 47.464 | 44.421 | 40.395 | 47.359 | 46.611 | 52.155 | 53.172 | 49.095 | 51.782 | 92.402 | 83.006 | 43.479 | 51.937 |
| moneyness=near | 661 | 11.266 | 9.194 | 9.336 | 10.758 | 14.680 | 17.535 | 14.891 | 14.453 | 16.797 | 16.380 | 17.193 | 10.534 | 13.535 |
| regime=calm | 2,040 | 32.578 | 36.631 | 29.532 | 36.782 | 37.517 | 44.220 | 43.801 | 42.004 | 44.260 | 137.526 | 127.777 | 32.099 | 38.362 |
| regime=normal | 2,016 | 44.951 | 41.292 | 37.396 | 43.234 | 41.951 | 44.009 | 40.407 | 36.236 | 43.824 | 48.562 | 52.948 | 42.595 | 42.484 |
| regime=stressed | 2,071 | 53.021 | 43.898 | 44.102 | 50.112 | 49.914 | 56.852 | 62.611 | 57.540 | 55.772 | 66.366 | 47.158 | 45.035 | 62.255 |
| style=american | 1,042 | 18.996 | 18.175 | 17.771 | 18.706 | 21.383 | 23.142 | 21.150 | 20.331 | 18.987 | 19.828 | 19.125 | 19.549 | 21.105 |
| style=european | 5,085 | 48.593 | 45.220 | 40.994 | 48.473 | 47.630 | 53.600 | 54.758 | 50.486 | 53.955 | 97.392 | 87.541 | 44.100 | 53.263 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 3.000 | 177 |
| frozen_iv | 0.010 | 1,163 |
| garch | 49.840 | 1,645 |
| g_lsc_boot | 0.010 | 1,497 |
| ml_direct_ridge | 14.830 | 1,552 |
| ml_direct_quad | 12.820 | 337 |
| ml_direct_gbdt | 47.560 | 446 |
| ml_direct_gbdt_c | 46.770 | 445 |
| ml_direct_gbdt_noscale | 47.510 | 416 |
| ml_resid_ridge | 8.290 | 1,209 |
| ml_resid_gbdt | 78.530 | 1,587 |
| ml_state_ridge | 1.250 | 1,398 |
| ml_ens | 52.950 | 509 |
| (shared) training panel | 0.240 | – |
| (shared) American tables | – | 53,552 |

Secondary S2: ablations, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 6,328 | -1.243 | 0.562 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 6,328 | -2.461 | 0.00051 |  |
| ml_direct_quad | ml_direct_ridge | 6,328 | 3.946 | 0.003 |  |
| ml_direct_gbdt | ml_direct_ridge | 6,328 | 3.447 | 0.206 |  |
| ml_ens | ml_direct_ridge | 6,328 | 2.748 | 0.260 |  |
| ml_ens | ml_direct_gbdt | 6,328 | -0.698 | 0.657 |  |
| ml_resid_gbdt | ml_resid_ridge | 6,181 | -4.307 | 6.4e-09 |  |

Secondary S3: against the strongest G method, DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 6,328 | 0.603 | 0.762 |  |
| ml_direct_quad | g_lsc_boot | 6,328 | 4.549 | 0.064 |  |
| ml_direct_gbdt | g_lsc_boot | 6,328 | 4.050 | 0.211 |  |
| ml_resid_ridge | g_lsc_boot | 6,181 | 25.467 | 0.100 |  |
| ml_resid_gbdt | g_lsc_boot | 6,181 | 21.160 | 0.185 |  |
| ml_state_ridge | g_lsc_boot | 6,181 | -2.078 | 0.481 |  |
| ml_ens | g_lsc_boot | 6,328 | 3.351 | 0.234 |  |

Secondary S4: point losses (absolute error of the median), DGP `sv` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 6,328 | -13.490 | 0.00038 |  |
| ml_direct_quad | persistence | 6,328 | -9.053 | 0.043 |  |
| ml_direct_gbdt | persistence | 6,328 | -10.134 | 0.028 |  |
| ml_resid_ridge | persistence | 6,181 | 1.498 | 0.871 |  |
| ml_resid_gbdt | persistence | 6,181 | -5.521 | 0.358 |  |
| ml_state_ridge | persistence | 6,181 | -14.775 | 0.002 |  |
| ml_ens | persistence | 6,328 | -8.068 | 0.075 |  |

### DGP `sticky_strike`, h = 20: 6,521 eligible targets, 6,342 common; 34 folds

Availability:

| method | eligible | genuine | fallback | missing_input | numerical | abstain | error | not_fitted | coverage (genuine) |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,521 | 6,521 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| persistence_dist | 6,521 | 6,521 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| frozen_iv | 6,521 | 6,387 | 0 | 134 | 0 | 0 | 0 | 0 | 0.979 |
| garch | 6,521 | 6,463 | 45 | 13 | 0 | 0 | 0 | 0 | 0.991 |
| g_lsc_boot | 6,521 | 6,515 | 0 | 6 | 0 | 0 | 0 | 0 | 0.999 |
| ml_direct_ridge | 6,521 | 6,521 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_quad | 6,521 | 6,521 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt | 6,521 | 6,521 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_c | 6,521 | 6,521 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_direct_gbdt_noscale | 6,521 | 6,521 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| ml_resid_ridge | 6,521 | 6,387 | 0 | 134 | 0 | 0 | 0 | 0 | 0.979 |
| ml_resid_gbdt | 6,521 | 6,387 | 0 | 134 | 0 | 0 | 0 | 0 | 0.979 |
| ml_state_ridge | 6,521 | 6,383 | 0 | 138 | 0 | 0 | 0 | 0 | 0.979 |
| ml_ens | 6,521 | 6,521 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 |

Performance on each method's own genuine forecasts (point losses for every method; probabilistic ones only for distributions):

| method | n | CRPS/hs | MAE/hs | RMSE/hs | inside quote | cov 50 | cov 80 | cov 95 | width 80/hs |
|---|---|---|---|---|---|---|---|---|---|
| persistence | 6,521 | – | 80.219 | 236.461 | 0.030 | – | – | – | – |
| persistence_dist | 6,521 | 45.253 | 67.426 | 224.325 | 0.025 | 0.430 | 0.729 | 0.919 | 163.354 |
| frozen_iv | 6,387 | 38.460 | 50.232 | 187.649 | 0.039 | 0.341 | 0.626 | 0.838 | 141.578 |
| garch | 6,463 | 36.905 | 48.733 | 200.481 | 0.035 | 0.463 | 0.727 | 0.902 | 171.111 |
| g_lsc_boot | 6,515 | 36.885 | 49.040 | 188.443 | 0.041 | 0.372 | 0.691 | 0.880 | 157.424 |
| ml_direct_ridge | 6,521 | 69.320 | 87.593 | 296.057 | 0.029 | 0.524 | 0.671 | 0.797 | 374.525 |
| ml_direct_quad | 6,521 | 69.600 | 88.332 | 305.688 | 0.029 | 0.542 | 0.689 | 0.802 | 375.811 |
| ml_direct_gbdt | 6,521 | 68.540 | 89.277 | 313.124 | 0.024 | 0.525 | 0.683 | 0.807 | 351.132 |
| ml_direct_gbdt_c | 6,521 | 62.351 | 87.261 | 382.410 | 0.024 | 0.525 | 0.683 | 0.807 | 278.296 |
| ml_direct_gbdt_noscale | 6,521 | 51.615 | 73.191 | 248.405 | 0.028 | 0.472 | 0.743 | 0.901 | 178.081 |
| ml_resid_ridge | 6,387 | 40.956 | 54.602 | 222.516 | 0.036 | 0.372 | 0.671 | 0.876 | 177.205 |
| ml_resid_gbdt | 6,387 | 40.655 | 53.787 | 218.024 | 0.035 | 0.373 | 0.666 | 0.873 | 176.192 |
| ml_state_ridge | 6,383 | 39.772 | 52.582 | 200.411 | 0.025 | 0.411 | 0.704 | 0.845 | 189.570 |
| ml_ens | 6,521 | 64.553 | 79.849 | 280.962 | 0.029 | 0.541 | 0.707 | 0.838 | 353.123 |

Common sample (every method genuine):

| method | n | CRPS/hs | MAE/hs | RMSE/hs |
|---|---|---|---|---|
| frozen_iv | 6,342 | 38.561 | 50.356 | 188.254 |
| g_lsc_boot | 6,342 | 37.571 | 49.947 | 190.922 |
| garch | 6,342 | 37.486 | 49.490 | 202.377 |
| ml_direct_gbdt | 6,342 | 70.056 | 91.295 | 317.447 |
| ml_direct_gbdt_c | 6,342 | 63.697 | 89.223 | 387.712 |
| ml_direct_gbdt_noscale | 6,342 | 52.694 | 74.788 | 251.791 |
| ml_direct_quad | 6,342 | 71.140 | 90.354 | 309.914 |
| ml_direct_ridge | 6,342 | 70.856 | 89.581 | 300.150 |
| ml_ens | 6,342 | 65.986 | 81.640 | 284.841 |
| ml_resid_gbdt | 6,342 | 40.783 | 53.945 | 218.749 |
| ml_resid_ridge | 6,342 | 41.085 | 54.765 | 223.258 |
| ml_state_ridge | 6,342 | 39.868 | 52.685 | 201.006 |
| persistence | 6,342 | – | 82.028 | 239.711 |
| persistence_dist | 6,342 | 46.203 | 68.881 | 227.397 |

With fallbacks included (never evidence for the model):

| method | n | fallback share | CRPS/hs | MAE/hs |
|---|---|---|---|---|
| garch | 6,508 | 0.007 | 36.812 | 48.624 |

PIT deciles (counts; uniform = calibrated):

| method | 0-10% | 10-20% | 20-30% | 30-40% | 40-50% | 50-60% | 60-70% | 70-80% | 80-90% | 90-100% |
|---|---|---|---|---|---|---|---|---|---|---|
| frozen_iv | 952 | 613 | 417 | 349 | 519 | 470 | 448 | 446 | 763 | 1,410 |
| g_lsc_boot | 750 | 786 | 449 | 397 | 555 | 527 | 495 | 509 | 816 | 1,231 |
| garch | 694 | 423 | 523 | 463 | 594 | 741 | 628 | 630 | 721 | 1,046 |
| ml_direct_gbdt | 982 | 363 | 483 | 578 | 965 | 1,069 | 459 | 267 | 285 | 1,070 |
| ml_direct_gbdt_c | 982 | 363 | 483 | 578 | 965 | 1,069 | 459 | 267 | 285 | 1,070 |
| ml_direct_gbdt_noscale | 830 | 596 | 646 | 678 | 669 | 644 | 567 | 485 | 583 | 823 |
| ml_direct_quad | 1,030 | 327 | 439 | 542 | 915 | 1,169 | 547 | 259 | 309 | 984 |
| ml_direct_ridge | 1,066 | 351 | 444 | 549 | 878 | 1,109 | 532 | 259 | 272 | 1,061 |
| ml_ens | 875 | 376 | 463 | 541 | 887 | 1,076 | 597 | 328 | 357 | 1,021 |
| ml_resid_gbdt | 920 | 607 | 469 | 413 | 486 | 526 | 453 | 533 | 798 | 1,182 |
| ml_resid_ridge | 921 | 627 | 489 | 364 | 528 | 526 | 452 | 476 | 848 | 1,156 |
| ml_state_ridge | 814 | 590 | 534 | 459 | 534 | 539 | 564 | 559 | 744 | 1,046 |
| persistence_dist | 725 | 633 | 587 | 570 | 507 | 561 | 602 | 590 | 728 | 1,018 |

CRPS/hs by stratum on the common sample:

| stratum | n | persistence_dist | frozen_iv | garch | g_lsc_boot | ml_direct_ridge | ml_direct_quad | ml_direct_gbdt | ml_direct_gbdt_c | ml_direct_gbdt_noscale | ml_resid_ridge | ml_resid_gbdt | ml_state_ridge | ml_ens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| american_call | 655 | 15.348 | 16.116 | 15.062 | 16.300 | 24.929 | 24.556 | 23.080 | 20.867 | 17.116 | 16.804 | 16.187 | 17.286 | 21.622 |
| american_exdiv_in_horizon=False | 775 | 18.276 | 18.129 | 17.267 | 18.068 | 28.777 | 28.565 | 27.760 | 25.026 | 19.414 | 18.565 | 18.354 | 19.466 | 26.197 |
| american_exdiv_in_horizon=True | 376 | 17.288 | 17.270 | 16.720 | 16.984 | 24.081 | 24.376 | 23.351 | 21.335 | 18.440 | 18.253 | 17.527 | 17.454 | 22.376 |
| american_put | 496 | 21.393 | 20.136 | 19.764 | 19.581 | 30.298 | 30.683 | 30.598 | 27.720 | 21.711 | 20.654 | 20.589 | 20.819 | 29.342 |
| half_spread=tight | 641 | 17.321 | 16.246 | 15.581 | 15.969 | 26.704 | 26.715 | 25.180 | 22.258 | 18.122 | 17.010 | 16.393 | 17.607 | 23.947 |
| half_spread=wide | 5,701 | 49.451 | 41.070 | 39.949 | 39.999 | 75.820 | 76.135 | 75.102 | 68.357 | 56.581 | 43.792 | 43.525 | 42.370 | 70.713 |
| maturity=11-25d | 531 | 60.385 | 48.649 | 48.929 | 49.019 | 123.221 | 126.729 | 116.774 | 96.470 | 74.096 | 47.600 | 46.887 | 50.711 | 109.970 |
| maturity=>25d | 5,811 | 44.907 | 37.639 | 36.440 | 36.525 | 66.070 | 66.060 | 65.787 | 60.703 | 50.739 | 40.490 | 40.225 | 38.877 | 61.967 |
| moneyness=atm | 5,606 | 49.873 | 42.145 | 40.988 | 41.015 | 77.357 | 77.719 | 76.443 | 69.515 | 57.364 | 44.673 | 44.491 | 43.436 | 72.037 |
| moneyness=near | 736 | 18.250 | 11.258 | 10.811 | 11.340 | 21.338 | 21.025 | 21.402 | 19.385 | 17.123 | 13.758 | 12.535 | 12.689 | 19.901 |
| regime=calm | 2,056 | 43.925 | 40.304 | 41.104 | 38.782 | 56.184 | 54.315 | 57.802 | 54.856 | 48.877 | 39.670 | 39.961 | 36.253 | 54.982 |
| regime=normal | 2,164 | 45.198 | 42.609 | 38.934 | 41.965 | 77.852 | 79.331 | 77.299 | 71.863 | 56.755 | 44.719 | 45.095 | 45.133 | 70.338 |
| regime=stressed | 2,122 | 49.435 | 32.745 | 32.505 | 31.916 | 77.936 | 79.087 | 74.541 | 63.937 | 52.251 | 38.751 | 37.181 | 38.001 | 72.211 |
| style=american | 1,151 | 17.953 | 17.848 | 17.088 | 17.714 | 27.243 | 27.196 | 26.320 | 23.820 | 19.096 | 18.463 | 18.084 | 18.808 | 24.949 |
| style=european | 5,191 | 52.467 | 43.154 | 42.009 | 41.974 | 80.526 | 80.883 | 79.753 | 72.539 | 60.144 | 46.101 | 45.816 | 44.537 | 75.085 |

Cost (fit seconds over all folds; forecast milliseconds over all origins; calibrations and per-day states are cached across horizons, so a one-off cost appears in the first horizon only):

| method | fit s | forecast ms |
|---|---|---|
| persistence | – | 0 |
| persistence_dist | 3.010 | 176 |
| frozen_iv | 0.010 | 1,143 |
| garch | 22.760 | 1,614 |
| g_lsc_boot | 0.010 | 1,461 |
| ml_direct_ridge | 12.610 | 1,528 |
| ml_direct_quad | 11.530 | 308 |
| ml_direct_gbdt | 48.380 | 438 |
| ml_direct_gbdt_c | 49.000 | 434 |
| ml_direct_gbdt_noscale | 45.570 | 421 |
| ml_resid_ridge | 7.660 | 1,176 |
| ml_resid_gbdt | 141.770 | 1,969 |
| ml_state_ridge | 1.100 | 1,386 |
| ml_ens | 53.560 | 484 |
| (shared) training panel | 0.210 | – |
| (shared) American tables | – | 43,663 |

Secondary S2: ablations, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_gbdt_noscale | ml_direct_gbdt | 6,521 | -13.108 | 0.003 |  |
| ml_direct_gbdt_c | ml_direct_gbdt | 6,521 | -4.644 | 0.016 |  |
| ml_direct_quad | ml_direct_ridge | 6,521 | 0.145 | 0.884 |  |
| ml_direct_gbdt | ml_direct_ridge | 6,521 | -0.455 | 0.851 |  |
| ml_ens | ml_direct_ridge | 6,521 | -3.588 | 0.110 |  |
| ml_ens | ml_direct_gbdt | 6,521 | -3.132 | 0.024 |  |
| ml_resid_gbdt | ml_resid_ridge | 6,387 | -0.323 | 0.764 |  |

Secondary S3: against the strongest G method, DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | g_lsc_boot | 6,515 | 23.507 | 9.6e-06 |  |
| ml_direct_quad | g_lsc_boot | 6,515 | 23.647 | 7.6e-06 |  |
| ml_direct_gbdt | g_lsc_boot | 6,515 | 23.086 | 5.5e-07 |  |
| ml_resid_ridge | g_lsc_boot | 6,383 | 2.385 | 0.090 |  |
| ml_resid_gbdt | g_lsc_boot | 6,383 | 2.038 | 0.036 |  |
| ml_state_ridge | g_lsc_boot | 6,383 | 1.539 | 0.474 |  |
| ml_ens | g_lsc_boot | 6,515 | 19.911 | 8.4e-07 |  |

Secondary S4: point losses (absolute error of the median), DGP `sticky_strike` (not in the family; unadjusted p):

| candidate | benchmark | targets | mean diff | p | note |
|---|---|---|---|---|---|
| ml_direct_ridge | persistence | 6,521 | 5.979 | 0.428 |  |
| ml_direct_quad | persistence | 6,521 | 6.394 | 0.406 |  |
| ml_direct_gbdt | persistence | 6,521 | 7.293 | 0.271 |  |
| ml_resid_ridge | persistence | 6,387 | -17.985 | 7.8e-06 |  |
| ml_resid_gbdt | persistence | 6,387 | -18.666 | 4.1e-08 |  |
| ml_state_ridge | persistence | 6,383 | -19.472 | 0.00018 |  |
| ml_ens | persistence | 6,521 | 0.214 | 0.964 |  |

## Early-exercise premium (synthetic counterfactuals; never targets)

