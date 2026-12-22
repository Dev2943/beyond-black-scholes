# Leisen-Reimer tree: specification (math register R4)

The sources and their verification status are in literature.md (L-LR-1 … L-LR-5). The journal
version (1996) has not been read, so verification against it is pending.

## 1. Tree

The step count n must be odd, n = 2j + 1. Let dt = T/n, v = σ√T, r̂ = e^{(r−q)dt}.

    d2 = (ln(S/K) + (r − q)T)/v − v/2,     d1 = d2 + v
    p  = h(d2; n),   p' = h(d1; n)                    (24:2), (24:1)
    u  = r̂ p'/p,     d = (r̂ − p u)/(1 − p) = r̂ (1 − p')/(1 − p)   (24:3), (24:4)

- **Discounting:** e^{−r dt} per step.
- **Martingale:** p u + (1 − p) d = r̂ holds identically, so the tree is a martingale for the
  forward.
- **No arbitrage, d < r̂ < u:** this holds iff p' > p. h is increasing and d1 > d2, so it holds
  whenever both probabilities lie strictly inside (0, 1).
- **Node price:** at (i, j) it is S u^j d^{i−j}. It is formed as
  exp(ln S + j ln u + (i − j) ln d), with ln u and ln d computed from log-probabilities.
- **Centring:** the tree is centred on the strike, through d2. This is the source of its
  smooth European convergence.

## 2. Peizer-Pratt method 2 inversion

    a = z/(n + 1/3 + 0.1/(n + 1)),   x = a² (n + 1/6)
    h(z; n) = 1/2 + sign(z) · 1/2 · sqrt(1 − e^{−x})

This form matches QuantLib 1.40 and the instruction text. It is verified numerically as an
O(n⁻²) inversion of the binomial tail (L-LR-4).

**Stable evaluation.**
- s = sqrt(−expm1(−x)).
- The small tail is e^{−x}/(2(1 + s)), which equals (1 − s)/2 without cancellation.
- The large tail is 1 − small, which lies in [1/2, 1].
- Logs:
  - ln small = ln ½ − x − log1p(s);
  - ln large = log1p(−small).
- ln u = (r − q)dt + ln p' − ln p and ln d = (r − q)dt + ln(1 − p') − ln(1 − p).

A tail that is not a normal float64 ("saturated", when |d1| or |d2| ≫ √n) is reported as
`INVALID_LATTICE`, never clipped.

## 3. American options

- Backward induction as for CRR (`_tree.induct`), with exercise checked at every node.
- The exercise classification and region shape are those of ADR-0011 as amended in Phase 1D:
  lower tail, upper tail, bounded interval (double continuation region), all nodes, or multiple
  segments.
- The terminal payoff is applied unconditionally (see quantlib-american-terminal.md).

## 4. Greeks

- **Delta and gamma** come from dates 1 and 2, using the actual node spots (ud ≠ 1):
      Δ = (V_{1,1} − V_{1,0})/(S_{1,1} − S_{1,0})
      Γ = [(V_{2,2} − V_{2,1})/(S_{2,2} − S_{2,1}) − (V_{2,1} − V_{2,0})/(S_{2,1} − S_{2,0})] / ((S_{2,2} − S_{2,0})/2)
  These match QuantLib's formulas (binomialengine.hpp), and its values agree to ≤ 1e-12. Tree
  delta sits at date 1, not 0, so it carries an O(dt) bias: 3.3e-5 at n = 1001 for the study
  case.
- **Theta.** The centre node at date 2 is not S (ud ≠ 1), so the CRR centre difference is not
  available. Theta is computed by central calendar-time repricing at fixed S,
  −(V(T + h) − V(T − h))/(2h) with h = 1e-4 T by default. Fixed-n values are smooth in T. For
  American options the estimate converges at first order in n (theta-discrepancy.md).
- **Vega and rho:** central bump repricing, as in CRR.

## 5. Convergence (measured, convergence-report.md §4)

- **European:** second order in n, with ratio 3.86 → 3.99 per doubling in every
  moneyness/maturity regime tested (T = 0.1–5, K/S = 0.8–1.2). There is no odd/even
  oscillation. Errors are 10²–10⁴ times smaller than CRR's at equal n.
- **American put:** first order, monotone in n in all 9 regimes tested, with orders 0.66–1.66
  between successive doublings. **Second order is not observed and is not claimed.** The
  monotone first-order error allows Richardson extrapolation (N V_N − n V_n)/(N − n). For the
  benchmark put this agrees with the PDE and with QuantLib FD within 2e-7.
- For the benchmark put, single-n CRR errors are *smaller* than LR's at n = 1000–16000
  (CRR's oscillation happens to fall close to the true value at even n there). The "smaller
  initial error" in the RePEc abstract is not observed for this case.
