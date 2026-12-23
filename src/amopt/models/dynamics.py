"""Merton, Heston and Bates under Q: parameters, characteristic functions, series prices.

Sources (read 2026-12-22 unless stated):

* **Merton (1976)**, J. Financial Economics 3, 125-144: lognormal jumps; the European price is a
  Poisson mixture of Black-Scholes prices (the Phase 5 synthetic truth uses the same formula,
  checked there against parity, the lambda = 0 limit and Monte Carlo).
* **Heston (1993)**, RFS 6(2): the model. The original paper was NOT read; the characteristic
  function is the "phi_2" form of **Albrecher, Mayer, Schoutens, Tistaert (2007), "The little
  Heston trap"** (read), which they show stays continuous (no branch-cut crossing) on the full
  parameter space, while Heston's original form ("phi_1") becomes discontinuous at long
  maturities:
      d   = sqrt((rho xi i u - kappa)^2 + xi^2 (i u + u^2))
      g2  = (kappa - rho xi i u - d) / (kappa - rho xi i u + d)
      ln phi = i u (r - q) T
               + theta kappa / xi^2 [ (kappa - rho xi i u - d) T - 2 ln((1 - g2 e^{-dT})/(1 - g2)) ]
               + v0 / xi^2 (kappa - rho xi i u - d) (1 - e^{-dT}) / (1 - g2 e^{-dT})
  (their eta is our theta, their lambda our xi, sigma0^2 our v0), with the principal square
  root (Re d >= 0).
* **Bates (1996)**, RFS 9(1), 69-107 (read): Heston variance with lognormal jumps in the spot,
  ln(1 + k) ~ N(ln(1 + kbar) - delta^2/2, delta^2) under Q, intensity lambda, drift
  compensated by -lambda kbar. The jump part of the log-price generating function is
  lambda T [(1 + kbar)^phi e^{delta^2 (phi^2 - phi)/2} - 1] (Appendix, A6). Here the jump law
  is written with mu_j = ln(1 + kbar) - delta^2/2, so with phi = i u the factor is
  exp(lambda T (exp(i u mu_j - delta^2 u^2 / 2) - 1) - i u lambda kbar T), the same Merton jump
  factor; Bates with lambda = 0 is Heston, and with xi -> 0, v0 = theta it tends to Merton.

All characteristic functions are of X = ln(S_T / S_0) under Q, including the drift (r - q) T.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import pdtrc

from amopt.models.base import Measure, ModelError, check_finite, check_positive
from amopt.pricing.bsm import PriceStatus, bsm_price

__all__ = ["Bates", "Heston", "Merton", "merton_series_price"]

C128 = NDArray[np.complex128]


@dataclass(frozen=True)
class Merton:
    """Merton jump diffusion under Q: dS/S = (r - q - lam m) dt + sigma dW + (e^J - 1) dN,
    J ~ N(mu_j, delta^2), m = E[e^J - 1]."""

    sigma: float
    lam: float
    mu_j: float
    delta: float
    measure: Measure = "Q"

    def __post_init__(self) -> None:
        check_positive("sigma", self.sigma)
        check_positive("lam", self.lam, allow_zero=True)
        check_finite("mu_j", self.mu_j)
        check_positive("delta", self.delta, allow_zero=True)
        if self.measure != "Q":
            raise ModelError("Phase 6 models are risk-neutral (Q) only")

    @property
    def m(self) -> float:
        return math.exp(self.mu_j + 0.5 * self.delta**2) - 1.0

    def cf(self, u: ArrayLike, T: float, r: float, q: float) -> C128:
        uu = np.asarray(u, dtype=np.complex128)
        jump = self.lam * T * (np.exp(1j * uu * self.mu_j - 0.5 * self.delta**2 * uu * uu) - 1)
        drift = 1j * uu * (r - q - self.lam * self.m - 0.5 * self.sigma**2) * T
        return np.asarray(np.exp(drift - 0.5 * self.sigma**2 * uu * uu * T + jump))


def merton_series_price(
    p: Merton, S: float, K: float, T: float, r: float, q: float, *, call: bool,
    tail: float = 1e-16,
) -> tuple[float, int]:  # fmt: skip
    """Poisson mixture of BSM prices (Merton 1976). Terms are added until the remaining
    Poisson(lam') mass is below ``tail`` (a tail bound, not a fixed count). Returns the price
    and the number of terms."""
    lam_p = p.lam * (1.0 + p.m)
    total, n = 0.0, 0
    log_w = -lam_p * T
    while True:
        if n:
            log_w += math.log(lam_p * T) - math.log(n)
        w = math.exp(log_w)
        sig_n = math.sqrt(p.sigma**2 + n * p.delta**2 / T)
        r_n = r - p.lam * p.m + n * math.log1p(p.m) / T
        res = bsm_price(S, K, T, r_n, q, sig_n, is_call=call)
        st = int(np.asarray(res.status))
        if st in (int(PriceStatus.OK), int(PriceStatus.UNDERFLOW)):
            total += w * float(np.asarray(res.price))  # an UNDERFLOW term is below 2.2e-308
        else:
            # far terms (large n, short T) can leave BSM's domain through r_n; their size is
            # bounded (call <= S e^{-qT}, put <= K e^{-r_n T}), so they are dropped only when
            # that bound times the Poisson weight is negligible
            bound = S * math.exp(-q * T) if call else K * math.exp(-r_n * T)
            if not w * bound < 1e-15 * max(S, K):
                raise ModelError("a non-negligible Black-Scholes term failed in the series")
        n += 1
        # remaining Poisson mass P(N >= n), computed directly (summing weights loses it to
        # rounding near 1)
        if lam_p * T == 0 or (n > lam_p * T and float(pdtrc(n - 1, lam_p * T)) < tail):
            return total, n
        if n > 10_000:
            raise ModelError("Merton series did not reach its tail bound")


@dataclass(frozen=True)
class Heston:
    """Heston under Q: dS/S = (r - q) dt + sqrt(v) dW1, dv = kappa(theta - v) dt +
    xi sqrt(v) dW2, d<W1, W2> = rho dt."""

    v0: float
    kappa: float
    theta: float
    xi: float
    rho: float
    measure: Measure = "Q"

    def __post_init__(self) -> None:
        check_positive("v0", self.v0)
        check_positive("kappa", self.kappa)
        check_positive("theta", self.theta)
        check_positive("xi", self.xi)
        if not -1 < check_finite("rho", self.rho) < 1:
            raise ModelError("|rho| < 1 required")
        if self.measure != "Q":
            raise ModelError("Phase 6 models are risk-neutral (Q) only")

    @property
    def feller(self) -> bool:
        """2 kappa theta >= xi^2 (not needed for pricing; matters for simulation)."""
        return 2 * self.kappa * self.theta >= self.xi**2

    def cf(self, u: ArrayLike, T: float, r: float, q: float) -> C128:
        uu = np.asarray(u, dtype=np.complex128)
        k, th, xi, rho = self.kappa, self.theta, self.xi, self.rho
        b = k - rho * xi * 1j * uu
        d = np.sqrt(b * b + xi * xi * (1j * uu + uu * uu))
        d = np.where(d.real < 0, -d, d)  # principal root, Re d >= 0
        g = (b - d) / (b + d)
        e = np.exp(-d * T)
        C = th * k / xi**2 * ((b - d) * T - 2.0 * np.log((1 - g * e) / (1 - g)))
        D = (b - d) / xi**2 * (1 - e) / (1 - g * e)
        return np.asarray(np.exp(1j * uu * (r - q) * T + C + D * self.v0))


@dataclass(frozen=True)
class Bates:
    """Bates (1996) under Q: Heston variance plus Merton lognormal jumps in the spot."""

    heston: Heston
    lam: float
    mu_j: float
    delta: float
    measure: Measure = "Q"

    def __post_init__(self) -> None:
        check_positive("lam", self.lam, allow_zero=True)
        check_finite("mu_j", self.mu_j)
        check_positive("delta", self.delta, allow_zero=True)
        if self.measure != "Q":
            raise ModelError("Phase 6 models are risk-neutral (Q) only")

    @property
    def m(self) -> float:
        return math.exp(self.mu_j + 0.5 * self.delta**2) - 1.0

    def cf(self, u: ArrayLike, T: float, r: float, q: float) -> C128:
        uu = np.asarray(u, dtype=np.complex128)
        jump = self.lam * T * (np.exp(1j * uu * self.mu_j - 0.5 * self.delta**2 * uu * uu) - 1)
        comp = -1j * uu * self.lam * self.m * T
        return np.asarray(self.heston.cf(uu, T, r, q) * np.exp(jump + comp))
