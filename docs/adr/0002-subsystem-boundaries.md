# ADR-0002: Six subsystems with enforced, acyclic import boundaries

**Status:** Accepted (Phase 0) · **Date:** 2026-12-21

**Context.** The pricing engine must work independently of data vendors, historical data, frontends and the trading engine; forecasting must not grade itself; the holdout must stay locked.

**Decision.** Subsystems `data`, `pricing`, `volsurface`/`calibration`, `forecasting`, `validation` and `integration`, plus a dependency-free `core`. The allowed import graph (docs/phase0/05-architecture.md) is enforced by `tests/integration/test_layering.py`, which also forbids `pricing` from importing QuantLib, pandas/polars/duckdb, HTTP clients, FastAPI, yfinance or WRDS. Any API or frontend is a separate top-level package.

**Consequences.** + Pricing functions are pure and testable in isolation; cycles are caught in CI. − Pipelines that combine data and pricing must live in a higher layer (`volsurface`, `validation`), not in adapters.
