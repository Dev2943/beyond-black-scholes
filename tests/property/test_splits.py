"""Walk-forward splits: chronology, purge, embargo, holdout, nesting (Phase 2V-A).

Property tests over random configurations, plus adversarial examples."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from amopt.validation.splits import (
    SplitConfig,
    TrainOnlyScaler,
    fit_on_train,
    holdout_partition,
    nested_walk_forward,
    walk_forward,
)

pytestmark = pytest.mark.property


@st.composite
def configs(draw):  # type: ignore[no-untyped-def]
    h = draw(st.integers(1, 20))
    emb = draw(st.integers(h, h + 10))
    scheme = draw(st.sampled_from(["expanding", "rolling"]))
    return SplitConfig(
        horizon=h,
        initial_window=draw(st.integers(10, 80)),
        test_size=draw(st.integers(1, 30)),
        step=draw(st.integers(1, 30)),
        embargo=emb,
        scheme=scheme,
        rolling_window=draw(st.integers(5, 60)) if scheme == "rolling" else None,
        holdout=draw(st.sampled_from([0, 30, 60])),
    )


@settings(max_examples=150, deadline=None)
@given(cfg=configs(), n=st.integers(150, 400))
def test_folds_respect_chronology_purge_embargo_holdout(cfg: SplitConfig, n: int) -> None:
    dev, hold = holdout_partition(n, cfg)
    for f in walk_forward(n, cfg):
        a = f.test[0]
        assert max(f.train) < a  # walk-forward
        for i in f.train:  # every training label window ends before a - embargo
            assert i + cfg.horizon < a - cfg.effective_embargo
        for j in f.test:  # test targets realised inside development
            assert j in dev
            assert j + cfg.horizon < dev.stop - (cfg.effective_embargo if cfg.holdout else 0)
        assert set(f.train).isdisjoint(f.purged)
        assert set(f.train).isdisjoint(f.embargoed)
        assert set(f.train) | set(f.test) <= set(dev)  # holdout never in any fold
        assert set(f.test).isdisjoint(hold)
        if cfg.scheme == "rolling":
            assert cfg.rolling_window is not None
            assert len(f.train) <= cfg.rolling_window
        # no training label window [i, i+h] overlaps any test label window [j, j+h]
        assert max(f.train) + cfg.horizon < min(f.test)


@settings(max_examples=60, deadline=None)
@given(n=st.integers(250, 400), h=st.integers(1, 10))
def test_nested_inner_folds_use_outer_training_only(n: int, h: int) -> None:
    outer = SplitConfig(horizon=h, initial_window=120, test_size=20, embargo=h)
    inner = SplitConfig(horizon=h, initial_window=40, test_size=10, embargo=h)
    for f, inner_folds in nested_walk_forward(n, outer, inner):
        tr = set(f.train)
        for g in inner_folds:
            assert set(g.train) | set(g.test) <= tr
            assert max(g.test) + h <= max(f.train) + h  # inner targets realised before cut-off
            assert max(g.train) + h < min(g.test) - g.embargo


def test_purge_and_embargo_examples() -> None:
    cfg = SplitConfig(horizon=5, initial_window=50, test_size=10, embargo=5)
    f = walk_forward(200, cfg)[0]
    assert f.test[0] == 50
    assert f.purged == tuple(range(45, 50))  # i + 5 >= 50
    assert f.embargoed == tuple(range(40, 45))  # 45 <= i + 5 < 50 ... minus embargo
    assert f.train[-1] == 39


def test_short_embargo_is_refused_unless_documented() -> None:
    with pytest.raises(ValueError, match="embargo below"):
        SplitConfig(horizon=10, initial_window=50, test_size=5, embargo=3)
    SplitConfig(horizon=10, initial_window=50, test_size=5, embargo=3, allow_short_embargo=True)


def test_holdout_is_separated_by_embargo() -> None:
    cfg = SplitConfig(horizon=5, initial_window=50, test_size=10, embargo=5, holdout=40)
    _, hold = holdout_partition(300, cfg)
    last_test = max(j for f in walk_forward(300, cfg) for j in f.test)
    assert last_test + 5 < hold.start - 5
    assert hold.stop + 5 == 300  # holdout origins need their own targets


def test_train_only_scaler_equals_fit_on_truncated_data() -> None:
    """L6 at the fold level: fitting on the fold's training rows equals fitting on data
    truncated at the test origin minus purge/embargo; a full-sample fit does not."""
    rng = np.random.default_rng(0)
    dates = np.repeat(np.arange(200), 3)
    X = rng.standard_normal((600, 2)) + np.linspace(0, 5, 600)[:, None]  # trending: leaks show
    f = walk_forward(200, SplitConfig(horizon=5, initial_window=80, test_size=20, embargo=5))[1]
    sc = TrainOnlyScaler()
    fit_on_train(sc, X, dates, f)
    trunc = X[dates <= max(f.train)]
    ref = TrainOnlyScaler().fit(trunc)
    assert sc.mean_ is not None
    assert ref.mean_ is not None
    np.testing.assert_array_equal(sc.mean_, ref.mean_)
    full = TrainOnlyScaler().fit(X)
    assert full.mean_ is not None
    assert not np.allclose(full.mean_, sc.mean_)
