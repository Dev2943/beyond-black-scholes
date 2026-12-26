# Platform design: free public options pricing and forecasting (proposal)

**Status:** a proposal for your approval. **Nothing is implemented.** It was prepared on branch
`phase-11-design` from `main` 8596ba7 while the registered Phase 10A experiments run on your Mac.
- No research code, registration or file on `main` changed.
- No WRDS data was accessed, no evaluation result was examined, and the holdout stays sealed.
- The Predictive Trading Lab and `bsm-pricer` were only read.

| Document | Contents |
|---|---|
| [1. Architecture](01-architecture.md) | Review of the existing architecture; goals and non-goals; components; separation of licensed research data from platform data; nightly batch with a T+1 embargo; the model plug-in interface (no winner assumed); caching and latency (with measured engine timings); scalability, reliability, security; phase numbering |
| [2. Data and licensing](02-data-and-licensing.md) | OPRA's current, delayed and historical classes; providers that license public display, with prices as found; data tiers T0–T2; the research/platform boundary; decisions needed |
| [3. API contracts](03-api-contracts.md) and [`openapi.yaml`](openapi.yaml) | Conventions (provenance, sessions, Q vs P, statuses, errors, caching, units); 16 endpoints; examples; request caps. OpenAPI 3.1, validated |
| [4. Wireframes](04-wireframes.md) | Six screens: chain, contract, forecasts, surface, performance, calculator |
| [5. Deployment and costs](05-deployment-and-costs.md) | Vercel + Render + Cloudflare R2; monthly estimates; data cost dominates |
| [6. Lab integration](06-lab-integration.md) | The versioned signal file and other options, smallest first; what stays separate |
| [7. Roadmap](07-roadmap.md) | Decisions D1–D8; stages P1–P8 with acceptance criteria; dependencies; risks |

## The proposal in brief

1. **Compute once a session, publish after the next open, serve static files.** The research
   uses daily near-close snapshots and 1- and 5-day horizons. OPRA treats a session's data as
   "historical" from the next session's open, and does not charge its redistribution fee for
   historical-only redistribution. A T+1 platform therefore loses nothing the research measures,
   and avoids OPRA's delayed-data fee ($650–1,500 a month).
2. **The vendor's licence is the real constraint.** Every source whose terms Phase 4 read is
   personal use. A public site needs a display licence, which costs from a negotiated amount
   (Databento, or ThetaData's startup discount) to $1,999 a month (Massive Options Business).
   So the proposal launches with no market data (T0): a calculator on every engine, a synthetic
   demo labelled as such, and the research aggregates once approved. It moves to T+1 market data
   after written terms.
3. **No winner is assumed.** Models are plug-ins described by release manifests carried in a
   research release bundle:
   - **Benchmarks:** always shown.
   - **Promoted methods:** shown as validated only if the registered rule promoted them.
   - **Everything else:** hidden, or labelled "not validated".
   - **If nothing is promoted:** the benchmarks are the forecasts.
4. **Research data and platform data never mix.**
   - Production models are fitted on platform data daily, never on WRDS rows.
   - The only crossing is a bundle of `assert_shareable` aggregates and manifests, verified by
     hash.
   - Every API value carries its provenance.
5. **Fair value is not a forecast.** They are separate API resources (measure Q against measure
   P), separate screens, and separately labelled, as the roadmap requires.
6. **Cheap to run, apart from data.**
   - Hosting is about $9–30 a month at launch and about $72–80 at moderate traffic.
   - The calculator's measured engine times are 0.3 ms (BSM), 1.7 ms (BAW), 23 ms (CRR, LR) and
     121 ms (FD) per price.

## What I need from you before implementation

Decisions **D1–D8** in [§7.0](07-roadmap.md#70-decisions-before-any-implementation-gate-p0), in
particular:
- the phase numbering (D1);
- separate repository or monorepo (D2);
- the code licence (D3);
- the launch tier (D4);
- whether to write to the vendors, OPRA and WRDS/UMass (D5, D6).

Implementation starts only after your approval.
