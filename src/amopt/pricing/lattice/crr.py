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
from enum import IntEnum, StrEnum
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
from amopt.pricing.lattice._tree import Induction, TreeSpec, induct, tree_greeks

FloatArray = NDArray[np.float64]
EPS: Final = float(np.finfo(np.float64).eps)
#: Largest exponent of a lattice node, ln S + sigma sqrt(T n); keeps every node price finite.
MAX_NODE_EXPONENT: Final = 700.0
#: Largest step count the engine will build (one float64 vector of n + 1 values; O(n^2) time).
#: A minimum admissible step count above this is reported as INFEASIBLE_STEPS.
MAX_LATTICE_STEPS: Final = 10_000_000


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


class RegionKind(IntEnum):
    """Shape of the strictly-exercised node set at one lattice date."""

    NONE = 0
    LOWER_TAIL = 1  # nodes 0..j: the standard put region S <= S*
    UPPER_TAIL = 2  # nodes j..i: the standard call region S >= S*
    #: One run touching neither end: exercise between a lower and an upper boundary, with
    #: continuation on both sides (a double continuation region). Legitimate for a call when
    #: r < q < 0 and for a put when q < r < 0 (Battauz, De Donno & Sbuelz 2015; crr-math.md 3.6).
    BOUNDED_INTERVAL = 3
    ALL_NODES = 4  # the run covers every node of the date
    MULTIPLE_SEGMENTS = 5  # two or more separate runs (not expected by the theory cited)


@dataclass(frozen=True, slots=True)
class ExerciseBoundary:
    """Per lattice date t_i = i dt (i = 0..n-1).

    ``critical_spot`` is kept for compatibility: the highest exercised node for a put, the lowest
    for a call, NaN if none. ``exercise_lower`` and ``exercise_upper`` are the lowest and highest
    exercised node spots. ``region_kind`` says whether they bound a tail or an interval.
    """

    times: FloatArray
    critical_spot: FloatArray
    exercised_nodes: NDArray[np.int64]
    tie_nodes: NDArray[np.int64]
    #: Dates whose exercised set has two or more separate runs (MULTIPLE_SEGMENTS). A bounded
    #: single interval is *not* counted here: it is a legitimate double continuation region.
    disconnected_dates: int
    exercise_lower: FloatArray
    exercise_upper: FloatArray
    segments: NDArray[np.int64]
    region_kind: NDArray[np.int8]
    bounded_interval_dates: int
    #: True when the parameters are in the region where the cited theory predicts a double
    #: continuation region (call: r < q < 0; put: q < r < 0).
    double_continuation_expected: bool
    #: Sub-grid boundary estimates (FD engine only, Phase 2D; None for lattices): the free
    #: boundary between the outermost exercised node and its continuation neighbour, by
    #: extrapolating sqrt(V - g) linearly to zero (smooth pasting: V - g ~ Gamma/2 (S - S*)^2),
    #: kept within two cells of the last exercised node, with a conservative uncertainty
    #: |sqrt estimate - linear-in-(V - g) estimate|. The raw nodal values above are always kept.
    exercise_lower_interp: FloatArray | None = None
    exercise_upper_interp: FloatArray | None = None
    interp_uncertainty_lower: FloatArray | None = None
    interp_uncertainty_upper: FloatArray | None = None


def lattice_domain_issue(S: float, T: float, sigma: float, n: int) -> str | None:
    """Reason the n-step lattice cannot be built in float64, or None. Checked *before* any
    exponential is evaluated (audit finding 2)."""
    if n > MAX_LATTICE_STEPS:
        return f"steps {n} above the supported maximum {MAX_LATTICE_STEPS}"
    a = sigma * math.sqrt(T / n)
    if not a <= MAX_NODE_EXPONENT:
        return "sigma sqrt(dt) above 700: u = e^{sigma sqrt(dt)} overflows"
    if S > 0.0 and not math.log(S) + sigma * math.sqrt(T * n) <= MAX_NODE_EXPONENT:
        return "lattice node prices exceed float64 range (ln S + sigma sqrt(T n) > 700)"
    return None


def lattice_params(
    T: float,
    r: float,
    q: float,
    sigma: float,
    n: int,
    probability: Probability = Probability.EXACT,
) -> LatticeParams:
    """Probabilities and factors. Precondition: lattice_domain_issue(...) is None."""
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


@dataclass(frozen=True, slots=True)
class StepRequirement:
    """Closed-form admissibility threshold n > c and the verified smallest admissible n."""

    threshold: float  # c; inf if not representable
    min_steps: int | None  # None when infeasible or undefined
    feasible: bool
    verified: bool  # the float64 probabilities agree with the closed form at min_steps
    reason: str


def step_requirement(
    T: float, r: float, q: float, sigma: float, probability: Probability = Probability.EXACT
) -> StepRequirement:
    """Admissibility in closed form (crr-math.md section 2; audit finding 1):

    - EXACT: d < e^{(r-q)dt} < u  <=>  |r - q| dt < sigma sqrt(dt)
      <=>  n > c = (r - q)^2 T / sigma^2.
    - LOG_DRIFT: |r - q - sigma^2/2| sqrt(dt) < sigma
      <=>  n > c = (r - q - sigma^2/2)^2 T / sigma^2.
      (The Phase 1C code wrongly divided by sigma^4; its unbounded search hid the error.)

    The ratio (r - q)/sigma is formed first, so sigma ~ 1e-200 gives c = inf rather than a
    division by an underflowed sigma^2. The float64 probabilities are checked at most at
    n0 - 3 .. n0 + 3, a bounded verification with no open-ended search.
    """
    if not (sigma > 0.0 and T > 0.0):
        return StepRequirement(math.nan, None, False, False, "sigma = 0 or T = 0: no lattice")
    drift = (r - q) if probability is Probability.EXACT else (r - q - 0.5 * sigma * sigma)
    with np.errstate(over="ignore"):
        ratio = abs(drift) / sigma
        c = T * ratio * ratio if math.isfinite(ratio) else math.inf
    if not math.isfinite(c) or c >= MAX_LATTICE_STEPS:
        return StepRequirement(
            c, None, False, False, f"needs n > {c:.3g}, above the supported {MAX_LATTICE_STEPS}"
        )
    n0 = max(1, math.floor(c) + 1)

    def ok(n: int) -> bool:
        if n < 1:
            return False
        if lattice_domain_issue(0.0, T, sigma, n) is not None:
            # not buildable in float64: use the exponential-free form |drift| dt < sigma sqrt(dt)
            dt = T / n
            return abs(drift) * math.sqrt(dt) < sigma
        return lattice_params(T, r, q, sigma, n, probability).admissible

    if ok(n0) and not ok(n0 - 1):
        return StepRequirement(c, n0, True, True, "closed form verified")
    for n in range(max(1, n0 - 3), n0 + 4):  # rounding at the threshold: bounded scan
        if ok(n) and not ok(n - 1):
            return StepRequirement(c, n, True, True, f"float64 threshold at {n} (closed form {n0})")
    return StepRequirement(c, n0, True, False, "float64 probabilities disagree near threshold")


def min_admissible_steps(
    T: float, r: float, q: float, sigma: float, probability: Probability = Probability.EXACT
) -> int | None:
    """Smallest admissible n (see :func:`step_requirement`); None if undefined or infeasible."""
    return step_requirement(T, r, q, sigma, probability).min_steps


def tree_spec(
    T: float, r: float, q: float, sigma: float, n: int, probability: Probability = Probability.EXACT
) -> TreeSpec:
    lp = lattice_params(T, r, q, sigma, n, probability)
    return TreeSpec(n, lp.dt, lp.a, -lp.a, lp.p_up, lp.p_down, lp.disc)


def double_continuation_expected(is_call: bool, r: float, q: float) -> bool:
    """Parameters where a bounded exercise interval is expected (crr-math.md section 3.6):
    near expiry a call is exercised iff qS > rK, so on S > K the region is [K, K r/q], non-empty
    iff r < q < 0; for a put, rK > qS on S < K gives [K r/q, K], non-empty iff q < r < 0."""
    return (r < q < 0.0) if is_call else (q < r < 0.0)


def _boundary(
    ind: Induction, spec: TreeSpec, is_call: bool, r: float, q: float
) -> ExerciseBoundary:
    raw = ind.raw
    kind = np.asarray(raw["kind"], dtype=np.int8)
    return ExerciseBoundary(
        times=np.arange(spec.n, dtype=np.float64) * spec.dt,
        critical_spot=np.asarray(raw["crit"], dtype=np.float64),
        exercised_nodes=np.asarray(raw["n_ex"], dtype=np.int64),
        tie_nodes=np.asarray(raw["n_tie"], dtype=np.int64),
        disconnected_dates=int((kind == RegionKind.MULTIPLE_SEGMENTS).sum()),
        exercise_lower=np.asarray(raw["lo"], dtype=np.float64),
        exercise_upper=np.asarray(raw["hi"], dtype=np.float64),
        segments=np.asarray(raw["segs"], dtype=np.int64),
        region_kind=kind,
        bounded_interval_dates=int((kind == RegionKind.BOUNDED_INTERVAL).sum()),
        double_continuation_expected=double_continuation_expected(is_call, r, q),
    )


def _lattice_ready(
    S: float, T: float, r: float, q: float, sigma: float, n: int, probability: Probability
) -> tuple[TreeSpec | None, str | None, PricingStatus]:
    """Validate one lattice before building it: domain first (no exponential is evaluated on
    an unsupported input), then admissibility. Used for the base lattice and for every
    auxiliary one (Richardson 2n, Greek bumps, European twin)."""
    issue = lattice_domain_issue(S, T, sigma, n)
    if issue is not None:
        return None, issue, PricingStatus.OUT_OF_DOMAIN
    spec = tree_spec(T, r, q, sigma, n, probability)
    if not (0.0 < spec.p_up < 1.0 and 0.0 < spec.p_down < 1.0):
        return None, "risk-neutral probability outside (0, 1)", PricingStatus.INVALID_LATTICE
    return spec, None, PricingStatus.OK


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
        n, pm = cfg.steps, cfg.probability
        req = step_requirement(T, r, q, v, pm)
        diag: dict[str, object] = {
            "steps": n,
            "probability": pm.value,
            "min_admissible_steps": req.min_steps,
            "admissibility_threshold": req.threshold,
            "admissibility_verified": req.verified,
        }
        spec, why, st = _lattice_ready(S, T, r, q, v, n, pm)
        if spec is None:
            if st is PricingStatus.INVALID_LATTICE and not req.feasible:
                st, why = PricingStatus.INFEASIBLE_STEPS, req.reason
            return result(math.nan, st, reason=why, **diag)
        diag.update(
            {
                "u": math.exp(spec.log_u),
                "d": math.exp(spec.log_d),
                "p_up": spec.p_up,
                "p_down": spec.p_down,
                "dt": spec.dt,
            }
        )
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
        if cfg.richardson:
            diag.update(self._richardson(S, K, T, r, q, v, call, american, value))
        if cfg.greeks:
            greeks, avail = self._greeks(contract, state, ind, spec)
            diag["_greeks"] = greeks
            diag["greek_availability"] = avail

        # A lattice value of exactly 0 is a property of the finite lattice (no terminal node
        # pays), not an underflow; only a positive value below the normal range is flagged.
        tiny = float(np.finfo(np.float64).tiny)
        status = PricingStatus.UNDERFLOW if 0.0 < value < tiny else PricingStatus.OK
        return result(value, status, regime="lattice", **diag)

    # -- internals ---------------------------------------------------------------------------
    def _aux_value(
        self,
        S: float,
        K: float,
        T: float,
        r: float,
        q: float,
        v: float,
        n: int,
        call: bool,
        american: bool,
    ) -> tuple[float, str]:
        """An auxiliary lattice (refinement or bump), validated on its own before it is run.
        Returns (value, "ok") or (nan, reason); never an infinity presented as a value."""
        spec, why, _ = _lattice_ready(S, T, r, q, v, n, self.config.probability)
        if spec is None:
            return math.nan, f"unavailable: {why}"
        val = induct(spec, S, K, call, american, False, self.config.tie_rel_tol).value
        if not math.isfinite(val):
            return math.nan, "unavailable: non-finite auxiliary lattice value"
        return val, "ok"

    def _richardson(
        self,
        S: float,
        K: float,
        T: float,
        r: float,
        q: float,
        v: float,
        call: bool,
        am: bool,
        base: float,
    ) -> dict[str, object]:
        v2n, why = self._aux_value(S, K, T, r, q, v, 2 * self.config.steps, call, am)
        if why != "ok":  # audit finding 3: a failed refinement never invalidates the base price
            return {"value_2n": None, "richardson": None, "richardson_status": why}
        return {"value_2n": v2n, "richardson": 2.0 * v2n - base, "richardson_status": "ok"}

    def _greeks(
        self,
        contract: VanillaContract,
        state: MarketState,
        ind: Induction,
        spec: TreeSpec,
    ) -> tuple[GreekSet, dict[str, str]]:
        cfg = self.config
        tg = tree_greeks(spec, ind)
        avail = dict(tg.availability)
        S, K, T = state.spot, contract.strike, contract.maturity
        r, q, v = state.rate, state.dividend_yield, state.volatility
        call, am = contract.is_call, contract.exercise is ExerciseStyle.AMERICAN
        n = cfg.steps

        def central(lo_kw: dict[str, float], hi_kw: dict[str, float], h: float, name: str) -> float:
            a, wa = self._aux_value(S, K, T, lo_kw.get("r", r), q, lo_kw.get("v", v), n, call, am)
            b, wb = self._aux_value(S, K, T, hi_kw.get("r", r), q, hi_kw.get("v", v), n, call, am)
            if wa != "ok" or wb != "ok":
                avail[name] = wa if wa != "ok" else wb
                return math.nan
            avail[name] = "ok"
            return (b - a) / (2.0 * h)

        hv = cfg.vega_bump_rel * v
        vega = central({"v": v - hv}, {"v": v + hv}, hv, "vega")
        hr = cfg.rho_bump_abs
        rho = central({"r": r - hr}, {"r": r + hr}, hr, "rho")
        greeks = GreekSet(
            delta=tg.delta,
            gamma=tg.gamma,
            vega=vega,
            theta=tg.theta,
            rho=rho,
            method="crr: delta/gamma/theta from lattice dates 1-2; vega/rho central bump-reprice",
        )
        return greeks, avail


def crr_price(
    contract: VanillaContract, state: MarketState, config: CRRConfig | None = None
) -> ContractPrice:
    """Functional form of :class:`CRREngine`."""
    return CRREngine(config).price(contract, state)
