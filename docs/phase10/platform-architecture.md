# Platform architecture specification (prepared; nothing deployed)

Beyond Black-Scholes is to become a free, public options research and forecasting
platform. This document specifies the architecture. **No public service is deployed, and no
WRDS data is redistributed.** The research results so far (Phases 7–9; Phase 10A pending)
show no advanced forecasting model beating simple benchmarks. The design therefore makes
the platform useful **without** one.

## 1. What a user can do

1. Choose a listed American or European option (an underlying, then an expiry, a strike
   and a right).
2. See the observed market quote, with its time and source.
3. Compare fair values across validated pricing models, under matched assumptions (same
   spot, curve, dividends and volatility input): Black-Scholes, FD and COS American and
   European engines, Heston, and others.
4. See the forecast of the future mid at 1 and 5 trading days: a median and 50/80/95%
   intervals from the method the evaluation selected, or from a benchmark when nothing was
   selected.
5. See historical forecast performance per method, style and horizon: CRPS, coverage,
   availability, with the experiment that produced them.
6. Examine Greeks, implied volatility (our own inversion), dividends known at the time,
   and the early-exercise premium.
7. Compare American against European exercise under matched inputs (the same contract
   priced both ways).

## 2. Components

```
 market data providers --> MarketDataPort (adapters) --> normalization + quality screens
                                                              |
                                  point-in-time store (quotes, spots, curves, dividends)
                                         |                                  |
                                  PricingService                    ForecastService
                           (validated engines only)        (eligible methods; nightly)
                                         |                                  |
                                  Model registry and eligibility <-- evaluation history
                                         |
                                API (read-only, cached) --> web client (later phase)
```

- **MarketDataPort** (`amopt.data.adapters.protocol` already defines a provider protocol).
  Every provider implements: listings (contract terms with persistent identity, exercise
  style and settlement), quotes (bid, ask, times, publication time), underlying prices,
  zero curves, and dividends with declaration timestamps. Adapters normalize into the
  existing schemas (`amopt.data.schema`) and run the existing quality screens. The rest of
  the platform never sees a provider-specific field. Providers can be swapped without
  touching the pricing or forecasting code.
- **Point-in-time store:** every row keeps its observation time, publication time and
  vintage, as in research. A forecast for origin t may read only rows published by t (the
  Phase 8–9 guards).
- **PricingService:** only engines that passed the pricing acceptance track. Inputs are
  explicit, and each output carries the engine, its version and a numerical status.
- **ForecastService:** runs nightly after the vendor's publication time. It produces each
  eligible contract's predictive distribution and status (GENUINE, FALLBACK, MISSING_INPUT,
  NUMERICAL, ABSTAIN, ERROR). It is never refitted on live errors without a registered
  experiment.
- **Model registry and eligibility:** for each style and horizon, the platform forecast
  method is the one `model_selection.select` chose AND the locked holdout confirmed, or the
  better benchmark when nothing was selected. The registry holds the experiment ids, the
  freeze hashes and the evaluation history. Moving to a new method requires a new
  registered experiment.
- **Evaluation history:** every published forecast is stored with its inputs' fingerprint.
  When t + h arrives it is scored against the realized mid (CRPS, coverage, inside-quote
  share) and shown per method. This is live out-of-sample evidence. It is monitored for
  drift, never used to retune silently.

## 3. API (read-only, versioned; a sketch)

| endpoint | returns |
|---|---|
| `GET /v1/underlyings` | supported underlyings, styles and data sources |
| `GET /v1/contracts?underlying=&expiry=` | listed contracts with persistent ids |
| `GET /v1/quotes/{contract}` | latest quote with observation and publication times, source, licence label |
| `GET /v1/price/{contract}?models=` | fair values per validated engine with inputs and status; American vs European under matched inputs; early-exercise premium |
| `GET /v1/greeks/{contract}` | Greeks and our implied volatility (engine, status) |
| `GET /v1/forecast/{contract}?h=1` | median, quantiles 5/25/50/75/95, method, status, experiment id; or an explicit abstention |
| `GET /v1/performance?style=&h=` | historical scores per method from registered experiments and live history |

## 4. Fallback and abstention

- A forecast that cannot be made is **shown as unavailable with its status and reason**. It
  is never silently replaced.
- A configured FALLBACK, e.g. frozen IV when the selected method fails numerically, is
  labelled as a fallback in the response and counted in the history.
- The benchmark forecasts always exist, given a valid quote, spot and curve. So the
  platform can always say what simple methods expect, and how well they have done.

## 5. Caching and latency targets

| operation | target | how |
|---|---|---|
| forecast lookup | p95 < 50 ms | precomputed nightly; served from a key-value cache keyed by (contract, h, data vintage) |
| fair value, European closed form | p95 < 20 ms | on request; cached by input hash |
| fair value, American FD or COS | p95 < 300 ms | on request; cached by input hash; table reuse as in research (`TableCache`) |
| Greeks | p95 < 300 ms | as above |
| nightly forecast batch | < 1 h for about 10⁴ contracts | measured from research cost: ridge and GBDT inference take milliseconds per origin; repricing dominates |

## 6. Public-data licensing requirements

- WRDS/OptionMetrics is licensed for research only. It is **never** a platform feed, and
  no WRDS-derived row is redistributed.
- A public deployment needs a provider whose terms allow public display. Candidates
  include exchange end-of-day data licensed for redistribution, or a broker or vendor API
  with display rights. Each response carries the provider's attribution and any delay
  requirement.
- Published performance statistics derived from licensed research data may appear only as
  aggregates the licence allows (`assert_shareable`), with the owner's authorization.

## 7. Minimum viable product

1. One provider adapter with display rights, two underlyings (one American, one
   European), and the end-of-day schedule.
2. PricingService with the accepted engines; ForecastService with the benchmarks only.
   The selected method is added only if Phase 10A selects one and the holdout confirms it.
3. Evaluation history and the performance endpoint from day one, so that live evidence
   accumulates.
4. Monitoring: data freshness, the share of unavailable forecasts, live calibration drift,
   and a daily L1/L2 leakage audit of the production pipeline on the previous day.

## 8. Out of scope now

Deployment, a web client, intraday data, order-book data, trading signals and user
accounts.
