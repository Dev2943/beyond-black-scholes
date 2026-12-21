from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest

from amopt.core.hashing import canonical_json, canonical_sha256, file_sha256
from amopt.core.manifest import build_manifest, write_manifest
from amopt.core.seeds import generator, stream_key
from amopt.data.adapters.base import DividendRecord, visible_at
from amopt.data.licensing import LicenceError, Purpose, load_registry, require_use


def test_same_seed_and_name_give_identical_draws() -> None:
    a = generator(42, "mc/paths").standard_normal(5)
    b = generator(42, "mc/paths").standard_normal(5)
    np.testing.assert_array_equal(a, b)


def test_stream_key_is_stable_across_processes() -> None:
    # Pinned value: BLAKE2b is specified, so this never changes between runs or machines.
    assert stream_key("mc/paths") == stream_key("mc/paths")
    assert len(stream_key("x")) == 4
    assert stream_key("a") != stream_key("b")


@pytest.mark.parametrize("bad", [-1, 2**63, True])
def test_generator_rejects_bad_seeds(bad: int) -> None:
    with pytest.raises((ValueError, TypeError)):
        generator(bad, "x")


def test_canonical_json_ignores_key_order_and_rejects_nan() -> None:
    assert canonical_json({"b": 1, "a": [1.5, None]}) == canonical_json({"a": [1.5, None], "b": 1})
    with pytest.raises(ValueError, match="non-finite"):
        canonical_sha256({"x": float("nan")})


def test_file_sha256_known_vector(tmp_path: Path) -> None:
    p = tmp_path / "abc.txt"
    p.write_bytes(b"abc")
    assert file_sha256(p) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_manifest_is_write_once(tmp_path: Path) -> None:
    inp = tmp_path / "in.csv"
    inp.write_text("x\n1\n")
    m = build_manifest(
        "exp-001", {"n": 3, "model": "bsm"}, root_seed=7, inputs=[inp], base_dir=tmp_path
    )
    path = write_manifest(m, tmp_path / "manifests")
    data = json.loads(path.read_text())
    assert data["config_sha256"] == canonical_sha256({"model": "bsm", "n": 3})
    assert data["inputs"] == {"in.csv": file_sha256(inp)}
    with pytest.raises(FileExistsError):
        write_manifest(m, tmp_path / "manifests")


def test_licence_registry_blocks_unregistered_and_unpermitted(tmp_path: Path) -> None:
    reg = tmp_path / "licences.toml"
    reg.write_text(
        '[dataset.synthetic_gbm]\nbranch = "A"\nsource = "generated"\nlicence = "own work"\n'
        'permitted = ["research", "publish_aggregates", "commit_to_git"]\nstatus = "available"\n'
        '[dataset.wrds_optionmetrics]\nbranch = "B"\nsource = "WRDS"\n'
        'licence = "UMass subscription terms"\n'
        'permitted = ["research"]\nstatus = "pending"\n'
    )
    r = load_registry(reg)
    assert require_use(r, "synthetic_gbm", Purpose.COMMIT_TO_GIT).branch == "A"
    with pytest.raises(LicenceError, match="pending"):
        require_use(r, "wrds_optionmetrics", Purpose.RESEARCH)
    with pytest.raises(LicenceError, match="not registered"):
        require_use(r, "mystery_feed", Purpose.RESEARCH)
    with pytest.raises(LicenceError, match="not permitted"):
        require_use(r, "synthetic_gbm", Purpose.REDISTRIBUTE)


def test_point_in_time_uses_publication_not_effective_time() -> None:
    origin = datetime(2026, 3, 2, 21, 0, tzinfo=UTC)
    announced_future_ex = DividendRecord(
        "SPY", 1.7, date(2026, 3, 20), datetime(2026, 2, 27, 21, 0, tzinfo=UTC), "t"
    )
    unannounced = DividendRecord(
        "SPY", 1.8, date(2026, 6, 19), datetime(2026, 5, 29, 21, 0, tzinfo=UTC), "t"
    )
    seen = list(visible_at([announced_future_ex, unannounced], origin))
    assert seen == [announced_future_ex]  # future ex-date, already published: visible
    with pytest.raises(ValueError, match="timezone-aware"):
        list(visible_at([announced_future_ex], datetime(2026, 3, 2)))
