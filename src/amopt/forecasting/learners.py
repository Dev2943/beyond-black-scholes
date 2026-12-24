"""Phase 9 learners: numpy only, deterministic under a seed (docs/phase9/specification.md §4).

Every transform is fitted on TRAINING rows only and applied unchanged afterwards (leakage
control L6). Nothing here knows about markets, dates or targets: callers pass matrices.

* ``Preprocessor``: training-median imputation with a missing indicator per column that
  had missing training values, winsorization at the training 1st/99th percentiles, and
  standardization by the training mean and standard deviation.
* ``ridge_fit``: ridge regression with an unpenalized intercept (closed form).
* ``quad_expand``: squares and pairwise products of the first k standardized columns (the
  nonlinear statistical baseline: ridge on a quadratic basis).
* ``GBDT``: histogram gradient-boosted regression trees, squared loss, shrinkage, row
  subsampling, early stopping on a validation set chosen by the caller.
* ``LocScale``: a distributional forecast from any mean model: a ridge model of the log
  absolute validation residual (the scale) and the empirical distribution of standardized
  validation residuals (the shape). Residuals come from rows the mean model did not see.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

F64 = NDArray[np.float64]

__all__ = ["GBDT", "LocScale", "Preprocessor", "quad_expand", "ridge_fit", "select_lambda"]


# ------------------------------------------------------------------ preprocessing
@dataclass
class Preprocessor:
    """Fitted on training rows only; ``transform`` never refits."""

    med: F64 = field(default_factory=lambda: np.empty(0))
    lo: F64 = field(default_factory=lambda: np.empty(0))
    hi: F64 = field(default_factory=lambda: np.empty(0))
    mu: F64 = field(default_factory=lambda: np.empty(0))
    sd: F64 = field(default_factory=lambda: np.empty(0))
    indicators: NDArray[np.int64] = field(default_factory=lambda: np.empty(0, np.int64))
    constant: NDArray[np.bool_] = field(default_factory=lambda: np.empty(0, bool))

    def fit(self, X: F64) -> Preprocessor:
        X = np.asarray(X, float)
        miss = ~np.isfinite(X)
        with np.errstate(all="ignore"):
            self.med = np.nanmedian(np.where(miss, np.nan, X), axis=0)
        self.med = np.where(np.isfinite(self.med), self.med, 0.0)
        self.indicators = np.flatnonzero(miss.any(axis=0))
        Xi = np.where(miss, self.med, X)
        self.lo = np.quantile(Xi, 0.01, axis=0)
        self.hi = np.quantile(Xi, 0.99, axis=0)
        Xw = np.clip(Xi, self.lo, self.hi)
        self.mu = Xw.mean(axis=0)
        sd = Xw.std(axis=0)
        self.constant = sd < 1e-12
        self.sd = np.where(self.constant, 1.0, sd)
        return self

    def transform(self, X: F64) -> F64:
        X = np.asarray(X, float)
        miss = ~np.isfinite(X)
        Xi = np.where(miss, self.med, X)
        Z = (np.clip(Xi, self.lo, self.hi) - self.mu) / self.sd
        Z[:, self.constant] = 0.0
        if self.indicators.size:
            Z = np.hstack([Z, miss[:, self.indicators].astype(float)])
        return Z


# ------------------------------------------------------------------------ ridge
def ridge_fit(Z: F64, y: F64, lam: float) -> tuple[float, F64]:
    """Intercept (unpenalized) and coefficients of ridge regression on centred columns."""
    zm, ym = Z.mean(axis=0), float(y.mean())
    Zc = Z - zm
    A = Zc.T @ Zc + lam * Z.shape[0] * np.eye(Z.shape[1])
    beta = np.linalg.solve(A, Zc.T @ (y - ym))
    return ym - float(zm @ beta), beta


def select_lambda(Ztr: F64, ytr: F64, Zva: F64, yva: F64, lams: Sequence[float]) -> float:
    """The validation-MSE-minimizing penalty (ties: the larger, simpler model)."""
    best, best_l = math.inf, float(lams[-1])
    for lam in sorted(lams, reverse=True):
        b0, b = ridge_fit(Ztr, ytr, lam)
        mse = float(np.mean((b0 + Zva @ b - yva) ** 2))
        if mse < best - 1e-12:
            best, best_l = mse, float(lam)
    return best_l


def quad_expand(Z: F64, k: int) -> F64:
    """Z plus squares and pairwise products of its first k columns."""
    k = min(k, Z.shape[1])
    extra = [Z[:, i] * Z[:, j] for i in range(k) for j in range(i, k)]
    return np.hstack([Z, np.column_stack(extra)]) if extra else Z


# ------------------------------------------------------------------------- GBDT
@dataclass
class _Tree:
    feat: NDArray[np.int64]
    thr: NDArray[np.int64]  # split: bin <= thr goes left
    left: NDArray[np.int64]
    right: NDArray[np.int64]
    value: F64  # leaf values (internal nodes: 0)


@dataclass
class GBDT:
    """Histogram gradient boosting for squared loss. ``max_bins`` training-quantile bins
    per feature; depth-limited trees; L2 leaf penalty; row subsampling per tree with a
    seeded generator; early stopping when the validation loss has not improved for
    ``patience`` trees (the best iteration is kept)."""

    n_trees: int = 300
    depth: int = 3
    lr: float = 0.05
    min_leaf: int = 50
    l2: float = 1.0
    subsample: float = 0.8
    max_bins: int = 32
    patience: int = 30
    seed: int = 0
    edges: list[F64] = field(default_factory=list)
    base: float = 0.0
    trees: list[_Tree] = field(default_factory=list)
    best_iter: int = 0
    val_curve: list[float] = field(default_factory=list)

    def _bin(self, X: F64) -> NDArray[np.uint8]:
        """Bin indices as uint8 (at most 33 bins): 1 byte per value, so a 160,000-row,
        60-column training matrix needs about 10 MB."""
        if self.max_bins > 254:
            raise ValueError("max_bins must be at most 254")
        B = np.empty(X.shape, np.uint8)
        for f, e in enumerate(self.edges):
            B[:, f] = np.searchsorted(e, X[:, f], side="right")
        return B

    def _grow(self, B: NDArray[np.uint8], g: F64, rows: NDArray[np.int64]) -> _Tree:
        nb = self.max_bins + 1
        F = B.shape[1]
        offs = np.arange(F) * nb
        feat: list[int] = []
        thr: list[int] = []
        left: list[int] = []
        right: list[int] = []
        value: list[float] = []

        def node(idx: NDArray[np.int64], d: int) -> int:
            k = len(feat)
            for lst in (feat, thr, left, right):
                lst.append(-1)
            G, n = float(g[idx].sum()), idx.size
            value.append(-G / (n + self.l2))
            if d == self.depth or n < 2 * self.min_leaf:
                return k
            flat = (B[idx].astype(np.int64) + offs).ravel()
            gs = np.bincount(flat, weights=np.repeat(g[idx], F), minlength=F * nb)
            cs = np.bincount(flat, minlength=F * nb).astype(float)
            gs2, cs2 = gs.reshape(F, nb).cumsum(1), cs.reshape(F, nb).cumsum(1)
            gr, cr = G - gs2, n - cs2
            ok = (cs2 >= self.min_leaf) & (cr >= self.min_leaf)
            gain = np.where(
                ok, gs2**2 / (cs2 + self.l2) + gr**2 / (cr + self.l2) - G**2 / (n + self.l2), -1.0
            )
            f, b = np.unravel_index(int(np.argmax(gain)), gain.shape)
            if gain[f, b] <= 1e-12:
                return k
            m = B[idx, f] <= b
            feat[k], thr[k], value[k] = int(f), int(b), 0.0
            left[k] = node(idx[m], d + 1)
            right[k] = node(idx[~m], d + 1)
            return k

        node(rows, 0)
        return _Tree(np.array(feat), np.array(thr), np.array(left), np.array(right),
                     np.array(value))  # fmt: skip

    @staticmethod
    def _apply(t: _Tree, B: NDArray[np.uint8]) -> F64:
        pos = np.zeros(B.shape[0], np.int64)
        while True:
            f = t.feat[pos]
            internal = f >= 0
            if not internal.any():
                return t.value[pos]
            ii = np.flatnonzero(internal)
            go_left = B[ii, f[ii]] <= t.thr[pos[ii]]
            pos[ii] = np.where(go_left, t.left[pos[ii]], t.right[pos[ii]])

    def fit(self, X: F64, y: F64, Xva: F64 | None = None, yva: F64 | None = None) -> GBDT:
        rng = np.random.default_rng(self.seed)
        self.edges = []
        for f in range(X.shape[1]):
            q = np.unique(np.quantile(X[:, f], np.linspace(0, 1, self.max_bins + 1)[1:-1]))
            self.edges.append(q)
        B = self._bin(X)
        self.base = float(y.mean())
        pred = np.full(y.size, self.base)
        Bv = self._bin(Xva) if Xva is not None else None
        pv = np.full(0 if yva is None else yva.size, self.base)
        self.trees, self.val_curve = [], []
        best, since = math.inf, 0
        for it in range(self.n_trees):
            rows = np.flatnonzero(rng.random(y.size) < self.subsample)
            tree = self._grow(B, pred - y, rows)
            tree.value = tree.value * self.lr
            self.trees.append(tree)
            pred += self._apply(tree, B)
            if Bv is not None and yva is not None:
                pv += self._apply(tree, Bv)
                loss = float(np.mean((pv - yva) ** 2))
                self.val_curve.append(loss)
                if loss < best - 1e-12:
                    best, since, self.best_iter = loss, 0, it + 1
                else:
                    since += 1
                    if since >= self.patience:
                        break
        if Bv is None:
            self.best_iter = len(self.trees)
        self.trees = self.trees[: self.best_iter]
        return self

    def predict(self, X: F64) -> F64:
        B = self._bin(X)
        out = np.full(X.shape[0], self.base)
        for t in self.trees:
            out += self._apply(t, B)
        return out


# ----------------------------------------------------------- distributional wrapper
@dataclass
class LocScale:
    """y | x ~ mean(x) + exp(s(x)) * e, with s a ridge model of log|validation residual| and
    e drawn from the standardized validation residuals. ``scale=False``: s is constant (the
    ablation: does modelling the scale help?)."""

    scale: bool = True
    lam: float = 0.01  # light: standardized features (a penalty of 1 halves every slope)
    s0: float = 0.0
    sbeta: F64 = field(default_factory=lambda: np.empty(0))
    pool: F64 = field(default_factory=lambda: np.empty(0))

    def fit(self, Zva: F64, resid: F64) -> LocScale:
        la = np.log(np.abs(resid) + 1e-6)
        if self.scale:
            self.s0, self.sbeta = ridge_fit(Zva, la, self.lam)
        else:
            self.s0, self.sbeta = float(la.mean()), np.zeros(Zva.shape[1])
        e = resid / np.exp(self.s0 + Zva @ self.sbeta)
        self.pool = np.sort(e[np.isfinite(e)])
        if self.pool.size < 30:
            raise ValueError("LocScale: fewer than 30 validation residuals")
        return self

    def sample(self, mean: F64, Z: F64, n: int, rng: np.random.Generator) -> F64:
        """(rows, n) draws; the same residual indices for every row (common random numbers)."""
        sc = np.exp(self.s0 + Z @ self.sbeta)
        j = rng.integers(0, self.pool.size, n)
        return mean[:, None] + sc[:, None] * self.pool[j][None, :]


def inner_split(days: NDArray[np.int64], H: int, frac: float = 0.25) -> tuple[Any, Any]:
    """Boolean masks (inner-train, inner-validation) over training rows by ORIGIN day: the
    last ``frac`` of origin days validate; inner-train rows end ``H`` days before the first
    validation origin (embargo), so no inner-train target overlaps a validation origin."""
    u = np.unique(days)
    cut = u[math.floor((1 - frac) * u.size)]
    return days + H < cut, days >= cut


Model = Callable[[F64], F64]
