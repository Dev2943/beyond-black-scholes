"""Phase 8 real-data entry point: the processed OptionMetrics download as a ``MarketData``.

LOCAL ONLY. Nothing here contains or downloads licensed data. ``prepare_panel`` reads the
normalized months written by ``optionmetrics_process.process`` (data/wrds/normalized/,
git-ignored), ONE trading day (one row group) at a time, keeps the registered universe and
writes a compact private panel. :class:`RealMarket` serves that panel through the same
interface as the synthetic markets, so every Phase 7/8 method and the protocol-v2 evaluation
run on it unchanged. The one interface addition is ``rate_on(day)`` (the zero curve known
that day).

Protocol (``configs/phase8/REAL-8-protocol.toml``, fixed before any real result is seen):
- **Universe per day and underlying:** the ``expiries_per_underlying`` nearest expiries
  with ``min_days`` to ``max_days`` calendar days left; per expiry, the
  ``strikes_per_expiry`` out-of-the-money strikes nearest the money (calls at or above the
  spot, puts below); two-sided quotes with a relative spread up to ``max_rel_spread``.
- **Point in time:** quotes are the vendor's end-of-day snapshot of that trade date. The
  spot is that day's close. Dividends become known on their declaration date. The rate is
  that day's 30-day zero rate. Nothing from later days enters an observation.
- **Splits:** expanding walk-forward inside [start, validation_end]. The final holdout
  starts on ``holdout_start``, the first day of a month. Months from then on are never
  opened, and the panel cannot contain them.
- **Targets and costs:** the mid of the two-sided quote at t + h; every loss is divided by
  that target's half-spread (the cost of crossing half the quote). The share of point
  forecasts inside [bid, ask] is reported.
- **No realized variance:** there are no intraday observations, so HAR-RV refuses and none
  are fabricated.
"""

from __future__ import annotations

import math
import tomllib
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from numpy.typing import NDArray

from amopt.forecasting.engine import ContractSpec, DividendInfo, QuoteBlock

__all__ = ["PANEL_SCHEMA", "RealMarket", "RealProtocol", "prepare_panel"]

F64 = NDArray[np.float64]
ET = ZoneInfo("America/New_York")
QUOTE_COLUMNS = [
    "contract_id",
    "underlying",
    "root",
    "expiry",
    "right",
    "strike",
    "exercise",
    "bid",
    "ask",
    "quote_ts",
]
PANEL_SCHEMA = pa.schema(
    [
        ("date", pa.date32()),
        ("contract_id", pa.string()),
        ("underlying", pa.string()),
        ("american", pa.bool_()),
        ("call", pa.bool_()),
        ("strike", pa.float64()),
        ("expiry", pa.date32()),
        ("bid", pa.float64()),
        ("ask", pa.float64()),
        ("spot", pa.float64()),
    ]
)


@dataclass(frozen=True)
class RealProtocol:
    underlyings: Mapping[str, tuple[str, ...]]  # label -> roots, e.g. SPX: (SPX, SPXW)
    american: Mapping[str, bool]
    start: date
    validation_end: date
    holdout_start: date
    min_days: int = 5
    max_days: int = 70
    expiries_per_underlying: int = 3
    strikes_per_expiry: int = 9
    max_rel_spread: float = 0.5
    index_yield: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.holdout_start.day != 1:
            raise ValueError("holdout_start must be the first day of a month (months are sealed)")
        if not self.start < self.validation_end < self.holdout_start:
            raise ValueError("need start < validation_end < holdout_start")

    @classmethod
    def from_toml(cls, path: Path) -> RealProtocol:
        d = tomllib.loads(path.read_text())
        u = d["universe"]
        s = d["splits"]
        return cls(
            underlyings={k: tuple(v["roots"]) for k, v in u["underlyings"].items()},
            american={k: bool(v["american"]) for k, v in u["underlyings"].items()},
            start=s["start"],
            validation_end=s["validation_end"],
            holdout_start=s["holdout_start"],
            min_days=u["min_days"],
            max_days=u["max_days"],
            expiries_per_underlying=u["expiries_per_underlying"],
            strikes_per_expiry=u["strikes_per_expiry"],
            max_rel_spread=u["max_rel_spread"],
            index_yield={k: float(v.get("yield", 0.0)) for k, v in u["underlyings"].items()},
        )

    def sealed(self, month_label: str) -> bool:
        """True for a month at or after the holdout start (never opened)."""
        y, m = (int(x) for x in month_label.split("-"))
        return date(y, m, 1) >= self.holdout_start


def _select_day(t: pa.Table, spot: Mapping[str, float], p: RealProtocol, d: date) -> pa.Table:
    """The registered universe of one trade date (see the module notes)."""
    out = []
    for label, roots in p.underlyings.items():
        S = spot.get(label)
        if S is None or not math.isfinite(S):
            continue
        sub = t.filter(pc.is_in(t.column("root"), pa.array(list(roots))))
        if sub.num_rows == 0:
            continue
        rows = sub.to_pylist()
        by_exp: dict[date, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            b, a = r["bid"], r["ask"]
            days = (r["expiry"] - d).days
            if (
                b is None
                or a is None
                or not (b > 0 and a > b)
                or not p.min_days <= days <= p.max_days
            ):
                continue
            if (a - b) / (0.5 * (a + b)) > p.max_rel_spread:
                continue
            call = str(r["right"]).upper().startswith("C")
            if call != (r["strike"] >= S):  # out of the money (or at the money) only
                continue
            by_exp[r["expiry"]].append(r | {"call": call})
        for e in sorted(by_exp)[: p.expiries_per_underlying]:
            near = sorted(by_exp[e], key=lambda r: abs(math.log(r["strike"] / S)))
            for r in near[: p.strikes_per_expiry]:
                out.append(
                    {
                        "date": d,
                        "contract_id": r["contract_id"],
                        "underlying": label,
                        "american": p.american[label],
                        "call": r["call"],
                        "strike": float(r["strike"]),
                        "expiry": r["expiry"],
                        "bid": float(r["bid"]),
                        "ask": float(r["ask"]),
                        "spot": float(S),
                    }
                )
    return pa.Table.from_pylist(out, schema=PANEL_SCHEMA)


def _trade_date(ts: Any) -> date:
    if isinstance(ts, datetime):
        return (ts if ts.tzinfo else ts.replace(tzinfo=ET)).astimezone(ET).date()
    return date.fromisoformat(str(ts)[:10])


def prepare_panel(
    normalized: Path,
    spots: Mapping[str, Mapping[date, float]],
    protocol: RealProtocol,
    out: Path,
) -> Iterator[str]:
    """Stream the normalized option quotes month by month and day by day (one row group at a
    time) into the compact panel ``out``; yields progress lines. Sealed months are skipped
    without being opened."""
    months = sorted((normalized / "option_quotes").glob("*.parquet"))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    n_rows = 0
    with pq.ParquetWriter(tmp, PANEL_SCHEMA, compression="zstd") as w:
        for f in months:
            if protocol.sealed(f.stem):
                yield f"{f.stem}: sealed holdout month, not opened"
                continue
            pf = pq.ParquetFile(f)
            kept = 0
            for g in range(pf.metadata.num_row_groups):
                t = pf.read_row_group(g, columns=QUOTE_COLUMNS)
                if t.num_rows == 0:
                    continue
                d = _trade_date(t.column("quote_ts")[0].as_py())
                if not protocol.start <= d <= protocol.validation_end:
                    continue
                spot = {u: s.get(d, math.nan) for u, s in spots.items()}
                sel = _select_day(t, spot, protocol, d)
                w.write_table(sel)
                kept += sel.num_rows
                del t, sel
            n_rows += kept
            yield f"{f.stem}: {kept:,} panel rows"
    tmp.replace(out)
    yield f"panel: {n_rows:,} rows -> {out}"


@dataclass
class RealMarket:
    """A prepared panel as MarketData (days are the panel's trade dates, in order)."""

    days: list[date]
    _contracts: list[ContractSpec]
    _quotes: list[QuoteBlock]
    _spot: dict[str, F64]
    _divs: dict[str, list[DividendInfo]]
    _rates: F64
    _yields: Mapping[str, float]
    holdout_start: int
    dt: float = 1.0 / 252.0
    rate: float = 0.0  # unused: rate_on(day) is the rate
    params: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ MarketData
    @property
    def n_days(self) -> int:
        return len(self.days)

    @property
    def underlyings(self) -> tuple[str, ...]:
        return tuple(self._spot)

    @property
    def contracts(self) -> Sequence[ContractSpec]:
        return self._contracts

    def yield_of(self, u: str) -> float:
        return float(self._yields.get(u, 0.0))

    def spot(self, u: str) -> F64:
        return self._spot[u]

    def quotes(self, day: int) -> QuoteBlock:
        return self._quotes[day]

    def dividends(self, u: str) -> Sequence[DividendInfo]:
        return self._divs.get(u, [])

    def ex_calendar(self, u: str) -> Sequence[int]:
        return sorted({d.ex_day for d in self._divs.get(u, [])})

    def realized_variance(self, u: str) -> tuple[F64, str] | None:
        return None  # no intraday observations: HAR-RV refuses; none are fabricated

    def rate_on(self, day: int) -> float:
        return float(self._rates[day])

    # ------------------------------------------------------------ leakage helpers
    def truncated(self, t: int) -> RealMarket:
        """Days 0..t only (L1)."""
        return replace(
            self,
            days=self.days[: t + 1],
            _quotes=self._quotes[: t + 1],
            _spot={u: s[: t + 1] for u, s in self._spot.items()},
            _rates=self._rates[: t + 1],
            holdout_start=min(self.holdout_start, t + 1),
        )

    def perturbed(self, t: int, seed: int) -> RealMarket:
        """Days after t with randomly scaled spots and quotes (L2)."""
        rng = np.random.default_rng(seed)
        sp = {u: s.copy() for u, s in self._spot.items()}
        for s in sp.values():
            s[t + 1 :] *= np.exp(rng.normal(0, 0.02, s.size - t - 1))
        qs = list(self._quotes[: t + 1])
        for q in self._quotes[t + 1 :]:
            f = np.exp(rng.normal(0, 0.05, q.bid.size))
            qs.append(QuoteBlock(q.cids, q.bid * f, q.ask * f))
        return replace(self, _spot=sp, _quotes=qs)

    # -------------------------------------------------------------- construction
    @classmethod
    def from_panel(
        cls,
        panel: Path,
        protocol: RealProtocol,
        *,
        dividends: Mapping[str, Sequence[tuple[date, float, date]]],
        rates: Mapping[date, float],
    ) -> RealMarket:
        """``dividends``: per underlying (ex date, cash amount, declaration date);
        ``rates``: continuously compounded 30-day zero rate per trade date."""
        t = pq.read_table(panel)
        if t.num_rows == 0:
            raise ValueError("empty panel")
        days = sorted(set(t.column("date").to_pylist()))
        if days[-1] >= protocol.holdout_start:
            raise ValueError("the panel contains holdout days: rebuild it")
        idx = {d: i for i, d in enumerate(days)}

        def day_index(d: date) -> int:
            if d in idx:
                return idx[d]
            k = int(np.searchsorted(np.array(days, dtype="datetime64[D]"), np.datetime64(d)))
            if k < len(days):
                return k  # a non-trading date: the next panel day
            return len(days) - 1 + int(np.busday_count(days[-1], d))  # past the panel

        cid_of: dict[str, int] = {}
        contracts: list[ContractSpec] = []
        rows = t.to_pylist()
        per_day: dict[int, list[tuple[int, float, float]]] = defaultdict(list)
        spots: dict[str, F64] = {u: np.full(len(days), math.nan) for u in protocol.underlyings}
        for r in rows:
            i = idx[r["date"]]
            if r["contract_id"] not in cid_of:
                cid_of[r["contract_id"]] = len(contracts)
                contracts.append(
                    ContractSpec(
                        len(contracts),
                        r["underlying"],
                        r["american"],
                        r["call"],
                        r["strike"],
                        day_index(r["expiry"]),
                        i,
                    )
                )
            per_day[i].append((cid_of[r["contract_id"]], r["bid"], r["ask"]))
            spots[r["underlying"]][i] = r["spot"]
        quotes = []
        for i in range(len(days)):
            q = per_day.get(i, [])
            quotes.append(
                QuoteBlock(
                    np.array([x[0] for x in q], np.int64),
                    np.array([x[1] for x in q]),
                    np.array([x[2] for x in q]),
                )
            )
        for s in spots.values():  # carry the spot over days on which the panel had no row
            for i in range(1, s.size):
                if not math.isfinite(s[i]):
                    s[i] = s[i - 1]
        divs = {
            u: [
                DividendInfo(u, day_index(ex), amt, day_index(decl))
                for ex, amt, decl in v
                if ex >= days[0] - timedelta(days=400)
            ]
            for u, v in dividends.items()
        }
        rr = np.array([rates.get(d, math.nan) for d in days])
        for i in range(1, rr.size):
            if not math.isfinite(rr[i]):
                rr[i] = rr[i - 1]
        hs = (
            len(days)
            if days[-1] <= protocol.validation_end
            else idx[max(d for d in days if d <= protocol.validation_end)] + 1
        )
        return cls(
            days,
            contracts,
            quotes,
            spots,
            divs,
            rr,
            dict(protocol.index_yield),
            hs,
            params={"source": "OptionMetrics (local, private)", "panel": str(panel)},
        )
