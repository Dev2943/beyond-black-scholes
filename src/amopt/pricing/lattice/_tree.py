"""Shared recombining binomial-tree machinery (CRR and Leisen-Reimer).

A tree is given by its step count n, its step dt, its log-factors ln u and ln d (not necessarily
ln d = -ln u), its probabilities p_up and p_down, and the one-step discount e^{-r dt}. Node
(i, j), with i the date and j the number of up-moves, has spot S exp(j ln u + (i - j) ln d).

Backward induction keeps one O(n) value vector. Exercise classification and boundary analysis
are those of ADR-0011 as amended in Phase 1D:
- strict exercise, tie, or zero payoff at each node;
- the strictly exercised set at each date is split into contiguous runs, and its shape is
  reported (lower tail, upper tail, bounded interval, all nodes, several segments). A bounded
  interval is a legitimate double continuation region, not a defect.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Final

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
EPS: Final = float(np.finfo(np.float64).eps)


@dataclass(frozen=True, slots=True)
class TreeSpec:
    n: int
    dt: float
    log_u: float
    log_d: float
    p_up: float
    p_down: float
    disc: float  # e^{-r dt}

    def spots(self, S: float, i: int) -> FloatArray:
        j = np.arange(i + 1, dtype=np.float64)
        with np.errstate(under="ignore"):
            return np.exp(math.log(S) + j * self.log_u + (i - j) * self.log_d)


@dataclass(slots=True)
class Induction:
    value: float
    #: Values and spots at dates 0, 1, 2 where they exist (for tree Greeks).
    levels: dict[int, tuple[FloatArray, FloatArray]] = field(default_factory=dict)
    boundary: object | None = None  # ExerciseBoundary (defined in crr.py for compatibility)
    raw: dict[str, NDArray[np.generic]] = field(default_factory=dict)


def _payoff(spot: FloatArray, K: float, is_call: bool) -> FloatArray:
    return np.maximum(spot - K, 0.0) if is_call else np.maximum(K - spot, 0.0)


def _runs(ex: NDArray[np.bool_]) -> list[tuple[int, int]]:
    idx = np.flatnonzero(ex)
    if idx.size == 0:
        return []
    breaks = np.flatnonzero(np.diff(idx) > 1)
    starts = np.concatenate(([idx[0]], idx[breaks + 1]))
    ends = np.concatenate((idx[breaks], [idx[-1]]))
    return [(int(a), int(b)) for a, b in zip(starts, ends, strict=True)]


def induct(
    spec: TreeSpec,
    S: float,
    K: float,
    is_call: bool,
    american: bool,
    want_boundary: bool,
    tie_rel_tol: float,
) -> Induction:
    n = spec.n
    V = _payoff(spec.spots(S, n), K, is_call)
    levels: dict[int, tuple[FloatArray, FloatArray]] = {}
    if n <= 2:  # the terminal date is itself one of the Greek levels (audit finding 5)
        levels[n] = (V.copy(), spec.spots(S, n))
    crit = np.full(n, np.nan)
    lo = np.full(n, np.nan)
    hi = np.full(n, np.nan)
    n_ex = np.zeros(n, dtype=np.int64)
    n_tie = np.zeros(n, dtype=np.int64)
    segs = np.zeros(n, dtype=np.int64)
    kind = np.zeros(n, dtype=np.int8)
    pu, pd, disc = spec.p_up, spec.p_down, spec.disc
    for i in range(n - 1, -1, -1):
        cont = disc * (pu * V[1 : i + 2] + pd * V[0 : i + 1])
        Si: FloatArray | None = None
        if american:
            Si = spec.spots(S, i)
            g = _payoff(Si, K, is_call)
            V = np.maximum(g, cont)
            if want_boundary:
                tol = tie_rel_tol * np.maximum(np.abs(cont), g)
                ex = g > cont + tol
                tie = (g > 0.0) & ~ex & (np.abs(g - cont) <= tol)
                n_ex[i], n_tie[i] = int(ex.sum()), int(tie.sum())
                runs = _runs(ex)
                segs[i] = len(runs)
                if runs:
                    lo[i], hi[i] = Si[runs[0][0]], Si[runs[-1][1]]
                    crit[i] = lo[i] if is_call else hi[i]
                    if len(runs) > 1:
                        kind[i] = 5
                    else:
                        a, b = runs[0]
                        bottom, top = a == 0, b == i
                        kind[i] = 4 if (bottom and top) else 1 if bottom else 2 if top else 3
        else:
            V = cont
        if i <= 2:
            levels[i] = (V.copy(), Si if Si is not None else spec.spots(S, i))
    raw: dict[str, NDArray[np.generic]] = {}
    if american and want_boundary:
        raw = {
            "crit": crit,
            "lo": lo,
            "hi": hi,
            "n_ex": n_ex,
            "n_tie": n_tie,
            "segs": segs,
            "kind": kind,
        }
    return Induction(float(V[0]), levels, None, raw)


@dataclass(frozen=True, slots=True)
class TreeGreeks:
    delta: float
    gamma: float
    theta: float
    availability: dict[str, str]


def tree_greeks(spec: TreeSpec, ind: Induction) -> TreeGreeks:
    """Delta and gamma from dates 1 and 2, using the actual node spots (valid for ud != 1).

    Theta = (V_{2, centre} - V_0)/(2 dt) is a dV/dt at fixed S only when the centre node at
    date 2 equals S, i.e. ln u + ln d = 0 (CRR). Otherwise it is reported as unavailable from
    the tree, and engines compute it by calendar-time repricing instead.
    """
    avail = {"delta": "ok", "gamma": "ok", "theta": "ok"}
    delta = gamma = theta = math.nan
    if 1 in ind.levels:
        v1, s1 = ind.levels[1]
        delta = float((v1[1] - v1[0]) / (s1[1] - s1[0]))
    else:
        avail["delta"] = "unavailable: needs n >= 1"
    if 2 in ind.levels:
        v2, s2 = ind.levels[2]
        d_up = (v2[2] - v2[1]) / (s2[2] - s2[1])
        d_dn = (v2[1] - v2[0]) / (s2[1] - s2[0])
        gamma = float((d_up - d_dn) / (0.5 * (s2[2] - s2[0])))
        if abs(spec.log_u + spec.log_d) <= 8 * EPS * abs(spec.log_u):
            theta = float((v2[1] - ind.value) / (2.0 * spec.dt))
        else:
            avail["theta"] = "unavailable from the tree: centre node at date 2 is not S (ud != 1)"
    else:
        avail["gamma"] = "unavailable: needs n >= 2"
        avail["theta"] = "unavailable: needs n >= 2"
    return TreeGreeks(delta, gamma, theta, avail)
