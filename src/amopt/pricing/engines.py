"""Contract-level wrapper of the analytic BSM functions (European exercise only)."""

from __future__ import annotations

import math

from amopt.pricing.bsm import GreekStatus, PriceStatus, bsm_greeks, bsm_price
from amopt.pricing.contracts import (
    ContractPrice,
    ExerciseStyle,
    GreekSet,
    MarketState,
    PricingStatus,
    VanillaContract,
)

_STATUS = {
    PriceStatus.OK: PricingStatus.OK,
    PriceStatus.UNDERFLOW: PricingStatus.UNDERFLOW,
    PriceStatus.OUT_OF_DOMAIN: PricingStatus.OUT_OF_DOMAIN,
    PriceStatus.NUMERICAL_FAILURE: PricingStatus.NUMERICAL_FAILURE,
}


class BSMEngine:
    """Closed-form European pricer. American contracts are refused (UNSUPPORTED), not priced."""

    name = "bsm-analytic"

    def __init__(self, greeks: bool = False) -> None:
        self.greeks = greeks

    def price(self, contract: VanillaContract, state: MarketState) -> ContractPrice:
        args = (
            state.spot,
            contract.strike,
            contract.maturity,
            state.rate,
            state.dividend_yield,
            state.volatility,
        )
        if contract.exercise is not ExerciseStyle.EUROPEAN:
            return ContractPrice(
                math.nan,
                PricingStatus.UNSUPPORTED,
                self.name,
                contract,
                state,
                diagnostics={"reason": "BSM closed form prices European exercise only"},
            )
        if state.cash_dividends:
            return ContractPrice(
                math.nan,
                PricingStatus.UNSUPPORTED,
                self.name,
                contract,
                state,
                diagnostics={"reason": "cash dividends need the FD engine (ADR-0014)"},
            )
        res = bsm_price(*args, is_call=contract.is_call)
        status = _STATUS.get(PriceStatus(int(res.status)), PricingStatus.NUMERICAL_FAILURE)
        greeks = None
        diag: dict[str, object] = {"regime": int(res.regime), "input_issues": int(res.input_issues)}
        if self.greeks:
            g = bsm_greeks(*args, is_call=contract.is_call)
            greeks = GreekSet(
                float(g.delta),
                float(g.gamma),
                float(g.vega),
                float(g.theta),
                float(g.rho),
                method="analytic",
            )
            diag["greek_statuses"] = {
                k: GreekStatus(int(getattr(g, f"{k}_status"))).name
                for k in ("delta", "gamma", "vega", "theta", "rho")
            }
        return ContractPrice(float(res.price), status, self.name, contract, state, greeks, diag)
