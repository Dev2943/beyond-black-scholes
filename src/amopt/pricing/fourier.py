"""Fourier pricing of European options from a characteristic function (Phase 6).

Two independent methods, so each model's European prices are cross-checked by a different
algorithm, not only by a reference library:

* **COS** (Fang and Oosterlee, SIAM J. Sci. Comput. 31(2), 2008; read 2026-12-22 in the MPRA
  version 7700): eq. 19 with the cosine coefficients chi_k, psi_k of eqs. 22-23 and the payoff
  coefficients V_k of eqs. 24-25 (call: 2/(b-a) K (chi_k(0,b) - psi_k(0,b)); put:
  2/(b-a) K (-chi_k(a,0) + psi_k(a,0))), with x = ln(S0/K), y = ln(S_T/K).
  Puts are priced by COS and calls by put-call parity (a design choice of this module: the put
  payoff is bounded, so truncation of the upper tail matters less; it is not a statement from
  the paper). The truncation range is centred on the first cumulant with half-width
  L * sqrt(c2 + sqrt(|c4|)); the cumulants are taken numerically from the cumulant generating
  function. The paper's own rule (eq. 49) uses the variance with L = 10; this module uses
  L = 12 and then **checks** the result by refinement (2N terms, 1.5 L): the difference is the
  reported error estimate, and a price whose estimate exceeds ``tol`` is not returned as OK.
* **Gil-Pelaez / Heston-style probabilities**: C = S e^{-qT} P1 - K e^{-rT} P2 with
  P_j = 1/2 + (1/pi) int_0^inf Re[e^{-iu ln K} f_j(u) / (iu)] du, f_2(u) = phi_lnS(u),
  f_1(u) = phi_lnS(u - i) / phi_lnS(-i), evaluated with adaptive quadrature (scipy quad).

``cf(u, T)`` is the characteristic function of X = ln(S_T / S_0) under the pricing measure Q,
INCLUDING the drift (r - q) T; it must accept complex u (arrays for COS, scalars for the
integral). Nothing here knows about any particular model.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.integrate import quad

__all__ = ["FourierResult", "cos_price", "cumulants", "gil_pelaez_price"]

CF = Callable[[NDArray[np.complex128], float], NDArray[np.complex128]]


@dataclass(frozen=True)
class FourierResult:
    value: float
    error_estimate: float
    ok: bool
    method: str
    detail: str = ""


def cumulants(cf: CF, T: float, h: float = 1e-2) -> tuple[float, float, float]:
    """c1, c2, c4 of X from finite differences of K(u) = ln cf(u) on the real axis
    (c_n = i^{-n} K^{(n)}(0)); used only to place the truncation range."""
    u = np.array([-2 * h, -h, 0.0, h, 2 * h], dtype=np.complex128)
    k = np.log(cf(u, T))
    d1 = (k[3] - k[1]) / (2 * h)
    d2 = (k[3] - 2 * k[2] + k[1]) / h**2
    d4 = (k[4] - 4 * k[3] + 6 * k[2] - 4 * k[1] + k[0]) / h**4
    return float((d1 / 1j).real), float((-d2).real), float(d4.real)


def _chi_psi(
    kk: NDArray[np.float64], a: float, b: float, c: float, d: float
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    w = kk * math.pi / (b - a)
    chi = (
        np.cos(w * (d - a)) * math.exp(d)
        - np.cos(w * (c - a)) * math.exp(c)
        + w * np.sin(w * (d - a)) * math.exp(d)
        - w * np.sin(w * (c - a)) * math.exp(c)
    ) / (1.0 + w * w)
    psi = np.empty_like(kk)
    psi[0] = d - c
    psi[1:] = (np.sin(w[1:] * (d - a)) - np.sin(w[1:] * (c - a))) / w[1:]
    return chi, psi


def _cos_put(cf: CF, S: float, K: float, T: float, r: float, N: int, L: float) -> float:
    c1, c2, c4 = cumulants(cf, T)
    half = L * math.sqrt(max(c2, 0.0) + math.sqrt(abs(c4)))
    x = math.log(S / K)
    a, b = x + c1 - half, x + c1 + half
    if not a < 0 < b:  # the put payoff lives on y < 0: keep 0 inside the range
        a, b = min(a, -half / 4), max(b, half / 4)
    kk = np.arange(N, dtype=np.float64)
    chi, psi = _chi_psi(kk, a, b, a, 0.0)
    vk = 2.0 / (b - a) * K * (-chi + psi)
    u = kk * math.pi / (b - a)
    terms = np.real(cf(u.astype(np.complex128), T) * np.exp(1j * u * (x - a))) * vk
    terms[0] *= 0.5
    return float(math.exp(-r * T) * np.sum(terms))


def cos_price(
    cf: CF,
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    *,
    is_call: bool,
    N: int = 512,
    L: float = 12.0,
    tol: float = 1e-8,
) -> FourierResult:
    """European price by COS, with a refinement-based error estimate (see module notes)."""
    if not (S > 0 and K > 0 and T > 0 and N >= 16 and L > 0):
        raise ValueError("need S, K, T > 0, N >= 16 and L > 0")
    p1 = _cos_put(cf, S, K, T, r, N, L)
    p2 = _cos_put(cf, S, K, T, r, 2 * N, 1.5 * L)
    err = abs(p2 - p1)
    put = p2
    val = put + S * math.exp(-q * T) - K * math.exp(-r * T) if is_call else put
    ok = math.isfinite(val) and err <= max(tol, tol * abs(val))
    return FourierResult(val, err, ok, "cos", f"N={2 * N}, L={1.5 * L:g}")


def gil_pelaez_price(
    cf: CF,
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    *,
    is_call: bool,
    upper: float = 400.0,
    epsabs: float = 1e-12,
) -> FourierResult:
    """European price from the two probabilities P1, P2 by adaptive quadrature."""
    if not (S > 0 and K > 0 and T > 0):
        raise ValueError("need S, K, T > 0")
    lk = math.log(K / S)  # work with X = ln(S_T/S0): P(X > lk)
    phi_mi = complex(cf(np.array([-1j], dtype=np.complex128), T)[0])

    def f2(u: float) -> float:
        z = complex(cf(np.array([u], dtype=np.complex128), T)[0])
        return float((np.exp(-1j * u * lk) * z / (1j * u)).real)

    def f1(u: float) -> float:
        z = complex(cf(np.array([u - 1j], dtype=np.complex128), T)[0]) / phi_mi
        return float((np.exp(-1j * u * lk) * z / (1j * u)).real)

    i1, e1 = quad(f1, 1e-12, upper, limit=2000, epsabs=epsabs, epsrel=1e-12)
    i2, e2 = quad(f2, 1e-12, upper, limit=2000, epsabs=epsabs, epsrel=1e-12)
    P1, P2 = 0.5 + i1 / math.pi, 0.5 + i2 / math.pi
    fwd_disc = S * math.exp(-q * T)
    # phi(-i) = E[S_T/S0] = e^{(r-q)T} under Q; P1 uses the share measure
    call = fwd_disc * P1 - K * math.exp(-r * T) * P2
    err = (fwd_disc * e1 + K * math.exp(-r * T) * e2) / math.pi
    val = call if is_call else call - fwd_disc + K * math.exp(-r * T)
    return FourierResult(val, err, math.isfinite(val), "gil_pelaez", f"upper={upper:g}")
