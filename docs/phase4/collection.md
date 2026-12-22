# Forward collection: instructions and reproducible commands (Phase 4)

Collection runs on **your machine**, not in CI and not in this workspace. The workspace network
cannot reach any data provider. GitHub Actions must not be used either: the repository is
public, and its logs and artifacts would expose licensed data.

## One-time setup

```bash
git clone https://github.com/Dev2943/beyond-black-scholes && cd beyond-black-scholes
uv sync --locked --all-groups          # includes the data group (pyarrow, exchange_calendars)
mkdir -p data/store data/logs          # data/ is git-ignored (only README, licences.toml tracked)
```

1. **Choose a provider** (`docs/phase4/providers.md`) and open the account or plan yourself.
2. **Record its terms** in `data/licences.toml`:
   - set `status = "available"`;
   - list only the permitted purposes the terms actually allow (normally `["research"]`);
   - set `retain_until` if the licence has an end date.

   The store and the runner refuse every dataset that is not `available`. They check before any
   network call.
3. **Put the credential in your shell environment only:**
   - `MASSIVE_API_KEY` for Massive;
   - `TRADIER_TOKEN` for Tradier.

   Keep it in an `.env` file outside the repository, or in your OS keychain. `.env*`, `secrets/`
   and `*.key` are git-ignored, but the safest place is outside the work tree. The runner never
   writes credentials to logs. Massive keys are sent as a header, never in URLs.

## Daily snapshot (cron)

The runner decides whether a snapshot is due from the XNYS calendar. It takes 15:45 ET normally,
and 12:45 ET on early-close days; it skips holidays, and the time-zone database handles DST. So
the scheduler can call it often and needs no market knowledge:

```cron
CRON_TZ=America/New_York
*/5 12-16 * * 1-5  cd ~/beyond-black-scholes && uv run --no-sync python -m amopt.data.collect run \
    --source massive --underlying SPY --underlying SPX --underlying XSP \
    --store data/store --log data/logs/collection.jsonl \
    --registry-file data/store/contracts.jsonl >> data/logs/cron.out 2>&1
```

Each call does the following, per underlying:
1. it takes the snapshot once inside the 25-minute window after the snapshot time;
2. it retries transient failures (HTTP 429 or 5xx, network errors) with capped exponential backoff;
3. it stops at once on permanent ones (authentication, entitlement);
4. it skips a session that is already collected;
5. it writes one JSON line per underlying to the log.

Re-running is safe: snapshot ids are deterministic, and the store deduplicates.

## Monitoring

```bash
# health: missed sessions, consecutive failures, last success; exit code 2 when RED
uv run --no-sync python -m amopt.data.collect health --log data/logs/collection.jsonl \
    --dataset massive_options --underlying SPY --underlying SPX \
    --start 2027-01-04 --end 2027-01-29

# quality report (reproducible: same store -> byte-identical report; its SHA-256 is printed)
uv run --no-sync python -m amopt.data.audit --store data/store --log data/logs/collection.jsonl \
    --out data/reports/2027-01
```

The health status is set as follows:
- **GREEN**: every session was collected.
- **AMBER**: a session was missed earlier, or a snapshot was degraded (missing expiries, a row-count drop, no underlying, conflicts, normalisation issues).
- **RED**: the latest session is missing or failed, or there were two or more consecutive failures.

Check it daily. A missed session cannot be re-collected later from a forward-only source.

## Rates and dividends

- **Rates:**
  1. Download the Treasury Daily Par Yield Curve CSV for the year.
  2. Parse it with `amopt.data.carry.treasury_rows(date, {label: value}, treasury_published_ts(cal, date), dataset_id="us_treasury_par_curve", provenance=Provenance.OBSERVED)`.
  3. Write the rows to the `rates` table.

  Availability is conservative: the next session's open.
- **SPY dividends:** two kinds of row are recorded.
  1. A `scheduled` row for each date in the State Street schedule, with `schedule_published_ts` set to when you saw the schedule.
  2. A `declared` row when the amount is announced, with `declaration_ts` set to the announcement time.

  Never put the schedule date in `declaration_ts`; that would leak the amount (R-4-07).

## Retention and deletion

When a licence ends:
1. Delete the dataset's directory under `data/store/<table>/dataset_id=<id>` within the term the licence sets (Massive: 30 days).
2. Delete the raw logs that contain its data.
3. Set the dataset's `status` back to `not_approved`.

Manifests (`amopt.data.datasets`) contain only hashes and counts, and may be kept.

## Reproducible commands in this repository (no network)

```bash
uv run --no-sync python -I scripts/phase4/synthetic_sample.py   # synthetic store + reports
uv run --no-sync python -I scripts/phase4/schema_doc.py         # regenerates docs/phase4/schema.md
uv run --no-sync pytest tests/unit/test_phase4_*.py tests/integration/test_phase4_*.py
```
