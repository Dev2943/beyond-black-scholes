# Data requirements for empirical research (planning; no data acquired)

Status: **WRDS/OptionMetrics access is pending** (blocker B-7). Nothing has been purchased,
downloaded or committed. Synthetic results in this repository are **not evidence of market
predictability**, and no claim is made from them.

Vendor facts below (coverage start, fields, terms) come from the handover's data-feasibility
research (Part 4 §2). That research was not re-verified for this document, and every item stays
behind the **purchase gate**. Before any acquisition, confirm from the vendor's data dictionary
or a sample file that the files contain: bid, ask, an underlying price at a matched timestamp,
expiry, strike, right, exercise style, open interest, and dividend or rate information. Then
record the licence in `data/licences.toml`.

## 1. What each research question needs

| question | minimum data | why |
|---|---|---|
| **Historical calibration** (cross-section fit at a date) | Per date: bid and ask for each contract, with an underlying price at the same timestamp; expiry, strike, right, exercise style and multiplier; a rate curve; dividends as announced, with declaration dates. Open interest and volume are useful for filters | Calibration targets quotes on one date; synchronisation error between option and underlying quotes biases implied volatility and carry |
| **Held-out pricing** (same date, contracts not used in the fit) | Everything above, plus enough contracts per date to hold some out by moneyness and tenor, and consistent quote filters | Track separation: calibration fit ≠ held-out pricing (`EvaluationTrack`) |
| **Genuine future price forecasting** (t → t + h) | A multi-year daily panel with **persistent contract identifiers** (the same contract's mid at t + h is the target); corporate actions and contract adjustments with effective dates; publication times for every field, so L1–L9 can be enforced; at least one stress period | Targets must be the same contract at t + h; the point-in-time controls need publication and effective times; power (below) |
| **European–American comparative research** | American options and European-exercise options observed on the same dates under the same filters, e.g. SPY options (American) with SPX/XSP index options (European) as the handover's control; dividend and rate information for carry | Exercise style must vary while the other inputs are controlled. SPY and SPX are different underlyings (an ETF that pays dividends vs an index), so carry has to be aligned explicitly. Early-exercise premiums are **model-implied**, never observed; a European price for a listed American contract is a **synthetic counterfactual** (`PriceProvenance`) |

## 2. Minimum viable dataset

This is the handover's starting point, which Phase 2V's power study refines.

- **Underlyings**: SPY first, with SPX (and XSP if covered; coverage not confirmed) as the
  European control. QQQ and IWM come after the SPY pipeline passes its gates, and single names
  only after the ETF results justify them.
- **Frequency**: daily near-close snapshots.
- **Columns**:
  - trade date and snapshot time; underlying price;
  - option identifier, expiry, strike, right, exercise style;
  - bid, ask, sizes if present, volume, open interest;
  - vendor IV and Greeks, for **diagnostics only** (L9);
  - dividends (announced, with declaration date) and rates.
- **Length**:
  - The handover's floor is 3 years including a stressed period, and it prefers 5–10.
  - The Phase 2V simulations show that with 500 dates (about 2 years), inference at a 20-day
    horizon is unreliable (DM size 0.067, block bootstrap 0.10), because there are only 25
    non-overlapping windows. 5- and 1-day horizons were adequate.
  - **Recommendation: at least 5 years (about 1250 dates) for any 20-day claim.** The final
    number must come from the MDE formula, using the long-run variance estimated on the real
    development period (`inference.mde`, `required_dates`), with the holdout's own power
    computed separately.

## 3. If WRDS/OptionMetrics access is not available

| route | what it allows | what it does not allow | status |
|---|---|---|---|
| **A. Forward collection** of daily snapshots from a source whose terms permit it | Pipeline and leakage checks on real records; short-sample cross-sectional pricing (calibration, held-out); after enough months, short-horizon forecasting | Any historical or multi-regime claim; stress periods; 20-day forecasting with adequate power for years | Possible now, after a terms-of-use check of the chosen source; no backfill exists |
| **B. Vendor sample files** (free samples) | Schema and field verification (the purchase gate); adapter tests | Any empirical result (too small, not representative) | No cost; needs licence review |
| **C. Paid historical data** (end-of-day files with bid/ask) | Everything in section 1, over many years | Intraday or execution-realism claims unless the product includes them | **Not purchased; requires the user's explicit approval and the purchase gate** |
| **D. Synthetic data** (this repository) | Numerical correctness, solver and calibration recovery on known truth, leakage harness, statistical size and power | **Any statement about market predictability** | In use; every record is labelled synthetic |

Recommendation (unchanged from the handover): use the university route if it is confirmed.
Otherwise start route A immediately, because forward collection cannot be accelerated later. Use
route C only with approval, after a sample file passes the gate.

## 4. Point-in-time requirements for any source

- **Publication time for every field.** Bulk history has an ingestion time of "today", so
  availability must be reconstructed from publication time. A conservative rule is needed
  where the vendor's convention is unknown; for example, open interest is assumed available at
  the next open.
- **Revision vintages.** If a source corrects data and the vintage is unknown, the dataset is
  labelled "vintage unknown" and claims are restricted (`PITStore.view(...,
  allow_unknown_vintage=True)` flags it).
- **Dividends** are stored as announced (with declaration time) or as forecasts (flagged).
  Forecasts are excluded unless an experiment enables them in its registration (L4).
- **Corporate actions** need both announcement and effective dates. Announcements are
  information; adjustments apply only from the effective date (L5).

## 5. Licensing and repository rules

- No restricted or licensed data is committed. The repository is public. Licensed data lives
  outside git, and only fingerprints (`dataset_fingerprint`) and manifests are committed.
- Every dataset id used by an experiment must exist in `data/licences.toml`, with its terms.
- Results on licensed data are reported as aggregates, within the licence's terms.
