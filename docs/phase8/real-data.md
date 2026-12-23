# Phase 8 real-data entry point (prepared, not run)

**Nothing here has run on real data.** No WRDS connection was made, no licensed data was read,
and no real-market result exists. This page describes what will run on your Mac once the full
download is processed. Everything that decides a real result was fixed in
`configs/phase8/REAL-8-protocol.toml` before any such result exists.

## Pieces

| piece | what it does |
|---|---|
| `configs/phase8/REAL-8-protocol.toml` | universe, splits, point-in-time rules, targets, costs |
| `amopt.forecasting.real_data.prepare_panel` | streams `data/wrds/normalized/option_quotes/<month>.parquet` **one trading day (one row group) at a time**, keeps the registered universe, and writes the private panel `data/wrds/research/phase8/panel.parquet`. Months at or after the holdout start are **never opened** (tested) |
| `amopt.forecasting.real_data.RealMarket` | serves the panel, spots, dividends and rates through the same interface as the synthetic markets: every Phase 7 and 8 method and the protocol-v2 evaluation run on it without changes. `rate_on(day)` gives the zero curve of the day. `realized_variance` is None, so HAR-RV is not run and no intraday data is invented |
| `scripts/phase8/real_data_research.py prepare` | builds the panel. It needs the licence record and the processed months |
| `scripts/phase8/real_data_research.py evaluate --horizon H` | refuses unless `configs/phase8/REAL-8-H<H>.toml` is registered; evaluates up to `validation_end`; writes private results to `data/wrds/reports/local/phase8/` and aggregates only (checked by `assert_shareable`) to `data/wrds/reports/shareable/phase8/` |

## Protocol (fixed now)

**Universe:**
- SPX and SPXW as the European index, SPY as the American ETF;
- the 3 nearest expiries with 5–70 calendar days left;
- per expiry, the 9 out-of-the-money strikes nearest the money;
- two-sided quotes with a relative spread up to 50%.

About 54 contracts per day, or roughly 150,000 panel rows for 2015–2023.

**Splits:**
- expanding walk-forward, starting with a 756-day (3-year) initial window, test blocks of 63
  days and an embargo equal to the horizon;
- validation ends on 2023-12-29;
- 2024–2025 is the sealed final holdout, opened only in Phase 10 with your approval.

**Point in time:**
- quotes are the end-of-day snapshot of the trade date, and the spot is that day's close;
- the rate is that day's 30-day zero rate;
- dividends are known from their declaration date;
- the index dividend yield is the 2015–2017 mean, before the first evaluation origin.

**Targets and costs:**
- the target is the mid at t + h, with a two-sided quote required at the target date;
- losses are measured in half-spreads, and the share of forecasts inside the quote is
  reported.

**Methods:** the protocol-v2 benchmarks and the G methods, except HAR-RV (no intraday data).

## Memory on a 16 GiB Mac

| step | peak memory | why |
|---|---|---|
| `prepare` | one trading day of normalized quotes, plus the writer | row group per day (`optionmetrics_process`); about 0.1–0.5 GiB |
| `evaluate` | the panel and observations (about 150,000 rows), the American tables, one fold's methods | the panel is small by design. The American tables grow with origins × targets; Phase 7 used about 25,000 tables per synthetic market, and a real run needs a similar number per horizon. Not yet measured on real data (R-8-05) |

## What the owner does (after `process`)

```bash
uv run --no-sync python scripts/phase8/real_data_research.py prepare
# then: write configs/phase8/REAL-8-H1.toml (copy EXP-8-SYN-H1.toml; evaluation_track
#   "future_forecast", price_provenance "observed", no synthetic disclaimer), register it,
#   and only then:
uv run --no-sync python scripts/phase8/real_data_research.py evaluate --horizon 1
```

Real-data registrations are deliberately left to you, so that the decision to look at real
results is yours.
