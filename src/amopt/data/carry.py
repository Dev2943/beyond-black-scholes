"""Rate and carry inputs (Phase 4).

Rates. The default source is the US Treasury's Daily Par Yield Curve (public US-government
data; tenors 1 month to 30 years, in percent, bond-equivalent basis; Treasury states the inputs
are indicative quotations obtained at about 3:30 p.m. each business day). Conversion used:

    r_cc = 2 ln(1 + y / 2)      (semiannual bond-equivalent -> continuous)

treating each par yield as the zero yield of its tenor. That is an approximation: par and zero
yields differ when the curve slopes, by little below one year and more at long tenors. The
pricing horizons here are mostly under one year; the error has not been quantified (R-4-05).
Interpolation is linear in the continuously compounded rate over tenor, flat outside the
quoted range.

Publication time. Treasury does not publish a release timestamp in the data. The default
availability rule is conservative: a curve dated d is available from the next session's open.

Carry from option prices. For European options put-call parity is an identity,

    C - P = D (F - K),   D = e^{-rT},  F = S e^{(r - q) T}  (or S minus PV(dividends), grown),

so a weighted regression of (C - P) on K across strikes gives the discount factor D and the
forward F without an index level. :func:`parity_forward` does this for SPX/XSP. It refuses
American contracts: for SPY parity is only a pair of inequalities, so nothing is inverted.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime

import numpy as np
from numpy.typing import ArrayLike

from amopt.data.calendar import TradingCalendar
from amopt.data.schema import Exercise, Provenance, RateRow, SchemaError

__all__ = [
    "TREASURY_TENORS",
    "ParityFit",
    "RateCurve",
    "bey_to_cc",
    "dividend_yield_equivalent",
    "parity_forward",
    "treasury_published_ts",
    "treasury_rows",
]

#: Treasury par-curve column labels -> tenor in years
TREASURY_TENORS: dict[str, float] = {
    "1 Mo": 1 / 12,
    "1.5 Mo": 1.5 / 12,
    "2 Mo": 2 / 12,
    "3 Mo": 3 / 12,
    "4 Mo": 4 / 12,
    "6 Mo": 6 / 12,
    "1 Yr": 1.0,
    "2 Yr": 2.0,
    "3 Yr": 3.0,
    "5 Yr": 5.0,
    "7 Yr": 7.0,
    "10 Yr": 10.0,
    "20 Yr": 20.0,
    "30 Yr": 30.0,
}


def bey_to_cc(y_percent: float) -> float:
    """Bond-equivalent (semiannual) yield in percent -> continuously compounded decimal."""
    y = y_percent / 100.0
    if y <= -2.0:
        raise SchemaError("yield below -200% cannot be converted")
    return 2.0 * math.log1p(y / 2.0)


def treasury_published_ts(calendar: TradingCalendar, curve_date: date) -> datetime:
    """Conservative availability of the par curve dated ``curve_date``: the next session's
    open (Treasury publishes no release time in the data; R-4-05)."""
    return calendar.open_utc(calendar.next_session(curve_date))


def treasury_rows(
    curve_date: date,
    quoted: Mapping[str, float | None],
    published_ts: datetime,
    *,
    dataset_id: str,
    provenance: Provenance,
    source: str = "US Treasury Daily Par Yield Curve",
) -> list[RateRow]:
    """Rate rows from one day of the par curve (missing tenors are skipped, not filled)."""
    out = []
    for label, y in quoted.items():
        if label not in TREASURY_TENORS:
            raise SchemaError(f"unknown Treasury tenor label {label!r}")
        if y is None:
            continue
        out.append(
            RateRow(
                dataset_id,
                provenance,
                f"ust_par:{curve_date.isoformat()}",
                curve_date,
                TREASURY_TENORS[label],
                float(y),
                "treasury_par_bey_pct",
                bey_to_cc(float(y)),
                published_ts,
                source,
            )
        )
    return sorted(out, key=lambda r: r.tenor_years)


@dataclass(frozen=True)
class RateCurve:
    curve_id: str
    curve_date: date
    tenors: tuple[float, ...]
    rates_cc: tuple[float, ...]
    published_ts: datetime

    @classmethod
    def from_rows(cls, rows: Sequence[RateRow]) -> RateCurve:
        if not rows:
            raise SchemaError("an empty curve")
        ids = {r.curve_id for r in rows}
        if len(ids) != 1:
            raise SchemaError(f"rows from several curves: {sorted(ids)}")
        rs = sorted(rows, key=lambda r: r.tenor_years)
        ten = [r.tenor_years for r in rs]
        if len(set(ten)) != len(ten):
            raise SchemaError("duplicate tenors in a curve")
        return cls(
            rs[0].curve_id,
            rs[0].curve_date,
            tuple(ten),
            tuple(r.rate_cc for r in rs),
            max(r.published_ts for r in rs),
        )

    def rate(self, T: float) -> float:
        """Continuously compounded zero rate for maturity T (years)."""
        if not (math.isfinite(T) and T >= 0):
            raise ValueError("T must be finite and >= 0")
        return float(np.interp(T, self.tenors, self.rates_cc))

    def discount(self, T: float) -> float:
        return math.exp(-self.rate(T) * T)


@dataclass(frozen=True)
class ParityFit:
    ok: bool
    reason: str
    discount: float  # D = e^{-rT}
    forward: float  # F
    rate: float  # -ln(D)/T
    n: int
    residual_rms: float
    implied_yield: float | None = None  # q from F = S e^{(r - q)T}, when a spot is supplied


def parity_forward(
    exercise: Exercise | str,
    T: float,
    strikes: ArrayLike,
    call_mid: ArrayLike,
    put_mid: ArrayLike,
    weights: ArrayLike | None = None,
    spot: float | None = None,
    min_strikes: int = 3,
) -> ParityFit:
    """Weighted least squares of (C - P) = a - b K; D = b, F = a / b.

    Weights default to 1; pass inverse squared spreads to downweight wide quotes. A fit with a
    discount factor outside (0, 1.5] or fewer than ``min_strikes`` strikes is returned with
    ``ok=False`` and the reason, never silently."""
    if Exercise(exercise) is not Exercise.EUROPEAN:
        raise SchemaError(
            "put-call parity is an identity only for European options; "
            "American (e.g. SPY) parity is a pair of inequalities"
        )
    if not (math.isfinite(T) and T > 0):
        raise ValueError("T must be > 0")
    K = np.asarray(strikes, dtype=np.float64)
    y = np.asarray(call_mid, dtype=np.float64) - np.asarray(put_mid, dtype=np.float64)
    w = np.ones_like(K) if weights is None else np.asarray(weights, dtype=np.float64)
    if not (K.shape == y.shape == w.shape):
        raise ValueError("strikes, mids and weights must have equal length")
    good = np.isfinite(K) & np.isfinite(y) & np.isfinite(w) & (w > 0)
    K, y, w = K[good], y[good], w[good]
    nan = math.nan
    if K.size < min_strikes or np.unique(K).size < 2:
        return ParityFit(
            False, f"{K.size} usable strikes (< {min_strikes})", nan, nan, nan, int(K.size), nan
        )
    X = np.column_stack([np.ones_like(K), -K])
    sw = np.sqrt(w)
    coef, *_ = np.linalg.lstsq(X * sw[:, None], y * sw, rcond=None)
    a, b = float(coef[0]), float(coef[1])
    resid = y - X @ coef
    rms = float(np.sqrt(np.average(resid**2, weights=w)))
    if not (0.0 < b <= 1.5):
        return ParityFit(
            False, f"discount factor {b:.6f} outside (0, 1.5]", b, nan, nan, int(K.size), rms
        )
    F = a / b
    r = -math.log(b) / T
    q = None
    if spot is not None and spot > 0 and F > 0:
        q = r - math.log(F / spot) / T
    return ParityFit(True, "ok", b, F, r, int(K.size), rms, q)


def dividend_yield_equivalent(
    spot: float, T: float, r: float, dividends: Sequence[tuple[float, float]]
) -> float:
    """Continuous yield q with S e^{-qT} = S - PV(discrete dividends before T).

    Puts SPY's discrete dividends on the same footing as SPX's parity-implied yield, so the
    carry difference between the two underlyings can be reported."""
    pv = sum(d * math.exp(-r * t) for t, d in dividends if 0.0 < t < T and d > 0)
    if not (spot > pv >= 0 and T > 0):
        raise ValueError("need spot > PV(dividends) >= 0 and T > 0")
    return -math.log1p(-pv / spot) / T
