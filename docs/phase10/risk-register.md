# Phase 10 risk register

| id | risk | severity | mitigation / status |
|---|---|---|---|
| R-10-01 | **Holdout leakage before approval** (a month at or after 2024-01 read by development code) | Critical | every development reader skips sealed months by NAME (`RealProtocol.sealed`; panel, quality report, supporting inputs up to the validation end); tests use unreadable placeholder files for holdout months |
| R-10-02 | **Partial 2025 coverage** (the download ends in 2025-08) | Medium | the holdout is 2024-01 to 2025-08 (20 months; the last may be partial), derived from file names; the planned sessions run to the month end and missing sessions are reported at the single opening, never filled |
| R-10-03 | **Unauthorized retuning between selection and the holdout** | Critical | `holdout_workflow`: the freeze manifest (models, hyperparameters, features, preprocessing, conventions, sample rules, tests, protocol, code, lock) is bound into the lock; any difference refuses the opening and is logged; synthetic end-to-end tests |
| R-10-04 | **Repeated holdout evaluation** | Critical | the lock opens once; the guard serves rows once; one result per holdout; tested |
| R-10-05 | **Interrupted long runs on the Mac** (panel hours; evaluation several hours per horizon) | Medium | the panel is checkpointed per month with a state chain; evaluation per fold under the run's binding; resumption logged; identical results tested |
| R-10-06 | **Memory on 16 GiB** | Medium | streaming panel build; calibration rows capped to the 6 nearest expiries per underlying (protocol v4, before any real result); the smoke step reports peak memory before the evaluation |
| R-10-07 | **Underpowered comparisons read as equality** | High | the MDE is reported per comparison; nothing is selected on an underpowered comparison; at least 250 effective dates required |
| R-10-08 | **Statistical versus economic significance** | High | selection needs Holm rejection AND an improvement of at least 0.25 half-spreads of CRPS |
| R-10-09 | **Liberal inference** (Phase 2V: Holm FWER 6.1%, DM size about 0.07 at h = 1) | Medium | stated in every report; the economic threshold, stability across years and calibration all enter the selection |
| R-10-10 | **Fit mistaken for forecasting skill** | High | pricing and forecasting acceptance are separate tracks; only out-of-sample t + h forecasts count |
| R-10-11 | **Code changed between registration and evaluation** | Medium | the binding refuses the run; register a new experiment id after any code change (documented in the Mac commands) |
| R-10-12 | **No public data licence for the platform** | High for the product | WRDS is research only; the platform specification requires a provider with display rights; nothing is deployed |
| R-10-13 | **Calibration-row cap changes the surface inputs** | Low | decided before any real result, recorded in protocol v4; synthetic markets unaffected (they carry their own masks) |
