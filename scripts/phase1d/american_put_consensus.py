"""American put benchmark (S36 K40 T1 r6% q0 s20%): converged estimates from independent methods,
and the theta-definition check against QuantLib (synthetic inputs only).

    uv run --no-sync python -I scripts/phase1d/american_put_consensus.py

Writes docs/phase1d/results/american_put_consensus.json.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import QuantLib as ql

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.pricing.bsm import bsm_greeks, bsm_price  # noqa: E402
from amopt.pricing.contracts import MarketState, VanillaContract  # noqa: E402
from amopt.pricing.fd import FDConfig, FDEngine  # noqa: E402
from amopt.pricing.lattice import CRRConfig, CRREngine  # noqa: E402
from amopt.pricing.lattice.lr import LRConfig, LREngine  # noqa: E402

S, K, T, r, q, v = 36.0, 40.0, 1.0, 0.06, 0.0, 0.2
D = math.log(K / S)
C = VanillaContract.of("put", "american", K, T)
ST = MarketState(S, r, q, v)
TODAY = ql.Date(2, 1, 2025)
DC = ql.Actual365Fixed()
OUT: dict[str, Any] = {}


def fdv(m: int, M: int, **kw: Any) -> float:
    return FDEngine(FDConfig(log_step=D / m, time_steps=M, **kw)).price(C, ST).value


def qfd(days: int, n: int, right: Any = None, american: bool = True) -> tuple[float, float]:
    ql.Settings.instance().evaluationDate = TODAY
    proc = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(S)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, q, DC, ql.Continuous)),
        ql.YieldTermStructureHandle(ql.FlatForward(TODAY, r, DC, ql.Continuous)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(TODAY, ql.NullCalendar(), v, DC)),
    )
    ex = ql.AmericanExercise(TODAY, TODAY + days) if american else ql.EuropeanExercise(TODAY + days)
    o = ql.VanillaOption(ql.PlainVanillaPayoff(ql.Option.Put, K), ex)
    o.setPricingEngine(ql.FdBlackScholesVanillaEngine(proc, n, n))
    return float(o.NPV()), float(o.theta())


def main() -> None:
    # PDE, stage 1: space Richardson (order 2 verified) at fixed M
    Mfix = 8000
    s128, s256 = fdv(128, Mfix), fdv(256, Mfix)
    space_x = s256 + (s256 - s128) / 3.0
    # stage 2: time refinement at m = 256 (CN R4), observed order from three levels
    tv = {M: fdv(256, M) for M in (2000, 4000, 8000)}
    d1, d2 = tv[4000] - tv[2000], tv[8000] - tv[4000]
    p_t = math.log2(d1 / d2)
    time_corr = d2 / (2**p_t - 1.0)  # remaining time error at M = 8000
    pde = space_x + time_corr
    OUT["pde"] = {"m128_M8000": s128, "m256_M8000": s256, "space_richardson": space_x,
                  "time_values_m256": tv, "time_order": p_t, "time_correction": time_corr,
                  "estimate": pde}  # fmt: skip
    # LR first-order Richardson in n (order 1 verified, monotone)
    a, b = 25601, 51201
    la = LREngine(LRConfig(steps=a, european_twin=False)).price(C, ST).value
    lb = LREngine(LRConfig(steps=b, european_twin=False)).price(C, ST).value
    OUT["lr"] = {"n25601": la, "n51201": lb, "estimate": (b * lb - a * la) / (b - a)}
    # CRR odd/even average
    crr = [CRREngine(CRRConfig(steps=n, european_twin=False)).price(C, ST).value
           for n in (40000, 40001)]  # fmt: skip
    OUT["crr_odd_even_40000"] = 0.5 * sum(crr)
    # QuantLib FD Richardson (as Phase 1C)
    q4, q8 = qfd(365, 4000)[0], qfd(365, 8000)[0]
    OUT["quantlib_fd_richardson"] = 2 * q8 - q4
    ests = [OUT["pde"]["estimate"], OUT["lr"]["estimate"], OUT["quantlib_fd_richardson"]]
    OUT["spread_extrapolated"] = max(ests) - min(ests)
    for k_, v_ in OUT.items():
        print(k_, v_)

    # Theta-definition check. European first: QuantLib FD theta vs BSM analytic and vs the
    # one-sided 0.99-day difference of the exact BSM price.
    h = 0.99 / 365.0
    bs_theta = float(bsm_greeks(S, K, T, r, q, v, is_call=False).theta)
    bs_fwd = (float(bsm_price(S, K, T - h, r, q, v, is_call=False).price)
              - float(bsm_price(S, K, T, r, q, v, is_call=False).price)) / h  # fmt: skip
    q_eu = {n: qfd(365, n, american=False)[1] for n in (1000, 2000, 4000)}
    OUT["theta_european"] = {"bsm_analytic": bs_theta, "bsm_forward_0p99day": bs_fwd,
                             "quantlib_fd_theta": q_eu}  # fmt: skip
    # American: QuantLib theta() vs amopt PDE (central and its 0.99-day forward difference)
    p = FDEngine(FDConfig(log_step=D / 256, time_steps=2560, greeks=True)).price(C, ST)
    fwd = (FDEngine(FDConfig(log_step=D / 256, time_steps=2560)).price(
        VanillaContract.of("put", "american", K, T - h), ST).value - p.value) / h  # fmt: skip
    q_am = {n: qfd(365, n)[1] for n in (1000, 2000, 4000)}
    OUT["theta_american"] = {"pde_central": p.greeks.theta,
                             "pde_operator": p.diagnostics["theta_operator"],
                             "pde_forward_0p99day": fwd, "quantlib_fd_theta": q_am}  # fmt: skip
    print("theta_european", OUT["theta_european"])
    print("theta_american", OUT["theta_american"])
    out = ROOT / "docs" / "phase1d" / "results" / "american_put_consensus.json"
    out.write_text(json.dumps(OUT, indent=1, default=str))


if __name__ == "__main__":
    main()
