"""Independent European prices under ADR-0014 model A (moved from tests/unit/_model_a.py in
Phase 2 so the synthetic generator can use it) (spot drop at each ex-date, GBM between),
by nested fixed-node quadrature over the standard-normal shock to each ex-date and the BSM
closed form after the last one. Shares no code with the FD engine (only the closed-form BSM).

Fixed nodes keep bumped prices smooth in the bump, so central differences of them are clean.

- Levels whose remaining time after the ex-date is >= 0.1 y: Gauss-Hermite, 160 nodes. The
  integrand is smooth (its only kink, at S = D, lies tens of standard deviations away).
- The last level when T - t_d < 0.1 y: the post-dividend BSM price is nearly kinked at
  S - D = K. Composite 10-point Gauss-Legendre on [-12, 12] with 480 panels plus a breakpoint
  at that kink.

Both were checked against adaptive quadrature (scipy quad, 1e-13) on the single-dividend cases
in tests/unit/test_fd_audit_patch.py::test_reference_quadrature_is_accurate.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.polynomial.hermite_e import hermegauss
from numpy.polynomial.legendre import leggauss

from amopt.pricing.bsm import bsm_price

_ZH, _WH = hermegauss(160)
_WH = _WH / math.sqrt(2.0 * math.pi)  # weights for E[f(Z)], Z ~ N(0, 1)
_XL, _WL = leggauss(10)


def _legendre_nodes(breaks: list[float]) -> tuple[np.ndarray, np.ndarray]:
    edges = np.unique(np.concatenate([np.linspace(-12.0, 12.0, 481),
                                      [b for b in breaks if -12.0 < b < 12.0]]))  # fmt: skip
    a, b = edges[:-1, None], edges[1:, None]
    z = (0.5 * (b - a) * _XL[None, :] + 0.5 * (a + b)).ravel()
    w = (0.5 * (b - a) * _WL[None, :]).ravel() * np.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)
    return z, w


def european_model_a(S: float, K: float, T: float, r: float, q: float, sigma: float,
                     divs: list[tuple[float, float]], call: bool) -> float:  # fmt: skip
    live = sorted(d for d in divs if 0.0 < d[0] < T and d[1] > 0.0)

    def rec(s: np.ndarray, t0: float, rem: list[tuple[float, float]]) -> np.ndarray:
        if not rem:
            pos = s > 0.0
            out = np.full(s.shape, 0.0 if call else K * math.exp(-r * (T - t0)))
            if pos.any():
                out[pos] = np.asarray(bsm_price(s[pos], K, T - t0, r, q, sigma,
                                                is_call=call).price)  # fmt: skip
            return out
        (td, D), rest = rem[0], rem[1:]
        dt = td - t0
        drift, vol = (r - q - 0.5 * sigma * sigma) * dt, sigma * math.sqrt(dt)
        if not rest and T - td < 0.1 and s.size == 1:
            zk = (math.log((K + D) / float(s[0])) - drift) / vol  # S_td - D = K
            z, w = _legendre_nodes([zk])
        else:
            z, w = _ZH, _WH
        st = s[:, None] * np.exp(drift + vol * z)
        inner = rec(np.maximum(st - D, 0.0).ravel(), td, rest).reshape(st.shape)
        out2: np.ndarray = math.exp(-r * dt) * (inner @ w)
        return out2

    return float(rec(np.array([S]), 0.0, live)[0])
