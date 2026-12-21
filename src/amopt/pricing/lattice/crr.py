"""Cox-Ross-Rubinstein binomial lattice: European and American vanilla options.

Source verification (docs/phase1c/crr-math.md; math register R3):
- Checked against Cox, Ross & Rubinstein, "Option pricing: a simplified approach", working-paper
  version March 1979, revised July 1979, published under the same title in J. Financial
  Economics 7(3):229-263:
  - u = e^{sigma sqrt(t/n)} and d = 1/u (sections 5-6);
  - p = (r_hat - d)/(u - d), with r_hat the one-period riskless growth;
  - the no-arbitrage condition u > r_hat > d (section 3);
  - the American recursion value = max(continuation, exercise) (section 6).
- The paper treats dividends only as a proportional payout on ex-dates. The continuous-yield
  form below, with r_hat = e^{(r-q)dt} for the drift and e^{-r dt} for discounting, is derived
  in crr-math.md section 2, not taken from the paper.

Numerics:
- p = (expm1((r-q)dt) - expm1(-a)) / (expm1(a) - expm1(-a)) with a = sigma sqrt(dt), and 1 - p
  from its own numerator, so neither cancels for small a or for p near 0 or 1.
- An inadmissible lattice (p outside (0, 1)) is reported as INVALID_LATTICE with the smallest
  admissible step count. It is never clipped.
- Backward induction keeps one O(n) value vector; node prices are S exp(a (2j - i)), formed
  per step, never as repeated products.
- Exercise classification at each American node:
  - strict exercise: g > c + tol;
  - tie: |g - c| <= tol with g > 0, where tol = tie_rel_tol * max(|c|, g);
  - zero payoff: g = 0, never exercised.
  The value is max(g, c) in every case; ties change no price, only the boundary diagnostics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import numpy as np
from numpy.typing import NDArray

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

FloatArray = NDArray[np.float64]
EPS: Final = float(np.finfo(np.float64).eps)
#: Largest exponent of a lattice node, ln S + sigma sqrt(T n); keeps every node price finite.
MAX_NODE_EXPONENT: Final = 700.0


class Probability(StrEnum):
    #: p = (e^{(r-q)dt} - d)/(u - d): the paper's martingale probability (default).
    EXACT = "exact"
    #: p = 1/2 + 1/2 (r - q - sigma^2/2) sqrt(dt) / sigma: matches the log-drift, not the
    #: martingale condition. This is what QuantLib 1.40's BinomialVanillaEngine "crr" uses
    #: (verified empirically to <= 5e-11, crr-math.md section 5). Provided only so that the
    #: lattice machinery can be compared with QuantLib under identical assumptions.
    LOG_DRIFT = "log_drift"


@dataclass(frozen=True, slots=True)
class CRRConfig:
    steps: int = 1000
    probability: Probability = Probability.EXACT
    greeks: bool = False
    boundary: bool = False
    richardson: bool = False
    #: For American contracts, also price the European twin on the same lattice (needed for the
    #: lattice early-exercise premium).
    european_twin: bool = True
    tie_rel_tol: float = 64 * EPS
    #: Relative bump for vega (sigma * bump) and absolute bump for rho (in rate units).
    vega_bump_rel: float = 1e-4
    rho_bump_abs: float = 1e-5

    def __post_init__(self) -> None:
        if not isinstance(self.steps, int) or isinstance(self.steps, bool) or self.steps < 1:
            raise ValueError("steps must be an int >= 1")
        if not (self.tie_rel_tol >= 0 and self.vega_bump_rel > 0 and self.rho_bump_abs > 0):
            raise ValueError("tolerances and bumps must be positive")
        object.__setattr__(self, "probability", Probability(self.probability))


@dataclass(frozen=True, slots=True)
class LatticeParams:
    dt: float
    a: float  # sigma sqrt(dt) = ln u
    u: float
    d: float
    growth: float  # e^{(r-q) dt}
    disc: float  # e^{-r dt}
    p_up: float
    p_down: float
    admissible: bool


@dataclass(frozen=True, slots=True)
class ExerciseBoundary:
    """Per lattice date t_i = i dt (i = 0..n-1).

    ``critical_spot`` is the boundary spot (the highest exercised node for a put, the lowest
    for a call), or NaN when no node is strictly exercised at that date.
    """

    times: FloatArray
    critical_spot: FloatArray
    exercised_nodes: NDArray[np.int64]
    tie_nodes: NDArray[np.int64]
    #: Dates where the exercised set is not one connected tail of nodes (a diagnostic; the
    #: continuous-time theory says it should be connected).
    disconnected_dates: int


def lattice_params(
    T: float,
    r: float,
    q: float,
    sigma: float,
    n: int,
    probability: Probability = Probability.EXACT,
) -> LatticeParams:
    dt = T / n
    a = sigma * math.sqrt(dt)
    g = (r - q) * dt
    if probability is Probability.EXACT:
        den = math.expm1(a) - math.expm1(-a)  # u - d = 2 sinh(a)
        up = math.expm1(g) - math.expm1(-a)  # growth - d
        dn = math.expm1(a) - math.expm1(g)  # u - growth
        admissible = den > 0.0 and up > 0.0 and dn > 0.0
        p_up = up / den if den > 0 else math.nan
        p_dn = dn / den if den > 0 else math.nan
    else:
        z = (r - q - 0.5 * sigma * sigma) * math.sqrt(dt) / sigma if sigma > 0 else math.nan
        p_up, p_dn = 0.5 + 0.5 * z, 0.5 - 0.5 * z
        admissible = 0.0 < p_up < 1.0 and 0.0 < p_dn < 1.0
    return LatticeParams(
        dt, a, math.exp(a), math.exp(-a), math.exp(g), math.exp(-r * dt), p_up, p_dn, admissible
    )


def min_admissible_steps(
    T: float, r: float, q: float, sigma: float, probability: Probability = Probability.EXACT
) -> int | None:
    """Smallest admissible n. None if sigma = 0 or T = 0.

    EXACT needs d < e^{(r-q)dt} < u, i.e. n > (r-q)^2 T / sigma^2. LOG_DRIFT needs
    |r - q - sigma^2/2| sqrt(dt) < sigma, i.e. n > (r-q-sigma^2/2)^2 T / sigma^4. The closed
    form is a starting point; the floating-point probabilities decide, and the search moves
    until they are strictly inside (0, 1). Admissibility is monotone in n for both modes.
    """
    if sigma <= 0.0 or T <= 0.0:
        return None
    if probability is Probability.EXACT:
        c = (r - q) ** 2 * T / sigma**2
    else:
        c = (r - q - 0.5 * sigma**2) ** 2 * T / sigma**4
    n = max(1, math.floor(min(c, 1e15)) + 1)
    while not lattice_params(T, r, q, sigma, n, probability).admissible:
        n += 1
    while n > 1 and lattice_params(T, r, q, sigma, n - 1, probability).admissible:
        n -= 1
    return n


@dataclass(slots=True)
class _Induction:
    value: float
    v1: FloatArray | None
    v2: FloatArray | None
    boundary: ExerciseBoundary | None


def _payoff(spot: FloatArray, K: float, is_call: bool) -> FloatArray:
    return np.maximum(spot - K, 0.0) if is_call else np.maximum(K - spot, 0.0)


def _induct(
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    sigma: float,
    n: int,
    is_call: bool,
    american: bool,
    want_boundary: bool,
    tie_rel_tol: float,
    probability: Probability = Probability.EXACT,
) -> _Induction:
    lp = lattice_params(T, r, q, sigma, n, probability)
    log_s, a = math.log(S), lp.a
    with np.errstate(under="ignore"):
        V = _payoff(np.exp(log_s + a * (2.0 * np.arange(n + 1) - n)), K, is_call)
    v1 = v2 = None
    crit = np.full(n, np.nan)
    n_ex = np.zeros(n, dtype=np.int64)
    n_tie = np.zeros(n, dtype=np.int64)
    disconnected = 0
    pu, pd, disc = lp.p_up, lp.p_down, lp.disc
    for i in range(n - 1, -1, -1):
        cont = disc * (pu * V[1 : i + 2] + pd * V[0 : i + 1])
        if american:
            with np.errstate(under="ignore"):
                Si = np.exp(log_s + a * (2.0 * np.arange(i + 1) - i))
            g = _payoff(Si, K, is_call)
            V = np.maximum(g, cont)
            if want_boundary:
                tol = tie_rel_tol * np.maximum(np.abs(cont), g)
                ex = g > cont + tol
                tie = (g > 0.0) & ~ex & (np.abs(g - cont) <= tol)
                n_ex[i], n_tie[i] = int(ex.sum()), int(tie.sum())
                if n_ex[i]:
                    idx = np.flatnonzero(ex)
                    if is_call:  # exercise region S >= S*: nodes j >= j_min
                        jb = int(idx[0])
                        crit[i] = Si[jb]
                        connected = bool(ex[jb:].all())
                    else:  # put: S <= S*: nodes j <= j_max
                        jb = int(idx[-1])
                        crit[i] = Si[jb]
                        connected = bool(ex[: jb + 1].all())
                    disconnected += not connected
        else:
            V = cont
        if i == 2:
            v2 = V.copy()
        elif i == 1:
            v1 = V.copy()
    boundary = (
        ExerciseBoundary(np.arange(n, dtype=np.float64) * lp.dt, crit, n_ex, n_tie, disconnected)
        if (american and want_boundary)
        else None
    )
    return _Induction(float(V[0]), v1, v2, boundary)


def _tree_greeks(
    S: float, value: float, ind: _Induction, lp: LatticeParams
) -> tuple[float, float, float]:
    """Delta, gamma, theta from the first two lattice levels (standard CRR estimators)."""
    if ind.v1 is None or ind.v2 is None:
        return math.nan, math.nan, math.nan
    s1 = S * np.exp(lp.a * np.array([-1.0, 1.0]))
    s2 = S * np.exp(lp.a * np.array([-2.0, 0.0, 2.0]))
    v1, v2 = ind.v1, ind.v2
    delta = float((v1[1] - v1[0]) / (s1[1] - s1[0]))
    d_up = (v2[2] - v2[1]) / (s2[2] - s2[1])
    d_dn = (v2[1] - v2[0]) / (s2[1] - s2[0])
    gamma = float((d_up - d_dn) / (0.5 * (s2[2] - s2[0])))
    theta = float((v2[1] - value) / (2.0 * lp.dt))  # dV/dt at fixed S (centre node = S)
    return delta, gamma, theta


class CRREngine:
    """Cox-Ross-Rubinstein lattice implementing :class:`amopt.pricing.contracts.Pricer`."""

    name = "crr"

    def __init__(self, config: CRRConfig | None = None) -> None:
        self.config = config or CRRConfig()

    # -- public ----------------------------------------------------------------------------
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

        ref = bsm_price(S, K, T, r, q, v, is_call=call)
        regime = int(ref.regime)
        if regime == Regime.OUT_OF_DOMAIN:
            return result(math.nan, PricingStatus.OUT_OF_DOMAIN, input_issues=int(ref.input_issues))

        # ---- degenerate regimes: no lattice needed -----------------------------------------
        if regime == Regime.EXPIRY:
            return result(contract.payoff(S), PricingStatus.OK, regime="expiry")
        if regime in (Regime.ZERO_VOL, Regime.ZERO_SPOT):
            label = "zero_vol" if regime == Regime.ZERO_VOL else "zero_spot"
            cont = continuous_american(S, K, T, r, q, is_call=call)
            if not american:
                return result(float(ref.price), PricingStatus.OK, regime=label)
            disc = discrete_american(S, K, T, r, q, cfg.steps, is_call=call)
            return result(
                disc.value,
                PricingStatus.OK,
                regime=label,
                exercise_dates=cfg.steps + 1,
                continuous_time_value=cont.value,
                continuous_time_tau=cont.tau,
                discrete_tau=disc.tau,
                note="sigma = 0: exercise restricted to the lattice dates i T / n",
            )

        # ---- lattice ---------------------------------------------------------------------
        n = cfg.steps
        pm = cfg.probability
        lp = lattice_params(T, r, q, v, n, pm)
        n_min = min_admissible_steps(T, r, q, v, pm)
        lattice_diag: dict[str, object] = {
            "steps": n,
            "probability": pm.value,
            "u": lp.u,
            "d": lp.d,
            "p_up": lp.p_up,
            "p_down": lp.p_down,
            "dt": lp.dt,
            "min_admissible_steps": n_min,
        }
        if not lp.admissible:
            return result(
                math.nan,
                PricingStatus.INVALID_LATTICE,
                reason="risk-neutral probability outside (0, 1): need sigma sqrt(dt) > |r - q| dt",
                **lattice_diag,
            )
        if math.log(S) + v * math.sqrt(T * n) > MAX_NODE_EXPONENT:
            return result(
                math.nan,
                PricingStatus.OUT_OF_DOMAIN,
                reason="lattice node prices exceed float64 range (ln S + sigma sqrt(T n) > 700)",
                **lattice_diag,
            )

        ind = _induct(S, K, T, r, q, v, n, call, american, cfg.boundary, cfg.tie_rel_tol, pm)
        value = ind.value
        diag: dict[str, object] = dict(lattice_diag)
        diag["bsm_european"] = float(ref.price)
        if american and cfg.european_twin:
            euro = _induct(S, K, T, r, q, v, n, call, False, False, cfg.tie_rel_tol, pm).value
            diag["lattice_european"] = euro
            diag["early_exercise_premium"] = value - euro
            diag["early_exercise_premium_vs_bsm"] = value - float(ref.price)
        if ind.boundary is not None:
            diag["boundary"] = ind.boundary
        if cfg.richardson:
            ind2 = _induct(S, K, T, r, q, v, 2 * n, call, american, False, cfg.tie_rel_tol, pm)
            diag["value_2n"] = ind2.value
            diag["richardson"] = 2.0 * ind2.value - value
        if cfg.greeks:
            diag["_greeks"] = self._greeks(contract, state, value, ind, lp)

        if not math.isfinite(value):
            return result(math.nan, PricingStatus.NUMERICAL_FAILURE, **diag)
        # A lattice value of exactly 0 is a property of the finite lattice (no terminal node
        # pays), not an underflow; only a positive value below the normal range is flagged.
        tiny = float(np.finfo(np.float64).tiny)
        status = PricingStatus.UNDERFLOW if 0.0 < value < tiny else PricingStatus.OK
        return result(value, status, regime="lattice", **diag)

    # -- internals ---------------------------------------------------------------------------
    def _greeks(
        self,
        contract: VanillaContract,
        state: MarketState,
        value: float,
        ind: _Induction,
        lp: LatticeParams,
    ) -> GreekSet:
        cfg = self.config
        delta, gamma, theta = _tree_greeks(state.spot, value, ind, lp)
        bare = CRREngine(
            CRRConfig(
                steps=cfg.steps,
                probability=cfg.probability,
                european_twin=False,
                tie_rel_tol=cfg.tie_rel_tol,
            )
        )

        def reprice(**kw: float) -> float:
            s = MarketState(
                spot=state.spot,
                rate=kw.get("rate", state.rate),
                dividend_yield=state.dividend_yield,
                volatility=kw.get("volatility", state.volatility),
            )
            res = bare.price(contract, s)
            return res.value if res.status is PricingStatus.OK else math.nan

        hv = cfg.vega_bump_rel * state.volatility
        vega = (
            reprice(volatility=state.volatility + hv) - reprice(volatility=state.volatility - hv)
        ) / (2.0 * hv)
        hr = cfg.rho_bump_abs
        rho = (reprice(rate=state.rate + hr) - reprice(rate=state.rate - hr)) / (2.0 * hr)
        return GreekSet(
            delta=delta,
            gamma=gamma,
            vega=vega,
            theta=theta,
            rho=rho,
            method="crr: delta/gamma/theta from lattice levels 1-2; vega/rho central bump-reprice",
        )


def crr_price(
    contract: VanillaContract, state: MarketState, config: CRRConfig | None = None
) -> ContractPrice:
    """Functional form of :class:`CRREngine`."""
    return CRREngine(config).price(contract, state)
