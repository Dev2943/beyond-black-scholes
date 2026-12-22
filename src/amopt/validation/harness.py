"""Unified numerical validation harness (Phase 2A).

One contract/market specification is priced by every engine (BSM, CRR, Leisen-Reimer, FD
PDE, BAW) on a refinement ladder, under identical inputs, and scored against an INDEPENDENT
reference:

* capability: each engine declares what it supports (:data:`CAPABILITIES`); the harness
  checks the declaration against the engine's own structured status, and records mismatches;
* references carry a method, a method family, an uncertainty and an independence flag; an
  engine is never scored against a reference produced by its own method family without the
  result being flagged as self-consistency (:func:`pick_reference`);
* errors are split by engine kind: *discretisation error* (lattices, PDE: refinable),
  *model approximation error* (BAW: not refinable) and *floating-point error* (closed form);
* scale-aware tolerances: tol = max(abs_target K/100, rel_target V) + 2 u_ref; closed form is
  scored with the conditioning-aware bound 64 eps condition_scale;
* runtime (perf_counter) and peak traced memory (tracemalloc) per pricing call;
* structured failures are counted by status, never dropped.

The harness works with synthetic, labelled numerical cases only.
"""

from __future__ import annotations

import math
import time
import tracemalloc
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from amopt.pricing.approx import BAWEngine
from amopt.pricing.contracts import (
    CashDividend,
    ContractPrice,
    ExerciseStyle,
    MarketState,
    PricingStatus,
    VanillaContract,
)
from amopt.pricing.engines import BSMEngine
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.lattice import CRRConfig, CRREngine
from amopt.pricing.lattice.lr import LRConfig, LREngine
from amopt.validation.model_a_reference import european_model_a

EPS = 2.220446049250313e-16

__all__ = [
    "CAPABILITIES",
    "ENGINES",
    "Case",
    "EngineSpec",
    "Reference",
    "ReferenceUnavailableError",
    "case_references",
    "declared_support",
    "observed_order",
    "pick_reference",
    "run_engine",
    "tolerance",
]


@dataclass(frozen=True, slots=True)
class Case:
    case_id: str
    contract: VanillaContract
    state: MarketState
    tags: tuple[str, ...] = ()

    @property
    def american(self) -> bool:
        return self.contract.exercise is ExerciseStyle.AMERICAN


@dataclass(frozen=True, slots=True)
class Reference:
    value: float
    method: str
    family: str
    uncertainty: float  # NaN when no second method exists
    greeks: dict[str, float] = field(default_factory=dict)
    greeks_uncertainty: dict[str, float] = field(default_factory=dict)
    condition_scale: float = math.nan  # closed form only
    #: Why an attempted second reference is missing (failed or non-finite engine), if so.
    notes: str = ""


class ReferenceUnavailableError(RuntimeError):
    """No valid reference: a failed or non-finite engine result is never used as a reference."""


def _finite_ref(x: float, what: str) -> float:
    if not math.isfinite(x):
        raise ReferenceUnavailableError(f"{what}: non-finite reference value {x!r}")
    return x


@dataclass(frozen=True, slots=True)
class EngineSpec:
    key: str
    family: str
    kind: str  # exact | discretisation | approximation
    make: Callable[[int, bool], Any]  # (level, greeks) -> pricer


def _fd(grid: str) -> Callable[[int, bool], Any]:
    def make(n: int, greeks: bool) -> Any:
        return FDEngine(FDConfig(space_steps=n, time_steps=n, time_grid=grid, greeks=greeks))

    return make


ENGINES: dict[str, EngineSpec] = {
    "bsm": EngineSpec("bsm", "closed_form", "exact", lambda n, g: BSMEngine()),
    "crr": EngineSpec("crr", "lattice", "discretisation",
                      lambda n, g: CRREngine(CRRConfig(steps=n, greeks=g))),
    "lr": EngineSpec("lr", "lattice", "discretisation",
                     lambda n, g: LREngine(LRConfig(steps=n, greeks=g))),
    "fd_uniform": EngineSpec("fd_uniform", "pde", "discretisation", _fd("uniform")),
    "fd_graded": EngineSpec("fd_graded", "pde", "discretisation", _fd("graded")),
    "baw": EngineSpec("baw", "approximation", "approximation", lambda n, g: BAWEngine()),
}  # fmt: skip


def declared_support(key: str, case: Case) -> str | None:
    """Reason the engine does NOT support the case (declared capability), or None."""
    st, am = case.state, case.american
    cash = bool(st.cash_dividends)
    if key == "bsm":
        if am:
            return "closed form is European only"
        if cash:
            return "closed form has no discrete cash dividends"
    if key in ("crr", "lr") and cash:
        return "lattices do not support cash dividends (ADR-0014)"
    if key == "baw":
        if not am:
            return "BAW approximates American contracts only"
        if cash:
            return "BAW has no discrete cash dividends"
        if st.rate <= 0.0:
            return "BAW derivation requires r > 0 (paper p. 306)"
    return None


CAPABILITIES = {k: declared_support for k in ENGINES}


def tolerance(ref: Reference, K: float, abs_target: float, rel_target: float) -> float:
    u = ref.uncertainty if math.isfinite(ref.uncertainty) else 0.0
    return max(abs_target * K / 100.0, rel_target * abs(ref.value)) + 2.0 * u


def observed_order(levels: list[float], errors: list[float]) -> list[float]:
    """p_i = log(e_i / e_{i+1}) / log(n_{i+1} / n_i); NaN where an error is zero/non-finite."""
    out = []
    for i in range(len(errors) - 1):
        a, b = abs(errors[i]), abs(errors[i + 1])
        if a > 0 and b > 0 and math.isfinite(a) and math.isfinite(b):
            out.append(math.log(a / b) / math.log(levels[i + 1] / levels[i]))
        else:
            out.append(math.nan)
    return out


# ----------------------------------------------------------------------------- references
def case_references(case: Case, fd_steps: int, lr_steps: tuple[int, int]) -> list[Reference]:
    """All independent references available for ``case`` (one or two)."""
    c, st = case.contract, case.state
    S, K, T, r, q, v = st.spot, c.strike, c.maturity, st.rate, st.dividend_yield, st.volatility
    call = c.is_call
    divs = [(d.time, d.amount) for d in st.cash_dividends]
    if not case.american or (call and q <= min(r, 0.0) and not divs):
        if divs:
            val = _finite_ref(european_model_a(S, K, T, r, q, v, divs, call), "model A")
            return [Reference(val, "model_a_quadrature", "quadrature", math.nan)]
        from amopt.validation.mpref import bsm_mp  # dev dependency (mpmath)

        g = bsm_mp(S, K, T, r, q, v, call)
        method = "mpmath_closed_form" if not case.american else "european_identity_mpmath"
        greeks = {"delta": float(g.delta), "gamma": float(g.gamma), "theta": float(g.theta)}
        cs = g.condition_scale(S, K, T, r, q, v)
        zero = dict.fromkeys(greeks, 0.0)
        price = _finite_ref(float(g.price), "mpmath closed form")
        return [Reference(price, method, "closed_form", 0.0, greeks, zero, cs)]
    pde = FDEngine(FDConfig(space_steps=fd_steps, time_steps=fd_steps, time_grid="graded",
                            greeks=True)).price(c, st)  # fmt: skip
    if pde.status is not PricingStatus.OK:
        raise ReferenceUnavailableError(f"PDE reference failed for {case.case_id}: {pde.status}")
    pde_v = _finite_ref(pde.value, "PDE reference")
    pg = _greek_dict(pde)
    if divs:
        return [Reference(pde_v, "fd_bsm_graded_ref", "pde", math.nan, pg, {})]
    n1, n2 = lr_steps
    l1 = LREngine(LRConfig(steps=n1, european_twin=False)).price(c, st)
    l2 = LREngine(LRConfig(steps=n2, european_twin=False, greeks=True)).price(c, st)
    bad = [f"LR n={n}: {x.status.value}" for n, x in ((n1, l1), (n2, l2))
           if x.status is not PricingStatus.OK or not math.isfinite(x.value)]  # fmt: skip
    if bad:  # the lattice reference is dropped, never used; PDE engines become self-consistent
        return [Reference(pde_v, "fd_bsm_graded_ref", "pde", math.nan, pg, {},
                          notes="lattice reference unavailable: " + "; ".join(bad))]  # fmt: skip
    lat = (n2 * l2.value - n1 * l1.value) / (n2 - n1)
    lg = _greek_dict(l2)
    u = abs(pde_v - lat)
    gu = {k: abs(pg[k] - lg[k]) for k in pg if k in lg}
    return [Reference(pde_v, "fd_bsm_graded_ref", "pde", u, pg, gu),
            Reference(lat, "leisen_reimer_richardson_ref", "lattice", u, lg, gu)]  # fmt: skip


def _greek_dict(res: ContractPrice) -> dict[str, float]:
    g = res.greeks
    if g is None:
        return {}
    return {k: float(getattr(g, k)) for k in ("delta", "gamma", "theta")
            if math.isfinite(getattr(g, k))}  # fmt: skip


def pick_reference(refs: list[Reference], family: str) -> tuple[Reference, bool]:
    """A reference from a different method family (independent=True) if one exists."""
    for ref in refs:
        if ref.family != family:
            return ref, True
    return refs[0], False


# ----------------------------------------------------------------------------- engine runs
def _timed(pricer: Any, case: Case) -> tuple[ContractPrice, float]:
    t0 = time.perf_counter()
    res = pricer.price(case.contract, case.state)
    return res, time.perf_counter() - t0


def _peak_bytes(pricer: Any, case: Case) -> int:
    tracemalloc.start()
    try:
        pricer.price(case.contract, case.state)
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def run_engine(spec: EngineSpec, case: Case, levels: list[int], greek_from: int,
               memory: bool) -> list[dict[str, Any]]:  # fmt: skip
    """Price ``case`` with ``spec`` at every level. Returns one row per level (no scoring)."""
    reason = declared_support(spec.key, case)
    rows = []
    for i, n in enumerate(levels):
        res, secs = _timed(spec.make(n, False), case)
        row: dict[str, Any] = {"engine": spec.key, "case": case.case_id, "level": n,
                               "status": res.status.value, "value": res.value,
                               "seconds": secs, "declared_unsupported": reason}  # fmt: skip
        row["capability_mismatch"] = (reason is None) == (res.status is PricingStatus.UNSUPPORTED)
        if memory and res.status is PricingStatus.OK:
            row["peak_bytes"] = _peak_bytes(spec.make(n, False), case)
        if res.status is PricingStatus.OK and spec.kind == "approximation":
            row["approx_flags"] = {k: res.diagnostics.get(k)
                                   for k in ("outside_recommended_range",)}  # fmt: skip
        if res.status is PricingStatus.OK and i >= greek_from and spec.kind != "approximation":
            gres = spec.make(n, True).price(case.contract, case.state)
            if gres.status is PricingStatus.OK:
                row["greeks"] = _greek_dict(gres)
        if res.status is PricingStatus.OK and case.american and spec.kind != "approximation":
            right = "call" if case.contract.is_call else "put"
            twin = VanillaContract.of(right, "european", case.contract.strike,
                                      case.contract.maturity)  # fmt: skip
            eu = spec.make(n, False).price(twin, case.state)
            if eu.status is PricingStatus.OK:
                row["european_twin"] = eu.value
        rows.append(row)
        if res.status is PricingStatus.UNSUPPORTED:
            break  # unsupported does not depend on the level
    return rows


def make_case(case_id: str, right: str, exercise: str, S: float, K: float, T: float, r: float,
              q: float, sigma: float, cash: tuple[tuple[float, float], ...] = (),
              tags: tuple[str, ...] = ()) -> Case:  # fmt: skip
    divs = tuple(CashDividend(t, d) for t, d in cash)
    return Case(case_id, VanillaContract.of(right, exercise, K, T),
                MarketState(S, r, q, sigma, divs), tags)  # fmt: skip


def scale_tag(K: float) -> str:
    return f"K{K:g}"


def eps_bound(ref: Reference) -> float:
    return 64.0 * EPS * ref.condition_scale
