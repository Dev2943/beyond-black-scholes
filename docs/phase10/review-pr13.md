# PR #13 corrective review (owner's review of 2026-12-24)

> `scripts/real/select.py` named below was renamed `scripts/real/select_models.py` by the
> Phase 10A hotfix (`docs/phase10/hotfix-10a.md`): the old name shadowed the standard
> library's `select` module.

The owner's targeted review of PR #13 at `803de59` raised six findings. The completed
synthetic research is accepted, and no forecasting model or experiment was added or
repeated.

Every finding was **reproduced on a clean checkout of 803de59 before it was corrected**:
- outputs: `review-pr13/reproduction-on-803de59.txt`;
- scripts: `review-pr13/*.txt`.

Each correction has targeted regression tests in `tests/integration/test_pr13_review.py`.
Everything uses synthetic fixtures only; no WRDS access or licensed data was involved, and
the real holdout was not touched.

| # | finding | reproduced on 803de59 | correction | tests |
|---|---|---|---|---|
| F1 | holdout coverage from file names: empty partitions counted | 132 files (2025-09..12 empty) gave a 24-month holdout ending 2025-12-31 | `readiness.verified_coverage` (manifests only; see below); `holdout_months` and `holdout_sessions` use it; new `readiness.py coverage` step; the drafts state the coverage and its fingerprint | `test_f1_*` (incl. a guard proving no holdout file is opened); `test_phase10b` partial-holdout test |
| F2 | FALLBACK counted as genuine in model selection | a candidate falling back on 30% of targets passed availability and was selected | primary criteria use GENUINE only; fallbacks counted and reported (`fallback_share`) | `test_f2_*` |
| F3 | economic improvement and ranking over each method's own targets, weighted per row | a candidate with no gain that abstained on the hardest 4% showed a 0.75 half-spread improvement | improvement, better benchmark, stability and ranking on targets matched across the methods compared, with the DM tests' date-level weighting (`matched_date_losses`) | `test_f3_*` |
| F3b | (found under F3) the DM date-level chains pooled SPX, XSP and SPY: the rule `0 if u == "IDX" else 1` was written for the synthetic market | 40 SPX contracts outweighed 4 SPY ones: −0.41 instead of 0 | `forecast_eval.chain_codes`: one chain per underlying. IDX stays 0 and ETF 1, so Phase 9's synthetic inference is unchanged | `test_f3_date_level_weighting_keeps_real_underlyings_apart` |
| F4 | `results.json` did not persist the counters; selection passed cost and reliability on missing evidence | a VALID results.json had no counters and no horizon; with no counters, `cost` and `reliability` passed | the evaluator records an explicit `lookahead` counter (zero included) for every method; `results.json` persists the counters, horizon, methods and costs; VALID requires them (`selection_evidence_recorded`); selection fails and names each missing measurement | `test_f4_*` |
| F5 | resume path not resolved | the documented relative `--resume data/wrds/...` path was refused | `real_research.resolve_run_dir`: relative paths from the current folder, absolute, dotted and symlinked paths all resolve; the result must be under `out_local/<experiment>/` | `test_f5_*`, incl. the exact Mac command parsed by `research.py`'s own parser |
| F6 | selection inputs and authorizations not bound | `select.py` loaded an h = 5 run as `--h1`, and runs with different code; an amended, unreviewed registration ran on the old authorization; generated drafts were not git-ignored | `authorize` takes the registration file and records its sha256; a run needs an authorization of its current registration recorded after its latest amendment. `check_selection_runs` verifies registry record, VALID status, authorization, horizon, binding (code, lock, vintage, inputs) and every registered setting except the per-horizon ones. `select.py` uses it and takes the session calendar from the protocol. `configs/real/drafts/` is git-ignored | `test_f6_*`, incl. `select.py` end to end |

## F1: how coverage is established without opening a quote file

`verified_coverage(data/wrds)` reads two files only:
- the acquisition manifest `full/manifest.json`, which the owner's deep verification and
  reconciliation already checked;
- the normalization manifest `normalized/manifest.json`.

It lists `normalized/option_quotes/*.parquet` by name, to check that every partition has a
manifest entry and every entry has a partition. For every month:
- the normalized month's recorded input hash for `option_price/<month>` must equal the
  verified download part's sha256;
- its input row count must equal the part's row count;
- the counts `rows_in`, `quotes` and `trade_dates` must be present.

A month with no quotes or no trade dates is **empty**, not covered. An empty month inside
the coverage is an error to investigate. For each covered month the result also compares
trade dates with XNYS sessions, so a partial last month is reported, never hidden. A test
guard makes every Python and pyarrow open of a 2024+ partition raise, and the tests assert
that none was attempted.

## What did not change

- **The synthetic Phase 9 results:** the evaluator's forecasts and inference are unchanged.
  The explicit zero counters add keys only, and the chain codes are identical on the
  synthetic markets.
- **Protocol, data and holdout:** the protocol is unchanged (v4). No download or
  normalization was requested, because none of the defects affects the downloaded or
  normalized data. The real holdout remains sealed and unopened.

## Gates

Local and CI results are recorded in `verification-report.md` §7.
