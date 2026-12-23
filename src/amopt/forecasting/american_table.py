"""Repricing tables for American options with discrete cash dividends.

One 1D finite-difference solve (:func:`amopt.models.fd1d.price_fd1d`, ADR-0014 model A with
its Phase 1D safeguards) prices a contract for EVERY spot on its grid. A table therefore holds,
for one contract, one valuation date and one dividend schedule, the American value V(S, sigma)
on the FD spot grid at ``SIGMA_NODES`` volatilities. Scenario prices come from interpolation:

* in ln S: linear on each node's own FD grid (each node's grid is sized by its volatility, so
  low-volatility nodes are not under-resolved; spacing a few tenths of a percent);
* in ln sigma: local cubic Lagrange interpolation on the four nearest nodes (a scenario
  volatility outside the nodes is clamped to them and counted).

The grid is centred on the STRIKE (static contract information), not on any spot, so a table
depends only on (contract terms, valuation date, the dividend schedule assumed) and is shared
by every origin, horizon and method that targets that date: no information from after an
origin enters through the numerical grid. Accuracy is measured in the tests against direct FD
solves at random (S, sigma), and the table is also used to invert American implied volatility
(monotone in sigma), so prices and implied volatilities are mutually consistent.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import brentq

from amopt.models.fd1d import FD1DConfig, price_fd1d

__all__ = ["SIGMA_NODES", "AmericanTable", "TableError", "build_table"]

F64 = NDArray[np.float64]
SIGMA_NODES = tuple(float(x) for x in np.exp(np.linspace(math.log(0.05), math.log(1.2), 8)))
TABLE_FD = FD1DConfig(nx=121, nt=40, width_sd=8.0)


class TableError(RuntimeError):
    """A table could not be built (an FD solve failed its safeguards)."""


@dataclass(frozen=True)
class AmericanTable:
    K: float
    T: float
    call: bool
    american: bool
    dividends: tuple[tuple[float, float], ...]
    x: tuple[F64, ...]  # ln S grid of each node
    sig: F64  # volatility nodes
    V: tuple[F64, ...]  # values on each node's grid

    def value(self, S: F64 | float, sigma: F64 | float) -> tuple[F64, int]:
        """V at (S, sigma) (broadcast); returns (values, number clamped in sigma or S)."""
        S_, s_ = np.broadcast_arrays(np.asarray(S, float), np.asarray(sigma, float))
        lx = np.log(np.maximum(S_, 1e-300))
        ls = np.log(np.maximum(s_, 1e-300))
        nodes = np.log(self.sig)
        clamped = int(np.sum((ls < nodes[0]) | (ls > nodes[-1])))
        ls = np.clip(ls, nodes[0], nodes[-1])
        # value at every node for every point (linear in ln S on that node's grid; beyond a
        # grid the FD boundary value is used)
        per_node = np.stack(
            [np.interp(lx.ravel(), self.x[i], self.V[i]) for i in range(len(nodes))]
        )
        j = np.clip(np.searchsorted(nodes, ls.ravel()) - 2, 0, len(nodes) - 4)
        out = np.zeros(ls.size)
        lsr = ls.ravel()
        for a in range(4):
            la = np.ones(ls.size)
            for b in range(4):
                if b != a:
                    la *= (lsr - nodes[j + b]) / (nodes[j + a] - nodes[j + b])
            out += la * per_node[j + a, np.arange(ls.size)]
        return out.reshape(S_.shape), clamped

    def implied_vol(self, price: float, S: float) -> float:
        """Inverse of ``value`` in sigma at spot S (NaN outside the node range)."""
        lo, hi = float(self.sig[0]), float(self.sig[-1])

        def f(s: float) -> float:
            return float(self.value(S, s)[0]) - price

        flo, fhi = f(lo), f(hi)
        if not (flo < 0 < fhi):
            return math.nan
        return float(brentq(f, lo, hi, xtol=1e-7))


def build_table(
    K: float,
    T: float,
    r: float,
    q: float,
    *,
    call: bool,
    american: bool = True,
    dividends: Sequence[tuple[float, float]] = (),
    nodes: Sequence[float] = SIGMA_NODES,
    cfg: FD1DConfig = TABLE_FD,
) -> AmericanTable:
    """Price the contract at every node volatility on a strike-centred grid."""
    xs, rows = [], []
    for s in nodes:
        grid: list[tuple[F64, F64]] = []
        res = price_fd1d(
            K,
            K,
            T,
            r,
            q,
            call=call,
            american=american,
            sigma=float(s),
            dividends=tuple(dividends),
            cfg=cfg,
            grid_out=grid,
        )
        if not res.ok:
            raise TableError(f"FD solve failed at sigma={s:.3g}: {res.reason}")
        S, V = grid[0]
        xs.append(np.log(S))
        rows.append(V)
    return AmericanTable(
        K, T, call, american, tuple(dividends), tuple(xs), np.asarray(nodes, float), tuple(rows)
    )
