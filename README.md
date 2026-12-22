# amopt: Beyond Black-Scholes

American options pricing, volatility modelling and predictive research engine.

**Status: Phase 1D complete, awaiting review.** What works today:
- European Black-Scholes-Merton prices and five Greeks, with a continuous dividend yield and
  explicit status codes;
- robust implied volatility;
- Cox-Ross-Rubinstein and **Leisen-Reimer** lattices for European and American options, with
  early-exercise premium, exercise-region shape (including double continuation regions) and
  Greeks;
- a **finite-difference PDE** (log spot, Crank-Nicolson with Rannacher start-up, American LCP by
  policy iteration with a checked M-matrix), with **discrete cash dividends**;
- a contract-level `Pricer` interface.

Not implemented yet: stochastic volatility, BAW, and anything using market data. Start with
[`docs/phase1d/verification-report.md`](docs/phase1d/verification-report.md).

```python
from amopt.pricing.bsm import bsm_price, bsm_greeks
from amopt.pricing.iv import implied_vol
from amopt.pricing.contracts import VanillaContract, MarketState
from amopt.pricing.lattice import CRREngine, CRRConfig
from amopt.pricing.fd import FDEngine, FDConfig

res = bsm_price(100, [90, 100, 110], 0.5, 0.03, 0.01, 0.25, is_call=True)  # broadcasts
iv = implied_vol(3.0e-9, 100, 260, 0.1, 0.0, 0.0, is_call=True)  # -> SUCCESS, sigma = 0.49990
put = CRREngine(CRRConfig(steps=10001)).price(
    VanillaContract.of("put", "american", 40.0, 1.0), MarketState(36.0, 0.06, 0.0, 0.2)
)
print(put.value, put.status, put.diagnostics["early_exercise_premium"])  # 4.48667..., OK, 0.642...
fd = FDEngine(FDConfig(space_steps=2000, time_steps=2000, greeks=True)).price(
    VanillaContract.of("put", "american", 40.0, 1.0), MarketState(36.0, 0.06, 0.0, 0.2)
)
print(fd.value, fd.greeks.theta)  # 4.48664..., -0.4736... (instantaneous theta per year)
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
| `src/amopt/pricing/` | `bsm.py` (prices, Greeks, regimes, statuses), `iv.py` (IV engine), `_kernel.py` (cancellation-free OTM kernel), `contracts.py` + `engines.py` (contract-level interface), `lattice/crr.py` + `lattice/lr.py` (CRR, Leisen-Reimer), `fd/bsm_pde.py` (finite-difference PDE, policy iteration, cash dividends), `deterministic.py` (zero-vol American stopping) |
| `scripts/phase1d/` | Phase 1D studies: PDE, LR, benchmark consensus, dividends, Peizer-Pratt, QuantLib terminal-date check |
| `scripts/phase1ab/` | reproducible studies: accuracy, QuantLib, finite differences, IV regression, solver study, Merton, performance |
| `docs/phase1d/` | Phase 1D reports: LR and PDE mathematics, literature verification, convergence, theta and QuantLib findings |
| `docs/phase1c/` | Phase 1C reports, CRR mathematics, kernel derivation, audit resolution |
| `docs/phase1ab/` | Phase 1A/1B reports, derivations and the research reconciliation |
| `docs/phase0/` | source audits, math register, environment report, registers |
| `docs/adr/` | architecture decisions |
| `docs/roadmap.md` | phase plan with acceptance criteria and stop/go points |

No real-money trading. Licensed data (WRDS/OptionMetrics or paid vendors) is only used once access and its terms are confirmed.
