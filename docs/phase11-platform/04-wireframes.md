# 4. Dashboard wireframes

Low-fidelity screens, generated as SVG (in `wireframes/`, by `wireframes/generate_wireframes.py.txt`: run it as `python3 generate_wireframes.py.txt <output dir>`; standard library only). Every number is illustrative and every
screen is stamped so, except the calculator's prices and timings, which are real `amopt` outputs
(§1.6, §3.3). The screens follow the Lab's stack and layout conventions, but the visual design
is open.

**Shown on every screen:**
- **A provenance banner** from the API's `provenance` block: data class, session, publication
  time and source. Delayed or synthetic data can never look live or real.
- **"Educational research tool · not investment advice".**
- **The underlying switch** (SPY American / SPX European).

## 4.1 Option chain

![Option chain](wireframes/01-chains.svg)

- One expiry at a time: calls, strike, puts.
- For each contract: bid, ask, mid, **our** IV, delta, and fair value from the selected model.
- *Diff* is fair value minus mid. It is green inside the bid-ask spread and red outside.
- The header shows the forward (for SPX, the put-call-parity forward, never an index feed), the
  Treasury rate, days to expiry with AM/PM settlement, and the counts of quotes kept and
  rejected.
- **What it does not show:** forecasts. The chain is measure Q only.

## 4.2 Contract detail

![Contract detail](wireframes/02-contract.svg)

- **Market against theory:** the observed bid-ask band and mid, beside each model's fair value
  (FD with our IV, the European equivalent, calibrated Heston, BAW).
- **Greeks:** with the engine, the IV used and its status.
- **European against American:** same inputs. The early-exercise premium and the de-Americanized
  IV are labelled model-implied (counterfactual).
- **History:** the market mid and fair values over the published sessions.
- **Dividends:** before expiry, with status `declared`, `scheduled` or `forecast`; only declared
  amounts enter prices.
- **Provenance:** in full.

## 4.3 Forecasts

![Forecasts](wireframes/03-forecasts.svg)

- **A permanent warning:** "Forecast (measure P): a predictive distribution of the price on a
  future session, not a fair value."
- **Horizons:** 1 or 5 sessions, from the origin session's close to the target, on the exchange
  calendar.
- **Fan chart:** 50% and 90% intervals per method, and the realized value once the target
  session is published.
- **Method list:** from the model registry, with badges `BENCHMARK`, `VALIDATED` (promoted by
  the registered rule) and `NOT VALIDATED` (off by default). If Phase 10 promotes nothing, the
  benchmarks are the forecasts.
- **Quantile table:** with each method's status and its *live* coverage once scored. The cells
  stay empty (—) until targets have been observed; no track record is invented.

## 4.4 Volatility surface

![Volatility surface](wireframes/04-surface.svg)

- **Smiles by expiry:** the fit (SVI or SSVI) against our observed IVs.
- **Total-variance heatmap** and the **ATM term structure**.
- **Static-arbitrage diagnostics** from `amopt.volsurface.arbitrage`: butterfly and calendar
  violations on a stated finite grid, quotes used and rejected, and fit error.

## 4.5 Model performance

![Model performance](wireframes/05-performance.svg)

Two tabs that are never merged:
- **Research results** (retrospective, registered). These are aggregates from the research
  release bundle: registration id and period, CRPS, coverage, interval width, and the DM test
  against the benchmark with Holm-adjusted p. Holdout results appear only if and when you
  open the holdout.
- **Live track record** (prospective). These are scored on platform data since launch.

Every cell in the sketch is a placeholder. Nothing here is a result, and none will exist
until you approve the Phase 10 report.

## 4.6 Calculator

![Calculator](wireframes/06-calculator.svg)

- **No market data.** The visitor's inputs: right, exercise, S, K, T, r, q, σ, and cash
  dividends.
- **Results per engine:** BSM, BAW, CRR, LR, FD and Heston, with prices, Greeks, status and
  time.
- **European against American:** with the early-exercise premium and the exercise boundary.
- **IV from a price:** with the ADR-0009 status. A price outside the no-arbitrage bounds returns
  a status, never an IV.

## 4.7 Not drawn yet

- **Models page:** the registry, with each model's assumptions, measure, release status and
  evidence hash.
- **Mobile layouts:** tables collapse to cards; charts keep their labels.
- **Accessibility:** colour is never the only signal (*Diff* also has a sign); charts have
  text summaries; keyboard navigation.
