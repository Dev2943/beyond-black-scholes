# Dividend-jump interpolation: cubic vs shape-preserving vs linear (Phase 2)

**Decision: PCHIP (shape-preserving piecewise cubic, scipy `PchipInterpolator`) in x = ln S is
the default** (`FDConfig.dividend_interpolation = "pchip"`). Cubic and linear stay selectable.
The decision follows the rule fixed in advance in `configs/phase2/dividend_interpolation.toml`.

## Protocol

- **Config:** v1 committed at b03356b before any run. **v2** (sha256 ee1e67cc…) was committed
  *after reading v1* and *before* the v2 run, with a changelog. v1 had two metric defects:
  - its case set contained none of the stress conditions under which cubic was already known to
    undershoot;
  - its convexity count was not baseline-relative.

  The v1 results are kept (`data/dividend_interpolation_v1.json`).
- **Cases:**
  - 48 European cases (calls and puts; S = 80/100/120; σ = 0.15/0.40; dividends 3 or 20 at
    t = 0.5, 10 at 0.95, 3 at 0.004), each against **independent model-A quadrature**
    (price, Δ, Γ, calendar Θ);
  - 24 American cases;
  - **96 stress cases** (S = 30/60/100, σ = 0.1/0.4, large or late dividends, N = 150/600).
- **Grids:** N = M = 500/1000/2000 (150/600 for the stress set).
- **Shape metrics** on the post-jump grid data, against the rounding bound 1024 ε max(S, K):
  positivity, monotonicity, and the convexity excess over the pre-jump data's own
  non-convexity.
- **Convexity is evaluated on calls only.** After the jump the exact put value
  P(max(S − D, 0)) has a concave kink at S = D, so convexity is not a property the put data
  should have. This was found by reading the v2 output: the excess was identical for all
  methods on puts.

## Results

Raw output: `data/dividend_interpolation.json`, `data/dividend_interpolation_v2_summary.txt`.

| | cubic | pchip | linear |
|---|---|---|---|
| Stress, N = 150: cases with negative post-jump values | **6 / 96** (min −5.1e-5) | 0 | 0 |
| Stress, N = 150: monotonicity violations | **25** | 0 | 0 |
| All other sets: negative values / monotonicity violations | 0 / 0 | 0 / 0 | 0 / 0 |
| European N = 2000, worst price error | 1.27e-4 | 1.27e-4 | 8.2e-5 |
| European N = 2000, median price error | 5.1e-5 | 5.1e-5 | 1.9e-5 |
| European N = 2000, worst Δ error | 3.5e-6 | 3.5e-6 | 1.8e-5 |
| European N = 2000, worst Γ error | 3.4e-7 | 3.7e-7 | **1.2e-5** |
| European N = 2000, worst Θ error | 2.24e-4 | 2.36e-4 | **5.95e-3** |
| Calls, convexity excess, European (cases; max) | 32 / 72; 5.7e-7 | 43 / 72; **2.4e-8** | 72 / 72; 1.2e-4 |
| Calls, convexity excess, stress (cases; max) | 19 / 96; 9.5e-5 | 45 / 96; 2.5e-4 | 48 / 96; 3.3e-2 |
| Calls, convexity excess, American (cases; max) | 6 / 36; 2.7e-8 | 0 / 36; 0 | 9 / 36; 6.9e-7 |

## Applying the predefined rule

1. **Positivity (hard):** cubic fails.
2. **Monotonicity (hard):** cubic fails.
3. **Among PCHIP and linear,** the smaller worst-case Θ at N = 2000: **PCHIP** (2.36e-4 vs
   5.95e-3). Its worst price error is 1.55× the best method's (≤ 2×, the predefined limit).
4. **Tie-breakers** (reported): PCHIP has the smallest European and American convexity excess;
   cubic's is smaller under stress. Γ: PCHIP ≈ cubic, both about 30× better than linear.

## Caveats

- Linear has the smallest *price* error in these cases. The reason is a fortunate cancellation:
  linear interpolation's positive bias on convex data offsets the scheme's negative error. Its
  Greeks are much worse.
- PCHIP is C¹, not C². Its Γ and Θ near an ex-date are as good as cubic's here, but that is
  measured, not guaranteed.
- No method makes the post-jump data exactly convex. The pre-jump CN data is itself non-convex
  near the far boundary at the 1e-8 level.
