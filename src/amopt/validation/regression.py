"""Regression baselines (Phase 2F): stored engine results with change control.

``benchmarks/baselines/phase2.json`` stores, for a fixed set of synthetic regression cases, each
engine's value, Greeks, status and deterministic work counters at a fixed refinement level, plus
the error against an independent reference. It also stores a manifest: the case-set hash, the
``uv.lock`` hash, library versions and a synthetic-chain hash.

What a regression test checks (``tests/unit/test_regression_baselines.py``):

* pricing / Greek regressions: |new - stored| <= REL_PRICE max(1, |stored|) (Greeks:
  REL_GREEK). The bounds absorb last-bit libm/BLAS differences between interpreters and are
  far below any algorithmic change (which moves values by >= 1e-9 in practice);
* accuracy regressions: the error against the independent reference may not grow beyond
  ACCURACY_SLACK times the stored error (plus REL_PRICE). This is the gate that matters when a
  baseline is regenerated on purpose;
* performance regressions: deterministic work counters (policy iterations, LCP solves, steps)
  must match exactly. Wall-clock time is recorded but never gated (no universal runtime
  threshold survives different hardware);
* dependency drift: the ``uv.lock`` hash must equal the baseline's, so a dependency update
  forces a deliberate, reviewed baseline regeneration;
* determinism: a seeded synthetic chain must reproduce its stored hash (floats rounded to 1e-9
  absolute; the exact-bit hash is machine-specific).

Regeneration: ``scripts/phase2/make_baseline.py --reason "..."``. It bumps the revision,
appends a history line and refuses to run if accuracy regresses unless
``--allow-accuracy-regression`` is given (the reason is recorded either way).
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from amopt.core.hashing import canonical_sha256
from amopt.validation.harness import (
    ENGINES,
    Case,
    case_references,
    declared_support,
    make_case,
    pick_reference,
)

REL_PRICE = 1e-10
REL_GREEK = 1e-8
ACCURACY_SLACK = 1.5
WORK_KEYS = ("pi_iterations_total", "pi_iterations_max", "steps", "adaptive_steps")

__all__ = [
    "ACCURACY_SLACK",
    "REL_GREEK",
    "REL_PRICE",
    "BaselineCase",
    "compute_entry",
    "regression_cases",
    "rounded_chain_hash",
    "uv_lock_sha256",
]


@dataclass(frozen=True, slots=True)
class BaselineCase:
    case: Case
    engine: str
    level: int


def regression_cases() -> list[BaselineCase]:
    """Fixed, small, cheap set covering each engine's supported regimes (synthetic)."""
    pts = [
        ("atm", 100.0, 100.0, 1.0, 0.05, 0.0, 0.2, ()),
        ("itm-put-q", 85.0, 100.0, 0.5, 0.03, 0.02, 0.3, ()),
        ("otm-call-long", 80.0, 100.0, 5.0, 0.02, 0.01, 0.25, ()),
        ("neg-rate-dcr", 100.0, 100.0, 2.0, -0.02, -0.06, 0.25, ()),
        ("bench", 36.0, 40.0, 1.0, 0.06, 0.0, 0.2, ()),
        ("cash-div", 100.0, 100.0, 1.0, 0.04, 0.0, 0.3, ((0.3, 2.0), (0.8, 2.0))),
    ]
    levels = {"bsm": 0, "crr": 400, "lr": 401, "fd_uniform": 300, "fd_graded": 300, "baw": 0}
    out = []
    for tag, S, K, T, r, q, v, cash in pts:
        for right in ("call", "put"):
            for ex in ("european", "american"):
                c = make_case(f"{tag}-{right}-{ex}", right, ex, S, K, T, r, q, v, cash)
                for eng, lv in levels.items():
                    if declared_support(eng, c) is None:
                        out.append(BaselineCase(c, eng, lv))
    return out


_REF_CACHE: dict[str, Any] = {}


def compute_entry(bc: BaselineCase, with_reference: bool) -> dict[str, Any]:
    spec = ENGINES[bc.engine]
    res = spec.make(bc.level, spec.kind != "approximation").price(bc.case.contract, bc.case.state)
    g = res.greeks
    entry: dict[str, Any] = {
        "id": f"{bc.engine}:{bc.case.case_id}",
        "status": res.status.value,
        "value": res.value,
        "greeks": {k: getattr(g, k) for k in ("delta", "gamma", "theta")
                   if g is not None and math.isfinite(getattr(g, k))},
        "work": {k: res.diagnostics[k] for k in WORK_KEYS if k in res.diagnostics},
    }  # fmt: skip
    if with_reference and res.status.value == "OK":
        cid = bc.case.case_id
        if cid not in _REF_CACHE:
            _REF_CACHE[cid] = case_references(bc.case, 2000, (4001, 8001))
        ref, indep = pick_reference(_REF_CACHE[cid], spec.family)
        entry["reference"] = {"value": ref.value, "method": ref.method, "independent": indep,
                              "abs_error": abs(res.value - ref.value)}  # fmt: skip
    return entry


def uv_lock_sha256(root: Path) -> str:
    return hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest()


def rounded_chain_hash(records: list[dict[str, Any]], decimals: int = 9) -> str:
    """Hash of a synthetic chain with every float rounded to ``decimals`` decimal places.

    Absolute (not significant-digit) rounding: some recorded quantities are pure rounding noise
    (e.g. the ~1e-14 difference between the closed form and its quadrature check), whose
    leading digits differ between machines. Phase 2 CI showed a 10-significant-digit hash
    differing between the development container and the GitHub runners (identical on both
    runner interpreters) while every engine value agreed to 1e-10."""

    def rnd(x: Any) -> Any:
        if isinstance(x, float):
            if not math.isfinite(x):
                return repr(x)
            return round(x, decimals) + 0.0  # + 0.0 maps -0.0 to 0.0
        if isinstance(x, dict):
            return {str(k): rnd(v) for k, v in x.items()}
        if isinstance(x, list | tuple):
            return [rnd(v) for v in x]
        return x

    return canonical_sha256(rnd(records))
