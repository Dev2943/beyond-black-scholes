"""Arbitrage-bound screening of quotes (Phase 4; the model-dependent half of the screen).

:func:`bound_check` returns an extra check for :func:`amopt.data.quality.screen`. A quote is
rejected (``arbitrage_bound``) when its bid exceeds the model-free upper bound or its ask is
below the model-free lower bound (:func:`amopt.validation.bounds.screening_bounds`: valid for
every volatility, given the carry and the capped dividend rule). The underlying's own spread
is respected: bounds are taken at both underlying bid and ask, and the wider pair is used, so a
quote is never rejected because of the underlying's spread. Without carry inputs the check
flags ``carry_missing`` instead of guessing.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from amopt.data.calendar import TradingCalendar
from amopt.data.dividends import YEAR_SECONDS
from amopt.data.quality import Check, Reason
from amopt.data.schema import OptionQuote, UnderlyingQuote
from amopt.validation.bounds import screening_bounds

__all__ = ["CarryInputs", "bound_check"]


@dataclass(frozen=True)
class CarryInputs:
    rate: float  # continuously compounded, to the option's expiry
    dividend_yield: float
    dividends: Sequence[tuple[float, float]] = ()  # (t_years from quote time, cash amount)


def bound_check(
    carry: Callable[[OptionQuote, UnderlyingQuote], CarryInputs | None],
    calendar: TradingCalendar,
    tolerance: float = 0.005,
) -> Check:
    def check(q: OptionQuote, u: UnderlyingQuote | None) -> list[tuple[Reason, str]]:
        if u is None or q.bid is None or q.ask is None:
            return []  # already rejected structurally
        spots = [x for x in (u.bid, u.ask) if x is not None and x > 0] or (
            [u.last] if u.last is not None and u.last > 0 else []
        )
        if not spots:
            return []
        c = carry(q, u)
        if c is None:
            return [(Reason.CARRY_MISSING, "no carry inputs for the bound check")]
        root_close = (
            calendar.option_close_utc(q.expiry, q.root, expiring=True)
            if calendar.is_session(q.expiry)
            else calendar.close_utc(calendar.previous_session(q.expiry))
        )
        T = (root_close - q.quote_ts).total_seconds() / YEAR_SECONDS
        if T <= 0:
            return []
        right = "call" if q.right.value == "C" else "put"
        lo = min(
            screening_bounds(
                right, q.exercise.value, S, q.strike, T, c.rate, c.dividend_yield, c.dividends
            ).lower
            for S in spots
        )
        up = max(
            screening_bounds(
                right, q.exercise.value, S, q.strike, T, c.rate, c.dividend_yield, c.dividends
            ).upper
            for S in spots
        )
        out: list[tuple[Reason, str]] = []
        if q.bid > up + tolerance:
            out.append((Reason.ARBITRAGE_BOUND, f"bid {q.bid} > upper bound {up:.4f}"))
        if q.ask < lo - tolerance:
            out.append((Reason.ARBITRAGE_BOUND, f"ask {q.ask} < lower bound {lo:.4f}"))
        return out

    return check
