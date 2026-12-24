# Phase 8 real-data entry point (prepared, not run on real data)

> **Superseded (PR #12 audit C, 2026-12-24).** The real-data commands, paths and
> registration instructions on this page are replaced by `docs/real-data/workflow.md`
> (`scripts/real/research.py`; registry `artifacts/real/registry.jsonl`; reports under
> `data/wrds/reports/{local,shareable}/<experiment>/`). The page is kept as the Phase 8 record.


**Nothing here has run on real data.** No WRDS connection was made, no licensed data was read,
and no real-market result exists. This page describes what will run on your Mac once the full
download is processed. Everything that decides a real result is fixed in
`configs/phase8/REAL-8-protocol.toml` (protocol v2, corrected after the PR #11 review,
`review-pr11.md`) and in each experiment's registration, before any such result exists.

The whole script has been dry-run on the fake WRDS fixtures used by the acquisition tests
(`test_f_the_real_data_script_dry_runs_on_fixtures`): `prepare`, `fingerprints` and `smoke`
complete, the holdout month is never opened, and the licence is checked for research use.

## Pieces

| piece | what it does |
|---|---|
| `configs/phase8/REAL-8-protocol.toml` | universe, splits, point-in-time and time conventions, targets, costs; `acknowledge_vendor_revisions = true` is required |
| `amopt.forecasting.real_data.prepare_panel` | streams `data/wrds/normalized/option_quotes/<month>.parquet` **one trading day (one row group) at a time** and writes the private panel `data/wrds/research/phase8/panel.parquet`. Months at or after the holdout start are **never opened** (tested). Each row carries `origin_ok` and `calib_ok`, root, settlement, multiplier, volume, open interest and `published_ts`; rows published after their origin are excluded and counted |
| `amopt.forecasting.real_data.RealMarket` | serves the panel through the same interface as the synthetic markets. The day axis is the XNYS session calendar (an empty block for a session without data). `rate_on(day, tau)`: that day's zero curve at maturity tau; `years(...)`: Actual/365 to the AM or PM settlement; `scheduled_ex_dates` is None (no published schedule); `realized_ex_dates` for reporting only; `realized_variance` is None, so HAR-RV is not run |
| `amopt.validation.real_research` | `run_registered`: the governed evaluation (below) |
| `scripts/phase8/real_data_research.py prepare` | builds the panel (needs the licence record and the processed months) |
| `... fingerprints` | prints the sha256 of the panel, its supporting inputs and the protocol, to copy into a registration **before** registering it |
| `... smoke [--sessions 260]` | observes the first sessions and fits each method once; reports availability, failures, timing and peak memory. **No target is scored** |
| `... evaluate --registration <toml> [--rerun-reason "..."]` | `run_registered` (below) |

## Governance of a real run (`run_registered`)

1. The experiment must be registered, and its file unchanged since registration.
2. Its `[real_data]` section fixes the runtime: horizon, draws, initial window, test size,
   origin step, methods, leakage origins (ISO dates), DM pairs, styles, and the three
   fingerprints. The run refuses if anything differs.
3. It runs the evaluation up to `validation_end`, the **L1/L2/L6 leakage checks** at the
   registered origins (truncation and perturbation cover rates, dividend amounts,
   declaration dates and ex-dates, and the metadata of contracts listed after the origin),
   and the **registered DM tests with Holm**, for all targets and **separately for European
   and American targets**.
4. Each run writes a new timestamped directory under `data/wrds/reports/local/phase8/` and
   never overwrites one. A second run of the same experiment needs `--rerun-reason`.
5. The run is **VALID only if every leakage check passes**. An INVALID run's shareable summary
   carries its status and failed checks only, with no performance number.
6. Shareable aggregates go to `data/wrds/reports/shareable/phase8/` after `assert_shareable`;
   the registry logs the run.

## Protocol

**Universe (first experiment):**
- SPX and SPXW as the European index (AM and PM settlement kept and never pooled), SPY as
  the American ETF; XSP is supported but `include = false`;
- origin eligibility: the 3 nearest expiries with 5–70 calendar days left; per expiry, the 9
  out-of-the-money strikes nearest the money; two-sided quotes with a relative spread up to
  50%;
- calibration rows: two-sided, the spread and maturity rules, |ln(K/S)/√T| ≤ 3;
- targets: retrieved by persistent `contract_id`; every quote of a contract that was
  origin-eligible in the last 20 sessions is kept, whatever its later moneyness.

**Splits:**
- expanding walk-forward with a 756-session (3-year) initial window, test blocks of 63
  sessions and an embargo equal to the horizon; horizons count exchange sessions;
- validation ends on 2023-12-29;
- 2024–2025 is the sealed final holdout, opened only in Phase 10 with your approval.

**Point in time and time conventions:**
- observation: the IvyDB end-of-day snapshot (15:59 ET); the spot is that day's close (a
  negative close, the bid-ask mean in IvyDB, is taken in absolute value);
- publication: `published_ts`, the next session's open (Phase 5); forecast origin: the next
  session's open;
- pricing time: Actual/365 from the snapshot to settlement (AM: the expiry date's open; PM:
  its close);
- rates: the IvyDB zero curve observed at the origin, continuously compounded, percent / 100,
  linearly interpolated in days to each maturity, flat beyond the ends; frozen for scenario
  repricing;
- dividends: known from the session after declaration; without a declaration date, from the
  ex-date's session (conservative; counted as `dividends_without_declaration_date`); future
  ex-dates are declared ones or forecasts from the ex-dates known at the origin; undeclared
  amounts at the last declared amount;
- index dividend yield: the mean IvyDB Index_Dividend yield over 2015–2017, before the first
  evaluation origin; the unit is checked from the values (the script stops if unclear);
- vendor revisions: IvyDB history may contain revisions; results are conditional on the
  downloaded vintage.

**Targets and costs:** the mid at t + h, with a two-sided quote required at the target
date; losses in half-spreads; the share of forecasts inside the quote reported. Genuinely
missing targets (`excluded_target_not_quoted`) are reported separately from the
eligibility rules.

**Methods:** the protocol-v2 benchmarks and the G methods, except HAR-RV (no intraday data).

## Memory on a 16 GiB Mac

| step | peak memory | why |
|---|---|---|
| `prepare` | one trading day of normalized quotes, plus the writer | one row group per day; about 0.1–0.5 GiB |
| `smoke` | reported by the step | run it first; it measures the observation and fit cost on a year of sessions |
| `evaluate` | the panel and observations, the American tables, one fold's methods | the panel is small by design (about 54 origin contracts a day plus retained targets). American tables grow with origins × targets; not yet measured on real data (R-8-05) |

## What the owner does (after `process`)

```bash
uv run --no-sync python scripts/phase8/real_data_research.py prepare
uv run --no-sync python scripts/phase8/real_data_research.py smoke
uv run --no-sync python scripts/phase8/real_data_research.py fingerprints
# then write configs/phase8/REAL-8-H1.toml (copy EXP-8-SYN-H1.toml; evaluation_track
#   "future_forecast", price_provenance "observed", no synthetic disclaimer) with a
#   [real_data] section holding the runtime parameters and the three fingerprints,
#   register it, and only then:
uv run --no-sync python scripts/phase8/real_data_research.py evaluate \
    --registration configs/phase8/REAL-8-H1.toml
```

Real-data registrations are deliberately left to you, so that the decision to look at real
results is yours.
