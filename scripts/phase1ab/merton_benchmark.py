"""Merton (1976) jump-diffusion European call benchmark: a research script, not a pricer.

Inputs (master prompt): S = K = 100, T = 1, r = 0.05, q = 0, sigma = 0.20, lambda = 0.50,
mu_J = -0.10, delta = 0.15. Candidate value 11.661674787503742.

Conventions:
- Jumps multiply the price by J with ln J ~ N(mu_J, delta^2).
- kappa = E[J - 1] = exp(mu_J + delta^2/2) - 1.
- The risk-neutral log-price drift is r - q - lambda kappa - sigma^2/2.

Conditional on N = n jumps, ln S_T is normal with forward F_n = S e^{(r - q - lambda kappa) T}
(1 + kappa)^n and total variance v_n = sigma^2 T + n delta^2. Hence

    C = sum_n e^{-lambda T} (lambda T)^n / n! * e^{-rT} [F_n N(d1_n) - K N(d2_n)],

which rearranges to the usual lambda' = lambda (1 + kappa) form.

Truncation: each term is at most e^{-rT} F_n, so the remainder after N terms is at most
S e^{-qT} P(Poisson(lambda' T) > N). This is a rigorous bound.

Methods, all run here:
- M1: the series in float64, built on amopt's own BSM pricer;
- M2: the same series in 50-digit mpmath, independent of amopt;
- M3: the Lewis (2001) single-integral Fourier formula in 50-digit mpmath. It is first validated
  against the BSM closed form with lambda = 0, for K above and below the forward, to pin its
  sign convention;
- M4: QuantLib 1.40 BatesEngine in the Merton limit (vol-of-vol -> 0); JumpDiffusionEngine is
  not exposed by the Python bindings;
- M5: Monte Carlo, exact simulation of ln S_T, seeded, with the forward as a control variate.
  This is a sanity check only; its standard error is reported.
"""

from __future__ import annotations

import json
import math
import time

import mpmath as mp
import numpy as np

from amopt.core.seeds import generator
from amopt.pricing.bsm import bsm_price

S, K, T, r, q, sigma = 100.0, 100.0, 1.0, 0.05, 0.0, 0.20
lam, muJ, dJ = 0.50, -0.10, 0.15
CANDIDATE = 11.661674787503742
KAPPA_CANDIDATE = -0.08492568644084764


def series_float(n_terms: int) -> float:
    kappa = math.expm1(muJ + 0.5 * dJ * dJ)
    total = 0.0
    for n in range(n_terms):
        w = math.exp(-lam * T + n * math.log(lam * T) - math.lgamma(n + 1))
        vol_n = math.sqrt(sigma**2 + n * dJ**2 / T)
        # Express F_n through an effective dividend yield in amopt's BSM: F_n = S e^{(r - q_n) T}
        q_n = q + lam * kappa - n * math.log1p(kappa) / T
        total += w * float(bsm_price(S, K, T, r, q_n, vol_n, is_call=True).price)
    return total


def series_mp(n_terms: int, dps: int = 50) -> tuple[mp.mpf, mp.mpf, mp.mpf]:
    with mp.workdps(dps):
        S_, K_, T_, r_, q_, s_ = (mp.mpf(x) for x in (S, K, T, r, q, sigma))
        l_, m_, d_ = mp.mpf(lam), mp.mpf(muJ), mp.mpf(dJ)
        kappa = mp.exp(m_ + d_**2 / 2) - 1
        total = mp.mpf(0)
        for n in range(n_terms):
            w = mp.exp(-l_ * T_) * (l_ * T_) ** n / mp.factorial(n)
            Fn = S_ * mp.exp((r_ - q_ - l_ * kappa) * T_) * (1 + kappa) ** n
            v = mp.sqrt(s_**2 * T_ + n * d_**2)
            d1 = (mp.log(Fn / K_) + v**2 / 2) / v
            d2 = d1 - v
            total += w * mp.exp(-r_ * T_) * (Fn * mp.ncdf(d1) - K_ * mp.ncdf(d2))
        lam_p = l_ * (1 + kappa)
        # P(Poisson(lam' T) > N - 1) = regularised lower gamma P(N, lam' T)
        tail_prob = mp.gammainc(n_terms, 0, lam_p * T_, regularized=True)
        bound = S_ * mp.exp(-q_ * T_) * tail_prob
        return total, bound, kappa


def lewis_mp(lam_: float, K_: float, dps: int = 50) -> mp.mpf:
    """C = S e^{-qT} - sqrt(S K) e^{-(r+q)T/2} / pi * int_0^inf Re[e^{i u k} phi(u - i/2)] /
    (u^2 + 1/4) du, with k = ln(F/K) and phi the CF of X = ln(S_T / F), E[e^X] = 1."""
    with mp.workdps(dps):
        S_, T_, r_, q_, s_ = (mp.mpf(x) for x in (S, T, r, q, sigma))
        Kk, l_, m_, d_ = mp.mpf(K_), mp.mpf(lam_), mp.mpf(muJ), mp.mpf(dJ)
        kappa = mp.exp(m_ + d_**2 / 2) - 1
        F = S_ * mp.exp((r_ - q_) * T_)
        k = mp.log(F / Kk)

        def phi(u: mp.mpc) -> mp.mpc:
            jump = l_ * (mp.exp(1j * u * m_ - d_**2 * u**2 / 2) - 1)
            return mp.exp(T_ * (-1j * u * (s_**2 / 2 + l_ * kappa) - s_**2 * u**2 / 2 + jump))

        def integrand(u: mp.mpf) -> mp.mpf:
            z = u - 0.5j
            return mp.re(mp.exp(1j * u * k) * phi(z)) / (u**2 + mp.mpf(1) / 4)

        integral = mp.quad(integrand, [0, 5, 20, 60, mp.inf])
        return (
            S_ * mp.exp(-q_ * T_)
            - mp.sqrt(S_ * Kk) * mp.exp(-(r_ + q_) * T_ / 2) / mp.pi * integral
        )


def quantlib_value() -> dict[str, object]:
    """QuantLib's Python bindings (1.40) expose Merton76Process but not JumpDiffusionEngine.

    The closest available independent engine is BatesEngine (Heston plus Merton-style
    log-normal jumps). With v0 = theta = sigma^2 and vol-of-vol xi -> 0, the variance stays at
    sigma^2 and Bates reduces to Merton. That is a limit, not an identity, so several xi values
    are reported to show the convergence.
    """
    try:
        import QuantLib as ql  # type: ignore[import-untyped]
    except ImportError:
        return {"ran": False, "reason": "QuantLib not installed"}
    out: dict[str, object] = {
        "ran": True,
        "engine": "BatesEngine (Heston + lognormal jumps), Merton limit xi -> 0",
        "JumpDiffusionEngine_available": hasattr(ql, "JumpDiffusionEngine"),
    }
    today = ql.Date(2, 1, 2025)
    ql.Settings.instance().evaluationDate = today
    dc = ql.Actual365Fixed()
    expiry = today + 365  # T = 1 exactly under Actual/365F
    rts = ql.YieldTermStructureHandle(ql.FlatForward(today, r, dc, ql.Continuous))
    dts = ql.YieldTermStructureHandle(ql.FlatForward(today, q, dc, ql.Continuous))
    s0 = ql.QuoteHandle(ql.SimpleQuote(S))
    v = sigma * sigma
    for xi in (1e-3, 1e-4, 1e-5):
        for order in (144, 192):
            proc = ql.BatesProcess(rts, dts, s0, v, 1.0, v, xi, 0.0, lam, muJ, dJ)
            opt = ql.VanillaOption(
                ql.PlainVanillaPayoff(ql.Option.Call, K), ql.EuropeanExercise(expiry)
            )
            opt.setPricingEngine(ql.BatesEngine(ql.BatesModel(proc), order))
            out[f"xi={xi:g},order={order}"] = opt.NPV()
    return out


def monte_carlo(n_paths: int, seed: int) -> dict[str, float]:
    rng = generator(seed, "phase1ab/merton_mc")
    kappa = math.expm1(muJ + 0.5 * dJ * dJ)
    F = S * math.exp((r - q) * T)
    chunks, n_chunk = [], 1_000_000
    for _ in range(n_paths // n_chunk):
        z = rng.standard_normal(n_chunk)
        n = rng.poisson(lam * T, n_chunk)
        jumps = n * muJ + np.sqrt(n) * dJ * rng.standard_normal(n_chunk)
        lnST = (
            math.log(S)
            + (r - q - lam * kappa - 0.5 * sigma**2) * T
            + sigma * math.sqrt(T) * z
            + jumps
        )
        ST = np.exp(lnST)
        chunks.append((np.maximum(ST - K, 0.0), ST))
    pay = np.concatenate([c[0] for c in chunks]) * math.exp(-r * T)
    ctrl = np.concatenate([c[1] for c in chunks]) * math.exp(-r * T)
    ctrl_mean = F * math.exp(-r * T)
    cov = np.cov(pay, ctrl)
    beta = cov[0, 1] / cov[1, 1]
    adj = pay - beta * (ctrl - ctrl_mean)
    return {
        "paths": float(len(pay)),
        "plain": float(pay.mean()),
        "plain_se": float(pay.std(ddof=1) / math.sqrt(len(pay))),
        "control_variate": float(adj.mean()),
        "control_variate_se": float(adj.std(ddof=1) / math.sqrt(len(adj))),
        "seed": float(seed),
    }


def main() -> None:
    t0 = time.perf_counter()
    m2, bound, kappa = series_mp(60)
    m2_40, bound_40, _ = series_mp(40)
    m1 = series_float(60)
    # Validate the Lewis integral on BSM (lambda = 0) both sides of the forward.
    lewis_checks = {}
    for Kc in (80.0, 100.0, 125.0):
        ref = float(bsm_price(S, Kc, T, r, q, sigma, is_call=True).price)
        lewis_checks[f"K={Kc:g}"] = {"lewis": float(lewis_mp(0.0, Kc)), "bsm_closed_form": ref}
    m3 = lewis_mp(lam, K)
    out = {
        "inputs": {
            "S": S,
            "K": K,
            "T": T,
            "r": r,
            "q": q,
            "sigma": sigma,
            "lambda": lam,
            "mu_J": muJ,
            "delta_J": dJ,
        },
        "kappa": {
            "computed_mp": mp.nstr(kappa, 20),
            "candidate": KAPPA_CANDIDATE,
            "diff": float(kappa - mp.mpf(KAPPA_CANDIDATE)),
        },
        "M1_series_float64_60_terms": m1,
        "M2_series_mp50_60_terms": mp.nstr(m2, 25),
        "M2_truncation_bound_60_terms": mp.nstr(bound, 5),
        "M2_series_mp50_40_terms": mp.nstr(m2_40, 25),
        "M2_truncation_bound_40_terms": mp.nstr(bound_40, 5),
        "M3_lewis_fourier_mp50": mp.nstr(m3, 25),
        "M3_validation_on_bsm": lewis_checks,
        "M4_quantlib": quantlib_value(),
        "M5_monte_carlo": monte_carlo(4_000_000, 20261221),
        "candidate": CANDIDATE,
        "diff_M2_minus_candidate": float(m2 - mp.mpf(CANDIDATE)),
        "diff_M3_minus_M2": float(m3 - m2),
        "diff_M1_minus_M2": float(mp.mpf(m1) - m2),
        "perplexity_part2": {"value": 11.6617, "mc": 11.6595, "mc_se": 0.0117},
        "runtime_s": time.perf_counter() - t0,
    }
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
