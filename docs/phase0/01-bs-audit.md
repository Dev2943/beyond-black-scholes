# Task 0.1: Audit of the existing Black-Scholes project (`bsm-pricer`)

**Source inspected:** `github.com/Dev2943/bsm-pricer`, `main` at `5e4a74b` (2026-12-19). Read-only; nothing was modified.
**Files:** `black_scholes.py` (127 lines), `greeks.py` (149), `implied_vol.py` (186), `vol_smile.py` (207), `plot_convergence.py` (165), three test files (397 lines, 79 tests), `requirements.txt`, `site/` (web explainer, not part of the library).

## Commands and actual results

```text
$ cd bsm-pricer && python3 -m pytest -q -p no:cacheprovider
79 passed in 1.42s                      # Python 3.13.18, numpy 2.5.3, scipy 1.18.1, pytest 9.1.1

$ python3 -I docs/phase0/audit-scripts/probe_bsm.py   # edge-case probe (imports the bsm-pricer checkout)
1. ATM call (S=K=100,T=1,r=.05,s=.2): 10.450583572185565
2. theta analytic=-6.414028  dV/dT(FD)=6.414028  -> analytic equals -dV/dT: True
3. rho analytic=53.232482 FD=53.232482
4. deep-OTM: true sigma=0.5, premium=2.716e-05, Newton returned sigma=0.500006
5. T=0: ValueError ... | sigma=0: ValueError ... | r=-0.01: price=7.513058 | S=1e-300: price=0.0 | T=1e-12: price=7.98e-06
6. dividends supported in inputs: False
7. implied_vol_newton at lower bound -> 0.028093983660571947
   implied_vol_bisection at lower bound -> RuntimeError: Bisection did not converge in 200 iterations.
8. vector S: ValueError (truth value of an array ... is ambiguous)

# tiny-premium implied vol (true sigma known):
K=260 true=0.5 premium=3.024e-09 newton=0.2 bisection=0.31259375
K=300 true=0.5 premium=6.994e-12 newton=0.2 bisection=0.31259375
K=200 true=0.3 premium=2.430e-13 newton=0.2 bisection=0.31259375
```

## What is implemented (confirmed from source)

| Area | Implementation | Notes |
|---|---|---|
| Model | Black-Scholes, European call/put, **no dividends** | `BlackScholesInputs(S, K, T, r, sigma)`, frozen dataclass; validates S, K, T, sigma > 0; `r` unvalidated (negative rates work). |
| Formulas | `C = S N(d1) − K e^{−rT} N(d2)`, `P = K e^{−rT} N(−d2) − S N(−d1)`, `d1 = [ln(S/K) + (r + σ²/2)T]/(σ√T)` | Correct; matches the 50-digit reference to 1.8e-15. |
| Greeks | delta, gamma, vega, theta, rho (analytic) | Formulas correct. **Theta is ∂V/∂t (calendar time) = −∂V/∂T**, per year; the docstring says "with respect to time-to-maturity", which is the opposite sign. Vega and rho per unit (not per 1%). |
| Greek verification | identities (put = call − 1, equal gammas/vegas, rho relation), sign/bound properties, **finite differences for delta, gamma and vega at one point only** | **Theta and rho have no finite-difference test.** The README (and the explainer page) say all Greeks are checked by finite differences; that is not accurate. |
| Implied vol | Newton-Raphson (start 0.2, stop when abs(price error) < 1e-8, halve if σ ≤ 0, bisection fallback if vega < 1e-10) and bisection on [1e-4, 5] | Arbitrage bounds checked first. |
| Market experiment | `vol_smile.py`: yfinance SPY chain → IV by strike, K/S filter 0.85–1.15 | Live network data; not reproducible (no stored snapshot, no timestamp of the quotes used). |

## Bugs and numerical issues (confirmed)

1. **Implied vol is wrong for small premiums (confirmed bug).** Both solvers stop on an *absolute* price error of 1e-8. When the premium itself is below ~1e-8, the very first guess already "converges": Newton returns its initial 0.2 and bisection its first midpoint 0.3126, whatever the true volatility (0.3 or 0.5 above). Fix: stop on a σ-increment criterion plus a *relative* price criterion, or use Jäckel's normalised formulation (Phase 1).
2. **Non-identifiable region not reported.** At the arbitrage lower bound the price is flat in σ; Newton returns an arbitrary σ (0.028) and bisection raises `RuntimeError`. The correct output is "σ not identifiable at this price precision", not a number.
3. **Theta docstring sign** (see table). Formula correct, documentation wrong: a source of sign errors in any code that reuses it.
4. **Edge handling:** `S=1e-300` returns 0.0 silently; `T→0` is rejected rather than returning intrinsic value; no handling of `S` or `K` overflow. Acceptable for a teaching pricer, not for a research engine.
5. **Not vectorised:** scalar-only (`if` on array truth values), so surface calibration would loop in Python.
6. **Hard-coded tolerances** (1e-8, 1e-10) with no justification by conditioning.

## Test coverage (counted)

79 tests: `test_pricer.py` 12, `test_greeks.py` 43 (mostly parametrised identity/bound checks), `test_implied_vol.py` 24 (round trips, bounds, solver agreement to 1e-6). No tests for: dividends (unsupported), small premiums, the non-identifiable region, theta/rho finite differences, extreme moneyness, very short or very long maturities, or float edge cases. No coverage measurement, no CI.

## Dependencies and deployment assumptions

`requirements.txt` has unpinned lower bounds (`numpy>=1.24`, `scipy>=1.11`, `pytest>=7.0`, `matplotlib>=3.7`, `yfinance>=0.2`), and no lock file, Python version or CI. Modules import each other by top-level name (`from black_scholes import ...`), so the code only runs from the repo root: it is not an installable package. The deployed artefact is the static explainer in `site/` (Vercel), which re-implements the formulas in JavaScript.

## Reuse decision (feeds Task 0.5)

| Component | Decision | Reason |
|---|---|---|
| Closed-form price, d1/d2 | **Re-implement** in `amopt.pricing.bsm` with a dividend yield and vectorisation; keep the old code as an *independent cross-check* in tests | No q, scalar only, not a package. |
| Greek formulas | **Re-implement**, fixing the theta convention explicitly (report both ∂V/∂T and per-day theta) | Same reasons; add FD tests for all five. |
| IV solvers | **Replace** (Jäckel-style normalised solver or a safeguarded Newton/Brent on normalised price), keep bisection only as a test oracle | Confirmed small-premium bug. |
| Arbitrage-bound check | **Reuse the logic** (bounds are correct), with q added | |
| Test ideas (identities, parity, round trips) | **Reuse** as property tests under Hypothesis | Good invariants; extend coverage. |
| `vol_smile.py` | **Do not reuse** | Unreproducible live data. Superseded by branch A/B adapters. |

Audit status: **complete** for the source as published.
