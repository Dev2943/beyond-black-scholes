# Task 0.5: Repository architecture

**Decision:** a new standalone repository, package name **`amopt`** (kept: short, specific, no clash on PyPI as far as checked locally). It does not live inside `bsm-pricer` (a teaching project with a different structure and a public demo) or inside the Predictive Trading Lab (frozen C++ engine; ADR-0001).

## Directory structure

```text
amopt/
├── pyproject.toml, uv.lock, .python-version     # pinned environment (Task 0.4)
├── Makefile                                      # lint / typecheck / test / reference / bench / check
├── .github/workflows/ci.yml                      # CI smoke checks, Python 3.12 + 3.13
├── src/amopt/
│   ├── core/            # types, seeds, hashing, manifests. Imports nothing from amopt
│   ├── data/            # (1) Market Data Engine: adapters (A/B/C), point-in-time rules, licences
│   │   └── adapters/base.py                      # the common VendorAdapter interface
│   ├── pricing/         # (2) Derivatives Pricing Engine: pure functions of model parameters
│   ├── volsurface/      # (3) Volatility Intelligence: surfaces, arbitrage diagnostics
│   ├── calibration/     # (3) model calibration (European models first; correction 8)
│   ├── forecasting/     # (4) Predictive Research Engine: P-measure models, Architecture G
│   ├── validation/      # (5) Research Validation: benchmark register, inference, backtests
│   └── integration/     # (6) Trading Lab boundary: versioned signal export only
├── tests/{unit,property,integration,reference,benchmark}/
├── benchmarks/register.toml + register.lock.json # reference values under change control
├── configs/experiments/                          # one TOML per experiment (template provided)
├── data/  (git-ignored except README, licences.toml, synthetic/)
├── docs/adr/            # architecture decision records
├── docs/phase0/         # this phase's audits, registers and report
├── docs/roadmap.md
└── research/            # (created in the phase that first needs it) notebooks/reports
```

No API or frontend package exists yet. When one is needed it goes in `src/amopt_api/` (a separate top-level package) or a separate repo, so `amopt.pricing` can never import it.

## Dependency graph (allowed imports)

```text
core ◄──────────────────────────────── everything
data ──► core
pricing ──► core                     (NumPy/SciPy only; no data, QuantLib, vendors, web)
volsurface ──► pricing
calibration ──► pricing, volsurface
forecasting ──► data, pricing, volsurface, calibration
validation ──► data, pricing, volsurface, calibration, forecasting
integration ──► any of the above (exports only)
```

This is enforced, not just documented: `tests/integration/test_layering.py` parses every module's imports, fails on any edge not listed, and checks that the graph itself is acyclic.

**Potential circular dependencies identified up front:**

1. *Calibration ↔ volsurface* (surfaces fitted with a model, models calibrated to surfaces). Resolved by direction: `volsurface` holds model-free surface objects and diagnostics; `calibration` depends on it, never the reverse.
2. *Forecasting ↔ validation* (forecasters wanting to "self-evaluate"). Resolved: forecasters return predictive distributions; only `validation` scores them. This also protects the locked holdout (correction 11).
3. *Data ↔ pricing* (adapters wanting to compute IV on ingest). Forbidden: IV computation is a pricing-layer function called by a pipeline in `volsurface`/`validation`, never by an adapter.
4. *Core types growing model logic.* `core` holds only plain types, seeds, hashing and manifests.

## Reuse vs replace (from the Task 0.1 audit)

| From `bsm-pricer` | Decision |
|---|---|
| Closed form, d1/d2 | Re-implement with q, vectorised, in `pricing/bsm.py`; old module used as an independent test oracle |
| Greeks | Re-implement; explicit theta convention; finite-difference tests for all five |
| IV Newton/bisection | Replace (confirmed small-premium bug) with a normalised-price solver; mpmath bisection as oracle |
| Arbitrage bounds | Reuse the logic, add q |
| Identity/parity tests | Reuse as Hypothesis properties |
| `vol_smile.py` (live yfinance) | Not reused |

From the Trading Lab: **nothing is imported or linked.** The integration contract is a file (docs/phase0/02-ptl-audit.md).

## What Phase 0 actually created

Infrastructure only: `core.seeds`, `core.hashing`, `core.manifest`, `data.licensing`, `data.adapters.base` (interface and point-in-time filter), `validation.benchmarks` (register and lock). The subsystem packages `pricing`, `volsurface`, `calibration`, `forecasting` and `integration` contain **only a docstring** stating their boundary. No pricing model was implemented.
