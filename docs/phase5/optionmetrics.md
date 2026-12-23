# OptionMetrics IvyDB US via WRDS: conventions, adapter and acquisition

**Status (2026-12-22, after the second review).**
- Your corrected `discover` validated all 60 required tables for 2015–2025. Option-price
  tables exist for 1996–2025 with no annual gaps.
- You confirmed the WRDS terms: local academic research and publication of derived research
  results are permitted, and raw licensed data stays private.
  - The tracked register `data/licences.toml` now records these **dataset terms**:
    `acquire_local`, `research`, `publish_aggregates`, and never `redistribute` or
    `commit_to_git`.
  - Your **personal authorization** (name, date, statement, retention deadline) is written
    by `authorize` to the git-ignored `data/wrds/authorization.json`, never to the register.
- **No option rows have been downloaded yet.** The retention deadline is pending: the full
  download refuses until it is set.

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
| Retention | WRDS: delete when your UMass affiliation ends; academic, non-commercial use; no sharing with non-subscribers | the deadline is **pending**: you set it with `authorize --retain-until` (stored locally). The full download refuses without it |

## Acquisition controls

They are in `amopt.data.adapters.optionmetrics_acquire`, tested offline against a fake WRDS.
1. **discover** passes only if every dataset has a table for every year 2015–2025, and every
   one of those tables has every mapped column.
   - Only then is `data/wrds/discovery.json` written.
   - A failure writes `discovery_failed.json` and deletes stale manifests.
   - Later steps accept a manifest only if it matches the current column mapping, covers the
     years and is less than 30 days old.
2. **authorize** records your personal authorization in `data/wrds/authorization.json`
   (git-ignored). The statement is generic: it authorizes local research downloads, not a
   specification, which does not exist yet at that point. `--retain-until` adds the deletion
   date that the full download requires.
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
7. **approve** binds the full acquisition to four things:
   - the specification (you retype its hash);
   - its estimate file;
   - the **current** discovery manifest;
   - a **PASS** validation of a sample drawn under that same specification and discovery.

   The validation record stores the sample manifest's hash. Re-downloading or editing the
   sample, a new discovery, or a changed estimate all invalidate the approval, and `full`
   rechecks all of them. An old empty `APPROVED_FULL` file is refused.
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
   - **every** normalized quote of a ticker was rejected by the quality screen;
   - Option_Info is missing or ambiguous;
   - the zero-curve unit is not confirmed.

## Mac Terminal commands

> **Updated after the PR #9 review** (`docs/data/wrds-pipeline.md` §7). Your sample was
> downloaded and validated under the v1 specification (hash `669712…`). The v2 partitioning
> changes the specification hash, so: migrate the sample (no re-download), revalidate it,
> make a NEW estimate and approve the NEW hash. The old hash cannot be reused. Run every
> command from your clone. The `wrds` package asks for your password and Duo itself; no
> command here reads, prints or stores a password.

### A. Update the repository safely (no WRDS connection)

```bash
cd ~/beyond-black-scholes                       # your clone; adjust the path
git status --short                              # must print nothing tracked (data/ is ignored)
cp -Rp data/wrds "data/wrds-backup-$(date +%Y%m%d)"   # a copy of the validated sample (5.4 MiB)
git fetch origin
git switch main
git pull --ff-only                              # brings in the merged pipeline (PR #9)
uv sync --frozen                                # the locked environment; no new dependencies
export WRDS_USERNAME=<your WRDS username>
```

### B. Migrate and revalidate the existing sample (no download, no WRDS connection)

```bash
uv run --no-sync python scripts/wrds/optionmetrics_pull.py verify --mode sample
#   expected: "sample: manifest belongs to another specification" (it is the v1 hash)
uv run --no-sync python scripts/wrds/optionmetrics_pull.py migrate-sample
#   moves estimate.json, the validation record and approval.json aside as *.v1; keeps every
#   sample file byte-for-byte and the old manifest as sample/manifest.v1.json
uv run --no-sync python scripts/wrds/optionmetrics_pull.py verify --mode sample --deep
#   expected: "sample: complete and intact"
uv run --no-sync python scripts/wrds/optionmetrics_pull.py validate --zero-unit percent
#   expected: PASS (the same 186,058 option rows)
```

If a step says the discovery is older than 30 days, refresh it and repeat step B:

```bash
uv run --with wrds python scripts/wrds/optionmetrics_pull.py discover
```

This reads only WRDS's table list and column names. Its hash excludes the date, so if WRDS
has not changed the tables, the existing sample stays valid and nothing is downloaded again.
Only if `migrate-sample` then says "the sample was made under another discovery" (the vendor
changed a table or a column) is a new sample technically necessary:
`... sample`, then `verify --mode sample --deep` and `validate --zero-unit percent`.

### C. New estimate and approval (WRDS; counts only, no option data)

```bash
uv run --with wrds python scripts/wrds/optionmetrics_pull.py estimate
#   prints the NEW specification hash and the total; compare with the v1 total 80,628,011
#   (the same data cut into monthly option parts; a different total is a vendor update
#   to explain before approving)
uv run --no-sync python scripts/wrds/optionmetrics_pull.py authorize --name "Dev Golakiya" --retain-until YYYY-MM-DD
#   type AUTHORIZE when asked; YYYY-MM-DD is the date by which you will delete the raw data
uv run --no-sync python scripts/wrds/optionmetrics_pull.py approve --name "Dev Golakiya" --spec-sha256 <NEW hash printed by estimate>
#   refuses unless the hash you type equals the current specification, its estimate, the
#   current discovery and a PASS sample validation
```

### D. Full acquisition, verification and processing (after your approval)

```bash
df -h .                                         # about 12 GiB free needed at the start
uv run --with wrds python scripts/wrds/optionmetrics_pull.py full
#   per part: rows (and the estimate), MiB, seconds, total %, rows/s, ETA, peak RSS, free
#   disk. Interrupt at any time (Ctrl-C, sleep, network loss) and rerun the same command:
#   finished parts are verified and skipped; a part interrupted while being committed is
#   completed if its checksum matches the journal, otherwise quarantined and fetched again.
#   Lower memory: add --chunk-rows 50000
uv run --no-sync python scripts/wrds/optionmetrics_pull.py verify --mode full --deep
#   expected: "full: complete and intact"
uv run --no-sync python scripts/wrds/optionmetrics_pull.py reconcile
#   MATCH, or DIFFERENCES per part. Explain a difference before accepting it:
#   ... reconcile --accept "REASON (at least 20 characters)" --name "Dev Golakiya"
uv run --no-sync python scripts/wrds/optionmetrics_pull.py process
#   normalizes month by month into data/wrds/normalized/ (several hours once; peak memory
#   set by the largest trading day, see wrds-pipeline.md §5). A rerun skips a month only if
#   every input, setting and the code are unchanged, and says what changed otherwise
```

If `full` or `verify` reports a damaged, orphaned or unexpected file, do not delete anything
by hand. Move what the manifest cannot vouch for into quarantine, then fetch it again:

```bash
uv run --no-sync python scripts/wrds/optionmetrics_pull.py recover --mode full --name "Dev Golakiya" --reason "WHAT HAPPENED (at least 10 characters)"
uv run --no-sync python scripts/wrds/optionmetrics_pull.py verify --mode full
uv run --with wrds python scripts/wrds/optionmetrics_pull.py full
```

`recover` refuses while a download is running, never touches verified parts, never deletes
(files go to `data/wrds/full/quarantine/<UTC time>/`) and records what it moved in the
manifest.

### E. Real-data research on the validated sample (local; aggregates are shareable)

```bash
uv run --no-sync python scripts/wrds/research_sample.py --synthetic-dry-run /tmp/om-dry-run
#   a SIMULATED sample, to see every report before the real run (about 7 min)
uv run --no-sync python scripts/wrds/research_sample.py --zero-unit percent
#   about 30-60 min on the real sample (American IVs dominate; --american-iv-per-day 100
#   to shorten). Outputs:
#   data/wrds/reports/local/research_sample.json       PRIVATE
#   data/wrds/reports/shareable/research_summary.json  aggregates only
```

### Commands of the earlier steps (for reference; done)

```bash
uv run --with wrds python scripts/wrds/optionmetrics_pull.py discover
uv run --no-sync python scripts/wrds/optionmetrics_pull.py authorize --name "Dev Golakiya"
uv run --with wrds python scripts/wrds/optionmetrics_pull.py secids
nano data/wrds/secids.json
uv run --with wrds python scripts/wrds/optionmetrics_pull.py sample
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

You confirmed that derived research results may be published. The shareable summary contains
only such aggregates, and is scanned for identifiers before it is written.

**Do not share** (with me or anyone outside your WRDS access):
- any Parquet file under `data/wrds/`;
- `secid_candidates.parquet`, `secids.json` or `estimate.json` (vendor identifiers, CUSIPs,
  issuer names);
- the local diagnostics;
- screenshots of rows;
- your password, `~/.pgpass` or Duo codes.

Nothing under `data/wrds/` is tracked by git.

## Still pending (yours to decide)

1. The secids, from the `secids` output.
2. XSP coverage in your account, and the zero-curve unit, both from the sample summary.
3. The retention deadline, via `authorize --retain-until`, before the full download.
4. The approval of the full specification, after the sample validation passes.
