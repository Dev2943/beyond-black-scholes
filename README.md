# amopt: Beyond Black-Scholes

American options pricing, volatility modelling and predictive research engine.

**Status: Phase 1A/1B complete, awaiting review.** European Black-Scholes-Merton pricing with a continuous dividend yield, five analytic Greeks, and a robust implied-volatility engine. No American pricing yet. Start with [`docs/phase1ab/verification-report.md`](docs/phase1ab/verification-report.md).

```python
from amopt.pricing.bsm import bsm_price, bsm_greeks
from amopt.pricing.iv import implied_vol

res = bsm_price(100, [90, 100, 110], 0.5, 0.03, 0.01, 0.25, is_call=True)  # broadcasts
g = bsm_greeks(100, 100, 1.0, 0.05, 0.02, 0.2, is_call=False)  # theta = dV/dt per year
iv = implied_vol(3.0e-9, 100, 260, 0.1, 0.0, 0.0, is_call=True)  # -> SUCCESS, sigma = 0.49990
print(iv.status, iv.iv, iv.sigma_rel_uncertainty)
```

```bash
uv sync --locked --all-groups   # Python 3.12, exact versions from uv.lock
make check                      # ruff, mypy --strict, all test categories
```

| Path | What |
|---|---|
| `src/amopt/` | six subsystems (`data`, `pricing`, `volsurface`/`calibration`, `forecasting`, `validation`, `integration`) plus `core`; import boundaries are enforced by tests |
| `benchmarks/register.toml` | reference values with status (provisional / independently reproduced / rejected) under lock-file change control |
| `data/licences.toml` | dataset licence register; licensed data is never committed |
| `src/amopt/pricing/` | `bsm.py` (prices, Greeks, regimes, statuses), `iv.py` (IV engine), `_kernel.py` (cancellation-free OTM kernel) |
| `scripts/phase1ab/` | reproducible studies: accuracy, QuantLib, finite differences, IV regression, solver study, Merton, performance |
| `docs/phase1ab/` | Phase 1A/1B reports, derivations and the research reconciliation |
| `docs/phase0/` | source audits, math register, environment report, registers |
| `docs/adr/` | architecture decisions |
| `docs/roadmap.md` | phase plan with acceptance criteria and stop/go points |

No real-money trading. Licensed data (WRDS/OptionMetrics or paid vendors) is only used once access and its terms are confirmed.
