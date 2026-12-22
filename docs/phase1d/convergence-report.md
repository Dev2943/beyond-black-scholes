# Phase 1D convergence, stability and cross-method report

All inputs are synthetic. The tables are copied verbatim from script output. Regenerate them with:

```
uv run --no-sync python -I scripts/phase1d/pde_studies.py
uv run --no-sync python -I scripts/phase1d/lr_studies.py
uv run --no-sync python -I scripts/phase1d/american_put_consensus.py
uv run --no-sync python -I scripts/phase1d/dividend_studies.py
uv run --no-sync python -I scripts/phase1d/peizer_pratt_check.py
uv run --no-sync python -I scripts/phase1d/quantlib_american_terminal.py
```

Raw outputs: `docs/phase1d/data/*.txt` and `*.json` (tracked in git since the audit patch). §§1–5 were generated before the audit patch; the patch does not change any result without cash dividends (re-checked: the m = 256 American put value is identical, 4.48666884). §6 was regenerated.

## 1. European PDE: time, space and domain (ATM put S = K = 100, T = 1, r = 5%, q = 2%, σ = 25%)

Time errors are measured against a fine-time solution (M = 12800) on the same x-grid, so the spatial error (1.2e-4 in V at h = 0.0025) is excluded. Theta is calendar repricing on the frozen grid.

| scheme | qty | M=25 | 50 | 100 | 200 | 400 | p1 | p2 | p3 | p4 |
|---|---|---|---|---|---|---|---|---|---|---|
| BE | value | -0.0519099 | -0.025994 | -0.0130066 | -6.506e-03 | -3.253e-03 | 1.00 | 1.00 | 1.00 | 1.00 |
| BE | delta | -5.316e-04 | -2.662e-04 | -1.332e-04 | -6.661e-05 | -3.331e-05 | 1.00 | 1.00 | 1.00 | 1.00 |
| BE | gamma | 2.487e-04 | 1.231e-04 | 6.122e-05 | 3.053e-05 | 1.525e-05 | 1.01 | 1.01 | 1.00 | 1.00 |
| BE | theta | 0.0268827 | 0.0134674 | 6.740e-03 | 3.372e-03 | 1.686e-03 | 1.00 | 1.00 | 1.00 | 1.00 |
| CN R0 | value | 0.0885058 | -0.0301144 | -3.342e-03 | 3.865e-06 | 2.015e-06 | 1.56 | 3.17 | 9.76 | 0.94 |
| CN R0 | delta | 4.817e-04 | -9.681e-05 | -4.315e-06 | 7.749e-08 | 1.977e-08 | 2.31 | 4.49 | 5.80 | 1.97 |
| CN R0 | gamma | -2.46823 | 1.2692 | 0.181978 | 2.530e-04 | -1.577e-08 | 0.96 | 2.80 | 9.49 | 13.97 |
| CN R0 | theta | -0.0552721 | 0.0301771 | 8.419e-03 | 3.126e-05 | -1.089e-06 | 0.87 | 1.84 | 8.07 | 4.84 |
| CN R2 | value | -5.583e-04 | -1.272e-04 | -3.236e-05 | -8.227e-06 | -2.053e-06 | 2.13 | 1.97 | 1.98 | 2.00 |
| CN R2 | delta | -5.896e-06 | -1.375e-06 | -3.496e-07 | -8.770e-08 | -2.188e-08 | 2.10 | 1.98 | 2.00 | 2.00 |
| CN R2 | gamma | 1.768e-04 | -9.657e-05 | -2.694e-05 | -1.005e-07 | 3.268e-09 | 0.87 | 1.84 | 8.07 | 4.94 |
| CN R2 | theta | 2.811e-04 | 6.525e-05 | 1.612e-05 | 4.164e-06 | 1.019e-06 | 2.11 | 2.02 | 1.95 | 2.03 |
| CN R4 | value | -1.569e-03 | -3.922e-04 | -9.802e-05 | -2.450e-05 | -6.120e-06 | 2.00 | 2.00 | 2.00 | 2.00 |
| CN R4 | delta | -1.629e-05 | -4.071e-06 | -1.017e-06 | -2.543e-07 | -6.353e-08 | 2.00 | 2.00 | 2.00 | 2.00 |
| CN R4 | gamma | 5.477e-06 | 1.463e-06 | 3.627e-07 | 8.933e-08 | 2.230e-08 | 1.90 | 2.01 | 2.02 | 2.00 |
| CN R4 | theta | 8.074e-04 | 2.017e-04 | 5.043e-05 | 1.261e-05 | 3.127e-06 | 2.00 | 2.00 | 2.00 | 2.01 |

**Reading.**
- BE is first order for all four quantities.
- CN without start-up (R0) is erratic: the gamma error is 2.47 at M = 25 and 1.27 at M = 50.
- Two half-steps (R2) give second order for V, Δ and Θ, but Γ is still erratic.
- Four half-steps (R4) give clean second order for V, Δ, Γ and Θ.

This is the European behaviour Giles & Carter (2006) analyse: four half-steps is the minimum for Γ.

### European put ATM, space convergence (CN R4, M = 2000; h = 0.04..0.0025)

| qty | h=.04 | .02 | .01 | .005 | .0025 | p1 | p2 | p3 | p4 |
|---|---|---|---|---|---|---|---|---|---|
| value | -0.0300636 | -7.488e-03 | -1.871e-03 | -4.677e-04 | -1.171e-04 | 2.01 | 2.00 | 2.00 | 2.00 |
| delta | 2.092e-04 | 5.220e-05 | 1.304e-05 | 3.258e-06 | 8.126e-07 | 2.00 | 2.00 | 2.00 | 2.00 |
| gamma | 4.779e-05 | 1.181e-05 | 2.946e-06 | 7.367e-07 | 1.848e-07 | 2.02 | 2.00 | 2.00 | 2.00 |

### European put ATM, domain study (h = 0.005, M = 1000)

| domain_sd | error | S_min | S_max |
|---|---|---|---|
| 3 | -4.685e-04 | 46.7666 | 213.828 |
| 4 | -4.685e-04 | 36.4219 | 274.56 |
| 5 | -4.685e-04 | 28.3654 | 352.542 |
| 6 | -4.685e-04 | 22.091 | 452.673 |
| 8 | -4.685e-04 | 13.3989 | 746.332 |
| 10 | -4.685e-04 | 8.12682 | 1230.49 |

## 2. American put PDE (S36 K40 T1 r6% σ20%)

### American put (S36 K40 T1 r6% s20%), joint refinement h = ln(K/S)/m, M = 10m, CN R4

| m | nodes | M | value | PI mean | PI max | compl. resid | M-margin | time |
|---|---|---|---|---|---|---|---|---|
| 8 | 261 | 80 | 4.48473 | 1.12195 | 3 | 6.274e-17 | 1.00038 | 0.01s |
| 16 | 519 | 160 | 4.48618 | 1.09877 | 5 | 7.728e-17 | 1.00019 | 0.02s |
| 32 | 1033 | 320 | 4.48653 | 1.10559 | 7 | 1.041e-16 | 1.00009 | 0.04s |
| 64 | 2061 | 640 | 4.48663 | 1.19782 | 11 | 1.273e-16 | 1.00005 | 0.11s |
| 128 | 4117 | 1280 | 4.48666 | 1.31201 | 16 | 1.353e-16 | 1.00002 | 0.37s |
| 256 | 8229 | 2560 | 4.48667 | 1.66354 | 26 | 1.700e-16 | 1.00001 | 1.43s |

stationary-iterate stops are reported per run in diagnostics['pi_stationary_stops']

successive-difference ratios ['4.171', '3.412', '3.341', '3.096'], observed order 1.630, Richardson 4.486673553

### American put, time refinement at h = ln(K/S)/128 (successive differences; orders)

| scheme | qty | M=1600 | d(50,100) | d(100,200) | d(200,400) | d(400,800) | d(800,1600) | p1 | p2 | p3 | p4 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| BE | value | 4.48645 | 3.088e-03 | 1.599e-03 | 8.228e-04 | 4.218e-04 | 2.155e-04 | 0.95 | 0.96 | 0.96 | 0.97 |
| BE | delta | -0.696867 | 8.489e-04 | 4.367e-04 | 2.241e-04 | 1.147e-04 | 5.853e-05 | 0.96 | 0.96 | 0.97 | 0.97 |
| BE | gamma | 0.0867366 | -1.625e-04 | -8.407e-05 | -4.316e-05 | -2.208e-05 | -1.125e-05 | 0.95 | 0.96 | 0.97 | 0.97 |
| CN R0 | value | 4.48667 | -1.062e-06 | 1.510e-05 | 1.754e-05 | 8.301e-06 | 3.843e-06 | -3.83 | -0.22 | 1.08 | 1.11 |
| CN R0 | delta | -0.696808 | 1.455e-04 | -3.842e-04 | -1.587e-04 | 1.853e-06 | 1.024e-06 | -1.40 | 1.28 | 6.42 | 0.86 |
| CN R0 | gamma | 0.0867252 | -0.0155424 | 0.0296002 | -1.397e-04 | -4.426e-04 | -1.728e-07 | -0.93 | 7.73 | -1.66 | 11.32 |
| CN R2 | value | 4.48666 | 1.568e-04 | 7.180e-05 | 3.982e-05 | 1.698e-05 | 7.348e-06 | 1.13 | 0.85 | 1.23 | 1.21 |
| CN R2 | delta | -0.696808 | 6.439e-05 | -4.527e-04 | -1.513e-04 | 4.058e-06 | 1.960e-06 | -2.81 | 1.58 | 5.22 | 1.05 |
| CN R2 | gamma | 0.0867253 | -0.0137769 | 0.0354171 | -1.030e-03 | -4.423e-04 | -3.406e-07 | -1.36 | 5.10 | 1.22 | 10.34 |
| CN R4 | value | 4.48666 | 2.627e-04 | 1.093e-04 | 5.434e-05 | 2.263e-05 | 9.653e-06 | 1.27 | 1.01 | 1.26 | 1.23 |
| CN R4 | delta | -0.696809 | 5.857e-06 | -5.026e-04 | -1.464e-04 | 5.471e-06 | 2.572e-06 | -6.42 | 1.78 | 4.74 | 1.09 |
| CN R4 | gamma | 0.0867254 | -0.0125003 | 0.0395758 | -1.676e-03 | -4.420e-04 | -4.539e-07 | -1.66 | 4.56 | 1.92 | 9.93 |

American put space refinement (M = 4000): values ['4.484977752', '4.486291736', '4.486574081', '4.486647855', '4.486666034', '4.486670549']
   orders ['2.22', '1.94', '2.02', '2.01']

### American put, domain study (h = ln(K/S)/64, M = 640); change vs domain_sd = 10

| domain_sd | value | S_min | S_max | change |
|---|---|---|---|---|
| 3 | 4.48663 | 18.9438 | 76.0142 | -3.109e-14 |
| 4 | 4.48663 | 15.4968 | 92.9223 | 1.776e-15 |
| 5 | 4.48663 | 12.6979 | 113.404 | 5.329e-15 |
| 6 | 4.48663 | 10.3874 | 138.629 | -1.776e-15 |
| 8 | 4.48663 | 6.9626 | 206.819 | 0 |
| 10 | 4.48663 | 4.66698 | 308.551 | 0 |

**Reading.**
- **Space:** second order (1.94–2.22).
- **Time:** about first order for every scheme. BE gives 0.95–0.97. CN with 0, 2 or 4 half-steps gives about 1.0–1.3 once asymptotic. None reaches second order, and the start-up choice barely matters for American values.
- **Greeks:** CN Δ and Γ oscillate when k/h² is large (M ≤ 400 at h = 8.2e-4) and settle for M ≥ 800. BE is smooth but first order.
- **Domain:** no effect beyond domain_sd = 3 (changes ≤ 3e-14).
- **Policy iteration:** 1.1–1.7 linear solves per step on average, at most 26 on 8,229 nodes; complementarity residual ≤ 1.7e-16.

## 3. American put benchmark: converged estimates

| method | estimate |
|---|---|
| amopt PDE: space Richardson (m = 128, 256 at M = 8000; order 2 verified) 4.486673384, plus time correction 9.83e-07 (observed time order 1.234 from M = 2000/4000/8000) | 4.486674368 |
| amopt LR, first-order Richardson n = 25601/51201 | 4.486674560 |
| QuantLib FD, 2 V(8000) − V(4000) | 4.486674423 |
| amopt CRR odd/even average n = 40000/40001 (unextrapolated) | 4.486676587 |

Spread of the three extrapolated estimates: **1.93e-07**.

The benchmark register entry was promoted on this basis (revision 3: 4.486674 ± 5e-6, independently reproduced). The `pytest -m benchmark` evaluation reproduces it with LR (12801/25601) and the PDE joint refinement (m = 64/128/256) at CI cost.

## 4. Leisen-Reimer regimes, CRR comparison, runtime and memory

European put (S = 100, r = 5%, q = 2%, σ = 25%). Errors are against BSM, and the LR order is per doubling of n, i.e. log₂(e_n/e_4n)/2.

| T | K | LR err n=101 | 401 | 1601 | order(101->401) | order(401->1601) | CRR err n=100 | 400 | 1600 |
|---|---|---|---|---|---|---|---|---|---|
| 0.1 | 80.0 | 2.097e-06 | 1.340e-07 | 8.423e-09 | 1.98 | 2.0 | -3.380e-04 | -6.635e-05 | -1.186e-05 |
| 0.1 | 100.0 | -1.553e-05 | -9.966e-07 | -6.271e-08 | 1.98 | 2.0 | -7.851e-03 | -1.965e-03 | -4.913e-04 |
| 0.1 | 120.0 | 6.894e-06 | 4.403e-07 | 2.768e-08 | 1.98 | 2.0 | -5.507e-04 | -3.936e-04 | -8.159e-05 |
| 1.0 | 80.0 | 6.603e-06 | 4.156e-07 | 2.602e-08 | 1.99 | 2.0 | 9.810e-03 | -2.073e-03 | -1.520e-04 |
| 1.0 | 100.0 | -4.594e-05 | -2.948e-06 | -1.855e-07 | 1.98 | 2.0 | -0.024152019306033168 | -6.044e-03 | -1.511e-03 |
| 1.0 | 120.0 | -2.328e-05 | -1.499e-06 | -9.440e-08 | 1.98 | 1.99 | 0.012963027746163647 | 2.108e-03 | 9.366e-04 |
| 5.0 | 80.0 | -2.707e-05 | -1.746e-06 | -1.100e-07 | 1.98 | 1.99 | -0.03362565872240353 | -8.153e-03 | -1.909e-03 |
| 5.0 | 100.0 | -7.583e-05 | -4.869e-06 | -3.064e-07 | 1.98 | 2.0 | -0.04761524850183463 | -0.011915100786330513 | -2.979e-03 |
| 5.0 | 120.0 | -9.417e-05 | -6.044e-06 | -3.803e-07 | 1.98 | 2.0 | 0.03318742663460128 | 4.327e-03 | 2.474e-03 |

| T | K | LR n=3201 | order | order | order | monotone |
|---|---|---|---|---|---|---|
| 0.25 | 90.0 | 1.1837204537980517 | 0.99 | 0.94 | 1.01 | True |
| 0.25 | 100.0 | 4.639324190968685 | 0.81 | 1.0 | 0.93 | True |
| 0.25 | 110.0 | 11.19829464063766 | 1.13 | 1.2 | 0.74 | True |
| 1.0 | 90.0 | 4.365104948127201 | 0.69 | 1.09 | 0.84 | True |
| 1.0 | 100.0 | 8.565221218109434 | 1.63 | 0.93 | 1.66 | True |
| 1.0 | 110.0 | 14.428588441752739 | 1.01 | 0.94 | 1.07 | True |
| 3.0 | 90.0 | 8.5560016704604 | 1.36 | 0.94 | 1.22 | True |
| 3.0 | 100.0 | 13.048696224780386 | 1.11 | 1.0 | 1.07 | True |
| 3.0 | 110.0 | 18.580744975065013 | 1.03 | 0.66 | 1.12 | True |

| engine | value | error vs 4.486674 | time | peak traced memory |
|---|---|---|---|---|
| LR n=1001 | 4.48618803 | -4.86e-04 | 12.6 ms | 0.11 MB |
| CRR n=1000 | 4.48683715 | +1.63e-04 | 12.6 ms | 0.11 MB |
| LR n=4001 | 4.48656035 | -1.14e-04 | 102.7 ms | 0.42 MB |
| CRR n=4000 | 4.48671153 | +3.75e-05 | 99.9 ms | 0.42 MB |
| LR n=16001 | 4.48664565 | -2.83e-05 | 1345.3 ms | 1.68 MB |
| CRR n=16000 | 4.48668433 | +1.03e-05 | 721.5 ms | 1.68 MB |
| PDE m=64, M=640, nodes=2061 | 4.48662843 | -4.56e-05 | 103.3 ms | 2.87 MB |
| PDE m=128, M=1280, nodes=4117 | 4.48665898 | -1.50e-05 | 353.9 ms | 5.71 MB |
| PDE m=256, M=2560, nodes=8229 | 4.48666884 | -5.16e-06 | 1268.6 ms | 11.41 MB |

**Reading.**
- European LR is second order in every regime (1.98–2.00), with no odd/even oscillation. Its errors are 10²–10⁴ times smaller than CRR's at equal n.
- American LR is first order and monotone in all 9 regimes. Successive-difference orders are 0.66–1.66; second order is not observed.
- For the benchmark put, single-n CRR is *more* accurate than LR at n = 1000–16000 (+1.6e-4 vs −4.9e-4 at n ≈ 1000). LR's practical advantage is that its error is monotone and extrapolable.
- Memory: lattices O(n) (1.7 MB at n = 16001); PDE O(N) (11 MB at 8,229 nodes, including the per-step arrays).
- Runtime (one core, timings vary by about 20% between runs): PDE m = 256 reaches −5.2e-6 in about 1.3 s; LR n = 16001 reaches −2.8e-5 in about 1.3 s.

## 5. Negative rates and dividend yields (PDE N = M = 2000 vs LR first-order extrapolation)

### Negative-rate and dividend cases: PDE (N = M = 2000) vs LR first-order extrapolation

| case | status | PDE | LR extrap. | PDE - LR | EEP (PDE) | bounded dates | multi-segment dates | convection | compl. resid |
|---|---|---|---|---|---|---|---|---|---|
| call DCR r<q<0 | OK | 8.58158 | 8.58179 | -2.140e-04 | 0.507622 | 2002 | 0 | central | 5.728e-16 |
| put DCR q<r<0 | OK | 8.58163 | 8.58179 | -1.631e-04 | 0.507619 | 2002 | 0 | central | 6.256e-16 |
| put r<0, q=0 | OK | 10.508 | 10.5081 | -8.617e-05 | 0 | 0 | 0 | central | 5.672e-16 |
| call q=8% | OK | 9.69599 | 9.69615 | -1.624e-04 | 0.618362 | 0 | 0 | central | 2.048e-17 |
| put q=8% | OK | 8.40499 | 8.40509 | -1.015e-04 | 7.810e-06 | 0 | 0 | central | 3.812e-16 |

**Reading.**
- PDE − LR differences of 0.9–2.1e-4 are the PDE's own error at N = M = 2000 on wide domains. After Richardson on both sides, amopt PDE and QuantLib FD agree within 3.6e-5 on these cases (reference test).
- Both double-continuation cases show bounded exercise intervals on every date with exercise, and no multi-segment date.
- The put with r < 0, q = 0 has an early-exercise premium of exactly 0, as theory requires.

## 6. Discrete cash dividends (ADR-0014): convergence with and without the Rannacher restart

Regenerated after the audit patch (cubic-spline jump, at least 8 steps per segment). S = K = 100, T = 1, r = 5%, σ = 25%, dividends 2.0 at 110/365 and 292/365; joint refinement N = M = 250…4000.

| variant | contract | V(4000) | value orders | gamma orders |
|---|---|---|---|---|
| restart | call european | 10.22463992 | [2.0, 2.0, 2.0] | [2.0, 2.0, 2.0] |
| restart | put european | 9.23924963 | [2.0, 2.0, 2.0] | [2.0, 2.0, 2.0] |
| restart | call american | 10.44127502 | [2.18, 1.76, 2.06] | [2.19, 1.76, 2.07] |
| restart | put american | 9.56289773 | [1.93, 1.92, 1.84] | [1.91, 1.88, 1.83] |
| no_restart | call european | 10.22464008 | [2.0, 2.0, 2.0] | [2.0, 2.0, 2.0] |
| no_restart | put european | 9.23924977 | [2.0, 2.0, 2.0] | [2.0, 2.0, 2.0] |
| no_restart | call american | 10.44127520 | [2.19, 1.76, 2.07] | [2.2, 1.76, 2.07] |
| no_restart | put american | 9.56289789 | [1.93, 1.92, 1.84] | [1.91, 1.88, 1.82] |

**Reading.**
- **Orders:** 2.00 for European prices and gammas. For American options 1.76–2.19 (call) and 1.82–1.93 (put).
- **Before the audit patch** (linear interpolation) the orders were irregular: the American put was about 1.3, and the European coarse-level orders ranged 1.0–6.3.
- **Rannacher restart** after each ex-date: values change by ≤ 2e-7 and the orders are unchanged. **No measurable benefit is observed.** The restart is kept as a conservative default, recorded as a finding and not as a justification.
- **Independent checks** (unit and reference tests):
  - Monte Carlo of the same model within 3 SE;
  - QuantLib FD's Spot model within 4e-5 after Richardson;
  - ex-date at 0⁺ equals BSM(S − D);
  - parity;
  - American call (q = 0) exercise only just before ex-dates;
  - huge-dividend limits;
  - calendar theta against independent quadrature (02-audit-patch.md).

## 7. Peizer-Pratt inversion and the QuantLib terminal-date observation

- See literature.md, L-LR-4: an O(n⁻²) inversion error.
- See quantlib-american-terminal.md: on every affected n, QuantLib 1.40 reproduces to ≤ 2.6e-11 a lattice with the terminal payoff dropped.

