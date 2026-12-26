# 7. Implementation roadmap (after your approval)

Each stage ends at a gate. The stop/go decision rests with you, as everywhere in this project.
Nothing in a stage starts before you approve it. Two stages wait on research you control: the
Phase 10 report, and the separately approved holdout.

## 7.0 Decisions before any implementation (gate P0)

| # | Decision | Options | Proposal's default |
|---|---|---|---|
| D1 | Phase numbering | Keep the roadmap (Phase 11 is the Lab export, Phase 12 the platform), or renumber (11A/11B) | Keep the roadmap |
| D2 | Where the platform code lives | Separate repository pinned to an `amopt` tag, or a monorepo | Separate repository |
| D3 | Code licence | ADR-0006 left it open ("all rights reserved"). A public platform needs a choice: for example MIT or Apache-2.0 for code, with data excluded | Your choice |
| D4 | Launch data tier | T0 (inputs, synthetic demo, research aggregates), then T1 (T+1 historical) | T0 now, T1 after written terms |
| D5 | Vendors to approach | Databento, ThetaData (startup), Intrinio, Massive | That order |
| D6 | Letters to send | OPRA (historical-only treatment and registration); WRDS/UMass (aggregates on a public website) | Both |
| D7 | Hosting | Vercel + Render + R2, or alternatives | As proposed |
| D8 | Underlyings at launch | SPY (American) + SPX (European); later XSP, QQQ, IWM | SPY + SPX |

## 7.1 Stages

| Stage | Content | Needs | Acceptance |
|---|---|---|---|
| **P1: skeleton and contracts** | Platform package or repo; `openapi.yaml` frozen at v1 with generated types (pydantic and TypeScript); `provenance` on every response; `platform/licences.toml`; layering test forbidding WRDS and research-registry imports; CI (lint, types, tests, OpenAPI diff) | D1–D3 | Contract tests pass for every endpoint on synthetic artefacts; the layering test fails on an injected WRDS import |
| **P2: model plug-ins** | `FairValueModel` adapters over the `amopt` `Pricer`s; `ForecastModel` adapters over `Method` with a `PlatformMarket` (`MarketData`) and `History` cutoff; release-manifest loader and verifier (`assert_shareable` re-run; sha256) | P1 | A forecast that reads after its origin raises `LookaheadError`; the platform's values equal `amopt`'s on the same synthetic inputs (bitwise or within registered tolerance); a tampered bundle is refused |
| **P3: calculator and synthetic demo (public beta, T0)** | `/calc/*`; batch on synthetic chains labelled `synthetic`; web app with all six screens on synthetic data; rate limits, caps, disclaimers | P2, D7 | p95 latency within §1.8 targets under a load test; every synthetic value shows the synthetic banner; accessibility checks |
| **P4: research results** | Release-bundle publication of the approved Phase 10 aggregates; `/performance/research` and `/models` | Phase 10 report approved; D6 (WRDS/UMass) answered | Only `assert_shareable` files are present; the hashes match the registry's shareable outputs; no row-level data |
| **P5: licensed market data (T1)** | Vendor adapter; gate G1 (fields checked on the first response); quality screening; T+1 embargo from the XNYS calendar; chains, contracts, surfaces, fair values from real data | D4–D6 answered in writing; licence signed and recorded | No artefact is visible before the next session's open (test across holidays and early closes); provenance and attribution on every value; retention enforced |
| **P6: forecasts and live track record** | Daily forecasts from the released methods (benchmarks always); scoring once targets are published; `/performance/live` | P5; release manifests from P4 | Forecasts are reproducible from stored inputs and seeds; live metrics are never pooled with research metrics; nothing shown "validated" without a `promoted` manifest |
| **P7: Lab export (roadmap Phase 11)** | `amopt.integration` signal writer; `/exports/signals`; the Lab loader, after your approval for the Lab repository | P5; Lab approval | Lab replay is bit-identical; a signal published at t is invisible before t |
| **P8: hardening and launch** | Monitoring and alerts (batch success, data age, error rates); security review; backup of published artefacts; incident runbook; documentation | P3–P6 | Launch checklist signed off by you |

## 7.2 Dependencies

```mermaid
flowchart LR
  P0[P0 decisions] --> P1 --> P2 --> P3
  P2 --> P4
  R10[Phase 10 report approved] --> P4
  P0 --> P5
  P2 --> P5
  LIC[Licence signed, G1] --> P5
  P5 --> P6
  P4 --> P6
  P5 --> P7
  P3 --> P8
  P6 --> P8
```

P1–P3 can proceed while the Phase 10 experiments run. They need no real data and no results.
P4 and P6 wait for the research. P5 waits for a licence.

## 7.3 Risks

| Risk | Effect | Mitigation |
|---|---|---|
| No affordable T+1 display licence | No real market data on the platform | Launch and stay at T0, which is still useful; academic or sponsor route; revisit vendors |
| OPRA or vendor interpretation differs from §2.1 | Fees or a takedown | Written confirmation before P5; the embargo is configurable |
| Phase 10 promotes no method | Forecasts are benchmarks only | Designed for: the benchmarks are the forecasts, reported honestly |
| WRDS terms do not cover public aggregates | No research tab | Show only the live track record; the methods still come from registered code |
| Users read fair values as forecasts | Misleading | Separate resources, screens, banners and wording; tests on labels |
| American pricing cost under load | Latency | Caps, cache, BAW and LR as fast defaults, more instances |
| Scope creep (real-time, accounts, trading) | Cost and licence exposure | The non-goals in §1.2; each needs a new approval |
