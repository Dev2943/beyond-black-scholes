"""Deterministic, named random streams.

Every stochastic component draws from a stream derived from one experiment
root seed and a stable stream name, for example ``"mc/paths"`` or
``"bootstrap/block"``. Streams are independent (NumPy ``SeedSequence``
spawning) and, unlike ``hash(name)``, the name-to-stream mapping does not
change between Python processes (``PYTHONHASHSEED``) or machines.

Determinism scope: the same root seed, stream name, NumPy version and
platform give bit-identical draws. Cross-platform or cross-version
reproducibility is NOT promised for the downstream floating-point results
(ADR-0005); experiment manifests record versions so differences can be traced.
"""

from __future__ import annotations

import hashlib

import numpy as np

__all__ = ["MAX_SEED", "generator", "stream_key"]

MAX_SEED = 2**63 - 1


def stream_key(name: str) -> tuple[int, ...]:
    """Map a stream name to a stable spawn key (four 32-bit words of BLAKE2b)."""
    if not name or name != name.strip():
        raise ValueError("stream name must be non-empty with no surrounding whitespace")
    digest = hashlib.blake2b(name.encode("utf-8"), digest_size=16).digest()
    return tuple(int.from_bytes(digest[i : i + 4], "little") for i in range(0, 16, 4))


def generator(root_seed: int, name: str) -> np.random.Generator:
    """Return an independent PCG64 generator for ``(root_seed, name)``."""
    if isinstance(root_seed, bool) or not isinstance(root_seed, int):
        raise TypeError("root_seed must be an int")
    if not 0 <= root_seed <= MAX_SEED:
        raise ValueError(f"root_seed must be in [0, {MAX_SEED}]")
    seq = np.random.SeedSequence(entropy=root_seed, spawn_key=stream_key(name))
    return np.random.Generator(np.random.PCG64(seq))
