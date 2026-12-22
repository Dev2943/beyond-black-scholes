"""SSVI surfaces with analytic static-arbitrage conditions (Phase 5C/5D).

Source: Gatheral and Jacquier (2014), Section 4 (arXiv:1204.0646, read 2026-12-22).

SSVI (Definition 4.1, eq. 4.1), with theta_t the ATM total variance:

    w(k, theta) = theta/2 { 1 + rho phi(theta) k + sqrt((phi(theta) k + rho)^2 + 1 - rho^2) }.

Static-arbitrage conditions (Corollary 4.1): the surface is free of static arbitrage if
 (1) d theta_t / dt >= 0;
 (2) 0 <= d/dtheta (theta phi(theta)) <= (1 + sqrt(1 - rho^2)) phi(theta) / rho^2
     (Theorem 4.1; necessary and sufficient for no calendar arbitrage; infinite bound if rho=0);
 (3) theta phi(theta) (1 + |rho|) < 4 and (4) theta phi(theta)^2 (1 + |rho|) <= 4
     (Theorem 4.2; sufficient for no butterfly arbitrage; Lemma 4.2: (3) with <= is necessary).

phi families and what this module derives for each (derivations in docs/phase5/math-spec.md;
they are checked numerically in the tests):

* ``heston``: phi(theta) = (1 - (1 - e^{-lam theta})/(lam theta)) / (lam theta), lam > 0
  (Example 4.1). theta phi increases to 1/lam, so (3) holds for all theta iff
  lam >= (1 + |rho|)/4 (Remark 4.5). (4): theta phi^2 = h(u)^2 / (lam u), u = lam theta,
  h(u) = 1 - (1 - e^{-u})/u, whose supremum over u > 0 is M_HESTON (computed below), so (4)
  holds for all theta iff lam >= M_HESTON (1 + |rho|) / 4. (2): the ratio decreases from 1 and
  stays positive (Example 4.1), and 1 <= (1 + sqrt(1 - rho^2))/rho^2, so (2) always holds.
* ``power``: phi = eta theta^-gamma, eta > 0, gamma in (0, 1) (Example 4.2). (2) holds
  (ratio 1 - gamma). (3) holds iff theta < (4/(eta(1+|rho|)))^{1/(1-gamma)}; (4) holds for
  theta up to (4/(eta^2(1+|rho|)))^{1/(1-2 gamma)} if gamma < 1/2, everywhere iff
  eta^2(1+|rho|) <= 4 if gamma = 1/2, and only above a threshold if gamma > 1/2. So the
  guarantee holds on a bounded theta range, reported as ``theta_range``.
* ``power_mod``: phi = eta / (theta^gamma (1 + theta)^(1-gamma)) (Remark 4.4, eq. 4.5): the
  paper states the surface is free of static arbitrage when eta(1+|rho|) <= 2. This module
  applies that statement for gamma in (0, 1/2] (where theta phi^2 stays bounded as
  theta -> 0, which condition (4) needs; for gamma > 1/2 it diverges) and verifies (2)-(4)
  numerically in the tests.

A guarantee is reported only from these analytic statements, together with the theta range it
covers; points of an evaluation grid are never presented as a proof.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import minimize_scalar

__all__ = ["M_HESTON", "SSVI", "ArbitrageGuarantee", "guarantee", "phi"]

FloatArray = NDArray[np.float64]


def _heston_h(u: float) -> float:
    return 1.0 - (1.0 - math.exp(-u)) / u


_res = minimize_scalar(
    lambda u: -(_heston_h(u) ** 2) / u,
    bounds=(1e-6, 50.0),
    method="bounded",
    options={"xatol": 1e-12},
)
#: sup_{u > 0} h(u)^2 / u for the Heston-like phi (computed at import; about 0.1614)
M_HESTON = float(-_res.fun)


def phi(
    kind: str, theta: ArrayLike, eta: float = 1.0, gamma: float = 0.5, lam: float = 1.0
) -> FloatArray:
    th = np.asarray(theta, dtype=np.float64)
    if kind == "heston":
        u = lam * th
        return (1.0 - (1.0 - np.exp(-u)) / u) / u
    if kind == "power":
        return eta * th ** (-gamma)
    if kind == "power_mod":
        return eta / (th**gamma * (1.0 + th) ** (1.0 - gamma))
    raise ValueError(f"unknown phi {kind!r}")


@dataclass(frozen=True)
class ArbitrageGuarantee:
    free: bool  # conditions (2)-(4) hold for every theta in theta_range (analytic)
    theta_range: tuple[float, float]  # where the guarantee holds (may be (0, inf))
    reason: str


def guarantee(
    kind: str, rho: float, eta: float = 1.0, gamma: float = 0.5, lam: float = 1.0
) -> ArbitrageGuarantee:
    """Analytic Corollary 4.1 conditions (2)-(4) for a phi family (condition (1), theta_t
    nondecreasing, is a property of the fitted theta_t and is checked by the caller)."""
    a = 1.0 + abs(rho)
    inf = math.inf
    if kind == "heston":
        need = max(1.0, M_HESTON) * a / 4.0
        ok = lam >= need
        return ArbitrageGuarantee(
            ok,
            (0.0, inf) if ok else (0.0, 0.0),
            f"lambda {lam:.4g} {'>=' if ok else '<'} {need:.4g} = max(1, M_HESTON)(1+|rho|)/4",
        )
    if kind == "power":
        if not 0 < gamma < 1:
            return ArbitrageGuarantee(False, (0.0, 0.0), "gamma must be in (0, 1)")
        hi3 = (4.0 / (eta * a)) ** (1.0 / (1.0 - gamma))  # (3) strict: theta < hi3
        if gamma < 0.5:
            lo4, hi4 = 0.0, (4.0 / (eta**2 * a)) ** (1.0 / (1.0 - 2.0 * gamma))
        elif gamma == 0.5:
            lo4, hi4 = (0.0, inf) if eta**2 * a <= 4.0 else (0.0, 0.0)
        else:
            lo4, hi4 = (eta**2 * a / 4.0) ** (1.0 / (2.0 * gamma - 1.0)), inf
        lo, hi = max(0.0, lo4), min(hi3, hi4)
        ok = hi > lo
        return ArbitrageGuarantee(
            ok, (lo, hi) if ok else (0.0, 0.0), "power law: guarantee only on a bounded theta range"
        )
    if kind == "power_mod":
        ok = 0 < gamma <= 0.5 and eta * a <= 2.0
        return ArbitrageGuarantee(
            ok,
            (0.0, inf) if ok else (0.0, 0.0),
            "Remark 4.4: eta(1+|rho|) <= 2 (applied for gamma in (0, 1/2])",
        )
    raise ValueError(f"unknown phi {kind!r}")


@dataclass(frozen=True)
class SSVI:
    """An SSVI surface: global (rho, phi family and its parameters) and ATM total variances
    theta_i at maturities t_i (strictly increasing t; theta must be nondecreasing)."""

    rho: float
    kind: str
    eta: float
    gamma: float
    lam: float
    t: tuple[float, ...]
    theta: tuple[float, ...]

    def __post_init__(self) -> None:
        if self.kind not in ("heston", "power", "power_mod"):
            raise ValueError(f"unknown phi family {self.kind!r}")
        if not (math.isfinite(self.rho) and -1 < self.rho < 1):
            raise ValueError("|rho| < 1 required")
        if len(self.t) != len(self.theta) or not self.t:
            raise ValueError("t and theta must be non-empty and of equal length")
        if not all(math.isfinite(x) and x > 0 for x in self.t):
            raise ValueError("maturities must be positive and finite")
        if any(b <= a for a, b in zip(self.t, self.t[1:], strict=False)):
            raise ValueError("maturities must be strictly increasing")
        if not all(math.isfinite(th) and th > 0 for th in self.theta):
            raise ValueError("theta must be > 0 and finite")
        # parameter domains of the phi families (Gatheral-Jacquier Examples 4.1, 4.2, Remark 4.4)
        if self.kind == "heston":
            if not (math.isfinite(self.lam) and self.lam > 0):
                raise ValueError("Heston-like phi needs lambda > 0")
        else:
            if not (math.isfinite(self.eta) and self.eta > 0):
                raise ValueError("power-law phi needs eta > 0")
            if not (math.isfinite(self.gamma) and 0 < self.gamma < 1):
                raise ValueError("power-law phi needs gamma in (0, 1)")

    def phi(self, theta: ArrayLike) -> FloatArray:
        return phi(self.kind, theta, self.eta, self.gamma, self.lam)

    def w_theta(self, k: ArrayLike, theta: float) -> FloatArray:
        kk = np.asarray(k, dtype=np.float64)
        p = float(self.phi(theta))
        r = self.rho
        return 0.5 * theta * (1 + r * p * kk + np.sqrt((p * kk + r) ** 2 + 1 - r * r))

    def w(self, k: ArrayLike, i: int) -> FloatArray:
        """Total variance on the i-th fitted slice."""
        return self.w_theta(k, self.theta[i])

    def w_fn(self, i: int) -> Callable[[FloatArray], FloatArray]:
        """The i-th slice as a function of k."""

        def f(k: FloatArray) -> FloatArray:
            return self.w(k, i)

        return f

    @property
    def calendar_monotone(self) -> bool:
        """Condition (1) on the fitted nodes (theta_i nondecreasing)."""
        return all(b >= a for a, b in zip(self.theta, self.theta[1:], strict=False))

    def guarantee(self) -> ArbitrageGuarantee:
        g = guarantee(self.kind, self.rho, self.eta, self.gamma, self.lam)
        lo, hi = g.theta_range
        inside = all(lo < th < hi or (hi == math.inf and th > lo) for th in self.theta)
        if not self.calendar_monotone:
            return ArbitrageGuarantee(False, g.theta_range, "theta_t is not nondecreasing")
        if g.free and not inside:
            return ArbitrageGuarantee(
                False, g.theta_range, "a fitted theta lies outside the guaranteed range"
            )
        return g
