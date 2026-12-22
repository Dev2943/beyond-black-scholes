# OptionMetrics IvyDB US via WRDS: conventions, adapter and acquisition plan

**Status (2026-12-22).** Your UMass Isenberg WRDS account was approved, and you reached the IvyDB
US navigation and the Forward Price form. No query has been run from this project, and no
OptionMetrics data exists in it. The adapter (`amopt.data.adapters.optionmetrics`) is tested on
hand-written rows only. The dataset `wrds_optionmetrics_ivydb` stays `pending`: no row can be
stored until you confirm the sample and the terms.

## Sources read

- **IvyDB US Reference Manual v5.0, rev. 01/12/2021** (OptionMetrics; a library-hosted copy).
  The field semantics below come from it. The manual is marked proprietary, so this page
  paraphrases it and does not reproduce it.
- **WRDS data dictionary for `optionm`:** **not read**. It needs a WRDS login. The column names in
  `COLUMNS` follow WRDS's usual lower-case naming but are **provisional**. The first acquisition
  step (`discover`) describes the tables on your account and stops if any mapped column is
  missing (gate G1).
- **WRDS Terms of Use** and the **WRDS Data Download and Analysis Policy** (retention, below).
- Wallmeier (2024), "Quality issues of implied volatilities of index and stock options in the
  OptionMetrics IvyDB database", *Journal of Futures Markets* 44(5): the quote/close timing issue.

## The facts you asked me to verify

| item | what the manual says, as implemented | status |
|---|---|---|
| Security identifiers and ticker history | `secid` is the vendor's security id. `Security_Name` records ticker, CUSIP and issuer changes with an effective date. A ticker can map to several secids over time | the `secids` step prints every candidate row; **you** choose and write `secids.json`; nothing is hard-coded |
| Persistent option identifiers | `optionid` is a unique contract id that "can be used to track specific option contracts over time". Reuse rules are not described | mapped to our `contract_id`; a change of terms under one optionid becomes a new generation of the same contract |
| Strike and price units | strike is stored ×1000 (`strike_price / 1000`); bid and offer are per share; contract size is the deliverable (100 standard) | implemented and tested |
| Exercise style and settlement | exercise style `A` / `E` / `?` is in Option_Info, not Option_Price. `am_settlement` = 1 means AM settlement at the open, with one fewer day to expiry. `ss_flag`: 0 standard, 1 non-standard deliverable, E non-standard expiration (usually a data error). The v5.0 notes say AM settlement moved between files; check the current release | `?` and `E` rows are refused. An AM/PM or exercise style that contradicts the product table is refused, not overridden |
| Quote timestamps | **No per-row timestamp exists.** Best bid and offer are the closing quotes, taken at 15:59 ET from 2009-07-30, 16:00 ET from 2008-03-05 to 2009-07-29, and "end of day" before that | `quote_ts` is set from that documented convention. Dates before 2008-03-05 are refused. **Early-close sessions are excluded** (the manual does not say when their quotes were taken; no time is invented) |
| Underlying timing | the underlying is the official close at 16:00 ET, one minute after the option quotes (Wallmeier, 2024). A negative close is the bid/ask average on a no-trade day | kept as two timestamps; the one-minute gap is within the screen's tolerance and is reported |
| Dividends and corporate actions | Distribution has ex, record, declare and payment dates, the amount, a type (1 regular, 5 special, 2 split, 6 spin-off, `%` projected) and a cancel flag. Not provided for indices. Index_Dividend is a vendor-estimated continuous yield (put-call parity regression) | the declare date has no time of day, so an amount is available only from the **next session's open**. Projected (`%`) dividends are vendor estimates and are not ingested as dividends. Cancelled ones are dropped. Splits go to corporate-action review |
| Open interest | lagged one day after 2000-11-28 (the value on date d is the previous day's) | `oi_date` = previous session; the PIT bridge makes it available from the next open |
| Missing values and corrections | `-99.99` marks missing IV and Greeks (special settlement, mid below intrinsic, non-convergence, missing underlying). OptionMetrics issues daily patch files; WRDS updates annually | `-99.99` becomes null. A WRDS vintage is fixed by our dataset manifest fingerprint: a later WRDS refresh is a new vintage, not an overwrite |
| Retention after graduation | the WRDS policy says data should be deleted when no longer in use, **when your affiliation with the subscribing institution concludes**, or when the subscription ends. Use is academic and non-commercial; data may not be shared with non-subscribers | **raw data cannot be kept after graduation.** Code, documentation, and results you are allowed to publish can be kept. Set `retain_until` to your graduation date when you approve the dataset |
| Coverage | WRDS's vendor page (last seen updated June 2024) says IvyDB US on WRDS is updated annually; the 2025 data may not be there yet | `discover` prints the option-price years your account actually has |

**Vendor-calculated quantities are kept separate.** These are OptionMetrics' implied volatility, Greeks, forward prices, Index_Dividend yields, the kernel-smoothed volatility surface, historical volatility, and the construction of the zero curve.
- Quote IV and delta stay in the diagnostic `vendor_iv` and `vendor_delta` columns; leakage check L9 treats them as diagnostics.
- The rest go to the `vendor_analytics` table, with `calculated_by = "OptionMetrics"` and the documented method.
- The zero curve is stored as rates labelled vendor-constructed. The manual describes a LIBOR plus Eurodollar-futures construction, and its post-LIBOR method was not in the version read.
- None of these is used as ground truth or as a forecasting target. Our own implied volatilities (`amopt.pricing.american_iv` and `amopt.pricing.iv`) and our own parity forwards (`amopt.validation.comparative`) are computed independently, and the vendor's values are only compared against them.

## Acquisition, step by step (on your machine)

```bash
cd beyond-black-scholes
export WRDS_USERNAME=<your WRDS username>      # the password is asked for by the wrds package
uv run --with wrds python scripts/wrds/optionmetrics_pull.py discover
uv run --with wrds python scripts/wrds/optionmetrics_pull.py secids      # add --later for QQQ/IWM
#   -> inspect data/wrds/secid_candidates.csv, then write data/wrds/secids.json yourself:
#      {"SPY": <secid>, "SPX": <secid>, "XSP": <secid>}
uv run --with wrds python scripts/wrds/optionmetrics_pull.py estimate    # row counts per year
uv run --with wrds python scripts/wrds/optionmetrics_pull.py sample      # one week, 2023-03-13..17
uv run --no-sync python scripts/wrds/optionmetrics_pull.py validate --zero-unit percent
#   -> read data/wrds/reports/sample_report.md; confirm the zero-curve unit from its max
touch data/wrds/APPROVED_FULL                                           # only after review
uv run --with wrds python scripts/wrds/optionmetrics_pull.py full        # 2015-2025, by year
```

What each step does:
- **Credentials.** The `wrds` package prompts for your password and can store it in your own
  `~/.pgpass`. The scripts never read, print or store it, and I never need it.
- **Discovery, not assumptions.** Table names are matched from `list_tables("optionm")` and
  written to `data/wrds/tables.json`. Column names are checked against `describe_table`, and the
  run stops on any mismatch.
- **Small first.**
  - `sample` pulls one week for three secids.
  - `estimate` sizes the full request.
  - `full` refuses to run without the `APPROVED_FULL` file you create after reading the sample report.
- **Filters.** Only the confirmed secids are pulled, with days to expiry ≤ 730 and surface tenors 30, 91, 182 and 365 days. The whole database is never pulled.
- **Storage.** Everything goes under `data/wrds/`, which git ignores. The Parquet store refuses observed rows in any unignored path.

## What needs you

1. **Run `discover`.** If it stops, send me the printed mismatch (column names only, no data) and I will fix the mapping.
2. **Confirm the secids**, and confirm whether XSP options are present in your account's coverage.
3. **Confirm the zero-curve unit** from the sample report.
4. **Confirm the terms:**
   - your graduation date (for `retain_until`);
   - whether UMass's subscription allows aggregates in a public repository or write-up.

   Then I set `status = "available"` and `permitted = ["research"]`.
