# Phase 0 verification report

**Date:** 2026-12-21 · **Decision: CONDITIONAL PASS** (see the end of this report)

## Deliverables

| # | Deliverable | Where | Status |
|---|---|---|---|
| 1 | Black-Scholes source audit | `docs/phase0/01-bs-audit.md` | Complete |
| 2 | Predictive Trading Lab source audit | `docs/phase0/02-ptl-audit.md` | Complete for engine + tests; frontend/API unverified |
| 3 | Mathematical specification register | `docs/phase0/03-math-register.md` | Complete as a register; LR constants, PSOR theory, Rannacher steps, Merton inputs open |
| 4 | Environment and dependency report | `docs/phase0/04-environment.md` | Complete |
| 5 | QuantLib smoke test | `tests/reference/test_quantlib_smoke.py`, results in 04 | Passed |
| 6 | Proposed repository structure | `docs/phase0/05-architecture.md` | Complete |
| 7 | Minimal development skeleton | `src/amopt/`, `pyproject.toml`, `uv.lock` | Complete (infrastructure only, no pricing) |
| 8 | Testing and CI configuration | `pyproject.toml`, `tests/`, `.github/workflows/ci.yml`, `Makefile`, `docs/phase0/06-testing.md` | Local: passed. GitHub CI: not yet run (repo not pushed) |
| 9 | Architecture decision records | `docs/adr/0001`–`0006` | Complete |
| 10 | Numerical benchmark register | `benchmarks/register.toml` + `.lock.json` | 3 reproduced, 2 provisional |
| 11 | Data dependency register | `docs/phase0/07-data-register.md`, `data/licences.toml` | Complete (access pending) |
| 12 | Risk and unresolved-issues register | `docs/phase0/08-risk-register.md` | 17 items |
| 13 | Refined implementation roadmap | `docs/roadmap.md` | Complete; reconciliation with Perplexity's 13 phases pending |
| 14 | This report | `docs/phase0/verification-report.md` | |

## Commands run and actual results (final run, from a locked install)

| Command | Result |
|---|---|
| `uv lock --check` / `uv sync --locked --all-groups` | lock current; 21 packages checked |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 41 files already formatted |
| `uv run mypy` (strict) | Success: no issues found in 23 source files |
| `uv run pytest` (default: unit, property, integration, reference) | 37 passed, 3 deselected |
| `uv run pytest -m unit` / `-m property` / `-m integration` | 12 / 3 / 15 passed |
| `uv run pytest -m reference` | 7 passed (QuantLib vs closed forms, max abs diff 2.1e-14) |
| `uv run pytest -m benchmark` | 3 passed |
| Tamper test: register value edited to 10.4506 | both register tests **failed** as intended; passed after restore |
| `bsm-pricer`: `python3 -m pytest -q` | 79 passed in 1.42s |
| `bsm-pricer`: edge-case probe | confirmed small-premium IV bug and the other findings in 01 |
| Lab: `cmake` (first attempt) | failed: Eigen missing |
| Lab: `apt-get install libeigen3-dev`, `cmake`, `ninja -j2` | configure ok (C++23); 277/277 built in 5m17s |
| Lab: `ctest -j2` | 766/766 passed in 2.32 s |
| Lab: `git status --porcelain` after audit | 0 changes |

## Not verified in Phase 0 (stated, not assumed)

GitHub Actions run of `ci.yml` (no remote yet); Python 3.13 run of the amopt suite (only 3.12 run locally); the Lab's pybind11 bindings, FastAPI backend and Next.js frontend; Leisen-Reimer constants against the published paper; any real market data.

## Acceptance checklist

- [x] Existing Black-Scholes source inspected and its tests run, with commands and outputs
- [x] Trading Lab source inspected read-only, built and tested; integration boundary recommended
- [x] Math register with source status for BS, CRR, LR, American FD, PSOR, Rannacher, dividends, IV
- [ ] **Every prioritised formula verified against its original source**: LR constants, Rannacher step count and the PSOR non-symmetric case remain open (blocking for their phases, not for Phase 1's BS/CRR work)
- [x] QuantLib installed, imported and smoke-tested against the analytical result
- [x] Reproducible dependency strategy (uv lock, `--locked`, manifests, determinism scope)
- [x] Repository structure, dependency graph, circular-dependency analysis, reuse/replace decisions
- [x] Minimal skeleton without Phase 1 pricing code
- [x] pytest categories, property tests, static analysis, formatting, seeds, hashing, licensing controls, git-ignore rules
- [x] Benchmark register distinguishing provisional / reproduced / rejected, with change control proven by a tamper test
- [ ] **CI executed remotely**: pending repository creation
- [ ] **Perplexity documents reviewed**: not provided; roadmap reconciliation and the 11.6617 benchmark are blocked
- [x] Data, risk and blocker registers

## Decision: CONDITIONAL PASS

Everything that can be verified from available sources has been verified and recorded. Phase 0 is not marked complete because of three missing inputs:

1. The Perplexity research documents and reviews (needed to reconcile the roadmap and reproduce 11.6617).
2. The published Leisen-Reimer (1996) paper (needed before LR is implemented).
3. A GitHub repository for `amopt` (needed to run CI remotely).

None of these blocks the start of Phase 1's Black-Scholes, implied-volatility and CRR work on synthetic data. Leisen-Reimer stays blocked until item 2 is resolved.
