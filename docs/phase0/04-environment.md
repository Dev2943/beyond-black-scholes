# Task 0.4: Environment, dependencies and QuantLib smoke test

## Machine (where Phase 0 ran)

| Item | Value |
|---|---|
| OS / kernel | Ubuntu 24.04.5 LTS, Linux 6.18.44, x86_64, 2 CPU cores |
| Pythons present | 3.11, 3.12.3 (`/usr/bin/python3.12`), 3.13.18 |
| Project interpreter | **CPython 3.12.3** (`.python-version`) |
| Package manager | uv 0.11.32 |
| C++ toolchain (for the Lab audit only) | GCC 13.3.0, CMake 3.28.3, Ninja |

## Version decisions

* **Python 3.12 as the primary target, with 3.13 tested in CI** (`requires-python = ">=3.12,<3.14"`). 3.12 is the newest version that every planned library (Numba, LightGBM, arch, CVXPY solvers) has supported for long enough to be safe. 3.13 is checked so moving up later is not a surprise. Re-evaluate when Numba is first needed.
* **QuantLib pinned to 1.40.** PyPI offers up to 1.44.1. 1.40 is pinned because it is the version this smoke test verified. Moving up is a deliberate change: re-run `pytest -m reference`, then bump the pin.
* **Phase 0 runtime dependencies are only NumPy and SciPy.** QuantLib, mpmath, pytest, Hypothesis, ruff, mypy and scipy-stubs are dev-only. Polars, DuckDB, statsmodels, arch, scikit-learn, LightGBM, CVXPY, FastAPI and Pydantic are added in the phase that first imports them (docs/roadmap.md), so the lock never pins unused packages.

## Reproducible dependency strategy

1. `pyproject.toml` declares compatible ranges; **`uv.lock` pins the exact resolution** (hashes included) and is committed.
2. Install with `uv sync --locked --all-groups`: it fails if the lock is stale instead of silently re-resolving.
3. Every experiment manifest records Python, platform and the numerically relevant package versions (`amopt.core.manifest.TRACKED_PACKAGES`).
4. **Determinism scope (ADR-0005).** The same lock, platform, seed and code are expected to give bit-identical results; this is tested for the RNG layer. Across platforms or BLAS builds, results are expected to agree to stated tolerances, not bit for bit.

## Commands and actual output

```text
$ uv lock                                  -> Resolved 19 packages (later 20 with scipy-stubs)
$ uv sync --all-groups --python 3.12       -> installed; Using CPython 3.12.3
$ uv run python -c "import sys, numpy, scipy, QuantLib as ql, mpmath; print(...)"
3.12.3 numpy 2.5.5 scipy 1.18.1 QuantLib 1.40 mpmath 1.4.1
$ uv pip list   (abridged)
hypothesis 6.177.1 | mpmath 1.4.1 | mypy 1.20.2 | numpy 2.5.5 | pytest 9.2.0 | quantlib 1.40
ruff 0.17.8 | scipy 1.18.1 | scipy-stubs 1.18.1.1
```

## QuantLib smoke test (`tests/reference/test_quantlib_smoke.py`)

**Inputs, stated explicitly:** evaluation date 2 Jan 2025; expiry = evaluation date + `days` calendar days; day count Actual/365 Fixed, so T = days/365 exactly (the test asserts QuantLib's year fraction equals this); `FlatForward` curves for r and q with `Continuous` compounding; `BlackConstantVol` on `NullCalendar`; `BlackScholesMertonProcess` priced with `AnalyticEuropeanEngine`. Compared against the closed form in float64 (`scipy.special.ndtr`) and at 50 significant digits (mpmath).

```text
$ uv run pytest tests/reference -m reference -v
test_quantlib_matches_closed_form[call-S100.0-K100.0-q0.0-d365] PASSED
test_quantlib_matches_closed_form[call-S42.0-K40.0-q0.0-d183] PASSED
test_quantlib_matches_closed_form[call-S100.0-K110.0-q0.02-d730] PASSED
test_quantlib_matches_closed_form[put-S100.0-K100.0-q0.0-d365] PASSED
test_quantlib_matches_closed_form[put-S42.0-K40.0-q0.0-d183] PASSED
test_quantlib_matches_closed_form[put-S100.0-K110.0-q0.02-d730] PASSED
test_put_call_parity_in_quantlib PASSED
7 passed in 1.52s
```

| S | K | r | q | σ | T | | mpmath (50 digits) | QuantLib 1.40 | QL − exact | float64 − exact |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 | 100 | 0.05 | 0 | 0.20 | 365/365 | C | 10.450583572185567 | 10.450583572185577 | 1.07e-14 | 1.78e-15 |
| 100 | 100 | 0.05 | 0 | 0.20 | 365/365 | P | 5.5735260222569677 | 5.573526022256967 | 8.9e-16 | 2.7e-15 |
| 42 | 40 | 0.10 | 0 | 0.20 | 183/365 | C | 4.7656656372913465 | 4.765665637291345 | 8.9e-16 | 8.9e-16 |
| 42 | 40 | 0.10 | 0 | 0.20 | 183/365 | P | 0.80963075828004211 | 0.8096307582800453 | 3.1e-15 | 4.4e-16 |
| 100 | 110 | 0.03 | 0.02 | 0.35 | 730/365 | C | 15.97811124876336 | 15.978111248763359 | 1.8e-15 | 1.8e-15 |
| 100 | 110 | 0.03 | 0.02 | 0.35 | 730/365 | P | 23.493266027798398 | 23.493266027798413 | 1.4e-14 | 2.1e-14 |

Tolerance 1e-12 (absolute). Justification: observed errors are at most ~2e-14, and a one-day year-fraction mistake moves these prices by ~1e-2, so the tolerance cannot hide a convention error. The test is a smoke test of installation and conventions, not of QuantLib's correctness in general.

**Result: QuantLib installed, imports, and agrees with two independent evaluations of the closed form.** No errors.
