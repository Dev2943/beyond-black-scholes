"""Phase 5 reproducible studies (SYNTHETIC ONLY; nothing here is market data).

    UV_SYSTEM_CERTS=1 uv run --no-sync python -I scripts/phase5/studies.py [--quick]

Registers configs/phase5/EXP-5-SYN-00{1,2,3}.toml in artifacts/phase5/registry.jsonl
(git-ignored) before any study runs, checks them unchanged afterwards, and writes
docs/phase5/data/*.json plus docs/phase5/studies.md. Studies:

S1  American IV: round trip, engine-error propagation, bid-ask intervals, identifiability.
S2  De-Americanization (hypothesis H-ARCH-1): correct specification, one-at-a-time sensitivity
    (dividends, maturity, moneyness, rate, volatility, engine), and misspecification by
    deterministic time-varying volatility with equal total variance.
S3  Calibration: flat / quadratic / raw SVI free / raw SVI penalised / SSVI free / SSVI
    constrained on an SSVI truth and a Merton jump-diffusion truth; noise levels, parameter
    stability, butterfly and calendar arbitrage before and after, runtime and failures.
S4  Held out: odd strikes, the T = 0.5 expiry via Lemma 5.1, sparse and illiquid quotes.
S5  European vs American surfaces: an SPX-like European surface built directly, an SPY-like
    American surface built by de-Americanizing OTM quotes, the silent-European-substitution
    bias it avoids, and the European no-op control.

"Engine error" in EXP-5-SYN-001 H2 is |FD200 - FD400| for the American price plus the same
for the European twin, both at the generating sigma.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.calibration.deamericanize import (  # noqa: E402
    black_forward,
    black_iv_on_forward,
    deamericanize,
)
from amopt.calibration.objectives import CalPoint, SliceData, fit_metrics  # noqa: E402
from amopt.calibration.svi_fit import (  # noqa: E402
    FitResult,
    fit_flat,
    fit_quadratic,
    fit_raw_svi,
    fit_ssvi,
)
from amopt.pricing.american_iv import american_implied_vol  # noqa: E402
from amopt.pricing.approx.baw import BAWEngine  # noqa: E402
from amopt.pricing.contracts import (  # noqa: E402
    CashDividend,
    ExerciseStyle,
    MarketState,
    VanillaContract,
)
from amopt.pricing.engines import BSMEngine  # noqa: E402
from amopt.pricing.fd import FDConfig, FDEngine  # noqa: E402
from amopt.pricing.iv import implied_vol  # noqa: E402
from amopt.pricing.lattice.crr import CRRConfig, CRREngine  # noqa: E402
from amopt.pricing.lattice.lr import LRConfig, LREngine  # noqa: E402
from amopt.validation.american_truth import effective_vol, variance_time_tree  # noqa: E402
from amopt.validation.governance import (  # noqa: E402
    Preregistration,
    Registry,
    canonical_sha256,
)
from amopt.validation.synthetic_surfaces import Merton  # noqa: E402
from amopt.volsurface.arbitrage import butterfly_grid, crossedness  # noqa: E402
from amopt.volsurface.interpolate import SliceSurface  # noqa: E402
from amopt.volsurface.snapshot import SliceRecord, SurfaceSnapshot  # noqa: E402
from amopt.volsurface.ssvi import SSVI  # noqa: E402

OUT = ROOT / "docs" / "phase5" / "data"
REG = ROOT / "artifacts" / "phase5" / "registry.jsonl"
FD200 = FDEngine(FDConfig(space_steps=200, time_steps=200))
FD400 = FDEngine(FDConfig(space_steps=400, time_steps=400))
S0, R0 = 100.0, 0.04
TRUE_SSVI = SSVI(
    -0.6, "power_mod", 1.2, 0.4, 1.0, (0.1, 0.25, 0.5, 1.0), (0.004, 0.01, 0.021, 0.044)
)
MERTON = Merton()
TS = TRUE_SSVI.t
Wfun = Callable[[np.ndarray], np.ndarray]


def _ok(x: float) -> float | None:
    return float(x) if math.isfinite(x) else None


def _med(xs: list[float]) -> float:
    return float(statistics.median(xs)) if xs else math.nan


# =========================================================================== S1 American IV
def s1_american_iv(quick: bool) -> dict[str, Any]:
    rows = []
    Ts = (0.1, 0.5) if quick else (0.1, 0.5, 1.0)
    moneys = (0.8, 1.0, 1.2) if quick else (0.8, 0.9, 1.0, 1.1, 1.2)
    for T in Ts:
        for div in ("none", "cash"):
            divs = (CashDividend(T / 2, 1.0),) if div == "cash" else ()
            for sig in (0.15, 0.3):
                st = MarketState(S0, R0, 0.0, sig, cash_dividends=divs)
                for m in moneys:
                    for right in ("put", "call"):
                        c = VanillaContract.of(right, "american", S0 * m, T)
                        p_true = FD400.price(c, st).value
                        own = american_implied_vol(FD200.price(c, st).value, c, st, FD200)
                        spread = max(0.02, 0.02 * p_true)
                        r = american_implied_vol(
                            p_true,
                            c,
                            st,
                            FD200,
                            bid=max(p_true - spread / 2, 0.0),
                            ask=p_true + spread / 2,
                            error_engine=FD400,
                        )
                        iv_err = r.iv - sig if r.ok else math.nan
                        rows.append(
                            {
                                "T": T,
                                "dividend": div,
                                "sigma": sig,
                                "K_over_S": m,
                                "right": right,
                                "price": p_true,
                                "status": r.status.value,
                                "roundtrip_status": own.status.value,
                                "roundtrip_err": _ok(abs(own.iv - sig)) if own.ok else None,
                                "iv_err_vs_fd400_truth": _ok(iv_err),
                                "sigma_engine_uncertainty": _ok(r.sigma_engine_uncertainty),
                                "covered": (
                                    bool(abs(iv_err) <= 2 * r.sigma_engine_uncertainty + 1e-6)
                                    if r.ok
                                    else None
                                ),
                                "interval_width": (
                                    _ok(r.interval[1] - r.interval[0]) if r.interval else None
                                ),
                                "interval_kinds": (
                                    [k.value for k in r.interval_kinds]
                                    if r.interval_kinds
                                    else None
                                ),
                                "identifiable_interval": r.identifiable_interval,
                                "vega": _ok(r.vega),
                                "evals": r.function_evals,
                            }
                        )
    rt = [x["roundtrip_err"] for x in rows if x["roundtrip_err"] is not None]
    cov = [x["covered"] for x in rows if x["covered"] is not None]
    return {
        "rows": rows,
        "summary": {
            "n": len(rows),
            "status_counts": dict(Counter(x["status"] for x in rows)),
            "roundtrip_status_counts": dict(Counter(x["roundtrip_status"] for x in rows)),
            "roundtrip_max_err": max(rt) if rt else None,
            "H1_pass": bool(rt) and max(rt) <= 1e-6,
            "engine_uncertainty_coverage_2x": (sum(cov) / len(cov)) if cov else None,
            "median_evals": _med([float(x["evals"]) for x in rows]),
        },
    }


# ====================================================================== S2 de-Americanization
def _deam_case(
    c: VanillaContract,
    st: MarketState,
    engine: Any,
    eu_engine: Any | None,
    truth: Any,
) -> dict[str, Any]:
    sig = st.volatility
    p_obs = truth.price(c, st).value
    eu = replace(c, exercise=ExerciseStyle.EUROPEAN)
    p_eu_true = truth.price(eu, st).value
    d = deamericanize(p_obs, c, st, engine, european_engine=eu_engine)
    eng_err = abs(FD200.price(c, st).value - FD400.price(c, st).value) + abs(
        FD200.price(eu, st).value - FD400.price(eu, st).value
    )
    F, D = black_forward(st, c.maturity)
    # Black IV of the true European price on the exact dividend-adjusted forward
    black_true = black_iv_on_forward(p_eu_true, F, D, c.strike, c.maturity, c.is_call)
    ee_err = d.european_equivalent - p_eu_true if d.ok else math.nan
    return {
        "status": d.status,
        "engine": d.engine,
        "observed_american": p_obs,
        "sigma_true": sig,
        "sigma_american_iv": _ok(d.sigma_american),
        "european_true": p_eu_true,
        "european_equivalent": _ok(d.european_equivalent),
        "ee_error": _ok(ee_err),
        "eep_model": _ok(d.eep_model),
        "eep_true": p_obs - p_eu_true,
        "engine_error_bound": eng_err,
        "within_H2": (bool(abs(ee_err) <= 3 * eng_err + 1e-3) if d.ok else None),
        "black_iv": _ok(d.black_iv),
        "black_iv_true_european": _ok(black_true),
        "black_iv_err": _ok(d.black_iv - black_true) if d.ok else None,
        "k": _ok(d.k),
    }


def s2_deamericanization(quick: bool) -> dict[str, Any]:
    base = {"right": "put", "m": 1.05, "T": 0.5, "r": R0, "sigma": 0.25, "div": "none"}
    divs = {
        "none": ((), 0.0),
        "yield_2pct": ((), 0.02),
        "cash_1": ((1.0,), 0.0),
        "cash_2": ((2.0,), 0.0),
    }
    factors: dict[str, list[Any]] = {
        "div": list(divs),
        "T": [0.1, 0.25, 0.5, 1.0] if not quick else [0.1, 1.0],
        "m": [0.8, 0.9, 1.0, 1.05, 1.1, 1.2] if not quick else [0.9, 1.1],
        "r": [0.0, 0.04, 0.08],
        "sigma": [0.15, 0.25, 0.5],
        "right": ["put", "call"],
    }

    def build(cfg: dict[str, Any]) -> tuple[VanillaContract, MarketState]:
        amts, q = divs[cfg["div"]]
        cd = tuple(CashDividend(cfg["T"] / 2, a) for a in amts)
        st = MarketState(S0, cfg["r"], q, cfg["sigma"], cash_dividends=cd)
        return VanillaContract.of(cfg["right"], "american", S0 * cfg["m"], cfg["T"]), st

    correct = []
    seen = set()
    for f, vals in factors.items():
        for v in vals:
            cfg = {**base, f: v}
            key = tuple(sorted(cfg.items()))
            if key in seen:
                continue
            seen.add(key)
            c, st = build(cfg)
            if cfg["right"] == "call" and cfg["div"] == "none" and cfg["r"] >= 0:
                note = "no early exercise for a call without dividends (EEP = 0)"
            else:
                note = ""
            row = _deam_case(c, st, FD200, None, FD400)
            correct.append({"varied": f, "value": v, **cfg, **row, "note": note})
    # engine choice (no cash dividends: LR and BAW do not support them)
    engines: list[tuple[str, Any, Any | None]] = [
        ("fd200", FD200, None),
        ("lr801", LREngine(LRConfig(steps=801)), None),
        ("crr1000", CRREngine(CRRConfig(steps=1000)), None),
        ("baw+bsm_twin", BAWEngine(), BSMEngine()),
    ]
    engine_rows = []
    for m in (0.9, 1.05, 1.2):
        for T in (0.25, 1.0):
            cfg = {**base, "m": m, "T": T, "div": "yield_2pct"}
            c, st = build(cfg)
            for name, e, twin in engines:
                row = _deam_case(c, st, e, twin, FD400)
                engine_rows.append({"engine_choice": name, "m": m, "T": T, **row})
    # misspecification: deterministic sigma(t), equal total variance, truth by variance-time tree
    mis = []
    paths: dict[str, Callable[[float], float]] = {
        "flat_0.25": lambda t: 0.25,
        "rising_0.15_to_0.35": lambda t: 0.15 + 0.2 * t,
        "falling_0.35_to_0.15": lambda t: 0.35 - 0.2 * t,
    }
    n_tree = 1000 if quick else 2000
    for name, sfun in paths.items():
        for K in (90.0, 100.0, 110.0):
            T = 1.0
            sig_eff = effective_vol(sfun, T)
            am = variance_time_tree(S0, K, T, R0, 0.0, sfun, call=False, american=True, n=n_tree)
            eu = variance_time_tree(S0, K, T, R0, 0.0, sfun, call=False, american=False, n=n_tree)
            c = VanillaContract.of("put", "american", K, T)
            st = MarketState(S0, R0, 0.0, sig_eff)
            d = deamericanize(am, c, st, FD200, error_engine=FD400)
            err = d.european_equivalent - eu if d.ok else math.nan
            mis.append(
                {
                    "sigma_path": name,
                    "K": K,
                    "T": T,
                    "sigma_effective": sig_eff,
                    "american_true": am,
                    "european_true": eu,
                    "eep_true": am - eu,
                    "status": d.status,
                    "american_iv": _ok(d.sigma_american),
                    "european_equivalent": _ok(d.european_equivalent),
                    "ee_error": _ok(err),
                    "ee_error_share_of_eep": _ok(err / (am - eu)) if am - eu > 1e-9 else None,
                }
            )
    ok_c = [x for x in correct if x["within_H2"] is not None]
    return {
        "correct_specification": correct,
        "engine_choice": engine_rows,
        "misspecification": mis,
        "summary": {
            "n_correct": len(correct),
            "status_counts": dict(Counter(x["status"] for x in correct)),
            "H2_pass": bool(ok_c) and all(x["within_H2"] for x in ok_c),
            "H2_max_ratio": max(
                abs(x["ee_error"]) / (3 * x["engine_error_bound"] + 1e-3) for x in ok_c
            )
            if ok_c
            else None,
            "H3_max_share": max(
                (abs(x["ee_error_share_of_eep"]) for x in mis if x["ee_error_share_of_eep"]),
                default=None,
            ),
        },
    }


# ============================================================================ S3/S4 surfaces
def merton_iv(K: np.ndarray, T: float, call_mask: np.ndarray) -> np.ndarray:
    out = np.empty(len(K))
    for i, (k, c) in enumerate(zip(K, call_mask, strict=True)):
        p = float(MERTON.price(S0, np.array([k]), T, R0, 0.0, call=bool(c))[0])
        r = implied_vol(p, S0, float(k), T, R0, 0.0, is_call=bool(c))
        out[i] = r.iv if r.ok else math.nan
    return out


def truth_iv(truth: str, i: int, k: np.ndarray) -> np.ndarray:
    T = TS[i]
    if truth == "ssvi":
        return np.asarray(np.sqrt(TRUE_SSVI.w(k, i) / T))
    F = S0 * math.exp(R0 * T)
    return merton_iv(F * np.exp(k), T, k > 0)


def make_slices(
    truth: str,
    noise: float,
    seed: int,
    *,
    n: int = 15,
    wing_spread_mult: float = 1.0,
    outlier_share: float = 0.0,
) -> tuple[list[SliceData], list[np.ndarray]]:
    rng = np.random.default_rng(seed)
    out, ks = [], []
    for i, T in enumerate(TS):
        k = np.linspace(-0.4, 0.3, n) * math.sqrt(T / 0.25)
        iv = truth_iv(truth, i, k)
        half = (0.002 + 0.004 * np.abs(k)) * np.where(np.abs(k) > 0.15, wing_spread_mult, 1.0)
        mid = iv + rng.uniform(-1, 1, len(k)) * half * noise
        if outlier_share:
            hit = rng.random(len(k)) < outlier_share
            mid = mid + hit * rng.choice([-3.0, 3.0], len(k)) * half
        F, D = S0 * math.exp(R0 * T), math.exp(-R0 * T)
        pts = tuple(
            CalPoint(T, float(a), float(m), float(m - h), float(m + h), F, D, bool(a > 0))
            for a, m, h in zip(k, mid, half, strict=True)
        )
        out.append(SliceData(T, pts))
        ks.append(k)
    return out, ks


def truth_rmse(truth: str, i: int, wfun: Wfun, k_lo: float, k_hi: float) -> float:
    kk = np.linspace(k_lo, k_hi, 41)
    iv_t = truth_iv(truth, i, kk)
    iv_m = np.sqrt(np.maximum(wfun(kk), 0.0) / TS[i])
    return float(np.sqrt(np.nanmean((iv_m - iv_t) ** 2)))


def slice_fits(s: SliceData, prev: Wfun | None) -> dict[str, FitResult]:
    return {
        "flat": fit_flat(s),
        "quadratic": fit_quadratic(s),
        "svi_free": fit_raw_svi(s, mode="free"),
        "svi_penalised": fit_raw_svi(s, mode="penalised", previous=prev),
    }


def s3_calibration(quick: bool) -> dict[str, Any]:
    draws = 2 if quick else 5
    rows: list[dict[str, Any]] = []
    ssvi_rows: list[dict[str, Any]] = []
    for truth in ("ssvi", "merton"):
        for noise in (0.0, 1.0, 2.0):
            for seed in range(1 if noise == 0 else draws):
                slices, _ = make_slices(truth, noise, seed)
                prev: Wfun | None = None
                fits_by_slice = []
                for i, s in enumerate(slices):
                    fits = slice_fits(s, prev)
                    prev = fits["svi_penalised"].wfun
                    fits_by_slice.append(fits)
                    for name, f in fits.items():
                        m = fit_metrics(s.points, f.wfun(s.k))
                        bf = butterfly_grid(f.wfun, -1.5, 1.5, 3001)
                        rows.append(
                            {
                                "truth": truth,
                                "noise": noise,
                                "seed": seed,
                                "T": s.T,
                                "method": name,
                                "success": f.success,
                                "runtime_s": f.runtime_s,
                                "iv_rmse": m["iv_rmse"],
                                "inside_bid_ask": m["inside_bid_ask"],
                                "truth_rmse": truth_rmse(truth, i, f.wfun, s.k[0], s.k[-1]),
                                "butterfly_violations": bf.violations,
                                "params": f.params,
                            }
                        )
                for name in ("svi_free", "svi_penalised"):
                    cr = [
                        crossedness(fits_by_slice[i][name].wfun, fits_by_slice[i + 1][name].wfun)
                        for i in range(len(slices) - 1)
                    ]
                    rows.append(
                        {
                            "truth": truth,
                            "noise": noise,
                            "seed": seed,
                            "method": name,
                            "calendar_crossedness_max": max(cr),
                        }
                    )
                for constrained in (False, True):
                    f = fit_ssvi(slices, kind="power_mod", constrained=constrained, seed=seed)
                    per = []
                    for i, s in enumerate(slices):
                        wf = f.wfun(i)
                        per.append(
                            {
                                "T": s.T,
                                "iv_rmse": fit_metrics(s.points, wf(s.k))["iv_rmse"],
                                "truth_rmse": truth_rmse(truth, i, wf, s.k[0], s.k[-1]),
                                "butterfly_violations": butterfly_grid(
                                    wf, -1.5, 1.5, 3001
                                ).violations,
                            }
                        )
                    sv = f.surface
                    ssvi_rows.append(
                        {
                            "truth": truth,
                            "noise": noise,
                            "seed": seed,
                            "method": "ssvi_constrained" if constrained else "ssvi_free",
                            "success": f.success,
                            "runtime_s": f.runtime_s,
                            "guarantee_free": f.guarantee_free,
                            "guarantee_reason": f.guarantee_reason,
                            "rho": sv.rho,
                            "eta": sv.eta,
                            "gamma": sv.gamma,
                            "theta": list(sv.theta),
                            "calendar_monotone": sv.calendar_monotone,
                            "slices": per,
                        }
                    )
    return {"slice_rows": rows, "ssvi_rows": ssvi_rows, "summary": summarise_s3(rows, ssvi_rows)}


def summarise_s3(rows: list[dict[str, Any]], ssvi_rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"by_truth_noise_method": [], "parameter_stability": []}
    fit_rows = [r for r in rows if "iv_rmse" in r]
    keys = sorted({(r["truth"], r["noise"], r["method"]) for r in fit_rows})
    for t, n, m in keys:
        rs = [r for r in fit_rows if (r["truth"], r["noise"], r["method"]) == (t, n, m)]
        cal = [
            r["calendar_crossedness_max"]
            for r in rows
            if "calendar_crossedness_max" in r
            and (r["truth"], r["noise"], r["method"]) == (t, n, m)
        ]
        out["by_truth_noise_method"].append(
            {
                "truth": t,
                "noise": n,
                "method": m,
                "fits": len(rs),
                "median_iv_rmse": _med([r["iv_rmse"] for r in rs]),
                "median_truth_rmse": _med([r["truth_rmse"] for r in rs]),
                "median_inside_bid_ask": _med([r["inside_bid_ask"] for r in rs]),
                "fits_with_butterfly_violations": sum(r["butterfly_violations"] > 0 for r in rs),
                "failures": sum(not r["success"] for r in rs),
                "median_runtime_s": _med([r["runtime_s"] for r in rs]),
                "max_runtime_s": max(r["runtime_s"] for r in rs),
                "max_calendar_crossedness": max(cal) if cal else None,
            }
        )
    for t, n, m in sorted({(r["truth"], r["noise"], r["method"]) for r in ssvi_rows}):
        rs = [r for r in ssvi_rows if (r["truth"], r["noise"], r["method"]) == (t, n, m)]
        sl = [s for r in rs for s in r["slices"]]
        out["by_truth_noise_method"].append(
            {
                "truth": t,
                "noise": n,
                "method": m,
                "fits": len(rs),
                "median_iv_rmse": _med([s["iv_rmse"] for s in sl]),
                "median_truth_rmse": _med([s["truth_rmse"] for s in sl]),
                "fits_with_butterfly_violations": sum(
                    any(s["butterfly_violations"] for s in r["slices"]) for r in rs
                ),
                "guarantee_free_share": sum(r["guarantee_free"] for r in rs) / len(rs),
                "failures": sum(not r["success"] for r in rs),
                "median_runtime_s": _med([r["runtime_s"] for r in rs]),
                "max_runtime_s": max(r["runtime_s"] for r in rs),
            }
        )
        if len(rs) > 1:
            out["parameter_stability"].append(
                {
                    "truth": t,
                    "noise": n,
                    "method": m,
                    **{
                        f"sd_{p}": float(np.std([r[p] for r in rs], ddof=1))
                        for p in ("rho", "eta", "gamma")
                    },
                    **{
                        f"mean_{p}": float(np.mean([r[p] for r in rs]))
                        for p in ("rho", "eta", "gamma")
                    },
                }
            )
    for t, n in sorted(
        {(r["truth"], r["noise"]) for r in fit_rows if r["method"] == "svi_penalised"}
    ):
        rs = [
            r for r in fit_rows if (r["truth"], r["noise"], r["method"]) == (t, n, "svi_penalised")
        ]
        seeds = {r["seed"] for r in rs}
        if len(seeds) > 1:
            for T in TS:
                ps = [r["params"] for r in rs if r["T"] == T]
                out["parameter_stability"].append(
                    {
                        "truth": t,
                        "noise": n,
                        "method": "svi_penalised",
                        "T": T,
                        **{
                            f"sd_{p}": float(np.std([x[p] for x in ps], ddof=1))
                            for p in ("a", "b", "rho", "m", "sigma")
                        },
                    }
                )
    tab = {(x["truth"], x["noise"], x["method"]): x for x in out["by_truth_noise_method"]}
    out["H1_pass"] = all(
        tab[(t, n, "svi_penalised")]["median_iv_rmse"] < tab[(t, n, "quadratic")]["median_iv_rmse"]
        for t, n, m in tab
        if m == "quadratic"
    )
    out["H2_pass"] = all(
        tab[k]["fits_with_butterfly_violations"] == 0
        for k in tab
        if k[2] in ("svi_penalised", "ssvi_constrained")
    )
    return out


def s4_held_out(quick: bool) -> dict[str, Any]:
    draws = 2 if quick else 5
    strike_rows = []
    expiry_rows = []
    stress_rows = []
    for truth in ("ssvi", "merton"):
        for seed in range(draws):
            slices, _ = make_slices(truth, 1.0, seed, n=21)
            for i, s in enumerate(slices):
                train = SliceData(s.T, s.points[::2])
                held = s.points[1::2]
                kh = np.array([p.k for p in held])
                iv_t = truth_iv(truth, i, kh)
                for name, f in (
                    ("flat", fit_flat(train)),
                    ("quadratic", fit_quadratic(train)),
                    ("svi_penalised", fit_raw_svi(train, mode="penalised")),
                ):
                    iv_m = np.sqrt(np.maximum(f.wfun(kh), 0) / s.T)
                    strike_rows.append(
                        {
                            "truth": truth,
                            "seed": seed,
                            "T": s.T,
                            "method": name,
                            "heldout_rmse_vs_truth": float(np.sqrt(np.mean((iv_m - iv_t) ** 2))),
                            "heldout_quote_rmse": fit_metrics(held, f.wfun(kh))["iv_rmse"],
                        }
                    )
            # held-out expiry T = 0.5 (index 2)
            keep = [0, 1, 3]
            pen = []
            prev: Wfun | None = None
            for i in keep:
                f = fit_raw_svi(slices[i], mode="penalised", previous=prev)
                prev = f.wfun
                pen.append(f)
            k_all = np.concatenate([slices[i].k for i in keep])
            surf = SliceSurface(
                tuple(TS[i] for i in keep),
                tuple(f.wfun for f in pen),
                (float(k_all.min()), float(k_all.max())),
            )
            ss = fit_ssvi([slices[i] for i in keep], kind="power_mod", constrained=True, seed=seed)
            surf_ssvi = SliceSurface(
                tuple(TS[i] for i in keep),
                tuple(ss.wfun(j) for j in range(3)),
                (float(k_all.min()), float(k_all.max())),
            )
            held_s = slices[2]
            iv_t = truth_iv(truth, 2, held_s.k)
            ins = [
                fit_metrics(slices[i].points, f.wfun(slices[i].k))["iv_rmse"]
                for i, f in zip(keep, pen, strict=True)
            ]

            def exact(i: int, truth: str = truth) -> Wfun:
                return lambda kk: truth_iv(truth, i, kk) ** 2 * TS[i]

            surf_exact = SliceSurface(
                tuple(TS[i] for i in keep),
                tuple(exact(i) for i in keep),
                (float(k_all.min()), float(k_all.max())),
            )
            # SSVI's own maturity interpolation: theta(t) linear in t between fitted thetas
            # (nondecreasing, so Theorem 4.1's calendar condition carries over).
            th_half = float(np.interp(0.5, [TS[i] for i in keep], ss.surface.theta))
            kh = held_s.k
            methods: list[tuple[str, np.ndarray]] = [
                ("exact_truth_slices+lemma5.1", surf_exact.w(kh, 0.5)),
                ("svi_penalised+lemma5.1", surf.w(kh, 0.5)),
                ("ssvi_constrained+lemma5.1", surf_ssvi.w(kh, 0.5)),
                ("ssvi_constrained+theta_interp", ss.surface.w_theta(kh, th_half)),
            ]
            for name, w_half in methods:
                iv_m = np.sqrt(w_half / 0.5)
                expiry_rows.append(
                    {
                        "truth": truth,
                        "seed": seed,
                        "method": name,
                        "heldout_expiry_rmse_vs_truth": float(np.sqrt(np.mean((iv_m - iv_t) ** 2))),
                        "heldout_expiry_max_abs_vs_truth": float(np.max(np.abs(iv_m - iv_t))),
                        "in_sample_rmse_median": _med(ins),
                    }
                )
            # sparse and illiquid
            for case, kw in (
                ("sparse_5", {"n": 5}),
                ("sparse_7", {"n": 7}),
                ("base_15", {"n": 15}),
                (
                    "illiquid_wings_x5_outliers_10pct",
                    {"n": 15, "wing_spread_mult": 5.0, "outlier_share": 0.1},
                ),
            ):
                sl, _ = make_slices(truth, 1.0, 100 + seed, **kw)  # type: ignore[arg-type]
                for i, s in enumerate(sl):
                    for name, f in (
                        ("quadratic", fit_quadratic(s)),
                        ("svi_free", fit_raw_svi(s, mode="free")),
                        ("svi_penalised", fit_raw_svi(s, mode="penalised")),
                    ):
                        stress_rows.append(
                            {
                                "truth": truth,
                                "seed": seed,
                                "case": case,
                                "T": s.T,
                                "method": name,
                                "success": f.success,
                                "truth_rmse": truth_rmse(truth, i, f.wfun, s.k[0], s.k[-1]),
                                "wing_rmse": truth_rmse(truth, i, f.wfun, s.k[-1], s.k[-1] + 0.25),
                                "butterfly_violations": butterfly_grid(
                                    f.wfun, -1.5, 1.5, 3001
                                ).violations,
                                "runtime_s": f.runtime_s,
                            }
                        )

    def agg(rows: list[dict[str, Any]], keys: tuple[str, ...], val: str) -> list[dict[str, Any]]:
        out = []
        for key in sorted({tuple(r[k] for k in keys) for r in rows}):
            rs = [r for r in rows if tuple(r[k] for k in keys) == key]
            out.append(
                {
                    **dict(zip(keys, key, strict=True)),
                    f"median_{val}": _med([r[val] for r in rs]),
                    "n": len(rs),
                }
            )
        return out

    strike_sum = agg(strike_rows, ("truth", "method"), "heldout_rmse_vs_truth")
    tab = {(x["truth"], x["method"]): x["median_heldout_rmse_vs_truth"] for x in strike_sum}
    stress_sum = []
    for key in sorted({(r["truth"], r["case"], r["method"]) for r in stress_rows}):
        rs = [r for r in stress_rows if (r["truth"], r["case"], r["method"]) == key]
        stress_sum.append(
            {
                "truth": key[0],
                "case": key[1],
                "method": key[2],
                "median_truth_rmse": _med([r["truth_rmse"] for r in rs]),
                "median_wing_rmse": _med([r["wing_rmse"] for r in rs]),
                "fits_with_butterfly_violations": sum(r["butterfly_violations"] > 0 for r in rs),
                "failures": sum(not r["success"] for r in rs),
                "n": len(rs),
            }
        )
    exp_sum = []
    for key in sorted({(r["truth"], r["method"]) for r in expiry_rows}):
        rs = [r for r in expiry_rows if (r["truth"], r["method"]) == key]
        med_h = _med([r["heldout_expiry_rmse_vs_truth"] for r in rs])
        med_i = _med([r["in_sample_rmse_median"] for r in rs])
        exp_sum.append(
            {
                "truth": key[0],
                "method": key[1],
                "median_heldout_expiry_rmse": med_h,
                "median_in_sample_rmse": med_i,
                "within_2x": bool(med_h <= 2 * med_i),
            }
        )
    return {
        "strike_rows": strike_rows,
        "expiry_rows": expiry_rows,
        "stress_rows": stress_rows,
        "summary": {
            "held_out_strikes": strike_sum,
            "held_out_expiry": exp_sum,
            "sparse_illiquid": stress_sum,
            "H1_pass": all(
                tab[(t, "svi_penalised")] < tab[(t, "quadratic")] for t in ("ssvi", "merton")
            ),
        },
    }


# ========================================================== S5 European vs American surfaces
def s5_styles(quick: bool) -> dict[str, Any]:
    n = 9 if quick else 13
    Ts = TS[1:] if quick else TS
    div_time, div_amt = 0.2, 1.5  # SPY-like discrete dividend
    eu_rows, am_rows = [], []
    eu_slices, am_slices = [], []
    for T in Ts:
        i = TS.index(T)
        F = S0 * math.exp(R0 * T)
        k = np.linspace(-0.35, 0.25, n) * math.sqrt(T / 0.25)
        K = F * np.exp(k)
        call = k > 0
        iv_t = merton_iv(K, T, call)
        # European (SPX-like, direct): Merton prices, inverted with the European formula
        pts = []
        for kk, Ki, c, ivt in zip(k, K, call, iv_t, strict=True):
            p = float(MERTON.price(S0, np.array([Ki]), T, R0, 0.0, call=bool(c))[0])
            r = implied_vol(p, S0, float(Ki), T, R0, 0.0, is_call=bool(c))
            pts.append(
                CalPoint(
                    T, float(kk), r.iv, r.iv - 0.002, r.iv + 0.002, F, math.exp(-R0 * T), bool(c)
                )
            )
            eu_rows.append({"T": T, "k": float(kk), "iv_direct": r.iv, "iv_truth": float(ivt)})
        eu_slices.append(SliceData(T, tuple(pts)))
        # American (SPY-like): sticky-strike construction with a discrete dividend
        cd = (CashDividend(div_time, div_amt),) if div_time < T else ()
        apts = []
        for Ki, c, ivt in zip(K, call, iv_t, strict=True):
            st = MarketState(S0, R0, 0.0, float(ivt), cash_dividends=cd)
            for right in ("call", "put"):
                ctr = VanillaContract.of(right, "american", float(Ki), T)
                p_am = FD400.price(ctr, st).value
                otm = (right == "call") == bool(c)
                d = deamericanize(p_am, ctr, st, FD200, error_engine=FD400)
                eu_true = FD400.price(replace(ctr, exercise=ExerciseStyle.EUROPEAN), st).value
                Fd, Dd = black_forward(st, T)
                bl_true = black_iv_on_forward(eu_true, Fd, Dd, float(Ki), T, right == "call")
                # Two silent substitutions the pipeline refuses, kept apart: (a) BSM on spot
                # with the dividend ignored; (b) Black on the correct forward, i.e. only the
                # early-exercise premium is ignored.
                naive = implied_vol(p_am, S0, float(Ki), T, R0, 0.0, is_call=right == "call")
                naive_fwd = black_iv_on_forward(p_am, Fd, Dd, float(Ki), T, right == "call")
                am_rows.append(
                    {
                        "T": T,
                        "K": float(Ki),
                        "right": right,
                        "otm": otm,
                        "status": d.status,
                        "black_iv_deam": _ok(d.black_iv),
                        "black_iv_true_european": _ok(bl_true),
                        "deam_err": _ok(d.black_iv - bl_true) if d.ok else None,
                        "naive_european_iv_ignoring_exercise_and_dividend": (
                            _ok(naive.iv) if naive.ok else None
                        ),
                        "naive_err": _ok(naive.iv - bl_true) if naive.ok else None,
                        "naive_forward_err": _ok(naive_fwd - bl_true),
                        "eep_model": _ok(d.eep_model),
                    }
                )
                if otm and d.ok:
                    apts.append(
                        CalPoint(
                            T,
                            d.k,
                            d.black_iv,
                            d.black_iv - 0.002,
                            d.black_iv + 0.002,
                            Fd,
                            Dd,
                            right == "call",
                            engine_iv=(
                                d.american_iv.sigma_engine_uncertainty if d.american_iv else 0.0
                            ),
                            price_kind="deamericanized",
                        )
                    )
        am_slices.append(SliceData(T, tuple(sorted(apts, key=lambda p: p.k))))
        del i

    def snapshot(
        style: str, slices: list[SliceData], treatment: str, root: str, settle: str
    ) -> SurfaceSnapshot:
        recs = []
        prev: Wfun | None = None
        cr = []
        for s in slices:
            f = fit_raw_svi(s, mode="penalised", previous=prev)
            if prev is not None:
                cr.append(crossedness(prev, f.wfun))
            prev = f.wfun
            recs.append(
                SliceRecord(
                    s.T,
                    s.points[0].forward,
                    s.points[0].discount,
                    f.method,
                    f.params,
                    (float(s.k[0]), float(s.k[-1])),
                    len(s.points),
                    butterfly_grid(f.wfun, -1.5, 1.5, 3001).violations,
                    fit_metrics(s.points, f.wfun(s.k))["iv_rmse"],
                )
            )
        return SurfaceSnapshot(
            "SYNTH", root, settle, style, "synthetic", "synthetic", "amopt", treatment,
            tuple(recs), max(cr) if cr else 0.0,
            notes=("SYNTHETIC: Merton truth; not market data",),
        )  # fmt: skip

    eu_snap = snapshot("european", eu_slices, "none", "SPX-like", "AM")
    am_snap = snapshot("american", am_slices, "deamericanized:" + FD200.name, "SPY-like", "n/a")
    # European no-op control: the American inverter refuses European contracts
    try:
        american_implied_vol(
            5.0,
            VanillaContract.of("put", "european", 100.0, 0.5),
            MarketState(S0, R0, 0.0, 0.2),
            FD200,
        )
        control = "FAILED: a European contract was accepted by the American inverter"
    except ValueError:
        control = "ok: European quotes are refused by american_implied_vol and built directly"

    def errs(rows: list[dict[str, Any]], key: str, otm: bool | None) -> dict[str, float | None]:
        xs = [abs(r[key]) for r in rows if r[key] is not None and (otm is None or r["otm"] == otm)]
        return {"median_abs": _med(xs), "max_abs": max(xs) if xs else None, "n": len(xs)}

    return {
        "european_rows": eu_rows,
        "american_rows": am_rows,
        "snapshots": [eu_snap.to_dict(), am_snap.to_dict()],
        "summary": {
            "american_deam_err_otm": errs(am_rows, "deam_err", True),
            "american_deam_err_itm": errs(am_rows, "deam_err", False),
            "naive_substitution_err_otm": errs(am_rows, "naive_err", True),
            "naive_substitution_err_itm": errs(am_rows, "naive_err", False),
            "naive_forward_err_otm": errs(am_rows, "naive_forward_err", True),
            "naive_forward_err_itm": errs(am_rows, "naive_forward_err", False),
            "status_counts": dict(Counter(r["status"] for r in am_rows)),
            "european_control": control,
            "snapshot_rmse": {
                "european": [s.iv_rmse for s in eu_snap.slices],
                "american_deamericanized": [s.iv_rmse for s in am_snap.slices],
            },
        },
    }


# ===================================================================================== main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="smaller grids (smoke run)")
    args = ap.parse_args()
    regs = [
        Preregistration.from_toml(p)
        for p in sorted((ROOT / "configs" / "phase5").glob("EXP-*.toml"))
    ]
    reg = Registry(REG)
    for p in regs:
        if any(e["experiment_id"] == p.experiment_id for e in reg.verify()):
            reg.check_unchanged(p)  # registered on an earlier run: must be unchanged
        else:
            reg.register(p)
    OUT.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}
    timing = {}
    for name, fn in (
        ("s1_american_iv", s1_american_iv),
        ("s2_deamericanization", s2_deamericanization),
        ("s3_calibration", s3_calibration),
        ("s4_held_out", s4_held_out),
        ("s5_styles", s5_styles),
    ):
        t0 = time.perf_counter()
        results[name] = fn(args.quick)
        timing[name] = round(time.perf_counter() - t0, 1)
        print(name, timing[name], "s", flush=True)
    for p in regs:
        reg.check_unchanged(p)
    meta = {
        "SYNTHETIC": "every number here comes from simulated data; none is market data",
        "quick": args.quick,
        "registrations": {p.experiment_id: p.sha256 for p in regs},
        "timing_s": timing,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
    }
    for name, res in results.items():
        res["meta"] = meta
        txt = json.dumps(res, indent=1, sort_keys=True, default=str)
        (OUT / f"{name}.json").write_text(txt + "\n", encoding="utf-8")
        meta.setdefault("fingerprints", {})[name] = canonical_sha256(
            json.loads(json.dumps(res["summary"], default=str))
        )
    (OUT / "meta.json").write_text(
        json.dumps(meta, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    for p in regs:
        reg.log("results", p.experiment_id, {"fingerprints": meta["fingerprints"]})


if __name__ == "__main__":
    main()
