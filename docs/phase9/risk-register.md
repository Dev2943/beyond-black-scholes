# Phase 9 risk register

| id | risk | severity | mitigation / status |
|---|---|---|---|
| R-9-01 | **Synthetic worlds are not markets.** ML may learn the generators' structure (e.g. the sticky-strike rule) and win for reasons that do not exist in data | High if read as a real-world result | results are read as "does the method discriminate and at what cost"; promotion on synthetic data is necessary, never sufficient (S9) |
| R-9-02 | **Overfitting through researcher degrees of freedom** (features, learners, hyperparameters) | High | everything fixed in code and registered before the seed-29 markets existed; nested inner validation inside each fold; no post-hoc variants; the dry run prints no performance |
| R-9-03 | **Serial dependence:** overlapping h-day targets make inner validation optimistic and residual pools too narrow | Medium | an embargo of h between inner-training and validation; calibration (PIT, coverage) is reported and enters the promotion rule |
| R-9-04 | **Direct price models violate bounds** (negative prices, puts above K) | Medium | violations counted, never clipped silently; the constrained variant is registered and ablated; the repricing architectures enforce bounds through the engines |
| R-9-05 | **Feature availability on real data differs** (volume and open interest exist; vendor fields tempt) | Medium | the feature registry declares source and availability; vendor IV and Greeks never enter (L9); open interest only with an earlier as-of date (L3); an audit runs in every registered run |
| R-9-06 | **Own GBDT implementation** instead of a library | Medium | about 150 lines; unit tests (nonlinear recovery, determinism, early stopping on noise); no new dependency. A library implementation would need a justified dependency |
| R-9-07 | **The state model needs a finite LSC state at s and s + h;** days without one are dropped | Low to Medium | counted (`state_rows`); the minimum of 120 rows per underlying is registered |
| R-9-08 | **No public data feed:** WRDS / OptionMetrics is licensed for research only | High for the product | product-notes; no public forecast before a licensed feed |
| R-9-09 | **Real-data compute on a 16 GiB Mac** | Medium | features cached per day; GBDT bins as uint8; estimates in `real-data.md`; the smoke step measures peak memory before a full run |
| R-9-10 | **Neural networks not tested** | Low (a decision) | justified in specification §4; revisited only on the recorded condition |
| R-9-11 | **Unread sources** (S9-2..S9-8) | Medium | no claim rests on them; verification tasks in `sources.md` |
| R-9-12 | **Ensemble members are inner-training fits** (not refitted on all training rows) | Low | keeps the weights honest; documented in the specification |
| R-9-13 | **No ML method promoted on synthetic data** | – (a finding) | reported as such; the platform keeps the benchmark forecasts; new candidates need new registrations, never re-tuning on EXP-9 |
