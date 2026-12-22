# ADR-0017: Validation harness, synthetic generator and regression baselines (Phase 2)

Status: accepted (Phase 2), pending user approval
Date: 2026-12-21

## Decision

1. **Harness** (`amopt.validation.harness`). This is one place where every engine prices the
   same `VanillaContract` and `MarketState`.
   - Engines declare their capabilities. The harness compares each declaration with the
     engine's own UNSUPPORTED status and counts mismatches.
   - References carry a method family. An engine is scored against a reference from a
     *different* family; otherwise the result is labelled self-consistency and excluded from
     validation statistics.
   - The reference uncertainty is the difference between two independent reference methods.
     It enters the tolerance as 2 u_ref.
   - Tolerances are scale-aware, tol = max(a K/100, b V) + 2 u_ref, with fixed per-quantity
     targets and no per-case tuning. The closed form is scored against 64 ε × condition scale.
   - Discretisation error (lattices, PDE), model approximation error (BAW) and floating-point
     error (closed form) are reported separately.
   - Runtime and peak traced memory are recorded, report-only.
2. **Synthetic generator** (`amopt.validation.synthetic`). It is seeded (PCG64), with a fixed
   number of draws per quote.
   - It generates risk-neutral pricing scenarios only. Forecasting scenarios do not exist, and
     the purpose enum has one member.
   - Every record is labelled synthetic and "NOT market data".
   - Every truth carries a primary method, an independent secondary method where one exists,
     and their difference. `reference_for` never returns a same-family truth without flagging
     it.
   - Quote defects (missing, stale, crossed, negative bid, below the no-arbitrage bound,
     non-finite) carry ground-truth labels. A separately written `screen_quote` makes detection
     measurable; staleness is mostly undetectable from a single quote, and this is documented.
3. **Regression baselines** (`amopt.validation.regression`, `benchmarks/baselines/phase2.json`).
   - Stored per (engine, case): value, Greeks, status, deterministic work counters, and the
     error against an independent reference.
   - Tests cover pricing (1e-10 relative), Greeks (1e-8), accuracy (≤ 1.5× the stored error),
     work counters (exact), the `uv.lock` hash and a seeded synthetic-chain hash (floats
     rounded to 1e-9 absolute). Significant-digit rounding was tried first and failed on CI:
     noise-level fields (~1e-14) differ in their leading digits between machines (baseline
     revision 2).
   - Wall-clock time is never gated: no universal threshold survives different hardware, so
     the deterministic work counters stand in for it.
   - Regeneration goes through a script that bumps the revision, records a reason, and refuses
     accuracy regressions unless they are explicitly allowed and recorded.
4. **Plots** are hand-written SVG (`scripts/phase2/_svgplot.py`). matplotlib was not added,
   because CI installs every dependency group and static report figures did not justify a new
   locked dependency.

## Consequences

Agreement between an engine and its own method family can no longer pass as validation. A
benchmark, baseline or tolerance can change only through a recorded, reviewed step.
