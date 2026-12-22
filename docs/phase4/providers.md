# Option data providers: investigation and options for approval (Phase 4)

**Read on 2026-12-22**, from each provider's current documentation, terms and pricing pages, or
from third-party pages that name their source and check date where the provider's own page
could not be fetched. Prices change, so every price below must be re-checked on the provider's
own page before anything is bought. **Nothing was purchased. No account was created or
authorised. No data was downloaded.** This workspace cannot reach any provider: the agent proxy
refused `api.massive.com` and `home.treasury.gov`. Live collection therefore has to run on your
machine.

Your instruction for this case was: "If no suitable source is available without payment or
additional account authorization, finish the provider-independent implementation and present
the available options for my approval." **That is the situation:** every source of option
quotes requires either an account, a payment, or both. The implementation is complete and
provider-independent; the options are below.

## What the research needs from a source

The research needs daily near-close snapshots for SPY (American) and for SPX/XSP (European).
Each snapshot needs, per contract:
- bid and ask with their quote times;
- strike, expiry, right and exercise style;
- volume and open interest;
- a synchronised underlying price;
- our own retrieval time.

For the comparative goal it also needs SPX/XSP coverage, dividends with announcement times,
and rates. The licence must allow at least private research with local storage.

## Candidates

### Massive (formerly Polygon.io)

- **Access:** an account, plus a paid Options plan for chains.
- **Cost (as found):** Options Basic is free; Starter $29/month (15-minute delayed); Developer $79; Advanced $199. These are third-party listings, so verify them on massive.com/pricing.
- **What the API provides:**
  - `/v3/snapshot/options/{underlying}` is not in Options Basic; it is included from Starter up (15-minute delayed on Starter and Developer).
  - `last_quote` is returned only on plans that include quotes; whether Starter does is **not confirmed**.
  - Index chains use `I:SPX`.
  - Open interest is "held at the end of the last trading day".
  - Dividends (with declaration and ex dates) are in all Stocks plans, with 2 years of history on Basic.
- **Licence:** Market Data Terms (updated 2025-08-28) allow personal, non-business use only, and no sharing, redistribution or publication. Stored data must be deleted within 30 days after the licence ends. Personal analyses that contain no data and cannot recreate it may be kept.
- **Fit:**
  - forward: good, if Starter includes quotes;
  - historical: day aggregates and flat files on paid plans;
  - adapter: `amopt.data.adapters.massive` (written to the documented shape; gate G1).

### Tradier (brokerage API)

- **Access:** a funded Tradier Brokerage account.
- **Cost (as found):** market data is free to account holders; the brokerage plans and fees apply.
- **What the API provides:** chains per expiry, with bid, ask and sizes, `bid_date` and `ask_date`, open interest and `contract_size`. Greeks and IV come "courtesy of ORATS". No history is kept for expired options.
- **Licence:** the APIs are entitled for personal use only unless you are a Tradier Partner. Data is provided only to active account holders and cannot be redistributed.
- **Fit:**
  - forward: good;
  - historical: none for expired options;
  - adapter: `amopt.data.adapters.tradier`.

### Charles Schwab Trader API (individual)

- **Access:** a Schwab brokerage account, plus an individual developer app approved by Schwab.
- **Cost (as found):** free to account holders.
- **What the API provides:** `/chains`, quotes and market hours, over OAuth with a browser approval step. The community libraries cite a limit of 120 requests per minute.
- **Licence:** Schwab's API terms were **not read** (not reached in this session).
- **Fit:**
  - forward: good, once approved;
  - historical: no;
  - adapter: not written (the fields were not verified).

### Interactive Brokers

- **Access:** an IBKR Pro account with a market-data subscription and minimum equity.
- **Cost (as found):** OPRA top of book is listed at USD 1.50 (non-professional) on IBKR's pricing page; the account minimums apply.
- **What the API provides:** OPRA quotes through TWS or the API. Indices may need separate subscriptions.
- **Licence:** exchange subscriber agreements (non-professional, personal use).
- **Fit:**
  - forward: possible, but needs TWS or the Gateway running;
  - historical: limited;
  - adapter: not written.

### ThetaData

- **Access:** a free account (Theta Terminal) for EOD data; paid tiers for intraday.
- **Cost (as found):**
  - the free tier gives historical EOD data at a rate of 20-30 requests per minute, with a 1-day delay;
  - Options Value is $40/month (1-minute data), Standard $80 and Pro $160.
- **What the API provides:**
  - EOD reports generated at 17:15 ET (OPRA publishes no national EOD).
  - The free start date is unclear: the docs show "first access 2023-06-01" in one table and "1 year" of history elsewhere (unresolved).
- **Licence:** the subscriber agreement allows personal, non-commercial use.
- **Fit:**
  - historical EOD backfill: possible, free with an account;
  - forward: EOD only on the free tier;
  - adapter: not written (the fields were not verified).

### Cboe DataShop, Option EOD Summary

- **Access:** a purchase of files.
- **Cost (as found):** the product page (dated 5 Dec 2024, so likely stale) lists $25-35 per symbol per month, and $3,000-4,200 per year for the full market. The academic discount is 50%, with a $500 minimum.
- **What the files provide:**
  - snapshots at 15:45 ET and at the end of day, with bid, ask, sizes, underlying bid/ask, VWAP and open interest, from January 2012;
  - SPX/OEX underlying bid/ask require a separate Cboe Global Indices licence (from $1k/month).
- **Licence:** DataShop data policies **not yet reviewed**.
- **Fit:**
  - historical: excellent, and the 15:45 snapshot matches the collection design;
  - adapter: `amopt.data.adapters.cboe_eod` (file adapter).

### WRDS / OptionMetrics (UMass)

- **Access:** a UMass WRDS subscription, if your programme is eligible.
- **Cost (as found):** institutional.
- **What it provides:** the IvyDB US history (SPY, SPX, XSP).
- **Licence:** UMass terms **not yet reviewed**. Eligibility for the MSBA was not confirmed (earlier finding: confirmed for the Master of Finance only).
- **Fit:**
  - historical: the best fit for the research;
  - adapter: waits for the data dictionary (gate G1).

### Alpaca

- **Access:** a free account.
- **Cost (as found):** Basic is free, with the **indicative** feed. OPRA needs Algo Trader Plus at $99/month.
- **What it provides:** the indicative quotes "are not actual OPRA quotes", and its trades are delayed derivatives. History starts in February 2024.
- **Licence:** personal.
- **Fit:**
  - free tier: **unsuitable** (not real quotes);
  - paid: possible.

### Cboe website delayed quotes

- **Access:** none.
- **Cost:** free to view.
- **What it provides:** the page data comes from unauthenticated JSON endpoints.
- **Licence:** the Cboe website terms allow viewing and "one copy" for personal, non-commercial use. They do not allow storing the materials in "an electronic retrieval system".
- **Fit:** **not usable**: automated collection and storage would go against the terms.

### US Treasury Daily Par Yield Curve (rates)

- **Access:** none.
- **Cost:** free.
- **What it provides:** daily CSV and XML, tenors 1 month to 30 years. The inputs are indicative quotes taken at about 3:30 p.m.
- **Licence:** US government data; the reuse terms have to be confirmed on the site.
- **Fit:**
  - rates: yes, collected on your machine;
  - parser: `amopt.data.carry.treasury_rows`.

### SPY distribution schedule (State Street)

- **Access:** none.
- **Cost:** free.
- **What it provides:** a PDF schedule of ex, record and pay dates for the year, with the amounts declared later.
- **Licence:** sponsor publication.
- **Fit:** dates only, and they are entered as `scheduled` rows; amounts come from the declaration.

**Two facts that shape the design.**
1. **SPX index level.** The SPX index level itself (and SPX/OEX underlying quotes in vendor files) is licensed separately. The European leg therefore uses the forward implied by SPX put-call parity (`amopt.data.carry.parity_forward`), not an index feed. The parity forward is also the more accurate input.
2. **No redistribution.** None of these licences allows redistribution. No observed row may ever enter this public repository (`data/` is git-ignored; the store refuses any unignored path in a git tree unless the dataset may be committed). Whether published aggregate statistics are allowed differs by provider and is not granted to any of them yet.

## Options for your approval

Each option names what you would need to do and what it unlocks. Nothing happens until you
choose; then I set the dataset's `status = "available"` and its permitted purposes in
`data/licences.toml` from the terms you accepted.

1. **Forward collection, free with an account you may already have.**
   - What it takes: Tradier or Schwab (brokerage account; Schwab also needs developer-app approval).
   - What it covers: SPY and SPX/XSP chains near the close, daily, from the day it starts.
   - Cost: no data fee; the account terms apply.
   - Licence: personal research only.
2. **Forward collection, paid, no brokerage account.**
   - What it takes: Massive Options Starter, about $29/month as found. First confirm that Starter returns `last_quote` (if not, Developer at $79).
   - Adapter: ready.
3. **Historical backfill, free with an account.**
   - What it takes: ThetaData free EOD (history depth to confirm).
   - What it covers: bid/ask at its EOD report time, not at 15:45 ET.
   - Adapter: not yet written.
4. **Historical, institutional.**
   - What it takes: ask UMass whether WRDS OptionMetrics is available to MSBA students, with its retention and redistribution terms (gate G0).
   - What it gives: the best history, and it costs nothing if eligible.
5. **Historical, paid files.**
   - What it takes: Cboe DataShop Option EOD Summary for SPY and SPX/XSP. Use the academic discount if eligible, and verify the price and data policies first.

**Rates:** the Treasury par curve, collected on your machine (no account). **Dividends:** the
SPY schedule from State Street, with amounts from the provider's dividend endpoint.

My suggestion, for your decision:
- **Now:** option 4 (ask UMass; free, the best history) together with option 1 or 2. Forward collection needs to start early, because every month of forward data is a month that cannot be bought later at any price from these personal-use sources.
- **Later:** add option 5 only if UMass access is refused.

## Sources

Read on 2026-12-22:
- Massive docs: option chain snapshot (plan access, fields), dividends endpoint (plan access), Market Data Terms of Service (2025-08-28).
- Third-party pricing summaries for Massive, ThetaData and Alpaca.
- Tradier docs (overview, FAQ: personal use only; chains reference).
- Schwab developer portal (via community library documentation).
- IBKR market-data requirements and pricing.
- ThetaData subscriptions page and subscriber agreement.
- Cboe DataShop Option EOD Summary product page (cert site) and academic discount.
- Alpaca market-data docs.
- Cboe website terms (updated 16 Nov 2022).
- US Treasury interest-rate statistics.
- State Street SPDR distribution schedule (2026).
- NYSE holidays and trading hours.
- Cboe hours and holidays, SPX specifications, extended trading hours.
