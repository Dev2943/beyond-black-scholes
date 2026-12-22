# Phase 2V-D — statistical inference: implementation and size/power validation

Module: `amopt.validation.inference`. All simulations are **synthetic**.

## Procedures

- **Date-level aggregation** (`date_level`). Losses are averaged equally within each
  (date, underlying) chain, then across underlyings. The result is invariant to row order and
  to chain size (tested).
- **Diebold–Mariano** (`dm_test`), on the date-level differential:
  - HAC long-run variance, lag ≥ h − 1 (a smaller lag is refused);
  - the Harvey–Leybourne–Newbold correction with a t_{n−1} reference;
  - one- or two-sided alternatives;
  - **default: truncated (rectangular) kernel at lag h − 1** (automatic lag for h = 1), with a
    Bartlett fallback if the estimate is not positive (reported as `fallback`). Bartlett is
    available.
- **Block bootstrap**: circular moving blocks over **dates**. Every resampled date brings all
  of its contracts, so cross-sectional dependence is preserved (`bootstrap_panel_mean`).
  **Default block max(3h, 5)** (`default_block`).
- **Holm** step-down correction (`holm`).
- **Power**:
  - `mde` = (z_{1−α′/2} + z_{1−β}) √(LRV/N), with α′ = α/family (conservative Bonferroni
    bound for Holm's first step);
  - `required_dates`, its inverse;
  - `simulated_power`: block-resample the development differential, re-centre it, inject the
    effect and measure the rejection rate (the handover's confirmation step).

## Simulation design

Fixed in `configs/phase2v/inference_study.toml` before any run.

- Panels of T = 500 dates, with 20–200 contracts per date drawn afresh each date (changing
  chain sizes).
- Differential d_{t,i} = δ + f_t + e_{t,i}:
  - f_t = Σ_{k<h} u_{t−k} / √h, an overlapping h-day common factor shared by every contract
    on a date;
  - e iid with σ = 3.
- The true date-level long-run variance is known in closed form (h σ_c² + σ_e² E[1/N_t]),
  so the MDE can be checked against theory.

## Results

### v1: the handover's minimums

Bartlett lag max(h − 1, auto), block max(h, 5); seed 20261222; `data/inference_study_v1.txt`.

| h | naive contract-level t | date-level t, no HAC | DM-HAC | block bootstrap |
|---|---|---|---|---|
| 1 | 0.603 | 0.052 | 0.053 | 0.048 |
| 5 | 0.801 | 0.370 | **0.091** | **0.100** |
| 20 | 0.902 | 0.664 | 0.118 | 0.145 |

Size under H0 (nominal 0.05). The Monte Carlo s.e. is 0.005, or 0.011 for the bootstrap.

- Size acceptance (DM-HAC and bootstrap in [0.03, 0.075] for h ∈ {1, 5}): **FAIL**.
- Holm FWER over 4 correlated tests: 0.122. **FAIL** (unadjusted: 0.289).
- Bootstrap 95% CI coverage: 0.876.
- Power at the MDE: 0.78–0.88 (it "passes", but it is inflated by the over-rejection).

Two findings:

1. **Treating options as independent observations is badly wrong.** The naive contract-level
   test rejects a true null 60–90% of the time, and a date-level test that ignores overlap
   rejects 37% (h = 5) and 66% (h = 20). This is the failure the framework exists to prevent.
2. **The handover's minimums are necessary but not sufficient.** Bartlett weights
   1 − k/(L + 1) at L ≈ h − 1 under-state the long-run variance of an MA(h − 1) differential.
   The expected estimate is about 3.7 against a true 5 at h = 5, which inflates size to 0.09.
   Blocks of length h cut the dependence at every block boundary.

### v2: candidate policies

Post hoc and labelled as such. Config `inference_policy_v2.toml`, committed before the run;
new seed 1001; `data/inference_policy_v2.txt`.

| DM policy | h = 1 | h = 5 | h = 20 |
|---|---|---|---|
| Bartlett, v1 lag | 0.048 | 0.087 | 0.113 |
| Bartlett, lag max(v1, 2h) | 0.048 | 0.069 | 0.091 |
| Bartlett, lag max(v1, 3h) | 0.048 | 0.068 | 0.097 |
| **truncated kernel, lag h − 1** | 0.052 | **0.051** | **0.062** |

| bootstrap block | h = 1 | h = 5 | h = 20 |
|---|---|---|---|
| max(h, 5) | 0.052 | 0.110 | 0.140 |
| max(2h, 5) | 0.052 | 0.083 | 0.105 |
| **max(3h, 5)** | 0.052 | **0.070** | 0.113 |

The rule fixed in advance (minimise the worst |size − 0.05| over h ∈ {1, 5}) selects the
truncated kernel, Diebold and Mariano's original lag-(h − 1) proposal, and blocks of 3h.

### v3: confirmation of the selected policy

Fresh seed 3003, v1's full design and acceptance. Config `inference_confirm_v3.toml`; the
policy was filled in before the run. Output in `data/inference_confirm_v3.txt`.

| h | DM-HAC | bootstrap | power at MDE (0.5× / 1× / 1.5× / 2×) |
|---|---|---|---|
| 1 | 0.068 | 0.058 | 0.29 / 0.81 / 0.98 / 1.00 |
| 5 | **0.055** | **0.055** | 0.28 / **0.81** / 0.98 / 1.00 |
| 20 | 0.067 | 0.102 | 0.29 / 0.79 / 0.99 / 1.00 |

- Size acceptance: **PASS**. Power acceptance: **PASS**. Power at the MDE is now 0.79–0.81,
  matching the formula's 0.80.
- Simulated-power confirmation on one development series: 0.816 at the estimated MDE.
- **Holm FWER: 0.061, against the acceptance bound 0.05 + 2 s.e. = 0.0597, so a marginal
  FAIL.** The unadjusted FWER is 0.173, and both true effects are rejected 72% of the time.
  Holm controls FWER only if each test has its nominal size. The component DM tests run at
  about 0.055, and that excess carries through.
- Bootstrap CI coverage: **0.926** (nominal 0.95).
- At h = 20 the bootstrap still over-rejects (0.102). With 500 dates there are only 25
  non-overlapping 20-day windows.
- At h = 1 the truncated policy uses the automatic lag of 5, which gives 0.068 (inside the band
  but elevated). The plain date-level t-test, i.e. lag 0, gives 0.058.

Procedural notes, recorded rather than hidden:

- Two runs were made by mistake as "v3" before the policy fill had actually been written.
  Commits 9727919 and d2b040c state otherwise. The correction is commit b3cda49 (the real
  fill, made before the v3 run) and the config comment.
- Those runs used the v1 policy on seed 3003. Their outputs are identical, which confirms the
  study is deterministic, and are kept as `data/inference_v1policy_seed3003.txt`, an
  out-of-sample replication of the v1 failure (DM 0.089 at h = 5).

## Consequences

1. **Library defaults** are set to exactly the confirmed policy: the truncated kernel at lag
   h − 1, and bootstrap blocks of max(3h, 5). The registration validator requires these, or an
   explicit justification for Bartlett.
2. **The 20-day horizon needs more data.** With T = 500, h = 20 inference is only roughly
   valid (DM 0.067; bootstrap 0.10). The empirical study should use at least 5 years of daily
   dates (the handover's preference), or prefer the DM test over the bootstrap at h = 20.
3. **Holm with slightly oversized components.** For the primary family, either accept that the
   realised FWER is about 0.06 at this sample size, or tighten it by using the date-level t-test
   (lag 0) at h = 1 and a longer sample. This is a decision for the real-data protocol.
4. **The MDE formula is accurate** once the long-run variance is right. It should be used for
   the empirical sample-size decision, with the development-period LRV estimated by the
   confirmed kernel.

## Review 2 decisions (review of PR #5 at 313e6cb)

**The procedure is not validated at 5%, and the failed study is kept as it is.** Exact 95%
(Clopper–Pearson) intervals for the estimated rejection rates in v3:

| quantity | estimate | 95% interval | conclusion |
|---|---|---|---|
| Holm FWER (4 correlated tests, h = 5) | 122/2000 = 0.061 | [0.051, 0.072] | **above 0.05** (the interval excludes 0.05): not a validated 5% family procedure |
| Holm FWER, v1 policy | 244/2000 = 0.122 | [0.108, 0.137] | failed |
| DM size, h = 5 | 110/2000 = 0.055 | [0.045, 0.066] | consistent with 0.05 |
| DM size, h = 1 (truncated kernel, automatic lag 5) | 136/2000 = 0.068 | [0.057, 0.080] | **above 0.05**; see below |
| DM size, h = 20 | 134/2000 = 0.067 | [0.056, 0.079] | above 0.05: provisional |
| bootstrap size, h = 5 | 22/400 = 0.055 | [0.035, 0.082] | consistent with 0.05, but wide |
| bootstrap size, h = 20 | 41/400 = 0.102 | [0.075, 0.137] | failed |
| bootstrap 95% CI coverage, h = 5 | 926/1000 = 0.926 | [0.908, 0.942] | **below 0.95**: an acknowledged limitation |

**h = 1 correction.** In v2/v3 the "lag h − 1" policy used the automatic lag (5) at h = 1. That
was my deviation from the stated rule. The literal rule at h = 1 is lag 0, which is the
date-level t-test already measured on two seeds: 0.052 (v1, seed 20261222) and 0.058 (v3, seed
3003; interval [0.048, 0.069]). The library default is now lag h − 1 for every h, so lag 0 at
h = 1. This is a correction to match the stated rule, backed by existing measurements; no new
simulation was run.

Research decisions (per the review):

1. **1-day and 5-day horizons are the primary research priority.**
2. **20-day inference is provisional**: DM size 0.067 [0.056, 0.079], bootstrap 0.10.
3. **Bootstrap coverage of 92.6% is an acknowledged limitation.** Bootstrap intervals are
   reported as approximate.
4. **Holm at 6.1% is not accepted as a validated 5% procedure.** Any multiple-testing claim on
   real data must come with the procedure re-validated on that data's own development-period
   loss differentials (block-resampled), at the real sample size.
5. **Sample size.** Five or more years of history is the planning target, especially for
   20-day forecasts. The required effective evaluation sample is computed from development-
   period dependence and power (`inference.mde`, `required_dates`, with the LRV estimated by the
   confirmed kernel). Five calendar years alone is not a guarantee.
6. **No claim of statistically validated superiority is made from synthetic experiments.**
7. No further simulation tuning: the inference procedure is re-validated once real development
   data exists (R-2V-04).
