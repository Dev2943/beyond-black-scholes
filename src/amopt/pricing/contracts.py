"""Contract-level pricing interface (Phase 1C; resolves reconciliation C9).

Immutable contract and market-state objects, a structured result, and the ``Pricer`` protocol
that every engine implements. The array-level functions in ``amopt.pricing.bsm`` and
``amopt.pricing.iv`` are unchanged and remain the numerical kernels.

Conventions are those of ADR-0007 for every engine:
- maturity is T in years, under whatever day count the caller used to compute it;
- vega is per 1.00 of sigma and rho per 1.00 of r;
- theta = dV/dt = -dV/dT per year.

Values are per one unit of the underlying. ``value_per_contract`` multiplies by the multiplier.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol, runtime_checkable


class OptionRight(StrEnum):
    CALL = "call"
    PUT = "put"


class ExerciseStyle(StrEnum):
    EUROPEAN = "european"
    AMERICAN = "american"


class PricingStatus(StrEnum):
    OK = "OK"
    #: Positive value below the smallest normal float64.
    UNDERFLOW = "UNDERFLOW"
    #: Valid inputs outside the supported numerical domain (ADR-0010).
    OUT_OF_DOMAIN = "OUT_OF_DOMAIN"
    #: The lattice violates d < e^{(r-q)dt} < u (risk-neutral probability outside (0, 1)).
    #: Never clipped; ``diagnostics['min_admissible_steps']`` says how many steps would work.
    INVALID_LATTICE = "INVALID_LATTICE"
    #: The smallest admissible step count exists mathematically but exceeds what the engine
    #: supports (or is not representable). Reported with the closed-form threshold.
    INFEASIBLE_STEPS = "INFEASIBLE_STEPS"
    #: The engine does not price this contract (e.g. American exercise with a European engine).
    UNSUPPORTED = "UNSUPPORTED"
    #: Non-finite result inside the domain (defect guard; never observed in testing).
    NUMERICAL_FAILURE = "NUMERICAL_FAILURE"
    #: The finite-difference grid is unusable: too many nodes, a domain beyond float64, or an
    #: implicit operator that is not a strictly diagonally dominant Z-matrix (the M-matrix
    #: assumption of the policy-iteration convergence theorem). Reported, never patched.
    INVALID_GRID = "INVALID_GRID"
    #: An iterative solver stopped at its iteration cap without meeting its stopping rule.
    NOT_CONVERGED = "NOT_CONVERGED"
    #: The computed price is negative but within its rounding bound (the true value is >= 0
    #: and below the engine's resolution). Not a valid price; reported unclipped.
    ROUNDING_NEGATIVE = "ROUNDING_NEGATIVE"


def _finite(name: str, value: float) -> float:
    v = float(value)
    if not math.isfinite(v):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return v


@dataclass(frozen=True, slots=True)
class VanillaContract:
    """A plain vanilla option. Invariants are checked at construction (programming errors)."""

    right: OptionRight
    exercise: ExerciseStyle
    strike: float
    maturity: float  # T in years
    multiplier: float = 1.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "right", OptionRight(self.right))
        object.__setattr__(self, "exercise", ExerciseStyle(self.exercise))
        if _finite("strike", self.strike) <= 0:
            raise ValueError("strike must be > 0")
        if _finite("maturity", self.maturity) < 0:
            raise ValueError("maturity must be >= 0 (years)")
        if _finite("multiplier", self.multiplier) <= 0:
            raise ValueError("multiplier must be > 0")

    @classmethod
    def of(
        cls,
        right: OptionRight | str,
        exercise: ExerciseStyle | str,
        strike: float,
        maturity: float,
        multiplier: float = 1.0,
    ) -> VanillaContract:
        """Typed constructor that also accepts the string values ("call", "american", ...)."""
        return cls(OptionRight(right), ExerciseStyle(exercise), strike, maturity, multiplier)

    @property
    def is_call(self) -> bool:
        return self.right is OptionRight.CALL

    def payoff(self, spot: float) -> float:
        return max(spot - self.strike, 0.0) if self.is_call else max(self.strike - spot, 0.0)


@dataclass(frozen=True, slots=True)
class CashDividend:
    """A known cash dividend: ex-date ``time`` (years from valuation, same clock as maturity)
    and ``amount`` >= 0 per share. Model and conventions: ADR-0014 (spot-drop model)."""

    time: float
    amount: float

    def __post_init__(self) -> None:
        if _finite("dividend time", self.time) <= 0:
            raise ValueError("dividend time must be > 0 (an ex-date at valuation is spot)")
        if _finite("dividend amount", self.amount) < 0:
            raise ValueError("dividend amount must be >= 0")


@dataclass(frozen=True, slots=True)
class MarketState:
    """Spot, continuously compounded rate and dividend yield (any sign), volatility, and an
    optional schedule of discrete cash dividends (strictly increasing ex-dates; ADR-0014).
    Engines that cannot model cash dividends return UNSUPPORTED; none ignores them."""

    spot: float
    rate: float
    dividend_yield: float
    volatility: float
    cash_dividends: tuple[CashDividend, ...] = ()

    def __post_init__(self) -> None:
        if _finite("spot", self.spot) < 0:
            raise ValueError("spot must be >= 0")
        _finite("rate", self.rate)
        _finite("dividend_yield", self.dividend_yield)
        if _finite("volatility", self.volatility) < 0:
            raise ValueError("volatility must be >= 0")
        divs = tuple(self.cash_dividends)
        if not all(isinstance(d, CashDividend) for d in divs):
            raise TypeError("cash_dividends must be CashDividend instances")
        if any(b.time <= a.time for a, b in itertools.pairwise(divs)):
            raise ValueError("cash dividend times must be strictly increasing")
        object.__setattr__(self, "cash_dividends", divs)


@dataclass(frozen=True, slots=True)
class GreekSet:
    """Sensitivities with their method; any field may be NaN if not computed or undefined."""

    delta: float = math.nan
    gamma: float = math.nan
    vega: float = math.nan
    theta: float = math.nan
    rho: float = math.nan
    method: str = ""


def _frozen(d: Mapping[str, object] | None) -> Mapping[str, object]:
    return MappingProxyType(dict(d or {}))


@dataclass(frozen=True, slots=True)
class ContractPrice:
    value: float
    status: PricingStatus
    engine: str
    contract: VanillaContract
    state: MarketState
    greeks: GreekSet | None = None
    diagnostics: Mapping[str, object] = field(default_factory=lambda: _frozen(None))

    def __post_init__(self) -> None:
        object.__setattr__(self, "diagnostics", _frozen(self.diagnostics))

    @property
    def ok(self) -> bool:
        return self.status is PricingStatus.OK

    @property
    def value_per_contract(self) -> float:
        return self.value * self.contract.multiplier


@runtime_checkable
class Pricer(Protocol):
    """Every engine: configuration is fixed at construction, so ``price`` is a pure function."""

    name: str

    def price(self, contract: VanillaContract, state: MarketState) -> ContractPrice: ...
