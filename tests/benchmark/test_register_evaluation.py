"""Evaluate every independently reproduced European reference against a
50-digit closed form (run explicitly: `pytest -m benchmark`)."""

from __future__ import annotations

import math
from pathlib import Path

import mpmath as mp
import pytest

from amopt.validation.benchmarks import Benchmark, load_register

ROOT = Path(__file__).resolve().parents[2]
REG = load_register(ROOT / "benchmarks" / "register.toml")


def _bsm_mp(i: dict[str, object]) -> float:
    with mp.workdps(50):
        S, K, T, r, q, s = (mp.mpf(str(i[k])) for k in ("S", "K", "T", "r", "q", "sigma"))
        sq = s * mp.sqrt(T)
        d1 = (mp.log(S / K) + (r - q + s**2 / 2) * T) / sq
        d2 = d1 - sq
        if i["right"] == "C":
            v = S * mp.e ** (-q * T) * mp.ncdf(d1) - K * mp.e ** (-r * T) * mp.ncdf(d2)
        else:
            v = K * mp.e ** (-r * T) * mp.ncdf(-d2) - S * mp.e ** (-q * T) * mp.ncdf(-d1)
        return float(v)


EURO = [
    b
    for b in REG
    if b.status == "independently_reproduced" and b.inputs.get("exercise") == "european"
]


@pytest.mark.parametrize("b", EURO, ids=[b.id for b in EURO])
def test_reproduced_european_references_hold(b: Benchmark) -> None:
    assert b.value is not None
    assert b.tolerance_abs is not None
    assert math.isclose(_bsm_mp(b.inputs), b.value, abs_tol=b.tolerance_abs, rel_tol=0)
