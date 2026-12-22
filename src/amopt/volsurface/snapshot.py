"""A serialisable volatility-surface snapshot, kept separate per exercise style (Phase 5F).

One snapshot is one fitted surface for one (underlying, root, settlement convention, as-of)
group; it is the record that later dynamic phases consume (a time series of snapshots), so it
carries everything needed to tell surfaces apart and nothing that would let them be confused:

- ``exercise_style`` "european" surfaces are built directly from European prices and must
  have ``early_exercise_treatment == "none"``;
- ``exercise_style`` "american" surfaces are *model counterfactuals*: European-equivalent
  total variance obtained by de-Americanizing American quotes with a named engine, so the
  treatment must name it (``"deamericanized:<engine>"``) and the record is never labelled as
  an observed European surface;
- ``calculated_by`` separates our fits ("amopt") from vendor surfaces (e.g. OptionMetrics
  volatility_surface rows, held in the ``vendor_analytics`` table), which are never targets.
- ``provenance`` is "synthetic" or "observed_market"; synthetic snapshots are never
  represented as market data.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import asdict, dataclass, field
from typing import Any

PROVENANCES = ("synthetic", "observed_market")
STYLES = ("european", "american")


@dataclass(frozen=True)
class SliceRecord:
    T: float
    forward: float
    discount: float
    method: str  # e.g. "raw_svi_penalised", "ssvi_power_mod"
    params: dict[str, float]
    k_range: tuple[float, float]
    n_quotes: int
    butterfly_violations: int  # finite-grid count, not a proof
    iv_rmse: float


@dataclass(frozen=True)
class SurfaceSnapshot:
    underlying: str
    root: str
    settle_timing: str  # "AM" | "PM" | "n/a" for physically settled ETF options
    exercise_style: str
    as_of: str  # ISO timestamp of the quote snapshot the surface was fitted to
    provenance: str
    calculated_by: str
    early_exercise_treatment: str
    slices: tuple[SliceRecord, ...]
    calendar_crossedness: float  # max over adjacent slices of the grid crossedness
    guarantee: str = ""  # analytic guarantee (SSVI) or "" for slice fits
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.exercise_style not in STYLES:
            raise ValueError(f"exercise_style must be one of {STYLES}")
        if self.provenance not in PROVENANCES:
            raise ValueError(f"provenance must be one of {PROVENANCES}")
        if self.exercise_style == "european" and self.early_exercise_treatment != "none":
            raise ValueError("a European surface is built directly: treatment must be 'none'")
        if self.exercise_style == "american" and not self.early_exercise_treatment.startswith(
            "deamericanized:"
        ):
            raise ValueError(
                "an American surface must name its early-exercise treatment "
                "('deamericanized:<engine>')"
            )
        ts = [s.T for s in self.slices]
        if not ts or any(b <= a for a, b in itertools.pairwise(ts)):
            raise ValueError("slices must be non-empty with strictly increasing T")
        if not all(math.isfinite(s.forward) and s.forward > 0 for s in self.slices):
            raise ValueError("every slice needs a positive forward")

    @property
    def is_model_counterfactual(self) -> bool:
        return self.exercise_style == "american"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["schema"] = "amopt.surface.v1"
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> SurfaceSnapshot:
        if d.get("schema") != "amopt.surface.v1":
            raise ValueError("unknown surface schema")
        body = {k: v for k, v in d.items() if k != "schema"}
        body["slices"] = tuple(
            SliceRecord(**{**s, "k_range": tuple(s["k_range"])}) for s in body["slices"]
        )
        body["notes"] = tuple(body.get("notes", ()))
        return cls(**body)
