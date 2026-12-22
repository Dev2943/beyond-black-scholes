"""De-Americanization (Phase 5B; research hypothesis H-ARCH-1, a modelling assumption).

Hypothesis. An American quote can be turned into a *model-dependent European-equivalent*
price: invert the American price for the American implied volatility sigma_A with a named
engine, then reprice the European twin of the same contract with the same engine, the same
sigma_A and the same dividends:

    P_E^eq = P_E^engine(sigma_A),      EEP_model = P_A^engine(sigma_A) - P_E^eq.

This is exact only if the market prices each contract with a constant-volatility model of the
engine's kind. Under any other dynamics (time-varying or stochastic volatility, jumps) the
European price consistent with the American quote differs from P_E^eq, and the difference is
the de-Americanization error that the Phase 5 studies measure. It is never treated as an
identity, and a European-equivalent price is never presented as an observed European price.

Consistency. The European twin is priced by the same engine and grid as the American price, so
discretization error largely cancels in the premium. The result also carries the forward
F = (S e^{-qT} - PV(D)) e^{rT} under the spot-drop dividend model, the forward log-moneyness
k = ln(K/F), and the Black (forward) implied volatility of P_E^eq: that is the quantity SVI and
SSVI are fitted to. Because the engine's dividend model (spot drops at ex-dates) is not the
Black model, the Black IV of P_E^eq differs slightly from sigma_A; both are reported.

Bid and ask are carried through: the American sigma interval from the bid and ask maps to an
interval of European-equivalent prices and of Black IVs (monotone in sigma), which is what a
bid-ask-aware calibration objective needs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from amopt.pricing.american_iv import AmericanIVResult, american_implied_vol
from amopt.pricing.contracts import ExerciseStyle, MarketState, Pricer, VanillaContract
from amopt.pricing.iv import IVStatus, implied_vol

__all__ = ["DeAmericanized", "black_forward", "deamericanize"]


def black_forward(state: MarketState, T: float) -> tuple[float, float]:
    """(F, D): forward under the spot-drop dividend model and the discount factor to T."""
    pv = sum(d.amount * math.exp(-state.rate * d.time) for d in state.cash_dividends if d.time < T)
    D = math.exp(-state.rate * T)
    F = (state.spot * math.exp(-state.dividend_yield * T) - pv) / D
    return F, D


@dataclass(frozen=True)
class DeAmericanized:
    status: str  # "ok" or the American IV status
    reason: str
    engine: str
    observed: float
    sigma_american: float
    american_model: float
    european_equivalent: float
    eep_model: float
    forward: float
    discount: float
    k: float
    black_iv: float
    total_variance: float
    european_interval: tuple[float, float] | None = None
    black_iv_interval: tuple[float, float] | None = None
    american_iv: AmericanIVResult | None = None
    #: the model the counterfactual depends on (ADR-0023): never an observed European price
    assumptions: str = (
        "model counterfactual: constant sigma over the option's life, spot-drop cash "
        "dividends and continuous yield as given, early exercise by the named engine"
    )

    @property
    def ok(self) -> bool:
        return self.status == "ok"


def black_iv_on_forward(price: float, F: float, D: float, K: float, T: float, call: bool) -> float:
    """Black (1976) implied volatility of a European price on forward F with discount D
    (NaN when the price admits none)."""
    r = -math.log(D) / T
    res = implied_vol(price, F * D, K, T, r, 0.0, is_call=call)
    return res.iv if res.ok else math.nan


def deamericanize(
    price: float,
    contract: VanillaContract,
    state: MarketState,
    engine: Pricer,
    *,
    bid: float | None = None,
    ask: float | None = None,
    error_engine: Pricer | None = None,
    european_engine: Pricer | None = None,
) -> DeAmericanized:
    """De-Americanize one American quote (``state.volatility`` is ignored).

    ``european_engine`` defaults to ``engine`` (the consistent choice); passing another engine
    is how the engine-choice sensitivity is studied."""
    eu_engine = european_engine or engine
    name = getattr(engine, "name", type(engine).__name__)
    iv = american_implied_vol(
        price, contract, state, engine, bid=bid, ask=ask, error_engine=error_engine
    )
    T, K, call = contract.maturity, contract.strike, contract.is_call
    F, D = black_forward(state, T)
    k = math.log(K / F) if F > 0 else math.nan
    nan = math.nan
    if not iv.ok:
        return DeAmericanized(
            iv.status.value,
            iv.reason,
            name,
            price,
            nan,
            nan,
            nan,
            nan,
            F,
            D,
            k,
            nan,
            nan,
            american_iv=iv,
        )
    sig = iv.iv
    eu = replace(contract, exercise=ExerciseStyle.EUROPEAN)
    pa = engine.price(contract, replace(state, volatility=sig))
    pe = eu_engine.price(eu, replace(state, volatility=sig))
    if not (pa.ok and pe.ok):
        return DeAmericanized(
            IVStatus.NON_CONVERGENCE.value,
            "repricing failed",
            name,
            price,
            sig,
            nan,
            nan,
            nan,
            F,
            D,
            k,
            nan,
            nan,
            american_iv=iv,
        )
    biv = black_iv_on_forward(pe.value, F, D, K, T, call)
    eu_int = biv_int = None
    if iv.interval is not None:
        lo_s, hi_s = iv.interval
        vals = []
        for s in (lo_s, hi_s):
            if s == 0.0:
                vals.append(max((F - K) * D, 0.0) if call else max((K - F) * D, 0.0))
            elif math.isfinite(s):
                r = eu_engine.price(eu, replace(state, volatility=s))
                vals.append(r.value if r.ok else nan)
            else:
                vals.append(nan)
        eu_int = (vals[0], vals[1])
        biv_int = (
            black_iv_on_forward(vals[0], F, D, K, T, call) if lo_s > 0 else 0.0,
            black_iv_on_forward(vals[1], F, D, K, T, call),
        )
    return DeAmericanized(
        "ok",
        "ok",
        name,
        price,
        sig,
        pa.value,
        pe.value,
        pa.value - pe.value,
        F,
        D,
        k,
        biv,
        biv * biv * T if math.isfinite(biv) else nan,
        eu_int,
        biv_int,
        iv,
    )
