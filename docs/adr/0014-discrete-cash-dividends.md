# ADR-0014: Discrete cash dividends (Phase 1D-C)

Status: accepted (Phase 1D), pending user approval
Date: 2026-12-21

## Context

Phase 1C supports a continuous dividend yield q only. Single-name American options are
dominated by discrete cash dividends: an American call is exercised, if at all, just before an
ex-date. The instructions require an ADR *before* implementation that settles jump conventions,
timing, spot adjustment versus jump conditions, non-positive post-dividend prices, exercise just
before the ex-date, interpolation and stability, and European versus American treatment, and that
compares candidate models without mixing conventions.

No literature source on discrete-dividend models was read in this phase, so nothing below rests on
a cited formula. Every rule is derived here from the model definition and no-arbitrage. The
QuantLib 1.40 source was read only to learn which convention its FD engine implements, so that
it can serve as an independent implementation of the *same* model.

## Candidate models

| | Model | Stock dynamics | Consequence |
|---|---|---|---|
| A | Spot drop ("piecewise GBM") | S is GBM(r - q, sigma) between ex-dates; at an ex-date t_d, S(t_d+) = S(t_d-) - D_d | sigma is the volatility of the traded price. Consistent across maturities. No closed form for European prices (the sum of a lognormal and a constant is not lognormal). |
| B | Escrowed dividend | S(t) = S*(t) + PV_t(remaining dividends), S* is GBM | European price is BSM(S* = S - PV, sigma*). sigma* is the volatility of S*, not of S, so it must change with the dividend schedule and maturity to fit one market. As a model of S it differs from A. |
| C | Continuous-yield proxy | GBM with q_eff chosen to match the forward | Gets the forward right but spreads the dividend over time. Wrong timing for American calls, which are exercised only before ex-dates. |
| D | Spot adjustment heuristics (BSM at S - PV with the S volatility) | none: a formula, not a model | Internally inconsistent: it is B's price with A's volatility. |

## Decision

1. **Model A, implemented as a jump condition in the finite-difference PDE.** It is the only
   candidate that is a model of the traded price with one volatility, and it is what QuantLib 1.40
   calls `CashDividendModel::Spot`, so an independent implementation exists. B is a different model
   and is *not* mixed in. It may be added later as a separate, explicitly labelled model; it is
   never used as a correction to A. C and D are rejected.
2. **Lattices (CRR, LR) do not support cash dividends.** Under A a tree stops recombining after an
   ex-date. Any recombining workaround is effectively B, which would mix conventions. The BSM,
   CRR and LR engines return `UNSUPPORTED` when `MarketState.cash_dividends` is non-empty. They
   never ignore a dividend silently.
3. **Timing and schedule.** A dividend is `CashDividend(time, amount)` with time in years from
   valuation on the same clock as T, amount >= 0, and times strictly increasing. Ex-dates with
   t >= T are after expiry and have no effect: they are reported in the diagnostics as ignored. An
   ex-date at exactly T counts as after expiry, because the option's payoff uses S(T) before any
   drop. Ex-dates are mandatory time levels of the PDE grid, inserted exactly, so they are never
   rounded to a neighbouring step.
4. **Jump condition (derived).** A holder of the option does not receive D. With no arbitrage the
   option price is continuous along every price path. Just before the ex-date the stock is S;
   just after it is S - D. So the European value satisfies
       V(S, t_d-) = V(S - D, t_d+).
   For an American option, exercise is possible at t_d- (cum-dividend) with payoff g(S), so
       V(S, t_d-) = max( g(S), V(S - D, t_d+) ).
   In reversed time (tau = T - t) the PDE has reached tau_d. The jump is applied first, and then
   the obstacle, which is the order QuantLib uses. Between ex-dates the American LCP is solved by
   policy iteration as before.
5. **Non-positive post-dividend prices.** If S <= D the post-dividend price would be <= 0. The
   convention is limited liability: the company pays at most S, and the post-dividend price is
   0, an absorbing state. Then V(0, t_d+) is the value of an option on a stock that stays at 0:
   European put K e^{-r tau}, European call 0, American put max(K, K e^{-r tau}), American call 0.
   QuantLib instead clamps S - D to its grid minimum, which is also near 0. The two conventions
   differ only where S <= D, which in the verification cases has negligible probability. A test
   reports any sensitivity.
6. **Interpolation** (amended in the audit patch, then in Phase 2). V(S - D, t_d+) is read off
   the log-spot grid by **PCHIP (shape-preserving piecewise cubic) in x = ln S**, the default
   since Phase 2. The cubic spline undershot below zero and broke monotonicity under stress;
   linear had 25x worse theta. See docs/phase2/dividend-interpolation.md. The audit patch had
   used a **cubic spline (not-a-knot)**. Linear interpolation (the original
   choice, and QuantLib's) keeps prices second order but gives O(1)-relative errors in the
   second differences of the post-jump data, and that made theta near an ex-date erratic
   (measured; docs/phase1d/02-audit-patch.md). Points
   S - D below the grid's smallest spot use the boundary formula of item 7 at that spot (or the
   S = 0 values of item 5).
7. **Boundaries with dividends.** The Dirichlet values are the escrowed-adjusted BSM European
   value BSM(max(S - PV_t, 0), ...) with PV_t = sum over remaining dividends of
   D_i e^{-(r - q)(t_i - t)}, and for American options max with intrinsic. This is a
   *boundary approximation only*. At the far ends the option is either worthless or linear in
   S, and there it equals model A's value, e^{-r tau}(E[S_T] - K), because
   E[S_T] = S e^{(r-q) tau} - sum D_i e^{(r-q)(T - t_i)}. The domain study measures its effect.
8a. **Theta with dividends** (audit patch). Calendar-time theta moves the valuation date
   with the calendar expiry and ex-dates fixed (each tau_i = T - t_i unchanged). It is one-sided
   backward when the forward bump would cross an ex-date. The old fixed-ex-date bump is kept
   as the diagnostic `expiry_sensitivity_dV_dT`. With ex-dates, each time segment gets at least
   8 steps.
8. **Stability.** The jump turns a smooth V into one that is non-smooth near S = D. For American
   options, the max with g(S) adds a kink at the boundary. Rannacher start-up (the configured
   number of backward-Euler half steps) is therefore restarted after every ex-date. This is a
   design choice checked empirically (convergence study), not a cited result.
9. **Verification (synthetic only).**
   - D -> 0 continuity.
   - An ex-date immediately after valuation gives V_div(S) = V_nodiv(S - D) (European) and the
     max with g(S) (American).
   - Monte Carlo of model A (exact GBM between dates, deterministic seed) for European prices,
     within 3 standard errors.
   - QuantLib FD with `Spot` dividends after Richardson on both sides.
   - Put-call parity C - P = S e^{-qT} - sum D_i e^{-r t_i - q (T - t_i)} up to the
     discretisation error (it is exact in model A only while S > D on every path).
   - American call with q = 0: exercise only at ex-date levels.
   - Huge dividends (D >= S on parts of the grid): finite, monotone, no NaN.

## Consequences

- Cash dividends are available only from the FD engine. Lattice support needs a non-recombining
  or interpolated tree, which is out of scope.
- The verification is model-consistent. It does not show that model A fits market prices, an
  empirical question that waits for WRDS data.
- Model B (escrowed) remains possible as a separately named model if a later phase needs it.
