"""Phase 7 forecasting methods (all under P; ``measure = "P"``).

Every method maps information up to an origin t to N joint scenarios of (spot of every
underlying at t + h, implied volatility of every target contract at t + h); the engine
reprices them identically (:func:`amopt.forecasting.engine.reprice`). Methods:

* persistence: the last observed mid (a point mass), no scenarios;
* frozen_iv: bootstrap of historical h-day (dividend-adjusted) log returns; the contract's
  own implied volatility today;
* sticky_strike / sticky_moneyness / sticky_delta: the same draws; today's surface at the
  same strike and new maturity / at the scenario moneyness ln(K/S')/sqrt(tau') / at the same
  Black delta;
* historical_joint: the same historical windows; sticky-moneyness plus the same window's
  change of the log-IV grid;
* garch: GARCH(1,1) filtered historical simulation; sticky-moneyness times
  exp(beta * change of log GARCH vol), beta by training regression;
* pca: joint bootstrap of daily return and PC-score residuals, scores AR(1); sticky-
  moneyness plus the PC reconstruction of the change;
* var: VAR(p) on [return, PC1..PC3], BIC lag, residual-vector bootstrap, only if stable;
  as pca, from the VAR's PC paths;
* har_rv: normal with the HAR-RV forecast variance, standardised by resampled r/sqrt(RV);
  sticky-moneyness times exp(beta * change of predicted log RV / 2).

The frozen and sticky rules share the SAME bootstrap windows (identical draws); the
historical-joint method uses the same windows too, so it differs from sticky-moneyness only by
the surface change. Spot scenarios subtract cash dividends with ex-dates in (t, t + h] from
the information-time dividend schedule (the same for every method). Windows and fitted
parameters come only from data up to the fit cutoff (the fold's training end, before the
embargo); the state at the origin comes from data up to the origin.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from amopt.forecasting.engine import DayObs, History, dividend_schedule
from amopt.forecasting.lsc import lsc_fit
from amopt.forecasting.surface import Surface, grid_values
from amopt.forecasting.timeseries import (
    AR1,
    GARCH,
    HAR,
    PCA,
    VAR,
    fit_ar1,
    fit_garch,
    fit_har,
    fit_pca,
    fit_var,
)

__all__ = [
    "FALLBACK",
    "GENUINE",
    "METHODS",
    "MISSING_INPUT",
    "M_NODES",
    "STATUS_NAMES",
    "TAU_DAYS",
    "WINDOW_POLICIES",
    "Method",
    "Panel",
    "build_panel",
    "make_methods",
]

F64 = NDArray[np.float64]
M_NODES = (-1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5)
TAU_DAYS = (10, 21, 42)
ATM = (M_NODES.index(0.0), TAU_DAYS.index(21))

#: per-target forecast status (Draws.status; the evaluator adds the last four)
GENUINE, FALLBACK, MISSING_INPUT, NUMERICAL, ABSTAIN, ERROR, NOT_FITTED = range(7)
STATUS_NAMES = (
    "genuine",  # the method's own model produced the forecast
    "fallback",  # an input of the model was missing; frozen IV was used in its place
    "missing_input",  # a required input was missing; no forecast
    "numerical",  # inputs present, but the forecast is not finite
    "abstain",  # the method declines this target by design
    "error",  # the method raised at this origin
    "not_fitted",  # the method could not be fitted on this fold
)
#: which training windows a bootstrap may use. "grid_complete" (the Phase 7 registered runs):
#: windows whose both ends have a complete surface grid for EVERY underlying, for every
#: method. "returns_only": the frozen and sticky rules, GARCH and HAR-RV use every window of
#: returns (they never read the grid at a window), so their training sample no longer
#: depends on surface estimation; historical_joint, pca and var still need complete grids.
WINDOW_POLICIES = ("grid_complete", "returns_only")


@dataclass
class Panel:
    """Per-underlying daily series up to a cutoff (all information available by then)."""

    cutoff: int
    ret: dict[str, F64]  # dividend-adjusted daily log returns, ret[u][d] = return into day d
    grid: dict[str, F64]  # (days, nodes) log IV on the (m, tau) grid; NaN rows: no surface
    rv: dict[str, tuple[F64, str] | None]
    lsc: dict[str, F64] = field(default_factory=dict)  # (days, 4) LSC state; NaN: none


def _grid(s: Surface | None, dt: float) -> F64:
    if s is None:
        return np.full(len(M_NODES) * len(TAU_DAYS), math.nan)
    return grid_values(s, M_NODES, [d * dt for d in TAU_DAYS]).ravel()


def build_panel(h: History, obs: Mapping[int, DayObs], cutoff: int) -> Panel:
    if cutoff > h.cutoff:
        raise ValueError("panel cutoff after the history cutoff")
    data = h.data
    ret, grid, rv, lsc = {}, {}, {}, {}
    for u in data.underlyings:
        ret[u] = adjusted_returns(h, u, cutoff)
        grid[u] = np.vstack([_cache_grid(obs[d], u, data.dt) for d in range(cutoff + 1)])
        rvv = h.realized_variance(u)
        rv[u] = None if rvv is None else (rvv[0][: cutoff + 1], rvv[1])
        lsc[u] = np.vstack([cache_lsc(h, obs[d], u) for d in range(cutoff + 1)])
    return Panel(cutoff, ret, grid, rv, lsc)


def cache_lsc(h: History, o: DayObs, u: str) -> F64:
    """The day's LSC state of ``u`` (NaN if not identified), from that day's quotes only."""
    key = f"lsc:{u}"
    if key not in o.grids:
        idx = [
            i for i, c in enumerate(o.cids) if h.contract(int(c)).underlying == u and o.calib_ok(i)
        ]
        K = np.array([h.contract(int(o.cids[i])).strike for i in idx])
        tau = np.asarray(o.tau)[idx]
        m = np.log(K / o.spot[u]) / np.sqrt(np.maximum(tau, 1e-12))
        x = lsc_fit(m, tau, np.asarray(o.iv)[idx], h.data.dt)
        o.grids[key] = x if x is not None else np.full(4, math.nan)
    return o.grids[key]


def _cache_grid(o: DayObs, u: str, dt: float) -> F64:
    if u not in o.grids:
        o.grids[u] = _grid(o.surface.get(u), dt)
    return o.grids[u]


def adjusted_returns(h: History, u: str, upto: int) -> F64:
    """Dividend-adjusted daily log returns up to ``upto`` (r[d] = return into day d)."""
    S = h.spot(u)[: upto + 1]
    divs = {d.ex_day: d.amount for d in h.dividends_known(u, upto) if d.ex_day <= upto}
    r = np.zeros(S.size)
    for d in range(1, S.size):
        r[d] = math.log((S[d] + divs.get(d, 0.0)) / S[d - 1])
    return r


def _interp_grid(dG: F64, m: F64, tau_days: F64) -> F64:
    """Bilinear interpolation of grid changes (n_draws, nodes) at (m, tau) per draw."""
    G = dG.reshape(dG.shape[0], len(M_NODES), len(TAU_DAYS))
    mm = np.clip(m, M_NODES[0], M_NODES[-1])
    tt = np.clip(tau_days, TAU_DAYS[0], TAU_DAYS[-1])
    mi = np.clip(np.searchsorted(M_NODES, mm) - 1, 0, len(M_NODES) - 2)
    ti = np.clip(np.searchsorted(TAU_DAYS, tt) - 1, 0, len(TAU_DAYS) - 2)
    m0, m1 = np.asarray(M_NODES)[mi], np.asarray(M_NODES)[mi + 1]
    t0, t1 = np.asarray(TAU_DAYS)[ti], np.asarray(TAU_DAYS)[ti + 1]
    a = (mm - m0) / (m1 - m0)
    b = (tt - t0) / (t1 - t0)
    idx = np.arange(G.shape[0])
    g00, g10 = G[idx, mi, ti], G[idx, mi + 1, ti]
    g01, g11 = G[idx, mi, ti + 1], G[idx, mi + 1, ti + 1]
    return np.asarray((1 - a) * (1 - b) * g00 + a * (1 - b) * g10 + (1 - a) * b * g01 + a * b * g11)


@dataclass
class Draws:
    spot: dict[str, F64]
    iv: F64  # (n_targets, n_draws)
    numerical_failures: int = 0  # target-draws on a fallback or not converged (legacy count)
    status: NDArray[np.int8] | None = None  # (n_targets,) GENUINE / FALLBACK / MISSING_INPUT
    #: (n_targets, n_draws) PRICE draws of a direct method (Phase 9); used as they are, never
    #: repriced or clipped by the evaluator. None: the evaluator reprices (spot, iv).
    price: F64 | None = None
    #: target-draws outside the partial price bounds known at the origin (Phase 9 constraints)
    bound_violations: int = 0


@dataclass
class Method:
    name: str
    measure: str = "P"
    diagnostics: dict[str, Any] = field(default_factory=dict)
    _windows: NDArray[np.int64] | None = None
    _panel: Panel | None = None
    H: int = 1
    window_policy: str = "grid_complete"
    #: True if the method reads the surface grid at the ends of its training windows
    needs_grid = False

    # --------------------------------------------------------------- shared helpers
    def fit(self, h: History, panel: Panel, H: int) -> None:
        """Training: the bootstrap windows [i, i + H] inside the panel (ending <= cutoff)."""
        if self.window_policy not in WINDOW_POLICIES:
            raise ValueError(f"window_policy must be one of {WINDOW_POLICIES}")
        self.H, self._panel = H, panel
        ok = np.ones(panel.cutoff + 1, bool)
        use_grid = self.window_policy == "grid_complete" or self.needs_grid
        for g in panel.grid.values() if use_grid else ():
            ok &= np.all(np.isfinite(g), axis=1)
        starts = [i for i in range(22, panel.cutoff - H + 1) if ok[i] and ok[i + H]]
        if len(starts) < 30:
            raise ValueError(f"{self.name}: fewer than 30 complete training windows")
        self._windows = np.asarray(starts)
        self.diagnostics["training_windows"] = len(starts)
        self.diagnostics["window_policy"] = self.window_policy

    def _boot_returns(
        self, n: int, rng: np.random.Generator
    ) -> tuple[NDArray[np.int64], dict[str, F64]]:
        assert self._windows is not None
        assert self._panel is not None
        w = self._windows[rng.integers(0, self._windows.size, n)]
        out = {
            u: np.array([r[i + 1 : i + self.H + 1].sum() for i in w])
            for u, r in self._panel.ret.items()
        }
        return w, out

    def _spots(self, h: History, t: int, logret: Mapping[str, F64]) -> dict[str, F64]:
        out = {}
        for u, lr in logret.items():
            S0 = float(h.spot(u)[t])
            # expected ex-dates in (t, t + H], known or estimated on t (never realized ones)
            divs = sum(a for _, a in dividend_schedule(h, u, t, t, t + self.H + 1))
            out[u] = np.maximum(S0 * np.exp(lr) - divs, 1e-8)
        return out

    @staticmethod
    def _base_iv(
        rule: str, obs: DayObs, specs: Sequence[Any], tau2: F64, S2: Mapping[str, F64], dt: float
    ) -> tuple[F64, int, NDArray[np.int8]]:
        """Today's-surface rule for every target and draw, vectorised per underlying. Returns
        the volatilities, the legacy failure count, and each target's status: FALLBACK where
        a surface rule had no surface for that underlying today (frozen IV is used in its
        place), MISSING_INPUT where frozen IV itself is unavailable (the contract's own IV
        today is not identifiable; the volatilities are NaN)."""
        del dt
        n = next(iter(S2.values())).size
        out = np.empty((len(specs), n))
        status = np.full(len(specs), GENUINE, np.int8)
        fails = 0
        by_u: dict[str, list[int]] = {}
        for k, (c, _) in enumerate(specs):
            by_u.setdefault(c.underlying, []).append(k)
        for u, ks in by_u.items():
            idx = np.asarray(ks)
            s = obs.surface.get(u)
            K = np.array([specs[k][0].strike for k in ks])[:, None]
            T = tau2[idx][:, None]
            iv0 = np.array([specs[k][1] for k in ks])[:, None]
            if rule == "frozen" or s is None:
                fails += 0 if rule == "frozen" else len(ks) * n
                if rule != "frozen":
                    status[idx] = FALLBACK
                out[idx] = np.broadcast_to(iv0, (len(ks), n))
                missing = ~np.isfinite(iv0[:, 0])
                status[idx[missing]] = MISSING_INPUT
            elif rule == "sticky_strike":
                out[idx] = np.broadcast_to(s.at_strike(K, T, obs.spot[u]), (len(ks), n))
            elif rule == "sticky_moneyness":
                out[idx] = s.at_strike(K, T, S2[u][None, :])
            elif rule == "sticky_delta":
                v, nc = s.sticky_delta(K, T, S2[u][None, :])
                out[idx] = v
                fails += nc
            else:
                raise ValueError(rule)
        return out, fails, status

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
        raise NotImplementedError


class SurfaceRule(Method):
    """frozen / sticky_strike / sticky_moneyness / sticky_delta on bootstrap spot draws."""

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
        rule = {"frozen_iv": "frozen"}.get(self.name, self.name)
        _, lr = self._boot_returns(n, rng)
        S2 = self._spots(h, t, lr)
        iv, f, st = self._base_iv(rule, obs(t), specs, tau2, S2, h.data.dt)
        return Draws(S2, iv, f, st)


class HistoricalJoint(Method):
    needs_grid = True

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
        assert self._panel is not None
        w, lr = self._boot_returns(n, rng)
        S2 = self._spots(h, t, lr)
        iv, f, st = self._base_iv("sticky_moneyness", obs(t), specs, tau2, S2, h.data.dt)
        for k, (c, _) in enumerate(specs):
            g = self._panel.grid[c.underlying]
            dG = g[w + self.H] - g[w]
            m = np.log(c.strike / S2[c.underlying]) / np.sqrt(max(tau2[k], 1e-6))
            iv[k] *= np.exp(_interp_grid(dG, m, np.full(n, tau2[k] / h.data.dt)))
        return Draws(S2, iv, f, st)


class GarchMethod(Method):
    _g: dict[str, GARCH]
    _beta: dict[str, float]

    def fit(self, h: History, panel: Panel, H: int) -> None:
        super().fit(h, panel, H)
        self._g, self._beta = {}, {}
        for u, r in panel.ret.items():
            g = fit_garch(r[1:])
            self._g[u] = g
            lv = 0.5 * np.log(g.sigma2)  # log conditional vol for return d (index d-1)
            atm = panel.grid[u][1:, ATM[0] * len(TAU_DAYS) + ATM[1]]
            ok = np.isfinite(atm)
            x = lv[H:] - lv[:-H]
            y = atm[H:] - atm[:-H]
            m = ok[H:] & ok[:-H]
            self._beta[u] = float(np.dot(x[m], y[m]) / max(np.dot(x[m], x[m]), 1e-12))
            self.diagnostics[f"{u}:persistence"] = g.persistence
            self.diagnostics[f"{u}:converged"] = g.converged
            self.diagnostics[f"{u}:iv_beta"] = self._beta[u]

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
        assert self._panel is not None
        lr, dl = {}, {}
        idx = rng.integers(0, 10**9)
        for u, g in self._g.items():
            r = adjusted_returns(h, u, t)
            c = self._panel.cutoff
            v = float(g.sigma2[-1])  # variance of the return into day c
            for d in range(c + 1, t + 1):  # filter forward to the origin (data up to t)
                v = g.next_var(float(r[d - 1]), v)
            sub = np.random.default_rng(int(idx))  # same residual indices for every underlying
            cum, v_end = g.simulate(self.H, n, sub, float(r[t]), v)
            lr[u] = cum
            dl[u] = 0.5 * (np.log(v_end) - math.log(g.next_var(float(r[t]), v)))
        S2 = self._spots(h, t, lr)
        iv, f, st = self._base_iv("sticky_moneyness", obs(t), specs, tau2, S2, h.data.dt)
        for k, (c_, _) in enumerate(specs):
            iv[k] *= np.exp(self._beta[c_.underlying] * dl[c_.underlying])
        return Draws(S2, iv, f, st)


class FactorMethod(Method):
    """pca (diagonal AR(1) on PC levels) or var (VAR on [return, PCs])."""

    _pca: dict[str, PCA]
    _ar: dict[str, list[AR1]]
    _var: dict[str, VAR]
    _resid_days: NDArray[np.int64]
    needs_grid = True

    def fit(self, h: History, panel: Panel, H: int) -> None:
        super().fit(h, panel, H)
        days = np.arange(23, panel.cutoff + 1)
        ok = np.ones(days.size, bool)
        for g in panel.grid.values():
            ok &= np.all(np.isfinite(g[days]), axis=1) & np.all(np.isfinite(g[days - 1]), axis=1)
        days = days[ok]
        self._resid_days = days
        self._pca, self._ar, self._var = {}, {}, {}
        for u, g in panel.grid.items():
            p = fit_pca(g[days] - g[days - 1], k=3)
            self._pca[u] = p
            sc = g[days] @ p.loadings  # PC scores of the grid LEVELS
            self.diagnostics[f"{u}:explained"] = [float(x) for x in p.explained]
            if self.name == "pca":
                self._ar[u] = [fit_ar1(sc[:, j]) for j in range(3)]
                self.diagnostics[f"{u}:ar1_phi"] = [a.phi for a in self._ar[u]]
            else:
                Y = np.column_stack([panel.ret[u][days], sc])
                v = fit_var(Y, p_max=3)
                self._var[u] = v
                self.diagnostics[f"{u}:var_lag"] = v.p
                self.diagnostics[f"{u}:var_max_eig"] = v.max_eig
                if not v.stable:
                    raise ValueError(
                        f"var: not justified for {u} (companion eigenvalue {v.max_eig:.3f} >= 1)"
                    )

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
        assert self._panel is not None
        lr, dsc = {}, {}
        shared = rng.integers(0, 10**9)
        for u, p in self._pca.items():
            g_now = _cache_grid(obs(t), u, h.data.dt)
            s_now = g_now @ p.loadings
            sub = np.random.default_rng(int(shared))  # same residual days for every underlying
            if self.name == "pca":
                ars = self._ar[u]
                pick = sub.integers(0, ars[0].resid.size, (n, self.H))
                s = np.repeat(s_now[None, :], n, axis=0)
                for step in range(self.H):
                    e = np.column_stack([a.resid[pick[:, step]] for a in ars])
                    s = np.column_stack([a.c + a.phi * s[:, j] for j, a in enumerate(ars)]) + e
                # the return of the same transition day as each resampled residual
                lr[u] = self._panel.ret[u][self._resid_days[1:][pick]].sum(axis=1)
            else:
                v = self._var[u]
                rr = adjusted_returns(h, u, t)
                lags = range(t - v.p + 1, t + 1)
                Yh = np.column_stack(
                    [
                        rr[list(lags)],
                        np.vstack([_cache_grid(obs(d), u, h.data.dt) for d in lags]) @ p.loadings,
                    ]
                )
                path = v.simulate(Yh, self.H, n, sub)
                lr[u] = path[:, :, 0].sum(axis=1)
                s = path[:, -1, 1:]
            dsc[u] = (s - s_now) @ p.loadings.T  # (n, nodes) change of the log-IV grid
        S2 = self._spots(h, t, lr)
        iv, f, st = self._base_iv("sticky_moneyness", obs(t), specs, tau2, S2, h.data.dt)
        for k, (c, _) in enumerate(specs):
            if not np.all(np.isfinite(dsc[c.underlying])):
                # the state (today's grid, or a VAR lag) is missing: no factor forecast
                st[k] = MISSING_INPUT
            m = np.log(c.strike / S2[c.underlying]) / np.sqrt(max(tau2[k], 1e-6))
            iv[k] *= np.exp(_interp_grid(dsc[c.underlying], m, np.full(n, tau2[k] / h.data.dt)))
        return Draws(S2, iv, f, st)


class HarMethod(Method):
    _har: dict[str, HAR]
    _z: dict[str, F64]
    _beta: dict[str, float]

    def fit(self, h: History, panel: Panel, H: int) -> None:
        super().fit(h, panel, H)
        self._har, self._z, self._beta = {}, {}, {}
        for u in panel.ret:
            rv = panel.rv[u]
            if rv is None:
                raise ValueError(f"har_rv: no realized-variance series for {u}")
            # day 0 has no intraday returns (RV = 0): the series starts on day 1
            hm = fit_har(rv[0][1:], H, rv[1])
            self._har[u] = hm
            self._z[u] = panel.ret[u][1:] / np.sqrt(rv[0][1:])
            lrv = np.log(rv[0][1:])
            pred = np.array([hm.predict(lrv[: k + 1]) for k in range(21, lrv.size)])
            atm = panel.grid[u][1:][21:, ATM[0] * len(TAU_DAYS) + ATM[1]]
            x = 0.5 * (pred - lrv[21:])
            m = np.isfinite(atm[H:]) & np.isfinite(atm[:-H])
            y = atm[H:] - atm[:-H]
            xx = x[:-H]
            self._beta[u] = float(np.dot(xx[m], y[m]) / max(np.dot(xx[m], xx[m]), 1e-12))
            self.diagnostics[f"{u}:har_r2"] = hm.r2
            self.diagnostics[f"{u}:iv_beta"] = self._beta[u]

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
        lr, dl = {}, {}
        pick_e = rng.integers(0, 10**9)
        pick_z = rng.integers(0, 10**9)
        for u, hm in self._har.items():
            rvv = h.realized_variance(u)
            assert rvv is not None
            lrv = np.log(rvv[0][1 : t + 1])
            mu = hm.predict(lrv)
            e = hm.resid[np.random.default_rng(int(pick_e)).integers(0, hm.resid.size, n)]
            z = self._z[u][
                np.random.default_rng(int(pick_z)).integers(0, self._z[u].size, (n, self.H))
            ]
            daily_var = np.exp(mu + e)
            lr[u] = (np.sqrt(daily_var)[:, None] * z).sum(axis=1)
            dl[u] = 0.5 * (mu + e - lrv[-1])
        S2 = self._spots(h, t, lr)
        iv, f, st = self._base_iv("sticky_moneyness", obs(t), specs, tau2, S2, h.data.dt)
        for k, (c, _) in enumerate(specs):
            iv[k] *= np.exp(self._beta[c.underlying] * dl[c.underlying])
        return Draws(S2, iv, f, st)


METHODS = (
    "persistence",
    "frozen_iv",
    "sticky_strike",
    "sticky_moneyness",
    "sticky_delta",
    "historical_joint",
    "garch",
    "pca",
    "var",
    "har_rv",
)


def make_methods(
    names: Sequence[str] = METHODS, window_policy: str = "grid_complete"
) -> dict[str, Method]:
    cls: dict[str, type[Method]] = {
        "frozen_iv": SurfaceRule,
        "sticky_strike": SurfaceRule,
        "sticky_moneyness": SurfaceRule,
        "sticky_delta": SurfaceRule,
        "historical_joint": HistoricalJoint,
        "garch": GarchMethod,
        "pca": FactorMethod,
        "var": FactorMethod,
        "har_rv": HarMethod,
    }
    out = {n: cls[n](n) for n in names if n in cls}
    for m in out.values():
        m.window_policy = window_policy
    return out
