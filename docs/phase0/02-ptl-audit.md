# Task 0.2: Audit of the Predictive Trading Lab

**Source inspected:** `github.com/Dev2943/predictive-trading-lab`, `main` at `70db766`, cloned read-only (shallow). `git status` after the audit: **0 changed files**. Built out-of-source in `/tmp/ptl-build`; nothing was written to the repository.

## Commands and actual results

```text
$ cmake -S predictive-trading-lab -B /tmp/ptl-build -G Ninja -DPTL_BUILD_APPS=OFF -DPTL_BUILD_EXAMPLES=OFF
CMake Error at cmake/Dependencies.cmake:259: Eigen was not found, so ptl::models (Phase 6) cannot be built.
$ apt-get install -y libeigen3-dev          # 3.4.0-4build0.1 (system package, not the repo)
$ cmake ... (same)                           # configure exit=0, "std : C++23"
$ ninja -j2                                  # 277/277, exit 0, real 5m17s (2 cores, GCC 13.3.0, CMake 3.28.3)
$ ctest --output-on-failure -j2
100% tests passed, 0 tests failed out of 766   (Total Test time 2.32 s)
$ grep -o "\-std=[a-z+0-9]*" compile_commands.json | sort | uniq -c
    240 -std=c++23
$ wc -l (tracked *.cpp/*.hpp excluding frontend)  ->  57168 total
```

Apps, examples, the pybind11 bindings, the FastAPI backend and the Next.js frontend were **not** built or run (unverified).

## Instrument and accounting model (what the engine actually is)

* `InstrumentId` is a dense `uint32` interned from a **ticker string** (`include/ptl/core/instrument_table.hpp`). There is no instrument *definition* type in the engine core; `databento::InstrumentDefinition` carries only `raw_symbol, exchange, asset_class, min_price_increment, lot_size`.
* `portfolio::Position` (`include/ptl/portfolio/position.hpp`) holds `quantity × average_cost`; `market_value = quantity × mark`; `unrealized_pnl = (mark − avg) × quantity`. **No contract multiplier, expiry or payoff anywhere in accounting.**
* Corporate actions: cash dividends and splits (`market/corporate_action.hpp`) keyed by **one timestamp (ex-date / effective)**. No declaration/publication timestamp.
* Market data: bars, quotes and trades for US equities/ETFs (Alpaca, Databento `cbbo-*`), with a US-equity calendar.
* Signals: scalar `prediction` per instrument with a `prediction_time` that must not exceed `as_of` (`signal/generator.hpp`).

## Capability matrix

Search basis: case-insensitive grep over `include/ src/ apps/ tests/ frontend/backend` for each term, then reading every hit in context. `strike`, `maturity`, `settlement`, `deliverable`, `american`, `european`, `greek`, `vega`, `black-scholes`, `OPRA`: **0 hits**. Hits for `exercise`, `assignment`, `multiplier`, `expiry`, `underlying`, `gamma`, `OCC` were all unrelated (e.g. "exercise the code path", `buying_power_multiplier`, `NamedType::underlying_type`).

| Capability | Status | Evidence |
|---|---|---|
| Options instrument identifiers (OCC/OSI symbology) | **Missing** | Instruments are free ticker strings; no parser or fields. |
| Strike, expiration | **Missing** | No fields in any instrument, order, position or event type. |
| Exercise styles | **Missing** | |
| Contract multipliers | **Missing** | `Position::market_value = q × mark`. |
| Adjusted deliverables | **Missing** | |
| Multi-leg positions/orders | **Missing** | Orders are single-instrument (`oms`). |
| Exercise and assignment | **Missing** | |
| Cash vs physical settlement | **Missing** | |
| Options-specific accounting (premium, expiry P&L, early exercise) | **Missing** | |
| Option-chain replay | **Missing** | Replay covers bars/quotes/trades of equities and ETFs. |
| Greeks and nonlinear portfolio risk | **Missing** | `RiskManager::check(order, portfolio)` with linear exposure limits; no Greeks. |
| Versioned data interfaces | **Partial** | `ExperimentConfig{dataset_id, seed, config_hash}`, entitlement gate for Databento schemas; no schema-versioned external signal format. |
| Versioned signal interface | **Partial** | `IPredictionSource` is a stable C++ interface but has no on-disk format or version field. |
| Deterministic replay of externally generated signals | **Confirmed (in-process)** | `StoredPredictionSource` (`pipeline/trading_pipeline.hpp:71`) returns the latest prediction at or before `as_of`, never a future one. Tests: `tests/leakage/test_pipeline_e2e.cpp` "a stored prediction source never returns a future prediction", "two identical runs are bit-identical throughout". **No file loader exists**: predictions must be added through C++ (`add(InstrumentId, Timestamp, double)`). |
| Deterministic replay in general | **Confirmed** | ADR-0004 (schedules as pure functions of simulated time), passing determinism tests. |
| Unverified | | pybind11 bindings, FastAPI routes (`frontend/backend/app/routers/*`), Next.js UI, the deployed site. |

Also observed: the README says "C++23"; `CMakeLists.txt` actually sets C++23 only when the compiler supports it and falls back to C++20. On this machine it built as C++23. A fresh machine needs Eigen installed first; the README's setup steps should say so.

## Recommended integration boundary (smallest viable)

The engine cannot represent an option position correctly (no multiplier, expiry, exercise or settlement), so **no option P&L should be simulated inside the Lab**. Doing so would produce wrong numbers, not approximate ones.

1. **amopt owns everything option-specific**: pricing, hedging simulation, option transaction costs and option P&L, in `amopt.validation`.
2. **The Lab consumes only underlying-level scalar signals** that amopt derives from its research (e.g. a volatility-regime or forecast-edge score for SPY), through the existing `StoredPredictionSource` contract: `(instrument symbol, produced_at UTC ns, value)`, latest-at-or-before semantics.
3. The boundary artefact is a **versioned file** written by `amopt.integration`: `schema_version`, `producer` (amopt git commit + manifest hash), and rows `symbol, produced_at, value`. Loading it into the Lab needs a ~50-line loader app *in the Lab repo* that calls `StoredPredictionSource::add`. That is new code, so it needs your approval in a later phase. It does not touch the frozen engine.
4. Options trading inside the Lab (instrument master, multiplier-aware accounting, expiry/exercise events, chain replay, Greek risk) is a **separate project**, scoped only if the research shows value.

Audit status: **complete for the C++ engine source and tests**; frontend and API **unverified** (out of scope for the integration decision).
