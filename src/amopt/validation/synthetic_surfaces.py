"""Synthetic smile generators for the Phase 5 calibration studies (SYNTHETIC ONLY).

Two truths are used so that the SVI/SSVI studies are not only run on their own model:

- an SSVI surface (``amopt.volsurface.ssvi.SSVI``), on which SSVI is correctly specified;
- the Merton (1976) jump-diffusion European price, whose smile is *not* an SVI or SSVI
  smile, so every parametrisation is misspecified there.

The Merton price is the Poisson mixture of Black-Scholes prices
    C = sum_n exp(-lam' T) (lam' T)^n / n! * BS(S, K, T, r_n, q, sigma_n),
    lam' = lam (1 + m),  m = exp(mu_j + delta^2 / 2) - 1,
    sigma_n^2 = sigma^2 + n delta^2 / T,  r_n = r - lam m + n log(1 + m) / T,
(Merton 1976, J. Financial Economics 3, eq. 19, written with a dividend yield q). It is
European only. Nothing here is market data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from amopt.pricing.bsm import bsm_price

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class Merton:
    sigma: float = 0.15
    lam: float = 0.6  # jumps per year
    mu_j: float = -0.12  # mean log jump size
    delta: float = 0.10  # log jump size standard deviation
    n_terms: int = 60

    def price(
        self, S: float, K: FloatArray, T: float, r: float, q: float, *, call: bool
    ) -> FloatArray:
        K = np.asarray(K, dtype=np.float64)
        m = math.exp(self.mu_j + 0.5 * self.delta**2) - 1.0
        lam_p = self.lam * (1.0 + m)
        out = np.zeros_like(K)
        log_w = -lam_p * T  # log Poisson weight for n = 0
        for n in range(self.n_terms if lam_p * T > 0 else 1):  # lam = 0: Black-Scholes
            if n:
                log_w += math.log(lam_p * T) - math.log(n)
            sig_n = math.sqrt(self.sigma**2 + n * self.delta**2 / T)
            r_n = r - self.lam * m + n * math.log1p(m) / T
            # BS at r_n discounts at r_n; exp((r_n - r) T) = exp(-lam m T) (1 + m)^n turns the
            # Poisson(lam) weight into the Poisson(lam') weight, so no extra factor is needed.
            res = bsm_price(S, K, T, r_n, q, sig_n, is_call=call)
            if not bool(np.all(res.ok)):
                raise ValueError("Black-Scholes pricing failed inside the Merton sum")
            bs = np.asarray(res.price, dtype=np.float64)
            out += math.exp(log_w) * bs
        return out
