# ruff: noqa: E501  (study script: long result-dictionary lines are kept on one line each)
"""Phase 6 reproducible studies (SYNTHETIC ONLY; nothing here is market data).

    UV_SYSTEM_CERTS=1 uv run --no-sync python -I scripts/phase6/studies.py

Registers configs/phase6/EXP-6-SYN-00{1..5}.toml in artifacts/phase6/registry.jsonl
(git-ignored) before running, checks them unchanged afterwards, and writes
docs/phase6/data/*.json. QuantLib is used here as a reference only (never by amopt.pricing).
"""

from __future__ import annotations

import json
import math
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import QuantLib as ql  # noqa: E402

from amopt.calibration.deamericanize import deamericanize  # noqa: E402
from amopt.calibration.objectives import group_slices  # noqa: E402
from amopt.calibration.svi_fit import fit_raw_svi, fit_ssvi  # noqa: E402
from amopt.models.calibrate import (  # noqa: E402
    calibrate,
    iv_errors,
    make_quotes,
    model_from,
    synthetic_quotes,
)
from amopt.models.dynamics import Bates, Heston, Merton, merton_series_price  # noqa: E402
from amopt.models.fd1d import price_fd1d  # noqa: E402
from amopt.models.localvol import SSVILocalVol  # noqa: E402
from amopt.models.mc import (  # noqa: E402
    european_mc,
    simulate_heston,
    simulate_local_vol,
    simulate_merton,
)
from amopt.pricing.bsm import bsm_price  # noqa: E402
from amopt.pricing.contracts import MarketState, VanillaContract  # noqa: E402
from amopt.pricing.fd import FDConfig, FDEngine  # noqa: E402
from amopt.pricing.fourier import cos_price, gil_pelaez_price  # noqa: E402
from amopt.pricing.lsm import basis_laguerre, basis_poly2d, lsm_price  # noqa: E402
from amopt.validation.governance import Preregistration, Registry, canonical_sha256  # noqa: E402
from amopt.volsurface.interpolate import ExtrapolationError, SliceSurface  # noqa: E402
from amopt.volsurface.ssvi import SSVI  # noqa: E402

OUT = ROOT / "docs" / "phase6" / "data"
REG = ROOT / "artifacts" / "phase6" / "registry.jsonl"
S0, R, Q = 100.0, 0.03, 0.01
MER = Merton(0.15, 0.6, -0.12, 0.10)
HES = Heston(0.04, 1.5, 0.05, 0.5, -0.7)
BAT = Bates(HES, 0.5, -0.1, 0.12)
SSVI_TRUTH = SSVI(
    -0.6, "power_mod", 1.2, 0.4, 1.0, (0.1, 0.25, 0.5, 1.0), (0.004, 0.01, 0.021, 0.044)
)
LV = SSVILocalVol(SSVI_TRUTH, S0, R, Q)
TODAY = ql.Date(2, 1, 2025)
DC = ql.Actual365Fixed()


def cf_of(m: Any) -> Any:
    return lambda u, t: m.cf(u, t, R, Q)


def _v(res: Any) -> float:
    """The value of an OK numerical result; raises otherwise (audit finding 1: a study never
    consumes a failed price)."""
    if not res.ok:
        raise RuntimeError(
            f"numerical result not OK: {getattr(res, 'detail', '')}{getattr(res, 'reason', '')}"
        )
    return float(res.value)


def ql_price(model: Heston | Bates, K: float, days: int, *, american: bool, call: bool = False,
             fd_grid: tuple[int, int, int] = (400, 200, 100)) -> float:  # fmt: skip
    ql.Settings.instance().evaluationDate = TODAY
    rts = ql.YieldTermStructureHandle(ql.FlatForward(TODAY, R, DC, ql.Continuous))
    qts = ql.YieldTermStructureHandle(ql.FlatForward(TODAY, Q, DC, ql.Continuous))
    s0 = ql.QuoteHandle(ql.SimpleQuote(S0))
    h = model.heston if isinstance(model, Bates) else model
    ex = ql.AmericanExercise(TODAY, TODAY + days) if american else ql.EuropeanExercise(TODAY + days)
    o = ql.VanillaOption(ql.PlainVanillaPayoff(ql.Option.Call if call else ql.Option.Put, K), ex)
    if isinstance(model, Bates):
        m = ql.BatesModel(ql.BatesProcess(rts, qts, s0, h.v0, h.kappa, h.theta, h.xi, h.rho,
                                          model.lam, model.mu_j, model.delta))  # fmt: skip
        eng = ql.FdBatesVanillaEngine(m, *fd_grid) if american else ql.BatesEngine(m)
    else:
        m = ql.HestonModel(ql.HestonProcess(rts, qts, s0, h.v0, h.kappa, h.theta, h.xi, h.rho))
        eng = ql.FdHestonVanillaEngine(m, *fd_grid) if american else ql.AnalyticHestonEngine(m)
    o.setPricingEngine(eng)
    return float(o.NPV())


# ============================================================================ S1 European
def s1_european() -> dict[str, Any]:
    rows = []
    for name, m in (("merton", MER), ("heston", HES), ("bates", BAT)):
        for days in (18, 91, 365, 1825, 3650):
            T = days / 365.0
            for ks in (0.6, 0.8, 1.0, 1.2, 1.4):
                K = S0 * ks
                for call in (False, True):
                    c = cos_price(cf_of(m), S0, K, T, R, Q, is_call=call)
                    g = gil_pelaez_price(cf_of(m), S0, K, T, R, Q, is_call=call)
                    ref = (merton_series_price(m, S0, K, T, R, Q, call=call)[0]
                           if name == "merton" else ql_price(m, K, days, american=False, call=call))  # fmt: skip
                    rows.append({
                        "model": name, "T": T, "K_over_S": ks, "call": call, "cos": c.value,
                        "cos_error_estimate": c.error_estimate, "cos_ok": c.ok,
                        "gil_pelaez": g.value, "gp_ok": g.ok, "gp_detail": g.detail, "reference": ref,
                        "reference_kind": "merton_series" if name == "merton" else "quantlib_analytic",
                        "d_cos_gp": abs(c.value - g.value), "d_cos_ref": abs(c.value - ref),
                    })  # fmt: skip
    by = {}
    for nm in ("merton", "heston", "bates"):
        rs = [r for r in rows if r["model"] == nm]
        by[nm] = {"max_d_cos_gp": max(r["d_cos_gp"] for r in rs),
                  "max_d_cos_ref": max(r["d_cos_ref"] for r in rs),
                  "all_cos_ok": all(r["cos_ok"] for r in rs),
                  "all_gp_ok": all(r["gp_ok"] for r in rs), "n": len(rs)}  # fmt: skip
    return {"rows": rows, "summary": {
        "by_model": by,
        "H1_pass": all(v["max_d_cos_gp"] <= 1e-8 and v["all_cos_ok"] and v["all_gp_ok"]
                       for v in by.values()),
        "H2_pass": all(by[m]["max_d_cos_ref"] <= 1e-8 and by[m]["all_cos_ok"]
                       for m in ("heston", "bates")),
        "H3_merton_series_max": by["merton"]["max_d_cos_ref"],
    }}  # fmt: skip


# =================================================================================== S2 MC
def s2_mc() -> dict[str, Any]:
    rows = []
    for name, m in (("heston", HES), ("bates", BAT)):
        for K in (90.0, 100.0, 110.0):
            ref = _v(cos_price(cf_of(m), S0, K, 1.0, R, Q, is_call=False))
            for scheme in ("euler_ft", "qe"):
                for n in (1, 2, 4, 8, 16, 32):
                    t0 = time.perf_counter()
                    P = simulate_heston(m, S0, R, Q, np.array([0.0, 1.0]), 200_000, 1000 + n,
                                        steps_per_interval=n, scheme=scheme)  # fmt: skip
                    e = european_mc(P, K, R, call=False)
                    cv = european_mc(P, K, R, call=False, control_mean=S0 * math.exp(R - Q))
                    rows.append({
                        "model": name, "K": K, "scheme": scheme, "steps_per_year": n,
                        "reference_cos": ref, "estimate": e.value, "se": e.se,
                        "bias": e.value - ref, "bias_over_se": (e.value - ref) / e.se,
                        "cv_estimate": cv.value, "cv_se": cv.se,
                        "variance_reduction_factor": (e.se / cv.se) ** 2,
                        "runtime_s": time.perf_counter() - t0,
                    })  # fmt: skip
    qe4 = [r for r in rows if r["scheme"] == "qe" and r["steps_per_year"] >= 4]
    eu4 = [r for r in rows if r["scheme"] == "euler_ft" and r["steps_per_year"] == 4]
    return {"rows": rows, "summary": {
        "H1_pass": all(abs(r["bias_over_se"]) <= 3 for r in qe4),
        "H1_max_abs_z": max(abs(r["bias_over_se"]) for r in qe4),
        "H2_euler_4_steps_min_abs_z": min(abs(r["bias_over_se"]) for r in eu4),
        "median_variance_reduction_factor": statistics.median(
            r["variance_reduction_factor"] for r in rows),
    }}  # fmt: skip


# ============================================================================ S3 American
def _lsm(paths_tr: Any, paths_pr: Any, times: Any, K: float, *, v: bool) -> Any:
    return lsm_price(paths_tr.S, paths_pr.S, times, K, R, call=False,
                     train_v=paths_tr.v if v else None, price_v=paths_pr.v if v else None,
                     basis=basis_poly2d if v else basis_laguerre, price_antithetic=True)  # fmt: skip


def s3_american() -> dict[str, Any]:
    rows = []
    times = np.linspace(0.0, 1.0, 51)
    fd_bsm = FDEngine(FDConfig(space_steps=800, time_steps=800))
    for K in (90.0, 100.0, 110.0):
        sig = 0.25
        st = MarketState(S0, R, Q, sig)
        ref = _v(fd_bsm.price(VanillaContract.of("put", "american", K, 1.0), st))
        eu = float(bsm_price(S0, K, 1.0, R, Q, sig, is_call=False).price)
        bm = Merton(sig, 0.0, 0.0, 0.0)
        res = _lsm(
            simulate_merton(bm, S0, R, Q, times, 100_000, 31),
            simulate_merton(bm, S0, R, Q, times, 200_000, 32),
            times,
            K,
            v=False,
        )
        rows.append(("bsm", K, eu, ref, "phase1d_fd", res))
        jkw = {"sigma": MER.sigma, "lam": MER.lam, "mu_j": MER.mu_j, "delta": MER.delta}
        ref_m = _v(price_fd1d(S0, K, 1.0, R, Q, call=False, american=True, **jkw))  # type: ignore[arg-type]
        eu_m = merton_series_price(MER, S0, K, 1.0, R, Q, call=False)[0]
        res = _lsm(
            simulate_merton(MER, S0, R, Q, times, 100_000, 41),
            simulate_merton(MER, S0, R, Q, times, 200_000, 42),
            times,
            K,
            v=False,
        )
        rows.append(("merton", K, eu_m, ref_m, "own_fd1d_pide", res))
        for name, m in (("heston", HES), ("bates", BAT)):
            ref_h = ql_price(m, K, 365, american=True)
            eu_h = _v(cos_price(cf_of(m), S0, K, 1.0, R, Q, is_call=False))
            res = _lsm(simulate_heston(m, S0, R, Q, times, 100_000, 51, steps_per_interval=4),
                       simulate_heston(m, S0, R, Q, times, 200_000, 52, steps_per_interval=4),
                       times, K, v=True)  # fmt: skip
            rows.append((name, K, eu_h, ref_h, "quantlib_fd", res))
        ref_l = _v(
            price_fd1d(S0, K, 1.0, R, Q, call=False, american=True, sigma=LV.sigma, sigma_ref=0.3)
        )
        eu_l = _v(
            price_fd1d(S0, K, 1.0, R, Q, call=False, american=False, sigma=LV.sigma, sigma_ref=0.3)
        )
        res = _lsm(simulate_local_vol(LV.sigma, S0, R, Q, times, 100_000, 61, steps_per_interval=4),
                   simulate_local_vol(LV.sigma, S0, R, Q, times, 200_000, 62, steps_per_interval=4),
                   times, K, v=False)  # fmt: skip
        rows.append(("local_vol", K, eu_l, ref_l, "own_fd1d", res))
    out = []
    for name, K, eu, ref, kind, res in rows:
        eep = ref - eu
        out.append({
            "model": name, "K": K, "T": 1.0, "european": eu, "reference_american": ref,
            "reference_kind": kind, "lsm": res.value, "lsm_se": res.se, "lsm_in_sample": res.in_sample,
            "lsm_dates": res.n_dates, "eep_reference": eep,
            "eep_captured_share": (res.value - eu) / eep if eep > 1e-8 else None,
            "bracket_ok": bool(eu < res.value < ref + 3 * res.se),
        })  # fmt: skip
    # model dependence of the Phase 5 de-Americanization (constant sigma, FD engine)
    fd200 = FDEngine(FDConfig(space_steps=200, time_steps=200))
    dep = []
    for r in out:
        if r["model"] == "bsm":
            continue
        c = VanillaContract.of("put", "american", r["K"], 1.0)
        d = deamericanize(r["reference_american"], c, MarketState(S0, R, Q, 0.2), fd200)
        dep.append({"model": r["model"], "K": r["K"], "status": d.status,
                    "european_true": r["european"],
                    "european_equivalent": d.european_equivalent if d.ok else None,
                    "error": (d.european_equivalent - r["european"]) if d.ok else None,
                    "error_share_of_eep": ((d.european_equivalent - r["european"]) / r["eep_reference"]
                                           if d.ok and r["eep_reference"] > 1e-8 else None)})  # fmt: skip
    # LSM exercise-date count (Merton ATM): more dates is not automatically better
    dates_rows = []
    for nd in (10, 50, 200):
        tt = np.linspace(0.0, 1.0, nd + 1)
        res = _lsm(
            simulate_merton(MER, S0, R, Q, tt, 100_000, 71),
            simulate_merton(MER, S0, R, Q, tt, 200_000, 72),
            tt,
            100.0,
            v=False,
        )
        dates_rows.append({"dates": nd, "lsm": res.value, "se": res.se, "in_sample": res.in_sample})
    return {"rows": out, "deamericanization_model_dependence": dep, "lsm_dates_merton_atm": dates_rows,
            "summary": {"H1_pass": all(r["bracket_ok"] for r in out),
                        "eep_captured_share_range": [
                            min(r["eep_captured_share"] for r in out if r["eep_captured_share"] is not None),
                            max(r["eep_captured_share"] for r in out if r["eep_captured_share"] is not None)],
                        "deam_max_abs_error": max(abs(x["error"]) for x in dep if x["error"] is not None)}}  # fmt: skip


# ========================================================================== S4 calibration
STARTS = {
    "merton": [(0.2, 0.5, -0.05, 0.15), (0.12, 1.5, -0.2, 0.05)],
    "heston": [(0.03, 1.0, 0.04, 0.4, -0.5), (0.06, 3.0, 0.08, 0.8, -0.3)],
    "bates": [(0.04, 1.5, 0.05, 0.5, -0.6, 0.4, -0.08, 0.1)],
}
FIT_T = (0.1, 0.25, 0.5, 1.0, 2.0)
HELD_T = (0.75,)
K_GRID = np.linspace(-0.4, 0.3, 9)


def _iv_rmse(model: Any, pts: list[Any], truth_iv: list[float]) -> float:
    """Held-out IV RMSE; NaN if ANY price or inversion failed (audit finding 1: no nanmean)."""
    return iv_errors(model, pts, truth_iv, S0, R, Q).rmse


def s4_calibration() -> dict[str, Any]:
    truths = {"merton": MER, "heston": HES, "bates": BAT}
    fits_for = {"merton": ("merton", "heston"), "heston": ("merton", "heston", "bates"),
                "bates": ("heston", "bates")}  # fmt: skip
    rows = []
    for tname, tm in truths.items():

        def price(K: float, T: float, c: bool, tm: Any = tm) -> float:
            return _v(cos_price(cf_of(tm), S0, K, T, R, Q, is_call=c))

        for noise, seed in ((0.0, 0), (1.0, 1), (1.0, 2)):
            pts = synthetic_quotes(price, S0, R, Q, FIT_T, K_GRID, noise, seed)
            held = synthetic_quotes(price, S0, R, Q, HELD_T, K_GRID, 0.0, 99)
            held_truth = [p.iv_mid for p in held]
            half = statistics.median((p.iv_ask - p.iv_bid) / 2 for p in pts)
            qs = make_quotes(pts, S0, R, Q)
            for kind in fits_for[tname]:
                f = calibrate(kind, qs, S0, R, Q, starts=STARTS[kind])
                fm = model_from(kind, list(f.params.values()))
                rows.append({
                    "truth": tname, "model": kind, "noise": noise, "seed": seed,
                    "correct": kind == tname, "params": f.params, "success": f.success,
                    "message": f.message, "nfev": f.nfev, "runtime_s": f.runtime_s,
                    "in_sample_iv_rmse": f.iv_rmse, "median_half_spread": half,
                    "held_out_iv_rmse_vs_truth": _iv_rmse(fm, held, held_truth),
                    "condition_number": f.condition_number,
                    "max_abs_correlation": max((abs(v) for v in f.correlations.values()), default=None),
                    "correlations": f.correlations, "at_bound": f.at_bound,
                })  # fmt: skip
                print(
                    f"  s4 {tname}->{kind} noise={noise} seed={seed} {f.runtime_s:.0f}s", flush=True
                )
    correct1 = [r for r in rows if r["correct"] and r["noise"] == 1.0]
    correct_all = [r for r in rows if r["correct"]]

    def med(tname: str, kind: str, key: str) -> float:
        xs = [
            r[key] for r in rows if r["truth"] == tname and r["model"] == kind and r["noise"] == 1.0
        ]
        return float(statistics.median(xs))

    stability = {}
    for tname in truths:
        rs = [r for r in rows if r["truth"] == tname and r["correct"] and r["noise"] == 1.0]
        stability[tname] = {k: float(np.std([r["params"][k] for r in rs], ddof=1))
                            for k in rs[0]["params"]}  # fmt: skip
    return {"rows": rows, "summary": {
        "H1_pass": all(r["in_sample_iv_rmse"] < r["median_half_spread"] for r in correct1),
        "H2_pass": all(r["held_out_iv_rmse_vs_truth"] <= 2 * max(r["in_sample_iv_rmse"], 1e-4)
                       for r in correct_all),
        "incremental_bates_on_heston_truth": {
            "heston_heldout": med("heston", "heston", "held_out_iv_rmse_vs_truth"),
            "bates_heldout": med("heston", "bates", "held_out_iv_rmse_vs_truth")},
        "incremental_bates_on_bates_truth": {
            "heston_heldout": med("bates", "heston", "held_out_iv_rmse_vs_truth"),
            "bates_heldout": med("bates", "bates", "held_out_iv_rmse_vs_truth")},
        "parameter_sd_noise1_two_draws": stability,
    }}  # fmt: skip


HELD_T5 = (0.75, 1.5)
EXTRAP_T5 = (3.0,)
K_MID = 0.5 * (K_GRID[:-1] + K_GRID[1:])
MARGIN_REL, MARGIN_ABS, COST_MAX_S = 0.9, 0.001, 30.0


def _surface_predictors(pts: list[Any]) -> dict[str, Any]:
    """BSM benchmarks fitted to the quotes: flat vol, constrained SSVI, penalised SVI slices.
    Each returns a predictor (k, T) -> implied vol, or raises when the method is undefined."""
    w = np.array([1.0 / p.tol**2 for p in pts])
    flat = float(np.sum(w * np.array([p.iv_mid for p in pts])) / np.sum(w))
    slices = group_slices(pts)
    t0 = time.perf_counter()
    ss = fit_ssvi(slices, kind="power_mod", constrained=True)
    t_ssvi = time.perf_counter() - t0
    sv = ss.surface
    ts, th = [0.0, *sv.t], [0.0, *sv.theta]

    def theta_at(T: float) -> float:
        if ts[-1] >= T:
            return float(np.interp(T, ts, th))
        return th[-1] + (th[-1] - th[-2]) / (ts[-1] - ts[-2]) * (T - ts[-1])

    t0 = time.perf_counter()
    fits, prev = [], None
    for sl in slices:
        f = fit_raw_svi(sl, mode="penalised", previous=prev)
        fits.append(f)
        prev = f.wfun
    t_svi = time.perf_counter() - t0
    surf = SliceSurface(tuple(sl.T for sl in slices), tuple(f.wfun for f in fits),
                        (float(min(K_GRID) * math.sqrt(2 / 0.25)), float(max(K_GRID) * math.sqrt(2 / 0.25))))  # fmt: skip
    return {
        "bsm_flat": (lambda k, T: flat, 0.0, True, "weighted mean IV"),
        "bsm_ssvi": (lambda k, T: math.sqrt(float(sv.w_theta(np.array([k]), theta_at(T))[0]) / T),
                     t_ssvi, ss.success, ss.message),
        "bsm_svi": (lambda k, T: math.sqrt(float(surf.w(np.array([k]), T)[0]) / T), t_svi,
                    all(f.success for f in fits), "; ".join(f.message for f in fits)),
    }  # fmt: skip


def _bench_rmse(pred: Any, pts: list[Any], truth: list[float]) -> tuple[float, str]:
    e = []
    for p, tv in zip(pts, truth, strict=True):
        try:
            v = pred(p.k, p.T)
        except (ExtrapolationError, ValueError) as exc:
            return math.nan, f"undefined: {exc}"
        if not math.isfinite(v):
            return math.nan, "non-finite prediction"
        e.append(v - tv)
    a = np.array(e)
    return float(np.sqrt(np.mean(a * a))), ""


BENCHMARKS_OF = {"merton": ("bsm_flat", "bsm_ssvi", "bsm_svi"),
                 "heston": ("bsm_flat", "bsm_ssvi", "bsm_svi"),
                 "bates": ("heston", "merton", "bsm_ssvi", "bsm_svi")}  # fmt: skip


def _held_points(price: Any, Ts: tuple[float, ...], ks: Any) -> tuple[list[Any], list[float]]:
    pts = synthetic_quotes(price, S0, R, Q, Ts, ks, 0.0, 99)
    return pts, [p.iv_mid for p in pts]


def s5_heldout_baselines() -> dict[str, Any]:
    truths = {"merton": MER, "heston": HES, "bates": BAT}
    rows: list[dict[str, Any]] = []
    for tname, tm in truths.items():

        def price(K: float, T: float, c: bool, tm: Any = tm) -> float:
            res = cos_price(cf_of(tm), S0, K, T, R, Q, is_call=c)
            if not res.ok:
                raise RuntimeError(f"truth price failed: {res.detail}")
            return res.value

        held = {
            "expiries": _held_points(price, HELD_T5, K_GRID),
            "strikes": _held_points(price, FIT_T, K_MID),
            "extrapolation": _held_points(price, EXTRAP_T5, K_GRID),
        }
        for seed in (1, 2, 3):
            pts = synthetic_quotes(price, S0, R, Q, FIT_T, K_GRID, 1.0, seed)
            qs = make_quotes(pts, S0, R, Q)
            preds = _surface_predictors(pts)
            for name, (pred, cost, ok, msg) in preds.items():
                row = {
                    "truth": tname,
                    "seed": seed,
                    "method": name,
                    "kind": "bsm_surface",
                    "runtime_s": cost,
                    "success": bool(ok),
                    "message": msg,
                }
                for hk, (hp, ht) in held.items():
                    row[f"rmse_{hk}"], row[f"note_{hk}"] = _bench_rmse(pred, hp, ht)
                rows.append(row)
            for kind in ("merton", "heston", "bates"):
                f = calibrate(kind, qs, S0, R, Q, starts=STARTS[kind])
                fm = model_from(kind, list(f.params.values()))
                row = {
                    "truth": tname,
                    "seed": seed,
                    "method": kind,
                    "kind": "dynamic",
                    "runtime_s": f.runtime_s,
                    "success": f.success,
                    "message": f.message,
                    "in_sample_iv_rmse": f.iv_rmse,
                    "condition_number": f.condition_number,
                    "at_bound": f.at_bound,
                }
                for hk, (hp, ht) in held.items():
                    ie = iv_errors(fm, hp, ht, S0, R, Q)
                    row[f"rmse_{hk}"] = ie.rmse
                    row[f"note_{hk}"] = "; ".join(ie.failures[:2])
                rows.append(row)
            print(f"  s5 truth={tname} seed={seed}", flush=True)

    def med(truth: str, method: str, key: str) -> float:
        v = [r[key] for r in rows if r["truth"] == truth and r["method"] == method]
        return float(statistics.median(v)) if v and all(math.isfinite(x) for x in v) else math.nan

    def outcome(a: float, b: float) -> str:
        if not (math.isfinite(a) and math.isfinite(b)):
            return "undefined"
        if a <= MARGIN_REL * b and b - a >= MARGIN_ABS:
            return "better"
        if b <= MARGIN_REL * a and a - b >= MARGIN_ABS:
            return "worse"
        return "tie"

    pairs = []
    for model, benches in BENCHMARKS_OF.items():
        for tname in truths:
            for b in benches:
                pairs.append({
                    "model": model, "benchmark": b, "truth": tname, "own_truth": tname == model,
                    "expiries_model": med(tname, model, "rmse_expiries"),
                    "expiries_benchmark": med(tname, b, "rmse_expiries"),
                    "strikes_model": med(tname, model, "rmse_strikes"),
                    "strikes_benchmark": med(tname, b, "rmse_strikes"),
                    "H1_expiries": outcome(med(tname, model, "rmse_expiries"), med(tname, b, "rmse_expiries")),
                    "H2_strikes": outcome(med(tname, model, "rmse_strikes"), med(tname, b, "rmse_strikes")),
                    "H3_extrapolation": outcome(med(tname, model, "rmse_extrapolation"), med(tname, b, "rmse_extrapolation")),
                })  # fmt: skip
    promoted = {}
    for model, benches in BENCHMARKS_OF.items():
        cost = statistics.median(r["runtime_s"] for r in rows if r["method"] == model)
        other = [t for t in truths if t != model]
        ok_any = any(
            all(
                next(
                    p
                    for p in pairs
                    if p["model"] == model and p["benchmark"] == b and p["truth"] == t
                )["H1_expiries"]
                == "better"
                and next(
                    p
                    for p in pairs
                    if p["model"] == model and p["benchmark"] == b and p["truth"] == t
                )["H2_strikes"]
                != "worse"
                for b in benches
            )
            for t in other
        )
        promoted[model] = {"promoted": bool(ok_any and cost <= COST_MAX_S), "median_runtime_s": cost,
                           "rule": "better on held-out expiries than EVERY benchmark on at least one other-model truth, not worse on held-out strikes, median cost <= 30 s"}  # fmt: skip
    failures = sum(1 for r in rows if not r["success"])
    return {"rows": rows, "pairs": pairs,
            "summary": {"promotion": promoted, "fits_not_successful": failures, "n_fits": len(rows),
                        "margin": {"relative": MARGIN_REL, "absolute_vol": MARGIN_ABS}}}  # fmt: skip


def main() -> None:
    regs = [
        Preregistration.from_toml(p)
        for p in sorted((ROOT / "configs" / "phase6").glob("EXP-*.toml"))
    ]
    reg = Registry(REG)
    for p in regs:
        if any(e["experiment_id"] == p.experiment_id for e in reg.verify()):
            reg.check_unchanged(p)
        else:
            reg.register(p)
    OUT.mkdir(parents=True, exist_ok=True)
    timing: dict[str, float] = {}
    results: dict[str, Any] = {}
    for name, fn in (("s1_european", s1_european), ("s2_mc", s2_mc),
                     ("s3_american", s3_american), ("s4_calibration", s4_calibration),
                     ("s5_heldout_baselines", s5_heldout_baselines)):  # fmt: skip
        t0 = time.perf_counter()
        results[name] = fn()
        timing[name] = round(time.perf_counter() - t0, 1)
        print(name, timing[name], "s", flush=True)
    for p in regs:
        reg.check_unchanged(p)
    meta = {"SYNTHETIC": "every number here comes from simulated data; none is market data",
            "registrations": {p.experiment_id: p.sha256 for p in regs}, "timing_s": timing,
            "python": sys.version.split()[0], "numpy": np.__version__,
            "quantlib": ql.__version__, "fingerprints": {}}  # fmt: skip
    for name, res in results.items():
        (OUT / f"{name}.json").write_text(json.dumps({**res, "meta_ref": "meta.json"}, indent=1,
                                                     sort_keys=True, default=str) + "\n")  # fmt: skip
        meta["fingerprints"][name] = canonical_sha256(
            json.loads(json.dumps(res["summary"], default=str))
        )
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    for p in regs:
        reg.log("results", p.experiment_id, {"fingerprints": meta["fingerprints"]})


if __name__ == "__main__":
    main()
