"""A SYNTHETIC research panel in the exact format of ``real_data.prepare_panel``'s output
(``PANEL_SCHEMA``, one row group per session, dates ascending), for memory and runtime
benchmarks and tests. Nothing here is market data.

The default size matches the owner's real panel: 2,264 sessions (2015-01-02 to
2023-12-29) and about 3,000 rows a session, giving about 6.8 million rows. SPX (European) and
SPY (American) each have the 6 nearest weekly expiries within 70 days, and a strike window
around the spot that moves with it. So contracts appear, persist and leave as on a real
chain. Origin eligibility follows the protocol (3 nearest expiries, 9 out-of-the-money
strikes nearest the money). Prices are Black-Scholes values at a smooth volatility smile
(16%-32%), so implied
volatilities are identifiable and observation costs what it costs on real quotes. The
writer works one session at a time, so generating the panel needs little memory.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from scipy.special import ndtr

from amopt.data.calendar import TradingCalendar

__all__ = ["SyntheticPanel", "write_synthetic_panel"]

#: underlying -> (start spot, strike step, American)
_SPEC = {"SPX": (2058.2, 5.0, False), "SPY": (205.4, 1.0, True)}


@dataclass(frozen=True)
class SyntheticPanel:
    path: Path
    rows: int
    sessions: list[date]
    spots: dict[str, dict[date, float]]
    dividends: dict[str, list[tuple[date, float, date]]]
    curves: dict[date, list[tuple[int, float]]]


def _bs(S: float, K: np.ndarray, T: np.ndarray, r: float, q: float, sig: np.ndarray,
        call: np.ndarray) -> np.ndarray:  # fmt: skip
    sq = sig * np.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * sig * sig) * T) / sq
    d2 = d1 - sq
    c = S * np.exp(-q * T) * ndtr(d1) - K * np.exp(-r * T) * ndtr(d2)
    return np.asarray(np.where(call, c, c - S * np.exp(-q * T) + K * np.exp(-r * T)), float)


def write_synthetic_panel(
    path: Path,
    *,
    start: date = date(2015, 1, 2),
    end: date = date(2023, 12, 29),
    rows_per_session: Mapping[str, int] | None = None,
    expiries: int = 6,
    seed: int = 0,
    schema: pa.Schema | None = None,
) -> SyntheticPanel:
    """Write the panel to ``path`` and return the supporting inputs (spots, dividends,
    curves) in the form ``RealMarket.from_panel`` takes. ``rows_per_session``: underlying ->
    rows a session (default SPX 1,800, SPY 1,200), split evenly over ``expiries`` expiries,
    calls and puts."""
    from amopt.forecasting.real_data import PANEL_SCHEMA

    schema = schema or PANEL_SCHEMA
    rows_per_session = dict(rows_per_session or {"SPX": 1800, "SPY": 1200})
    cal = TradingCalendar()
    sessions = cal.sessions(start, end)
    rng = np.random.default_rng(seed)
    spot = {u: _SPEC[u][0] for u in rows_per_session}
    spots: dict[str, dict[date, float]] = {u: {} for u in rows_per_session}
    curves: dict[date, list[tuple[int, float]]] = {}
    divs: dict[str, list[tuple[date, float, date]]] = {u: [] for u in rows_per_session}
    total = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with pq.ParquetWriter(path, schema, compression="zstd") as w:
        for n, d in enumerate(sessions):
            z = rng.normal()
            for u in spot:  # one common shock: SPY tracks SPX
                spot[u] *= math.exp(0.0002 - 0.5 * 0.17**2 / 252 + 0.17 / math.sqrt(252) * z)
                spots[u][d] = round(spot[u], 2)
            r = 0.005 + 0.02 * (n / len(sessions))
            curves[d] = [(30, r), (365, r + 0.002)]
            if (
                "SPY" in divs
                and d.month in (3, 6, 9, 12)
                and 15 <= d.day <= 21
                and d.weekday() == 4
            ):
                divs["SPY"].append((d, round(0.0045 * spot["SPY"], 4), cal.offset(d, -20)))
            cols: dict[str, list[np.ndarray]] = {k: [] for k in schema.names}
            # the next Fridays at least 5 calendar days away: weekly expiries
            fri = d + timedelta(days=(4 - d.weekday()) % 7)
            while (fri - d).days < 5:
                fri += timedelta(days=7)
            exps = []
            for k in range(expiries):  # a Friday holiday expires on the session before it
                e = fri + timedelta(days=7 * k)
                while not cal.is_session(e):
                    e -= timedelta(days=1)
                exps.append(e)
            for u, n_rows in rows_per_session.items():
                S, step, american = spot[u], _SPEC[u][1], _SPEC[u][2]
                per = max(2, n_rows // (2 * expiries))
                atm = round(S / step) * step
                for j, e in enumerate(exps):
                    K = atm + step * (np.arange(per) - per // 2)
                    # origin-eligible as in the protocol: the 3 nearest expiries, the 9
                    # out-of-the-money strikes nearest the money (calls K >= S, puts K < S)
                    near = np.zeros(per, bool)
                    if j < 3:
                        near[np.argsort(np.abs(K - S), kind="stable")[:9]] = True
                    T = np.full(per, (e - d).days / 365.0)
                    for call in (True, False):
                        m = np.log(K / S) / np.sqrt(T)
                        sig = 0.16 + 0.04 * m * m - 0.03 * m
                        sig = np.clip(sig, 0.08, 0.32)
                        c = np.full(per, call)
                        px = np.maximum(_bs(S, K, T, r, 0.015, sig, c), 0.05)
                        k = len(K)
                        cols["date"].append(np.full(k, d))
                        cols["contract_id"].append(
                            np.array(
                                [f"{u}|{e.isoformat()}|{'C' if call else 'P'}|{x:.1f}" for x in K]
                            )
                        )
                        cols["underlying"].append(np.full(k, u))
                        cols["root"].append(np.full(k, u))
                        cols["settlement"].append(np.full(k, "PM"))
                        cols["american"].append(np.full(k, american))
                        cols["call"].append(c)
                        cols["strike"].append(K)
                        cols["expiry"].append(np.full(k, e))
                        cols["multiplier"].append(np.full(k, 100.0))
                        cols["bid"].append(np.round(px * 0.98, 2))
                        cols["ask"].append(np.round(px * 1.02 + 0.01, 2))
                        cols["volume"].append(np.full(k, 10, np.int64))
                        cols["open_interest"].append(np.full(k, 100, np.int64))
                        cols["oi_date"].append(np.full(k, d))
                        ts = datetime(d.year, d.month, d.day, 21, 15, tzinfo=UTC)
                        cols["published_ts"].append(
                            np.full(k, np.datetime64(ts.replace(tzinfo=None), "us"))
                        )
                        cols["spot"].append(np.full(k, S))
                        cols["origin_ok"].append(near & ((K >= S) == call))
                        cols["calib_ok"].append(np.abs(m) <= 3.0)
            arrays = [pa.array(np.concatenate(cols[f.name]), type=f.type) for f in schema]
            w.write_table(pa.Table.from_arrays(arrays, schema=schema))
            total += len(arrays[0])
    return SyntheticPanel(path, total, sessions, spots, divs, curves)


def panel_inputs(p: SyntheticPanel) -> dict[str, object]:
    """Keyword arguments for ``RealMarket.from_panel``."""
    return {"spots": p.spots, "dividends": p.dividends, "curves": p.curves}
