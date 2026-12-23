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

Safeguards (Phase 6 audit, finding 2). Every price is checked before it is returned as OK, and
nothing is clipped: a failed check leaves the computed value in the result with ``ok`` False
and the reason in ``detail``.

* inputs: S, K, T > 0 and S, K, T, r, q finite (ValueError otherwise);
* the characteristic function: phi(0) = 1 and the martingale condition
  phi(-i) = E[S_T / S_0] = e^{(r - q) T} under Q (relative tolerance 1e-8); both must be finite;
* COS: the refinement error estimate (above) and finite cumulants with c2 > 0;
* Gil-Pelaez: the quadrature's own error estimates and convergence flag, and the TRUNCATION of
  the integrals at ``upper``: the tail is bounded by the integral of the envelope
  (|phi(u)| + |phi(u - i) / phi(-i)|) / u over [U, 4U] plus 4U times the envelope at 4U; U is
  doubled (up to ``max_upper``) until that bound, in price units, is below ``tol``;
* no-arbitrage bounds of a European option, call in [max(S e^{-qT} - K e^{-rT}, 0), S e^{-qT}],
  put in [max(K e^{-rT} - S e^{-qT}, 0), K e^{-rT}], with a slack equal to the larger of the
  method's error estimate and ``tol`` (so a deep out-of-the-money price of -1e-13 is accepted
  as computed and flagged in ``detail``; one of -1e-3 is not OK).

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

__all__ = [
    "FourierResult",
    "cos_price",
    "cumulants",
    "european_bounds",
    "gil_pelaez_price",
]

CF = Callable[[NDArray[np.complex128], float], NDArray[np.complex128]]


@dataclass(frozen=True)
class FourierResult:
    value: float
    error_estimate: float
    ok: bool
    method: str
    detail: str = ""


MARTINGALE_RTOL = 1e-8


def _check_inputs(S: float, K: float, T: float, r: float, q: float) -> None:
    vals = {"S": S, "K": K, "T": T, "r": r, "q": q}
    bad = [n for n, v in vals.items() if not math.isfinite(v)]
    if bad:
        raise ValueError(f"non-finite input: {', '.join(bad)}")
    if not (S > 0 and K > 0 and T > 0):
        raise ValueError("need S, K, T > 0")


def european_bounds(
    S: float, K: float, T: float, r: float, q: float, *, is_call: bool
) -> tuple[float, float]:
    """Model-free no-arbitrage bounds of a European option (continuous carry only)."""
    fs, fk = S * math.exp(-q * T), K * math.exp(-r * T)
    return (max(fs - fk, 0.0), fs) if is_call else (max(fk - fs, 0.0), fk)


def _cf_issue(cf: CF, T: float, r: float, q: float) -> str:
    """Why ``cf`` is not a valid Q characteristic function of ln(S_T/S_0) (empty if it is)."""
    z = cf(np.array([0.0, -1j], dtype=np.complex128), T)
    if not np.all(np.isfinite(z)):
        return "characteristic function is not finite at u = 0 or u = -i"
    if abs(z[0] - 1.0) > 1e-10:
        return f"phi(0) = {complex(z[0]):.6g}, not 1"
    target = math.exp((r - q) * T)
    if abs(z[1] - target) > MARTINGALE_RTOL * target:
        return (
            f"martingale condition fails: phi(-i) = {complex(z[1]):.10g}, "
            f"e^((r-q)T) = {target:.10g}"
        )
    return ""


def _bound_check(val: float, err: float, tol: float, lo: float, hi: float) -> tuple[bool, str]:
    slack = max(err, tol)
    if not math.isfinite(val):
        return False, "price is not finite"
    if val < lo - slack:
        return False, f"price {val:.6g} is below the no-arbitrage lower bound {lo:.6g}"
    if val > hi + slack:
        return False, f"price {val:.6g} is above the no-arbitrage upper bound {hi:.6g}"
    if val < lo or val > hi:
        return True, f"within {slack:.2g} of a no-arbitrage bound (value not altered)"
    return True, ""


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
    _check_inputs(S, K, T, r, q)
    if not (N >= 16 and L > 0 and math.isfinite(L)):
        raise ValueError("need N >= 16 and finite L > 0")
    issue = _cf_issue(cf, T, r, q)
    if issue:
        return FourierResult(math.nan, math.inf, False, "cos", issue)
    c1, c2, c4 = cumulants(cf, T)
    if not (math.isfinite(c1) and math.isfinite(c2) and math.isfinite(c4) and c2 > 0):
        why = f"cumulants unusable (c1={c1:.3g}, c2={c2:.3g}, c4={c4:.3g})"
        return FourierResult(math.nan, math.inf, False, "cos", why)
    with np.errstate(all="ignore"):
        p1 = _cos_put(cf, S, K, T, r, N, L)
        p2 = _cos_put(cf, S, K, T, r, 2 * N, 1.5 * L)
    err = abs(p2 - p1)
    put = p2
    val = put + S * math.exp(-q * T) - K * math.exp(-r * T) if is_call else put
    detail = f"N={2 * N}, L={1.5 * L:g}"
    if not (math.isfinite(err) and err <= max(tol, tol * abs(val))):
        why = f"{detail}; refinement error {err:.3g} exceeds tol {tol:.3g}"
        return FourierResult(val, err, False, "cos", why)
    lo, hi = european_bounds(S, K, T, r, q, is_call=is_call)
    ok, why = _bound_check(val, err, tol, lo, hi)
    return FourierResult(val, err, ok, "cos", f"{detail}; {why}" if why else detail)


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
    max_upper: float = 1.0e5,
    epsabs: float = 1e-12,
    tol: float = 1e-8,
) -> FourierResult:
    """European price from the two probabilities P1, P2 by adaptive quadrature, with the
    truncation tail bounded (see module notes)."""
    _check_inputs(S, K, T, r, q)
    if not (upper > 0 and max_upper >= upper):
        raise ValueError("need 0 < upper <= max_upper")
    issue = _cf_issue(cf, T, r, q)
    if issue:
        return FourierResult(math.nan, math.inf, False, "gil_pelaez", issue)
    lk = math.log(K / S)  # work with X = ln(S_T/S0): P(X > lk)
    phi_mi = complex(cf(np.array([-1j], dtype=np.complex128), T)[0])
    fwd_disc = S * math.exp(-q * T)
    disc_k = K * math.exp(-r * T)

    def f2(u: float) -> float:
        z = complex(cf(np.array([u], dtype=np.complex128), T)[0])
        return float((np.exp(-1j * u * lk) * z / (1j * u)).real)

    def f1(u: float) -> float:
        z = complex(cf(np.array([u - 1j], dtype=np.complex128), T)[0]) / phi_mi
        return float((np.exp(-1j * u * lk) * z / (1j * u)).real)

    def env(u: float) -> float:
        a = abs(complex(cf(np.array([u], dtype=np.complex128), T)[0]))
        b = abs(complex(cf(np.array([u - 1j], dtype=np.complex128), T)[0]) / phi_mi)
        return (fwd_disc * b + disc_k * a) / (math.pi * u)

    def tail(u_max: float) -> float:
        body = quad(env, u_max, 4 * u_max, limit=200, epsabs=1e-16, epsrel=1e-6)[0]
        return float(body + 4 * u_max * env(4 * u_max))

    u_max = upper
    t_err = tail(u_max)
    while t_err > tol and u_max * 2 <= max_upper:
        u_max *= 2
        t_err = tail(u_max)
    if not (math.isfinite(t_err) and t_err <= tol):
        why = f"integral tail beyond u={u_max:g} not negligible (bound {t_err:.3g})"
        return FourierResult(math.nan, t_err, False, "gil_pelaez", why)
    lim = int(min(20000, max(2000, 10 * u_max)))
    i1, e1, _, *m1 = quad(f1, 1e-12, u_max, limit=lim, epsabs=epsabs, epsrel=1e-12, full_output=1)
    i2, e2, _, *m2 = quad(f2, 1e-12, u_max, limit=lim, epsabs=epsabs, epsrel=1e-12, full_output=1)
    P1, P2 = 0.5 + i1 / math.pi, 0.5 + i2 / math.pi
    # phi(-i) = E[S_T/S0] = e^{(r-q)T} under Q; P1 uses the share measure
    call = fwd_disc * P1 - disc_k * P2
    err = (fwd_disc * e1 + disc_k * e2) / math.pi + t_err
    val = call if is_call else call - fwd_disc + disc_k
    detail = f"upper={u_max:g}"
    if m1 or m2:  # scipy returns a message only when the quadrature did not converge
        msg = (m1 or m2)[0]
        return FourierResult(val, err, False, "gil_pelaez",
                             f"{detail}; quadrature did not converge: {msg}")  # fmt: skip
    if not (math.isfinite(err) and err <= max(tol, tol * abs(val))):
        why = f"{detail}; quadrature error {err:.3g} exceeds tol {tol:.3g}"
        return FourierResult(val, err, False, "gil_pelaez", why)
    lo, hi = european_bounds(S, K, T, r, q, is_call=is_call)
    ok, why = _bound_check(val, err, tol, lo, hi)
    return FourierResult(val, err, ok, "gil_pelaez", f"{detail}; {why}" if why else detail)
