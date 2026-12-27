"""Chronological evaluation: walk-forward splits with purging, embargo, nested selection and a
reserved final holdout (Phase 2V-A).

Index convention: dates are integer positions 0..n-1 on the trading calendar. A row at origin i
has a target that is realised at i + h (h = forecast horizon in trading days), so its *label
window* is [i, i + h].

Rules enforced (handover Part 4, section 1 items 6-7; Part 5 validation module):

* walk-forward: every training origin precedes every test origin of its fold;
* purge: a training origin i is dropped if its label window reaches the first test origin a,
  i.e. kept only if i + h < a (strictly: the training target is realised before a);
* embargo e: additionally kept only if i + h < a - e. The default policy requires e >= h
  ("embargo of at least the forecast horizon"); a smaller embargo needs ``allow_short_embargo``;
* test origins j are used only if their own target is realised inside the period that owns
  them (j + h < limit): a development fold never needs data from the holdout;
* expanding (training from date 0) or rolling (the last ``rolling_window`` admissible origins);
* holdout: the last ``holdout`` dates are reserved; development targets must be realised before
  the holdout starts minus the embargo, so development never touches holdout outcomes;
* nested: inner folds for model selection are built only from the outer fold's training
  origins, with the same purge and embargo relative to each inner test block.

Training-only preprocessing: :class:`TrainOnlyScaler` (and any object with fit/transform) is
fitted on training rows only by :func:`fit_on_train`; leakage test L6 checks the fit equals one
made on data truncated at the test origin.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray

__all__ = [
    "Fold",
    "SplitConfig",
    "TrainOnlyScaler",
    "fit_on_train",
    "holdout_partition",
    "holdout_walk_forward",
    "nested_walk_forward",
    "walk_forward",
]


@dataclass(frozen=True, slots=True)
class SplitConfig:
    horizon: int
    initial_window: int
    test_size: int
    step: int | None = None  # default: test_size (non-overlapping test blocks)
    embargo: int | None = None  # default: horizon
    scheme: str = "expanding"  # or "rolling"
    rolling_window: int | None = None
    holdout: int = 0
    allow_short_embargo: bool = False

    def __post_init__(self) -> None:
        if self.horizon < 1 or self.initial_window < 1 or self.test_size < 1:
            raise ValueError("horizon, initial_window and test_size must be >= 1")
        if self.scheme not in ("expanding", "rolling"):
            raise ValueError("scheme must be 'expanding' or 'rolling'")
        if self.scheme == "rolling" and (self.rolling_window is None or self.rolling_window < 1):
            raise ValueError("rolling scheme needs rolling_window >= 1")
        if self.step is not None and self.step < 1:
            raise ValueError("step must be >= 1")
        if self.holdout < 0:
            raise ValueError("holdout must be >= 0")
        if self.embargo is not None and self.embargo < 0:
            raise ValueError("embargo must be >= 0")
        if self.effective_embargo < self.horizon and not self.allow_short_embargo:
            raise ValueError("embargo below the forecast horizon (set allow_short_embargo to "
                             "override, and document why)")  # fmt: skip

    @property
    def effective_embargo(self) -> int:
        return self.horizon if self.embargo is None else self.embargo

    @property
    def effective_step(self) -> int:
        return self.test_size if self.step is None else self.step


@dataclass(frozen=True, slots=True)
class Fold:
    index: int
    train: tuple[int, ...]
    test: tuple[int, ...]
    purged: tuple[int, ...]  # dropped because their label window reaches the test block
    embargoed: tuple[int, ...]  # dropped by the embargo beyond the purge
    horizon: int
    embargo: int

    @property
    def origin(self) -> int:
        return self.test[0]


def holdout_partition(n: int, cfg: SplitConfig) -> tuple[range, range]:
    """(development origins, holdout origins). Development targets are realised before
    holdout_start - embargo; holdout origins need their targets inside the sample."""
    if cfg.holdout == 0:
        return range(0, n), range(0)
    start = n - cfg.holdout
    if start <= cfg.initial_window:
        raise ValueError("holdout leaves no development period")
    return range(0, start), range(start, n - cfg.horizon)


def _folds(lo: int, hi: int, limit: int, cfg: SplitConfig, first_index: int = 0) -> list[Fold]:
    """Folds over candidate origins lo..hi-1 whose targets must be realised before ``limit``."""
    h, e = cfg.horizon, cfg.effective_embargo
    folds: list[Fold] = []
    a = lo + cfg.initial_window
    k = first_index
    while True:
        test = tuple(j for j in range(a, min(a + cfg.test_size, hi)) if j + h < limit)
        if not test:
            break
        start = lo
        cand = list(range(start, a))
        purged = tuple(i for i in cand if i + h >= a)
        embargoed = tuple(i for i in cand if a - e <= i + h < a)
        train = [i for i in cand if i + h < a - e]
        if cfg.scheme == "rolling":
            assert cfg.rolling_window is not None
            train = train[-cfg.rolling_window :]
        if train:
            folds.append(Fold(k, tuple(train), test, purged, embargoed, h, e))
            k += 1
        a += cfg.effective_step
    return folds


def walk_forward(n: int, cfg: SplitConfig) -> list[Fold]:
    """Development-period folds (the holdout is never part of any fold)."""
    dev, _ = holdout_partition(n, cfg)
    limit = dev.stop - (cfg.effective_embargo if cfg.holdout else 0)
    return _folds(dev.start, dev.stop, limit, cfg)


def holdout_walk_forward(n: int, cfg: SplitConfig, first: int) -> list[Fold]:
    """Final-holdout folds (Phase 10B): test blocks of ``test_size`` origins from ``first``
    (the first holdout session) to the end of the sample, each origin's target realised
    inside the sample (j + h < n). Training is expanding from day 0 with the same purge and
    embargo as development, so every fold refits on information before its test block only.
    ``cfg.holdout`` must be 0 (the sample here IS the holdout's whole history)."""
    if cfg.holdout:
        raise ValueError("holdout folds take the full sample (cfg.holdout must be 0)")
    if not cfg.initial_window <= first < n:
        raise ValueError("the first holdout origin must follow the initial window")
    h, e = cfg.horizon, cfg.effective_embargo
    folds: list[Fold] = []
    a, k = first, 0
    while a < n:
        test = tuple(j for j in range(a, min(a + cfg.test_size, n)) if j + h < n)
        if not test:
            break
        cand = list(range(0, a))
        purged = tuple(i for i in cand if i + h >= a)
        embargoed = tuple(i for i in cand if a - e <= i + h < a)
        train = [i for i in cand if i + h < a - e]
        if cfg.scheme == "rolling":
            assert cfg.rolling_window is not None
            train = train[-cfg.rolling_window :]
        if train:
            folds.append(Fold(k, tuple(train), test, purged, embargoed, h, e))
            k += 1
        a += cfg.effective_step
    return folds


def nested_walk_forward(n: int, outer: SplitConfig,
                        inner: SplitConfig) -> list[tuple[Fold, list[Fold]]]:  # fmt: skip
    """Outer folds, each with inner folds built ONLY from that outer fold's training origins.
    Inner test targets must be realised before the outer fold's training cut-off."""
    if inner.horizon != outer.horizon:
        raise ValueError("inner and outer horizons must match")
    out = []
    for f in walk_forward(n, outer):
        lo, hi = f.train[0], f.train[-1] + 1
        cut = hi + outer.horizon  # every training target is realised before this index
        inner_folds = _folds(lo, hi, cut, inner)
        for g in inner_folds:
            assert set(g.train) | set(g.test) <= set(f.train)
        out.append((f, inner_folds))
    return out


class _Transform(Protocol):
    def fit(self, X: NDArray[np.float64]) -> Any: ...

    def transform(self, X: NDArray[np.float64]) -> NDArray[np.float64]: ...


@dataclass
class TrainOnlyScaler:
    """Column standardisation fitted on the rows it is given (and nothing else)."""

    mean_: NDArray[np.float64] | None = None
    scale_: NDArray[np.float64] | None = None

    def fit(self, X: NDArray[np.float64]) -> TrainOnlyScaler:
        X = np.asarray(X, dtype=np.float64)
        self.mean_ = X.mean(axis=0)
        sd = X.std(axis=0, ddof=0)
        self.scale_ = np.where(sd > 0.0, sd, 1.0)
        return self

    def transform(self, X: NDArray[np.float64]) -> NDArray[np.float64]:
        if self.mean_ is None or self.scale_ is None:
            raise RuntimeError("fit before transform")
        out: NDArray[np.float64] = (np.asarray(X, dtype=np.float64) - self.mean_) / self.scale_
        return out


def fit_on_train(transform: _Transform, X: NDArray[np.float64], row_dates: NDArray[np.int64],
                 fold: Fold) -> tuple[NDArray[np.float64], NDArray[np.float64]]:  # fmt: skip
    """Fit on rows whose origin is a training date of ``fold``; transform train and test rows."""
    tr = np.isin(row_dates, fold.train)
    te = np.isin(row_dates, fold.test)
    transform.fit(X[tr])
    return transform.transform(X[tr]), transform.transform(X[te])
