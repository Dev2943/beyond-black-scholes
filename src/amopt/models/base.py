"""Shared pieces of the Phase 6 models: the measure tag and parameter validation."""

from __future__ import annotations

import math
from typing import Literal

__all__ = ["Measure", "ModelError", "check_finite", "check_positive"]

Measure = Literal["Q"]


class ModelError(ValueError):
    """Invalid model parameters (outside the model's domain)."""


def check_finite(name: str, x: float) -> float:
    if not (isinstance(x, (int, float)) and math.isfinite(x)):
        raise ModelError(f"{name} must be finite")
    return float(x)


def check_positive(name: str, x: float, *, allow_zero: bool = False) -> float:
    v = check_finite(name, x)
    if v < 0 or (v == 0 and not allow_zero):
        raise ModelError(f"{name} must be {'>= 0' if allow_zero else '> 0'}")
    return v
