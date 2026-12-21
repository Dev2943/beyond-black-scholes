"""High-precision (mpmath) reference values for BSM prices and sensitivities.

These are used as the test oracle for amopt.pricing. Requires the ``mpmath`` dev dependency.
The closed forms are evaluated with ``dps`` decimal digits (default 60), which leaves well over
30 correct digits even where the textbook difference cancels (the loss is about
log10(|d1|/(sigma sqrt T)) digits).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import mpmath as mp


@dataclass(frozen=True, slots=True)
class MpGreeks:
    price: Any
    delta: Any
    gamma: Any
    vega: Any
    theta: Any
    rho: Any
    dK: Any  # dV/dK
    dq: Any  # dV/dq

    def condition_scale(
        self, S: float, K: float, T: float, r: float, q: float, sigma: float
    ) -> float:
        """sum_i |x_i dV/dx_i| + |V|: the first-order change in V when every input is perturbed by
        one unit of relative rounding. Error tolerances are expressed as multiples of
        eps * condition_scale (docs/phase1ab/04-numerical-stability.md, section 4)."""
        terms = [
            abs(self.price),
            abs(mp.mpf(S) * self.delta),
            abs(mp.mpf(K) * self.dK),
            abs(mp.mpf(sigma) * self.vega),
            abs(mp.mpf(T) * self.theta),
            abs(mp.mpf(r) * self.rho),
            abs(mp.mpf(q) * self.dq),
        ]
        return float(sum(terms))


def bsm_mp(
    S: float, K: float, T: float, r: float, q: float, sigma: float, is_call: bool, dps: int = 60
) -> MpGreeks:
    """Price and sensitivities in the interior (T > 0, sigma > 0, S > 0)."""
    with mp.workdps(dps):
        S_, K_, T_, r_, q_, v_ = (mp.mpf(a) for a in (S, K, T, r, q, sigma))
        sT = mp.sqrt(T_)
        d1 = (mp.log(S_ / K_) + (r_ - q_ + v_**2 / 2) * T_) / (v_ * sT)
        d2 = d1 - v_ * sT
        N = mp.ncdf
        pdf1 = mp.npdf(d1)
        dq = mp.exp(-q_ * T_)
        dr = mp.exp(-r_ * T_)
        if is_call:
            price = S_ * dq * N(d1) - K_ * dr * N(d2)
            delta = dq * N(d1)
            theta = -S_ * dq * pdf1 * v_ / (2 * sT) - r_ * K_ * dr * N(d2) + q_ * S_ * dq * N(d1)
            rho = K_ * T_ * dr * N(d2)
            dK = -dr * N(d2)
            dqv = -S_ * T_ * dq * N(d1)
        else:
            price = K_ * dr * N(-d2) - S_ * dq * N(-d1)
            delta = -dq * N(-d1)
            theta = -S_ * dq * pdf1 * v_ / (2 * sT) + r_ * K_ * dr * N(-d2) - q_ * S_ * dq * N(-d1)
            rho = -K_ * T_ * dr * N(-d2)
            dK = dr * N(-d2)
            dqv = S_ * T_ * dq * N(-d1)
        gamma = dq * pdf1 / (S_ * v_ * sT)
        vega = S_ * dq * pdf1 * sT
        return MpGreeks(price, delta, gamma, vega, theta, rho, dK, dqv)


def bsm_price_mp(
    S: float, K: float, T: float, r: float, q: float, sigma: float, is_call: bool, dps: int = 60
) -> Any:
    return bsm_mp(S, K, T, r, q, sigma, is_call, dps).price
