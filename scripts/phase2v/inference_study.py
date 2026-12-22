"""Phase 2V-D: size and power of date-level inference on simulated option panels (SYNTHETIC).
Config (predefined): configs/phase2v/inference_study.toml.
Output: docs/phase2v/data/inference_study.json and inference_study.txt.
    uv run --no-sync python -I scripts/phase2v/inference_study.py
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
from scipy.stats import t as student_t

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.core.seeds import generator  # noqa: E402
from amopt.validation import inference as inf  # noqa: E402

CFG_PATH = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else (ROOT / "configs" / "phase2v" / "inference_study.toml")
)
CFG = tomllib.loads(CFG_PATH.read_text())
OUT = ROOT / "docs" / "phase2v" / "data"
TAG = CFG.get("output_tag", "inference_study")
# Lag / kernel / block policy. v1 (no keys): Bartlett, lag max(h - 1, floor(4 (T/100)^(2/9))),
# block max(h, 5) -- the handover's minimums. Later configs set them explicitly.
KERNEL = CFG.get("dm_kernel", "bartlett")
LAG_MULT = CFG.get("dm_lag_multiple", 0)
BLOCK_MULT = CFG.get("block_multiple", 1)
BLOCK_MIN = CFG.get("block_min", 5)


def lag_for(T: int, h: int) -> int:
    v1 = max(h - 1, math.floor(4.0 * (T / 100.0) ** (2.0 / 9.0)))
    if KERNEL == "rectangular":
        return h - 1 if h > 1 else v1
    return max(v1, LAG_MULT * h)


def block_for(h: int) -> int:
    return max(BLOCK_MULT * h, BLOCK_MIN)


def dm_p(x: np.ndarray, h: int) -> float:
    return inf.dm_test(x, horizon=h, lag=lag_for(x.size, h), kernel=KERNEL).p_value


def panel(
    rng: np.random.Generator, T: int, h: int, delta: float, u: np.ndarray | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """Contract-level differentials (dates, values)."""
    lo, hi = CFG["chain_size"]
    if u is None:
        u = rng.standard_normal(T + h - 1)
    f = CFG["sigma_common"] * np.convolve(u, np.ones(h), "valid") / math.sqrt(h)
    n = rng.integers(lo, hi + 1, size=T)
    dates = np.repeat(np.arange(T), n)
    vals = delta + f[dates] + CFG["sigma_idio"] * rng.standard_normal(dates.size)
    return dates, vals


def date_means(dates: np.ndarray, vals: np.ndarray, T: int) -> np.ndarray:
    return np.bincount(dates, vals, minlength=T) / np.bincount(dates, minlength=T)


def t_two_sided(x: np.ndarray) -> float:
    s = x.std(ddof=1) / math.sqrt(x.size)
    z = x.mean() / s
    return float(2 * student_t.sf(abs(z), x.size - 1))


def true_lrv(h: int, T: int, lo: int, hi: int) -> float:
    """LRV of the date-level series: common MA(h-1) part has LRV sigma_c^2 * h (sum of
    autocovariances of an MA with equal weights 1/sqrt(h)); idiosyncratic part E[sigma_e^2/N_t]."""
    ns = np.arange(lo, hi + 1)
    return CFG["sigma_common"] ** 2 * h + CFG["sigma_idio"] ** 2 * float(np.mean(1.0 / ns))


def main() -> None:
    t0 = time.perf_counter()
    T, a = CFG["dates"], CFG["alpha"]
    lines, res = (
        [],
        {
            "config_sha256": hashlib.sha256(CFG_PATH.read_bytes()).hexdigest(),
            "label": "SYNTHETIC simulation; no market data",
        },
    )
    # ---------------- size
    size = {}
    for h in CFG["horizons"]:
        rng = generator(CFG["seed"], f"size/h{h}")
        rej = {"naive_contract_t": 0, "date_iid_t": 0, "dm_hac": 0}
        R = CFG["size_reps"]
        for _ in range(R):
            d, v = panel(rng, T, h, 0.0)
            x = date_means(d, v, T)
            rej["naive_contract_t"] += t_two_sided(v) <= a
            rej["date_iid_t"] += t_two_sided(x) <= a
            rej["dm_hac"] += dm_p(x, h) <= a
        rates = {k: c / R for k, c in rej.items()}
        rb = generator(CFG["seed"], f"size_boot/h{h}")
        RB, hits = CFG["bootstrap_size_reps"], 0
        for k in range(RB):
            d, v = panel(rb, T, h, 0.0)
            x = date_means(d, v, T)
            p = inf.bootstrap_mean(x, block_for(h), CFG["bootstrap_reps"], seed=k)["p_value"]
            hits += p <= a
        rates["block_bootstrap"] = hits / RB
        mcse = {k: math.sqrt(a * (1 - a) / (RB if k == "block_bootstrap" else R)) for k in rates}
        size[h] = {"rates": rates, "mc_se": mcse}
        lines.append(
            f"size h={h:2d}: "
            + ", ".join(f"{k} {r:.3f}" for k, r in rates.items())
            + f"  (MC s.e. {mcse['dm_hac']:.3f} / boot {mcse['block_bootstrap']:.3f})"
        )
    res["size"] = size
    acc_size = all(
        0.03 <= size[h]["rates"][k] <= 0.075 for h in (1, 5) for k in ("dm_hac", "block_bootstrap")
    )
    lines.append(
        f"size acceptance (dm_hac, block_bootstrap in [0.03, 0.075], h in 1,5): "
        f"{'PASS' if acc_size else 'FAIL'}"
    )
    # ---------------- power against the MDE
    power = {}
    lo, hi = CFG["chain_size"]
    for h in CFG["horizons"]:
        lrv = true_lrv(h, T, lo, hi)
        m = inf.mde(lrv, T, a, 0.8)
        rng = generator(CFG["seed"], f"power/h{h}")
        row = {}
        for mult in CFG["power_multiples"]:
            rej = 0
            for _ in range(CFG["power_reps"]):
                d, v = panel(rng, T, h, -mult * m)
                rej += dm_p(date_means(d, v, T), h) <= a
            row[mult] = rej / CFG["power_reps"]
        power[h] = {"mde": m, "true_lrv": lrv, "power": row}
        lines.append(
            f"power h={h:2d}: MDE {m:.4f} (true LRV {lrv:.3f}); power at "
            + ", ".join(f"{k}x {p:.3f}" for k, p in row.items())
        )
    res["power"] = power
    acc_pow = all(0.70 <= power[h]["power"][1.0] <= 0.90 for h in (1, 5))
    lines.append(
        f"power acceptance (dm_hac at delta = MDE in [0.70, 0.90], h in 1,5): "
        f"{'PASS' if acc_pow else 'FAIL'}"
    )
    # simulated-power confirmation on one development series (the handover's step 3)
    rng = generator(CFG["seed"], "power_confirm")
    d, v = panel(rng, T, 5, 0.0)
    x = date_means(d, v, T)
    lrv_hat = inf.newey_west_lrv(x, lag_for(T, 5), "bartlett" if KERNEL == "bartlett" else KERNEL)
    m_hat = inf.mde(lrv_hat, T, a, 0.8)
    sp = inf.simulated_power(x, -m_hat, 5, block_for(5), 1000, seed=1, test=lambda s_: dm_p(s_, 5))
    res["power_confirmation"] = {"lrv_hat": lrv_hat, "mde_hat": m_hat, "simulated_power": sp}
    lines.append(
        f"simulated-power confirmation (h=5, one development series): estimated LRV "
        f"{lrv_hat:.3f}, MDE {m_hat:.4f}, block-bootstrap power at MDE {sp:.3f}"
    )
    # ---------------- Holm under correlated nulls
    rng = generator(CFG["seed"], "holm")
    m, h = CFG["holm_tests"], 5
    fw_holm = fw_raw = 0
    pw_holm = 0
    for rep in range(CFG["holm_reps"]):
        shared = rng.standard_normal(T + h - 1)
        ps_null, ps_alt = [], []
        for j in range(m):
            own = rng.standard_normal(T + h - 1)
            u = (shared + own) / math.sqrt(2.0)
            d0, v0 = panel(rng, T, h, 0.0, u)
            ps_null.append(dm_p(date_means(d0, v0, T), h))
            if rep < CFG["holm_reps"] // 2:
                delta = -inf.mde(true_lrv(h, T, lo, hi), T, a / m, 0.8) if j < 2 else 0.0
                d1, v1 = panel(rng, T, h, delta, u)
                ps_alt.append(dm_p(date_means(d1, v1, T), h))
        rj, _ = inf.holm(ps_null, a)
        fw_holm += any(rj)
        fw_raw += any(p <= a for p in ps_null)
        if ps_alt:
            rj2, _ = inf.holm(ps_alt, a)
            pw_holm += rj2[0] and rj2[1]
    R = CFG["holm_reps"]
    holm_res = {
        "fwer_holm": fw_holm / R,
        "fwer_unadjusted": fw_raw / R,
        "power_both_true_rejected": pw_holm / (R // 2),
        "mc_se": math.sqrt(a * (1 - a) / R),
    }
    res["holm"] = holm_res
    acc_holm = holm_res["fwer_holm"] <= a + 2 * holm_res["mc_se"]
    lines.append(
        f"Holm (4 correlated tests, h=5): FWER {holm_res['fwer_holm']:.3f} "
        f"(unadjusted {holm_res['fwer_unadjusted']:.3f}); both true effects rejected "
        f"{holm_res['power_both_true_rejected']:.3f}; acceptance "
        f"{'PASS' if acc_holm else 'FAIL'}"
    )
    # ---------------- bootstrap CI coverage
    rng = generator(CFG["seed"], "coverage")
    cov = 0
    for k in range(CFG["coverage_reps"]):
        d, v = panel(rng, T, 5, 0.3)
        b = inf.bootstrap_mean(date_means(d, v, T), block_for(5), 399, seed=k)
        cov += b["ci_low"] <= 0.3 <= b["ci_high"]
    res["bootstrap_ci_coverage_h5"] = cov / CFG["coverage_reps"]
    lines.append(f"block-bootstrap 95% CI coverage (h=5): {cov / CFG['coverage_reps']:.3f}")
    res["acceptance"] = {"size": acc_size, "power": acc_pow, "holm": acc_holm}
    res["wall_seconds"] = time.perf_counter() - t0
    OUT.mkdir(parents=True, exist_ok=True)
    res["policy"] = {
        "kernel": KERNEL,
        "lag_multiple": LAG_MULT,
        "block_multiple": BLOCK_MULT,
        "block_min": BLOCK_MIN,
    }
    (OUT / f"{TAG}.json").write_text(json.dumps(res, indent=1, default=str))
    (OUT / f"{TAG}.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
