"""All five Greeks vs high-precision finite differences of the mpmath *price*.

This check is independent of the analytic mpmath Greeks, which share our derivation. It pins
the sign and unit conventions: theta = -dV/dT per year, vega per 1.00 vol, rho per 1.00 rate.
The full step-size sweep is scripts/phase1ab/greeks_fd_sweep.py.
"""

from __future__ import annotations

import mpmath as mp
import pytest

from amopt.pricing.bsm import bsm_greeks
from amopt.validation.mpref import bsm_price_mp

POINTS = [
    (100, 100, 1.0, 0.05, 0.02, 0.2),
    (100, 80, 0.5, 0.03, 0.0, 0.25),
    (100, 125, 0.25, 0.03, 0.01, 0.3),
    (100, 102, 7 / 365, 0.04, 0.0, 0.35),
    (100, 105, 2.0, -0.01, -0.005, 0.18),
]
ARG = {"delta": 0, "gamma": 0, "vega": 5, "theta": 2, "rho": 3}


def _fd(args: tuple[float, ...], call: bool, greek: str) -> mp.mpf:
    with mp.workdps(80):
        h = mp.mpf("1e-20")
        a0 = [mp.mpf(x) for x in args]
        up, dn = list(a0), list(a0)
        up[ARG[greek]] += h
        dn[ARG[greek]] -= h

        def V(a: list[mp.mpf]) -> mp.mpf:
            S, K, T, r, q, v = a
            return bsm_price_mp(S, K, T, r, q, v, call, dps=80)

        if greek == "gamma":
            return (V(up) - 2 * V(a0) + V(dn)) / (h * h)
        d = (V(up) - V(dn)) / (2 * h)
        return -d if greek == "theta" else d


@pytest.mark.parametrize("args", POINTS)
@pytest.mark.parametrize("call", [True, False])
def test_analytic_greeks_match_high_precision_fd(args: tuple[float, ...], call: bool) -> None:
    g = bsm_greeks(*args, is_call=call)
    for greek in ARG:
        ref = _fd(args, call, greek)
        got = float(getattr(g, greek))
        assert abs(mp.mpf(got) - ref) <= 64 * 2.2e-16 * abs(ref), greek
