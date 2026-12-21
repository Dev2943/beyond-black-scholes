# QuantLib comparison report (Phase 1A)

**What was run:** `scripts/phase1ab/accuracy_report.py` (section `quantlib`). Raw output is in
`data/accuracy_report.json`. The regression test is
`tests/reference/test_bsm_reference.py::test_quantlib_identical_assumptions`.

## 1. Identical assumptions

| Item | QuantLib 1.40 setting | amopt input |
|---|---|---|
| Engine | `AnalyticEuropeanEngine` with `BlackScholesMertonProcess` | `bsm_price`, `bsm_greeks` |
| Time | evaluation date 2 Jan 2025; expiry = date + d days; `Actual365Fixed` | T = d / 365 exactly (d integer, 1 to 3,649) |
| Rates and yield | `FlatForward(…, Continuous)` for r and q | same continuous r, q |
| Volatility | `BlackConstantVol`, `NullCalendar` | σ |
| Greek units | `vega()` per 1.00, `rho()` per 1.00, `theta()` per year with the sign of ∂V/∂t | identical conventions (ADR-0007) |

**Grid:** 1,000 seeded draws.
- S = 100 and K = 100·e^U with U ~ U(−1.5, 1.5).
- r ~ U(−3%, 10%) and q ~ U(−1%, 8%), so negative carry is included.
- σ = 10^U with U ~ U(−1.7, 0.4), i.e. 2% to 250%.
- Calls and puts half each.

Both libraries are scored against 60-digit mpmath, so each library's error is measured separately
instead of only their difference.

## 2. Prices

Error in units of ε·(S e^{−qT} + K e^{−rT}). That is the natural scale for the textbook formula
QuantLib uses.

| | max | p99 | p95 | median |
|---|---|---|---|---|
| amopt | 2.25 | 1.49 | 1.00 | 0.155 |
| QuantLib | 1.77 | 0.92 | 0.62 | 0.153 |

**On this absolute scale, both are at the float64 rounding level.**
- QuantLib returned **42 negative prices** out of 1,000 (deep-OTM tails, magnitude ≲ 1e-14).
  That is a no-arbitrage violation caused by cancellation in S e^{−qT} N(d1) − K e^{−rT} N(d2).
- amopt never returns a negative price. This is checked by a property test and holds by
  construction: the OTM kernel is a positive integral.
- On the relative scale amopt is much better in the tails; see the stability report §2.

## 3. Greeks

Relative error against mpmath, over points where the true Greek is ≥ 2.2e-308.

| Greek | amopt max | amopt p99 | QuantLib p95 | QuantLib p99 | QuantLib max |
|---|---|---|---|---|---|
| delta | 2.5e-13 | 1.0e-13 | 7.3e-7 | 2.6e+50 | 7.6e+265 |
| gamma | 3.1e-13 | 1.1e-13 | 4.2e-12 | 3.2e-11 | 1.7e-10 |
| vega | 3.1e-13 | 1.1e-13 | 4.1e-12 | 3.2e-11 | 1.7e-10 |
| theta | 5.9e-13 | 8.2e-14 | 1.3e-6 | 4.3e+49 | 1.1e+265 |
| rho | 2.9e-13 | 8.4e-14 | 6.7e-7 | 1.3e+50 | 1.9e+265 |

**Diagnosis of the QuantLib tail errors.** The worst cases are deep-OTM puts, for example
K = 27.4, 42 days, σ = 5.7%. There the true delta is about −1e-400 (it underflows) and QuantLib
returns −1.1e-16.

The pattern fits forming the put's N(−d1) as 1 − N(d1). An absolute error near 1e-16 then
becomes an unbounded relative error. I infer this from the outputs only; I have not read
QuantLib's source.

The QuantLib values are *absolutely* tiny, so they are harmless for hedging. They matter for any
use that needs relative precision, such as log-space risk or the elasticity of tails.

Gamma and vega share φ(d1), which has no subtraction, so QuantLib is accurate there to ≤ 1.7e-10.
Even that is 500× amopt's error, which suggests a less accurate tail normal density.

**Where both are accurate**, below QuantLib's median error, the two libraries agree to ≤ 1e-15.
The regression test asserts agreement to ≤ 1e-10 relative on a separate 200-point grid with
|ln K/S| ≤ 1. That grid avoids the deep tails where QuantLib degrades.

## 4. What this does and does not show

- **Does show:** under identical conventions, amopt's price and all five Greeks agree with an
  independent production library. That includes the sign of theta and the units of vega and rho.
  amopt's tail behaviour is strictly better.
- **Does not show:** anything about American options, dividends paid in cash, or other day-count
  conventions. QuantLib is used only as a reference, never as the implementation (ADR-0003).
