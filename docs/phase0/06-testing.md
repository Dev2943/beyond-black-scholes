# Task 0.6: Testing and research infrastructure

## Test categories (directory = category; the marker is applied automatically in `tests/conftest.py`)

| Category | Folder | What belongs there | Default run? |
|---|---|---|---|
| unit | `tests/unit` | One function or type; fast; no network | yes |
| property | `tests/property` | Hypothesis tests of mathematical invariants (parity, monotonicity, homogeneity, bounds) | yes (profile `ci`: derandomised, 200 examples) |
| integration | `tests/integration` | Cross-package rules: import boundaries, git-ignore of data and secrets, later end-to-end pipelines | yes |
| reference | `tests/reference` | Comparisons with independent implementations (QuantLib, mpmath) | yes; also `pytest -m reference` in CI |
| benchmark | `tests/benchmark` | Benchmark-register evaluation and timings | **no**; `pytest -m benchmark` (CI runs it) |
| slow | marker | Anything > ~5 s (convergence studies) | no |

pytest runs with `--strict-markers --strict-config`, `xfail_strict = true` and `filterwarnings = error`, so an unexpected warning (e.g. a NumPy overflow) fails the test instead of scrolling past.

## Static analysis and formatting

`ruff` (lint rules E, F, W, I, B, UP, N, SIM, RUF, NPY, PT; mathematical names like `S`, `K`, `T` allowed) plus `ruff format`; `mypy --strict` on `src` and `tests` (test helpers that call untyped mpmath/QuantLib are exempted only from `disallow_untyped_calls`).

## CI smoke checks (`.github/workflows/ci.yml`)

Matrix Python 3.12 and 3.13 on ubuntu-24.04, using uv 0.11.32: `uv sync --locked`, ruff check, ruff format check, mypy, default pytest, `-m reference`, `-m benchmark`, and an environment record. **Not yet run on GitHub**: the repository has not been pushed. Every step was run locally (verification report).

## Seeds

`amopt.core.seeds.generator(root_seed, "stream/name")` gives an independent PCG64 stream per named component, derived through `SeedSequence` with a BLAKE2b spawn key, so streams don't depend on `PYTHONHASHSEED` and adding a new stream never shifts an existing one. Every experiment has exactly one root seed, recorded in its manifest.

## Artifact hashing and manifests

`file_sha256` for files and `canonical_sha256` for configurations (sorted-key JSON; NaN/inf rejected). `build_manifest`/`write_manifest` record the config hash, seed, input hashes, git commit and dirty flag, Python, platform and the numerically relevant package versions. Writing uses exclusive-create mode, so **a manifest can never be overwritten** (unit-tested).

## Experiment configuration convention

`configs/experiments/<id>.toml` from `_template.toml`: experiment id, phase, the question, root seed, registered dataset ids, and split dates fixed before results are seen, with `holdout_locked = true` (correction 11). Never edit a config after its manifest exists; copy it to a new id.

## Dataset licensing controls

`data/licences.toml` registers each dataset with branch (A/B/C), source, licence text summary, permitted purposes and status. `require_use(registry, id, purpose)` raises for unregistered datasets, datasets that are pending or not approved, unpermitted purposes and expired retention. WRDS/OptionMetrics is registered as **pending with no permitted uses**. Git ignores `data/*` (except the register, README and `synthetic/`), `*.parquet`, `*.duckdb`, `artifacts/`, `results/`, `.env*`, `secrets/`, `*.pgpass`; an integration test asserts this with `git check-ignore`.

## Benchmark register design

`benchmarks/register.toml` (schema and rules in `src/amopt/validation/benchmarks.py`):

* **`provisional`**: a candidate value. It may come from one method, a research document or a single library. Tests may report against it but must not assert on it.
* **`independently_reproduced`**: at least two different methods agree within the stated tolerance (enforced by the validator).
* **`rejected`**: kept with a `rejection_reason`; never deleted.
* Every entry with a value has a **positive tolerance and a written justification** tied to convergence or conditioning (correction 9: no universal tolerance).

**Change control.** `register.lock.json` stores each entry's revision and a hash of its inputs, value, tolerance and status. Editing any of these without (1) adding a history line, (2) bumping the revision and (3) regenerating the lock with `scripts/lock_benchmarks.py` fails the default test suite. This was demonstrated: changing the call reference from 10.450583572185567 to 10.4506 made both register tests fail; restoring it made them pass. Removing an entry also fails ("mark it rejected instead").

Current contents: three `independently_reproduced` Black-Scholes anchors (each reproduced by a 50-digit closed form plus QuantLib and/or quadrature), the American put (S = 36, K = 40, T = 1, r = 6%, σ = 20%) as `provisional` (QuantLib FD 4.486536, LR 4.486628, CRR 4.486673, all from one library and still converging in the 4th decimal), and Perplexity's Merton 11.6617 as `provisional` with **no inputs** (blocked).
