"""Phase 9: machine-learning and hybrid forecasts of option prices (docs/phase9/specification.md).

Three architectures, each judged against the strongest simple benchmarks under protocol v2:

* **direct** (``ml_direct_*``): the h-day mid change in origin half-spreads,
  y = (mid[t+h] - mid[t]) / half[t], predicted from point-in-time features with a
  location-scale distribution (``learners.LocScale``). Draws are PRICES; nothing is
  clipped. ``ml_direct_gbdt_c`` is the registered constrained variant: draws below zero,
  or above a put's known upper bound (European: K e^{-r tau'}; American: K), are projected
  onto the bound, and the evaluator reports how often the unconstrained draws violated it.
* **residual on a validated engine** (``ml_resid_*``): frozen IV plus a learned change of the
  contract's own log implied volatility; scenario spots are bootstrapped as for frozen IV and
  every draw is repriced by the validated engines (Black-Scholes; dividend-aware American
  tables), so engine bounds hold by construction.
* **state forecast then risk-neutral repricing** (``ml_state_ridge``): the h-day change of
  each underlying's LSC surface state (level, skew, curvature, term) by ridge regression on
  underlying features, drawn JOINTLY with the underlying's h-day return (one validation day
  supplies both the return and the state residual), then repriced as in Architecture G:
  sigma' = sigma_own exp(L(x', m', tau') - L(x_t, m_t, tau_t)).

``ml_ens`` is a linear pool of an unconditional member (probabilistic persistence in these
units), ``ml_direct_ridge`` and ``ml_direct_gbdt``, with weights on a 0.1 simplex grid chosen
by CRPS on the inner validation block only.

Nested selection inside every fold: training origins s with s + h <= the fold cutoff; the
last quarter of training origins is the inner validation block, and inner-training rows end
h days before it (embargo). Hyperparameters (ridge penalty; boosting iterations), the scale
model, the residual pool and ensemble weights come from that split; the mean model is then
refitted on all training rows. Preprocessing is fitted on training rows only.

No neural network is included: see the specification §4 for why one is not justified here.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from amopt.forecasting.engine import DayObs, History, LookaheadError, years
from amopt.forecasting.features import (
    audit_features,
    feature_names,
    origin_features,
    target_universe,
    underlying_block,
)
from amopt.forecasting.learners import (
    GBDT,
    LocScale,
    Preprocessor,
    inner_split,
    quad_expand,
    ridge_fit,
    select_lambda,
)
from amopt.forecasting.lsc import lsc_logvol
from amopt.forecasting.methods import (
    GENUINE,
    MISSING_INPUT,
    NUMERICAL,
    Draws,
    Method,
    Panel,
    cache_lsc,
)

F64 = NDArray[np.float64]

__all__ = ["ML_METHODS", "make_ml_methods"]

ML_METHODS = (
    "ml_direct_ridge",
    "ml_direct_quad",
    "ml_direct_gbdt",
    "ml_direct_gbdt_c",
    "ml_direct_gbdt_noscale",
    "ml_resid_ridge",
    "ml_resid_gbdt",
    "ml_state_ridge",
    "ml_ens",
)
LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0)
QUAD_CORE = ("m_fwd", "tau", "log_iv", "hv_21", "lsc_level", "lsc_skew", "ret_5", "rel_spread")
STATE_FEATURES = ("ret_1", "ret_5", "ret_21", "hv_5", "hv_21", "hv_63", "lsc_level",
                  "lsc_skew", "lsc_curv", "lsc_term", "d_lsc_level_1", "d_lsc_level_5")  # fmt: skip
FIRST_DAY = 63  # the longest feature window (hv_63)
MIN_ROWS = 2000
STATE_MIN_ROWS = 120  # per underlying: days with a finite LSC state at s and s + h
GBDT_PARAMS: dict[str, Any] = dict(n_trees=300, depth=3, lr=0.05, min_leaf=50, l2=1.0,
                                   subsample=0.8, max_bins=32, patience=30)  # fmt: skip
ENS_STEP = 0.1


def _crps_rows(D: F64, y: F64) -> F64:
    """Sample CRPS per row: E|X - y| - E|X - X'| / 2 (sorted-sample formula)."""
    n = D.shape[1]
    Ds = np.sort(D, axis=1)
    a = np.mean(np.abs(Ds - y[:, None]), axis=1)
    k = np.arange(1, n + 1)
    b = np.sum((2 * k - n - 1) * Ds, axis=1) / (n * n)
    return np.asarray(a - b)


def partial_put_bound(strike: float, *, american: bool, r: float, tau: float) -> float:
    """A put's upper price bound at t + h known at t, under the frozen origin curve:
    European K e^{-r tau'} (above K when r < 0, where a European put can be worth more than
    K); American K (immediate exercise caps it at K whatever the rate). Conditional on the
    frozen-rate convention: if rates move, the true European bound moves with them."""
    return float(strike) if american else float(strike) * math.exp(-r * tau)


def _max_abs_corr(X: F64, y: F64) -> float:
    """Largest |correlation| between a feature column and the training target (L7: a value
    near 1 would mean the target, or an affine copy of it, is among the features)."""
    best = 0.0
    for k in range(X.shape[1]):
        ok = np.isfinite(X[:, k]) & np.isfinite(y)
        if ok.sum() < 10 or np.std(X[ok, k]) < 1e-12 or np.std(y[ok]) < 1e-12:
            continue
        best = max(best, abs(float(np.corrcoef(X[ok, k], y[ok])[0, 1])))
    return best


class _AtOrBefore:
    """The observations a feature computation for origin s may read: days <= s only. Any
    later day raises ``LookaheadError``; the latest day read is recorded as evidence."""

    def __init__(self, obs: Callable[[int], DayObs], s: int) -> None:
        self._obs, self.s, self.max_read = obs, s, s

    def __call__(self, d: int) -> DayObs:
        if d > self.s:
            raise LookaheadError(f"a feature for origin {self.s} read day {d}")
        self.max_read = max(self.max_read, d)
        return self._obs(d)


def _features_at(h: History, obs: Callable[[int], DayObs], s: int, H: int) -> tuple[list[int], F64]:
    """Universe and feature matrix of origin s, cached on the observation of day s (the
    features use information at s only, so a cache entry is valid for every fold). The
    computation runs on a guarded accessor; its latest read minus s (<= 0) is cached with it."""
    o = obs(s)
    key = f"ml_feat:{H}"
    idx = target_universe(h, o, s, H)
    if key not in o.grids:
        g = _AtOrBefore(obs, s)
        # History(data, s): spot, rate and dividend reads after s raise LookaheadError too
        o.grids[key] = origin_features(History(h.data, s), g, s, H, idx)
        o.grids[f"ml_feat_offset:{H}"] = np.array([float(g.max_read - s)])
    return idx, o.grids[key]


def _feature_offset(o: DayObs, H: int) -> float:
    v = o.grids.get(f"ml_feat_offset:{H}")
    return float(v[0]) if v is not None else math.nan


def _ublock(h: History, obs: Callable[[int], DayObs], s: int, u: str, names: Sequence[str]) -> F64:
    """The underlying's features at day s (cached on that day's observation; guarded)."""
    o = obs(s)
    key = f"ml_ublock:{u}"
    if key not in o.grids:
        g = _AtOrBefore(obs, s)
        b = underlying_block(History(h.data, s), g, s, u)
        o.grids[key] = np.array([b[n] for n in STATE_FEATURES])
        o.grids[f"ml_ublock_offset:{u}"] = np.array([float(g.max_read - s)])
    v = o.grids[key]
    return np.asarray(v[[STATE_FEATURES.index(n) for n in names]])


@dataclass
class MLMethod(Method):
    kind: str = "direct"  # direct | resid | state | ens
    learner: str = "ridge"  # ridge | quad | gbdt
    scale: bool = True
    constrained: bool = False
    seed: int = 20261223
    names: list[str] = field(default_factory=list)
    _offset: float = -math.inf
    pp: Preprocessor | None = None  # fitted on all training rows (mean model)
    pp_in: Preprocessor | None = None  # fitted on inner-training rows (scale model)
    coef: tuple[float, F64] | None = None
    gbdt: GBDT | None = None
    ls: LocScale | None = None
    lam: float = math.nan
    ens: dict[str, Any] = field(default_factory=dict)
    state: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ training data
    def _rows(
        self, h: History, train_obs: Mapping[int, DayObs], H: int, cut: int
    ) -> tuple[F64, F64, NDArray[np.int64]]:
        def obs(d: int) -> DayObs:
            if d > cut:
                raise RuntimeError("training read past the cutoff")
            return train_obs[d]

        X, y, days = [], [], []
        self._offset = -math.inf
        for s in range(FIRST_DAY, cut - H + 1):
            idx, F = _features_at(h, obs, s, H)
            self._offset = max(self._offset, _feature_offset(obs(s), H))
            o, o2 = obs(s), obs(s + H)
            pos = {int(c): j for j, c in enumerate(o2.cids)}
            for r, i in enumerate(idx):
                j = pos.get(int(o.cids[i]))
                if j is None or not (o2.bid[j] > 0 and o2.ask[j] > o2.bid[j]):
                    continue  # the target is not quoted at s + H (no training label)
                if self.kind == "resid":
                    a, b = float(o.iv[i]), float(o2.iv[j])
                    if not (a > 0 and b > 0 and math.isfinite(a) and math.isfinite(b)):
                        continue
                    yy = math.log(b / a)
                else:
                    half = max(0.5 * float(o.ask[i] - o.bid[i]), 0.005)
                    yy = (float(o2.mid[j]) - float(o.mid[i])) / half
                X.append(F[r])
                y.append(yy)
                days.append(s)
        return np.asarray(X).reshape(-1, len(feature_names(False))), np.asarray(y), np.asarray(days)

    def _design(self, Z: F64) -> F64:
        if self.learner == "quad":
            order = [self.names.index(n) for n in QUAD_CORE]
            rest = [k for k in range(Z.shape[1]) if k not in order]
            return quad_expand(Z[:, order + rest], len(order))
        return Z

    def _fit_mean(
        self, Ztr: F64, ytr: F64, Zva: F64 | None, yva: F64 | None
    ) -> Callable[[F64], F64]:
        if self.learner == "gbdt":
            g = GBDT(seed=self.seed, **GBDT_PARAMS).fit(Ztr, ytr, Zva, yva)
            self.gbdt = g
            return g.predict
        D = self._design(Ztr)
        if Zva is not None and yva is not None:
            self.lam = select_lambda(D, ytr, self._design(Zva), yva, LAMBDAS)
        b0, b = ridge_fit(D, ytr, self.lam)
        self.coef = (b0, b)
        return lambda Z: b0 + self._design(Z) @ b

    # ------------------------------------------------------------------------- fit
    def fit_with_obs(
        self, h: History, panel: Panel, H: int, train_obs: Mapping[int, DayObs]
    ) -> None:
        self.window_policy = "returns_only"
        Method.fit(self, h, panel, H)  # bootstrap windows for scenario spots
        cut = panel.cutoff
        if self.kind == "state":
            self._fit_state(h, panel, H, train_obs)
            return
        self.names = feature_names(False)
        X, y, days = self._rows(h, train_obs, H, cut)
        if y.size < MIN_ROWS:
            raise ValueError(f"{self.name}: {y.size} training rows (< {MIN_ROWS})")
        self.diagnostics["l7_max_abs_corr"] = _max_abs_corr(X, y)
        tr, va = inner_split(days, H)
        if tr.sum() < MIN_ROWS // 2 or va.sum() < 200:
            raise ValueError(f"{self.name}: inner split too small")
        self.pp_in = Preprocessor().fit(X[tr])
        Ztr, Zva = self.pp_in.transform(X[tr]), self.pp_in.transform(X[va])
        if self.kind == "ens":
            self._fit_ens(Ztr, y[tr], Zva, y[va])
        else:
            f_in = self._fit_mean(Ztr, y[tr], Zva, y[va])
            self.ls = LocScale(scale=self.scale).fit(Zva, y[va] - f_in(Zva))
            # refit the mean model on ALL training rows with the selected hyperparameters
            self.pp = Preprocessor().fit(X)
            Z = self.pp.transform(X)
            if self.learner == "gbdt":
                assert self.gbdt is not None
                n_best = max(self.gbdt.best_iter, 1)
                self.gbdt = GBDT(seed=self.seed, **(GBDT_PARAMS | {"n_trees": n_best})).fit(Z, y)
            else:
                self.coef = ridge_fit(self._design(Z), y, self.lam)
        self.diagnostics |= {
            "kind": self.kind,
            # runtime evidence: the latest feature read minus its row's origin (<= 0)
            "feature_max_offset": self._offset if math.isfinite(self._offset) else None,
            "training_rows": int(y.size),
            "inner_train_rows": int(tr.sum()),
            "inner_validation_rows": int(va.sum()),
            "lambda": self.lam,
            "gbdt_trees": None if self.gbdt is None else len(self.gbdt.trees),
            "feature_audit": audit_features(self.names),
            "training_last_target_day": int(days.max() + H),
            "importance": self._importance(),
        }

    def _importance(self) -> dict[str, float]:
        """Interpretability: |standardized ridge coefficient| or GBDT split counts, top 10."""
        if self.coef is not None and self.learner in ("ridge", "quad"):
            # quad: the linear terms of the base columns (QUAD_CORE first, then the rest)
            if self.learner == "quad":
                order = [self.names.index(n) for n in QUAD_CORE]
                names = [self.names[k] for k in order] + [
                    n for k, n in enumerate(self.names) if k not in order
                ]
            else:
                names = self.names
            w = np.abs(self.coef[1][: len(names)])
        elif self.gbdt is not None and self.gbdt.trees:
            cnt = np.zeros(len(self.names) + 64)
            for t in self.gbdt.trees:
                for f in t.feat[t.feat >= 0]:
                    cnt[int(f)] += 1
            names = self.names + [f"missing:{k}" for k in range(64)]
            w = cnt
        else:
            return {}
        top = np.argsort(-w)[:10]
        return {names[k]: round(float(w[k]), 6) for k in top if w[k] > 0}

    # ------------------------------------------------------------------ ensemble
    def _fit_ens(self, Ztr: F64, ytr: F64, Zva: F64, yva: F64) -> None:
        rng = np.random.default_rng(self.seed)
        n = 100
        members: dict[str, F64] = {}
        # unconditional member: the empirical inner-training changes (no features)
        members["uncond"] = ytr[rng.integers(0, ytr.size, n)][None, :].repeat(yva.size, 0)
        fr = MLMethod("_r", kind="direct", learner="ridge", seed=self.seed)
        fr.names = self.names
        mr = fr._fit_mean(Ztr, ytr, Zva, yva)
        lr = LocScale().fit(Zva, yva - mr(Zva))
        members["ridge"] = lr.sample(mr(Zva), Zva, n, rng)
        fg = MLMethod("_g", kind="direct", learner="gbdt", seed=self.seed)
        mg = fg._fit_mean(Ztr, ytr, Zva, yva)
        lg = LocScale().fit(Zva, yva - mg(Zva))
        members["gbdt"] = lg.sample(mg(Zva), Zva, n, rng)
        crps = {k: _crps_rows(v, yva) for k, v in members.items()}
        grid = [(a, b, round(1 - a - b, 10)) for a in np.arange(0, 1 + 1e-9, ENS_STEP)
                for b in np.arange(0, 1 - a + 1e-9, ENS_STEP)]  # fmt: skip
        best, best_w = math.inf, (1.0, 0.0, 0.0)
        for w in grid:
            m = np.round(np.array(w) * n).astype(int)
            if m.sum() != n:
                m[np.argmax(m)] += n - m.sum()
            D = np.hstack([members["uncond"][:, : m[0]], members["ridge"][:, : m[1]],
                           members["gbdt"][:, : m[2]]])  # fmt: skip
            c = float(np.mean(_crps_rows(D, yva)))
            if c < best - 1e-12:
                best, best_w = c, w
        self.ens = {
            "weights": {"uncond": best_w[0], "ridge": best_w[1], "gbdt": best_w[2]},
            "validation_crps": {k: float(v.mean()) for k, v in crps.items()} | {"pool": best},
            "uncond": np.sort(ytr),
            "ridge": (fr.coef, fr.lam, lr),
            "gbdt": (fg.gbdt, lg),
        }

    # ------------------------------------------------------------------ state model
    def _fit_state(self, h: History, panel: Panel, H: int, train_obs: Mapping[int, DayObs]) -> None:
        names = list(STATE_FEATURES)
        self.names = names
        cut = panel.cutoff
        out: dict[str, Any] = {}
        state_off = -math.inf
        for u in h.data.underlyings:
            X, Y, R, days = [], [], [], []
            lsc = panel.lsc[u]
            for s in range(FIRST_DAY, cut - H + 1):
                x0, x1 = lsc[s], lsc[s + H]
                if not (np.all(np.isfinite(x0)) and np.all(np.isfinite(x1))):
                    continue
                X.append(_ublock(h, lambda d: train_obs[d], s, u, names))
                off = train_obs[s].grids.get(f"ml_ublock_offset:{u}")
                state_off = max(state_off, float(off[0]) if off is not None else math.inf)
                Y.append(x1 - x0)
                R.append(float(panel.ret[u][s + 1 : s + H + 1].sum()))
                days.append(s)
            if len(Y) < STATE_MIN_ROWS:
                raise ValueError(f"{self.name}: {u}: {len(Y)} state rows (< {STATE_MIN_ROWS})")
            Xa, Ya, Ra, da = np.asarray(X), np.asarray(Y), np.asarray(R), np.asarray(days)
            tr, va = inner_split(da, H)
            pin = Preprocessor().fit(Xa[tr])
            lam = float(np.median([select_lambda(pin.transform(Xa[tr]), Ya[tr, k],
                                                 pin.transform(Xa[va]), Ya[va, k], LAMBDAS)
                                   for k in range(4)]))  # fmt: skip
            Zva = pin.transform(Xa[va])
            res = np.column_stack([Ya[va, k] - (lambda c: c[0] + Zva @ c[1])(
                ridge_fit(pin.transform(Xa[tr]), Ya[tr, k], lam)) for k in range(4)])  # fmt: skip
            pp = Preprocessor().fit(Xa)
            Z = pp.transform(Xa)
            coefs = [ridge_fit(Z, Ya[:, k], lam) for k in range(4)]
            out[u] = {"pp": pp, "coefs": coefs, "lam": lam,
                      "joint": np.column_stack([Ra[va], res])}  # fmt: skip
        self.state = out
        self.diagnostics |= {
            "kind": self.kind,
            "feature_max_offset": state_off if math.isfinite(state_off) else None,
            "training_last_target_day": int(cut),  # every state row has s + H <= cut
            "state_rows": {u: int(v["joint"].shape[0]) for u, v in out.items()},
            "lambda": {u: v["lam"] for u, v in out.items()},
            "feature_audit": audit_features(names),
        }

    # -------------------------------------------------------------------------- draw
    def draw(
        self,
        h: History,
        t: int,
        obs: Callable[[int], DayObs],
        specs: Sequence[Any],
        tau2: F64,
        n: int,
        rng: np.random.Generator,
    ) -> Draws:
        o = obs(t)
        st = np.full(len(specs), GENUINE, np.int8)
        if self.kind == "state":
            return self._draw_state(h, t, obs, specs, tau2, n, rng)
        idx, F = _features_at(h, obs, t, self.H)
        row = {int(o.cids[i]): r for r, i in enumerate(idx)}
        pos = {int(c): i for i, c in enumerate(o.cids)}
        sel = [row.get(c.cid, -1) for c, _ in specs]
        if any(r < 0 for r in sel):
            raise ValueError(f"{self.name}: a target is outside the origin universe")
        X = F[sel]
        assert self.pp_in is not None
        Zin = self.pp_in.transform(X)
        if self.kind == "ens":
            Y = self._sample_ens(Zin, n, rng)
        else:
            assert self.pp is not None
            assert self.ls is not None
            Z = self.pp.transform(X)
            if self.learner == "gbdt":
                assert self.gbdt is not None
                mu = self.gbdt.predict(Z)
            else:
                assert self.coef is not None
                mu = self.coef[0] + self._design(Z) @ self.coef[1]
            Y = self.ls.sample(mu, Zin, n, rng)
        _, lr = self._boot_returns(n, rng)
        S2 = self._spots(h, t, lr)
        if self.kind == "resid":
            iv0 = np.array([iv for _, iv in specs])
            ok = np.isfinite(iv0) & (iv0 > 0)
            st[~ok] = MISSING_INPUT
            return Draws(S2, iv0[:, None] * np.exp(Y), 0, st)
        mid = np.array([o.mid[pos[c.cid]] for c, _ in specs])
        half = np.array([max(0.5 * (o.ask[pos[c.cid]] - o.bid[pos[c.cid]]), 0.005)
                         for c, _ in specs])  # fmt: skip
        P = mid[:, None] + half[:, None] * Y
        # PARTIAL bounds known at t (PR #12 audit E): non-negativity and a put's upper bound
        # from the origin's frozen curve; the scenario-dependent bounds (call <= S_{t+h},
        # intrinsic value at t+h) are unknown at t and are NOT imposed. Not arbitrage
        # enforcement.
        lo = np.zeros(len(specs))
        hi = np.full(len(specs), np.inf)
        for k, (c, _) in enumerate(specs):
            if not c.call:
                tau = max(float(tau2[k]), 1e-6)
                hi[k] = partial_put_bound(c.strike, american=c.american, r=h.rate(t, tau), tau=tau)
        bad = (lo[:, None] > P) | (hi[:, None] < P)
        if self.constrained:  # the registered constrained variant: projection, reported
            P = np.clip(P, lo[:, None], hi[:, None])
        st[~np.all(np.isfinite(P), axis=1)] = NUMERICAL
        return Draws(S2, np.full_like(P, math.nan), 0, st, price=P,
                     bound_violations=int(bad.sum()))  # fmt: skip

    def _sample_ens(self, Zin: F64, n: int, rng: np.random.Generator) -> F64:
        w = self.ens["weights"]
        m = np.round(np.array([w["uncond"], w["ridge"], w["gbdt"]]) * n).astype(int)
        if m.sum() != n:
            m[np.argmax(m)] += n - m.sum()
        parts = []
        if m[0]:
            u = self.ens["uncond"]
            parts.append(u[rng.integers(0, u.size, m[0])][None, :].repeat(Zin.shape[0], 0))
        if m[1]:
            (b0, b), _lam, lr = self.ens["ridge"]
            parts.append(lr.sample(b0 + Zin @ b, Zin, int(m[1]), rng))
        if m[2]:
            g, lg = self.ens["gbdt"]
            parts.append(lg.sample(g.predict(Zin), Zin, int(m[2]), rng))
        return np.hstack(parts)

    def _draw_state(
        self,
        h: History,
        t: int,
        obs: Callable[[int], DayObs],
        specs: Sequence[Any],
        tau2: F64,
        n: int,
        rng: np.random.Generator,
    ) -> Draws:
        o = obs(t)
        st = np.full(len(specs), GENUINE, np.int8)
        lr: dict[str, F64] = {}
        x_new: dict[str, F64] = {}
        x_now: dict[str, F64] = {}
        for u in h.data.underlyings:
            s = self.state[u]
            x0 = cache_lsc(h, o, u)
            x_now[u] = x0
            j = s["joint"][rng.integers(0, s["joint"].shape[0], n)]
            lr[u] = j[:, 0]
            if not np.all(np.isfinite(x0)):
                x_new[u] = np.full((n, 4), math.nan)
                continue
            z = s["pp"].transform(_ublock(h, obs, t, u, self.names)[None, :])
            mu = np.array([c[0] + float(z[0] @ c[1]) for c in s["coefs"]])
            x_new[u] = x0[None, :] + mu[None, :] + j[:, 1:]
        S2 = self._spots(h, t, lr)
        iv = np.full((len(specs), n), math.nan)
        for k, (c, own) in enumerate(specs):
            u = c.underlying
            x0 = x_now[u]
            if not np.all(np.isfinite(x0)) or not (math.isfinite(own) and own > 0):
                st[k] = MISSING_INPUT
                continue
            T0 = years(h.data, t, contract=c)
            T1 = max(float(tau2[k]), 1e-6)
            m0 = math.log(c.strike / o.spot[u]) / math.sqrt(T0)
            m1 = np.log(c.strike / S2[u]) / math.sqrt(T1)
            L0 = float(lsc_logvol(x0, np.array([m0]), np.array([T0]), h.data.dt)[0])
            L1 = lsc_logvol(x_new[u], m1, np.full(n, T1), h.data.dt)
            iv[k] = own * np.exp(L1 - L0)
            if not np.all(np.isfinite(iv[k])):
                st[k] = NUMERICAL
        return Draws(S2, iv, 0, st)


def make_ml_methods(names: Sequence[str]) -> dict[str, Method]:
    spec: dict[str, dict[str, Any]] = {
        "ml_direct_ridge": dict(kind="direct", learner="ridge"),
        "ml_direct_quad": dict(kind="direct", learner="quad"),
        "ml_direct_gbdt": dict(kind="direct", learner="gbdt"),
        "ml_direct_gbdt_c": dict(kind="direct", learner="gbdt", constrained=True),
        "ml_direct_gbdt_noscale": dict(kind="direct", learner="gbdt", scale=False),
        "ml_resid_ridge": dict(kind="resid", learner="ridge"),
        "ml_resid_gbdt": dict(kind="resid", learner="gbdt"),
        "ml_state_ridge": dict(kind="state", learner="ridge"),
        "ml_ens": dict(kind="ens", learner="ridge"),
    }
    return {n: MLMethod(n, **spec[n]) for n in names if n in spec}
