# Phase 2 harness summary (generated)

config sha256 `9172cd23041ab300`, 176 cases, 3808 rows, 1027 s wall. SYNTHETIC numerical cases only.

## Coverage and structured failures (finest level)

| engine | cases | OK | UNSUPPORTED | other statuses | capability mismatches |
|---|---|---|---|---|---|
| bsm | 176 | 83 | 92 | {'UNDERFLOW': 1} | 0 |
| crr | 176 | 168 | 8 | - | 0 |
| lr | 176 | 168 | 8 | - | 0 |
| fd_uniform | 176 | 176 | 0 | - | 0 |
| fd_graded | 176 | 175 | 0 | {'NOT_CONVERGED': 1} | 0 |
| baw | 176 | 40 | 136 | - | 0 |

## Finest-level price error vs independent reference

Errors are engine minus reference. Results scored against a same-family reference (American with cash dividends: PDE engines vs PDE reference) are **self-consistency** and are excluded here; they are listed separately.

| engine | kind | n | median abs | p90 | p99 | max abs | pass (tol) | worst case |
|---|---|---|---|---|---|---|---|---|
| crr | discretisation | 168 | 3.1e-04 | 1.9e-03 | 4.8e-03 | 7.7e-03 | 139/168 | p06-put-american (m=0.60 T=10 sigma=0.9 r=0.08 q=0.06) |
| lr | discretisation | 168 | 1.5e-07 | 1.4e-04 | 5.1e-03 | 1.3e-02 | 166/168 | p06-put-american (m=0.60 T=10 sigma=0.9 r=0.08 q=0.06) |
| fd_uniform | discretisation | 172 | 5.2e-05 | 2.8e-04 | 1.5e-02 | 3.9e-02 | 167/172 | p34-call-european (m=1.25 T=10 sigma=0.9 r=0 q=0.02) |
| fd_graded | discretisation | 171 | 5.2e-05 | 2.6e-04 | 1.5e-02 | 3.9e-02 | 166/171 | p34-call-european (m=1.25 T=10 sigma=0.9 r=0 q=0.02) |
| baw | approximation | 40 | 4.4e-03 | 5.0e-01 | 2.3e+00 | 2.5e+00 | n/a (approximation) | p06-call-american (m=0.60 T=10 sigma=0.9 r=0.08 q=0.06) |

The closed form is checked against a 60-digit mpmath evaluation of the same formula: a floating-point accuracy check, not an independent method. Within 64 eps x condition scale: 83/83; max |err| / bound = 0.03.

**Self-consistency only (no independent reference):** fd_uniform:p42-call-american -1.3e-04, fd_graded:p42-call-american -1.3e-04, fd_uniform:p42-put-american -1.8e-04, fd_graded:p42-put-american -1.4e-04, fd_uniform:p43-call-american -3.2e-05, fd_graded:p43-call-american -3.2e-05, fd_uniform:p43-put-american -7.2e-05, fd_graded:p43-put-american -5.7e-05

## Failing (|error| > tol) finest-level results, all listed

| engine | case | tags | error | tol | ref method | u_ref |
|---|---|---|---|---|---|---|
| fd_uniform | p34-call-european | m=1.25 T=10 sigma=0.9 r=0 q=0.02 | -3.88e-02 | 8.7e-03 | mpmath_closed_form | 0.0e+00 |
| fd_graded | p34-call-european | m=1.25 T=10 sigma=0.9 r=0 q=0.02 | -3.87e-02 | 8.7e-03 | mpmath_closed_form | 0.0e+00 |
| fd_uniform | p06-call-european | m=0.60 T=10 sigma=0.9 r=0.08 q=0.06 | -1.16e-02 | 2.7e-03 | mpmath_closed_form | 0.0e+00 |
| fd_graded | p06-call-european | m=0.60 T=10 sigma=0.9 r=0.08 q=0.06 | -1.16e-02 | 2.7e-03 | mpmath_closed_form | 0.0e+00 |
| fd_uniform | p33-call-european | m=1.25 T=10 sigma=0.45 r=-0.03 q=0.06 | -5.54e-03 | 2.5e-03 | mpmath_closed_form | 0.0e+00 |
| fd_graded | p33-call-european | m=1.25 T=10 sigma=0.45 r=-0.03 q=0.06 | -5.54e-03 | 2.5e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p41-put-european | m=1.00 T=2 sigma=0.25 r=-0.02 q=-0.06 | -2.43e-03 | 1.1e-03 | mpmath_closed_form | 0.0e+00 |
| lr | p06-put-american | m=0.60 T=10 sigma=0.9 r=0.08 q=0.06 | -1.30e-02 | 6.8e-03 | fd_bsm_graded_ref | 1.2e-04 |
| crr | p33-call-european | m=1.25 T=10 sigma=0.45 r=-0.03 q=0.06 | -4.12e-03 | 2.5e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p31-put-european | m=1.25 T=1 sigma=0.9 r=0.03 q=0.06 | -4.12e-03 | 2.8e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p32-put-european | m=1.25 T=3 sigma=0.45 r=0.08 q=0.02 | +1.94e-03 | 1.4e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p17-put-european | m=0.95 T=10 sigma=0.2 r=0.03 q=0.02 | +2.30e-03 | 1.7e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p31-put-american | m=1.25 T=1 sigma=0.9 r=0.03 q=0.06 | -3.99e-03 | 3.0e-03 | fd_bsm_graded_ref | 9.1e-05 |
| crr | p16-call-european | m=0.95 T=3 sigma=0.2 r=0 q=0 | -1.48e-03 | 1.1e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p16-call-american | m=0.95 T=3 sigma=0.2 r=0 q=0 | -1.48e-03 | 1.1e-03 | european_identity_mpmath | 0.0e+00 |
| crr | p13-call-american | m=0.95 T=0.25 sigma=0.45 r=-0.03 q=0 | +1.38e-03 | 1.0e-03 | fd_bsm_graded_ref | 2.1e-05 |
| fd_uniform | p06-call-american | m=0.60 T=10 sigma=0.9 r=0.08 q=0.06 | -7.98e-03 | 6.1e-03 | leisen_reimer_richardson_ref | 1.2e-03 |
| fd_graded | p06-call-american | m=0.60 T=10 sigma=0.9 r=0.08 q=0.06 | -7.96e-03 | 6.1e-03 | leisen_reimer_richardson_ref | 1.2e-03 |
| crr | p14-call-american | m=0.95 T=0.25 sigma=0.45 r=0 q=0.06 | +1.36e-03 | 1.0e-03 | fd_bsm_graded_ref | 2.2e-05 |
| crr | p13-call-european | m=0.95 T=0.25 sigma=0.45 r=-0.03 q=0 | +1.26e-03 | 1.0e-03 | mpmath_closed_form | 0.0e+00 |
| fd_uniform | p34-call-american | m=1.25 T=10 sigma=0.9 r=0 q=0.02 | -2.25e-02 | 1.8e-02 | leisen_reimer_richardson_ref | 4.3e-03 |
| crr | p14-call-european | m=0.95 T=0.25 sigma=0.45 r=0 q=0.06 | +1.24e-03 | 1.0e-03 | mpmath_closed_form | 0.0e+00 |
| fd_graded | p34-call-american | m=1.25 T=10 sigma=0.9 r=0 q=0.02 | -2.23e-02 | 1.8e-02 | leisen_reimer_richardson_ref | 4.3e-03 |
| crr | p41-call-european | m=1.00 T=2 sigma=0.25 r=-0.02 q=-0.06 | -2.43e-03 | 2.0e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p41-call-american | m=1.00 T=2 sigma=0.25 r=-0.02 q=-0.06 | -2.43e-03 | 2.0e-03 | european_identity_mpmath | 0.0e+00 |
| crr | p30-put-european | m=1.25 T=1 sigma=0.45 r=0.08 q=0.06 | -1.17e-03 | 1.0e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p21-call-european | m=1.00 T=1 sigma=0.2 r=0.08 q=0.06 | -1.17e-03 | 1.0e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p21-put-european | m=1.00 T=1 sigma=0.2 r=0.08 q=0.06 | -1.17e-03 | 1.0e-03 | mpmath_closed_form | 0.0e+00 |
| lr | p33-call-american | m=1.25 T=10 sigma=0.45 r=-0.03 q=0.06 | -6.27e-03 | 5.4e-03 | fd_bsm_graded_ref | 5.8e-04 |
| crr | p21-call-american | m=1.00 T=1 sigma=0.2 r=0.08 q=0.06 | -1.17e-03 | 1.0e-03 | fd_bsm_graded_ref | 1.4e-05 |
| crr | p06-put-american | m=0.60 T=10 sigma=0.9 r=0.08 q=0.06 | -7.72e-03 | 6.8e-03 | fd_bsm_graded_ref | 1.2e-04 |
| crr | p17-call-european | m=0.95 T=10 sigma=0.2 r=0.03 q=0.02 | +2.30e-03 | 2.1e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p11-call-european | m=0.80 T=0.25 sigma=0.9 r=0.08 q=0.02 | -1.09e-03 | 1.0e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p10-call-european | m=0.80 T=0.25 sigma=0.9 r=0.03 q=0 | -1.08e-03 | 1.0e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p10-call-american | m=0.80 T=0.25 sigma=0.9 r=0.03 q=0 | -1.08e-03 | 1.0e-03 | european_identity_mpmath | 0.0e+00 |
| crr | p33-call-american | m=1.25 T=10 sigma=0.45 r=-0.03 q=0.06 | -5.72e-03 | 5.4e-03 | fd_bsm_graded_ref | 5.8e-04 |
| crr | p13-put-european | m=0.95 T=0.25 sigma=0.45 r=-0.03 q=0 | +1.26e-03 | 1.2e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p13-put-american | m=0.95 T=0.25 sigma=0.45 r=-0.03 q=0 | +1.28e-03 | 1.2e-03 | fd_bsm_graded_ref | 1.8e-05 |
| crr | p09-call-european | m=0.80 T=0.25 sigma=0.9 r=-0.03 q=0.02 | -1.03e-03 | 1.0e-03 | mpmath_closed_form | 0.0e+00 |
| crr | p32-put-american | m=1.25 T=3 sigma=0.45 r=0.08 q=0.02 | +1.71e-03 | 1.7e-03 | fd_bsm_graded_ref | 5.8e-05 |
| crr | p14-put-european | m=0.95 T=0.25 sigma=0.45 r=0 q=0.06 | +1.24e-03 | 1.2e-03 | mpmath_closed_form | 0.0e+00 |

## Worst-case finest-level |error| by regime (discretisation engines)

| m | crr | lr | fd_uniform | fd_graded |
|---|---|---|---|---|
| 0.60 | 7.7e-03 | 1.3e-02 | 1.2e-02 | 1.2e-02 |
| 0.80 | 1.1e-03 | 2.1e-04 | 2.4e-04 | 2.2e-04 |
| 0.90 | 3.1e-04 | 2.8e-04 | 4.9e-05 | 4.2e-05 |
| 0.95 | 2.3e-03 | 1.7e-03 | 3.1e-04 | 2.6e-04 |
| 1.00 | 2.4e-03 | 1.4e-04 | 2.8e-04 | 2.2e-04 |
| 1.05 | 9.0e-04 | 2.0e-05 | 1.3e-04 | 1.3e-04 |
| 1.11 | nan | nan | 5.8e-05 | 5.8e-05 |
| 1.25 | 5.7e-03 | 6.3e-03 | 3.9e-02 | 3.9e-02 |
| 1.60 | 3.2e-07 | 2.0e-08 | 1.1e-06 | 1.1e-06 |

| T | crr | lr | fd_uniform | fd_graded |
|---|---|---|---|---|
| 0.02 | 2.4e-04 | 3.5e-06 | 9.1e-07 | 4.4e-07 |
| 0.25 | 1.4e-03 | 4.6e-04 | 2.4e-04 | 2.2e-04 |
| 0.5 | nan | nan | 5.8e-05 | 5.8e-05 |
| 1 | 4.1e-03 | 6.6e-04 | 1.0e-03 | 1.0e-03 |
| 2 | 2.4e-03 | 1.4e-04 | 2.8e-04 | 2.2e-04 |
| 3 | 1.9e-03 | 4.7e-04 | 4.4e-04 | 3.5e-04 |
| 10 | 7.7e-03 | 1.3e-02 | 3.9e-02 | 3.9e-02 |

| sigma | crr | lr | fd_uniform | fd_graded |
|---|---|---|---|---|
| 0.05 | 1.0e-03 | 9.2e-05 | 1.9e-04 | 1.9e-04 |
| 0.2 | 2.3e-03 | 1.7e-03 | 3.1e-04 | 2.6e-04 |
| 0.25 | 2.4e-03 | 1.4e-04 | 2.8e-04 | 2.2e-04 |
| 0.3 | nan | nan | 1.4e-04 | 1.4e-04 |
| 0.45 | 5.7e-03 | 6.3e-03 | 5.5e-03 | 5.5e-03 |
| 0.9 | 7.7e-03 | 1.3e-02 | 3.9e-02 | 3.9e-02 |

| r | crr | lr | fd_uniform | fd_graded |
|---|---|---|---|---|
| -0.03 | 5.7e-03 | 6.3e-03 | 5.5e-03 | 5.5e-03 |
| -0.02 | 2.4e-03 | 1.4e-04 | 2.8e-04 | 2.2e-04 |
| 0 | 1.9e-03 | 8.2e-04 | 3.9e-02 | 3.9e-02 |
| 0.03 | 4.1e-03 | 1.7e-03 | 1.0e-03 | 1.0e-03 |
| 0.04 | nan | nan | 1.4e-04 | 1.4e-04 |
| 0.06 | 3.1e-04 | 2.8e-04 | 4.9e-05 | 4.2e-05 |
| 0.08 | 7.7e-03 | 1.3e-02 | 1.2e-02 | 1.2e-02 |

| q | crr | lr | fd_uniform | fd_graded |
|---|---|---|---|---|
| -0.06 | 2.4e-03 | 1.4e-04 | 2.8e-04 | 2.2e-04 |
| 0 | 1.6e-03 | 6.6e-04 | 3.1e-04 | 2.5e-04 |
| 0.02 | 2.3e-03 | 1.7e-03 | 3.9e-02 | 3.9e-02 |
| 0.06 | 7.7e-03 | 1.3e-02 | 1.2e-02 | 1.2e-02 |

## Observed convergence order (price; median over cases of the last two ladder steps; IQR in brackets)

| engine | european | american |
|---|---|---|
| crr | 0.99 [-0.05, 1.50] (n=166) | 0.99 [0.00, 1.52] (n=154) |
| lr | 2.00 [2.00, 2.00] (n=166) | 0.96 [-0.03, 1.26] (n=154) |
| fd_uniform | 2.00 [1.99, 2.01] (n=174) | 2.00 [1.88, 2.01] (n=156) |
| fd_graded | 2.00 [1.99, 2.01] (n=174) | 2.00 [1.97, 2.02] (n=156) |

## Greeks at the finest level (independent references only)

| engine | greek | n | median abs err | p90 | max abs | pass |
|---|---|---|---|---|---|---|
| crr | delta | 168 | 1.8e-05 | 5.9e-05 | 6.2e-04 | 168/168 |
| crr | gamma | 168 | 1.9e-06 | 1.5e-05 | 1.2e-03 | 167/168 |
| crr | theta | 168 | 1.0e-03 | 9.0e-03 | 2.1e-02 | 167/168 |
| lr | delta | 168 | 2.4e-05 | 8.5e-05 | 6.3e-04 | 168/168 |
| lr | gamma | 168 | 2.2e-06 | 2.0e-05 | 9.2e-04 | 167/168 |
| lr | theta | 168 | 4.2e-07 | 2.8e-04 | 2.1e-02 | 167/168 |
| fd_uniform | delta | 168 | 1.4e-06 | 9.4e-06 | 1.7e-04 | 168/168 |
| fd_uniform | gamma | 168 | 1.1e-07 | 1.2e-06 | 1.7e-05 | 168/168 |
| fd_uniform | theta | 168 | 6.1e-05 | 2.9e-04 | 7.6e-03 | 168/168 |
| fd_graded | delta | 167 | 1.4e-06 | 9.5e-06 | 1.7e-04 | 167/167 |
| fd_graded | gamma | 167 | 1.1e-07 | 1.2e-06 | 1.6e-05 | 167/167 |
| fd_graded | theta | 167 | 6.5e-05 | 2.5e-04 | 7.5e-03 | 167/167 |

## Early-exercise premium error at the finest level (American, independent)

| engine | n | median abs | max abs |
|---|---|---|---|
| crr | 84 | 7.6e-06 | 8.3e-03 |
| lr | 84 | 4.0e-06 | 1.3e-02 |
| fd_uniform | 84 | 1.6e-08 | 1.6e-02 |
| fd_graded | 83 | 1.9e-08 | 1.6e-02 |

## BAW model approximation error (separate from discretisation error)

n = 40; |BAW - reference|: median 4.4e-03, p90 5.0e-01, max 2.5e+00; relative median 2.1e-03, max 1.2e+05. Within the paper's recommended range (T <= 1): n = 32, max 1.4e-01.

## Runtime (median seconds per pricing call) and peak traced memory

Report-only: measured on a 2-core container with two worker processes; no runtime threshold is enforced anywhere.

| engine | L0 | L1 | L2 | L3 | L4 | peak MiB at finest |
|---|---|---|---|---|---|---|
| bsm | 3.36e-04 (n=0) | - | - | - | - | 0.02 |
| crr | 1.44e-03 (n=100) | 1.74e-03 (n=200) | 4.05e-03 (n=400) | 5.95e-03 (n=800) | 1.28e-02 (n=1600) | 0.16 |
| lr | 1.27e-03 (n=101) | 1.52e-03 (n=201) | 2.77e-03 (n=401) | 5.66e-03 (n=801) | 1.29e-02 (n=1601) | 0.16 |
| fd_uniform | 5.26e-03 (n=100) | 1.12e-02 (n=200) | 1.96e-02 (n=400) | 4.79e-02 (n=800) | 1.30e-01 (n=1600) | 6.70 |
| fd_graded | 5.13e-03 (n=100) | 9.54e-03 (n=200) | 1.94e-02 (n=400) | 3.37e-02 (n=800) | 1.01e-01 (n=1600) | 7.05 |
| baw | 1.42e-03 (n=0) | - | - | - | - | - |
