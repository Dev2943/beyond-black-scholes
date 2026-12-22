"""Source-level check of an observed QuantLib 1.40 binomial American anomaly.

Hypothesis (from reading ql/pricingengines/vanilla/discretizedvanillaoption.cpp,
DiscretizedVanillaOption::postAdjustValuesImpl, and ql/timegrid.cpp):

* The American branch applies the exercise condition only when
  ``now <= stoppingTimes_[1]`` (an exact floating-point comparison), whereas the
  European branch uses ``isOnTime`` (``close_enough``).
* ``stoppingTimes_[1] = grid.closestTime(T)`` and grid times are ``(T/n)*i``, so
  ``stoppingTimes_[1] = (T/n)*n``, which can be one rounding below ``T``.
* The lattice initialises the asset at time ``T`` exactly, so when
  ``(T/n)*n < T`` the terminal payoff is never applied and terminal values stay
  at 0 (from ``reset``); exercise starts one step earlier.

This script checks (1) that every step count with American < European has
``(T/n)*n < T`` and (2) that an independent numpy log-drift CRR lattice with the
terminal payoff omitted reproduces QuantLib's American NPV on those step counts.
Synthetic inputs only.
"""

from __future__ import annotations

import math

import numpy as np
import QuantLib as ql

TODAY = ql.Date(2, 1, 2025)
DC = ql.Actual365Fixed()


def ql_price(
    s: float,
    k: float,
    days: int,
    r: float,
    q: float,
    v: float,
    american: bool,
    n: int,
    put: bool = True,
) -> float:
    ql.Settings.instance().evaluationDate = TODAY
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(s)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, q, DC, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, r, DC, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(TODAY, ql.NullCalendar(), v, DC)),
    )
    ex = ql.AmericanExercise(TODAY, TODAY + days) if american else ql.EuropeanExercise(TODAY + days)
    kind = ql.Option.Put if put else ql.Option.Call
    opt = ql.VanillaOption(ql.PlainVanillaPayoff(kind, k), ex)
    opt.setPricingEngine(ql.BinomialVanillaEngine(proc, "crr", n))
    return float(opt.NPV())


def numpy_crr(
    s: float,
    k: float,
    t: float,
    r: float,
    q: float,
    v: float,
    n: int,
    terminal_payoff: bool,
    put: bool = True,
) -> float:
    dt = t / n
    dx = v * math.sqrt(dt)
    pu = 0.5 + 0.5 * (r - q - 0.5 * v * v) * dt / dx
    disc = math.exp(-r * dt)
    sign = -1.0 if put else 1.0

    def spots(i: int) -> np.ndarray:
        return s * np.exp(dx * (2.0 * np.arange(i + 1) - i))

    vals = np.maximum(sign * (spots(n) - k), 0.0) if terminal_payoff else np.zeros(n + 1)
    for i in range(n - 1, -1, -1):
        vals = disc * (pu * vals[1:] + (1.0 - pu) * vals[:-1])
        vals = np.maximum(vals, sign * (spots(i) - k))
    return float(vals[0])


def main() -> None:
    cases = [
        ("phase1c negative rate put", 100.0, 90.0, 182, -0.01, -0.005, 0.18),
        ("positive rate put", 100.0, 90.0, 182, 0.01, 0.005, 0.18),
        ("1y put", 100.0, 90.0, 365, 0.01, 0.005, 0.18),
    ]
    for name, s, k, days, r, q, v in cases:
        t = DC.yearFraction(TODAY, TODAY + days)
        short, anomalies, max_err_short, max_err_full = 0, 0, 0.0, 0.0
        not_subset = 0
        for n in range(2, 801):
            g = ql.TimeGrid(t, n)
            grid_short = g[len(g) - 1] < t
            am = ql_price(s, k, days, r, q, v, True, n)
            eu = ql_price(s, k, days, r, q, v, False, n)
            anomaly = am < eu - 1e-12
            short += grid_short
            anomalies += anomaly
            not_subset += anomaly and not grid_short
            recon = numpy_crr(s, k, t, r, q, v, n, terminal_payoff=not grid_short)
            err = abs(recon - am)
            if grid_short:
                max_err_short = max(max_err_short, err)
            else:
                max_err_full = max(max_err_full, err)
        print(
            f"{name}: n=2..800, grid-short {short}, American<European {anomalies}, "
            f"anomalies outside grid-short {not_subset}"
        )
        print(
            f"   max |numpy - QL American|: grid-short (no terminal payoff) "
            f"{max_err_short:.2e}; other n (with payoff) {max_err_full:.2e}"
        )
    # The Phase 1C observation itself
    t = DC.yearFraction(TODAY, TODAY + 182)
    g = ql.TimeGrid(t, 500)
    print(
        "phase1c n=500: (T/n)*n - T =",
        g[len(g) - 1] - t,
        " QL am",
        ql_price(100, 90, 182, -0.01, -0.005, 0.18, True, 500),
        " numpy no-terminal",
        numpy_crr(100, 90, t, -0.01, -0.005, 0.18, 500, False),
        " numpy correct",
        numpy_crr(100, 90, t, -0.01, -0.005, 0.18, 500, True),
    )


if __name__ == "__main__":
    main()
