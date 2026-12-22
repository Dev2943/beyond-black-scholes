"""No-arbitrage price bounds consistent with the implemented dividend model (Phase 2 patch).

Dividend model (ADR-0014, model A): continuous yield q, plus cash dividends D_d at ex-dates t_d at
which the price jumps S(t_d+) = max(S(t_d-) - D_d, 0). The payment actually made is therefore
**capped**: paid_d = min(D_d, S(t_d-)), with 0 <= paid_d <= D_d. A zero stock price is
absorbing. The Phase 2 screen assumed paid_d = D_d (fully paid, deterministic). That over-states
the put's lower bound whenever the cap can bind (reviewer reproduction: S = K = 20, D = 15).

Present value of S_T at time 0 (q-yield reinvested; a payment at t_d lowers S_T by
paid_d e^{(r - q)(T - t_d)} in expectation):

    PV(S_T) = S e^{-qT} - sum_d e^{-r t_d} e^{-q (T - t_d)} E[paid_d],     0 <= E[paid_d] <= D_d.

Two kinds of bound are kept apart:

* **Screening bounds** (:func:`screening_bounds`) use only what is guaranteed whatever sigma is:
  S_T >= 0 and 0 <= paid_d <= D_d. So
  PV_lo = max(S e^{-qT} - sum_d D_d e^{-r t_d} e^{-q(T - t_d)}, 0) <= PV(S_T) <= PV_hi = S e^{-qT}.
  - European call: max(PV_lo - K e^{-rT}, 0) <= C <= PV_hi.
  - European put:  max(K e^{-rT} - PV_hi, 0) <= P <= K e^{-rT}.
    The guaranteed put bound ignores the dividends: a capped dividend can be arbitrarily small.
  - American: the European lower bounds hold, and so does exercising at any fixed date t (Jensen):
    call >= max_t (PV_lo(t) - K e^{-rt}), evaluated at 0, T, just before every ex-date and at the
    stationary point of A e^{-qt} - K e^{-rt} inside each dividend-free interval;
    put  >= max_t (K e^{-rt} - S e^{-qt}), at 0, T and its stationary point.
    Upper: call <= S max(1, e^{-qT}): the payoff is at most S_tau, and the value of a claim to
    S_t paid at any fixed or stopping time t <= T is at most S e^{-qt} (cash payments only lower
    it), whose supremum over [0, T] is S for q >= 0 and S e^{-qT} for q < 0. (Phase 2 review,
    finding 4: the earlier bound S was invalid for a negative yield; for q >= 0 it is unchanged.)
    Put <= K max(1, e^{-rT}) (the payoff is at most K, paid at some t <= T).
* **Model-implied bounds** (:func:`model_bounds`) use the exact model value of PV(S_T)
  (put-call parity of the model-A quadrature), so they need sigma and hold for the model price
  only: European call in [max(PV - K e^{-rT}, 0), PV], put in [max(K e^{-rT} - PV, 0), K e^{-rT}].
  For American contracts, the lower bound is max(screening American lower, model European lower).

The quote screen uses screening bounds only, so a flagged violation is an arbitrage under any
sigma, not a disagreement with the generator's model.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from amopt.validation.model_a_reference import european_model_a

__all__ = ["PriceBounds", "model_bounds", "pv_stock_range", "screening_bounds"]


@dataclass(frozen=True, slots=True)
class PriceBounds:
    lower: float
    upper: float
    kind: str  # "screening" (model-free given the payment rule) or "model" (exact under model A)


def _live(dividends: Sequence[tuple[float, float]], T: float) -> list[tuple[float, float]]:
    return sorted((float(t), float(d)) for t, d in dividends if 0.0 < t < T and d > 0.0)


def pv_stock_range(S: float, T: float, r: float, q: float,
                   dividends: Sequence[tuple[float, float]]) -> tuple[float, float]:  # fmt: skip
    """Guaranteed range [PV_lo, PV_hi] of PV(S_T) under capped payments 0 <= paid_d <= D_d."""
    hi = S * math.exp(-q * T)
    paid_max = sum(d * math.exp(-r * t - q * (T - t)) for t, d in _live(dividends, T))
    return max(hi - paid_max, 0.0), hi


def _american_call_lower(S: float, K: float, T: float, r: float, q: float,
                         divs: list[tuple[float, float]]) -> float:  # fmt: skip
    """max over fixed exercise dates t of PV_lo(t) - K e^{-rt}, PV_lo(t) = A(t) e^{-qt}."""
    best = max(S - K, 0.0)
    edges = [0.0] + [t for t, _ in divs] + [T]
    a = S
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        if i > 0:  # the dividend at `lo` has been paid (at most D)
            a -= divs[i - 1][1] * math.exp((q - r) * lo)
        cands = [lo, hi]  # hi: just before the next ex-date (or expiry)
        # d/dt [a e^{-qt} - K e^{-rt}] = 0  <=>  e^{(q - r) t} = q a / (r K)
        if r != q and r != 0.0 and a > 0.0 and q * a / (r * K) > 0.0:
            t_star = math.log(q * a / (r * K)) / (q - r)
            if lo < t_star < hi:
                cands.append(t_star)
        for t in cands:
            best = max(best, max(a, 0.0) * math.exp(-q * t) - K * math.exp(-r * t))
    return best


def _american_put_lower(S: float, K: float, T: float, r: float, q: float) -> float:
    """max over fixed dates t of K e^{-rt} - S e^{-qt} (dividends only lower S_t further)."""
    cands = [0.0, T]
    if r != q and r != 0.0 and q != 0.0 and (r * K) / (q * S) > 0.0:
        t_star = math.log(r * K / (q * S)) / (r - q)
        if 0.0 < t_star < T:
            cands.append(t_star)
    return max(0.0, *(K * math.exp(-r * t) - S * math.exp(-q * t) for t in cands))


def screening_bounds(right: str, exercise: str, S: float, K: float, T: float, r: float, q: float,
                     dividends: Sequence[tuple[float, float]] = ()) -> PriceBounds:  # fmt: skip
    """Model-free bounds given only the capped payment rule (valid for every sigma)."""
    divs = _live(dividends, T)
    pv_lo, pv_hi = pv_stock_range(S, T, r, q, divs)
    disc_k = K * math.exp(-r * T)
    if right == "call":
        lo, up = max(pv_lo - disc_k, 0.0), pv_hi
        if exercise == "american":
            lo = max(lo, _american_call_lower(S, K, T, r, q, divs))
            up = S * max(1.0, math.exp(-q * T))  # = S for q >= 0 (unchanged)
    else:
        lo, up = max(disc_k - pv_hi, 0.0), disc_k
        if exercise == "american":
            lo, up = max(lo, _american_put_lower(S, K, T, r, q)), K * max(1.0, math.exp(-r * T))
    return PriceBounds(lo, up, "screening")


def model_bounds(
    right: str,
    exercise: str,
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    sigma: float,
    dividends: Sequence[tuple[float, float]] = (),
) -> PriceBounds:
    """Bounds implied by the exact model value of PV(S_T) (needs sigma; model price only)."""
    divs = _live(dividends, T)
    disc_k = K * math.exp(-r * T)
    if divs:
        c = european_model_a(S, K, T, r, q, sigma, divs, True)
        p = european_model_a(S, K, T, r, q, sigma, divs, False)
        pv = c - p + disc_k  # model-A put-call parity (payoffs are linear in S_T)
    else:
        pv = S * math.exp(-q * T)
    if not math.isfinite(pv):
        raise ValueError("model PV(S_T) is not finite")
    if right == "call":
        eu = PriceBounds(max(pv - disc_k, 0.0), pv, "model")
    else:
        eu = PriceBounds(max(disc_k - pv, 0.0), disc_k, "model")
    if exercise == "european":
        return eu
    scr = screening_bounds(right, exercise, S, K, T, r, q, divs)
    return PriceBounds(max(eu.lower, scr.lower), scr.upper, "model")
