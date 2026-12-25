"""Phase 8: Architecture G (ADR-0027, docs/phase8/specification.md). P-measure scenarios of
state variables, then repricing through the validated engines.

Every method maps information up to an origin t to N joint scenarios of the spot of each
underlying and the implied volatility of each target at t + h. The Phase 7 engine reprices
them: Black-Scholes for European contracts, the dividend-aware FD tables for American ones
(early exercise and announced cash dividends included).

* ``g_lsc_var``: VAR(1) of [daily log return, LSC state] per underlying (OLS on training
  days with a state on both ends; refused unless stable), simulated h steps with a residual
  bootstrap that draws the SAME day for every underlying, so returns, level, skew and
  curvature move jointly within and across underlyings;
* ``g_lsc_var_pu``: the same with parameter uncertainty: 20 residual-bootstrap refits of
  the VAR; each scenario uses one of them;
* ``g_lsc_boot``: joint block bootstrap of training h-day windows of (return, LSC change),
  unconditional on today's state (the nonparametric comparison to the VAR);
* ``g_mix``: model averaging, half the scenarios from g_lsc_var, half from g_lsc_boot;
* ``g_heston``: the Q-model state proper. Heston's structural parameters (kappa, theta, xi,
  rho) are calibrated by the Phase 6 calibrator on European quotes of five early training
  days (median over successful fits), and kept for the market. The variance state v_t is
  filtered each day against a COS-built Heston implied-volatility table. A VAR(1) of
  [return, log v] gives P scenarios, and the Heston smile of each scenario state is the
  scenario volatility. American contracts ABSTAIN: no American pricer under 2D Heston dynamics
  has been validated (Phase 6 postponed 2D ADI), and the European smile is not imposed on them.

Scenario volatility of a target with strike K and maturity tau (anchored to its own implied
volatility, which keeps the contract's persistent residual from the model)::

    sigma' = sigma_own(t) * exp(L(x', m', tau') - L(x_t, m_t, tau_t))

L is the model log volatility (LSC or Heston table). Where the own volatility is not
identifiable, sigma' = exp(L(x', m', tau')): the model's own level, a genuine forecast. Where
today's state is missing (no LSC fit, no Heston filter), the target is a MISSING_INPUT.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import RegularGridInterpolator

from amopt.calibration.objectives import CalPoint
from amopt.forecasting.engine import DayObs, History, years
from amopt.forecasting.lsc import lsc_logvol
from amopt.forecasting.methods import (
    ABSTAIN,
    GENUINE,
    MISSING_INPUT,
    NUMERICAL,
    Draws,
    Method,
    Panel,
    cache_lsc,
)
from amopt.models.calibrate import calibrate, make_quotes
from amopt.models.dynamics import Heston
from amopt.pricing.fourier import cos_price
from amopt.pricing.iv import implied_vol

__all__ = ["G_METHODS", "make_g_methods"]

F64 = NDArray[np.float64]
G_METHODS = ("g_lsc_var", "g_lsc_var_pu", "g_lsc_boot", "g_mix", "g_heston")
N_REFITS = 20


def _stable(A: F64) -> float:
    return float(np.max(np.abs(np.linalg.eigvals(A))))


@dataclass
class _Joint:
    """Training sample shared by the LSC methods: per underlying the series Z_d = [r_d, x_d]
    on the days where every underlying has a state on d and d - 1 (so that a bootstrap day is
    a joint draw)."""

    days: NDArray[np.int64]
    Z: dict[str, F64]


def _joint(panel: Panel, min_days: int = 120) -> _Joint:
    ok = np.ones(panel.cutoff + 1, bool)
    for u in panel.ret:
        ok &= np.all(np.isfinite(panel.lsc[u]), axis=1)
    days = np.asarray([d for d in range(23, panel.cutoff + 1) if ok[d] and ok[d - 1]], np.int64)
    if days.size < min_days:
        raise ValueError(f"fewer than {min_days} training days with an LSC state")
    Z = {u: np.column_stack([panel.ret[u], panel.lsc[u]]) for u in panel.ret}
    return _Joint(days, Z)


@dataclass
class _LscBase(Method):
    """Scenario volatilities and statuses from simulated (spot, LSC state) per underlying."""

    def _ivs(
        self,
        h: History,
        o: DayObs,
        specs: Sequence[Any],
        tau2: F64,
        S2: Mapping[str, F64],
        X2: Mapping[str, F64],
        x_now: Mapping[str, F64 | None],
    ) -> tuple[F64, NDArray[np.int8]]:
        n = next(iter(S2.values())).size
        iv = np.full((len(specs), n), math.nan)
        st = np.full(len(specs), GENUINE, np.int8)
        dt = h.data.dt
        for k, (c, own) in enumerate(specs):
            x0 = x_now.get(c.underlying)
            if x0 is None:
                st[k] = MISSING_INPUT
                continue
            S0 = o.spot[c.underlying]
            t0 = tau2[k] + self.H * dt
            m0 = math.log(c.strike / S0) / math.sqrt(t0)
            m1 = np.log(c.strike / S2[c.underlying]) / math.sqrt(max(tau2[k], 1e-6))
            L1 = lsc_logvol(X2[c.underlying], m1, np.full(n, max(tau2[k], dt)), dt)
            if math.isfinite(own) and own > 0:
                L0 = float(lsc_logvol(x0, np.array(m0), np.array(t0), dt))
                iv[k] = own * np.exp(L1 - L0)
            else:
                iv[k] = np.exp(L1)
        return iv, st


@dataclass
class GLscVar(_LscBase):
    pu: bool = False
    _c: dict[str, list[F64]] = field(default_factory=dict)
    _A: dict[str, list[F64]] = field(default_factory=dict)
    _E: dict[str, F64] = field(default_factory=dict)
    _J: _Joint | None = None

    def fit(self, h: History, panel: Panel, H: int) -> None:
        self.H, self._panel = H, panel
        J = _joint(panel)
        self._J = J
        rng = np.random.default_rng(20261223)
        for u, Zu in J.Z.items():
            # regress Z_d on Z_{d-1} over the joint days
            X = np.column_stack([np.ones(J.days.size), Zu[J.days - 1]])
            B, *_ = np.linalg.lstsq(X, Zu[J.days], rcond=None)
            E = Zu[J.days] - X @ B
            c, A = B[0], B[1:].T
            if (ev := _stable(A)) >= 1:
                raise ValueError(f"{self.name}: VAR not justified for {u} (eigenvalue {ev:.3f})")
            self._c[u], self._A[u], self._E[u] = [c], [A], E
            self.diagnostics[f"{u}:max_eig"] = ev
            self.diagnostics[f"{u}:resid_sd"] = [float(v) for v in E.std(axis=0)]
            if self.pu:  # residual-bootstrap refits: parameter uncertainty
                Xl = Zu[J.days - 1]
                for _ in range(N_REFITS):
                    Zs = Xl @ A.T + c + E[rng.integers(0, E.shape[0], E.shape[0])]
                    Bs, *_ = np.linalg.lstsq(X, Zs, rcond=None)
                    As = Bs[1:].T
                    if _stable(As) < 1:
                        self._c[u].append(Bs[0])
                        self._A[u].append(As)
                self.diagnostics[f"{u}:stable_refits"] = len(self._A[u]) - 1
        self.diagnostics["training_days"] = int(J.days.size)

    def simulate(
        self, h: History, t: int, o: DayObs, n: int, rng: np.random.Generator
    ) -> tuple[dict[str, F64], dict[str, F64], dict[str, F64 | None]]:
        assert self._J is not None
        E_idx = rng.integers(0, self._J.days.size, (n, self.H))  # same day for every underlying
        which = rng.integers(0, 10**9, n)
        lr: dict[str, F64] = {}
        X2: dict[str, F64] = {}
        x_now: dict[str, F64 | None] = {}
        for u in self._c:
            x0 = cache_lsc(h, o, u)
            if not np.all(np.isfinite(x0)):
                x_now[u] = None
                lr[u], X2[u] = np.zeros(n), np.full((n, 4), math.nan)
                continue
            x_now[u] = x0
            r0 = float(np.log(h.spot(u)[t] / h.spot(u)[t - 1])) if t > 0 else 0.0
            Z = np.repeat(np.concatenate([[r0], x0])[None, :], n, axis=0)
            k = len(self._A[u])
            pick = which % k if self.pu and k > 1 else np.zeros(n, np.int64)
            cs = np.stack(self._c[u])[pick]
            As = np.stack(self._A[u])[pick]
            cum = np.zeros(n)
            for step in range(self.H):
                Z = cs + np.einsum("nij,nj->ni", As, Z) + self._E[u][E_idx[:, step]]
                cum += Z[:, 0]
            lr[u], X2[u] = cum, Z[:, 1:]
        return lr, X2, x_now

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
        lr, X2, x_now = self.simulate(h, t, o, n, rng)
        S2 = self._spots(h, t, lr)
        iv, st = self._ivs(h, o, specs, tau2, S2, X2, x_now)
        return Draws(S2, iv, 0, st)


@dataclass
class GLscBoot(_LscBase):
    _w: NDArray[np.int64] | None = None

    def fit(self, h: History, panel: Panel, H: int) -> None:
        self.H, self._panel = H, panel
        ok = np.ones(panel.cutoff + 1, bool)
        for u in panel.ret:
            ok &= np.all(np.isfinite(panel.lsc[u]), axis=1)
        w = [i for i in range(22, panel.cutoff - H + 1) if ok[i] and ok[i + H]]
        if len(w) < 60:
            raise ValueError(f"{self.name}: fewer than 60 joint training windows")
        self._w = np.asarray(w, np.int64)
        self.diagnostics["training_windows"] = len(w)

    def simulate(
        self, h: History, t: int, o: DayObs, n: int, rng: np.random.Generator
    ) -> tuple[dict[str, F64], dict[str, F64], dict[str, F64 | None]]:
        assert self._w is not None
        assert self._panel is not None
        w = self._w[rng.integers(0, self._w.size, n)]
        lr: dict[str, F64] = {}
        X2: dict[str, F64] = {}
        x_now: dict[str, F64 | None] = {}
        for u in self._panel.ret:
            x0 = cache_lsc(h, o, u)
            r = self._panel.ret[u]
            lr[u] = np.array([r[i + 1 : i + self.H + 1].sum() for i in w])
            if not np.all(np.isfinite(x0)):
                x_now[u], X2[u] = None, np.full((n, 4), math.nan)
                continue
            x_now[u] = x0
            X2[u] = x0 + (self._panel.lsc[u][w + self.H] - self._panel.lsc[u][w])
        return lr, X2, x_now

    draw = GLscVar.draw


@dataclass
class GMix(_LscBase):
    """Model averaging: n/2 scenarios from each of g_lsc_var and g_lsc_boot."""

    _a: GLscVar | None = None
    _b: GLscBoot | None = None

    def fit(self, h: History, panel: Panel, H: int) -> None:
        self.H, self._panel = H, panel
        self._a, self._b = GLscVar("g_lsc_var"), GLscBoot("g_lsc_boot")
        self._a.fit(h, panel, H)
        self._b.fit(h, panel, H)
        self.diagnostics = {"var": dict(self._a.diagnostics), "boot": dict(self._b.diagnostics)}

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
        assert self._a is not None
        assert self._b is not None
        o = obs(t)
        na = n // 2
        la, Xa, x_now = self._a.simulate(h, t, o, na, rng)
        lb, Xb, _ = self._b.simulate(h, t, o, n - na, rng)
        lr = {u: np.concatenate([la[u], lb[u]]) for u in la}
        X2 = {u: np.concatenate([Xa[u], Xb[u]]) for u in Xa}
        S2 = self._spots(h, t, lr)
        iv, st = self._ivs(h, o, specs, tau2, S2, X2, x_now)
        return Draws(S2, iv, 0, st)


# ------------------------------------------------------------------------- G-Heston
_HESTON_CACHE: dict[str, tuple[Heston, RegularGridInterpolator, dict[str, Any]]] = {}
#: table domain: variance, time to expiry in YEARS, forward moneyness z = ln(K/F)/sqrt(tau)
# The variance domain covers the filtered state and its scenarios (PR #11 review E): at
# 19c8aeb the floor 0.002 censored filtered days and scenario variances fell below it, hidden
# by extrapolation. Log spacing ~0.30 as before; draws outside still return NaN (NUMERICAL).
V_NODES = np.exp(np.linspace(math.log(1e-5), math.log(1.0), 39))
T_YEARS = np.array([1, 2, 3, 5, 7, 10, 15, 21, 30, 42, 55, 70, 90, 120]) / 252.0
Z_NODES = np.linspace(-6.0, 6.0, 37)
CAL_DAYS = 5
TABLE_VERSION = "v3: forward moneyness, r = q = 0, no fill, NaN outside the domain, v in [1e-5, 1]"


def heston_iv_table(m: Heston) -> RegularGridInterpolator:
    """Heston (Q) implied volatility over (log v, tau in years, z = ln(K/F)/sqrt(tau)).

    Under Heston the Black-Scholes implied volatility of a strike at a given forward
    moneyness does not depend on the rate or the yield (both only scale the forward and the
    discount factor), so the table is built with r = q = 0, F = 100, and applied with each
    day's own forward. Prices by COS (Phase 6), inverted by the validated IV solver. A node
    whose price or volatility is not identified stays NaN (never filled); lookups outside
    the domain return NaN (never extrapolated): the caller reports a numerical status."""
    out = np.empty((V_NODES.size, T_YEARS.size, Z_NODES.size))
    for i, v in enumerate(V_NODES):
        hm = Heston(float(v), m.kappa, m.theta, m.xi, m.rho)

        def cf(u: NDArray[np.complex128], T: float, hm: Heston = hm) -> NDArray[np.complex128]:
            return hm.cf(u, T, 0.0, 0.0)

        for j, T in enumerate(T_YEARS):
            for k, z in enumerate(Z_NODES):
                K = 100.0 * math.exp(z * math.sqrt(float(T)))
                call = K >= 100.0
                p = cos_price(cf, 100.0, K, float(T), 0.0, 0.0, is_call=call, N=256, tol=1e-6)
                res = (
                    implied_vol(p.value, 100.0, K, float(T), 0.0, 0.0, is_call=call)
                    if p.ok
                    else None
                )
                out[i, j, k] = res.iv if res is not None and res.ok else math.nan
    return RegularGridInterpolator(
        (np.log(V_NODES), T_YEARS, Z_NODES), out, bounds_error=False, fill_value=math.nan
    )


def _fwd_z(h: History, day: int, u: str, K: F64, S: F64 | float, T: F64) -> F64:
    """Forward moneyness with the zero rate OBSERVED on ``day`` (at or before the cutoff)."""
    T = np.asarray(T, float)
    r = np.array([h.rate(day, float(x)) for x in np.ravel(T)]).reshape(T.shape)
    F = np.asarray(S, float) * np.exp((r - h.data.yield_of(u)) * T)
    return np.asarray(np.log(K / F) / np.sqrt(T))


def _european_quotes(h: History, o: DayObs, u: str) -> tuple[list[Any], float, float, float]:
    """The day's European quotes for calibration, with that day's zero rate at the median
    quoted maturity (the calibrator takes one rate per day)."""
    idx = [i for i, cid in enumerate(o.cids)
           if (c := h.contract(int(cid))).underlying == u and not c.american
           and math.isfinite(o.iv[i]) and o.calib_ok(i)]  # fmt: skip
    if not idx:
        return [], o.spot[u], math.nan, math.nan
    S = o.spot[u]
    q = h.data.yield_of(u)
    r = h.rate(o.day, float(np.median(np.asarray(o.tau)[idx])))
    pts = []
    for i in idx:
        c = h.contract(int(o.cids[i]))
        T = float(o.tau[i])
        F = S * math.exp((r - q) * T)
        k = math.log(c.strike / F)
        pts.append(CalPoint(T, k, float(o.iv[i]), math.nan, math.nan, F, math.exp(-r * T), k >= 0))
    return make_quotes(pts, S, r, q), S, r, q


@dataclass
class GHeston(Method):
    u: str = "IDX"
    _model: Heston | None = None
    _tab: RegularGridInterpolator | None = None
    _B: F64 | None = None
    _E: F64 | None = None
    _logv: F64 | None = None

    def _calibrate(
        self, h: History, obs: Mapping[int, DayObs], first: int, last: int
    ) -> tuple[Heston, RegularGridInterpolator, dict[str, Any]]:
        days = np.linspace(first, last, CAL_DAYS).round().astype(int)
        cal = [(int(d), *_european_quotes(h, obs[int(d)], self.u)) for d in days]
        # keyed by EVERY pricing input of the calibration (quotes, times, spots, rates, yields)
        hk = hashlib.sha256(repr((self.u, TABLE_VERSION, CAL_DAYS)).encode())
        for d, _quotes, S, r, q in cal:
            o = obs[d]
            hk.update(repr((d, S, r, q)).encode())
            hk.update(np.asarray(o.cids).tobytes() + np.nan_to_num(np.asarray(o.iv)).tobytes())
            hk.update(np.nan_to_num(np.asarray(o.tau)).tobytes())
        key = hk.hexdigest()
        if key in _HESTON_CACHE:
            return _HESTON_CACHE[key]
        fits = []
        unidentified = 0  # successful fits whose Jacobian does not identify every parameter
        for _d, quotes, S, r, q in cal:
            if len(quotes) < 8:
                continue
            v0 = float(np.median([qq.point.iv_mid for qq in quotes])) ** 2
            f = calibrate("heston", quotes, S, r, q,
                          starts=[[v0, 2.0, v0, 0.5, -0.5], [v0, 5.0, v0, 1.0, -0.8]],
                          max_nfev=200)  # fmt: skip
            if f.success:
                fits.append(f.params)
                unidentified += f.uncertainty_status != "identified"
        if len(fits) < 3:
            raise ValueError(f"{self.name}: fewer than 3 successful Heston calibrations")
        med = {k: float(np.median([f[k] for f in fits])) for k in ("kappa", "theta", "xi", "rho")}
        m = Heston(med["theta"], med["kappa"], med["theta"], med["xi"], med["rho"])
        tab = heston_iv_table(m)
        # the registered method takes the median of every successful fit, identified or not;
        # how many were not is reported (calibrate.parameter_uncertainty), not acted on
        info = {"params": med, "calibrated_days": [int(d) for d in days], "successful": len(fits),
                "unidentified_successful": unidentified,
                "table": TABLE_VERSION,
                "table_nan_share": float(np.mean(~np.isfinite(tab.values)))}  # fmt: skip
        _HESTON_CACHE[key] = (m, tab, info)
        return _HESTON_CACHE[key]

    def _filter_v(self, h: History, o: DayObs) -> float:
        """Least-squares variance state of the day against the table (cached per day). A
        candidate counts only if the table is finite at EVERY quote (no nansum over a
        candidate-dependent subset); NaN if no candidate is (a numerical failure)."""
        key = f"hv:{self.u}:{id(self._tab)}"
        if key not in o.grids:
            assert self._tab is not None
            idx = [
                i
                for i, c in enumerate(o.cids)
                if h.contract(int(c)).underlying == self.u
                and not h.contract(int(c)).american
                and math.isfinite(o.iv[i])
                and o.calib_ok(i)
            ]
            val = math.nan
            if len(idx) >= 6:
                K = np.array([h.contract(int(o.cids[i])).strike for i in idx])
                T = np.asarray(o.tau)[idx]
                z = _fwd_z(h, o.day, self.u, K, o.spot[self.u], T)
                iv = np.asarray(o.iv)[idx]
                lv = np.linspace(math.log(V_NODES[0]), math.log(V_NODES[-1]), 160)
                pts = np.stack(np.broadcast_arrays(lv[:, None], T[None, :], z[None, :]), -1)
                tv = self._tab(pts.reshape(-1, 3)).reshape(lv.size, -1)
                ok = np.all(np.isfinite(tv), axis=1)
                err = np.where(
                    ok, np.sum((np.where(np.isfinite(tv), tv, 0.0) - iv) ** 2, 1), np.inf
                )
                j = int(np.argmin(err))
                if np.isfinite(err[j]):
                    val = float(lv[j])
                    if 0 < j < lv.size - 1 and np.isfinite(err[j - 1]) and np.isfinite(err[j + 1]):
                        a, b, c = err[j - 1], err[j], err[j + 1]
                        den = a - 2 * b + c
                        off = 0.5 * (a - c) / den if den > 0 else 0.0
                        val = float(lv[j] + off * (lv[1] - lv[0]))
            o.grids[key] = np.array([val])
        return float(o.grids[key][0])

    def fit_with_obs(self, h: History, panel: Panel, H: int, obs: Mapping[int, DayObs]) -> None:
        self.H, self._panel = H, panel
        # the European underlying (IDX in the synthetic markets, SPX on real data)
        eu = [u for u in h.data.underlyings
              if any(c.underlying == u and not c.american for c in h.data.contracts)]  # fmt: skip
        if not eu:
            raise ValueError(f"{self.name}: no European underlying to calibrate Heston on")
        self.u = eu[0]
        self._model, self._tab, info = self._calibrate(h, obs, 22, min(240, panel.cutoff))
        self.diagnostics = {"heston": info}
        lv = np.array([self._filter_v(h, obs[d]) for d in range(panel.cutoff + 1)])
        self._logv = lv
        self.diagnostics["filter_failures"] = int(np.sum(~np.isfinite(lv[22:])))
        edge = (math.log(V_NODES[0]), math.log(V_NODES[-1]))
        self.diagnostics["filter_at_domain_edge"] = int(
            np.sum(
                np.isfinite(lv[22:]) & ((lv[22:] <= edge[0] + 1e-9) | (lv[22:] >= edge[1] - 1e-9))
            )
        )
        r = panel.ret[self.u]
        days = np.asarray([d for d in range(23, panel.cutoff + 1)
                           if math.isfinite(lv[d]) and math.isfinite(lv[d - 1])])  # fmt: skip
        if days.size < 120:
            raise ValueError(f"{self.name}: fewer than 120 filtered training days")
        Z = np.column_stack([r, lv])
        X = np.column_stack([np.ones(days.size), Z[days - 1]])
        B, *_ = np.linalg.lstsq(X, Z[days], rcond=None)
        if (ev := _stable(B[1:].T)) >= 1:
            raise ValueError(f"{self.name}: VAR(1) of (return, log v) not stable ({ev:.3f})")
        self._B, self._E = B, Z[days] - X @ B
        self.diagnostics |= {"max_eig": ev, "training_days": int(days.size)}

    def fit(self, h: History, panel: Panel, H: int) -> None:
        raise ValueError("g_heston needs the day observations: use fit_with_obs")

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
        assert self._B is not None
        assert self._E is not None
        assert self._tab is not None
        o = obs(t)
        lv0 = self._filter_v(h, o)
        st = np.full(len(specs), GENUINE, np.int8)
        iv = np.full((len(specs), n), math.nan)
        pick = rng.integers(0, self._E.shape[0], (n, self.H))
        lr: dict[str, F64] = {u: np.zeros(n) for u in h.data.underlyings}
        if math.isfinite(lv0):
            r0 = float(np.log(h.spot(self.u)[t] / h.spot(self.u)[t - 1])) if t > 0 else 0.0
            Z = np.repeat(np.array([[r0, lv0]]), n, axis=0)
            cum = np.zeros(n)
            for step in range(self.H):
                Z = self._B[0] + Z @ self._B[1:] + self._E[pick[:, step]]
                cum += Z[:, 0]
            lr[self.u] = cum
            lv1 = Z[:, 1]
        S2 = self._spots(h, t, lr)
        for k, (c, own) in enumerate(specs):
            if c.underlying != self.u or c.american:
                st[k] = ABSTAIN  # no validated American (or other-underlying) Heston pricer
                continue
            if not math.isfinite(lv0):
                st[k] = NUMERICAL  # the day's variance filter failed (no finite candidate)
                continue
            T1 = max(float(tau2[k]), 1e-6)
            t0 = years(h.data, t, contract=c)
            z0 = float(
                _fwd_z(h, t, self.u, np.array([c.strike]), o.spot[self.u], np.array([t0]))[0]
            )
            # the scenario forward uses the ORIGIN's curve (frozen; information at t)
            z1 = _fwd_z(h, t, self.u, np.full(n, c.strike), S2[self.u], np.full(n, T1))
            s1 = self._tab(np.column_stack([lv1, np.full(n, T1), z1]))
            if math.isfinite(own) and own > 0:
                s0 = float(self._tab(np.array([[lv0, t0, z0]]))[0])
                iv[k] = own * s1 / s0  # NaN outside the table's domain: NUMERICAL downstream
            else:
                iv[k] = s1
        return Draws(S2, iv, 0, st)


def make_g_methods(names: Sequence[str]) -> dict[str, Method]:
    cls: dict[str, Callable[[str], Method]] = {
        "g_lsc_var": lambda n: GLscVar(n),
        "g_lsc_var_pu": lambda n: GLscVar(n, pu=True),
        "g_lsc_boot": lambda n: GLscBoot(n),
        "g_mix": lambda n: GMix(n),
        "g_heston": lambda n: GHeston(n),
    }
    return {n: cls[n](n) for n in names if n in cls}
