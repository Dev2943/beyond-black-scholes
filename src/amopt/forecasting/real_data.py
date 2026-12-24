"""Phase 8 real-data entry point: the processed OptionMetrics download as a ``MarketData``.

LOCAL ONLY. Nothing here contains or downloads licensed data. ``prepare_panel`` reads the
normalized months written by ``optionmetrics_process.process`` (data/wrds/normalized/,
git-ignored) ONE trading day (one row group) at a time and writes a compact private panel.
:class:`RealMarket` serves that panel through the interface of the synthetic markets, so
every method and the protocol-v2 evaluation run on it unchanged.

Corrections after the external review of PR #11 (docs/phase8/review-pr11.md):

* **Three roles of a quote.**
  - ``origin_ok`` marks a contract that passed the registered origin-eligibility rule that
    day.
  - ``calib_ok`` marks a quote admitted to that day's surface calibration.
  - Every quote of a contract that was origin-eligible on one of the last
    ``retain_sessions`` sessions is kept for TARGET retrieval by persistent identity
    (``contract_id``), whatever its moneyness, rank or spread on the target date.
  - Missing targets are then genuine: no vendor quote, or no two-sided quote.
* **Time.**
  - Day indices are the sessions of the exchange calendar (XNYS), so a session without data
    is an empty observation, never a shorter horizon.
  - Pricing time is Actual/365 calendar time, from the IvyDB snapshot (15:59 ET, one minute
    before the regular close) to the expiry's settlement time. AM settlement is at the
    session open; PM settlement is at the close, or the early close.
  - Settlement timing, root, exercise style and identity come from the normalized rows. The
    selection buckets are (expiry, settlement), so AM and PM series are never pooled.
* **Availability.** A row is admitted only if its ``published_ts``, which Phase 5 sets to
  the next session's open, is no later than the forecast origin of its trade date. The
  forecast origin is that next session's open, so the three times stay distinct:
  observation (15:59 ET), publication (``published_ts``) and origin. IvyDB history can
  contain vendor revisions, and the protocol must acknowledge this explicitly.
* **Rates.** The IvyDB Zero_Curve rate is a continuously compounded zero-coupon rate
  (Actual/365) in percent. It is interpolated linearly in maturity between the two closest
  curve points (flat beyond the ends), as the IvyDB US Reference Manual describes.
  ``rate_on(day, tau)`` reads the curve OBSERVED on ``day``. Scenario repricing never calls it
  for a day after the forecast origin.
* **Dividends.**
  - A cash dividend becomes known at the first session after its declaration date. A
    missing declaration date is replaced by the ex-date's session. That is conservative: a
    dividend is necessarily public by its ex-date. Such records are counted.
  - No ex-dividend schedule is published (``scheduled_ex_dates`` is None), so future
    ex-dates come only from declarations and from forecasts based on history
    (``History.expected_ex_dates``). ``realized_ex_dates`` serves ex-post strata only.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import math
import tomllib
from collections import Counter, defaultdict
from collections.abc import Generator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray

from amopt.core.hashing import canonical_sha256
from amopt.data.adapters.protocol import PRODUCTS
from amopt.data.calendar import TradingCalendar
from amopt.forecasting.engine import ContractSpec, DividendInfo, QuoteBlock

__all__ = [
    "PANEL_SCHEMA",
    "RealMarket",
    "RealProtocol",
    "prepare_panel",
    "session_days",
    "settlement_of",
    "year_fraction",
    "zero_rate",
]

F64 = NDArray[np.float64]
YEAR_SECONDS = 365.0 * 86400.0
SNAPSHOT_BEFORE_CLOSE = timedelta(minutes=1)  # IvyDB compiles 15:59 ET prices
QUOTE_COLUMNS = [
    "contract_id", "underlying", "root", "expiry", "right", "strike", "exercise",
    "settle_timing", "multiplier", "adjusted", "deliverable", "bid", "ask", "volume",
    "open_interest", "oi_date", "quote_ts", "published_ts", "trade_date",
]  # fmt: skip
PANEL_SCHEMA = pa.schema(
    [
        ("date", pa.date32()),
        ("contract_id", pa.string()),
        ("underlying", pa.string()),
        ("root", pa.string()),
        ("settlement", pa.string()),
        ("american", pa.bool_()),
        ("call", pa.bool_()),
        ("strike", pa.float64()),
        ("expiry", pa.date32()),
        ("multiplier", pa.float64()),
        ("bid", pa.float64()),
        ("ask", pa.float64()),
        ("volume", pa.int64()),
        ("open_interest", pa.int64()),
        ("oi_date", pa.date32()),
        ("published_ts", pa.timestamp("us", tz="UTC")),
        ("spot", pa.float64()),
        ("origin_ok", pa.bool_()),
        ("calib_ok", pa.bool_()),
    ]
)


# ------------------------------------------------------------------- conventions
def session_days(start: date, end: date, cal: TradingCalendar | None = None) -> list[date]:
    """The exchange (XNYS) sessions in [start, end]."""
    return (cal or TradingCalendar()).sessions(start, end)


def settlement_of(root: str) -> str | None:
    """The settlement timing of a root if the product table allows only one (SPX: AM,
    SPXW: PM, SPY: PM); None where it varies by series (XSP): then the row's own vendor
    flag is required."""
    p = PRODUCTS.get(root)
    if p is None:
        return None
    t = p.timings()
    return t[0] if len(t) == 1 else None


def _obs_ts(cal: TradingCalendar, d: date) -> datetime:
    return cal.close_utc(d) - SNAPSHOT_BEFORE_CLOSE


def _expiry_ts(cal: TradingCalendar, d: date, settlement: str) -> datetime:
    if settlement == "AM":
        return cal.open_utc(d)
    if settlement == "PM":
        return cal.close_utc(d)
    raise ValueError(f"unknown settlement timing {settlement!r}")


def year_fraction(
    obs: date, expiry: date, settlement: str, cal: TradingCalendar | None = None
) -> float:
    """Actual/365 years from the snapshot of session ``obs`` to the settlement of ``expiry``."""
    c = cal or TradingCalendar()
    return (_expiry_ts(c, expiry, settlement) - _obs_ts(c, obs)).total_seconds() / YEAR_SECONDS


def zero_rate(curve: Sequence[tuple[int, float]], tau: float) -> float:
    """Continuously compounded zero rate (decimal) for ``tau`` years from one day's zero curve
    of (days, decimal continuously compounded rate) points, as normalized by
    ``optionmetrics.normalize_zero_curve`` (Actual/365; the unit confirmed by the owner):
    linear in maturity between the two closest points, flat beyond the ends."""
    pts = sorted(curve)
    if not pts:
        return math.nan
    days = tau * 365.0
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    if days <= xs[0]:
        return ys[0]
    if days >= xs[-1]:
        return ys[-1]
    j = bisect.bisect_right(xs, days)
    w = (days - xs[j - 1]) / (xs[j] - xs[j - 1])
    return (1 - w) * ys[j - 1] + w * ys[j]


# ---------------------------------------------------------------------- protocol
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
    calib_max_abs_m: float = 3.0
    calib_expiries_per_underlying: int = 6
    retain_sessions: int = 20
    index_yield: Mapping[str, float] = field(default_factory=dict)
    acknowledge_vendor_revisions: bool = True

    def __post_init__(self) -> None:
        if self.holdout_start.day != 1:
            raise ValueError("holdout_start must be the first day of a month (months are sealed)")
        if not self.start < self.validation_end < self.holdout_start:
            raise ValueError("need start < validation_end < holdout_start")
        if not self.acknowledge_vendor_revisions:
            raise ValueError(
                "the protocol must acknowledge that IvyDB history may contain vendor revisions "
                "(acknowledge_vendor_revisions = true): results are conditional on the vintage"
            )

    @classmethod
    def from_toml(cls, path: Path) -> RealProtocol:
        d = tomllib.loads(path.read_text())
        u = d["universe"]
        s = d["splits"]
        und = u["underlyings"]
        return cls(
            underlyings={k: tuple(v["roots"]) for k, v in und.items() if v.get("include", True)},
            american={k: bool(v["american"]) for k, v in und.items()},
            start=s["start"],
            validation_end=s["validation_end"],
            holdout_start=s["holdout_start"],
            min_days=u["min_days"],
            max_days=u["max_days"],
            expiries_per_underlying=u["expiries_per_underlying"],
            strikes_per_expiry=u["strikes_per_expiry"],
            max_rel_spread=u["max_rel_spread"],
            calib_max_abs_m=u.get("calib_max_abs_m", 3.0),
            calib_expiries_per_underlying=int(u.get("calib_expiries_per_underlying", 6)),
            retain_sessions=int(u.get("retain_sessions", 20)),
            index_yield={k: float(v.get("yield", 0.0)) for k, v in und.items()},
            acknowledge_vendor_revisions=bool(
                d.get("data", {}).get("acknowledge_vendor_revisions", False)
            ),
        )

    def sealed(self, month_label: str) -> bool:
        """True for a month at or after the holdout start (never opened)."""
        y, m = (int(x) for x in month_label.split("-"))
        return date(y, m, 1) >= self.holdout_start


# ---------------------------------------------------------------------- panel
def contract_exclusion(r: Mapping[str, Any], p: RealProtocol) -> str | None:
    """The approved contract conventions (Phase 4/5 adapters; PR #12 audit D): a reason to
    exclude a normalized quote row from the research panel, or None.

    * adjusted contracts (a non-standard deliverable after a corporate action) are never
      priced as standard options;
    * only the standard multiplier (100) is used;
    * the row's exercise style must agree with the protocol's style for its underlying
      (SPX, SPXW, XSP European; SPY American); a disagreement is excluded and counted, never
      overridden;
    * the settlement must be known (AM or PM; checked in ``_classify_day``)."""
    if r.get("adjusted"):
        return "adjusted (non-standard deliverable)"
    mult = r.get("multiplier")
    if mult is not None and float(mult) != 100.0:
        return "non-standard multiplier"
    lab = next((lab for lab, roots in p.underlyings.items() if r.get("root") in roots), None)
    ex = str(r.get("exercise") or "").lower()
    if lab is not None and ex:
        want = "american" if p.american[lab] else "european"
        if not ex.startswith(want[0]):
            return "exercise style disagrees with the protocol"
    return None


def _classify_day(
    rows: list[dict[str, Any]],
    spot: Mapping[str, float],
    p: RealProtocol,
    d: date,
    recent: Mapping[str, int],
    session_no: int,
) -> list[dict[str, Any]]:
    """Flag each row of one trade date (origin_ok, calib_ok) and keep the rows that are
    origin-eligible, calibration rows, or targets of a contract eligible on one of the last
    ``retain_sessions`` sessions."""
    root_label = {r: lab for lab, roots in p.underlyings.items() for r in roots}
    out: list[dict[str, Any]] = []
    cand: dict[tuple[str, date, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        lab = root_label.get(r["root"])
        S = spot.get(lab, math.nan) if lab else math.nan
        if lab is None or not math.isfinite(S):
            continue
        sett = r.get("settle_timing") or settlement_of(r["root"])
        if sett not in ("AM", "PM"):
            continue  # unknown settlement timing: never priced
        call = str(r["right"]).upper().startswith("C")
        b, a = r["bid"], r["ask"]
        two = b is not None and a is not None and b > 0 and a > b
        days = (r["expiry"] - d).days
        spread_ok = two and (a - b) / (0.5 * (a + b)) <= p.max_rel_spread
        in_window = p.min_days <= days <= p.max_days
        m = math.log(r["strike"] / S) / math.sqrt(max(days, 1) / 365.0)
        calib = bool(spread_ok and in_window and abs(m) <= p.calib_max_abs_m)
        rec = r | {"label": lab, "settlement": sett, "call": call, "S": S,
                   "origin_ok": False, "calib_ok": calib}  # fmt: skip
        if spread_ok and in_window and call == (r["strike"] >= S):
            cand[(lab, r["expiry"], sett)].append(rec)
        out.append(rec)
    by_lab: dict[str, list[tuple[date, str]]] = defaultdict(list)
    for lab, e, sett in cand:
        by_lab[lab].append((e, sett))
    for lab, keys in by_lab.items():
        for e, sett in sorted(keys)[: p.expiries_per_underlying]:
            near = sorted(cand[(lab, e, sett)], key=lambda x: abs(math.log(x["strike"] / x["S"])))
            for x in near[: p.strikes_per_expiry]:
                x["origin_ok"] = True
    # calibration rows: only the ``calib_expiries_per_underlying`` nearest eligible expiry
    # buckets per underlying (Phase 10A, before any real result: bounds the panel and the
    # daily surface fits; with daily SPXW expiries the uncapped rule kept thousands of rows
    # per session)
    allowed: dict[str, set[tuple[date, str]]] = {}
    for lab in {x["label"] for x in out}:
        bks = sorted(
            {(x["expiry"], x["settlement"]) for x in out if x["label"] == lab and x["calib_ok"]}
        )
        allowed[lab] = set(bks[: p.calib_expiries_per_underlying])
    for x in out:
        if x["calib_ok"] and (x["expiry"], x["settlement"]) not in allowed[x["label"]]:
            x["calib_ok"] = False
    keep = []
    for x in out:
        retained = session_no - recent.get(x["contract_id"], -(10**9)) <= p.retain_sessions
        if not (x["origin_ok"] or x["calib_ok"] or retained):
            continue
        keep.append(
            {
                "date": d,
                "contract_id": x["contract_id"],
                "underlying": x["label"],
                "root": x["root"],
                "settlement": x["settlement"],
                "american": p.american[x["label"]],
                "call": x["call"],
                "strike": float(x["strike"]),
                "expiry": x["expiry"],
                "multiplier": float(x.get("multiplier") or 100.0),
                "bid": x["bid"],
                "ask": x["ask"],
                "volume": x.get("volume"),
                "open_interest": x.get("open_interest"),
                "oi_date": x.get("oi_date"),
                "published_ts": x.get("published_ts"),
                "spot": float(x["S"]),
                "origin_ok": x["origin_ok"],
                "calib_ok": x["calib_ok"],
            }
        )
    return keep


def _utc(ts: datetime) -> datetime:
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


def _sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def prepare_panel(
    normalized: Path,
    spots: Mapping[str, Mapping[date, float]],
    protocol: RealProtocol,
    out: Path,
    cal: TradingCalendar | None = None,
    *,
    resume: bool = True,
) -> Generator[str, None, None]:
    """Stream the normalized option quotes month by month and day by day (one row group at a
    time) into the panel ``out``; yields progress lines. Sealed months are skipped without
    being opened. Rows published after their forecast origin are excluded and counted.

    **Resumable (Phase 10A).** Each month is written to ``<out>.parts/<YYYY-MM>.parquet`` with
    a checkpoint: the sha256 of its input month, a key over the protocol and the spots, the
    retention state carried in from the previous month, and the state carried out. A rerun
    reuses a month only if its input, key, incoming state and part file are all unchanged.
    The first recomputed month forces recomputation of every later month (the retention
    state chains). The panel is assembled from the parts at the end (one row group at a
    time), so an interruption loses at most the month in progress."""
    cal = cal or TradingCalendar()
    months = sorted((normalized / "option_quotes").glob("*.parquet"))
    out.parent.mkdir(parents=True, exist_ok=True)
    parts = out.with_name(out.stem + ".parts")
    parts.mkdir(exist_ok=True)
    ck_path = parts / "checkpoint.json"
    key = canonical_sha256({"protocol": repr(protocol),
                            "spots": {u: {d.isoformat(): v for d, v in s.items()}
                                      for u, s in sorted(spots.items())},
                            "schema": PANEL_SCHEMA.to_string()})  # fmt: skip
    ck: dict[str, Any] = json.loads(ck_path.read_text()) if (resume and ck_path.exists()) else {}
    if ck.get("key") != key:
        ck = {"key": key, "months": {}}
    n_rows = late = 0
    excluded: Counter[str] = Counter()
    recent: dict[str, int] = {}
    sessions = session_days(protocol.start, protocol.validation_end, cal)
    sess = {d: i for i, d in enumerate(sessions)}
    chain_ok = True
    done: list[Path] = []
    for f in months:
        if protocol.sealed(f.stem):
            yield f"{f.stem}: sealed holdout month, not opened"
            continue
        part = parts / f"{f.stem}.parquet"
        state_in = canonical_sha256(recent)
        inp = _sha_file(f)
        prev = ck["months"].get(f.stem)
        if (chain_ok and prev and prev["input_sha256"] == inp and prev["state_in"] == state_in
                and part.exists() and _sha_file(part) == prev["part_sha256"]):  # fmt: skip
            recent = {k: int(v) for k, v in prev["state_out"].items()}
            n_rows += prev["rows"]
            late += prev["late"]
            excluded.update(prev["excluded"])
            done.append(part)
            yield f"{f.stem}: reused ({prev['rows']:,} panel rows; checkpoint)"
            continue
        chain_ok = False  # every later month is recomputed
        pf = pq.ParquetFile(f)
        kept = m_late = 0
        m_exc: Counter[str] = Counter()
        cols = [c for c in QUOTE_COLUMNS if c in pf.schema_arrow.names]
        tmp = part.with_name(part.name + ".tmp")
        with pq.ParquetWriter(tmp, PANEL_SCHEMA, compression="zstd") as w:
            for g in range(pf.metadata.num_row_groups):
                t = pf.read_row_group(g, columns=cols)
                if t.num_rows == 0:
                    continue
                if "trade_date" in cols:
                    d = t.column("trade_date")[0].as_py()
                else:
                    d = t.column("quote_ts")[0].as_py().date()
                if d not in sess:
                    continue  # outside [start, validation_end] or not a session
                origin = cal.open_utc(cal.next_session(d))
                ok_rows = []
                for r in t.to_pylist():
                    pub = r.get("published_ts")
                    if pub is not None and _utc(pub) > origin:
                        m_late += 1  # not available at the forecast origin
                        continue
                    why = contract_exclusion(r, protocol)
                    if why:  # approved contract conventions (PR #12 audit D)
                        m_exc[why] += 1
                        continue
                    ok_rows.append(r)
                spot = {u: s.get(d, math.nan) for u, s in spots.items()}
                sel = _classify_day(ok_rows, spot, protocol, d, recent, sess[d])
                for r in sel:
                    if r["origin_ok"]:
                        recent[r["contract_id"]] = sess[d]
                w.write_table(pa.Table.from_pylist(sel, schema=PANEL_SCHEMA))
                kept += len(sel)
                del t, ok_rows, sel
        tmp.replace(part)
        ck["months"][f.stem] = {
            "input_sha256": inp,
            "state_in": state_in,
            "state_out": dict(recent),
            "part_sha256": _sha_file(part),
            "rows": kept,
            "late": m_late,
            "excluded": dict(m_exc),
        }
        tmp_ck = ck_path.with_name(ck_path.name + ".tmp")
        tmp_ck.write_text(json.dumps(ck))
        tmp_ck.replace(ck_path)  # atomic: a crash leaves the previous checkpoint
        n_rows += kept
        late += m_late
        excluded.update(m_exc)
        done.append(part)
        yield f"{f.stem}: {kept:,} panel rows"
    tmp = out.with_name(out.name + ".tmp")
    with pq.ParquetWriter(tmp, PANEL_SCHEMA, compression="zstd") as w:
        for part in done:
            pf = pq.ParquetFile(part)
            for g in range(pf.metadata.num_row_groups):
                w.write_table(pf.read_row_group(g))
    tmp.replace(out)
    yield f"panel: {n_rows:,} rows -> {out}; rows published after their origin: {late:,}"
    yield f"contract exclusions (approved conventions): {dict(sorted(excluded.items()))}"


def holdout_months(normalized: Path, protocol: RealProtocol, *, mode: str = "full") -> list[str]:
    """The sealed holdout months that genuinely contain quotes, from the verified acquisition
    and normalization manifests (``readiness.verified_coverage``). No holdout file is opened,
    and an EMPTY partition (the owner's September to December 2025 files) is not coverage.
    The owner's data ends in August 2025, so the holdout is 2024-01 to 2025-08 (20 months)."""
    from amopt.data.readiness import verified_coverage

    cov = verified_coverage(normalized.parent, mode=mode)
    return [m for m in cov.covered if protocol.sealed(m)]


def holdout_sessions(
    normalized: Path,
    protocol: RealProtocol,
    cal: TradingCalendar | None = None,
    *,
    mode: str = "full",
) -> list[date]:
    """The PLANNED holdout sessions: every XNYS session from the holdout start to the end of the
    last covered month (manifests only). The manifests count trade dates per month, not
    which dates. So a covered month with fewer trade dates than sessions is reported by
    ``Coverage.short_months`` and at the single opening, never filled."""
    cal = cal or TradingCalendar()
    months = holdout_months(normalized, protocol, mode=mode)
    if not months:
        return []
    y, m = (int(x) for x in months[-1].split("-"))
    end = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return list(cal.sessions(max(protocol.holdout_start, protocol.start), end))


# ------------------------------------------------------------------- the market
@dataclass
class RealMarket:
    """A prepared panel as MarketData. Day index i is the i-th exchange session from
    ``protocol.start``; a session without panel rows has an empty quote block."""

    days: list[date]
    _contracts: list[ContractSpec]
    _quotes: list[QuoteBlock]
    _spot: dict[str, F64]
    _divs: dict[str, list[DividendInfo]]
    _curves: dict[int, list[tuple[int, float]]]
    _yields: Mapping[str, float]
    holdout_start: int
    _expiry_dates: dict[int, date] = field(default_factory=dict)
    dt: float = 1.0 / 252.0
    rate: float = math.nan  # never used: rate_on(day, tau) is the rate
    params: dict[str, Any] = field(default_factory=dict)
    _cal: TradingCalendar = field(default_factory=TradingCalendar, repr=False)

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

    def scheduled_ex_dates(self, u: str, as_of: int) -> Sequence[int] | None:
        return None  # no published ex-dividend schedule in this dataset

    def realized_ex_dates(self, u: str) -> Sequence[int]:
        return sorted({d.ex_day for d in self._divs.get(u, [])})  # ex-post strata only

    def realized_variance(self, u: str) -> tuple[F64, str] | None:
        return None  # no intraday observations: HAR-RV refuses; none are fabricated

    def rate_on(self, day: int, tau: float | None = None) -> float:
        curve = self._curves.get(day)
        if not curve:
            return math.nan
        return zero_rate(curve, 30 / 365 if tau is None else tau)

    def years(self, from_day: int, to_day: int | None = None, contract: Any = None) -> float:
        d0 = self._date(from_day)
        if contract is not None:
            return year_fraction(d0, self._expiry_dates[contract.cid], contract.settlement,
                                 self._cal)  # fmt: skip
        assert to_day is not None
        dt = _obs_ts(self._cal, self._date(to_day)) - _obs_ts(self._cal, d0)
        return dt.total_seconds() / YEAR_SECONDS

    def _date(self, i: int) -> date:
        if i < len(self.days):
            return self.days[i]
        return self._cal.offset(self.days[-1], i - len(self.days) + 1)

    # ------------------------------------------------------------ leakage helpers
    def truncated(self, t: int) -> RealMarket:
        """Days 0..t only (L1): later quotes, spots, curves and undeclared dividends removed."""
        return replace(
            self,
            days=self.days[: t + 1],
            _quotes=self._quotes[: t + 1],
            _spot={u: s[: t + 1] for u, s in self._spot.items()},
            _curves={d: c for d, c in self._curves.items() if d <= t},
            _divs={u: [x for x in v if x.declared <= t] for u, v in self._divs.items()},
            holdout_start=min(self.holdout_start, t + 1),
        )

    def perturbed(self, t: int, seed: int) -> RealMarket:
        """Everything after t perturbed (L2): spots, quotes, rate curves, dividends declared
        after t (amounts, declaration dates, ex-dates) and the metadata of contracts first
        listed after t."""
        rng = np.random.default_rng(seed)
        sp = {u: s.copy() for u, s in self._spot.items()}
        for s in sp.values():
            s[t + 1 :] *= np.exp(rng.normal(0, 0.02, s.size - t - 1))
        qs = list(self._quotes[: t + 1])
        for q in self._quotes[t + 1 :]:
            f = np.exp(rng.normal(0, 0.05, q.bid.size))
            qs.append(QuoteBlock(q.cids, q.bid * f, q.ask * f, q.origin_ok, q.calib_ok))
        cv = {
            d: ([(k, v + float(rng.normal(0, 0.5))) for k, v in c] if d > t else c)
            for d, c in self._curves.items()
        }
        dv = {
            u: [
                x
                if x.declared <= t
                else replace(x, amount=x.amount * 1.5, ex_day=x.ex_day + 2, declared=x.declared + 1)
                for x in v
            ]
            for u, v in self._divs.items()
        }
        cs = [
            c
            if c.listed <= t
            else replace(
                c, strike=c.strike * 1.01, settlement="PM" if c.settlement == "AM" else "AM"
            )
            for c in self._contracts
        ]
        return replace(self, _spot=sp, _quotes=qs, _curves=cv, _divs=dv, _contracts=cs)

    # -------------------------------------------------------------- construction
    @classmethod
    def from_panel(
        cls,
        panel: Path,
        protocol: RealProtocol,
        *,
        spots: Mapping[str, Mapping[date, float]],
        dividends: Mapping[str, Sequence[tuple[date, float, date]]],
        curves: Mapping[date, Sequence[tuple[int, float]]],
        cal: TradingCalendar | None = None,
        input_report: Mapping[str, Any] | None = None,
    ) -> RealMarket:
        """Inputs as produced by ``real_inputs.supporting_inputs`` (the validated adapters):
        ``spots``: the underlying per date (absent where the adapter has no usable value);
        ``dividends``: per underlying (ex date, cash amount, the session from whose open the
        dividend is public); ``curves``: per date, (days, decimal continuously compounded
        rate) points. Dividends the adapter excludes (no declaration date, cancelled,
        approximate, non-USD, non-cash) never reach the market."""
        cal = cal or TradingCalendar()
        t = pq.read_table(panel)
        if t.num_rows and max(t.column("date").to_pylist()) >= protocol.holdout_start:
            raise ValueError("the panel contains holdout days: rebuild it")
        days = session_days(protocol.start, protocol.validation_end, cal)
        idx = {d: i for i, d in enumerate(days)}

        def day_index(d: date) -> int:
            """The session index of ``d``, or of the first session after it."""
            if d in idx:
                return idx[d]
            if d <= days[-1]:
                return idx[cal.next_session(d)] if d >= days[0] else 0
            return len(days) - 1 + cal.sessions_between(days[-1], d)

        cid_of: dict[str, int] = {}
        contracts: list[ContractSpec] = []
        exp_dates: dict[int, date] = {}
        per_day: dict[int, list[tuple[int, float, float, bool, bool]]] = defaultdict(list)
        for r in t.to_pylist():
            i = idx.get(r["date"])
            if i is None:
                continue
            k = r["contract_id"]
            if k not in cid_of:
                cid_of[k] = len(contracts)
                contracts.append(
                    ContractSpec(len(contracts), r["underlying"], r["american"], r["call"],
                                 r["strike"], day_index(r["expiry"]), i, root=r["root"],
                                 settlement=r["settlement"], key=k)
                )  # fmt: skip
                exp_dates[cid_of[k]] = r["expiry"]
            per_day[i].append((cid_of[k], r["bid"] or 0.0, r["ask"] or 0.0,
                               bool(r["origin_ok"]), bool(r["calib_ok"])))  # fmt: skip
        quotes = []
        for i in range(len(days)):
            q = per_day.get(i, [])
            quotes.append(
                QuoteBlock(
                    np.array([x[0] for x in q], np.int64),
                    np.array([x[1] for x in q], float),
                    np.array([x[2] for x in q], float),
                    np.array([x[3] for x in q], bool),
                    np.array([x[4] for x in q], bool),
                )
            )
        sp = {u: np.array([spots.get(u, {}).get(d, math.nan) for d in days])
              for u in protocol.underlyings}  # fmt: skip
        divs: dict[str, list[DividendInfo]] = {}
        for u, v in dividends.items():
            lst = []
            for ex, amt, known_on in v:
                if known_on is None:
                    raise ValueError("every dividend needs the session it became public")
                lst.append(DividendInfo(u, day_index(ex), float(amt), day_index(known_on)))
            divs[u] = lst
        cv = {idx[d]: list(c) for d, c in curves.items() if d in idx}
        info = {
            "source": "OptionMetrics (local, private)",
            "panel": str(panel),
            "sessions_without_quotes": sum(1 for q in quotes if q.cids.size == 0),
            "sessions_without_spot": {u: int(np.isnan(s).sum()) for u, s in sp.items()},
            "inputs": dict(input_report or {}),
        }
        return cls(days, contracts, quotes, sp, divs, cv, dict(protocol.index_yield),
                   len(days), exp_dates, params=info, _cal=cal)  # fmt: skip
