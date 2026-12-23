# Phase 9 product notes: what a small forecasting MVP needs (no frontend yet)

The objective is a free public platform where American and European options are both
first-class products, optimized for accuracy, reliability, calibration and response time.
Phase 9 builds no frontend. This page records what an MVP needs **after** real-data
validation, and what Phase 9 adds to that picture.

## What may be served

Only methods that pass, in this order:
1. the registered synthetic promotion rule (S9);
2. a registered real-data experiment on the validation period (`real-data.md`);
3. the Phase 10 sealed holdout (2024–2025), opened once with the owner's approval.

**Until a method passes all three, the platform forecast is a benchmark:**
- probabilistic persistence, or frozen IV repriced by the validated engines;
- GARCH-driven scenarios only if they pass the same real-data gates.

A method that fails at any stage is reported as failed, not tuned until it passes.

## MVP components

| component | requirement | status |
|---|---|---|
| contract selection | the registered universe rules (expiry window, OTM strikes, spread); American and European contracts side by side | implemented for research (`real_data.prepare_panel`) |
| inputs at the origin | quote snapshot, spot, zero curve, declared and forecast dividends; availability timestamps checked | implemented (PR #11 corrections) |
| forecast | predictive distribution of the mid at t + h (quantiles 5/25/50/75/95) per contract, with a status (genuine, fallback, missing input, numerical, abstain) | the research interface already returns this |
| calibration display | rolling PIT and 80% coverage per style, published with every forecast family | computed by the evaluator; not yet served |
| failure behaviour | never a silent fallback: a forecast that cannot be made is shown as unavailable with its status | the status discipline exists end to end |
| latency | precomputed nightly after publication (next session's open); a request is a lookup, not a fit | Phase 8 product notes; ML inference adds milliseconds per origin (`studies.md`, cost) |
| data licence | WRDS / OptionMetrics is a research source and **not** a platform feed; a licensed live or end-of-day feed is needed before any public forecast | open (R-9-08) |
| monitoring | daily leakage audit of the production pipeline (L1/L2 on yesterday's run), drift of calibration, share of unavailable forecasts | not built |

## What Phase 9 adds

- **Cost:** ridge models fit in well under a second per fold, and GBDT in seconds. A nightly
  refit is cheap; serving is a matrix product or a few hundred tree traversals per contract.
- **Interpretability:** ridge coefficients and GBDT split counts are recorded per fold, so a
  served ML forecast could show its main drivers.
- **Constraints:** direct price models can produce negative prices or a put above its bound.
  Shown forecasts would need the registered projection, labelled as such, or a repricing
  architecture (residual or state) whose engine enforces the bounds.
- **Selection:** ensemble weights are chosen on validation data. In production they would
  be refitted on the same schedule, never chosen on recent live errors without
  registration.
