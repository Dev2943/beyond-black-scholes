# Data dependency register

Nothing here was purchased, assumed or fabricated. Machine-readable licence status lives in `data/licences.toml`.

| Id | Branch | What | Status | Blocks | What can proceed without it |
|---|---|---|---|---|---|
| synthetic | A | Paths, chains and surfaces generated from explicit parameters and seeds | **Available** | – | All of Phases 1–5 (pricing, convergence, parameter recovery, calibration on synthetic surfaces) |
| forward_collected_chains | A | Option-chain snapshots collected going forward from a source whose terms permit it | **Not approved**: no source chosen; its terms of use must be recorded before the first snapshot | Real-data held-out pricing on a short, recent window | Collector design and storage schema |
| wrds_optionmetrics_ivydb | B | OptionMetrics IvyDB US through UMass WRDS | **Pending**: account requested, institutional approval not confirmed; ETF coverage, history length and post-graduation retention **unconfirmed** | Historical panel studies, forecasting, hedging backtests (Phases 6–10) | Adapter written against the common interface and tested on synthetic files with the documented schema, once the schema can be read from WRDS documentation |
| paid vendor | C | Any commercial history | **Not requested**: only after explicit approval and vendor verification | – | – |
| rates curve | A/B | Risk-free curve (e.g. Treasury/OIS) | **Unresolved**: source and point-in-time availability not yet chosen | Real-data pricing | Synthetic flat/term curves |
| dividends | A/B | Declared cash dividends with declaration (publication) and ex-dates | **Unresolved**: needs both timestamps (correction 4); OptionMetrics distribution data to be checked once access exists | American pricing on real dividend-paying underlyings | The interface and the visibility rule are implemented and tested |

Questions to put to WRDS/UMass once the account is approved: which OptionMetrics tables the subscription includes (prices, volatility surface, distributions, zero curve); ETF coverage (e.g. SPY); history start and update lag; whether data may be kept on a personal machine and after graduation; and whether aggregated results may be published.
