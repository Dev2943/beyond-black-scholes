# Phase 1C American theta discrepancy: resolution

**Phase 1C finding (risk 27).** For the American put S36/K40/T1/r6%/σ20%, amopt's CRR tree theta
and QuantLib's FD theta differed by about 1e-3 relative, and the gap did not shrink with n.

**Resolution.** The two numbers measure different things.
- QuantLib's FD theta is a one-sided calendar difference over about one day.
- amopt's theta is the instantaneous dV/dt.

Three independent methods agree on the instantaneous value **Θ = −0.47361 per year**.
QuantLib's definition, evaluated on amopt's PDE, reproduces QuantLib's number.

## QuantLib's definition (source)

`Fdm1DimSolver` (ql/methods/finitedifferences/solvers/fdm1dimsolver.cpp) registers an
`FdmSnapshotCondition` at

    h = 0.99 * min(1/365, first stopping time)

and `thetaAt(x)` returns `(V(x, t = h) − V(x, 0)) / h`, interpolated with a monotone cubic
spline. This is a forward difference over 0.99 day. Its bias is about ½ V_tt h, so it does not
vanish as the grid is refined. The binomial engines instead use
`blackScholesTheta(process, value, delta, gamma)`, the PDE identity in the continuation region
(`binomialengine.hpp`).

## Evidence

**European proof** (`scripts/phase1d/american_put_consensus.py`), with the exact BSM price:

| quantity | value |
|---|---|
| BSM analytic theta | −0.0050582 |
| BSM forward difference over 0.99 day | −0.0053742 |
| QuantLib FD theta, n = 1000 / 2000 / 4000 | −0.0053703 / −0.0053732 / −0.0053740 |

QuantLib's FD theta converges to the 0.99-day forward difference, not to the derivative. For
this deep-ITM put the two differ by 6%.

**American put** (per year):

| method | value |
|---|---|
| amopt PDE, central calendar repricing on a frozen grid (m = 32, 64, 128, 256) | −0.473584, −0.473606, −0.473600, −0.473609 |
| amopt PDE, operator −(L_h V) at the spot | −0.473700, −0.473631, −0.473617, −0.473612 |
| amopt PDE, central theta for bump sizes 1e-4 T … 1e-2 T (m = 128) | −0.473600 … −0.473610 |
| amopt LR, central calendar repricing, h_T = 1e-3: n = 12801 / 25601 → first-order extrapolation | −0.473563 / −0.473585 → −0.473607 |
| QuantLib FD, own central difference ±1 day: n = 1000 / 2000 / 4000 | −0.473225 / −0.473418 / −0.473514 (first order → about −0.47361) |
| amopt CRR tree theta (V_{2,centre} − V_0)/(2 dt), n = 10000 / 10001 | −0.473626 / −0.473638 |
| **QuantLib's definition** on amopt's PDE: forward difference over 0.99 day (m = 256) | **−0.474006** |
| QuantLib FD theta(), n = 1000 / 2000 / 4000 | −0.474065 / −0.474036 / −0.474022 |

- **Instantaneous theta: −0.47361 ± 1e-5.** The two PDE estimates, LR and QuantLib's own
  central differences agree on it.
- **CRR tree theta** carries an O(dt) bias of about 2e-5 (4e-5 relative) at n = 1e4. It is the
  one-sided date-0 to date-2 difference.
- **QuantLib's FD theta** converges to −0.47401 = the 0.99-day forward difference (amopt
  −0.474006). The relative gap to the instantaneous theta is 8.4e-4, which is the Phase 1C
  "~1e-3".

A caution on LR at fixed n: fixed-n values are smooth in T. With the default bump of
h_T = 1e-4 T, however, the n = 6401 and 12801 estimates (−0.473597, −0.473563) are not yet in
the asymptotic regime, and extrapolating them gives −0.47353. With h_T = 1e-3 and n ≥ 12801 the
extrapolation is consistent. The PDE estimate is insensitive to h_T across 1e-4–1e-2 relative.

## Decision

- amopt's theta stays the instantaneous dV/dt at fixed S, per year:
  - BSM analytic;
  - CRR tree theta when ud = 1;
  - LR and FD by central calendar repricing.
- The FD engine also reports `theta_operator` and `theta_last_step` in its diagnostics.
- QuantLib FD theta is *not* used as a reference for instantaneous theta. Tests compare it only
  with the 0.99-day forward difference (`tests/reference/test_fd_quantlib.py`).
- Risk 27 is closed.
