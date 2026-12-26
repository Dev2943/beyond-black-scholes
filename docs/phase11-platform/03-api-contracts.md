# 3. API contracts

The machine-readable contract is [`openapi.yaml`](openapi.yaml). It is OpenAPI 3.1, with 16
paths and 34 schemas, and validates with `openapi-spec-validator` 0.7.1. This page explains
its conventions and shows representative responses. It is a proposal: no endpoint exists.

## 3.1 Conventions

- **Versioning.** Everything is under `/v1`. A breaking change means `/v2` beside `/v1` for one
  deprecation period. Adding a field is not breaking, and clients must ignore unknown fields.
- **Sessions, not clocks.** `as_of` is an XNYS session (`YYYY-MM-DD`) or `latest`. A session is
  visible only after its embargo (§2.1). Asking for a session that is not yet published returns
  `404` with a problem body that says when it will be.
- **Provenance on every response.** It records the data class, source, licence id, snapshot
  time, publication time, delay class, synthetic flag, attribution and code version. The web
  app's banner comes from it, so a delayed or synthetic value can never look live or real.
- **Fair value and forecast are different resources.** `FairValue.measure` is always `Q`, and
  `ForecastSet.measure` is always `P`. The chain and contract endpoints never return forecasts,
  and the forecast endpoint never returns fair values.
- **Labelled counterfactuals.** Two values are model-implied and labelled so:
  - `early_exercise_premium` (American minus European, from one model);
  - `deamericanized_iv`.

  Neither is ever presented as observed (the Phase 2V provenance rule).
- **Statuses, not silent failures.** Each IV carries the ADR-0009 status. Each fair value
  carries `PricingStatus`. Each forecast carries `GENUINE`, `FALLBACK` or `MISSING_INPUT`. A
  failed engine returns a status, never a made-up number.
- **Errors** follow RFC 9457 (`application/problem+json`): `404` unknown or embargoed, `422`
  outside an engine's domain or the request caps, `429` rate limited (with `Retry-After`).
- **Caching.** Session resources are immutable: `Cache-Control: public, max-age=31536000,
  immutable`, plus an `ETag`. `latest` resolves with a short `max-age` until
  `provenance.next_publish_at`.
- **Pagination.** Cursor-based (`limit`, `cursor`, `next_cursor`) where a list can grow.
- **Units.** Prices per share (×`multiplier` for a contract value). Rates and yields are
  continuously compounded decimals. `tau_years` is Actual/365 from the snapshot to the AM or
  PM settlement, as in `real_data.year_fraction`. Vega is per 1.00 of volatility. The theta
  convention is stated in the docs, per ADR-0007.

## 3.2 Endpoints

| Method | Path | Purpose | Data class |
|---|---|---|---|
| GET | `/status` | Latest published session, batch health, next publication | meta |
| GET | `/underlyings` | Covered underlyings: style, settlement, forward source | meta |
| GET | `/underlyings/{symbol}/sessions` | Published sessions | market |
| GET | `/underlyings/{symbol}/expiries` | Listed expiries on a session | market |
| GET | `/chains/{symbol}?expiry=&models=` | One expiry: quotes, our IV, Greeks, fair values per model | market + Q |
| GET | `/contracts/{id}` | One contract: every fair value, early-exercise premium, dividends | market + Q |
| GET | `/contracts/{id}/history` | Market mid against fair values over sessions | market + Q |
| GET | `/contracts/{id}/forecasts?horizon=1\|5` | Predictive distributions per displayed method, realized value once known | P |
| GET | `/surfaces/{symbol}?fit=` | Fitted surface, observed points, arbitrage diagnostics | market |
| GET | `/models` | Model registry with release status | research release |
| GET | `/performance/research` | Retrospective registered aggregates (development, later holdout) | research_aggregate |
| GET | `/performance/live` | Prospective scoring on platform data | market (derived) |
| POST | `/calc/price` | Price and Greeks for user inputs, up to 6 engines | user_input |
| POST | `/calc/iv` | IV from a user price (European or American) | user_input |
| POST | `/calc/compare` | European against American with identical inputs | user_input |
| GET | `/exports/signals/{symbol}` | Versioned signal file for the Lab (JSON Lines) | derived |

## 3.3 Examples

The chain and forecast numbers below are invented to show the shape; the calculator example is computed.

**`GET /v1/chains/SPY?expiry=2027-02-19&as_of=latest`** (abridged):

```json
{
  "provenance": {
    "data_class": "market_historical", "source": "<vendor>", "licence_id": "vendor_options_t1",
    "session": "2027-01-14", "observed_at": "2027-01-14T20:45:00Z",
    "published_at": "2027-01-15T14:30:00Z", "next_publish_at": "2027-01-19T14:30:00Z",
    "delay": "historical_t_plus_1", "synthetic": false,
    "attribution": "Options data: <vendor>; OPRA", "code_version": "amopt-0.11.0+platform-1a2b3c"
  },
  "underlying": {"symbol": "SPY", "style": "american", "settlement": "physical",
                 "forward_source": "spot_and_dividends"},
  "session": "2027-01-14",
  "expiry": {"date": "2027-02-19", "settlement": "PM", "tau_years": 0.0986, "kind": "monthly"},
  "forward": 601.2, "spot": 600.9, "rate": 0.0412,
  "rows": [{
    "contract": {"contract_id": "SPY   270219P00590000", "underlying": "SPY", "right": "put",
                 "strike": 590, "expiry": "2027-02-19", "style": "american", "multiplier": 100},
    "quote": {"bid": 7.10, "ask": 7.18, "mid": 7.14, "volume": 1834, "open_interest": 22410,
              "quote_time": "2027-01-14T20:44:58Z", "quality": "ok"},
    "iv": {"value": 0.1612, "status": "SUCCESS", "bid_ask_interval": [0.1605, 0.1619]},
    "greeks": {"delta": -0.331, "gamma": 0.0142, "vega": 71.9, "theta": -29.4, "rho": -21.1},
    "fair_values": [
      {"model": "fd", "measure": "Q", "value": 7.14, "status": "OK", "vol_input": "own_iv",
       "diff_to_mid": 0.0, "inside_spread": true},
      {"model": "bsm_european_equivalent", "measure": "Q", "value": 7.09, "status": "OK",
       "vol_input": "own_iv", "diff_to_mid": -0.05, "inside_spread": false,
       "diagnostics": {"note": "European value of an American contract (counterfactual)"}},
      {"model": "heston_fd", "measure": "Q", "value": 7.31, "status": "OK",
       "vol_input": "calibrated", "diff_to_mid": 0.17, "inside_spread": false}
    ]
  }]
}
```

The model ids above are illustrative. The real set is whatever `/models` lists.

**`GET /v1/contracts/{id}/forecasts?horizon=5`** (abridged):

```json
{
  "provenance": {"data_class": "market_historical", "delay": "historical_t_plus_1", "...": "..."},
  "origin": "2027-01-14", "horizon": 5, "target_session": "2027-01-22", "measure": "P",
  "forecasts": [
    {"method": "persistence_dist", "validation": "benchmark", "display": "primary",
     "mean": 7.02, "quantiles": {"0.05": 4.1, "0.25": 5.9, "0.50": 6.9, "0.75": 8.1, "0.95": 10.6},
     "status": "GENUINE"},
    {"method": "frozen_iv", "validation": "benchmark", "display": "primary", "...": "..."},
    {"method": "<a method promoted by Phase 10, if any>", "validation": "promoted", "...": "..."}
  ],
  "realized": null
}
```

The list is built from release manifests only. If Phase 10 promotes nothing, only the
benchmarks appear, and that is a valid result.

**`POST /v1/calc/compare`**:

```json
{"inputs": {"right": "put", "style": "american", "spot": 100, "strike": 100, "tau_years": 0.25,
            "rate": 0.04, "dividend_yield": 0.013, "volatility": 0.2},
 "american_engine": "fd"}
```
returns
```json
{"provenance": {"data_class": "user_input", "synthetic": false, "...": "..."},
 "european": {"model": "bsm", "measure": "Q", "value": 3.6352, "status": "OK"},
 "american": {"model": "fd", "measure": "Q", "value": 3.6888, "status": "OK"},
 "early_exercise_premium": 0.0536, "exercise_boundary": null}
```

These calculator values are real: `BSMEngine` and `FDEngine` at their defaults, on this
workspace, for exactly these inputs.

## 3.4 Request caps (the calculator)

| Cap | Value | Why |
|---|---|---|
| Engines per request | 6 | Bounded CPU per request |
| Cash dividends | 12 | The FD grid's dividend steps |
| `tau_years` | 5 | Listed horizons; bounded grids |
| Volatility | 5.0 | ADR-0010 numerical domain |
| Requests | 60 per minute per IP (proposal) | Abuse control; tune after launch |
| Body | 16 KiB | Abuse control |
