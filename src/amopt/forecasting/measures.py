"""Separation of risk-neutral pricing (Q) from real-world forecasting (P) (ADR-0027).

Phase 6 models (Merton, Heston, Bates, local volatility) are PRICING objects under Q: their
drift is the carry and their variance parameters include risk premia, so their dynamics are
not forecasts. Phase 7 forecasting methods describe how the underlying and the implied-
volatility surface evolve under P, estimated from history. Every forecasting component
declares ``measure = "P"``; :func:`require_p` refuses anything else, so a Q-calibrated model
cannot be passed to a forecasting routine by mistake. Q enters a forecast only through the
REPRICING of P-scenarios (a scenario's spot and implied volatilities priced by an engine),
which is the market's pricing convention, not a dynamic assumption. Combining calibrated Q
dynamics with a P model (market prices of risk, "Architecture G") is Phase 8.
"""

from __future__ import annotations

from typing import Any

__all__ = ["MeasureError", "require_p"]


class MeasureError(TypeError):
    """A risk-neutral (or undeclared) object was given to a real-world forecasting routine."""


def require_p(obj: Any, what: str = "forecasting component") -> None:
    m = getattr(obj, "measure", None)
    if m != "P":
        raise MeasureError(
            f"{what} {type(obj).__name__!r} has measure {m!r}: forecasting needs a P-measure "
            "object. Q-calibrated pricing models are not forecasts (ADR-0025, ADR-0027)."
        )
