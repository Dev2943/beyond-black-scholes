# ADR-0027: Forecasting under P with one shared repricing engine (Phase 7)

Status: proposed with Phase 7 (pending owner review)
Date: 2026-12-22

## Context

Phase 6 built pricing models under Q (ADR-0025): their drift is the carry, and their variance
parameters include risk premia. Phase 7 forecasts future option prices. The platform objective
needs European and American contracts as first-class outputs, and it needs complex methods
compared with genuinely simple ones on identical observations.

## Decision

1. **Forecasting components are P objects.** Every method declares `measure = "P"`.
   `amopt.forecasting.measures.require_p` refuses anything else, including every Phase 6 model.
2. **Methods produce scenarios, not prices.** A method maps information up to the origin to
   joint scenarios of the underlying spots and the targets' implied volatilities. One
   repricing engine turns them into prices for every method:
   - Black–Scholes with the known carry for European contracts;
   - dividend-aware American tables (1D FD, ADR-0014) for American contracts.

   Methods therefore differ only in their dynamics, and the American–European comparison
   uses matched inputs.
3. **Point-in-time access is enforced.**
   - Methods see data only through `History`, which refuses days after its cutoff.
   - There is one dividend rule: declared amounts exactly; undeclared scheduled ex-dates at the
     last declared amount, flagged as a forecast.
   - Implied volatilities are computed by us; vendor analytics are never features.
4. **Repricing grids are information-free.** American tables are centred on the strike, not on
   any spot, so the numerical grid carries no information from after the origin. The tables
   are shared by every origin, horizon and method that targets a date.
5. **Synthetic first, two worlds.** The evaluation runs on two synthetic P-worlds with different
   smile dynamics (stochastic variance with leverage, and sticky-strike between resets). This
   tests whether the methods and the tests can discriminate. It says nothing about real
   markets. (Corrected after the run: the first world was originally described as
   "sticky-moneyness"; with leverage it is not, see the specification.)

## Consequences

- A forecasting result is always `future_forecast` track, and synthetic results always carry
  the registration's disclaimer. European values computed for American contracts are synthetic
  counterfactuals.
- Architecture G (P scenarios of Q-model state variables, then Q repricing) fits this
  interface. It is Phase 8.
- The repricing tables are the synthetic market's American pricing function (max 0.0105 from
  a fine FD). On real data, observed American quotes are targets, and the table error then
  becomes a model error to report.
