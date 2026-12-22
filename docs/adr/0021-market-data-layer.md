# ADR-0021: Market-data layer (Phase 4)

**Status:** proposed (Phase 4, awaiting review). **Date:** 2026-12-22.

## Context

Phase 4 builds the market-data infrastructure before any data is licensed. It has to serve the
corrected Phase 2V validation (five timestamps, the leakage suite, the holdout lock) and the
European-American comparison. The repository is public, and every provider licence found
forbids redistribution.

## Decisions

1. **One flat schema** (`amopt.chain.v1`, `amopt/data/schema.py`). Each table is a frozen
   dataclass whose fields are the Parquet columns. Every row carries `dataset_id` and
   `provenance` (`observed` / `sample` / `synthetic`).
2. **Provenance is enforced at the store.** It is not left to convention: the licence entry
   names the dataset's provenance, and rows that differ are refused.
3. **Availability is explicit** (`AvailabilityPolicy`):
   - forward collection uses the time the data arrived;
   - bulk history uses the public time plus the feed delay.

   `ingested_ts` is set only by the store and never grants availability (pit.py rule 3).
4. **Persistent contract ids.** An id is the hash of the terms at first sighting, which makes it
   provider-independent. A registry of adjustment generations carries the id through OCC
   adjustments, and fungible series share one id.
5. **OCC memos are the authority for adjustments.** Only whole-number forward splits are applied
   by rule; every other case needs the memo terms.
6. **Actual exchange calendar.** `exchange_calendars` (XNYS) provides the sessions, holidays and
   early closes, and the IANA zone database handles DST. Option close times per root are a
   small table with sources. The calendar's range is explicit, and queries outside it raise.
7. **Parquet with pyarrow, no DuckDB.** Hive-style directories are pruned by name, and filters
   are pushed down to the reader. Files are content-addressed and immutable; corrections are
   new rows (`revised_ts`, `supersedes`). DuckDB can be added later for analysis without
   changing the files.
8. **Manifests with an order-independent row fingerprint.** The fingerprint is what a holdout
   lock binds to, so a lock defined on one vintage cannot open another.
9. **Adapters split fetch from normalize.** Normalization is a pure function of the raw
   response, so it is testable offline. Unknown roots are errors, not defaults. Credentials
   come only from the environment.
10. **SPX carry comes from put-call parity,** not an index feed: the index level is licensed
    separately, and the forward is the better input.
11. **The data layer stays free of pricing imports** (ADR-0002). Arbitrage-bound screening,
    synthetic chains, targets, the leakage integration and the matched panel live in
    `amopt.validation`.

## Dependencies

The optional `data` group, also an extra, adds:
- `pyarrow` (Parquet);
- `exchange_calendars` (the calendar), which brings pandas and small calendar packages.

The pricing core stays NumPy/SciPy only. The lock change was checked against the regression
baseline (revision 4: 0 of 106 entries changed).

## Consequences

- Nothing in Phase 4 can produce a real-data result until a provider is approved (gate G0) and
  its first response is checked against its adapter (gate G1).
- Forward collection has to run on your machine.
