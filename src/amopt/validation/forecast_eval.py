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

Corrections after the external review of PR #10 (protocol v2, used by EXP-7-SYN-R2-*; the
earlier registered runs are reproduced at their own commits, see docs/phase7/review-pr10.md):

* the universe is fixed before any method runs: every contract quoted two-sided at t with an
  expiry after t + h whose target is quoted two-sided at t + h. A method's own inputs (for
  example frozen IV's own implied volatility) never remove a target; every method gets a
  STATUS for every target (genuine, fallback, missing_input, numerical, abstain, error,
  not_fitted), and availability is reported per method;
* performance is reported on each method's own genuine forecasts, with fallbacks separately,
  on the common sample (every method genuine) and on matched pairs (the DM tests use the
  targets on which BOTH methods are genuine); a fallback is never evidence for the model;
* persistence is reported as a point forecast; ``persistence_dist`` adds a probabilistic
  persistence benchmark whose uncertainty comes only from training data (h-day changes of
  training mids, in half-spreads, by style, moneyness and maturity);
* point losses (absolute error of the median, squared error of the mean) are reported
  separately from probabilistic ones (CRPS, PIT, interval coverage at 50/80/95%);
* a test that cannot be computed stays in its Holm family with p = 1;
* the leakage checks compare method sets, fit failures, target identities, per-target
  statuses, failure counts, forecast values (NaN-aware) and a fingerprint of every fitted
  state; a method that fails in both runs makes the check UNTESTABLE, not a pass.

Prices are SYNTHETIC (``PriceProvenance.SYNTHETIC``); European values computed for American
contracts (early-exercise premiums under matched inputs) are SYNTHETIC COUNTERFACTUALS and are
reported separately from every observed-style price.
"""

from __future__ import annotations

import hashlib
import math
import pickle
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from amopt.core.hashing import canonical_sha256
from amopt.forecasting.arch_g import make_g_methods
from amopt.forecasting.arch_ml import ML_METHODS, make_ml_methods
from amopt.forecasting.engine import (
    ContractSpec,
    DayObs,
    History,
    LookaheadError,
    TableCache,
    dividend_schedule,
    observe,
    rate_at,
    reprice,
    years,
)
from amopt.forecasting.measures import require_p
from amopt.forecasting.methods import (
    ERROR,
    FALLBACK,
    GENUINE,
    NOT_FITTED,
    NUMERICAL,
    STATUS_NAMES,
    Method,
    build_panel,
    make_methods,
)
from amopt.models.fd1d import FD1DConfig, price_fd1d
from amopt.validation.inference import date_level, dm_test, holm
from amopt.validation.metrics import crps_sample
from amopt.validation.ml_audit import ml_fold_audit
from amopt.validation.splits import Fold, SplitConfig, walk_forward
from amopt.validation.synthetic_market import SyntheticMarket

__all__ = [
    "METHODS_V2",
    "POINT_METHODS",
    "EvalConfig",
    "evaluate",
    "holdout_walk_forward",
    "observe_all",
]

F64 = NDArray[np.float64]


#: protocol v2 methods (sticky_delta is omitted: it equals sticky_moneyness in this
#: parametrisation, docs/phase7/verification-report.md §4.1)
METHODS_V2 = (
    "persistence",
    "persistence_dist",
    "frozen_iv",
    "sticky_strike",
    "sticky_moneyness",
    "historical_joint",
    "garch",
    "pca",
    "var",
    "har_rv",
)
#: methods whose forecast is a point (no predictive distribution): excluded from the
#: probabilistic tables, compared on point losses only
POINT_METHODS = ("persistence",)
MethodFactory = Callable[[Sequence[str]], dict[str, Method]]


@dataclass(frozen=True)
class EvalConfig:
    horizon: int
    n_draws: int = 200
    initial_window: int = 250
    test_size: int = 21
    origin_step: int = 1
    seed: int = 20261223
    methods: tuple[str, ...] = METHODS_V2
    leakage_origins: int = 2
    window_policy: str = "returns_only"
    #: Phase 10B: the first origin of the final holdout. None (development): folds end before
    #: the market's holdout. Set: test blocks run from this origin to the end of the sample
    #: (the market then holds the holdout's whole history and its ``holdout_start`` is the
    #: sample end), each fold refitted on information before its block only.
    first_origin: int | None = None


def observe_all(
    mk: SyntheticMarket,
    tables: TableCache,
    last: int,
    *,
    workers: int = 1,
    progress: Callable[[str], None] | None = None,
) -> dict[int, DayObs]:
    """Observations of days 0..last, each from information up to that day only. With
    ``workers`` > 1 and a real market, the days are observed in parallel processes
    (``parallel_observe``): the same observations. ``progress`` gets a line about every
    minute, with an estimate of the time left."""
    if workers > 1:
        from amopt.forecasting.real_data import RealMarket
        from amopt.validation.parallel_observe import observe_parallel

        real: Any = mk  # the signature names the synthetic market; RealMarket is also one
        if isinstance(real, RealMarket):  # synthetic markets are observed serially
            return observe_parallel(real, tables, last, workers=workers, progress=progress)
    out: dict[int, DayObs] = {}
    t0 = time.perf_counter()
    next_report = 60.0
    for d in range(last + 1):
        out[d] = observe(History(mk, d), d, tables)
        el = time.perf_counter() - t0
        if progress is not None and (el >= next_report or d == last):
            eta = (last - d) * el / (d + 1)
            progress(f"observed {d + 1:,}/{last + 1:,} sessions in {el:.0f} s; "
                     f"about {eta / 60:.0f} min left")  # fmt: skip
            next_report = el + 60.0
    return out


def _bucket_m(x: float) -> str:
    return "otm_far" if abs(x) > 1.0 else "near" if abs(x) > 0.35 else "atm"


def _bucket_t(days: int) -> str:
    return "<=10d" if days <= 10 else "11-25d" if days <= 25 else ">25d"


def universe(mk: SyntheticMarket, obs: Mapping[int, DayObs], t: int, H: int) -> list[int]:
    """Indices (into obs[t]) of the targets at origin t, fixed before any method runs:
    quoted two-sided at t, expiring after t + H. Nothing about any method enters."""
    o = obs[t]
    return [
        i
        for i, cid in enumerate(o.cids)
        if mk.contracts[int(cid)].expiry > t + H
        and o.bid[i] > 0
        and o.ask[i] > o.bid[i]
        and o.origin_ok(i)  # the registered origin-eligibility rule (all, for synthetic markets)
    ]


def fold_listing(
    mk: SyntheticMarket, obs: Mapping[int, DayObs], origins: Sequence[int], H: int
) -> dict[int, list[int]]:
    """For each evaluated origin, the listing days of its eligible forecast targets: the
    same ``universe`` the forecasts use (empty where the origin has no target)."""
    return {
        int(t): [int(mk.contracts[int(obs[t].cids[i])].listed) for i in universe(mk, obs, t, H)]
        for t in origins
    }


@dataclass
class PersistenceDist:
    """Probabilistic persistence: today's mid plus h-day mid changes, in half-spreads, of
    TRAINING quotes (origins s with s + H <= the fit cutoff), by exercise style, moneyness
    and maturity bucket (pooled by style below 30 changes, then over everything). Prices
    are floored at zero. Nothing after the cutoff is read."""

    name: str = "persistence_dist"
    measure: str = "P"
    cutoff: int = -1
    H: int = 1
    changes: dict[str, NDArray[np.float64]] | None = None
    diagnostics: dict[str, Any] | None = None

    MIN_BUCKET = 30

    @staticmethod
    def key(style: str, m: float, tau_days: int) -> str:
        return f"{style}|{_bucket_m(m)}|{_bucket_t(tau_days)}"

    def fit(self, mk: SyntheticMarket, obs: Mapping[int, DayObs], cut: int, H: int) -> None:
        self.cutoff, self.H = cut, H
        by: dict[str, list[float]] = defaultdict(list)
        for s in range(0, cut - H + 1):
            o, o2 = obs[s], obs[s + H]
            pos = {int(c): k for k, c in enumerate(o2.cids)}
            for i in universe(mk, obs, s, H):
                c = mk.contracts[int(o.cids[i])]
                j = pos.get(c.cid)
                if j is None or not (o2.bid[j] > 0 and o2.ask[j] > o2.bid[j]):
                    continue
                half = max(0.5 * (o.ask[i] - o.bid[i]), 0.005)
                S, T = o.spot[c.underlying], years(mk, s, contract=c)
                k = self.key("american" if c.american else "european",
                             math.log(c.strike / S) / math.sqrt(T), c.expiry - s)  # fmt: skip
                by[k].append((o2.mid[j] - o.mid[i]) / half)
        self.changes = {k: np.asarray(v) for k, v in sorted(by.items())}
        if not self.changes:
            raise ValueError("persistence_dist: no training changes")
        self.diagnostics = {"buckets": {k: int(v.size) for k, v in self.changes.items()}}

    def _pool(self, k: str) -> NDArray[np.float64]:
        assert self.changes is not None
        if k in self.changes and self.changes[k].size >= self.MIN_BUCKET:
            return self.changes[k]
        style = k.split("|")[0]
        same = [v for kk, v in self.changes.items() if kk.startswith(style + "|")]
        pooled = np.concatenate(same) if same else np.empty(0)
        if pooled.size >= self.MIN_BUCKET:
            return pooled
        return np.concatenate(list(self.changes.values()))

    def draw(self, mid: float, half: float, k: str, n: int, rng: np.random.Generator) -> F64:
        d = self._pool(k)
        return np.maximum(mid + half * d[rng.integers(0, d.size, n)], 0.0)


def _trailing_vol(h: History, u: str, t: int, days: int = 21) -> float:
    """Annualized realized volatility over the 21 days up to t (information at t); the
    regime stratum. NaN without a realized-variance series."""
    rv = h.realized_variance(u)
    if rv is None or t < days:
        return math.nan
    return math.sqrt(float(np.sum(rv[0][t - days + 1 : t + 1])) / (days * h.data.dt))


def _forecast_origin(
    mk: SyntheticMarket,
    obs: Mapping[int, DayObs],
    tables: TableCache,
    fitted: Mapping[str, Any],
    t: int,
    H: int,
    n: int,
    seed: int,
    methods: Sequence[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, F64], Counter[str], dict[str, NDArray[np.int8]]]:
    """Every configured method's predictive samples and per-target status at origin t.
    ``methods`` is the configured set (default: the fitted ones plus persistence); a
    configured method that is not fitted gets NOT_FITTED for every target."""
    h = History(mk, t)
    o = obs[t]
    idx = universe(mk, obs, t, H)
    tgt: list[tuple[ContractSpec, float, int]] = [
        (mk.contracts[int(o.cids[i])], float(o.iv[i]), i) for i in idx
    ]
    specs = [(c, iv) for c, iv, _ in tgt]
    # the target's remaining maturity as known at the ORIGIN t (a closure announced after t
    # cannot move it; amopt.data.expiry)
    tau2 = np.array([years(mk, t + H, contract=c, as_of=t) for c, _, _ in tgt])
    # the scenario rate of each target: the ORIGIN's curve at the target's remaining maturity
    # (frozen; no observed rate after t is read; History raises on any later day)
    r_fc = np.array([h.rate(t, max(float(x), 1e-6)) for x in tau2])
    names = list(methods) if methods is not None else ["persistence", *fitted]
    out: dict[str, F64] = {}
    status: dict[str, NDArray[np.int8]] = {}
    fails: Counter[str] = Counter()
    meta: list[dict[str, Any]] = []
    for c, _iv, i in tgt:
        S = o.spot[c.underlying]
        T = years(mk, t, contract=c)
        # an ex-post reporting stratum (realized ex-dates); never an input of any method
        exdiv = c.american and any(t < e <= t + H for e in mk.realized_ex_dates(c.underlying))
        meta.append(
            {
                "cid": c.cid,
                "u": c.underlying,
                "style": "american" if c.american else "european",
                "call": c.call,
                "m": math.log(c.strike / S) / math.sqrt(T),
                "tau_days": c.expiry - t,
                "exdiv_in_horizon": bool(exdiv),
                "half0": max(0.5 * float(o.ask[i] - o.bid[i]), 0.005),
                "rv21": _trailing_vol(h, c.underlying, t),
            }
        )

    reads: dict[str, int] = {}
    current = [""]

    def obs_at(d: int) -> DayObs:
        if d > t:
            raise LookaheadError(f"{current[0]}: read day {d} at origin {t}")
        reads[current[0]] = max(reads.get(current[0], -(10**9)), d)
        return obs[d]

    def one(name: str) -> None:
        fails[f"{name}:lookahead"] += 0  # explicit zero: an absent counter is missing evidence
        st = np.full(len(tgt), GENUINE, np.int8)
        rng = np.random.default_rng([seed, H, t])  # identical streams for every method
        if name == "persistence":
            out[name] = np.array([[o.mid[i]] for _, _, i in tgt]).reshape(len(tgt), 1)
            status[name] = st
            return
        m = fitted.get(name)
        if m is None:
            status[name] = np.full(len(tgt), NOT_FITTED, np.int8)
            return
        if isinstance(m, PersistenceDist):
            P = np.empty((len(tgt), n))
            for k, ((_c, _, i), mm) in enumerate(zip(tgt, meta, strict=True)):
                key = m.key(mm["style"], mm["m"], mm["tau_days"])
                P[k] = m.draw(float(o.mid[i]), mm["half0"], key, n, rng)
            out[name], status[name] = P, st
            return
        try:
            current[0] = name
            dr = m.draw(h, t, obs_at, specs, tau2, n, rng)
            if name in reads:  # runtime evidence: the latest day this method read (<= t)
                rk = f"{name}:max_obs_read_minus_origin"
                fails[rk] = max(fails.get(rk, -(10**9)), reads[name] - t)
        except LookaheadError as e:  # never a crash, never silent: counted, ERROR status
            fails[f"{name}:lookahead"] += 1
            fails[f"{name}:lookahead_detail:{str(e)[:60]}"] += 1
            status[name] = np.full(len(tgt), ERROR, np.int8)
            return
        except (ValueError, ArithmeticError, np.linalg.LinAlgError) as e:  # never a crash
            fails[f"{name}:{type(e).__name__}"] += 1
            status[name] = np.full(len(tgt), ERROR, np.int8)
            return
        fails[f"{name}:numerical"] += dr.numerical_failures
        if dr.status is not None:
            st = dr.status.astype(np.int8).copy()
        if dr.price is not None:  # a direct price forecast (Phase 9): scored as drawn
            fails[f"{name}:bound_violation_draws"] += dr.bound_violations
            fails[f"{name}:price_draws"] += int(dr.price.size)
            P = np.array(dr.price, float)
            live = np.isin(st, (GENUINE, FALLBACK))
            P[~live] = math.nan
            st[live & ~np.all(np.isfinite(P), axis=1)] = NUMERICAL
            out[name], status[name] = P, st
            return
        P = np.full((len(tgt), n), math.nan)
        for k, (c, _, _) in enumerate(tgt):
            if st[k] not in (GENUINE, FALLBACK):
                continue
            tb = None
            if c.american:
                sch = dividend_schedule(h, c.underlying, t, t + H, c.expiry)
                tb = tables.get(c, t + H, mk.dt, mk.yield_of(c.underlying), sch,
                                float(r_fc[k]), float(tau2[k]))  # fmt: skip
            P[k], cl = reprice(
                c,
                dr.spot[c.underlying],
                dr.iv[k],
                tau=float(tau2[k]),
                rate=float(r_fc[k]),
                q=mk.yield_of(c.underlying),
                table=tb,
            )
            fails[f"{name}:table_clamped"] += cl
            if not np.all(np.isfinite(P[k])):
                st[k] = NUMERICAL
        out[name], status[name] = P, st

    # the American repricing tables of this origin are shared by every method: build them
    # first, so that each method's forecast time is its own (reported as tables:build_ms)
    t_b = time.perf_counter()
    for k, (c, _, _) in enumerate(tgt):
        if c.american:
            sch = dividend_schedule(h, c.underlying, t, t + H, c.expiry)
            tables.get(c, t + H, mk.dt, mk.yield_of(c.underlying), sch, float(r_fc[k]),
                       float(tau2[k]))  # fmt: skip
    fails["tables:build_ms"] += round(1000 * (time.perf_counter() - t_b))
    for name in names:
        t_m = time.perf_counter()
        one(name)
        fails[f"{name}:forecast_ms"] += round(1000 * (time.perf_counter() - t_m))
    return meta, out, fails, status


def _merge_fails(total: Counter[str], part: Mapping[str, int]) -> None:
    """Add counts; keep the MAXIMUM of the latest-read diagnostics (a sum of offsets would be
    meaningless; the PR #12 code summed them, so only their sign was informative)."""
    for k, v in part.items():
        if k.endswith("_minus_origin"):
            total[k] = max(total[k], v) if k in total else v
        else:
            total[k] += v


class GuardedObs(Mapping[int, DayObs]):
    """The training observations of a fit: any day after the cutoff raises
    ``LookaheadError``; the latest day read is recorded (``max_read``) as runtime evidence."""

    def __init__(self, obs: Mapping[int, DayObs], cut: int) -> None:
        self._obs, self.cut = obs, cut
        self.max_read: int | None = None

    def __getitem__(self, d: int) -> DayObs:
        if d > self.cut:
            raise LookaheadError(f"training read day {d} after the cutoff {self.cut}")
        self.max_read = d if self.max_read is None else max(self.max_read, d)
        return self._obs[d]

    def __iter__(self) -> Iterator[int]:
        return iter(d for d in self._obs if d <= self.cut)

    def __len__(self) -> int:
        return sum(1 for d in self._obs if d <= self.cut)


def _fit_all(
    mk: SyntheticMarket,
    obs: Mapping[int, DayObs],
    names: Sequence[str],
    cut: int,
    H: int,
    window_policy: str = "returns_only",
    factory: MethodFactory | None = None,
) -> tuple[dict[str, Any], dict[str, str], dict[str, dict[str, Any]], dict[str, float]]:
    h = History(mk, cut)
    t_p = time.perf_counter()
    panel = build_panel(h, obs, cut)
    fitted: dict[str, Any] = {}
    failed, diag, cost = {}, {}, {"panel": time.perf_counter() - t_p}
    made = (
        factory(names)
        if factory
        else make_methods(names, window_policy) | make_g_methods(names) | make_ml_methods(names)
    )
    for name, m in made.items():
        require_p(m, "forecasting method")
        t0 = time.perf_counter()
        train_obs = GuardedObs(obs, cut)  # nothing after the cutoff; every read recorded
        try:
            if hasattr(m, "fit_with_obs"):
                m.fit_with_obs(h, panel, H, train_obs)
            else:
                m.fit(h, panel, H)
            fitted[name] = m
            diag[name] = dict(m.diagnostics) | {
                "fit_cutoff": cut,
                "fit_max_obs_day": train_obs.max_read,  # runtime evidence (None: no read)
            }
        except LookaheadError as e:
            failed[name] = f"lookahead: {str(e)[:150]}"
        except (ValueError, np.linalg.LinAlgError) as e:
            failed[name] = str(e)[:160]
        except ArithmeticError as e:  # overflow etc.: a fit failure, never a crashed run
            failed[name] = f"{type(e).__name__}: {str(e)[:140]}"
        cost[name] = time.perf_counter() - t0
    if "persistence_dist" in names:
        pdm = PersistenceDist()
        require_p(pdm, "forecasting method")
        t0 = time.perf_counter()
        try:
            pdm.fit(mk, obs, cut, H)
            fitted["persistence_dist"] = pdm
            diag["persistence_dist"] = dict(pdm.diagnostics or {})
        except ValueError as e:
            failed["persistence_dist"] = str(e)[:160]
        cost["persistence_dist"] = time.perf_counter() - t0
    return fitted, failed, diag, cost


def _pit(x: F64, y: float) -> float:
    """Mid-rank probability integral transform of y under the sample x."""
    return float((np.count_nonzero(x < y) + 0.5 * np.count_nonzero(x == y)) / x.size)


def holdout_walk_forward(n: int, cfg: SplitConfig, first: int) -> list[Fold]:
    """Final-holdout folds (Phase 10B): test blocks of ``test_size`` origins from ``first``
    (the first holdout session) to the end of the sample, each origin's target realised
    inside the sample (j + h < n). Training is expanding from day 0 with the same purge and
    embargo as development, so every fold refits on information before its test block only.
    ``cfg.holdout`` must be 0 (the sample here IS the holdout's whole history).

    Defined here rather than in ``splits`` so the development split code stays byte-identical
    (the cache-migration digest, ``obs_cache.MIGRATE_FROM``)."""
    if cfg.holdout:
        raise ValueError("holdout folds take the full sample (cfg.holdout must be 0)")
    if not cfg.initial_window <= first < n:
        raise ValueError("the first holdout origin must follow the initial window")
    h, e = cfg.horizon, cfg.effective_embargo
    folds: list[Fold] = []
    a, k = first, 0
    while a < n:
        test = tuple(j for j in range(a, min(a + cfg.test_size, n)) if j + h < n)
        if not test:
            break
        cand = list(range(0, a))
        purged = tuple(i for i in cand if i + h >= a)
        embargoed = tuple(i for i in cand if a - e <= i + h < a)
        train = [i for i in cand if i + h < a - e]
        if cfg.scheme == "rolling":
            assert cfg.rolling_window is not None
            train = train[-cfg.rolling_window :]
        if train:
            folds.append(Fold(k, tuple(train), test, purged, embargoed, h, e))
            k += 1
        a += cfg.effective_step
    return folds


def eval_folds(mk: SyntheticMarket, cfg: EvalConfig) -> list[Any]:
    """The walk-forward folds ``evaluate`` uses (protocol v2: embargo h, the holdout never
    part of any fold). With ``cfg.first_origin`` (Phase 10B), the final-holdout folds."""
    if cfg.first_origin is not None:
        if mk.holdout_start != mk.n_days:
            raise ValueError("a holdout evaluation needs the market's full history "
                             "(holdout_start equal to n_days)")  # fmt: skip
        sc0 = SplitConfig(horizon=cfg.horizon, initial_window=cfg.initial_window,
                          test_size=cfg.test_size, embargo=cfg.horizon)  # fmt: skip
        return holdout_walk_forward(mk.n_days, sc0, cfg.first_origin)
    sc = SplitConfig(
        horizon=cfg.horizon,
        initial_window=cfg.initial_window,
        test_size=cfg.test_size,
        embargo=cfg.horizon,
        holdout=mk.n_days - mk.holdout_start,
    )
    return walk_forward(mk.n_days, sc)


def fold_audit_preview(
    mk: SyntheticMarket, obs: Mapping[int, DayObs], cfg: EvalConfig
) -> dict[str, Any]:
    """L5 evidence of every fold ``evaluate`` would audit, from the origins' observations
    only: no method is fitted, no forecast made and no target outcome read (counts per
    fold; session indices of empty origins are not included)."""
    from amopt.validation.ml_audit import l5_fold_evidence

    per = []
    for f in eval_folds(mk, cfg):
        origins = list(f.test[:: cfg.origin_step])
        ev = l5_fold_evidence(fold_listing(mk, obs, origins, cfg.horizon))
        per.append({"fold": f.index, "status": ev["status"],
                    "origins_evaluated": ev["origins_evaluated"],
                    "origins_with_targets": ev["origins_with_targets"],
                    "empty_origins": len(ev["empty_origins"]),
                    "targets_checked": ev["targets_checked"],
                    "violations": sum(v["targets"] for v in ev["violations"])})  # fmt: skip
    return {
        "horizon": cfg.horizon,
        "folds": len(per),
        "untestable_folds": [x["fold"] for x in per if x["status"] == "untestable"],
        "leak_folds": [x["fold"] for x in per if x["status"] == "leak"],
        "empty_origins": sum(x["empty_origins"] for x in per),
        "per_fold": per,
    }


def evaluate(
    mk: SyntheticMarket,
    tables: TableCache,
    obs: Mapping[int, DayObs],
    cfg: EvalConfig,
    progress: Callable[[str], None] | None = None,
    factory: MethodFactory | None = None,
    *,
    checkpoint: Path | None = None,
    run_key: str = "",
) -> dict[str, Any]:
    """Walk-forward evaluation under protocol v2.

    ``checkpoint`` (Phase 10A resumability): after each fold, the fold's rows and the running
    counters are written atomically to ``checkpoint/fold-NNNN.pkl`` with a key over
    ``run_key`` (the caller's binding) and the configuration. A rerun reuses the longest
    prefix of folds whose checkpoints carry the same key, and recomputes the rest. Results
    are identical to an uninterrupted run, because folds are independent given the
    observations: each fold refits from scratch and the random streams are seeded per
    origin."""
    H = cfg.horizon
    ck_key = canonical_sha256({"run_key": run_key, "cfg": repr(cfg)})
    reusing = checkpoint is not None
    folds = eval_folds(mk, cfg)
    rows: list[dict[str, Any]] = []
    fit_fail: Counter[str] = Counter()
    fail: Counter[str] = Counter()
    cost: dict[str, float] = defaultdict(float)
    diag_last: dict[str, Any] = {}
    max_target = -1
    excluded_unquoted = 0
    fold_audit: list[dict[str, Any]] = []
    for f in folds:
        ckf = checkpoint / f"fold-{f.index:04d}.pkl" if checkpoint is not None else None
        if reusing and ckf is not None and ckf.exists():
            saved = pickle.loads(ckf.read_bytes())
            if saved.get("key") == ck_key:
                rows.extend(saved["rows"])
                fit_fail, fail = Counter(saved["fit_fail"]), Counter(saved["fail"])
                cost = defaultdict(float, saved["cost"])
                fold_audit.extend(saved["fold_audit"])
                diag_last, max_target = saved["diag_last"], saved["max_target"]
                excluded_unquoted = saved["excluded_unquoted"]
                if progress:
                    progress(f"  h={H} fold {f.index}: reused from checkpoint")
                continue
        reusing = False  # only a contiguous prefix of folds is reused
        n_rows0, n_aud0 = len(rows), len(fold_audit)
        cut = max(f.train) + H
        assert cut < f.test[0] - f.embargo + H  # the training windows end before the embargo
        fitted, failed, diag, c_fit = _fit_all(
            mk, obs, cfg.methods, cut, H, cfg.window_policy, factory
        )
        for kf, vf in failed.items():
            fit_fail[f"{kf}: {vf[:80]}"] += 1
        for kc, vc in c_fit.items():
            cost[f"{kc}:fit_s"] += vc
        diag_last = diag
        ml = [m for m in cfg.methods if m in ML_METHODS]
        if ml:  # the ML audit of THIS evaluated fold (not a reconstructed demonstration fit)
            # L5 over EVERY evaluated origin's eligible targets (H5 fold-audit correction):
            # an empty origin is not a violation, and a fold with no target is untestable
            origins = list(f.test[:: cfg.origin_step])
            aud = ml_fold_audit(diag, methods=ml, cut=cut, origins=origins, H=H,
                                listed_by_origin=fold_listing(mk, obs, origins, H),
                                failed=failed)  # fmt: skip
            fold_audit.append({"fold": f.index, "cut": cut, "origin": origins[0],
                               "all_pass": aud["all_pass"], "l5": aud["L5"]["evidence"],
                               "fails": {ck: cv["fails"] for ck, cv in aud.items()
                                         if isinstance(cv, dict) and cv["fails"]}})  # fmt: skip
        for t in f.test[:: cfg.origin_step]:
            if t + H >= mk.holdout_start:
                raise AssertionError("a target entered the holdout")
            t0 = time.perf_counter()
            meta, P, fl, st = _forecast_origin(
                mk, obs, tables, fitted, t, H, cfg.n_draws, cfg.seed, cfg.methods
            )
            cost["forecast_s"] += time.perf_counter() - t0
            _merge_fails(fail, fl)
            ot = obs[t + H]
            pos = {int(c): i for i, c in enumerate(ot.cids)}
            for ti, mm in enumerate(meta):
                j = pos.get(mm["cid"])
                if j is None or not (ot.bid[j] > 0 and ot.ask[j] > ot.bid[j]):
                    excluded_unquoted += 1
                    continue
                y, b, a = float(ot.mid[j]), float(ot.bid[j]), float(ot.ask[j])
                half = max(0.5 * (a - b), 0.005)
                rec = dict(mm, t=t, y=y, bid=b, ask=a, half=half)
                rec["status"] = {name: int(st[name][ti]) for name in cfg.methods}
                for name, X in P.items():
                    if rec["status"][name] not in (GENUINE, FALLBACK):
                        continue
                    x = X[ti]
                    med, mean = float(np.median(x)), float(np.mean(x))
                    r_ = {
                        "ae": abs(med - y) / half,  # point: absolute error of the median
                        "se": ((mean - y) / half) ** 2,  # point: squared error of the mean
                        "e_dollar": mean - y,
                        "inside": b <= med <= a,
                    }
                    if name not in POINT_METHODS:
                        q = np.quantile(x, [0.025, 0.1, 0.25, 0.75, 0.9, 0.975])
                        r_ |= {
                            "crps": float(crps_sample(x[None, :], np.array([y]))[0]) / half,
                            "pit": _pit(x, y),
                            "c50": bool(q[2] <= y <= q[3]),
                            "c80": bool(q[1] <= y <= q[4]),
                            "c95": bool(q[0] <= y <= q[5]),
                            "w80": float(q[4] - q[1]) / half,
                        }
                    rec[name] = r_
                rows.append(rec)
                max_target = max(max_target, t + H)
        if ckf is not None:
            assert checkpoint is not None
            checkpoint.mkdir(parents=True, exist_ok=True)
            blob = pickle.dumps(
                {
                    "key": ck_key,
                    "rows": rows[n_rows0:],
                    "fit_fail": dict(fit_fail),
                    "fail": dict(fail),
                    "cost": dict(cost),
                    "fold_audit": fold_audit[n_aud0:],
                    "diag_last": diag_last,
                    "max_target": max_target,
                    "excluded_unquoted": excluded_unquoted,
                }
            )
            tmp = ckf.with_name(ckf.name + ".tmp")
            tmp.write_bytes(blob)
            tmp.replace(ckf)
        if progress:
            progress(
                f"  h={H} fold {f.index}: origins {len(f.test[:: cfg.origin_step])}, "
                f"rows {len(rows)}, fitted {sorted(fitted)}"
            )
    assert max_target < mk.holdout_start
    return {
        "protocol": "v2",
        "methods": list(cfg.methods),
        "rows": rows,
        "fit_failures": dict(fit_fail),
        "numerical": dict(fail),
        "cost_s": dict(cost),
        "fit_diagnostics_last_fold": diag_last,
        "fold_audit": {
            "ml_methods": [m for m in cfg.methods if m in ML_METHODS],
            "folds_audited": len(fold_audit),
            "all_pass": all(x["all_pass"] for x in fold_audit),
            "failures": [x for x in fold_audit if not x["all_pass"]],
            "folds": fold_audit,
            "untestable_folds": [
                x["fold"] for x in fold_audit if x["l5"]["status"] == "untestable"
            ],
            "leak_folds": [x["fold"] for x in fold_audit if x["l5"]["status"] == "leak"],
            "empty_origins": sum(len(x["l5"]["empty_origins"]) for x in fold_audit),
        },
        "excluded_target_not_quoted": excluded_unquoted,
        "folds": len(folds),
        "max_target_day": max_target,
        "holdout_start": mk.holdout_start,
    }


# ------------------------------------------------------------------------------ summaries
def _metrics(v: Sequence[Mapping[str, Any]], point_only: bool) -> dict[str, Any]:
    d: dict[str, Any] = {
        "n": len(v),
        "mae_hs": float(np.mean([x["ae"] for x in v])),
        "rmse_hs": float(math.sqrt(np.mean([x["se"] for x in v]))),
        "inside_bid_ask": float(np.mean([x["inside"] for x in v])),
    }
    if not point_only:
        pit = np.array([x["pit"] for x in v])
        d |= {
            "crps_hs": float(np.mean([x["crps"] for x in v])),
            "coverage50": float(np.mean([x["c50"] for x in v])),
            "coverage80": float(np.mean([x["c80"] for x in v])),
            "coverage95": float(np.mean([x["c95"] for x in v])),
            "width80_hs": float(np.mean([x["w80"] for x in v])),
            "pit_deciles": [int(c) for c in np.histogram(pit, bins=10, range=(0, 1))[0]],
        }
    return d


def availability(res: Mapping[str, Any], methods: Sequence[str]) -> dict[str, Any]:
    """Per method, over the fixed universe of eligible targets (quoted at t and t + h):
    attempted (fitted on the fold), genuine, fallback, missing input, numerical, abstain,
    error, not fitted, and coverage (genuine, and genuine or fallback, over eligible)."""
    rows = res["rows"]
    out: dict[str, Any] = {}
    for m in methods:
        c = Counter(r["status"][m] for r in rows)
        n = len(rows)
        d: dict[str, Any] = {"eligible": n, "attempted": n - c[NOT_FITTED]}
        d |= {STATUS_NAMES[k]: int(c[k]) for k in range(len(STATUS_NAMES))}
        d["successful"] = d["genuine"]
        d["coverage_genuine"] = d["genuine"] / n if n else math.nan
        d["coverage_with_fallback"] = (d["genuine"] + d["fallback"]) / n if n else math.nan
        out[m] = d
    out["excluded_target_not_quoted"] = res.get("excluded_target_not_quoted", 0)
    return out


def summarize(res: Mapping[str, Any], methods: Sequence[str]) -> dict[str, Any]:
    """Availability, then performance per method on (a) its own GENUINE forecasts, (b) its
    genuine-or-fallback forecasts where it has fallbacks, (c) the COMMON sample on which
    every listed method is genuine; strata on the common sample and on each method's own
    genuine sample. Point methods appear only in the point-loss columns."""
    rows = res["rows"]

    def gen(r: Mapping[str, Any], m: str) -> bool:
        return bool(r["status"][m] == GENUINE)

    out: dict[str, Any] = {
        "methods": list(methods),
        "n_eligible": len(rows),
        "availability": availability(res, methods),
    }
    own, withfb = {}, {}
    for m in methods:
        po = m in POINT_METHODS
        v = [r[m] for r in rows if gen(r, m)]
        if v:
            own[m] = _metrics(v, po)
        vf = [r[m] for r in rows if r["status"][m] in (GENUINE, FALLBACK)]
        if vf and len(vf) != len(v):
            withfb[m] = _metrics(vf, po) | {"fallback_share": 1 - len(v) / len(vf)}
    out["own_genuine"] = own
    out["with_fallback"] = withfb
    common = [r for r in rows if all(gen(r, m) for m in methods)]
    out["n_common"] = len(common)
    out["common"] = (
        {m: _metrics([r[m] for r in common], m in POINT_METHODS) for m in methods} if common else {}
    )

    # regime: terciles of the trailing 21-day realized volatility at the origin, per
    # underlying, over the eligible targets (a reporting stratum; no method sees it)
    cuts: dict[str, tuple[float, float]] = {}
    for u in sorted({r["u"] for r in rows}):
        vv = np.array([r.get("rv21", math.nan) for r in rows if r["u"] == u], float)
        vv = vv[np.isfinite(vv)]
        if vv.size >= 30:
            lo, hi = np.quantile(vv, [1 / 3, 2 / 3])
            cuts[u] = (float(lo), float(hi))
    out["regime_cuts_rv21"] = cuts

    def regime(r: Mapping[str, Any]) -> str | None:
        c, v = cuts.get(r["u"]), r.get("rv21", math.nan)
        if c is None or not math.isfinite(v):
            return None
        return "calm" if v <= c[0] else "normal" if v <= c[1] else "stressed"

    def strata_of(rs: Sequence[Mapping[str, Any]]) -> dict[str, list[Mapping[str, Any]]]:
        st: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
        for r in rs:
            if (g := regime(r)) is not None:
                st[f"regime={g}"].append(r)
            st[f"style={r['style']}"].append(r)
            st[f"moneyness={_bucket_m(r['m'])}"].append(r)
            st[f"maturity={_bucket_t(r['tau_days'])}"].append(r)
            st[f"half_spread={'wide' if r['half0'] > 0.05 else 'tight'}"].append(r)
            if r["style"] == "american":
                st[f"american_exdiv_in_horizon={r['exdiv_in_horizon']}"].append(r)
                st[f"american_{'call' if r['call'] else 'put'}"].append(r)
        return st

    out["strata_common"] = {
        k: {m: _metrics([r[m] for r in v], m in POINT_METHODS) for m in methods}
        for k, v in sorted(strata_of(common).items())
    }
    out["strata_own"] = {
        m: {
            k: _metrics([r[m] for r in v], m in POINT_METHODS)
            for k, v in sorted(strata_of([r for r in rows if gen(r, m)]).items())
        }
        for m in methods
    }
    dollar: dict[str, dict[str, dict[str, float]]] = {}
    for u in sorted({r["u"] for r in rows}):
        dollar[u] = {}
        for m in methods:
            ru = [r[m]["e_dollar"] for r in rows if r["u"] == u and gen(r, m)]
            if ru:
                dollar[u][m] = {
                    "n": len(ru),
                    "mae": float(np.mean(np.abs(ru))),
                    "rmse": float(math.sqrt(np.mean(np.square(ru)))),
                }
    out["dollar_by_underlying_own_genuine"] = dollar
    return out


def effective_n(dl: F64, lag: int) -> float:
    """Effective number of independent dates for a date-level loss differential: n times
    its variance over its long-run variance (rectangular kernel, the DM lag). Falls back to
    n if the long-run variance estimate is not positive."""
    x = dl - dl.mean()
    n = x.size
    g0 = float(x @ x) / n
    lrv = g0 + 2 * sum(float(x[k:] @ x[:-k]) / n for k in range(1, lag + 1))
    return float(n * g0 / lrv) if lrv > 0 and g0 > 0 else float(n)


def chain_codes(underlyings: Sequence[str]) -> NDArray[np.int64]:
    """The chain of each target for date-level weighting (``inference.date_level``): one chain
    per underlying, so every underlying weighs equally within a date. IDX is chain 0 and the
    others follow by name. On the synthetic markets (IDX, ETF) this equals the earlier rule
    ``0 if u == "IDX" else 1``. On real data it keeps SPX, XSP and SPY apart, where that
    rule pooled them, so the date-level loss was weighted by contract count (PR #13 F3b)."""
    names = sorted(set(underlyings), key=lambda u: (u != "IDX", u))
    code = {u: i for i, u in enumerate(names)}
    return np.array([code[u] for u in underlyings], dtype=np.int64)


def dm_family(
    res: Mapping[str, Any],
    pairs: Sequence[tuple[str, str]],
    H: int,
    loss: str = "crps",
    origin_step: int = 1,
    include_fallback: bool = False,
    style: str | None = None,
) -> list[dict[str, Any]]:
    """DM tests of candidate minus benchmark on date-level losses over MATCHED targets: both
    methods genuine (``style``: only "european" or only "american" targets, separately).
    methods genuine (or, with ``include_fallback``, genuine or fallback; a secondary view).
    A pair that cannot be tested is returned with p = NaN and a reason; it stays in the
    family (see :func:`holm_adjust`).

    With origins every ``origin_step`` days, targets of horizon H overlap for
    ceil(H / step) - 1 neighbouring origins, so the test's horizon is ceil(H / step) in
    origin units: the registered rule (lag >= h - 1 trading days) expressed in steps."""
    h_eff = math.ceil(H / origin_step)
    ok = (GENUINE, FALLBACK) if include_fallback else (GENUINE,)
    out = []
    for cand, bench in pairs:
        rs = [
            r
            for r in res["rows"]
            if r["status"].get(cand) in ok and r["status"].get(bench) in ok and loss in r[cand]
            and loss in r[bench] and (style is None or r["style"] == style)
        ]  # fmt: skip
        base = {"candidate": cand, "benchmark": bench, "loss": loss, "n_targets": len(rs),
                "include_fallback": include_fallback, "origin_step": origin_step,
                "style": style or "all"}  # fmt: skip
        if len(rs) < 30:
            out.append(base | {"n_dates": 0, "p": math.nan, "note": "too few matched targets"})
            continue
        d = np.array([r[cand][loss] - r[bench][loss] for r in rs])
        dates, dl = date_level(np.array([r["t"] for r in rs]), d, chain_codes([r["u"] for r in rs]))
        if dates.size < h_eff + 10:
            out.append(
                base
                | {"n_dates": int(dates.size), "p": math.nan, "note": "too few dates for the lag"}
            )
            continue
        tr = dm_test(dl, horizon=h_eff)
        out.append(
            base
            | {
                "n_dates": int(dates.size),
                "n_eff_dates": effective_n(np.asarray(dl, float), max(h_eff - 1, 0)),
                "mean_diff": tr.mean,
                "stat": tr.stat,
                "p": tr.p_value,
                "lag": tr.lag,
                "kernel": tr.kernel,
                "fallback": tr.fallback,
            }
        )
    return out


def holm_adjust(tests: list[dict[str, Any]], alpha: float = 0.05) -> None:
    """Holm over the WHOLE registered family. A test that could not be computed keeps its
    place with p = 1 (it can never be rejected, and the family size is not reduced)."""
    if not tests:
        return
    ps = [x["p"] if math.isfinite(x["p"]) else 1.0 for x in tests]
    rej, adj = holm(ps, alpha)
    for x, r_, a in zip(tests, rej, adj, strict=True):
        x["p_holm"] = a
        x["reject_holm"] = bool(r_) and math.isfinite(x["p"])
        x["untestable"] = not math.isfinite(x["p"])
    for x in tests:
        x["family_size"] = len(tests)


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
            T = years(mk, d, contract=c)
            r_d = rate_at(mk, d, T)
            sch = dividend_schedule(h, c.underlying, d, d, c.expiry)
            kw: dict[str, Any] = {
                "call": c.call,
                "sigma": float(o.iv[i]),
                "dividends": sch,
                "cfg": cfg,
            }
            am = price_fd1d(S, c.strike, T, r_d, mk.yield_of(c.underlying), american=True, **kw)
            eu = price_fd1d(S, c.strike, T, r_d, mk.yield_of(c.underlying), american=False, **kw)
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


def _fp_update(h: Any, x: Any, depth: int = 0) -> None:
    if depth > 12:
        raise ValueError("fingerprint: state nested too deeply")
    if isinstance(x, np.ndarray):
        a = np.ascontiguousarray(x)
        h.update(f"nd{a.dtype}{a.shape}".encode())
        if a.dtype.kind == "f":
            a = np.where(np.isnan(a), np.nan, a)  # one NaN bit pattern
        h.update(a.tobytes())
    elif isinstance(x, dict):
        h.update(b"{")
        for k in sorted(x, key=repr):
            h.update(repr(k).encode())
            _fp_update(h, x[k], depth + 1)
        h.update(b"}")
    elif isinstance(x, list | tuple):
        h.update(b"[")
        for v in x:
            _fp_update(h, v, depth + 1)
        h.update(b"]")
    elif isinstance(x, float):
        h.update(b"nan" if math.isnan(x) else float.hex(x).encode())
    elif x is None or isinstance(x, bool | int | str | np.generic):
        h.update(repr(x).encode())
    elif callable(x):
        h.update(b"<callable>")
    elif hasattr(x, "__dict__"):
        h.update(type(x).__name__.encode())
        _fp_update(h, vars(x), depth + 1)
    else:
        h.update(repr(x).encode())


def state_fingerprint(m: Any) -> str:
    """sha256 of everything a fitted method holds (training windows, parameters, residuals,
    the training panel, diagnostics), NaN-canonical."""
    h = hashlib.sha256()
    _fp_update(h, vars(m))
    return h.hexdigest()


def _run_origin(
    mk: SyntheticMarket,
    obs: Mapping[int, DayObs],
    tables: TableCache,
    cfg: EvalConfig,
    cut: int,
    t: int,
    factory: MethodFactory | None,
    n: int = 50,
) -> dict[str, Any]:
    fitted, failed, diag, _ = _fit_all(mk, obs, cfg.methods, cut, cfg.horizon,
                                       cfg.window_policy, factory)  # fmt: skip
    meta, P, fails, st = _forecast_origin(mk, obs, tables, fitted, t, cfg.horizon, n, cfg.seed,
                                          cfg.methods)  # fmt: skip
    return {
        "fitted": sorted(fitted),
        "failed": dict(sorted(failed.items())),
        "diag": diag,
        "state": {k: state_fingerprint(v) for k, v in fitted.items()},
        "targets": [(mm["cid"], t, cfg.horizon) for mm in meta],
        "status": st,
        "P": P,
        # failure counts (timings excluded: wall-clock time is not information)
        "fails": {k: v for k, v in sorted(fails.items()) if not k.endswith("_ms")},
    }


def _compare_runs(
    a: Mapping[str, Any], b: Mapping[str, Any], methods: Sequence[str]
) -> dict[str, Any]:
    """Per-method verdict: identical (fitted in both; same fitted state, diagnostics,
    statuses and values), differs, or untestable (not forecast in either run)."""
    per: dict[str, str] = {}
    for m in methods:
        in_a, in_b = m in a["P"], m in b["P"]
        if not in_a and not in_b:
            same_fail = a["failed"].get(m) == b["failed"].get(m)
            per[m] = "untestable" if same_fail else "differs"
            continue
        if in_a != in_b:
            per[m] = "differs"
            continue
        same = (
            a["state"].get(m) == b["state"].get(m)
            and _same_diag(a["diag"].get(m), b["diag"].get(m))
            and np.array_equal(a["status"][m], b["status"][m])
            and same_forecast(a["P"][m], b["P"][m])
        )
        per[m] = "identical" if same else "differs"
    glob = {
        "method_sets": a["fitted"] == b["fitted"] and a["failed"] == b["failed"],
        "targets": a["targets"] == b["targets"],
        "failure_counts": a["fails"] == b["fails"],
        "statuses_configured": all(m in a["status"] and m in b["status"] for m in methods),
    }
    ok = all(glob.values()) and all(v == "identical" for v in per.values())
    return {"pass": ok, "untestable": sorted(k for k, v in per.items() if v == "untestable"),
            "differs": sorted(k for k, v in per.items() if v == "differs"),
            "global": glob, "per_method": per}  # fmt: skip


def leakage_checks(
    mk: SyntheticMarket,
    tables: TableCache,
    obs: Mapping[int, DayObs],
    cfg: EvalConfig,
    origins: Sequence[int],
    factory: MethodFactory | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """L1 (future deleted) and L2 (future perturbed): the run at origin t on the altered
    market must equal the run on the full market in method set, fit failures, targets,
    statuses, failure counts, values (NaN-aware) and fitted state; L6: a fit on data
    truncated at the fit cutoff must equal the fit on the full data. A configured method
    that is not forecast in either run makes the check fail as UNTESTABLE."""
    H = cfg.horizon
    res: dict[str, Any] = {}
    for t in origins:
        cut = t - H - 21
        base = _run_origin(mk, obs, tables, cfg, cut, t, factory)
        checks: dict[str, Any] = {}
        for label, alt in (
            ("L1_truncated", mk.truncated(t)),
            ("L2_perturbed", mk.perturbed(t, 99)),
        ):
            if progress is not None:
                progress(f"leakage {label} at origin {t}: re-observing {t + 1:,} sessions")
            o2 = observe_all(alt, tables, t, progress=progress)
            checks[label] = _compare_runs(base, _run_origin(alt, o2, tables, cfg, cut, t, factory),
                                          cfg.methods)  # fmt: skip
        alt6 = mk.truncated(cut)
        o6 = {d: obs[d] for d in range(cut + 1)}
        f6, fl6, d6, _ = _fit_all(alt6, o6, cfg.methods, cut, H, cfg.window_policy, factory)
        fb, flb, db, _ = _fit_all(mk, obs, cfg.methods, cut, H, cfg.window_policy, factory)
        per6 = {}
        for m in cfg.methods:
            if m == "persistence":
                per6[m] = "identical"
            elif m in f6 and m in fb:
                same = state_fingerprint(f6[m]) == state_fingerprint(fb[m]) and _same_diag(
                    d6.get(m), db.get(m)
                )
                per6[m] = "identical" if same else "differs"
            elif m not in f6 and m not in fb:
                per6[m] = "untestable" if fl6.get(m) == flb.get(m) else "differs"
            else:
                per6[m] = "differs"
        checks["L6_fit_on_training_only"] = {
            "pass": all(v == "identical" for v in per6.values()),
            "untestable": sorted(k for k, v in per6.items() if v == "untestable"),
            "differs": sorted(k for k, v in per6.items() if v == "differs"),
            "per_method": per6,
        }
        res[str(t)] = {k: v["pass"] for k, v in checks.items()}
        res[f"{t}:detail"] = checks
    res["all_pass"] = all(all(v.values()) for k, v in res.items()
                          if isinstance(v, dict) and ":" not in k)  # fmt: skip
    return res
