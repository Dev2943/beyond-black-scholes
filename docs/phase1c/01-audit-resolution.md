# Resolution of the independent audit of commit 5eab433 (Phase 1A/1B corrective patch)

Branch `phase-1c`:
- commits c165626 (patch) and ee072ca (kernel rounding + regenerated studies);
- remote CI run 50873142940 (patch).

Each finding was reproduced on the unchanged code before it was fixed.

## Finding 1: CI ran Python 3.12 in both matrix jobs

**Reproduced** from the job log of run 50868648789, job "checks (3.13)":
- `Using CPython 3.13.14` at `uv sync`;
- then `Using CPython 3.12.3` at the first `uv run`;
- then `platform linux -- Python 3.12.3` in every pytest step.

`.python-version` pins 3.12, and each `uv run` re-resolved the interpreter.

**My Phase 1A/1B report was wrong** to say both matrix legs passed. The local 3.13 runs were
valid (`uv run --python 3.13` on every command); the remote claim was based on job names.

**Fix:**
- `UV_PYTHON: ${{ matrix.python }}` at job level;
- `uv run --no-sync` for every step after the sync;
- `scripts/assert_python.py`, which fails the job on a major.minor mismatch. It runs before the
  checks and again after them.

**Evidence** (run 50873142940, from the job logs):

| Job | First and last steps | pytest | Result |
|---|---|---|---|
| "checks (3.12)" | `expected Python 3.12; running 3.12.3` | `platform linux -- Python 3.12.3` | 167 + 24 + 4 passed |
| "checks (3.13)" | `expected Python 3.13; running 3.13.14` | `platform linux -- Python 3.13.14` | 167 + 24 + 4 passed |

Later runs on this branch are listed in the verification report §M.

## Finding 2: deterministic IV misclassified

**Reproduced:** all three inputs returned NOT_IDENTIFIABLE.

**Fix** (`iv._deterministic`, ADR-0009 amendment):
- For T = 0 or S = 0, the quote is first compared with the unique deterministic price: the
  intrinsic value, or 0 / K e^{−rT}.
- A mismatch beyond ε|price| + 2ε·scale is **PRICE_OUT_OF_BOUNDS**.
- A match is NOT_IDENTIFIABLE with interval [0, ∞), kinds (ZERO, INFINITY), and
  `deterministic_price` set.

**After:** the three audit inputs return PRICE_OUT_OF_BOUNDS.

**Regression tests** (14): expired calls and puts, ITM and OTM, zero-spot calls and puts,
matching and mismatching quotes, price bands, and the tolerance being one rounding (a quote off
by 1e-9 is rejected).

## Finding 3: NaN or inf reported as OK or ANALYTIC

**Reproduced:**
- σ√T = ∞ → price NaN with OK;
- σ = 1e-320 → gamma ∞ with ANALYTIC;
- S = K = 1e308 with r = q = −1 → vega/rho ∞ and theta NaN with ANALYTIC.

**Fix** (ADR-0010):
- A documented numerical domain:
  - |rT|, |qT|, |ln S/K| ≤ 700;
  - ln S − qT and ln K − rT ≤ ln 1e300;
  - σ√T ≤ 1e150.
- `OUT_OF_DOMAIN` regime and statuses, with `InputIssue` flags naming the limit.
- `GreekStatus.OVERFLOW` for a true value beyond float64 (gamma ≈ 4e317).
- A final guard turning any remaining non-finite OK/ANALYTIC value into `NUMERICAL_FAILURE`.
- IV gains `IVStatus.OUT_OF_DOMAIN`.

**Behaviour change, recorded:** carry and moneyness violations moved from INVALID_INPUT to
OUT_OF_DOMAIN. The tests were updated deliberately.

**Evidence:** a 4,000-point log-uniform sweep over 600 decades of every input had no non-finite
value with an OK status (unit test).

## Finding 4: zero-volatility Greek classification

**Reproduced.** S = 100.00000000000001 > K = 100 with r = q = 0 returned delta/gamma/rho
UNDEFINED and vega = 39.89 as an "exact limit". In exact arithmetic F > K here, so delta = 1
and the one-sided vega is 0.

**Root cause:** every |x| ≤ 4ε(1 + |ln S/K| + …) was treated as a kink. The "1 +" term made the
band far wider than x's actual rounding error.

**Fix** (ADR-0007 amendment):
- **True kink** only when S == K and r == q. For float inputs ln(S/K) is transcendental unless
  S = K, so F = K cannot hold otherwise. Status UNDEFINED.
- **UNRESOLVED_KINK** (new) when |x| is within a rounding bound derived component by component.
- **Resolved side** otherwise.

**Evidence:**
- 20,000 random near-kink cases (±40 ulps): **0 wrong sides** against 60-digit arithmetic. 11%
  were unresolved, all with true |x| < 1e-14.
- A Hypothesis property test, and unit tests for the audit's exact input and the true kink.

## Finding 5: IV uncertainty semantics

**Reproduced.** In three places a search cap was reported as σ = ∞: the precision-interval edge,
a band edge hitting BRACKET_EXHAUSTED, and the lower precision edge of an upper-bound solution.

**Fix:**
- `BoundKind` on every endpoint: FINITE, ZERO, INFINITY, SEARCH_CAP (the value reported is
  σ_max), SEARCH_FLOOR or UNRESOLVED.
- `IVResult` gains separate fields: `converged`, `numerically_identifiable`,
  `economically_identifiable` (True / False / None) and `deterministic_price`. All have defaults,
  so the change is backward compatible.
- "Economically unidentified" now requires ZERO and INFINITY, the true mathematical bounds.

**Regression tests** (6): the cap is never ∞, a band edge beyond the cap, a band reaching the
true upper bound, the upper-boundary precision edge, the four flags kept separate, and
OUT_OF_DOMAIN.

## Finding 6: the stable kernel

- **Derivation completed:** `kernel-derivation.md`. (I1)–(I5) are proved from the definition of
  erfc. The truncation errors are bounded analytically, using one numerically checked bound on
  the regime geometry. The Gauss-Legendre error is stated as **measured, not proven**.
- **Domain sweep** over x ∈ [−2100, 0] and s ∈ (0, 1e150]. **It found three real defects**
  outside Phase 1A/1B's sampled region, all now fixed:
  - NaN for s ≳ 1e55 with x < −1419;
  - −∞ instead of about −884 for x < −1490;
  - relative error up to 3e-5 for subnormal s.
- **A fourth issue appeared in this patch:** the first rescaling added five roundings at the
  |ln b| scale. Summing the small terms first fixed it; the w-regime excess fell from 5149ε to
  ≤ 5.5ε.
- **After the fixes** (`tests/reference/test_kernel_domain.py`):
  - no NaN or +∞ over 200,000 points;
  - error ≤ 32ε + 4ε|ln b| against adaptive-precision mpmath (measured max excess 9.6ε);
  - correct asymptotic limits where mpmath's erfc cannot go.
- **All Phase 1A/1B studies were regenerated on the final kernel.** Their headline numbers are
  unchanged: 0 false IV successes, max relative price error 5.7e-13, Greeks vs 80-digit FD
  ≤ 6e-15.
