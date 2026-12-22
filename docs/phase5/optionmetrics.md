# OptionMetrics IvyDB US via WRDS: conventions, adapter and acquisition

**Status (2026-12-22, corrective review).**
- Your UMass WRDS account works from Python on your Mac (Duo configured). Your `discover`
  run reached `optionm` and returned table sizes and option-price years 1996–2025.
- It stopped on two column mismatches, `opinfd` and `distrd`. Both are corrected here.
- **No historical option data has been downloaded**, and none exists in this repository.
- The dataset `wrds_optionmetrics_ivydb` is still `pending` in `data/licences.toml`.
  - The scripts now refuse to download until you record your authorization (step 2 below).
  - The full download also needs `retain_until`.

## Sources

- **IvyDB US Reference Manual v5.0, rev. 01/12/2021** (a library-hosted copy). It is the source
  for field semantics. The manual is proprietary, so this page paraphrases it.
- **Your WRDS account's schema**, from the 2026-12-22 `discover` output (schema metadata only):
  - `opinfd` = `secid, div_convention, exercise_style, am_set_flag`;
  - `distrd` = `secid, record_date, seq_num, ex_date, amount, adj_factor, declare_date,
    payment_date, link_secid, distr_type, frequency, currency, approx_flag, cancel_flag,
    liquid_flag`.
  - Every other mapped column was present in the latest annual table of its dataset.
  - The corrected `discover` now checks every annual table 2015–2025 before anything is pulled.
- **WRDS data dictionary**: not read (it needs a login). Where it would settle a convention,
  the convention is marked "to confirm" below and the code refuses rather than guesses.
- **WRDS Terms of Use** and the **WRDS Data Download and Analysis Policy** (retention).
- Cboe product specifications and SEC filings for XSP settlement:
  - PM-settled XSP was approved in 2013 (Release 34-70087, a pilot) and made permanent in
    2023 (Release 34-98455);
  - Cboe's current XSP root is PM-settled.
- Wallmeier (2024), *Journal of Futures Markets* 44(5): the 15:59 / 16:00 timing issue.

## Conventions, as implemented

| item | convention | how the code treats it |
|---|---|---|
| Option_Info semantics | **Security-level**: one row per `secid`, no date, no `optionid` | joined to Option_Price on `secid` (many quotes to one row). A universe secid with no row is excluded as "missing"; one with two distinct rows as "ambiguous". Cardinality counts go in the reports |
| Persistent contract id | `optionid` is in **Option_Price** ("can be used to track specific option contracts over time") | mapped to our `contract_id`. A change of terms under one optionid is a new generation. A missing optionid, or two rows for one (optionid, date), are excluded |
| Exercise style | `opinfd.exercise_style`: `A` / `E`; anything else (`?`, blank) is unknown. It is today's classification (the table has no date) | unknown is excluded. The style must also match the product table for the root (ETF options American; SPX, SPXW, XSP European), so no historical style rests on the vendor field alone |
| AM/PM settlement | per series, from `opprcd.am_settlement` (1 = AM, 0 = PM). `opinfd.am_set_flag` is security-level and SPX carries both AM (SPX) and PM (SPXW) series | `am_settlement` must be 0 or 1, and one of the root's listed settlements: SPX AM; SPXW PM; SPY PM; XSP AM **or** PM by series (listed both ways historically). Null, other values and contradictions are excluded. `am_set_flag` is recorded, never used to classify |
| Root | from the OSI-style `symbol` (`SPX`, `SPXW`, `XSP`, `SPY`, …) | must be in the product table (e.g. `SPXPM` is excluded and counted). Its expiry, right and strike must agree with `exdate`, `cp_flag` and `strike_price` |
| Strike scaling | `strike_price` = strike × 1000 | checked on **every row** against the symbol's strike field; disagreement is excluded |
| Contract size | `contract_size` (100 standard) | missing or ≤ 0 is excluded; ≠ 100, or `ss_flag` = 1, marks a non-standard deliverable |
| Special settlement | `ss_flag`: 0 standard, 1 non-standard deliverable, `E` non-standard expiration | `E`, null and other values are excluded |
| Quote time (observation) | closing best bid and offer at 15:59 ET from 2009-07-30 (16:00 ET from 2008-03-05) | `quote_ts`. Earlier dates and early-close sessions are excluded; no time is invented |
| Availability (publication) | the vendor's end-of-day release time is not documented | **every IvyDB row is available from the next session's open** (`vendor_release`). A 15:59 origin sees neither that day's quotes nor its 16:00 close |
| Vintage | WRDS holds today's corrected data, not what was known at the time | `vintage_known = False`. The point-in-time view hides these rows unless a study opts in, and a view that used them is flagged |
| Underlying | Security_Price close at 16:00 ET; a negative close is the bid/ask average | index secids are `index_value`; the minute after the option quotes is reported by the quality screen and never used as a feature |
| Open interest | lagged one day (date d carries d−1 positions) | available no earlier than the next open after its date **and** no earlier than its row |
| Dividends | Distribution: `declare_date`, `ex_date`, `record_date`, `payment_date`, `seq_num`, `distr_type` (1 regular, 5 special, 2 split, 6 spin-off, `%` projected), `cancel_flag`, `approx_flag`, `currency` | amount available from the open after `declare_date`. Projected, cancelled, non-USD and non-cash rows are not ingested, nor are rows with `approx_flag` set (its meaning is **to confirm**). `seq_num` keeps distributions on one ex-date apart. `adj_factor` and `frequency` are recorded only |
| Dividend convention | `opinfd.div_convention`: the vendor's convention for its own IV calculations | recorded, not used. Our pricing uses the declared cash dividends and our own forwards |
| Rates | Zero_Curve, continuously compounded, ACT/365; the unit (percent or decimal) is **not stated** in the manual | `validate` fails until you pass `--zero-unit`, after reading the min and max it reports |
| Missing values | −99.99 is the documented code for implied volatility and Greeks | becomes null. A negative bid or offer is excluded (not read as a code) |
| Vendor analytics | IV, Greeks, forwards, index dividend yields, the volatility surface, historical volatility | `vendor_*` diagnostic columns and the `vendor_analytics` table only. They are never targets or ground truth |
| Retention | WRDS: delete when your UMass affiliation ends; academic, non-commercial use; no sharing with non-subscribers | `retain_until` is **pending**: you give the date. The full download refuses without it |

## Acquisition controls

They are in `amopt.data.adapters.optionmetrics_acquire`, tested offline against a fake WRDS.
1. **discover** passes only if every dataset has a table for every year 2015–2025, and every
   one of those tables has every mapped column.
   - Only then is `data/wrds/discovery.json` written.
   - A failure writes `discovery_failed.json` and deletes stale manifests.
   - Later steps accept a manifest only if it matches the current column mapping, covers the
     years and is less than 30 days old.
2. **authorize** records your authorization in `data/licences.toml`:
   - `status = "available"` and `permitted = ["acquire_local", "research"]`;
   - your name, the date and the statement you confirmed.
   - It never grants publication or redistribution.
3. **secids** checks against the lookup: `secids.json` is accepted only if each secid appears
   among the Security_Name candidates for its ticker. No secid is hard-coded anywhere.
4. **Query scope.** Every query uses the mapped columns only and is filtered by the confirmed
   secids, except the market-wide zero curve, which has none.
   - Every dated table is also filtered by the date window.
   - Option prices: days to expiry ≤ 730. Surfaces: tenors 30, 91, 182 and 365 days.
   - Distributions look back 400 days before the first window, so earlier declarations are
     known.
   - The two undated tables cannot be date-filtered:
     - Option_Info is one row per secid;
     - Security_Name's whole history for the chosen secids is needed to check that the ticker
       held over the window.
5. **One plan for sample and full**, so both pull the same tables, including Option_Info and
   Security_Name.
6. **estimate** counts every part of the full request, auxiliary tables included, plus option
   rows per secid and year. It prints the specification hash.
7. **approve** requires you to retype that hash, and binds the estimate file's hash too.
   - An old empty `APPROVED_FULL` file is refused.
   - A changed specification or estimate needs a new approval.
8. **Downloads** write each part to a temporary file, read it back, hash it, rename it and
   record it in `<mode>/manifest.json`.
   - A rerun resumes: verified parts are skipped, temporary leftovers are removed, and
     unknown, stale or corrupted files are refused, never overwritten.
   - `verify` reports partial downloads, hash or row mismatches, and files outside the plan.
9. **validate** writes two reports:
   - `reports/local/sample_diagnostics.json`: row level, may contain identifiers, **keep it
     private**;
   - `reports/shareable/sample_summary.{json,md}`: aggregate counts only, scanned for secids,
     optionids, symbols, CUSIPs and identifier fields before it is written.

   It exits 1 (FAIL) if any of these holds:
   - a file is missing or unverified;
   - a confirmed ticker has zero normalized quotes or underlying rows;
   - Option_Info is missing or ambiguous;
   - the zero-curve unit is not confirmed.

## Mac Terminal commands

Run these from your clone. The `wrds` package prompts for your password and Duo itself and can
store the password in your `~/.pgpass`. The scripts never read, print or store it.

```bash
cd ~/beyond-black-scholes                 # your clone; adjust the path
git fetch origin && git switch phase-5 && git pull --ff-only
export WRDS_USERNAME=<your WRDS username>

# 1. discover: schema and coverage only, no rows
uv run --with wrds python scripts/wrds/optionmetrics_pull.py discover

# 2. authorize local download (interactive: read the statement, type AUTHORIZE)
uv run --no-sync python scripts/wrds/optionmetrics_pull.py authorize --name "Dev Golakiya"

# 3. secids: Security_Name candidates for SPY, SPX, XSP (add --later for QQQ, IWM)
uv run --with wrds python scripts/wrds/optionmetrics_pull.py secids
#    then write your choice, using the secids printed above:
cat > data/wrds/secids.json <<'EOF'
{"SPY": <secid>, "SPX": <secid>, "XSP": <secid>}
EOF

# 4. estimate: row counts of the full request and coverage per secid and year
uv run --with wrds python scripts/wrds/optionmetrics_pull.py estimate

# 5. sample: one week, 2023-03-13..17, same tables and filters as full
uv run --with wrds python scripts/wrds/optionmetrics_pull.py sample
uv run --no-sync python scripts/wrds/optionmetrics_pull.py verify --mode sample

# 6. validate: the first run reports the zero-curve range and FAILS on the unconfirmed unit
uv run --no-sync python scripts/wrds/optionmetrics_pull.py validate
#    a maximum near 5 means percent, near 0.05 decimal; then:
uv run --no-sync python scripts/wrds/optionmetrics_pull.py validate --zero-unit percent
```

Do **not** run `approve` or `full` yet. They wait for the review of the sample and for
`retain_until`:

```bash
uv run --no-sync python scripts/wrds/optionmetrics_pull.py approve --name "Dev Golakiya" --spec-sha256 <hash printed by estimate>
uv run --with wrds python scripts/wrds/optionmetrics_pull.py full
```

## Which reports to read, and what can be shared

**Read locally:**
- `data/wrds/reports/shareable/sample_summary.md`:
  - PASS or FAIL and the reasons;
  - quotes by underlying, root, settlement and style (check SPX AM vs SPXW PM, and XSP AM and
    PM);
  - exclusions by reason (a large count is a convention to confirm, not to override);
  - the zero-curve range and the dividends ingested.
- `data/wrds/reports/local/sample_diagnostics.json`: row-level messages for any exclusion you
  want to understand. **Private.**
- `data/wrds/estimate.json`: the size of the full request and coverage per secid and year.
  It contains secids: **keep it private.**
- `data/wrds/discovery.json` or `discovery_failed.json`: tables, columns, available years and
  gaps.

**Can be shared with me** (schema metadata and aggregate counts, as you did with the discovery
output):
- the text of `sample_summary.md`;
- the console output of `discover`;
- the per-dataset totals that `estimate` prints;
- any `STOP:` message.

Whether the WRDS and UMass terms allow sending even aggregates to an external service is your
decision. The register records publication of aggregates as **pending**.

**Do not share** (with me or anyone outside your WRDS access):
- any Parquet file under `data/wrds/`;
- `secid_candidates.parquet`, `secids.json` or `estimate.json` (vendor identifiers, CUSIPs,
  issuer names);
- the local diagnostics;
- screenshots of rows;
- your password, `~/.pgpass` or Duo codes.

Nothing under `data/wrds/` is tracked by git.

## Still pending (yours to decide)

1. The `authorize` step, which records that you accept the WRDS terms for local download.
2. `retain_until` (your affiliation end date) and whether derived aggregates may be published or
   shared. Both are pending in the register.
3. The secids, from the `secids` output.
4. XSP coverage in your account, and the zero-curve unit, from the sample summary.
5. The approval of the full specification, after the sample review.
