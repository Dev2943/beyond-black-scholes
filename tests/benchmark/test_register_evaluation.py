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
    if b.status == "independently_reproduced"
    and b.inputs.get("exercise") == "european"
    and b.model == "black-scholes-merton"
]


@pytest.mark.parametrize("b", EURO, ids=[b.id for b in EURO])
def test_reproduced_european_references_hold(b: Benchmark) -> None:
    assert b.value is not None
    assert b.tolerance_abs is not None
    assert math.isclose(_bsm_mp(b.inputs), b.value, abs_tol=b.tolerance_abs, rel_tol=0)


def _merton_series_mp(i: dict[str, object], n_terms: int = 60) -> float:
    with mp.workdps(50):
        S, K, T, r, q, s = (mp.mpf(str(i[k])) for k in ("S", "K", "T", "r", "q", "sigma"))
        lam, mu, d = (mp.mpf(str(i[k])) for k in ("lambda", "mu_J", "delta_J"))
        kappa = mp.exp(mu + d**2 / 2) - 1
        total = mp.mpf(0)
        for n in range(n_terms):
            w = mp.exp(-lam * T) * (lam * T) ** n / mp.factorial(n)
            Fn = S * mp.exp((r - q - lam * kappa) * T) * (1 + kappa) ** n
            v = mp.sqrt(s**2 * T + n * d**2)
            d1 = (mp.log(Fn / K) + v**2 / 2) / v
            total += w * mp.exp(-r * T) * (Fn * mp.ncdf(d1) - K * mp.ncdf(d1 - v))
        return float(total)


MERTON = [b for b in REG if b.status == "independently_reproduced" and b.model.startswith("merton")]


@pytest.mark.parametrize("b", MERTON, ids=[b.id for b in MERTON])
def test_reproduced_merton_references_hold(b: Benchmark) -> None:
    assert b.value is not None
    assert b.tolerance_abs is not None
    assert math.isclose(_merton_series_mp(b.inputs), b.value, abs_tol=b.tolerance_abs, rel_tol=0)


DETERMINISTIC = [
    b for b in REG if b.status == "independently_reproduced" and b.model == "deterministic-american"
]


@pytest.mark.parametrize("b", DETERMINISTIC, ids=[b.id for b in DETERMINISTIC])
def test_reproduced_deterministic_american_hold(b: Benchmark) -> None:
    from amopt.pricing.deterministic import continuous_american

    i = b.inputs
    assert b.value is not None
    assert b.tolerance_abs is not None
    out = continuous_american(
        float(i["S"]),
        float(i["K"]),
        float(i["T"]),
        float(i["r"]),
        float(i["q"]),
        is_call=i["right"] == "C",
    )
    assert math.isclose(out.value, b.value, abs_tol=b.tolerance_abs, rel_tol=0)
