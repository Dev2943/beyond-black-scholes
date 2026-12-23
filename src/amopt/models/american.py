"""Contract-level engine for every Phase 6 model, exercise style and dividend schedule.

The Fourier engines (:mod:`amopt.models.engines`) price European contracts with continuous
carry only, and refuse the rest (UNSUPPORTED). :class:`ModelEngine` routes each contract to an
engine that MODELS it, so an announced cash dividend is never dropped (Phase 6 audit decision;
ADR-0014 model A, spot drop):

| model | European, no cash dividends | European with cash dividends | American (either) |
|---|---|---|---|
| Merton | Merton series | 1D PIDE FD (jump condition) | 1D PIDE FD with LCP |
| local volatility | 1D FD | 1D FD (jump condition) | 1D FD with LCP |
| Heston, Bates | COS | Monte Carlo, QE, spot drop on paths | LSM on QE paths (lower bound) |

Monte Carlo and LSM prices carry their standard error in the diagnostics, and LSM is labelled
an ESTIMATED LOWER BOUND (``estimate_kind``). Black-Scholes contracts with cash dividends
belong to the Phase 1D engine :class:`amopt.pricing.fd.FDEngine`, which is unchanged.

``MarketState.volatility`` is ignored (the model carries its own dynamics); the spot, rate
and dividend yield are used, and a local-volatility model's own S0, r, q must match them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from amopt.models.dynamics import Bates, Heston, Merton
from amopt.models.engines import FourierEngine, MertonSeriesEngine
from amopt.models.fd1d import FD1DConfig, price_fd1d
from amopt.models.localvol import SSVILocalVol
from amopt.models.mc import european_mc, simulate_heston
from amopt.pricing.contracts import (
    ContractPrice,
    ExerciseStyle,
    MarketState,
    PricingStatus,
    VanillaContract,
)
from amopt.pricing.lsm import basis_poly2d, lsm_price

__all__ = ["MCSettings", "ModelEngine"]


@dataclass(frozen=True)
class MCSettings:
    """Path budget of the Monte Carlo and LSM routes (fixed in advance, Phase 6 MC standard)."""

    n_paths: int = 200_000
    n_train: int = 100_000
    dates_per_year: int = 50
    steps_per_interval: int = 4
    seed: int = 20261222


class ModelEngine:
    """Prices any vanilla under a Phase 6 model (see the routing table in the module notes)."""

    def __init__(self, model: Merton | Heston | Bates | SSVILocalVol, *,
                 fd: FD1DConfig | None = None, mc: MCSettings | None = None) -> None:  # fmt: skip
        if model.measure != "Q":
            raise ValueError("pricing needs a risk-neutral (Q) model")
        self.model, self.fd, self.mc = model, fd or FD1DConfig(), mc or MCSettings()
        self.name = f"{type(model).__name__.lower()}-routed"

    def _out(self, v: float, ok: bool, c: VanillaContract, s: MarketState,
             diag: dict[str, object]) -> ContractPrice:  # fmt: skip
        diag["volatility_input"] = "ignored (model parameters)"
        diag["cash_dividends"] = "modelled (spot drop, ADR-0014)" if s.cash_dividends else "none"
        st = PricingStatus.OK if ok else PricingStatus.NUMERICAL_FAILURE
        return ContractPrice(v if ok else math.nan, st, self.name, c, s, diagnostics=diag)

    def price(self, contract: VanillaContract, state: MarketState) -> ContractPrice:
        if contract.maturity <= 0 or state.spot <= 0:
            return ContractPrice(math.nan, PricingStatus.UNSUPPORTED, self.name, contract, state,
                                 diagnostics={"reason": "needs T > 0 and S > 0"})  # fmt: skip
        m = self.model
        am = contract.exercise is ExerciseStyle.AMERICAN
        divs = tuple((d.time, d.amount) for d in state.cash_dividends)
        S, K, T, r, q = state.spot, contract.strike, contract.maturity, state.rate, \
            state.dividend_yield  # fmt: skip
        if not am and not divs:
            if isinstance(m, Merton):
                p = MertonSeriesEngine(m).price(contract, state)
            elif isinstance(m, Heston | Bates):
                p = FourierEngine(m, "cos").price(contract, state)
            else:
                p = None
            if p is not None:
                return ContractPrice(p.value, p.status, self.name, contract, state,
                                     diagnostics={**p.diagnostics, "route": p.engine})  # fmt: skip
        if isinstance(m, Merton | SSVILocalVol):
            if isinstance(m, SSVILocalVol):
                if not (m.S0 == S and m.r == r and m.q == q):
                    return ContractPrice(math.nan, PricingStatus.UNSUPPORTED, self.name, contract,
                                         state, diagnostics={"reason": "local-volatility model "
                                         "built for another spot, rate or yield"})  # fmt: skip
                f = price_fd1d(S, K, T, r, q, call=contract.is_call, american=am, sigma=m.sigma,
                               sigma_ref=0.5, dividends=divs, cfg=self.fd)  # fmt: skip
            else:
                f = price_fd1d(S, K, T, r, q, call=contract.is_call, american=am, sigma=m.sigma,
                               lam=m.lam, mu_j=m.mu_j, delta=m.delta, dividends=divs,
                               cfg=self.fd)  # fmt: skip
            return self._out(f.value, f.ok, contract, state,
                             {"route": "fd1d", "reason": f.reason, **f.diagnostics})  # fmt: skip
        # Heston / Bates: Monte Carlo (European with dividends) or LSM (American)
        st = self.mc
        n_dates = max(2, math.ceil(st.dates_per_year * T)) if am else 1
        grid = np.linspace(0.0, T, n_dates + 1)
        ex = np.array([t for t, _ in divs if 0 < t < T])
        if ex.size:  # ex-dates are recording times exactly; drop grid points within 1e-8 yr
            keep = np.min(np.abs(grid[:, None] - ex[None, :]), axis=1) > 1e-8
            keep[0] = keep[-1] = True
            grid = grid[keep]
        times = np.unique(np.concatenate([grid, ex]))
        sim = {"steps_per_interval": st.steps_per_interval, "dividends": divs}
        if not am:
            P = simulate_heston(m, S, r, q, times, st.n_paths, st.seed, **sim)  # type: ignore[arg-type]
            res = european_mc(P, K, r, call=contract.is_call)
            return self._out(res.value, math.isfinite(res.value), contract, state,
                             {"route": "mc-qe", "se": res.se, "n_paths": res.n_paths,
                              "seed": res.seed,
                              "estimate_kind": "unbiased_up_to_discretisation"})  # fmt: skip
        tr = simulate_heston(m, S, r, q, times, st.n_train, st.seed, **sim)  # type: ignore[arg-type]
        pr = simulate_heston(m, S, r, q, times, st.n_paths, st.seed + 1, **sim)  # type: ignore[arg-type]
        ls = lsm_price(tr.S, pr.S, times, K, r, call=contract.is_call, train_v=tr.v,
                       price_v=pr.v, basis=basis_poly2d, price_antithetic=True)  # fmt: skip
        return self._out(ls.value, math.isfinite(ls.value), contract, state,
                         {"route": "lsm-qe", "se": ls.se, "estimate_kind": ls.bound_kind,
                          "lower_confidence_95": ls.lower_confidence_95,
                          "exercise_dates": len(times) - 1,
                          "exercise_at_zero": ls.exercise_at_zero,
                          "n_train": ls.n_train, "n_price": ls.n_price})  # fmt: skip
