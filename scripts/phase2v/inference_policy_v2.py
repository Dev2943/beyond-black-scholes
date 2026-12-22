"""Phase 2V-D v2 (post hoc, labelled): compare HAC-lag / kernel and bootstrap-block policies under
H0 on a new seed and select by the rule fixed in configs/phase2v/inference_policy_v2.toml.
Output: docs/phase2v/data/inference_policy_v2.{json,txt}. SYNTHETIC.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
import tomllib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.core.seeds import generator  # noqa: E402
from amopt.validation import inference as inf  # noqa: E402

CFG_PATH = ROOT / "configs" / "phase2v" / "inference_policy_v2.toml"
CFG = tomllib.loads(CFG_PATH.read_text())


def panel(rng: np.random.Generator, T: int, h: int) -> np.ndarray:
    lo, hi = CFG["chain_size"]
    u = rng.standard_normal(T + h - 1)
    f = CFG["sigma_common"] * np.convolve(u, np.ones(h), "valid") / math.sqrt(h)
    n = rng.integers(lo, hi + 1, size=T)
    dates = np.repeat(np.arange(T), n)
    vals = f[dates] + CFG["sigma_idio"] * rng.standard_normal(dates.size)
    return np.bincount(dates, vals, minlength=T) / n


def lag(name: str, T: int, h: int) -> tuple[int, str]:
    v1 = max(h - 1, math.floor(4.0 * (T / 100.0) ** (2.0 / 9.0)))
    return {
        "bartlett_v1": (v1, "bartlett"),
        "bartlett_2h": (max(v1, 2 * h), "bartlett"),
        "bartlett_3h": (max(v1, 3 * h), "bartlett"),
        "rectangular": (h - 1 if h > 1 else v1, "rectangular"),
    }[name]


def main() -> None:
    T, a = CFG["dates"], CFG["alpha"]
    out: dict[str, object] = {
        "config_sha256": hashlib.sha256(CFG_PATH.read_bytes()).hexdigest(),
        "label": "SYNTHETIC; post hoc policy comparison",
    }
    lines = []
    dm = {}
    for h in CFG["horizons"]:
        rng = generator(CFG["seed"], f"v2/dm/h{h}")
        rej = dict.fromkeys(CFG["dm_candidates"], 0)
        fb = dict.fromkeys(CFG["dm_candidates"], 0)
        for _ in range(CFG["size_reps"]):
            x = panel(rng, T, h)
            for c in CFG["dm_candidates"]:
                L, k = lag(c, T, h)
                r = inf.dm_test(x, horizon=h, lag=L, kernel=k)
                rej[c] += r.p_value <= a
                fb[c] += r.fallback
        dm[h] = {
            c: {"size": rej[c] / CFG["size_reps"], "fallbacks": fb[c], "lag": lag(c, T, h)[0]}
            for c in rej
        }
        parts = []
        for c, v in dm[h].items():
            fbs = f", {v['fallbacks']} fallbacks" if v["fallbacks"] else ""
            parts.append(f"{c} {v['size']:.3f} (lag {v['lag']}{fbs})")
        lines.append(f"DM size h={h:2d}: " + ", ".join(parts))
    boot = {}
    for h in CFG["horizons"]:
        rng = generator(CFG["seed"], f"v2/boot/h{h}")
        hits = dict.fromkeys(CFG["block_multiples"], 0)
        for k in range(CFG["bootstrap_size_reps"]):
            x = panel(rng, T, h)
            for m in CFG["block_multiples"]:
                p = inf.bootstrap_mean(x, max(m * h, 5), CFG["bootstrap_reps"], seed=k)["p_value"]
                hits[m] += p <= a
        boot[h] = {
            m: {"size": hits[m] / CFG["bootstrap_size_reps"], "block": max(m * h, 5)} for m in hits
        }
        lines.append(
            f"bootstrap size h={h:2d}: "
            + ", ".join(f"block {v['block']} {v['size']:.3f}" for v in boot[h].values())
        )

    def worst(sizes: dict[int, float]) -> float:
        return max(abs(sizes[h] - a) for h in (1, 5))

    dm_pick = min(
        CFG["dm_candidates"],
        key=lambda c: (worst({h: dm[h][c]["size"] for h in (1, 5)}), lag(c, T, 5)[0]),
    )
    bt_pick = min(
        CFG["block_multiples"], key=lambda m: (worst({h: boot[h][m]["size"] for h in (1, 5)}), m)
    )
    lines.append(
        f"selected (rule: min max_h in 1,5 |size - 0.05|): DM {dm_pick}, "
        f"bootstrap block multiple {bt_pick}"
    )
    out.update(
        {
            "dm": dm,
            "bootstrap": boot,
            "selected": {"dm": dm_pick, "block_multiple": bt_pick},
            "mc_se_dm": math.sqrt(a * (1 - a) / CFG["size_reps"]),
            "mc_se_boot": math.sqrt(a * (1 - a) / CFG["bootstrap_size_reps"]),
        }
    )
    d = ROOT / "docs" / "phase2v" / "data"
    (d / "inference_policy_v2.json").write_text(json.dumps(out, indent=1, default=str))
    (d / "inference_policy_v2.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
