"""Contract-level European engines for the Phase 6 models (the ``Pricer`` protocol).

The model carries its own volatility dynamics, so ``MarketState.volatility`` is IGNORED by
these engines (recorded in the diagnostics); spot, rate and dividend yield are used. Discrete
cash dividends are not supported by the Fourier engines (UNSUPPORTED, never ignored), and
American contracts are refused here: American prices come from :mod:`amopt.models.fd1d`
(Merton, local volatility) and least-squares Monte Carlo;
:class:`amopt.models.american.ModelEngine` routes every contract (American, cash dividends) to
an engine that models it.
"""

from __future__ import annotations

import math
from typing import Protocol

import numpy as np
from numpy.typing import ArrayLike, NDArray

from amopt.models.dynamics import Merton, merton_series_price
from amopt.pricing.contracts import (
    ContractPrice,
    ExerciseStyle,
    MarketState,
    PricingStatus,
    VanillaContract,
)
from amopt.pricing.fourier import cos_price, gil_pelaez_price

__all__ = ["CFModel", "FourierEngine", "MertonSeriesEngine"]


class CFModel(Protocol):
    @property
    def measure(self) -> str: ...

    def cf(self, u: ArrayLike, T: float, r: float, q: float) -> NDArray[np.complex128]: ...


def _refuse(name: str, c: VanillaContract, s: MarketState, why: str) -> ContractPrice | None:
    if c.exercise is not ExerciseStyle.EUROPEAN:
        why = "European exercise only (American: fd1d / LSM)"
    elif s.cash_dividends:
        why = "discrete cash dividends are not modelled by this engine"
    elif c.maturity <= 0 or s.spot <= 0:
        why = "needs T > 0 and S > 0"
    else:
        return None
    return ContractPrice(math.nan, PricingStatus.UNSUPPORTED, name, c, s,
                         diagnostics={"reason": why})  # fmt: skip


class FourierEngine:
    """European prices of a characteristic-function model by COS or Gil-Pelaez."""

    def __init__(self, model: CFModel, method: str = "cos", tol: float = 1e-8) -> None:
        if model.measure != "Q":
            raise ValueError("pricing needs a risk-neutral (Q) model")
        if method not in ("cos", "gil_pelaez"):
            raise ValueError("method must be 'cos' or 'gil_pelaez'")
        self.model, self.method, self.tol = model, method, tol
        self.name = f"{type(model).__name__.lower()}-{method}"

    def price(self, contract: VanillaContract, state: MarketState) -> ContractPrice:
        bad = _refuse(self.name, contract, state, "")
        if bad is not None:
            return bad
        r, q, T = state.rate, state.dividend_yield, contract.maturity

        def cf(u: NDArray[np.complex128], t: float) -> NDArray[np.complex128]:
            return self.model.cf(u, t, r, q)

        if self.method == "cos":
            res = cos_price(cf, state.spot, contract.strike, T, r, q, is_call=contract.is_call,
                            tol=self.tol)  # fmt: skip
        else:
            res = gil_pelaez_price(cf, state.spot, contract.strike, T, r, q,
                                   is_call=contract.is_call)  # fmt: skip
        status = PricingStatus.OK if res.ok else PricingStatus.NUMERICAL_FAILURE
        return ContractPrice(
            res.value if res.ok else math.nan,
            status,
            self.name,
            contract,
            state,
            diagnostics={
                "error_estimate": res.error_estimate,
                "detail": res.detail,
                "volatility_input": "ignored (model parameters)",
            },
        )


class MertonSeriesEngine:
    """Merton (1976) European prices by the Poisson-mixture series."""

    name = "merton-series"

    def __init__(self, model: Merton) -> None:
        self.model = model

    def price(self, contract: VanillaContract, state: MarketState) -> ContractPrice:
        bad = _refuse(self.name, contract, state, "")
        if bad is not None:
            return bad
        v, n = merton_series_price(
            self.model, state.spot, contract.strike, contract.maturity, state.rate,
            state.dividend_yield, call=contract.is_call,
        )  # fmt: skip
        return ContractPrice(v, PricingStatus.OK, self.name, contract, state,
                             diagnostics={"terms": n, "volatility_input": "ignored"})  # fmt: skip
