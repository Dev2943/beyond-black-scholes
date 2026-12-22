"""Zero-volatility (deterministic) American values: continuous-time and discrete-date.

With sigma = 0 the risk-neutral spot path is S_t = S e^{(r-q)t}. Exercising at time tau is worth

    f(tau) = e^{-r tau} g(S_t) = max(+/-(S e^{-q tau} - K e^{-r tau}), 0),

with + for a call and - for a put. Write h(tau) = S e^{-q tau} - K e^{-r tau}. Then
h'(tau) = 0 iff e^{(q-r) tau} = qS/(rK), which has at most one root, because the left side is
strictly monotone when r != q and constant when r = q. Hence the supremum of f over [0, T] is
attained in {0, T, tau*}, with

    tau* = ln(rK / (qS)) / (r - q),

when r != q, qS/(rK) > 0 and 0 < tau* < T. This is the formulation of the consolidated review,
re-derived here and documented in docs/phase1c/crr-math.md section 4.

Two problems are distinguished:
- **Continuous time:** exercise at any tau in [0, T]. That is the sigma -> 0 limit of the
  American price.
- **Discrete dates:** exercise only at tau_i = i T / n. That is what an n-step lattice can do,
  and it is <= the continuous value.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DeterministicStop:
    value: float
    tau: float  # an optimal exercise time (the earliest one, if several tie)
    candidates: tuple[float, ...]  # the times examined
    rule: str  # "immediate", "interior", "maturity" or "never" (worth 0)


def _f(S: float, K: float, r: float, q: float, tau: float, is_call: bool) -> float:
    h = S * math.exp(-q * tau) - K * math.exp(-r * tau)
    return max(h, 0.0) if is_call else max(-h, 0.0)


def stationary_time(S: float, K: float, r: float, q: float) -> float | None:
    """tau* with h'(tau*) = 0, or None if it does not exist."""
    if S <= 0.0 or r == q or r == 0.0 or q == 0.0:
        return None
    ratio = (r * K) / (q * S)
    if ratio <= 0.0:
        return None
    return math.log(ratio) / (r - q)


def continuous_american(
    S: float, K: float, T: float, r: float, q: float, *, is_call: bool
) -> DeterministicStop:
    """Exact sup over tau in [0, T] of the discounted payoff along the deterministic path."""
    cands = [0.0, T]
    ts = stationary_time(S, K, r, q)
    if ts is not None and 0.0 < ts < T:
        cands.append(ts)
    vals = [(_f(S, K, r, q, t, is_call), t) for t in cands]
    best = max(v for v, _ in vals)
    tau = min(t for v, t in vals if v == best)
    if best == 0.0:
        rule = "never"
    elif tau == 0.0:
        rule = "immediate"
    elif tau == T:
        rule = "maturity"
    else:
        rule = "interior"
    return DeterministicStop(best, tau, tuple(sorted(cands)), rule)


def discrete_american(
    S: float, K: float, T: float, r: float, q: float, n: int, *, is_call: bool
) -> DeterministicStop:
    """Max over the n + 1 exercise dates i T / n: what an n-step lattice can achieve."""
    if n < 1:
        raise ValueError("n >= 1")
    best, tau = -1.0, 0.0
    for i in range(n + 1):
        t = T * i / n
        v = _f(S, K, r, q, t, is_call)
        if v > best:
            best, tau = v, t
    if best == 0.0:
        rule = "never"
    elif tau == 0.0:
        rule = "immediate"
    elif tau == T:
        rule = "maturity"
    else:
        rule = "interior"
    return DeterministicStop(best, tau, (0.0, T), rule)
