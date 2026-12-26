# 2. Public market data: providers, licensing and the research/platform boundary

**Read on 2026-12-26** from OPRA's fee schedule as filed with the SEC, providers' own pages, and
third-party pages that name their source. Prices and terms change: every figure must be
re-checked on the provider's own page, and every interpretation confirmed **in writing with the
provider and with OPRA**, before anything is signed. Nothing was purchased, no account was
created, no data was downloaded. This is not legal advice.

## 2.1 The rule that shapes the design: OPRA's three time classes

Every US listed option quote, SPY and SPX included, is OPRA data. OPRA's fee schedule (the
version filed with the SEC in November 2025) distinguishes three classes:

| Class | OPRA's definition | What a public website owes OPRA |
|---|---|---|
| **Current** (real-time) | Transmitted within the preceding 15 minutes | Vendor Agreement, Redistribution Fee, and per-subscriber fees (for example $1.25 a month per nonprofessional) |
| **Delayed** | No longer current (at least 15 minutes old) | Vendor Agreement and **the Redistribution Fee**: $1,500 a month, or **$650 a month for a "query" service without auto-refresh**. Delayed requests are not counted for usage-based fees. |
| **Historical** | A trading day's data becomes historical **upon the opening of trading on the next trading day** | **The Redistribution Fee does not apply** to a vendor whose redistribution is limited solely to historical data |

Two vendor articles say there are "no OPRA fees" for delayed data. That is true of
per-subscriber fees, but OPRA's own schedule still lists the Redistribution Fee for delayed
redistribution. The schedule is the authority, so this design assumes the fee.

**Consequence.**
- A platform that publishes each session's snapshot only after the next session's open serves
  only historical OPRA data, and owes OPRA no redistribution fee.
- Whether OPRA still expects a vendor registration for historical-only redistribution should be
  confirmed with OPRA (opra@opraplan.com). One vendor notes that registration may be needed even
  for delayed data.
- The research and the forecasts are built on daily near-close snapshots, with horizons of 1 and
  5 sessions. So a T+1 publication loses nothing the research measures.

**Upstream rights are separate from OPRA's.** The vendor that delivers the data must also grant
redistribution or public display. OPRA's carve-out removes OPRA's fee, not the vendor's licence.
Every personal plan reviewed in Phase 4 forbids it.

## 2.2 Index levels, rates and dividends

- **SPX index level.** It is licensed separately (S&P Dow Jones Indices, through Cboe Global
  Indices for SPX/OEX underlying quotes; Phase 4). The research already avoids it: the
  European leg uses the **put-call-parity forward** (`amopt.data.carry.parity_forward`). The
  platform shows that forward, labelled as implied from option prices, and never an index feed.
- **Rates.** The US Treasury Daily Par Yield Curve is published free by the Treasury: indicative
  quotations taken by the New York Fed at about 3:30 p.m. As US government data it is expected
  to be freely reusable. The Treasury site's reuse statement is still to be confirmed; its entry
  in `data/licences.toml` is already `pending`.
- **SPY dividends.** State Street publishes the SPDR distribution schedule (dates). Amounts come
  from the licensed vendor's dividend endpoint, or from State Street's declarations. Both are
  to be confirmed for public display.

## 2.3 Providers that can license public display

Phase 4's providers (personal use) are excluded. These sell commercial or display licences:

| Provider | What it sells | Price as found | Public display | Fit |
|---|---|---|---|---|
| **Databento** (OPRA.PILLAR) | Historical OPRA, pay as you go, on a T+1 basis (from 2023-03-28); live on plans | Usage-based for history | Databento applies no restrictions of its own and passes through the publisher's. Its licensing guide says no licence is needed to *access* historical data, but lists redistribution as an exception that needs one. **To confirm in writing:** public display of T+1 OPRA historical data, and derived values | **Best fit for the T+1 design, if confirmed**; history starts only in 2023 |
| **Massive** (formerly Polygon.io) | Options Business: Greeks, IV, open interest, "fair market value", unlimited API calls; a "Full Market Delayed" add-on for 15-minute delayed trades and quotes; real-time add-on | **$1,999/month** (Business, monthly; 20% off annually); delayed add-on **$499/month**; real-time add-on $1,999/month | Massive's knowledge base: showing data in your own app needs a Business subscription; derived values are covered by it. Its page says the Business plan has "no exchange reporting requirements" | Strong product; expensive for a free platform; adapter already exists (`amopt.data.adapters.massive`) |
| **ThetaData** (commercial) | Options data for business use | **$1,600/month**, billed annually; "up to 75% discount" for startups | Redistribution only under a commercial agreement that permits it | Possible with the startup discount; to negotiate |
| **Intrinio** | Startup plan with display rights | $333/month for 6 months, then $666, then $999 (a competitor's comparison page, 2026-10-23; to verify on Intrinio's site); Intrinio notes OPRA bills its own fee for displaying delayed data | Display rights on the Startup plan; the Individual plan forbids display | Cheapest display licence found, if it covers options |
| **Cboe DataShop / Cboe Global Data** | EOD option files; All Access API for non-SIP data | Varies; SIP fees passed through | The All Access licence covers non-SIP data only; OPRA (SIP) data needs OPRA's licence | Historical files; not a forward feed |

**Not usable for a public site:**
- the Cboe website's delayed quotes (terms forbid storage);
- yfinance and Yahoo (no licence);
- broker APIs (Tradier, Schwab, IBKR: personal use);
- Alpaca's free indicative feed (not OPRA quotes);
- MarketData.app self-serve plans (no redistribution rights).

## 2.4 Data tiers the platform can run in

| Tier | Data | Licences | Monthly data cost (as found) | What users get |
|---|---|---|---|---|
| **T0: inputs only** | Visitor's own inputs; synthetic demo chains (labelled) | None | **$0** | Calculator (every engine, European vs American, Greeks, IV); research results (aggregates); synthetic demo of every screen |
| **T1: T+1 historical** (recommended first market tier) | Each session's snapshot, published after the next open | Vendor display licence for historical data; OPRA: no redistribution fee for historical-only (confirm registration) | From negotiation with Databento (usage-based) or ThetaData (startup discount on $1,600), to $1,999 (Massive Business) | Everything: chains, market vs fair value, surfaces, forecasts from yesterday's close, live track record |
| **T2: 15-min delayed intraday** | Delayed snapshots during the day | Vendor delayed-display licence; OPRA Vendor Agreement and Redistribution Fee ($650/month for query-only, $1,500 with auto-refresh) | T1 + about $650–1,500 OPRA + vendor add-on (for example $499 at Massive) | Intraday market vs fair value; forecasts stay daily |
| T3: real-time | Not proposed | Per-user OPRA fees, reporting | n/a | n/a |

**Recommendation.**
- Launch on **T0** while Phase 10 runs. It is free and exercises the whole stack.
- Move to **T1** once a vendor confirms in writing that T+1 public display is permitted, with
  its price.
- Consider T2 only if users need intraday values. The forecasts are daily either way.

## 2.5 Licensed research data and public platform data: the boundary

| | Research plane | Platform plane |
|---|---|---|
| Data | WRDS / OptionMetrics IvyDB (licensed, academic, private) | Display-licensed vendor data (T1/T2), user inputs, synthetic |
| Where | Your Mac, `data/wrds` (git-ignored) | Platform cloud bucket (private raw store, public published artefacts) |
| Credentials | Your WRDS account (never in the platform) | Vendor key (never on the research machine's repo) |
| What may leave | Aggregates admitted by `assert_shareable`, as `publish_aggregates` permits | What the vendor licence and OPRA's class permit |
| Crossing | The research release bundle: selection report, per-method aggregate metrics, model-release manifests, hashes | Nothing flows back to research |
| Models | Registered methods evaluated on development/holdout data | The *same code*, fitted daily on platform data; no WRDS-fitted parameter |

Before the first release bundle is published, please confirm one point with WRDS/UMass:
publishing aggregate performance statistics computed from OptionMetrics on a public website.
`data/licences.toml` records your confirmation that publishing derived research results is
permitted; a public website is a form of publication worth confirming explicitly.

## 2.6 Decisions needed from you

1. The data tier to launch (T0 now; T1 after a written confirmation).
2. Which vendors to approach for written T+1 public-display terms. The order proposed is:
   - Databento;
   - ThetaData (startup discount);
   - Intrinio;
   - Massive.
3. Whether to write to OPRA to confirm the historical-only treatment and any registration.
4. The WRDS/UMass confirmation in §2.5.

## Sources (read 2026-12-26)

- OPRA fee schedule, Exhibit 1 to SEC Release 34-104267 (2025): Redistribution Fee entry,
  footnote 6 (historical), footnote 8 (query service). https://www.sec.gov/files/rules/sro/nms/2025/34-104267-ex1.pdf
- OPRA FAQ (current data definition). https://opraplan.com/faqs
- ThetaData, OPRA fee guide (2026-05-29); commercial pricing. https://thetadata.net/articles/2026-05-29-opra-fee-guide-for-options-market-data, https://thetadata.net/commercial-use
- MarketData.app, OPRA fees and licensing. https://www.marketdata.app/education/options/opra-fees/
- Massive, Options Business page; knowledge base "Which plan do I need to show Massive data in my app". https://massive.com/business-options, https://massive.com/knowledge-base/article/which-plan-do-i-need-to-show-massive-data-in-my-app
- Massive vs Intrinio comparison (prices as of 2026-10-23). https://massive.com/compare/massive-vs-intrinio
- Intrinio display selection page. https://account.intrinio.com/simplify-choose-data-display
- Databento: OPRA data announcement; licensing FAQ; pricing preview. https://databento.com/blog/opra-data, https://databento.com/blog/introduction-market-data-licensing, https://databento.com/pricing-preview
- Cboe DataShop SIP fees; All Access API. https://datashop.cboe.com/sip-fees, https://datashop.cboe.com/cboe-all-access-api
- US Treasury interest rate statistics. https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics
- Phase 4 provider review (2026-12-22): `docs/phase4/providers.md`.
