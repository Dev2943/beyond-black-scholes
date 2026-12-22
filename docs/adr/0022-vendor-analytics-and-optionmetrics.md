# ADR-0022: Vendor analytics and the OptionMetrics (IvyDB US via WRDS) adapter

**Status:** proposed (Phase 5, awaiting review). **Date:** 2026-12-22.

## Context

The UMass Isenberg WRDS account gives academic access to OptionMetrics IvyDB US. IvyDB
publishes its own implied volatilities, Greeks, forwards, dividend yields and smoothed
surfaces. These are useful inputs and comparisons, but they are another model's output, and
they cannot be the targets our models are judged against. WRDS terms are academic and
non-commercial, forbid redistribution, and require deleting the data when the affiliation
ends. The repository is public.

## Decisions

1. **Vendor outputs go to a separate table.** `vendor_analytics` (schema `amopt.chain.v1.1`,
   an additive change) keys rows by `calculated_by`, `kind`, `underlying`, `as_of` and `key`.
   They never enter `option_quotes`, and the IV fields in quotes stay ours. Every row records
   the vendor method (for example "kernel smoothing, vega < 0.5 excluded" for the surface).
2. **No invented timestamps.**
   - Option quote time is set by the manual's documented regime: 15:59 ET from 2009-07-30 and
     16:00 ET from 2008-03-05.
   - Before 2008-03-05 the manual says only "end of day", so `quote_time` raises and those
     rows are excluded with a counted reason.
   - Open interest is lagged one session, as the manual states for dates after 2000-11-28.
3. **Unverified items stay explicit, not defaulted.**
   - The column names come from the reference manual. The WRDS data dictionary needs a login
     and was not read, so `check_columns` fails on the first mismatch.
   - The zero-curve unit is unstated, so `normalize_zero_curve` needs `rate_unit`.
   - Security identifiers are confirmed by the user (`secid_candidates` only proposes them).
4. **The data stays on the user's machine.**
   - Acquisition runs through `scripts/wrds/optionmetrics_pull.py` on the user's machine, with
     `uv run --with wrds` and no new project dependency.
   - The WRDS password is never handled; the `wrds` client prompts for it or uses `~/.pgpass`.
   - Output goes to the git-ignored `data/wrds/`.
   - A full pull needs a sample validation and a file the user creates (`APPROVED_FULL`).
5. **The licence entry stays `pending` with `permitted = []`** until the user confirms the
   terms and the retention date. No derived aggregate is published until then.

## Consequences

- Real-data acceptance for Phase 5 waits on the user's sample pull.
- Vendor IVs can later serve as a diagnostic: the distance between our de-Americanized IV and
  IvyDB's is a model-difference measure, not an error.

## Amendment (Phase 5 corrective review, 2026-12-22)

Your first `discover` run against WRDS showed two of the mapped column names were wrong.
`opinfd` is security-level, with no `optionid`, and `distrd` uses `record_date`.

1. **Option_Info joins on `secid`** with checked cardinality. `optionid` remains the
   persistent contract id, from Option_Price.
   - Exercise style must agree with the product table.
   - Settlement is per series (`am_settlement`), never defaulted, and must be one of the
     root's listed settlements (XSP: AM or PM).
   - `am_set_flag` is recorded and never used to classify a series.
2. **Availability is separated from observation.** IvyDB rows are available from the next
   session's open (`AvailabilityPolicy("vendor_release")`), and `quote_ts` keeps the 15:59
   observation time. Rows carry `vintage_known=False`, because WRDS is today's corrected
   vintage. Open interest is never available before its row.
3. **Acquisition is gated and auditable** (`amopt.data.adapters.optionmetrics_acquire`):
   - a current, successful discovery manifest covering every annual table;
   - secids checked against the lookup;
   - documented licence authorization (`acquire_local`);
   - a specification-bound approval;
   - hashed, resumable, verified downloads;
   - local versus shareable reports.
4. **WRDS stays a research source.** It is not a data feed for the eventual public platform.
