"""Content hashing for artifacts, datasets and configurations.

Two hash kinds:

* :func:`file_sha256` hashes raw bytes, for data files and outputs.
* :func:`canonical_sha256` hashes a JSON-compatible value after canonical
  serialisation (sorted keys, no whitespace, ``repr``-exact floats), so two
  semantically equal configurations hash equally regardless of key order.

Non-finite floats are rejected: NaN/inf in a configuration or reference value
is almost always a bug, and JSON cannot represent them portably.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

__all__ = ["canonical_json", "canonical_sha256", "file_sha256"]

_CHUNK = 1 << 20


def file_sha256(path: str | Path) -> str:
    """SHA-256 of a file's bytes, as lowercase hex."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _check(value: Any, where: str = "$") -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"non-finite float at {where}")
    if isinstance(value, Mapping):
        for k, v in value.items():
            if not isinstance(k, str):
                raise TypeError(f"non-string key {k!r} at {where}")
            _check(v, f"{where}.{k}")
    elif isinstance(value, Sequence) and not isinstance(value, str | bytes):
        for i, v in enumerate(value):
            _check(v, f"{where}[{i}]")
    elif not isinstance(value, str | int | float | bool | type(None)):
        raise TypeError(f"unsupported type {type(value).__name__} at {where}")


def canonical_json(value: Any) -> str:
    """Deterministic JSON text for a JSON-compatible value."""
    _check(value)
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def canonical_sha256(value: Any) -> str:
    """SHA-256 of :func:`canonical_json`, as lowercase hex."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
