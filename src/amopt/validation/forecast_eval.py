"""Walk-forward evaluation of the Phase 7 forecasting methods (SYNTHETIC markets first).

Protocol (Phase 2V; registered in configs/phase7 before any run):

* folds: :func:`amopt.validation.splits.walk_forward` (expanding window, initial 250 days, test
  blocks of 21 days, embargo = horizon, the last 250 days a SEALED holdout that is never an
  origin or a target). Parameters are fitted on data up to ``fit_cutoff`` = the last training
  origin + h (every training window ends before the test block minus the embargo); the state at
  an origin t is the information up to t;
* targets: every contract quoted two-sided at t with a computable implied volatility and an
  expiry after t + h, evaluated at the mid of its two-sided quote at t + h. A target is scored
  only if EVERY method available in the fold forecast it (identical observations); selection on
  the target being quoted is reported;
* losses: CRPS of the predictive sample (energy form) and absolute / squared errors of the
  predictive mean, each divided by the target's half-spread (scale-free, conditioning-aware);
  dollar errors by underlying; central 80% and 95% interval coverage; the share of point
  forecasts inside [bid, ask]; strata: exercise style, moneyness, maturity, ex-dividend inside
  the horizon;
* inference: date-level aggregation (:func:`amopt.validation.inference.date_level`), then the
  Diebold-Mariano test with the rectangular kernel at lag h - 1 (Phase 2V-D policy), two-sided,
  and Holm across each registration's primary family;
* leakage: L1 (future deleted) and L2 (future perturbed) reruns must reproduce the forecasts
  bit for bit; an L6-type check refits on data truncated at the fit cutoff and compares the
  fitted diagnostics; the holdout boundary is asserted.

Prices are SYNTHETIC (``PriceProvenance.SYNTHETIC``); European values computed for American
contracts (early-exercise premiums under matched inputs) are SYNTHETIC COUNTERFACTUALS and are
reported separately from every observed-style price.
"""

from __future__ import annotations

import math
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from amopt.forecasting.engine import (
    ContractSpec,
    DayObs,
    History,
    TableCache,
    dividend_schedule,
    observe,
    reprice,
)
from amopt.forecasting.measures import require_p
from amopt.forecasting.methods import METHODS, Method, build_panel, make_methods
from amopt.models.fd1d import FD1DConfig, price_fd1d
from amopt.validation.inference import date_level, dm_test, holm
from amopt.validation.metrics import crps_sample
from amopt.validation.splits import SplitConfig, walk_forward
from amopt.validation.synthetic_market import SyntheticMarket

__all__ = ["EvalConfig", "evaluate", "observe_all"]

F64 = NDArray[np.float64]


@dataclass(frozen=True)
class EvalConfig:
    horizon: int
    n_draws: int = 200
    initial_window: int = 250
    test_size: int = 21
    origin_step: int = 1
    seed: int = 20261223
    methods: tuple[str, ...] = METHODS
    leakage_origins: int = 2


def observe_all(mk: SyntheticMarket, tables: TableCache, last: int) -> dict[int, DayObs]:
    """Observations of days 0..last, each from information up to that day only."""
    return {d: observe(History(mk, d), d, tables) for d in range(last + 1)}


def _bucket_m(x: float) -> str:
    return "otm_far" if abs(x) > 1.0 else "near" if abs(x) > 0.35 else "atm"


def _bucket_t(days: int) -> str:
    return "<=10d" if days <= 10 else "11-25d" if days <= 25 else ">25d"


def _forecast_origin(
    mk: SyntheticMarket,
    obs: Mapping[int, DayObs],
    tables: TableCache,
    fitted: Mapping[str, Method],
    t: int,
    H: int,
    n: int,
    seed: int,
) -> tuple[list[dict[str, Any]], dict[str, F64], Counter[str]]:
    """Every method's predictive samples for every target at origin t."""
    h = History(mk, t)
    o = obs[t]
    tgt: list[tuple[ContractSpec, float, int]] = []
    for i, cid in enumerate(o.cids):
        c = mk.contracts[int(cid)]
        if c.expiry > t + H and o.bid[i] > 0 and math.isfinite(o.iv[i]):
            tgt.append((c, float(o.iv[i]), i))
    specs = [(c, iv) for c, iv, _ in tgt]
    tau2 = np.array([(c.expiry - t - H) * mk.dt for c, _, _ in tgt])
    out: dict[str, F64] = {}
    fails: Counter[str] = Counter()
    out["persistence"] = np.array([[o.mid[i]] for _, _, i in tgt])

    def obs_at(d: int) -> DayObs:
        if d > t:
            raise RuntimeError("lookahead in obs_at")
        return obs[d]

    for name, m in fitted.items():
        rng = np.random.default_rng([seed, H, t])  # identical streams for every method
        try:
            dr = m.draw(h, t, obs_at, specs, tau2, n, rng)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as e:
            fails[f"{name}:{type(e).__name__}"] += 1
            continue
        fails[f"{name}:numerical"] += dr.numerical_failures
        P = np.empty((len(tgt), n))
        for k, (c, _, _) in enumerate(tgt):
            tb = None
            if c.american:
                sch = dividend_schedule(h, c.underlying, t, t + H, c.expiry)
                tb = tables.get(c, t + H, mk.dt, mk.yield_of(c.underlying), sch)
            P[k], cl = reprice(c, t + H, dr.spot[c.underlying], dr.iv[k], mk, tb)
            fails[f"{name}:table_clamped"] += cl
        out[name] = P
    meta = []
    for c, _iv, _i in tgt:
        S = o.spot[c.underlying]
        T = (c.expiry - t) * mk.dt
        exdiv = c.american and any(t < e <= t + H for e in mk.ex_calendar(c.underlying))
        meta.append(
            {
                "cid": c.cid,
                "u": c.underlying,
                "style": "american" if c.american else "european",
                "call": c.call,
                "m": math.log(c.strike / S) / math.sqrt(T),
                "tau_days": c.expiry - t,
                "exdiv_in_horizon": bool(exdiv),
            }
        )
    return meta, out, fails


def _fit_all(
    mk: SyntheticMarket, obs: Mapping[int, DayObs], names: Sequence[str], cut: int, H: int
) -> tuple[dict[str, Method], dict[str, str], dict[str, dict[str, Any]], dict[str, float]]:
    h = History(mk, cut)
    panel = build_panel(h, obs, cut)
    fitted, failed, diag, cost = {}, {}, {}, {}
    for name, m in make_methods(names).items():
        require_p(m, "forecasting method")
        t0 = time.perf_counter()
        try:
            m.fit(h, panel, H)
            fitted[name] = m
            diag[name] = dict(m.diagnostics)
        except (ValueError, np.linalg.LinAlgError) as e:
            failed[name] = str(e)[:160]
        cost[name] = time.perf_counter() - t0
    return fitted, failed, diag, cost


def evaluate(
    mk: SyntheticMarket,
    tables: TableCache,
    obs: Mapping[int, DayObs],
    cfg: EvalConfig,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    H = cfg.horizon
    hold = mk.n_days - mk.holdout_start
    sc = SplitConfig(
        horizon=H,
        initial_window=cfg.initial_window,
        test_size=cfg.test_size,
        embargo=H,
        holdout=hold,
    )
    folds = walk_forward(mk.n_days, sc)
    rows: list[dict[str, Any]] = []
    fit_fail: Counter[str] = Counter()
    fail: Counter[str] = Counter()
    cost: dict[str, float] = defaultdict(float)
    diag_last: dict[str, Any] = {}
    max_target = -1
    excluded_unquoted = 0
    for f in folds:
        cut = max(f.train) + H
        assert cut < f.test[0] - f.embargo + H  # the training windows end before the embargo
        fitted, failed, diag, c_fit = _fit_all(mk, obs, cfg.methods, cut, H)
        for kf, vf in failed.items():
            fit_fail[f"{kf}: {vf[:80]}"] += 1
        for kc, vc in c_fit.items():
            cost[f"{kc}:fit_s"] += vc
        diag_last = diag
        for t in f.test[:: cfg.origin_step]:
            if t + H >= mk.holdout_start:
                raise AssertionError("a target entered the holdout")
            t0 = time.perf_counter()
            meta, P, fl = _forecast_origin(mk, obs, tables, fitted, t, H, cfg.n_draws, cfg.seed)
            cost["forecast_s"] += time.perf_counter() - t0
            fail.update(fl)
            ot = obs[t + H]
            pos = {int(c): i for i, c in enumerate(ot.cids)}
            for ti, mm in enumerate(meta):
                j = pos.get(mm["cid"])
                if j is None or not ot.bid[j] > 0:
                    excluded_unquoted += 1
                    continue
                y, b, a = float(ot.mid[j]), float(ot.bid[j]), float(ot.ask[j])
                half = max(0.5 * (a - b), 0.005)
                rec = dict(mm, t=t, y=y, bid=b, ask=a, half=half, available=sorted(P))
                for name, X in P.items():
                    x = X[ti]
                    if not np.all(np.isfinite(x)):
                        continue
                    pt = float(np.mean(x))
                    rec[name] = {
                        "crps": float(crps_sample(x[None, :], np.array([y]))[0]) / half,
                        "ae": abs(pt - y) / half,
                        "se": ((pt - y) / half) ** 2,
                        "e_dollar": pt - y,
                        "inside": b <= pt <= a,
                        "c80": bool(np.quantile(x, 0.1) <= y <= np.quantile(x, 0.9)),
                        "c95": bool(np.quantile(x, 0.025) <= y <= np.quantile(x, 0.975)),
                    }
                rows.append(rec)
                max_target = max(max_target, t + H)
        if progress:
            progress(
                f"  h={H} fold {f.index}: origins {len(f.test[:: cfg.origin_step])}, "
                f"rows {len(rows)}, fitted {sorted(fitted)}"
            )
    assert max_target < mk.holdout_start - H or max_target < mk.holdout_start
    return {
        "rows": rows,
        "fit_failures": dict(fit_fail),
        "numerical": dict(fail),
        "cost_s": dict(cost),
        "fit_diagnostics_last_fold": diag_last,
        "excluded_target_not_quoted": excluded_unquoted,
        "folds": len(folds),
        "max_target_day": max_target,
        "holdout_start": mk.holdout_start,
    }


# ------------------------------------------------------------------------------ summaries
def summarize(res: Mapping[str, Any], methods: Sequence[str]) -> dict[str, Any]:
    """Per-method metrics on the COMMON targets (every listed method forecast them), overall
    and by stratum."""
    rows = [r for r in res["rows"] if all(m in r for m in methods)]
    out: dict[str, Any] = {
        "n_targets": len(rows),
        "n_targets_all": len(res["rows"]),
        "methods": list(methods),
    }

    def agg(rs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        d = {}
        for m in methods:
            v = [r[m] for r in rs]
            if not v:
                continue
            d[m] = {
                "crps_hs": float(np.mean([x["crps"] for x in v])),
                "mae_hs": float(np.mean([x["ae"] for x in v])),
                "rmse_hs": float(math.sqrt(np.mean([x["se"] for x in v]))),
                "inside_bid_ask": float(np.mean([x["inside"] for x in v])),
                "coverage80": float(np.mean([x["c80"] for x in v])),
                "coverage95": float(np.mean([x["c95"] for x in v])),
                "n": len(v),
            }
        return d

    out["overall"] = agg(rows)
    strata: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in rows:
        strata[f"style={r['style']}"].append(r)
        strata[f"moneyness={_bucket_m(r['m'])}"].append(r)
        strata[f"maturity={_bucket_t(r['tau_days'])}"].append(r)
        if r["style"] == "american":
            strata[f"american_exdiv_in_horizon={r['exdiv_in_horizon']}"].append(r)
            strata[f"american_{'call' if r['call'] else 'put'}"].append(r)
    out["strata"] = {k: agg(v) for k, v in sorted(strata.items())}
    dollar: dict[str, dict[str, dict[str, float]]] = {}
    for u in sorted({r["u"] for r in rows}):
        ru = [r for r in rows if r["u"] == u]
        dollar[u] = {
            m: {
                "mae": float(np.mean([abs(r[m]["e_dollar"]) for r in ru])),
                "rmse": float(math.sqrt(np.mean([r[m]["e_dollar"] ** 2 for r in ru]))),
            }
            for m in methods
        }
    out["dollar_by_underlying"] = dollar
    return out


def dm_family(
    res: Mapping[str, Any],
    pairs: Sequence[tuple[str, str]],
    H: int,
    loss: str = "crps",
    origin_step: int = 1,
) -> list[dict[str, Any]]:
    """DM tests of candidate minus benchmark on date-level losses (matched rows only).

    With origins every ``origin_step`` days, targets of horizon H overlap for
    ceil(H / step) - 1 neighbouring origins, so the test's horizon is ceil(H / step) in
    origin units: the registered rule (lag >= h - 1 trading days) expressed in steps."""
    h_eff = math.ceil(H / origin_step)
    out = []
    for cand, bench in pairs:
        rs = [r for r in res["rows"] if cand in r and bench in r]
        if len(rs) < 30:
            out.append(
                {
                    "candidate": cand,
                    "benchmark": bench,
                    "n_dates": 0,
                    "p": math.nan,
                    "note": "too few matched targets",
                }
            )
            continue
        d = np.array([r[cand][loss] - r[bench][loss] for r in rs])
        dates, dl = date_level(
            np.array([r["t"] for r in rs]), d, np.array([0 if r["u"] == "IDX" else 1 for r in rs])
        )
        if dates.size < h_eff + 10:
            out.append(
                {
                    "candidate": cand,
                    "benchmark": bench,
                    "n_dates": int(dates.size),
                    "p": math.nan,
                    "note": "too few dates for the HAC lag",
                }
            )
            continue
        tr = dm_test(dl, horizon=h_eff)
        out.append(
            {
                "candidate": cand,
                "benchmark": bench,
                "n_dates": int(dates.size),
                "mean_diff": tr.mean,
                "stat": tr.stat,
                "p": tr.p_value,
                "lag": tr.lag,
                "kernel": tr.kernel,
                "fallback": tr.fallback,
                "origin_step": origin_step,
                "n_targets": len(rs),
            }
        )
    return out


def holm_adjust(tests: list[dict[str, Any]], alpha: float = 0.05) -> None:
    ok = [i for i, x in enumerate(tests) if math.isfinite(x["p"])]
    if not ok:
        return
    rej, adj = holm([tests[i]["p"] for i in ok], alpha)
    for i, r_, a in zip(ok, rej, adj, strict=True):
        tests[i]["p_holm"] = a
        tests[i]["reject_holm"] = r_


# ------------------------------------------------------------------- early-exercise premium
def eep_study(
    mk: SyntheticMarket, obs: Mapping[int, DayObs], days: Sequence[int]
) -> dict[str, Any]:
    """Early-exercise premium under MATCHED inputs: the American and the European value of the
    same contract at the same implied volatility, spot, rate and dividend schedule, BOTH by the
    same 1D FD (so no pricing-method difference enters the premium). The European value of a
    listed American contract is a synthetic counterfactual. Also reported: the American mid
    minus the FD American value (the repricing-table error of the synthetic market)."""
    cfg = FD1DConfig(nx=201, nt=80)
    by: dict[str, list[float]] = defaultdict(list)
    table_err: list[float] = []
    fails = 0
    for d in days:
        o = obs[d]
        h = History(mk, d)
        for i, cid in enumerate(o.cids):
            c = mk.contracts[int(cid)]
            if not (o.bid[i] > 0 and math.isfinite(o.iv[i])):
                continue
            S = o.spot[c.underlying]
            T = (c.expiry - d) * mk.dt
            sch = dividend_schedule(h, c.underlying, d, d, c.expiry)
            kw: dict[str, Any] = {
                "call": c.call,
                "sigma": float(o.iv[i]),
                "dividends": sch,
                "cfg": cfg,
            }
            am = price_fd1d(S, c.strike, T, mk.rate, mk.yield_of(c.underlying), american=True, **kw)
            eu = price_fd1d(
                S, c.strike, T, mk.rate, mk.yield_of(c.underlying), american=False, **kw
            )
            if not (am.ok and eu.ok):
                fails += 1
                continue
            half = max(0.5 * (o.ask[i] - o.bid[i]), 0.005)
            if c.american:
                table_err.append(float(o.mid[i] - am.value) / half)
            key = (
                f"{c.underlying}|{'listed american' if c.american else 'listed european'}|"
                f"{'call' if c.call else 'put'}|"
                f"{_bucket_m(math.log(c.strike / S) / math.sqrt(T))}|"
                f"div_before_expiry={bool(sch)}"
            )
            by[key].append(float(am.value - eu.value) / half)
    return {
        "premium_in_half_spreads": {
            k: {"n": len(v), "median": float(np.median(v)), "p90": float(np.quantile(v, 0.9))}
            for k, v in sorted(by.items())
        },
        "table_error_in_half_spreads": {
            "median_abs": float(np.median(np.abs(table_err))) if table_err else None,
            "p90_abs": float(np.quantile(np.abs(table_err), 0.9)) if table_err else None,
        },
        "fd_failures": fails,
        "provenance": "both legs FD at matched inputs; the European leg of a listed "
        "American contract (and the American leg of a listed European one) "
        "is a synthetic counterfactual",
    }


# ------------------------------------------------------------------------------- leakage
def same_forecast(a: F64, b: F64) -> bool:
    """Bit-for-bit equality of two forecast arrays, NaN positions included. (Until the Phase 7
    run this used plain ``np.array_equal``, under which NaN != NaN: identical forecasts that
    contain a non-finite draw were reported as a leak. Diagnosed in
    docs/phase7/leakage-diagnosis.md.)"""
    return a.shape == b.shape and bool(np.array_equal(a, b, equal_nan=True))


def _same_diag(a: Any, b: Any) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same_diag(a[k], b[k]) for k in a)
    if isinstance(a, list | tuple) and isinstance(b, list | tuple):
        return len(a) == len(b) and all(_same_diag(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return bool(a == b)


def leakage_checks(
    mk: SyntheticMarket,
    tables: TableCache,
    obs: Mapping[int, DayObs],
    cfg: EvalConfig,
    origins: Sequence[int],
) -> dict[str, Any]:
    """L1/L2: forecasts at t from the full, truncated and perturbed markets are identical;
    L6: a refit on data truncated at the fit cutoff reproduces the fitted diagnostics."""
    H = cfg.horizon
    res: dict[str, Any] = {}
    for t in origins:
        cut = t - H - 21
        fitted, _, diag, _ = _fit_all(mk, obs, cfg.methods, cut, H)
        _, base, _ = _forecast_origin(mk, obs, tables, fitted, t, H, 50, cfg.seed)
        checks = {}
        for label, alt in (
            ("L1_truncated", mk.truncated(t)),
            ("L2_perturbed", mk.perturbed(t, 99)),
        ):
            o2 = observe_all(alt, tables, t)
            f2, _, _, _ = _fit_all(alt, o2, cfg.methods, cut, H)
            _, P2, _ = _forecast_origin(alt, o2, tables, f2, t, H, 50, cfg.seed)
            checks[label] = all(k in P2 and same_forecast(v, P2[k]) for k, v in base.items())
        alt6 = mk.truncated(cut)
        o6 = {d: obs[d] for d in range(cut + 1)}
        _, _, diag6, _ = _fit_all(alt6, o6, cfg.methods, cut, H)
        checks["L6_fit_on_training_only"] = _same_diag(diag6, diag)
        res[str(t)] = checks
    res["all_pass"] = all(all(v.values()) for k, v in res.items() if isinstance(v, dict))
    return res
