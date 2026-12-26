# 5. Deployment, scalability and estimated costs

Prices were read on 2026-12-26 from each provider's own pages, except where a third-party page is
named. They are estimates to check before buying anything.

## 5.1 Proposed deployment

```mermaid
flowchart LR
  subgraph vercel["Vercel (web)"]
    WEB[Next.js app<br/>static + ISR]
  end
  subgraph render["Render (Python)"]
    API[FastAPI read API + calculator<br/>stateless, 1..N instances]
    CRON[Nightly batch<br/>cron job, billed per minute]
  end
  subgraph cf["Cloudflare R2"]
    RAW[(private bucket<br/>raw vendor data)]
    PUB[(public bucket + CDN<br/>published artefacts)]
  end
  VENDOR[(Licensed vendor)] --> CRON
  CRON --> RAW
  CRON --> PUB
  PUB --> API
  PUB --> WEB
  API --> WEB
```

Why these, against the alternatives:
- **Vercel for the web app.** You already deploy `bsm-pricer` and the Lab's frontend there, and
  Next.js is its native framework. Its Hobby plan is for personal, non-commercial use. A free
  public research tool may fit that, but if there is any doubt (sponsorship, a company), use Pro
  at $20 per user per month. Its alternative, a static export on Cloudflare Pages, costs $0 and
  loses on-demand rendering.
- **Render for Python.** It is the Lab backend's host, with native Docker. Cron jobs bill per
  minute while running ($1 a month minimum), so a nightly batch costs cents, not a
  $7-a-month always-on box. Fly.io is a good alternative; Render was chosen for the same
  operational reasons the Lab records.
- **Cloudflare R2 for artefacts.** No egress fees, which matters for a free public site whose
  traffic is downloads of published files. It costs $0.015 per GB-month, with 10 GB-months free.
- **No database at launch.** Immutable per-session artefacts plus an in-process cache (§1.8). A
  managed Postgres is the first addition if cross-session queries outgrow precomputation.

## 5.2 Monthly hosting estimate

| Item | Launch (T0, light traffic) | Growth (T1, ~100k page views/month) | Notes |
|---|---|---|---|
| Web (Vercel) | $0 (Hobby, if non-commercial) or $20 (Pro) | $20 | Pro includes 1 TB of transfer |
| API (Render) | $7 (Starter, 512 MB, 0.5 CPU) | $25 (Standard, 2 GB, 1 CPU), ×2 instances = $50 | FD pricing is CPU-bound; scale out on CPU |
| Batch (Render cron) | about $1 (the minimum) | $1–3 | Per minute; one run a session |
| Storage (R2) | $0 (inside 10 GB-month free) | under $5 | A session's published artefacts are small (JSON and Parquet); raw retention per licence |
| Domain | about $1–2 | about $1–2 | annualised |
| **Hosting total** | **≈ $9–30** | **≈ $72–80** | Excludes data |

These are planning numbers. They must be re-checked on the pricing pages, then measured: the
batch's real run time, and the API's CPU per request under load.

## 5.3 Data cost dominates

| Tier (§2.4) | Data cost per month (as found) |
|---|---|
| T0: inputs only, synthetic demo, research aggregates | **$0** |
| T1: T+1 historical | To negotiate: Databento usage-based; ThetaData $1,600 (startup discount up to 75%); Intrinio Startup $333→$999 (to verify); Massive Options Business $1,999. OPRA redistribution fee: not applicable to historical-only redistribution (registration to confirm) |
| T2: 15-minute delayed | T1 + OPRA $650 (query only) or $1,500 + the vendor's delayed add-on (for example $499 at Massive) |

**So a "free" platform is free to its users, not to run.** At T1 the realistic monthly cost is
the vendor licence plus roughly $10–80 of hosting. A cheap T1 needs a vendor that confirms T+1
public display at a modest price, or an academic or sponsorship arrangement. That is why the
roadmap launches T0 first.

## 5.4 Scalability notes

- **Read traffic:** CDN-served immutable files, so it scales with the CDN, not with the API.
- **Calculator traffic:**
  - CPU-bound and stateless, with each request capped.
  - At the measured FD time (121 ms), one CPU serves about 8 American FD prices per second, and
    lattice engines about 40.
  - Mitigations, in order: the cached identical inputs, BAW and LR as fast defaults with FD on
    request, then more instances.
- **Batch:**
  - Linear in quotes, and parallel by underlying and expiry. It reuses the Phase 10A workers
    with fail-fast and memory-safe sizing.
  - Adding QQQ, IWM and XSP roughly multiplies the run time; still minutes, not hours, on 2–4
    vCPU.
- **Failure modes:**
  - The batch is late or fails: the previous session stays published, and the banner shows its
    age.
  - The vendor is down: no new session.
  - The API is down: the web app can still read published artefacts directly from the CDN.

## Sources (read 2026-12-26)

- Vercel pricing and Hobby plan (personal, non-commercial use; Pro $20 per user per month).
  https://vercel.com/pricing, https://vercel.com/docs/plans/hobby
- Render pricing (Starter $7, Standard $25; cron billed per minute, $1 minimum; Key Value from
  $10). https://render.com/pricing, https://render.com/articles/how-much-does-cloud-application-hosting-cost-for-small-businesses
- Cloudflare R2 pricing ($0.015 per GB-month, 10 GB-month free, no egress fees).
  https://developers.cloudflare.com/r2/pricing
- Lab deployment rationale: `predictive-trading-lab/frontend/DEPLOYMENT.md` (read only).
