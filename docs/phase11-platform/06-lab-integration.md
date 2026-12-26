# 6. Integration with the Predictive Trading Lab

**Constraint from the Phase 0 audit** (`docs/phase0/02-ptl-audit.md`, Lab `70db766`):
- The Lab's C++ engine has no option instrument, multiplier, expiry, exercise or settlement.
- So **no option P&L may be simulated inside the Lab.** It would be wrong, not approximate.
- amopt owns everything option-specific.
- The Lab consumes **underlying-level scalar signals** through its existing
  `StoredPredictionSource` contract: `(symbol, produced_at UTC ns, value)`, read
  latest-at-or-before, which is bit-identical on replay.

Nothing below changes the Lab. Every Lab-side step needs your separate approval, and the Lab
repository was only read.

## 6.1 Integration options, smallest first

| # | What | Lab change | amopt / platform change | Value |
|---|---|---|---|---|
| 1 | **Versioned signal file** (the roadmap's Phase 11) | A loader of about 50 lines in a new Lab app that calls `StoredPredictionSource::add`; the frozen engine is untouched | `amopt.integration` writes the file; the platform publishes it at `/v1/exports/signals/{symbol}` | Lab strategies can condition on volatility-regime or forecast-edge signals, replayed deterministically |
| 2 | **Cross-links in the UIs** | A link in the Lab's web app | A link in the platform | Discoverability; no data coupling |
| 3 | **Shared frontend conventions** | None | The platform uses the same stack (Next.js, TanStack Query, Tailwind) and patterns: a provenance banner, labelled delays ("delayed data is never shown as live") | One way of working; nothing imported |
| 4 | **Options paper trading in the Lab** | Large: instrument master, multiplier-aware accounting, expiry and exercise events, chain replay, Greek risk | Chain replay files | A separate project, only if the research shows value (Phase 0 audit, point 4) |

## 6.2 The signal file (option 1)

```text
amopt.signals.v1   (JSON Lines; one header line, then one row per value)
{"schema_version": "amopt.signals.v1", "signal": "spy_vol_regime", "producer": {
   "amopt_commit": "<git sha>", "platform_commit": "<git sha>", "manifest_sha256": "<hash>"},
 "source_data_class": "market_historical", "definition": "<docs link>", "units": "z-score"}
{"symbol": "SPY", "produced_at_ns": 1800023400000000000, "value": -0.42}
...
```

- **`produced_at_ns`** is when the value became available on the platform, which is the
  publication time (after the embargo), not the snapshot time. The Lab's latest-at-or-before
  read can then never see a value early.
- **Candidate signals**, each defined and registered before use:
  - ATM IV level and change;
  - a term-structure slope;
  - the 1-day predictive spread of a released forecast method against realized volatility.

  They are derived from platform data only, never from WRDS.
- **Acceptance** (as in the roadmap's Phase 11 row): Lab-side replay is bit-identical, and a
  test shows that a signal published at t is invisible before t.

## 6.3 What stays separate

- **Deployments:** the Lab's backend is a single stateful process by design. The platform's API
  is stateless, so they are not combined.
- **Credentials and data:** the Lab's Alpaca feed and the platform's options vendor are
  separate licences.
- **Accounting:** all option accounting stays in amopt.
