"""Leisen-Reimer binomial tree: European and American vanilla options (Phase 1D-A).

Source verification (docs/phase1d/literature.md; math register R5):
- Leisen & Reimer, "Binomial models for option valuation - examining and improving
  convergence", Univ. Bonn SFB 303 discussion paper B-309, March 1995. The working paper
  states the tree on printed p. 14 (section 4), equations (24:1)-(24:4):
  p' = h(d1; n), p = h(d2; n), u = r_hat p'/p, d = (r_hat - p u)/(1 - p). It requires an
  odd number of steps n = 2j + 1 for the Peizer-Pratt inversions (footnote 7, p. 13).
- The Peizer-Pratt method-2 inversion h(z; n) is garbled in every text extraction of the
  working paper available here. The form used below is that of QuantLib 1.40
  (ql/math/distributions/binomialdistribution.hpp, PeizerPrattMethod2Inversion, tag v1.40,
  commit 06edddbd), which agrees with the instruction text. It is checked independently
  (scripts/phase1d/peizer_pratt_check.py): with X ~ Bin(n, h(z; n)) and j = (n + 1)/2,
  P[X >= j] - Phi(z) is O(n^-2) (7.8e-7 at n = 101, 8.1e-9 at n = 1001, 50-digit exact tails),
  and h(-z) = 1 - h(z) exactly.
- The published version (Applied Mathematical Finance 3(4):319-346, 1996) has NOT been read.
  Verification against it is pending (literature register L-LR-2).

Numerics:
- h(z; n) = 1/2 +- 1/2 sqrt(1 - e^{-x}), x = a^2 (n + 1/6), a = z/(n + 1/3 + 0.1/(n + 1)).
  The small tail is formed as e^{-x} / (2 (1 + sqrt(-expm1(-x)))) and the large one as its
  complement, so neither p nor 1 - p is obtained by cancellation; their logarithms are formed
  directly (ln 0.5 - x - log1p(s) and log1p(-small)).
- ln u = (r - q) dt + ln p' - ln p and ln d = (r - q) dt + ln(1 - p') - ln(1 - p), so
  p u + (1 - p) d = e^{(r-q)dt} holds by construction and node prices come from logarithms.
- Saturated probabilities (|d1| or |d2| too large for n, so a tail is not a normal float64)
  are reported as INVALID_LATTICE, never clipped. Node exponents are checked before any
  exponential of a node is formed.
- Theta: the tree's centre node at date 2 is not S (ud != 1), so theta comes from central
  calendar-time repricing at fixed S, theta = -(V(T + h) - V(T - h))/(2h), h = T * theta_bump_rel.
  Delta and gamma use the tree's actual node spots at dates 1 and 2.
- The American lattice applies the terminal payoff at t = T unconditionally (cf. the observed
  QuantLib 1.40 behaviour documented in docs/phase1d/quantlib-american-terminal.md).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final

import numpy as np

from amopt.pricing.bsm import Regime, bsm_price
from amopt.pricing.contracts import (
    ContractPrice,
    ExerciseStyle,
    GreekSet,
    MarketState,
    PricingStatus,
    VanillaContract,
)
from amopt.pricing.deterministic import continuous_american, discrete_american
from amopt.pricing.lattice._tree import Induction, TreeSpec, induct, tree_greeks
from amopt.pricing.lattice.crr import MAX_LATTICE_STEPS, MAX_NODE_EXPONENT, _boundary

EPS: Final = float(np.finfo(np.float64).eps)
TINY: Final = float(np.finfo(np.float64).tiny)
LN_HALF: Final = math.log(0.5)


@dataclass(frozen=True, slots=True)
class PPTails:
    """h(z; n) and 1 - h(z; n), each formed without cancellation, with their logarithms."""

    p: float
    q: float  # 1 - p
    log_p: float
    log_q: float


def peizer_pratt_2(z: float, n: int) -> PPTails:
    """Peizer-Pratt method-2 inversion (see module docstring for its verification status)."""
    if n < 1 or n % 2 == 0:
        raise ValueError("Peizer-Pratt inversion requires an odd n >= 1")
    if z == 0.0:
        return PPTails(0.5, 0.5, LN_HALF, LN_HALF)
    a = abs(z) / (n + 1.0 / 3.0 + 0.1 / (n + 1.0))
    x = a * a * (n + 1.0 / 6.0)  # may be inf for absurd z: tails then underflow to 0
    e = math.exp(-x)
    s = math.sqrt(-math.expm1(-x))  # sqrt(1 - e^{-x})
    small = 0.5 * e / (1.0 + s)  # = (1 - s)/2
    log_small = LN_HALF - x - math.log1p(s)
    big = 1.0 - small  # = (1 + s)/2, in [1/2, 1]: no cancellation
    log_big = math.log1p(-small)
    if z > 0.0:
        return PPTails(big, small, log_big, log_small)
    return PPTails(small, big, log_small, log_big)


@dataclass(frozen=True, slots=True)
class LRParams:
    n: int
    dt: float
    d1: float
    d2: float
    p: float  # h(d2; n): risk-neutral up probability
    p_down: float  # 1 - h(d2; n), formed as its own tail
    p_dash: float  # h(d1; n)
    log_u: float
    log_d: float
    disc: float
    admissible: bool
    reason: str


def lr_params(S: float, K: float, T: float, r: float, q: float, sigma: float, n: int) -> LRParams:
    """Tree parameters (24:1)-(24:4). Precondition: S, K, T, sigma > 0, finite, n odd."""
    if n < 1 or n % 2 == 0:
        raise ValueError("Leisen-Reimer requires an odd step count n = 2j + 1")
    dt = T / n
    vt = sigma * math.sqrt(T)
    nan = math.nan
    if not vt > 0.0:
        why = "sigma sqrt(T) underflows"
        return LRParams(n, dt, nan, nan, nan, nan, nan, nan, nan, nan, False, why)
    d2 = (math.log(S) - math.log(K) + (r - q) * T) / vt - 0.5 * vt
    d1 = d2 + vt
    t2, t1 = peizer_pratt_2(d2, n), peizer_pratt_2(d1, n)
    disc = math.exp(-r * dt)
    if min(t2.p, t2.q, t1.p, t1.q) < TINY or not (math.isfinite(d1) and math.isfinite(d2)):
        return LRParams(
            n, dt, d1, d2, t2.p, t2.q, t1.p, nan, nan, disc, False,
            "Peizer-Pratt probabilities saturate: |d1| or |d2| too large for n steps",
        )  # fmt: skip
    g = (r - q) * dt
    log_u = g + t1.log_p - t2.log_p
    log_d = g + t1.log_q - t2.log_q
    ok = math.isfinite(log_u) and math.isfinite(log_d) and log_d < g < log_u
    return LRParams(
        n, dt, d1, d2, t2.p, t2.q, t1.p, log_u, log_d, disc, ok,
        "ok" if ok else "tree factors do not bracket the forward (d < r_hat < u fails)",
    )  # fmt: skip


def lr_domain_issue(S: float, prm: LRParams) -> str | None:
    """Reason the n-step tree's node prices cannot be represented, or None."""
    if prm.n > MAX_LATTICE_STEPS:
        return f"steps {prm.n} above the supported maximum {MAX_LATTICE_STEPS}"
    reach = prm.n * max(abs(prm.log_u), abs(prm.log_d))
    if not abs(math.log(S)) + reach <= MAX_NODE_EXPONENT:
        return "tree node prices exceed float64 range (|ln S| + n max(|ln u|, |ln d|) > 700)"
    return None


@dataclass(frozen=True, slots=True)
class LRConfig:
    steps: int = 1001
    greeks: bool = False
    boundary: bool = False
    european_twin: bool = True
    tie_rel_tol: float = 64 * EPS
    vega_bump_rel: float = 1e-4
    rho_bump_abs: float = 1e-5
    #: Calendar-time repricing step for theta, as a fraction of T.
    theta_bump_rel: float = 1e-4

    def __post_init__(self) -> None:
        if not isinstance(self.steps, int) or isinstance(self.steps, bool) or self.steps < 1:
            raise ValueError("steps must be an int >= 1")
        if self.steps % 2 == 0:
            # Never silently changed (QuantLib 1.40 silently uses steps + 1).
            raise ValueError("Leisen-Reimer requires an odd step count n = 2j + 1")
        if not (
            self.tie_rel_tol >= 0
            and self.vega_bump_rel > 0
            and self.rho_bump_abs > 0
            and 0 < self.theta_bump_rel < 0.5
        ):
            raise ValueError("tolerances and bumps must be positive (theta_bump_rel < 0.5)")


def _ready(
    S: float, K: float, T: float, r: float, q: float, v: float, n: int
) -> tuple[TreeSpec | None, LRParams | None, str | None, PricingStatus]:
    prm = lr_params(S, K, T, r, q, v, n)
    if not prm.admissible:
        return None, prm, prm.reason, PricingStatus.INVALID_LATTICE
    issue = lr_domain_issue(S, prm)
    if issue is not None:
        return None, prm, issue, PricingStatus.OUT_OF_DOMAIN
    spec = TreeSpec(n, prm.dt, prm.log_u, prm.log_d, prm.p, prm.p_down, prm.disc)
    return spec, prm, None, PricingStatus.OK


class LREngine:
    """Leisen-Reimer tree implementing :class:`amopt.pricing.contracts.Pricer`."""

    name = "leisen_reimer"

    def __init__(self, config: LRConfig | None = None) -> None:
        self.config = config or LRConfig()

    def price(self, contract: VanillaContract, state: MarketState) -> ContractPrice:
        cfg = self.config
        S, K, T = state.spot, contract.strike, contract.maturity
        r, q, v = state.rate, state.dividend_yield, state.volatility
        call, american = contract.is_call, contract.exercise is ExerciseStyle.AMERICAN

        def result(value: float, status: PricingStatus, **diag: object) -> ContractPrice:
            greeks = diag.pop("_greeks", None)
            return ContractPrice(
                value=value,
                status=status,
                engine=self.name,
                contract=contract,
                state=state,
                greeks=greeks,  # type: ignore[arg-type]
                diagnostics=diag,
            )

        if state.cash_dividends:  # ADR-0014: a recombining tree cannot carry model A
            return result(
                math.nan,
                PricingStatus.UNSUPPORTED,
                reason="cash dividends need the FD engine (ADR-0014)",
            )
        ref = bsm_price(S, K, T, r, q, v, is_call=call)
        regime = int(ref.regime)
        if regime == Regime.OUT_OF_DOMAIN:
            return result(math.nan, PricingStatus.OUT_OF_DOMAIN, input_issues=int(ref.input_issues))
        if regime == Regime.EXPIRY:
            return result(contract.payoff(S), PricingStatus.OK, regime="expiry")
        if regime in (Regime.ZERO_VOL, Regime.ZERO_SPOT):
            label = "zero_vol" if regime == Regime.ZERO_VOL else "zero_spot"
            if not american:
                return result(float(ref.price), PricingStatus.OK, regime=label)
            cont = continuous_american(S, K, T, r, q, is_call=call)
            disc = discrete_american(S, K, T, r, q, cfg.steps, is_call=call)
            return result(
                disc.value,
                PricingStatus.OK,
                regime=label,
                exercise_dates=cfg.steps + 1,
                continuous_time_value=cont.value,
                continuous_time_tau=cont.tau,
                discrete_tau=disc.tau,
                note="sigma = 0: exercise restricted to the tree dates i T / n",
            )

        n = cfg.steps
        spec, prm, why, st = _ready(S, K, T, r, q, v, n)
        diag: dict[str, object] = {"steps": n}
        if prm is not None:
            diag.update(
                {"d1": prm.d1, "d2": prm.d2, "p_up": prm.p, "p_down": prm.p_down,
                 "p_dash": prm.p_dash}
            )  # fmt: skip
        if spec is None:
            return result(math.nan, st, reason=why, **diag)
        diag.update({"u": math.exp(spec.log_u), "d": math.exp(spec.log_d), "dt": spec.dt})
        ind = induct(spec, S, K, call, american, cfg.boundary, cfg.tie_rel_tol)
        value = ind.value
        if not math.isfinite(value):
            return result(math.nan, PricingStatus.NUMERICAL_FAILURE, **diag)
        diag["bsm_european"] = float(ref.price)
        if american and cfg.european_twin:
            euro = induct(spec, S, K, call, False, False, cfg.tie_rel_tol).value
            diag["lattice_european"] = euro
            diag["early_exercise_premium"] = value - euro
            diag["early_exercise_premium_vs_bsm"] = value - float(ref.price)
        if american and cfg.boundary:
            diag["boundary"] = _boundary(ind, spec, call, r, q)
        if cfg.greeks:
            greeks, avail = self._greeks(contract, state, ind, spec)
            diag["_greeks"] = greeks
            diag["greek_availability"] = avail
        status = PricingStatus.UNDERFLOW if 0.0 < value < TINY else PricingStatus.OK
        return result(value, status, regime="lattice", **diag)

    def _aux_value(
        self, S: float, K: float, T: float, r: float, q: float, v: float, call: bool, am: bool
    ) -> tuple[float, str]:
        spec, _, why, _ = _ready(S, K, T, r, q, v, self.config.steps)
        if spec is None:
            return math.nan, f"unavailable: {why}"
        val = induct(spec, S, K, call, am, False, self.config.tie_rel_tol).value
        if not math.isfinite(val):
            return math.nan, "unavailable: non-finite auxiliary tree value"
        return val, "ok"

    def _greeks(
        self, contract: VanillaContract, state: MarketState, ind: Induction, spec: TreeSpec
    ) -> tuple[GreekSet, dict[str, str]]:
        cfg = self.config
        tg = tree_greeks(spec, ind)
        avail = dict(tg.availability)
        S, K, T = state.spot, contract.strike, contract.maturity
        r, q, v = state.rate, state.dividend_yield, state.volatility
        call, am = contract.is_call, contract.exercise is ExerciseStyle.AMERICAN

        def central(lo: tuple[float, float, float], hi: tuple[float, float, float],
                    h: float, name: str) -> float:  # fmt: skip
            a, wa = self._aux_value(S, K, lo[0], lo[1], q, lo[2], call, am)
            b, wb = self._aux_value(S, K, hi[0], hi[1], q, hi[2], call, am)
            if wa != "ok" or wb != "ok":
                avail[name] = wa if wa != "ok" else wb
                return math.nan
            avail[name] = "ok"
            return (b - a) / (2.0 * h)

        hv = cfg.vega_bump_rel * v
        vega = central((T, r, v - hv), (T, r, v + hv), hv, "vega")
        hr = cfg.rho_bump_abs
        rho = central((T, r - hr, v), (T, r + hr, v), hr, "rho")
        ht = cfg.theta_bump_rel * T
        theta = -central((T - ht, r, v), (T + ht, r, v), ht, "theta")
        if avail["theta"] == "ok":
            avail["theta"] = "ok (calendar-time repricing at fixed S)"
        greeks = GreekSet(
            delta=tg.delta,
            gamma=tg.gamma,
            vega=vega,
            theta=theta,
            rho=rho,
            method=(
                "leisen_reimer: delta/gamma from tree dates 1-2 (actual node spots); "
                "theta by calendar-time repricing; vega/rho central bump-reprice"
            ),
        )
        return greeks, avail


def lr_price(
    contract: VanillaContract, state: MarketState, config: LRConfig | None = None
) -> ContractPrice:
    """Functional form of :class:`LREngine`."""
    return LREngine(config).price(contract, state)
