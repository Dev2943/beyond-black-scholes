"""Registration-to-runtime consistency (PR #12 audit B).

A registration that will be RUN carries a ``[runtime]`` section. Everything the run does is
read from it, and nothing that decides a result is set in code. The section binds the
experiment to its code, dependency lock, seeds, dataset vintage and input fingerprints:

```toml
[runtime]
code_sha256 = "..."        # amopt.validation.runtime_spec.code_sha256() at registration
lock_sha256 = "..."        # sha256 of uv.lock
dataset_vintage = "..."    # synthetic: "generated: seed 31"; real: the acquisition manifest sha256
methods = ["persistence_dist", "frozen_iv", ...]
horizons = [1]             # must equal [splits].horizon
styles = ["all", "european", "american"]
n_draws = 200
benchmark_methods = { B1 = "frozen_iv", B2 = "persistence_dist" }
inputs = {}                # real data: panel_sha256, inputs_sha256, protocol_sha256

[[runtime.comparisons]]
hypothesis = "P01-sv"      # a hypothesis id (primary: exactly one comparison each)
candidate = "ml_direct_ridge"
benchmark = "persistence_dist"
world = "sv"               # a synthetic world, or "real"
style = "all"              # all | european | american
```

``validate_runtime`` checks:
- every primary hypothesis has exactly one comparison, and every comparison names a
  registered hypothesis;
- the benchmark method matches the hypothesis's benchmark id through ``benchmark_methods``;
- candidates and benchmarks are configured and supported methods;
- there are no duplicates;
- styles are allowed by ``exercise_styles``, and horizons agree with the splits.

``check_binding`` compares the run's actual code, lock, seeds, vintage and inputs with the
registration.

The registered multiple-testing family is the set of primary comparisons. An untestable
comparison stays in it with p = 1 (``forecast_eval.dm_family``); the family is never
shrunk.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from amopt.validation.governance import Preregistration

ROOT = Path(__file__).resolve().parents[3]
STYLES = ("all", "european", "american")

__all__ = [
    "Comparison",
    "RuntimeSpec",
    "check_binding",
    "code_sha256",
    "lock_sha256",
    "validate_runtime",
]


def code_sha256(root: Path = ROOT) -> str:
    """sha256 over the contents of every Python file under src/ and scripts/ (sorted paths)."""
    h = hashlib.sha256()
    for p in sorted([*(root / "src").rglob("*.py"), *(root / "scripts").rglob("*.py")]):
        if "__pycache__" in p.parts:
            continue
        h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def lock_sha256(root: Path = ROOT) -> str:
    return hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest()


@dataclass(frozen=True)
class Comparison:
    hypothesis: str
    candidate: str
    benchmark: str
    world: str
    style: str


@dataclass(frozen=True)
class RuntimeSpec:
    code_sha256: str
    lock_sha256: str
    dataset_vintage: str
    methods: tuple[str, ...]
    horizons: tuple[int, ...]
    styles: tuple[str, ...]
    n_draws: int
    seeds: Mapping[str, Any]
    inputs: Mapping[str, str]
    benchmark_methods: Mapping[str, str]
    comparisons: tuple[Comparison, ...]

    @classmethod
    def from_prereg(cls, p: Preregistration) -> RuntimeSpec:
        rt = p.content.get("runtime")
        if not isinstance(rt, Mapping):
            raise ValueError(
                f"{p.experiment_id}: no [runtime] section (a runnable registration needs one)"
            )
        req = ("code_sha256", "lock_sha256", "dataset_vintage", "methods", "horizons", "styles",
               "n_draws", "benchmark_methods", "comparisons")  # fmt: skip
        miss = [k for k in req if k not in rt]
        if miss:
            raise ValueError(f"{p.experiment_id}: [runtime] missing {miss}")
        comps = []
        for c in rt["comparisons"]:
            ks = ("hypothesis", "candidate", "benchmark", "world", "style")
            if not all(k in c for k in ks):
                raise ValueError(f"{p.experiment_id}: a comparison lacks one of {ks}")
            comps.append(Comparison(*(str(c[k]) for k in ks)))
        return cls(
            str(rt["code_sha256"]), str(rt["lock_sha256"]), str(rt["dataset_vintage"]),
            tuple(rt["methods"]), tuple(int(h) for h in rt["horizons"]), tuple(rt["styles"]),
            int(rt["n_draws"]), dict(p.content.get("seeds", {})), dict(rt.get("inputs", {})),
            dict(rt["benchmark_methods"]), tuple(comps),
        )  # fmt: skip

    def primary(self, p: Preregistration) -> list[Comparison]:
        prim = {h["id"] for h in p.content["hypotheses"] if h["kind"] == "primary"}
        return [c for c in self.comparisons if c.hypothesis in prim]

    def pairs(self, p: Preregistration, *, world: str, style: str = "all") -> list[tuple[str, str]]:
        return [(c.candidate, c.benchmark) for c in self.primary(p)
                if c.world == world and c.style == style]  # fmt: skip


def validate_runtime(p: Preregistration, supported: Iterable[str]) -> list[str]:
    """Problems that make a registration unrunnable (empty list = consistent)."""
    errs = list(p.validate())
    try:
        rs = RuntimeSpec.from_prereg(p)
    except ValueError as e:
        return [*errs, str(e)]
    c = p.content
    sup = set(supported)
    hyps = {h["id"]: h for h in c["hypotheses"]}
    prim = [h["id"] for h in c["hypotheses"] if h["kind"] == "primary"]
    if len(set(rs.methods)) != len(rs.methods):
        errs.append("duplicate methods in [runtime]")
    for m in rs.methods:
        if m not in sup:
            errs.append(f"unsupported method {m!r}")
    bench_ids = {b["id"] for b in c["benchmarks"]}
    for bid, m in rs.benchmark_methods.items():
        if bid not in bench_ids:
            errs.append(f"benchmark_methods names an undefined benchmark {bid!r}")
        if m not in rs.methods:
            errs.append(f"benchmark method {m!r} is not configured")
    if tuple(rs.horizons) != (int(c["splits"]["horizon"]),):
        errs.append("[runtime].horizons must equal [[splits].horizon]")
    allowed = {"all", *c["exercise_styles"]}
    for s in rs.styles:
        if s not in allowed or s not in STYLES:
            errs.append(f"style {s!r} not allowed by exercise_styles")
    if rs.n_draws < 50:
        errs.append("n_draws below 50")
    seen: set[tuple[str, str, str, str]] = set()
    count: dict[str, int] = {}
    for cp in rs.comparisons:
        h = hyps.get(cp.hypothesis)
        if h is None:
            errs.append(f"comparison names an unregistered hypothesis {cp.hypothesis!r}")
            continue
        count[cp.hypothesis] = count.get(cp.hypothesis, 0) + 1
        key = (cp.world, cp.candidate, cp.benchmark, cp.style)
        if key in seen:
            errs.append(f"duplicate comparison {key}")
        seen.add(key)
        for m in (cp.candidate, cp.benchmark):
            if m not in rs.methods:
                errs.append(f"{cp.hypothesis}: method {m!r} not configured")
        if cp.style not in rs.styles:
            errs.append(f"{cp.hypothesis}: style {cp.style!r} not configured")
        want = rs.benchmark_methods.get(h["benchmark"])
        if h["kind"] == "primary" and want != cp.benchmark:
            errs.append(f"{cp.hypothesis}: benchmark {cp.benchmark!r} but hypothesis benchmark "
                        f"{h['benchmark']!r} maps to {want!r}")  # fmt: skip
    for hid in prim:
        if count.get(hid, 0) != 1:
            errs.append(f"primary hypothesis {hid!r} has {count.get(hid, 0)} comparisons (need 1)")
    return errs


def check_binding(
    rs: RuntimeSpec,
    *,
    code: str,
    lock: str,
    vintage: str,
    seeds: Mapping[str, Any],
    inputs: Mapping[str, str] | None = None,
) -> list[str]:
    """Differences between the registration's binding and the run's actual state."""
    errs = []
    if rs.code_sha256 != code:
        errs.append("code differs from the registered code_sha256")
    if rs.lock_sha256 != lock:
        errs.append("dependency lock differs from the registered lock_sha256")
    if rs.dataset_vintage != vintage:
        errs.append("dataset vintage differs from the registration")
    for k, v in rs.seeds.items():
        if seeds.get(k) != v:
            errs.append(f"seed {k!r}: registered {v!r}, actual {seeds.get(k)!r}")
    for k, v in rs.inputs.items():
        if (inputs or {}).get(k) != v:
            errs.append(f"input {k!r} differs from its registered fingerprint")
    return errs


def holm_family_size(rs: RuntimeSpec, p: Preregistration) -> int:
    return len(rs.primary(p))


def unique(xs: Sequence[str]) -> bool:
    return len(set(xs)) == len(xs)
