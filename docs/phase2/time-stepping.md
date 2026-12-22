# Phase 2C — American PDE temporal accuracy (uniform, graded, adaptive)

All results are synthetic numerical experiments; no market data is involved.

## 1. Source read first

Forsyth & Vetzal (2002), *Quadratic convergence for valuing American options using a penalty
method*, SIAM J. Sci. Comput. 23(6); preprint https://cs.uwaterloo.ca/~paforsyt/con7.pdf.
Phase 1D obtained it (literature log L-FV-1) but recorded the selector formula as "to be re-read
before use". Phase 2 re-read Section 10 and Tables 8.1 and 11.1 from the preprint. What we use:

- The timestep selector, eq. (10.1):
  `k_next = min_i [ dnorm · max(D, |V_i^{n+1}|, |V_i^n|) / |V_i^{n+1} − V_i^n| ] · k_n`, with D = 1.
- The refinement recipe in Section 10: dt0 = 1e-3 and dnorm = 0.2 on the coarsest grid; then
  dt0 is cut by 4 and dnorm is halved at each refinement.
- Constant-step CN–Rannacher on the American put. Table 8.1 ("implicit constraint", σ = 0.2)
  gives successive-difference ratios of 3.2, 3.0 and 2.8 under joint space-time refinement
  (4 would be second order).
- Variable steps, Table 11.1 (implicit constraint, σ = 0.2): 3.06403, 3.06867, 3.06975,
  3.07002, 3.07008 at 55/109/217/433/865 nodes and 18/33/63/122/239 steps, with ratios 4.3, 4.0
  and 4.5. The problem is the put with T = 0.25, r = 0.10, σ = 0.2, S = K = 100 and
  S_max = 200, which is our case "FV2002 put".
  - Our time-converged price on our 2003-node grid is 3.0700683 (§3). It agrees with their
    finest value to 1.2e-5. Their space grid and domain differ from ours, so this is a sanity
    check, not a reproduction.
  - Our adaptive ladder took **10, 18, 33, 63, 122, 239 steps**. Levels 1–5 match their
    Table 11.1 step counts exactly. This is evidence that the selector and ladder are
    implemented as published, although our space grid is fixed while theirs is refined.

Our implementation differs from FV in three ways, all documented. First, we use our
policy-iteration LCP, not their penalty method. Second, D = 0.01 K (`adaptive_scale`), which is
D = 1 for K = 100 and keeps the selector scale-aware. Third, the coarsest dt0 is 0.016 T, which
equals 4e-3 for T = 0.25; their 1e-3 belongs to their coarsest grid, and our ladder starts one
level coarser. Their ratios come from joint space-time refinement; ours isolate the time error
on a fixed fine space grid. The two kinds of ratio are not directly comparable.

## 2. Predefined protocol

The protocol is in `configs/phase2/time_stepping.toml` (v1, committed in 9d6b640 *before* the run).

- Schedules:
  - uniform CN with 4 backward-Euler half-steps (CN-R4);
  - graded CN-R4, τ_m = T (m/M)²;
  - adaptive CN-R4, FV eq. (10.1);
  - uniform BE as a baseline.
- Budgets: 25–800 steps. The adaptive ladder is FV's: dnorm 0.4 → 0.0125 and dt0 0.016 T →
  1.6e-5 T, refined together.
- Time error is isolated on a fixed space grid of about 2000 nodes per case. The reference is
  uniform CN-R4 at 40000 steps on the same grid.
- Cases: the FV put; the benchmark put; a dividend-yield call with q > r; a negative-rate put in
  the double-continuation regime.
- Criteria:
  - steps (and seconds) needed to reach price errors of 1e-5 and 1e-6;
  - observed order over the last three levels;
  - "second order" is claimed only if p ≥ 1.8 on all three levels.

Raw outputs: `docs/phase2/data/time_stepping.json` and `time_stepping_predefined.txt`.

## 3. Reference accuracy check (supplementary, labelled post hoc)

After the run, the predefined reference was itself checked against graded CN-R4 at 40000 and
80000 steps (`scripts/phase2/time_stepping_reference_check.py`, output
`data/time_stepping_reference_check.*`). The graded runs agree with each other to 2–7e-11.

The uniform 40000-step reference is off by −1.7e-7 (FV), −8.1e-8 (benchmark), −4.5e-7 (call)
and −6.5e-7 (negative rate). So the predefined 1e-6 crossings and the graded "plateaus" near
3–8e-7 are partly reference error. The rescored tables below use the graded 80000-step
reference. The protocol was not changed: both scorings are published.

## 4. Results (price error versus steps, rescored)

| case | schedule | 27 / 52 / 102 / 202 / 402 / 802 steps | last-3 orders |
|---|---|---|---|
| FV put | uniform | 2.9e-3 1.2e-3 4.8e-4 2.0e-4 8.7e-5 3.6e-5 | 1.26 1.24 1.26 |
| | graded | 1.4e-4 5.1e-6 1.1e-6 1.4e-6 3.0e-7 1.0e-7 | −0.38 2.31 1.53 |
| | adaptive (10…239 steps) | 2.4e-3 2.1e-4 1.9e-4 5.7e-5 1.6e-5 4.2e-6 | 1.91 1.87 2.01 |
| | BE | 2.6e-2 … 9.2e-4 | 0.96 0.97 0.97 |
| benchmark put | uniform | 1.0e-3 4.7e-4 2.1e-4 9.2e-5 3.9e-5 1.6e-5 | 1.23 1.26 1.26 |
| | graded | 4.6e-4 6.0e-6 4.5e-5 1.1e-6 1.3e-7 3.7e-8 | 5.46 3.08 1.81 |
| | adaptive (14…391 steps) | 5.6e-4 3.6e-4 2.7e-5 1.9e-5 1.0e-8 9.0e-8 | 0.6 11.0 −3.2 |
| dividend-yield call | uniform | 8.5e-3 … 1.0e-4 | 1.28 1.27 1.29 |
| | graded | 4.6e-4 2.2e-5 4.1e-6 4.3e-6 1.1e-6 2.0e-7 | −0.08 1.96 2.47 |
| | adaptive (16…518 steps) | 4.1e-4 7.0e-4 2.5e-4 7.8e-5 2.3e-5 6.0e-6 | 1.72 1.81 1.92 |
| negative-rate put | uniform | 9.2e-3 … 1.3e-4 | 1.25 1.23 1.24 |
| | graded | 1.3e-4 5.5e-5 1.8e-5 6.5e-7 1.9e-7 1.8e-8 | 4.87 1.79 3.39 |
| | adaptive (16…500 steps) | 2.3e-3 1.2e-4 9.4e-5 3.9e-5 1.3e-5 3.4e-6 | 1.28 1.59 1.98 |

The adaptive columns are its six ladder levels, at the step counts shown. Delta and gamma
errors for every schedule and level are in the JSON and the predefined text output.

Steps needed to reach price error 1e-5 (predefined scoring, log-log interpolation):

| case | uniform | graded | adaptive | BE |
|---|---|---|---|---|
| FV put | not within 800 | 46 | 158 | not reached |
| benchmark put | not within 800 | 48 | 108 | not reached |
| dividend-yield call | not within 800 | 70 | 408 | not reached |
| negative-rate put | not within 800 | 106 | 301 | not reached |

## 5. Findings

- **T-1. Uniform CN-R4 converges at order ≈ 1.25 in price for American options**, in all four
  cases and at every level. This is consistent with FV Table 8.1 (ratios below 4) and with the
  known loss of smoothness at the free boundary. **No second-order claim is made for uniform
  steps.** BE is first order (0.95–0.97), as expected.
- **T-2. Graded steps (τ ∝ m²) give the most accuracy per step** in every case. They reach
  1e-5 in 46–106 steps, while uniform does not reach it within 800. Their observed orders are
  erratic: errors are not monotone between levels, from sign changes and cancellation. So no
  convergence order is claimed for the graded grid, only the measured errors.
- **T-3. Adaptive FV steps meet the second-order criterion for the FV case only** (price orders
  1.91, 1.87, 2.01; delta about 2.0). The call and negative-rate cases approach 2 at the finest
  levels (1.92, 1.98) but fail the predefined three-level criterion. The benchmark put is
  erratic. **The second-order claim is restricted to the FV case and this ladder.**
- **T-4. The adaptive selector needs dt0 refined together with dnorm.** With the default
  dt0 = 4e-3 T and dnorm = 0.025, the negative-rate put is off by 5.2e-4. With dt0 = 6.25e-5 T
  (level 4 of the ladder) the error is 2.3e-6. This is pinned in
  `test_adaptive_accuracy_depends_on_initial_step`. The engine defaults (dnorm 0.1, dt0 4e-3 T)
  are a coarse level; they are not a tolerance-controlled setting.
- **T-5. Adaptive with a cash dividend is second order but with a large constant.** For the
  American call with D = 3 at t = 0.37 on 800 nodes, the error falls about 4× per ladder level
  (3.6e-3 → 8.7e-4 → 2.1e-4 → 5.3e-5). That is about 14× the error of the same contract without
  a dividend at equal steps. The selector restarts at dt0 after each ex-date. The cause of the
  larger constant was not isolated in Phase 2 and is listed in the risk register (R-2-04).
  It is pinned as a convergence ratio in `test_adaptive_lands_on_ex_dates_and_converges`.
- **T-6. Gamma at coarse graded levels is erratic.** At ≤ 102 steps the error is about 1e-3,
  then about 1e-7 from 202 steps, in all four cases. Hypothesis, not verified: the largest
  graded steps (2× the uniform step) leave CN's undamped high-frequency modes near the free
  boundary. Greeks from graded grids should therefore use ≥ 200 steps.
- **T-7. Runtime.** At equal step counts, graded costs the same as uniform. Adaptive adds
  boundary-value bookkeeping and an M-matrix check per new step size. Its time to 1e-5 was
  0.09–0.21 s, against 0.04–0.05 s for graded, on this two-core container. These are
  report-only, hardware-dependent numbers.

## 6. Decision

The engine default stays `time_grid = "uniform"` in Phase 2, so that every Phase 1 regression
and benchmark is reproduced bit for bit. Based on T-2, graded is recommended as the default for
Phase 2V. That decision is left for approval, because it changes reported Phase 1 numbers at
fixed step counts. Adaptive remains opt-in: T-4 and T-5 show it needs a joint dt0/dnorm ladder,
and it does not beat graded at equal accuracy in these cases.
