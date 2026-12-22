# ADR-0019: Research validation framework (Phase 2V)

Status: accepted (Phase 2V), pending review
Date: 2026-12-22

## Context

The handover requires the validation harness before any model is tuned (D14):
- chronological splits with purge, embargo and a single-use holdout;
- leakage tests L1–L9;
- date-level inference with HAC Diebold–Mariano, block bootstrap, Holm and power;
- pre-registration.

The research goal also requires comparing European and American forecasts later. Phase 2V
builds the framework on synthetic data only.

## Decisions

1. **Point-in-time store in `amopt.data.pit`.** Five timestamps per record; availability is
   publication time, or revision time for a correction; every access is logged. This extends
   ADR-0004's two clocks without changing them.
2. **Leakage controls audit what a pipeline used.** Pipelines return an audit trail (records
   used, adjustments applied, calibration window, preprocessing parameters and feature
   provenance). L1, L2 and L6 rerun the pipeline on modified stores; the other checks inspect
   the trail.
3. **Announced vs applied corporate actions.** An announcement is information once published.
   Its adjustment is applicable only from the effective date (`applicable_adjustments`).
4. **Separate evaluation tracks and price provenance.** Theoretical pricing, calibration fit,
   held-out pricing and future forecasting are never pooled. Neither are observed, synthetic
   and synthetic-counterfactual prices. Every result carries an exercise style, so the future
   European–American comparison is supported structurally.
5. **Governance**:
   - TOML pre-registration with a validator;
   - a hash-chained, append-only registry;
   - a holdout lock bound to the registered protocol hash, opened once, with every refusal
     logged;
   - a guard that serves holdout rows once, and only with the opening key.

   The external anchor against consistent rewriting is git.
6. **Adversarial evidence is part of the framework.** `pit_synthetic.LEAKS` lists every
   injected leak with the controls that must catch it. The leakage study requires detection at
   every origin where the leak is active, and no false alarms.

## Consequences

- Any real-data pipeline must expose the audit trail. A pipeline that bypasses the PIT view
  is caught by L1/L2 (when its output depends on the future) and by L5 (when it reads records
  not yet available).
- No forecasting model exists yet. Phase 2V adds no model and tunes nothing.
