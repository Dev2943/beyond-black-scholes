# amopt: Beyond Black-Scholes

American options pricing, volatility modelling and predictive research engine.

**Status: Phase 0 (audit, verification and infrastructure).** No pricing models are implemented yet. Start with [`docs/phase0/verification-report.md`](docs/phase0/verification-report.md).

```bash
uv sync --locked --all-groups   # Python 3.12, exact versions from uv.lock
make check                      # ruff, mypy --strict, all test categories
```

| Path | What |
|---|---|
| `src/amopt/` | six subsystems (`data`, `pricing`, `volsurface`/`calibration`, `forecasting`, `validation`, `integration`) plus `core`; import boundaries are enforced by tests |
| `benchmarks/register.toml` | reference values with status (provisional / independently reproduced / rejected) under lock-file change control |
| `data/licences.toml` | dataset licence register; licensed data is never committed |
| `docs/phase0/` | source audits, math register, environment report, registers |
| `docs/adr/` | architecture decisions |
| `docs/roadmap.md` | phase plan with acceptance criteria and stop/go points |

No real-money trading. Licensed data (WRDS/OptionMetrics or paid vendors) is only used once access and its terms are confirmed.
