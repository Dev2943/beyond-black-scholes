"""Monte Carlo path simulation under Q for the Phase 6 models, with standard errors.

Schemes (sources read 2026-12-22):

* **Merton**: exact on any time grid. log S jumps by (r - q - lam m - sigma^2/2) dt +
  sigma sqrt(dt) Z + sum of N ~ Poisson(lam dt) normal jumps (N mu_j + delta sqrt(N) Z2).
* **Heston, full-truncation Euler** (Lord, Koekkoek, van Dijk, Quant. Finance 10(2), 2010):
  v+ = max(v, 0) in drift and diffusion; v_{t+dt} = v + kappa(theta - v+) dt + xi sqrt(v+ dt) Zv;
  ln S += (r - q - v+/2) dt + sqrt(v+ dt) Zs, Zs = rho Zv + sqrt(1 - rho^2) Z.
* **Heston, QE** (Andersen 2006/2008, Sections 3.2 and 4.2; read): m, s^2 and psi = s^2/m^2;
  quadratic branch for psi <= psi_c = 1.5 (b^2 = 2/psi - 1 + sqrt(2/psi) sqrt(2/psi - 1),
  a = m/(1 + b^2), v = a (b + Zv)^2), exponential branch otherwise (p = (psi - 1)/(psi + 1),
  beta = (1 - p)/m, v = 0 if U <= p else ln((1 - p)/(1 - U))/beta). Log step:
  ln S += (r - q) dt + K0 + K1 v_t + K2 v_{t+dt} + sqrt(K3 v_t + K4 v_{t+dt}) Z with
  gamma1 = gamma2 = 1/2. Andersen's optional martingale correction is NOT applied; he notes it
  is not needed for rho <= 0, and the resulting bias is measured (study EXP-6-SYN-002).
  The carry (r - q) dt is added to Andersen's driftless log step.
* **Bates**: QE (or Euler) variance as for Heston plus the Merton jump term and its
  compensator -lam m dt.
* **Local volatility**: log-Euler, ln S += (r - q - s^2/2) dt + s sqrt(dt) Z, s = sigma(S, t).

Discrete cash dividends (ADR-0014, model A, spot drop; Phase 6 audit decision): every
simulator takes ``dividends`` = ((ex-date, amount), ...). Each ex-date before the last time must
be one of the recording ``times``; the column at an ex-date holds the CUM-dividend price
S(t_d-), the price an American holder exercises at, and the path continues from
S(t_d+) = S(t_d-) - D. Where S(t_d-) <= D the stock goes to 0 and stays there (limited
liability, ADR-0014 item 5). An ex-date at or after the last time has no effect. With
dividends E[S_T] is no longer S0 e^{(r-q)T}, so the S_T control variate must not be used with
that mean (european_mc refuses ``control_mean`` for dividend paths).

Antithetic variates negate every normal (and use 1 - U for the QE uniforms); standard errors
are then computed from the PAIR averages, so they remain valid. Every result records n paths,
steps and the seed. Randomness is numpy's PCG64 (``default_rng(seed)``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray
from scipy.special import ndtri

from amopt.models.dynamics import Bates, Heston, Merton

__all__ = [
    "MCResult",
    "Paths",
    "european_mc",
    "simulate_heston",
    "simulate_local_vol",
    "simulate_merton",
]

F64 = NDArray[np.float64]
PSI_C = 1.5


@dataclass(frozen=True)
class Paths:
    """Spot (and variance, when the model has one) at ``times`` (times[0] = 0)."""

    times: F64
    S: F64  # (n_paths, len(times))
    v: F64 | None
    antithetic: bool
    seed: int
    scheme: str
    n_steps: int
    dividends: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class MCResult:
    value: float
    se: float
    n_paths: int
    n_steps: int
    seed: int
    method: str
    diagnostics: dict[str, float] = field(default_factory=dict)

    @property
    def ci95(self) -> tuple[float, float]:
        return self.value - 1.96 * self.se, self.value + 1.96 * self.se


def _normals(rng: np.random.Generator, n: int, anti: bool) -> F64:
    if not anti:
        return rng.standard_normal(n)
    h = rng.standard_normal(n // 2)
    return np.concatenate([h, -h])


def _uniforms(rng: np.random.Generator, n: int, anti: bool) -> F64:
    if not anti:
        return rng.random(n)
    h = rng.random(n // 2)
    return np.concatenate([h, 1.0 - h])


def _check(n_paths: int, anti: bool, times: F64) -> None:
    if n_paths <= 1 or (anti and n_paths % 2):
        raise ValueError("n_paths must be > 1 (and even with antithetics)")
    if times[0] != 0 or np.any(np.diff(times) <= 1e-12):
        raise ValueError("times must start at 0 and increase strictly (steps > 1e-12 years)")


def _div_map(times: F64, dividends: Sequence[tuple[float, float]]) -> dict[int, float]:
    """Column index -> cash amount for the ex-dates before the last time."""
    out: dict[int, float] = {}
    last = float(times[-1])
    prev = -math.inf
    for t, d in sorted((float(t), float(d)) for t, d in dividends):
        if not (math.isfinite(t) and math.isfinite(d) and t > 0 and d >= 0) or t <= prev:
            raise ValueError("dividends need increasing finite ex-dates > 0 and amounts >= 0")
        prev = t
        if t >= last:
            continue
        j = int(np.searchsorted(times, t))
        if j >= len(times) or times[j] != t:
            raise ValueError(f"dividend ex-date {t} must be one of the recording times")
        if d > 0:
            out[j] = d
    return out


def _drop(x: F64, D: float) -> F64:
    """Spot drop at an ex-date in log space; S <= D goes to 0 (x = -inf), absorbing."""
    with np.errstate(divide="ignore", invalid="ignore"):
        post = np.exp(x) - D
        return np.where(post > 0, np.log(np.where(post > 0, post, 1.0)), -np.inf)


def simulate_merton(p: Merton, S0: float, r: float, q: float, times: F64, n_paths: int,
                    seed: int, antithetic: bool = True,
                    dividends: Sequence[tuple[float, float]] = ()) -> Paths:  # fmt: skip
    times = np.asarray(times, dtype=np.float64)
    _check(n_paths, antithetic, times)
    dmap = _div_map(times, dividends)
    rng = np.random.default_rng(seed)
    x = np.full(n_paths, math.log(S0))
    out = np.empty((n_paths, len(times)))
    out[:, 0] = S0
    mu = r - q - p.lam * p.m - 0.5 * p.sigma**2
    for j, dt in enumerate(np.diff(times), start=1):
        z = _normals(rng, n_paths, antithetic)
        n = rng.poisson(p.lam * dt, n_paths // 2 if antithetic else n_paths)
        n = np.concatenate([n, n]) if antithetic else n
        z2 = _normals(rng, n_paths, antithetic)
        x = x + mu * dt + p.sigma * math.sqrt(dt) * z + n * p.mu_j + p.delta * np.sqrt(n) * z2
        out[:, j] = np.exp(x)
        if j in dmap:
            x = _drop(x, dmap[j])
    return Paths(times, out, None, antithetic, seed, "merton-exact", len(times) - 1,
                 tuple(dividends))  # fmt: skip


def simulate_heston(model: Heston | Bates, S0: float, r: float, q: float, times: F64,
                    n_paths: int, seed: int, *, steps_per_interval: int = 1,
                    scheme: str = "qe", antithetic: bool = True,
                    dividends: Sequence[tuple[float, float]] = ()) -> Paths:  # fmt: skip
    """Heston (or Bates, when given a Bates model) paths recorded at ``times``."""
    if scheme not in ("qe", "euler_ft"):
        raise ValueError("scheme must be 'qe' or 'euler_ft'")
    times = np.asarray(times, dtype=np.float64)
    _check(n_paths, antithetic, times)
    dmap = _div_map(times, dividends)
    jumps = isinstance(model, Bates)
    h = model.heston if isinstance(model, Bates) else model
    rng = np.random.default_rng(seed)
    k, th, xi, rho = h.kappa, h.theta, h.xi, h.rho
    x = np.full(n_paths, math.log(S0))
    v = np.full(n_paths, h.v0)
    S_out = np.empty((n_paths, len(times)))
    v_out = np.empty((n_paths, len(times)))
    S_out[:, 0], v_out[:, 0] = S0, h.v0
    total = 0
    for j, big in enumerate(np.diff(times), start=1):
        dt = big / steps_per_interval
        for _ in range(steps_per_interval):
            total += 1
            z = _normals(rng, n_paths, antithetic)
            if scheme == "euler_ft":
                zv = _normals(rng, n_paths, antithetic)
                vp = np.maximum(v, 0.0)
                v_new = v + k * (th - vp) * dt + xi * np.sqrt(vp * dt) * zv
                zs = rho * zv + math.sqrt(1 - rho * rho) * z
                x = x + (r - q - 0.5 * vp) * dt + np.sqrt(vp * dt) * zs
                v = v_new
            else:
                e = math.exp(-k * dt)
                m = th + (v - th) * e
                s2 = v * xi * xi * e / k * (1 - e) + th * xi * xi / (2 * k) * (1 - e) ** 2
                psi = s2 / (m * m)
                u = _uniforms(rng, n_paths, antithetic)
                v_new = np.empty(n_paths)
                quad = psi <= PSI_C
                if np.any(quad):
                    ip = 1.0 / psi[quad]
                    b2 = 2 * ip - 1 + np.sqrt(2 * ip) * np.sqrt(2 * ip - 1)
                    a = m[quad] / (1 + b2)
                    v_new[quad] = a * (np.sqrt(b2) + ndtri(u[quad])) ** 2
                ex = ~quad
                if np.any(ex):
                    pp = (psi[ex] - 1) / (psi[ex] + 1)
                    beta = (1 - pp) / m[ex]
                    ue = u[ex]
                    v_new[ex] = np.where(
                        ue <= pp, 0.0, np.log((1 - pp) / np.maximum(1 - ue, 1e-300)) / beta
                    )
                g1 = g2 = 0.5
                K0 = -rho * k * th * dt / xi
                K1 = g1 * dt * (k * rho / xi - 0.5) - rho / xi
                K2 = g2 * dt * (k * rho / xi - 0.5) + rho / xi
                K3 = g1 * dt * (1 - rho * rho)
                K4 = g2 * dt * (1 - rho * rho)
                x = (
                    x
                    + (r - q) * dt
                    + K0
                    + K1 * v
                    + K2 * v_new
                    + np.sqrt(np.maximum(K3 * v + K4 * v_new, 0.0)) * z
                )
                v = v_new
            if jumps:
                assert isinstance(model, Bates)
                nj = rng.poisson(model.lam * dt, n_paths // 2 if antithetic else n_paths)
                nj = np.concatenate([nj, nj]) if antithetic else nj
                zj = _normals(rng, n_paths, antithetic)
                x = x - model.lam * model.m * dt + nj * model.mu_j + model.delta * np.sqrt(nj) * zj
        S_out[:, j] = np.exp(x)
        v_out[:, j] = np.maximum(v, 0.0)
        if j in dmap:
            x = _drop(x, dmap[j])
    name = ("bates-" if jumps else "heston-") + scheme
    return Paths(times, S_out, v_out, antithetic, seed, name, total, tuple(dividends))


def simulate_local_vol(sigma: Callable[[F64, float], F64], S0: float, r: float, q: float,
                       times: F64, n_paths: int, seed: int, *, steps_per_interval: int = 1,
                       antithetic: bool = True,
                       dividends: Sequence[tuple[float, float]] = ()) -> Paths:  # fmt: skip
    times = np.asarray(times, dtype=np.float64)
    _check(n_paths, antithetic, times)
    dmap = _div_map(times, dividends)
    rng = np.random.default_rng(seed)
    x = np.full(n_paths, math.log(S0))
    out = np.empty((n_paths, len(times)))
    out[:, 0] = S0
    t = 0.0
    total = 0
    for j, big in enumerate(np.diff(times), start=1):
        dt = big / steps_per_interval
        for _ in range(steps_per_interval):
            alive = np.isfinite(x)
            s = np.zeros(n_paths)
            s[alive] = sigma(np.exp(x[alive]), t)
            z = _normals(rng, n_paths, antithetic)
            x = x + (r - q - 0.5 * s * s) * dt + s * math.sqrt(dt) * z
            t += dt
            total += 1
        out[:, j] = np.exp(x)
        if j in dmap:
            x = _drop(x, dmap[j])
    return Paths(times, out, None, antithetic, seed, "localvol-log-euler", total,
                 tuple(dividends))  # fmt: skip


def _pair_mean_se(x: F64, anti: bool) -> tuple[float, float]:
    if anti:
        n = len(x) // 2
        x = 0.5 * (x[:n] + x[n:])
    return float(np.mean(x)), float(np.std(x, ddof=1) / math.sqrt(len(x)))


def european_mc(paths: Paths, K: float, r: float, *, call: bool,
                control_mean: float | None = None) -> MCResult:  # fmt: skip
    """Discounted payoff at the last time. With ``control_mean`` = E[S_T] (= S0 e^{(r-q)T}
    under Q), S_T is used as a control variate with the optimal (estimated) coefficient."""
    if control_mean is not None and _div_map(paths.times, paths.dividends):
        raise ValueError("S_T control variate mean S0 e^{(r-q)T} is wrong with cash dividends")
    T = float(paths.times[-1])
    ST = paths.S[:, -1]
    pay = np.maximum(ST - K, 0.0) if call else np.maximum(K - ST, 0.0)
    y = math.exp(-r * T) * pay
    diag: dict[str, float] = {}
    if control_mean is not None:
        c = ST - control_mean
        cov = np.cov(y, c)
        beta = cov[0, 1] / cov[1, 1] if cov[1, 1] > 0 else 0.0
        y = y - beta * c
        diag["control_beta"] = float(beta)
        diag["control_bias_check"] = float(np.mean(ST) - control_mean)
    m, se = _pair_mean_se(y, paths.antithetic)
    return MCResult(m, se, len(ST), paths.n_steps, paths.seed, paths.scheme, diag)
