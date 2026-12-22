"""Evaluate every independently reproduced European reference against a
50-digit closed form (run explicitly: `pytest -m benchmark`)."""

from __future__ import annotations

import math
from pathlib import Path

import mpmath as mp
import numpy as np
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


AMERICAN_BSM = [
    b
    for b in REG
    if b.status == "independently_reproduced"
    and b.inputs.get("exercise") == "american"
    and b.model == "black-scholes-merton"
]


@pytest.mark.parametrize("b", AMERICAN_BSM, ids=[b.id for b in AMERICAN_BSM])
def test_reproduced_american_bsm_references_hold(b: Benchmark) -> None:
    """Both independent amopt methods, at CI-affordable resolutions with their verified
    extrapolations: LR first-order Richardson (12801/25601) and the PDE joint refinement
    Richardson (h = ln(K/S)/128, /256 with M = 10 m; order from the last two differences)."""
    from amopt.pricing.contracts import MarketState, VanillaContract
    from amopt.pricing.fd import FDConfig, FDEngine
    from amopt.pricing.lattice.lr import LRConfig, LREngine

    i = b.inputs
    S, K, T, r, q, v = (float(i[k]) for k in ("S", "K", "T", "r", "q", "sigma"))
    c = VanillaContract.of("call" if i["right"] == "C" else "put", "american", K, T)
    st = MarketState(S, r, q, v)
    assert b.value is not None
    assert b.tolerance_abs is not None
    na, nb = 12801, 25601
    la = LREngine(LRConfig(steps=na, european_twin=False)).price(c, st).value
    lb = LREngine(LRConfig(steps=nb, european_twin=False)).price(c, st).value
    assert math.isclose(
        (nb * lb - na * la) / (nb - na), b.value, abs_tol=b.tolerance_abs, rel_tol=0
    )
    D = abs(math.log(K / S))
    vals = [
        FDEngine(FDConfig(log_step=D / m, time_steps=10 * m)).price(c, st).value
        for m in (64, 128, 256)
    ]
    d1, d2 = vals[1] - vals[0], vals[2] - vals[1]
    p = math.log2(d1 / d2)
    assert math.isclose(vals[2] + d2 / (2**p - 1), b.value, abs_tol=b.tolerance_abs, rel_tol=0)


BERMUDAN = [
    b
    for b in REG
    if b.status == "independently_reproduced" and b.inputs.get("exercise") == "bermudan"
]


@pytest.mark.parametrize("b", BERMUDAN, ids=[b.id for b in BERMUDAN])
def test_reproduced_bermudan_references_hold(b: Benchmark) -> None:
    """Independent check at CI cost: CRR lattice (exact probability) with exercise only at the
    j/50 dates, pair average of n and n + dates with n = 10000 T (the pair average removes the
    CRR odd/even oscillation; Phase 2 generalised this from the single 50-date entry)."""
    import numpy as np

    from amopt.pricing.lattice.crr import lattice_params

    i = b.inputs
    S, K, T, r, q, v = (float(i[k]) for k in ("S", "K", "T", "r", "q", "sigma"))
    dates = round(50 * T)
    assert i["exercise_times"] == f"j/50, j = 1..{dates}"

    def value(n: int) -> float:
        lp = lattice_params(T, r, q, v, n)
        vals = np.maximum(K - S * np.exp(lp.a * (2.0 * np.arange(n + 1) - n)), 0.0)
        for step in range(n - 1, -1, -1):
            vals = lp.disc * (lp.p_up * vals[1:] + lp.p_down * vals[:-1])
            if step % (n // dates) == 0 and step > 0:
                vals = np.maximum(vals, K - S * np.exp(lp.a * (2.0 * np.arange(step + 1) - step)))
        return float(vals[0])

    n = round(10000 * T)
    est = 0.5 * (value(n) + value(n + dates))
    assert b.value is not None
    assert b.tolerance_abs is not None
    assert math.isclose(est, b.value, abs_tol=b.tolerance_abs, rel_tol=0)


SCORING = [b for b in REG if b.status == "independently_reproduced" and b.model == "scoring-rule"]


@pytest.mark.parametrize("b", SCORING, ids=[b.id for b in SCORING])
def test_reproduced_scoring_rule_references_hold(b: Benchmark) -> None:
    """Phase 2V metric references: closed-form CRPS, and the sample (fair) estimator from a
    large deterministic quantile sample of the same normal distribution."""
    from scipy.stats import norm

    from amopt.validation.metrics import crps_gaussian, crps_sample

    i = b.inputs
    assert b.value is not None
    assert b.tolerance_abs is not None
    got = float(crps_gaussian(i["mu"], i["sigma"], i["y"]))
    assert math.isclose(got, b.value, abs_tol=b.tolerance_abs, rel_tol=0)
    m = 20000
    sample = norm.ppf((np.arange(m) + 0.5) / m, loc=i["mu"], scale=i["sigma"])
    est = float(crps_sample(sample[None, :], [i["y"]], fair=True)[0])
    assert abs(est - b.value) < 1e-4  # quantile-grid discretisation of the sample estimator
