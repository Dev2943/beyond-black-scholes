# 1. Architecture proposal

**Status: proposal, not approved.** Nothing here is implemented. This document changes no
research code, no registration and nothing on `main`.

## 1.1 What already exists, and what it decides

The proposal starts from the repository at `main` 8596ba7 and the two related projects, both
read only:

| Source | What it fixes for the platform |
|---|---|
| `docs/roadmap.md`, product objective | The platform is free and public. **Fair value is not a forecast**, and the interface must say which one it shows. No model is assumed superior. Platform data comes from a licensed live or delayed source, or from user inputs. WRDS rows are never served. Observed and counterfactual prices stay labelled. |
| `docs/roadmap.md`, phase table | Phase 11 is "Trading Lab: versioned export only"; Phase 12 is "Report and dashboard". This request calls the platform "Phase 11". See §1.10 for the reconciliation, which is yours to decide. |
| ADR-0002 and `docs/phase0/05-architecture.md` | Six subsystems with an enforced, acyclic import graph (`tests/integration/test_layering.py`). `pricing` may not import FastAPI, HTTP clients, pandas, yfinance or WRDS. **Any API or frontend is a separate top-level package, or a separate repository.** |
| ADR-0006 and `data/licences.toml` | Licensed data never enters git. Each dataset has permitted purposes. WRDS/OptionMetrics allows `research` and `publish_aggregates` (statistics, fitted parameters, figures, never rows), not `redistribute`. The code licence is undecided ("all rights reserved" until you choose). |
| `docs/phase4/providers.md` | Every forward-collection source whose terms Phase 4 read (Massive individual plans, Tradier, IBKR, ThetaData's subscriber agreement, Alpaca, the Cboe website) is personal use, with no redistribution. Schwab's terms were not read. None of them can feed a public site. |
| `amopt.pricing` (`Pricer` protocol) | `price(VanillaContract, MarketState) -> ContractPrice` with status, Greeks and diagnostics. It is implemented by `BSMEngine`, `CRREngine`, `LREngine`, `FDEngine`, `BAWEngine`, `models.engines.FourierEngine` (Heston and Bates through `CFModel`), `MertonSeriesEngine` and `models.american.ModelEngine`. |
| `amopt.forecasting` | `Method.fit(History, Panel, H)` then draws of spot and implied volatility, or prices (`Draws`). `History` raises `LookaheadError` after its cutoff. A market is anything implementing `engine.MarketData`. |
| `amopt.validation` | Hash-chained registry, single-use holdout, `assert_shareable` for reports leaving the machine, and the Phase 10 selection protocol (five tracks; promotion only by the registered rule). |
| Predictive Trading Lab (`70db766`) | C++ engine with no option instrument, multiplier, expiry or exercise (Phase 0 audit). Its web layer is FastAPI plus Next.js 15, React 19, TanStack Query, Recharts and Tailwind, with the backend on Render and the web app on Vercel. The backend is deliberately a single stateful process. |
| `bsm-pricer` | A static teaching site on Vercel, with Black-Scholes ported to JavaScript and checked against Python. |

## 1.2 Goals and non-goals

**Goals.**
1. Explore listed SPY options (American) and SPX options (European), and later XSP and other
   underlyings, contract by contract.
2. Show the observed market price beside theoretical fair values from several engines, each
   labelled as a model value.
3. Show 1-day and 5-day forecasts with predictive intervals, from the methods that pass
   validation, always beside the registered benchmarks.
4. Show Greeks, our own implied volatilities, smiles, term structures and fitted surfaces, with
   their arbitrage diagnostics.
5. Compare model performance: retrospective (the registered research results, aggregates only)
   and prospective (a live track record scored on platform data), never merged.
6. Keep latency low and running costs small, so the platform can stay free to use.

**Non-goals (for now).**
- Real-time data, order entry, brokerage links, accounts or personalised advice.
- Anything that serves WRDS/OptionMetrics rows or rebuilds them.
- Options trading inside the Lab: its engine cannot represent options (Phase 0 audit).
- Adding a model because it is complex. A method is shown as validated only if the registered
  rule promoted it.

## 1.3 System context

```mermaid
flowchart LR
  subgraph research["Research plane (your Mac, private)"]
    WRDS[(WRDS / OptionMetrics<br/>licensed rows)]
    AM[amopt research runs<br/>registry, holdout]
    REL[[Research release bundle<br/>shareable aggregates only]]
    WRDS --> AM --> REL
  end
  subgraph platform["Platform plane (cloud)"]
    V[(Display-licensed vendor<br/>T+1 or delayed)]
    ING[Ingest + quality]
    BATCH[Nightly batch<br/>IV, surfaces, fair values,<br/>forecasts, scoring]
    STORE[(Private store<br/>raw vendor data)]
    PUB[(Published artefacts<br/>CDN, after embargo)]
    API[FastAPI<br/>read API + calculator]
    WEB[Next.js web app]
    V --> ING --> STORE --> BATCH --> PUB
    PUB --> API --> WEB
  end
  USER((Visitor))
  LAB[Predictive Trading Lab]
  REL -- "signed, hash-checked<br/>(model releases, metrics)" --> BATCH
  WEB --> USER
  USER -- "own inputs" --> API
  PUB -- "versioned signal file" --> LAB
```

The research plane and the platform plane share code (a pinned `amopt` release), never data.
The only thing that crosses from research to platform is the **research release bundle**
(§1.5): files that `assert_shareable` already admits, plus model-release manifests.

## 1.4 Components

| Component | Responsibility | Technology | Notes |
|---|---|---|---|
| `ingest` | Pull the licensed vendor's snapshot (SPY and SPX chains, underlying, dividends), map it to `amopt.chain.v1`, run quality screening | Python job; vendor adapter on the Phase 4 adapter base | One adapter per approved vendor; gate G1 (fields checked) applies again |
| `store` | Keep raw vendor data privately for as long as the licence allows | Private object storage bucket (Parquet), partitioned by date | Never public; retention set from the vendor's terms |
| `batch` | Our implied volatilities, surfaces, fair values per engine, Greeks, forecasts per released method, scoring of past forecasts | Python job reusing `amopt`; runs after the close | Writes published artefacts only for sessions past the embargo (§1.6) |
| `publish` | Immutable, content-addressed JSON and Parquet artefacts per session; a `latest` pointer | Object storage behind a CDN | The read API and the web app read these; no database is needed at launch |
| `api` | Read endpoints over the published artefacts; a calculator for user inputs; the model registry; performance | FastAPI, uvicorn, pydantic v2 | Stateless, so it scales horizontally (unlike the Lab's backend) |
| `web` | The dashboard | Next.js (App Router), React, TanStack Query, a charting library, Tailwind | Same stack as the Lab, for one way of working; no code is imported from the Lab |
| `release` | Verify and load research release bundles | Small CLI in the platform package | Rejects unsigned or hash-mismatched bundles |
| `export` | Versioned signal files for the Lab (§6) | Part of `batch` | Derived from platform data only |

**Where the code lives.** ADR-0002 requires the API and frontend to be separate from
`amopt`. There are two options; the choice is yours:

- **A: separate repository** (recommended), for example `beyond-black-scholes-platform`.
  - It holds `platform/` (Python: `ingest`, `batch`, `api`, `release`) and `web/` (Next.js).
  - It depends on `amopt` at a **tagged release** (for example `amopt==0.11.0` from a git
    tag).
  - The research repository keeps its minimal dependencies (numpy and scipy, plus optional
    data extras) and its governance.
  - Its CI never needs web tooling.
  - A licence mistake in the platform cannot reach the research history.
- **B: monorepo**, with top-level `src/amopt_platform/` and `web/` added to this repository.
  - It is simpler to change both sides at once.
  - But it adds FastAPI, pydantic, HTTP clients and Node to a repository whose `pyproject.toml`
    deliberately says dependencies arrive only "in the phase that first needs them".
  - The layering test would also have to grow a second graph.

Either way, a new layering rule is enforced by test. Platform code may import only
`amopt.core`, `amopt.pricing`, `amopt.models`, `amopt.volsurface`, `amopt.calibration`,
`amopt.forecasting` (except `real_data`/`real_inputs`) and `amopt.data` (schema, calendar,
quality, carry). It may not import any WRDS/OptionMetrics adapter, `validation.real_*`, the
registry or the holdout modules.

## 1.5 Separating licensed research data from public platform data

Three data classes, each tagged on every value the API returns:

| `data_class` | Source | May be shown publicly? | Examples |
|---|---|---|---|
| `research_aggregate` | Research release bundle (from WRDS-based registered runs) | Yes, aggregates only, as `data/licences.toml` permits (`publish_aggregates`) | CRPS, coverage and DM statistics per method, horizon and style, with their registration id |
| `market_historical` / `market_delayed` | The display-licensed platform vendor | Only as its licence and OPRA allow (§2); `historical` = after the next session's open | bid, ask, mid, volume, open interest, underlying; our IVs, fair values and forecasts computed from them |
| `user_input` | The visitor | It is theirs; never stored | Calculator inputs and outputs |
| `synthetic` | `amopt` synthetic markets | Yes, always labelled | Demo chains before a vendor is licensed |

**Rules, each enforced in code, not only documented:**
1. **No WRDS row, and no model fitted on WRDS rows, runs in production.** Production methods are
   fitted on platform data at run time; P-measure methods are fitted on each day's own trailing
   history anyway. The research plane decides *which methods* qualify, never their parameters.
   That makes the question of whether fitted parameters count as "derived data" irrelevant.
2. **The research release bundle is the only crossing.** It holds:
   - the selection report (already shareable);
   - per-method summaries already admitted by `assert_shareable`;
   - registration ids and fingerprints;
   - a manifest with sha256 values.

   It holds no per-contract, per-day or per-price record. `release verify` re-runs
   `assert_shareable` on every file and refuses the bundle otherwise.
3. **Platform storage cannot see research storage.** They are different machines, buckets and
   credentials. The platform has no WRDS credential and no path to `data/wrds`.
4. **Provenance travels with the value.** Every response carries a `provenance` block (§3):
   data class, source, licence id, observed-at, published-at, delay class and a synthetic flag.
   The web app renders a banner from it ("Prior session close, published after today's open"),
   so delayed data is never shown as live.
5. **A licence register for the platform** (`platform/licences.toml`, same format as
   `data/licences.toml`). Each vendor dataset records:
   - its permitted uses: `display_public_historical`, `display_public_delayed`, `derived_display`
     and `store_days`;
   - its retention;
   - its attribution text.

   `publish` refuses artefacts from a dataset whose entry does not permit the use.
6. **The holdout stays sealed.** The platform never reads the research registry or the holdout
   lock. If and when you open the holdout, its aggregate results arrive only in a new release
   bundle.

## 1.6 Compute model: nightly batch plus a small on-demand calculator

The research works on daily near-close snapshots with 1- and 5-day horizons, and OPRA treats a
trading day's data as "historical" from the next session's open (§2). Both point to the same
design: **compute once per session, after the close; publish after the next open; serve static
artefacts.**

**Session timeline (ET; XNYS calendar, early closes included):**

| Time | Step |
|---|---|
| Close + about 20 min | `ingest` takes the chosen snapshot (15:45 ET or the close, whichever the licensed product offers), with a retrieval timestamp. |
| Then | `batch` runs: quality, then our IVs (BSM for European; `american_iv` for American), then surfaces (SVI/SSVI with arbitrage checks), then fair values (`Pricer` engines; Heston/Bates calibrated to the day's European surface), then Greeks, then forecasts (H1, H5) per released method, then scoring of the forecasts whose target is this session. |
| Next session's open (09:30 ET; computed from the calendar) | `publish` makes the session's artefacts visible (`published_at` ≥ embargo), and the `latest` pointer moves. |

**Cost of the batch, from this repository's own measurements.** The calendar hotfix measured
88.9 ms of CPU per American quote with two workers on a synthetic panel of the research size.
- A daily SPY chain of about 3,000 quotes is roughly 4–5 CPU-minutes of American IV, plus
  surfaces, engines and forecasts.
- The whole batch fits comfortably in a 2-vCPU job under about 15 minutes.
- To be re-measured in implementation: real chains differ.

**On-demand calculator** (`POST /v1/calc/*`). Measured on this workspace (2 cores) through each
engine's `price` with default settings, median of 30 runs, for one 3-month at-the-money option:

| Engine | Exercise | Median per price |
|---|---|---|
| `BSMEngine` | European | 0.28 ms |
| `BAWEngine` | American | 1.7 ms |
| `CRREngine` | American | 23 ms |
| `LREngine` | American | 23 ms |
| `FDEngine` | American | 121 ms |

So a calculator request is milliseconds for European options and BAW, and tens to hundreds of
milliseconds for the lattice and PDE engines. Input sizes are capped (grid sizes, batch length,
contracts per request), so a request cannot become a job.

## 1.7 The model plug-in interface (no winner assumed)

The platform does not know which forecasting methods will pass Phase 10, and must not need to.
Every model is a **plug-in described by a release manifest**. The platform's behaviour depends
only on the manifest's validation status, which comes from the research release bundle.

```python
# platform/models/contracts.py  (interface sketch, not implemented)
class FairValueModel(Protocol):
    id: str  # "bsm", "crr", "lr", "fd", "baw", "heston_cos", "bates_cos", ...
    measure: Literal["Q"]
    styles: frozenset[ExerciseStyle]

    def calibrate(self, session: SessionInputs) -> Calibration | None: ...  # None: no calibration
    def price(
        self, contract: VanillaContract, state: MarketState, cal: Calibration | None
    ) -> ContractPrice: ...  # wraps an amopt Pricer


class ForecastModel(Protocol):
    id: str  # "persistence_dist", "frozen_iv", "garch", ... (from the release)
    measure: Literal["P"]
    horizons: frozenset[int]  # {1, 5}

    def fit(self, history: PlatformHistory, H: int) -> FittedForecast: ...  # cutoff-enforced


class FittedForecast(Protocol):
    def predict(self, targets: Sequence[ContractRef]) -> PredictiveDistribution: ...


@dataclass(frozen=True)
class PredictiveDistribution:
    quantiles: Mapping[float, NDArray]  # 0.05 ... 0.95 of the option PRICE at t+H
    mean: NDArray
    status: NDArray  # GENUINE / FALLBACK / MISSING_INPUT per target
    draws_ref: str | None  # content hash of stored draws, if kept
```

**Adapters, not rewrites.**
- `FairValueModel` wraps an `amopt.pricing.Pricer`.
- `ForecastModel` wraps an `amopt.forecasting.methods.Method`, through a `PlatformMarket` that
  implements `engine.MarketData` over platform data.
- Fitting goes through `History`, so the same `LookaheadError` guard protects production:
  a forecast at origin t can read nothing after t. Its target's remaining maturity uses the
  knowledge of t, as in the calendar hotfix.
- `predict` returns quantiles of the option price at t + H, repriced by the same engine the
  research used. A direct-price method's draws are used as they are.

**The release manifest** (`models/<id>/<version>.json`, carried in the release bundle):

```json
{
  "id": "garch", "version": "amopt-0.11.0", "kind": "forecast", "measure": "P",
  "entry_point": "amopt.forecasting.methods:GarchMethod",
  "horizons": [1, 5], "styles": ["american", "european"],
  "validation": {
    "status": "promoted | benchmark | not_promoted | withdrawn",
    "registration": "REAL-10A-DEV-H1", "run": "<run id>", "track": "...",
    "evidence_sha256": "<hash of the shareable result file>",
    "period": "development 2015-2023 | holdout 2024-01..2025-08",
    "kind_of_evidence": "retrospective"
  },
  "display": "primary | comparison | hidden"
}
```

**Display rules (from the manifest only):**
- **`benchmark`** (persistence, frozen IV, and the registered B1/B2): always shown, as the
  yardstick.
- **`promoted`** (passed the registered rule): shown as "validated", beside the benchmarks.
- **`not_promoted`**: hidden by default. You may opt it in as `comparison`, and it is then
  labelled "not validated".
- **`withdrawn`**: never shown.
- **If nothing is promoted**, the benchmarks are the platform's forecasts. That is a valid
  outcome, already allowed by the roadmap ("a negative finding is a valid outcome").

Fair-value models are not "validated" in the forecasting sense. They are labelled by their
engine and assumptions ("Black-Scholes, our IV"; "Heston, calibrated to today's SPX surface")
and shown as theoretical values, never as predictions.

## 1.8 Caching and latency

| Layer | What is cached | Key | Invalidation | Target |
|---|---|---|---|---|
| CDN | Published artefacts and read-API GETs | URL with `as_of` session; `latest` resolves to a session id | Immutable per session; `latest` has a short max-age and an ETag | p95 < 100 ms worldwide |
| API process | Decoded artefacts (LRU, bounded) | session, symbol, expiry | Size bound; artefacts are immutable | p95 < 150 ms uncached at origin |
| Calculator | Results of identical inputs (LRU) | sha256 of the canonical JSON input and engine version | Bound by size | European and BAW p95 < 50 ms; CRR/LR p95 < 100 ms; FD p95 < 400 ms at default grids (§1.6 measurements, plus overhead) |
| Browser | TanStack Query | endpoint and parameters | `staleTime` until the next publish (from `provenance.next_publish_at`) | instant revisits |

There is no Redis or Postgres at launch: artefacts are immutable files, so the CDN plus an
in-process LRU is enough. Add a database only when a query needs it, for example
cross-session time series that become too large to precompute.

## 1.9 Scalability, reliability, security

- **Scaling.**
  - Reads are CDN-served static artefacts, and the API is stateless, so N instances work
    behind a load balancer. This is unlike the Lab's single stateful process.
  - The batch is one job a day. Adding underlyings scales it linearly, and it parallelises by
    underlying and expiry. It reuses the bounded-memory, fail-fast observation workers from
    Phase 10A.
- **Reliability.**
  - If the batch fails, the previous session stays published and the banner says how old it
    is. Publication is atomic (write, then move the pointer).
  - Health checks: `/healthz` and `/readyz`.
  - The batch reports to a status endpoint: last success, row counts, quality rejections, and
    how many fair values and forecasts were produced.
- **Security and abuse.**
  - Read-only public API, with no accounts and no cookies beyond what the host needs.
  - Rate limits per IP on the calculator. Request bodies are capped. CORS is limited to the web
    origin.
  - Secrets (vendor keys) live only in the batch job's environment.
  - Dependency pinning (`uv.lock`, `package-lock.json`) and CI scanning.
- **Privacy.** Calculator inputs are not stored. Analytics, if any, are aggregate and
  cookie-free.
- **Disclaimers.** "Educational research tool; not investment advice." Forecasts are
  probabilistic and carry their track record. Each value says what it is.

## 1.10 Phase numbering (your decision)

The roadmap's Phase 11 is the Lab export, and its Phase 12 is the report and dashboard. This
request names the platform "Phase 11". Two consistent options:

1. **Keep the roadmap.**
   - Phase 11 is the Lab export contract (§6).
   - Phase 12 is the platform, designed here and implemented after approval.
   - This document becomes "Phase 12 design, prepared during Phase 10A".
2. **Renumber.**
   - Phase 11 becomes "Platform and Lab export", with 11A the Lab export and 11B the platform.
   - Phase 12 stays the written report.

The roadmap file itself is unchanged until you choose.
