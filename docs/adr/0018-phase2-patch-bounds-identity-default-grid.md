# ADR-0018: Capped-dividend bounds, no-exercise identity, and "auto" time grid (Phase 2 patch)

Status: accepted (Phase 2 patch, review of PR #4 at e91bf96)
Date: 2026-12-22

## 1. No-arbitrage bounds under the implemented dividend model

Model A pays min(D, S(t_d−)), between 0 and D. The Phase 2 screen assumed full payment and also
ignored the e^{−q(T − t_d)} factor when q > 0. That over-stated the European and American put
lower bounds, and the reviewer's reproduction was rejected as BELOW_BOUND.

`amopt.validation.bounds` now provides two kinds of bound (derivations in the module docstring):

- **Screening bounds.** These are model-free given the payment rule (0 ≤ paid ≤ D, S_T ≥ 0), so
  they hold for every σ.
  - European: the call lies in [max(PV_lo − K e^{−rT}, 0), S e^{−qT}]; the put lies in
    [max(K e^{−rT} − S e^{−qT}, 0), K e^{−rT}].
  - American: fixed-date exercise lower bounds, evaluated at 0, at T, before each ex-date and at
    interior stationary points. Upper bounds are S for calls and K·max(1, e^{−rT}) for puts.
- **Model-implied bounds.** These use the exact model PV(S_T), from put–call parity of the
  model-A quadrature. They are tighter, need σ, and hold for the model price only.

The quote screen uses screening bounds only, so a flagged violation is an arbitrage under any σ.
It now also checks the upper bound (new label ABOVE_BOUND, injected with probability 0 by
default). Quotes record the injected label (`flag`) separately from the screen result
(`screen_flag`); `natural_violation` marks quotes with nothing injected that still fail the
screen.

## 2. Failed engines never become truth or references

- **Generator.**
  - A failed or non-finite primary truth raises `TruthUnavailableError`.
  - A failed secondary is recorded in `Truth.secondary_failure`, with no secondary value. The
    truth is then single-method and is never scored as independent.
- **Harness.**
  - A failed or non-finite PDE, closed-form or quadrature reference raises
    `ReferenceUnavailableError`.
  - A failed lattice reference is dropped, with a note.

## 3. PDE NOT_CONVERGED (reviewer decision: keep the status)

- The policy-iteration termination and acceptance criteria are **unchanged**, and
  NOT_CONVERGED results are never accepted.
- Where early exercise is provably never optimal, `FDConfig.no_exercise_identity` (default True)
  prices the American contract by the European solve on the same grid. The conditions are: no
  applied cash dividends, and either a call with q ≤ min(r, 0) or a put with r ≤ min(q, 0).
  The derivation is in `no_exercise_identity`.
- Results on this path carry `exercise_policy = "no_early_exercise_identity"`, the condition,
  and `early_exercise_premium = 0`.
- The identity path is skipped when boundary diagnostics are requested. The Phase 2 case (deep
  ITM call, r = q = 0, graded) still returns NOT_CONVERGED on the LCP path, and the test pins
  that.
- On the 106 regression entries, the identity reproduced the previous values bit for bit; only
  the work counters changed (baseline revision 3).

## 4. Default time grid (reviewer decision: graded where demonstrated)

`FDConfig.time_grid` defaults to `"auto"`, which resolves per contract:

- **graded**: American contracts with no applied cash dividends, CN, and time_steps ≥ 200. This
  is where Phase 2C/2A demonstrated the advantage. Below 200 steps, graded gamma is erratic.
- **uniform**: everything else, i.e. European contracts, discrete cash dividends (not
  validated for graded) and coarse grids.

Explicit `"uniform"` (and `no_exercise_identity=False`) reproduces pre-patch results to 1e-12
relative: bit for bit on the same machine, with last-bit differences across interpreters (R-2-11).
A test pins two values computed from e91bf96. The resolved grid is reported in
`diagnostics["time_grid"]`.

The Phase 2 studies, harness and baselines name their grids explicitly and are unaffected.

## Amendment (review 2 of PR #4 at fb9d61c, finding 4)

The American call screening upper bound was S. That is invalid for a negative continuous
yield: with S = 100, K = 1, T = 1, r = 0, q = −0.1, the lower bound (109.517) exceeded it, and
so did the valid European price.

The bound is now S·max(1, e^{−qT}): the value of a claim to S_t paid at any time t ≤ T is at
most S e^{−qt}, since cash payments only lower it. For q ≥ 0 this is exactly S, so ordinary
bounds are unchanged; a test pins this.

Regression tests: the reproduction itself; FD American prices inside the bounds for calls and
puts over four negative-carry (r, q) pairs; unchanged bounds for q ≥ 0.
