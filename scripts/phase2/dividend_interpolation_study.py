"""Phase 2: compare cubic, pchip and linear interpolation for the dividend jump condition.

Config (predefined): configs/phase2/dividend_interpolation.toml. Output:
docs/phase2/data/dividend_interpolation.json (+ config hash and environment manifest).
    uv run --no-sync python -I scripts/phase2/dividend_interpolation_study.py
Synthetic inputs only. Uses 2 processes.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import sys
import tomllib
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "unit"))

from _model_a import european_model_a  # noqa: E402

import amopt.pricing.fd.bsm_pde as pde  # noqa: E402
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract  # noqa: E402
from amopt.pricing.fd import FDConfig, FDEngine  # noqa: E402

CFG_PATH = ROOT / "configs" / "phase2" / "dividend_interpolation.toml"
CFG = tomllib.loads(CFG_PATH.read_text())
K, T, R, Q = CFG["K"], CFG["T"], CFG["r"], CFG["q"]
BOUND = CFG["shape"]["bound_rel"] * 1.0  # times max(S, K) below

_POST: list[tuple[np.ndarray, np.ndarray]] = []
_real_apply = pde._apply_dividend


_PRE: list[np.ndarray] = []


def _capture(V: Any, x: Any, s: Any, *a: Any, **k: Any) -> Any:
    out = _real_apply(V, x, s, *a, **k)
    _POST.append((np.asarray(s).copy(), np.asarray(out).copy()))
    _PRE.append(np.asarray(V).copy())
    return out


def _conv_excess(si: np.ndarray, vi: np.ndarray) -> np.ndarray:
    w = (si[2:] - si[1:-1]) / (si[2:] - si[:-2])
    return vi[1:-1] - (w * vi[:-2] + (1.0 - w) * vi[2:])


pde._apply_dividend = _capture  # type: ignore[assignment]


def shape_metrics(call: bool, bound: float) -> dict[str, float]:
    """Post-jump positivity / monotonicity counts (beyond the rounding bound) and the
    baseline-relative convexity defect (v2): violations exceeding max(bound, largest pre-jump
    violation of the same jump), with the largest excess."""
    neg = mono = conv = 0
    vmin, conv_excess_max = math.inf, 0.0
    for (s, v), pre in zip(_POST, _PRE, strict=True):
        vi, si = v[1:-1], s[1:-1]
        vmin = min(vmin, float(vi.min()))
        neg += int(np.sum(vi < -bound))
        dv = np.diff(vi)
        mono += int(np.sum(dv < -bound)) if call else int(np.sum(dv > bound))
        base = max(bound, float(np.max(_conv_excess(si, pre[1:-1]))))
        ex = _conv_excess(si, vi) - base
        conv += int(np.sum(ex > 0.0))
        conv_excess_max = max(conv_excess_max, float(np.max(ex)) if ex.size else 0.0)
    return {
        "post_min": vmin,
        "neg": neg,
        "mono": mono,
        "conv": conv,
        "conv_excess_max": conv_excess_max,
    }


def ref_greeks(right: str, S: float, v: float, td: float, D: float) -> dict[str, float]:
    call = right == "call"
    f = lambda s_, sh=0.0: european_model_a(s_, K, T - sh, R, Q, v, [(td - sh, D)], call)  # noqa: E731
    p0 = f(S)
    hs = 1e-3 * S
    up, dn = f(S + hs), f(S - hs)
    ht = 1e-5
    if td <= ht:
        th = (3 * p0 - 4 * f(S, -ht) + f(S, -2 * ht)) / (2 * ht)
    else:
        th = (f(S, ht) - f(S, -ht)) / (2 * ht)
    return {
        "price": p0,
        "delta": (up - dn) / (2 * hs),
        "gamma": (up - 2 * p0 + dn) / hs**2,
        "theta": th,
    }


def run_case(
    args: tuple[str, str, float, float, float, float, str, int, float, bool],
) -> dict[str, Any]:
    ex, right, S, v, td, D, method, N, r_, greeks = args
    _POST.clear()
    _PRE.clear()
    cfg = FDConfig(space_steps=N, time_steps=N, greeks=greeks, dividend_interpolation=method)
    res = FDEngine(cfg).price(
        VanillaContract.of(right, ex, K, T), MarketState(S, r_, Q, v, (CashDividend(td, D),))
    )
    out: dict[str, Any] = {
        "set": "stress" if r_ != R else ex,
        "ex": ex,
        "right": right,
        "S": S,
        "sigma": v,
        "td": td,
        "D": D,
        "r": r_,
        "method": method,
        "N": N,
        "status": res.status.value,
        "price": res.value,
        "min_grid": res.diagnostics.get("min_grid_value"),
    }
    out.update(shape_metrics(right == "call", BOUND * max(S, K)))
    if res.greeks is not None:
        out.update(
            {"delta": res.greeks.delta, "gamma": res.greeks.gamma, "theta": res.greeks.theta}
        )
    return out


def main() -> None:
    cfg_hash = hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()
    jobs = []
    for sec in ("european", "american"):
        c = CFG[sec]
        for right, S, v, (td, D), method, N in itertools.product(
            c["rights"], c["spots"], c["vols"], c["dividends"], CFG["methods"], CFG["grids"]
        ):
            jobs.append((sec, right, S, v, td, D, method, N, R, sec == "european"))
    st = CFG["stress"]
    for ex, right, S, v, (td, D), method, N in itertools.product(
        st["exercises"],
        st["rights"],
        st["spots"],
        st["vols"],
        st["dividends"],
        CFG["methods"],
        st["grids"],
    ):
        jobs.append((ex, right, S, v, td, D, method, N, st["r"], False))
    with Pool(2) as pool:
        rows = pool.map(run_case, jobs, chunksize=4)
        eu_keys = sorted(
            {
                (r_["right"], r_["S"], r_["sigma"], r_["td"], r_["D"])
                for r_ in rows
                if r_["set"] == "european"
            }
        )
        refs_list = pool.starmap(ref_greeks, eu_keys)
    refs = {k: v for k, v in zip(eu_keys, refs_list, strict=True)}
    for r_ in rows:
        if r_["set"] == "european":
            ref = refs[(r_["right"], r_["S"], r_["sigma"], r_["td"], r_["D"])]
            for g in ("price", "delta", "gamma", "theta"):
                r_[f"err_{g}"] = r_[g] - ref[g]
    import platform

    import numpy
    import scipy

    manifest = {
        "config_sha256": cfg_hash,
        "python": platform.python_version(),
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
        "uv_lock_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
    }
    (ROOT / "docs" / "phase2" / "data" / "dividend_interpolation.json").write_text(
        json.dumps({"manifest": manifest, "rows": rows}, indent=1)
    )
    # summary
    for method in CFG["methods"]:
        for N in sorted({*CFG["grids"], *st["grids"]}):
            for setname in ("european", "american", "stress"):
                sel = [
                    r_
                    for r_ in rows
                    if r_["method"] == method and r_["N"] == N and r_["set"] == setname
                ]
                if not sel:
                    continue
                line = (
                    f"{method:6s} {setname:8s} N={N:5d} cases={len(sel):3d} "
                    f"neg_nodes={sum(r_['neg'] for r_ in sel):6d} "
                    f"neg_cases={sum(r_['neg'] > 0 for r_ in sel):3d} "
                    f"min={min(r_['post_min'] for r_ in sel):+.2e} "
                    f"mono={sum(r_['mono'] for r_ in sel):5d} "
                    f"conv_cases={sum(r_['conv'] > 0 for r_ in sel):3d} "
                    f"conv_excess_max={max(r_['conv_excess_max'] for r_ in sel):.2e}"
                )
                if setname == "european":
                    e = {
                        g: [abs(r_[f"err_{g}"]) for r_ in sel]
                        for g in ("price", "delta", "gamma", "theta")
                    }
                    line += " | " + " ".join(
                        f"{g} max={max(v):.2e} med={float(np.median(v)):.2e}" for g, v in e.items()
                    )
                print(line)


if __name__ == "__main__":
    main()
