# Licensing register (Phase 4)

The machine-readable register is `data/licences.toml`. Code enforces it:
- `amopt.data.licensing.require_use` refuses unregistered datasets, datasets whose status is not `available`, unpermitted purposes, and expired retention;
- `amopt.data.store.ParquetStore` checks the dataset's licence and its registered provenance on every write, and refuses unignored paths inside a git work tree unless `commit_to_git` is permitted;
- `amopt.data.collect` checks the licence before any network call.

This page is the human-readable view as of 2026-12-22 (updated in the Phase 5 corrective review). The terms are summarised in
`docs/phase4/providers.md`; none of this is legal advice.

## Datasets available now

Apart from WRDS (licensed, kept local), all available datasets are own work.

| dataset | provenance | status | permitted |
|---|---|---|---|
| `synthetic` | synthetic | available | research, publish_aggregates, redistribute, commit_to_git |
| `synthetic_chains` | synthetic | available | research, publish_aggregates, redistribute, commit_to_git |
| `sample_fixtures` | sample (hand-written) | available | research, commit_to_git, redistribute |
| `wrds_optionmetrics_ivydb` | observed (WRDS / OptionMetrics) | available (terms confirmed by the user 2026-12-22) | acquire_local, research, publish_aggregates (derived results only). **No** redistribute, **no** commit_to_git. The personal authorization and retention deadline are kept locally in `data/wrds/authorization.json`; the full download needs a retention deadline (pending) |

## Datasets awaiting approval

These are observed market data. None is approved.

| dataset | branch | status | key terms found | what approval needs |
|---|---|---|---|---|
| `massive_options` | C | not_approved | personal non-business; no redistribution or publication; delete within 30 days of the licence ending | paid Options plan, confirmed to include quotes |
| `tradier_chains` | C | not_approved | personal use only; account holders only; no redistribution | funded brokerage account |
| `thetadata_eod` | C | not_approved | personal, non-commercial | free account; adapter after field check |
| `cboe_datashop_eod` | C | not_approved | data policies not yet reviewed; SPX underlying needs a CGI licence | purchase, and a review of the policies |
| `us_treasury_par_curve` | A | pending | US government data; reuse terms to confirm | read the terms on the site |
| `forward_collected_chains` | A | not_approved | superseded by the per-provider entries | (none) |

## Rules

1. **No observed row in git.** Every licence found forbids redistribution, and this repository is public. `data/*` is ignored except `README.md`, `licences.toml` and `synthetic/`; `*.parquet` is ignored everywhere. `tests/integration/test_layering.py` checks the ignore rules.
2. **Provenance is part of the licence entry.** A synthetic or sample row cannot enter an observed dataset, nor the reverse.
3. **Publishing aggregates** (statistics or charts in public write-ups) is permitted for no observed dataset yet. It is granted per dataset, only after its terms are read for that question.
4. **Credentials** live in environment variables only and are never logged or committed. The WRDS password is handled only by the `wrds` package on your machine (prompt or `~/.pgpass`).
5. **Licensed data stays local.** WRDS rows live only under the git-ignored `data/wrds/` on your machine, and are not sent to external AI services. Only aggregate-only reports (`reports/shareable/`, scanned for identifiers) are designed for sharing, and sharing them is still your decision under the WRDS terms.
6. **WRDS is a research source, not a platform feed.** The public platform must use a separately licensed live or delayed market-data source, or user-provided inputs (roadmap).
5. **On licence end:** follow `docs/phase4/collection.md`, "Retention and deletion".
