"""OptionMetrics IvyDB US (via WRDS) ingestion adapter (Phase 5 acquisition; file source).

Field semantics follow the **IvyDB US Reference Manual v5.0 (rev. 01/12/2021)**, read
2026-12-22 (a library-hosted copy). Column NAMES follow WRDS's lower-case conventions for the
``optionm`` library, but the WRDS data dictionary needs a login and was NOT read: every name in
:data:`COLUMNS` is provisional until ``scripts/wrds/optionmetrics_pull.py discover`` has run
``describe_table`` on your account and :func:`check_columns` passes (gate G1). The adapter
refuses rows whose required columns are missing rather than guessing.

Conventions implemented (manual v5.0; section names in brackets):

* strike = ``strike_price`` / 1000 [Option_Price: "strike price of the option times 1000"];
* best bid / best offer are the highest closing bid and lowest closing offer across exchanges,
  taken at **15:59 ET from 2009-07-30**, 16:00 ET from 2008-03-05 to 2009-07-29, and
  "end of day" before that [Option_Price]. ``quote_ts`` is set from that documented convention,
  not from a per-row timestamp (none exists). Dates before 2008-03-05 are refused, because no
  quote time is documented for them. Early-close sessions are excluded by default: the
  documented 15:59 time cannot hold when the market closed at 13:00/13:15, and the manual
  says nothing about them, so no time is invented (``early_close="exclude"``);
* the underlying close is the official close (16:00 ET), one minute after the option quotes
  (a known IvyDB issue: Wallmeier, J. Futures Markets 44(5), 2024). A negative close is the
  bid/ask average on a day without a trade [Security_Price];
* open interest is lagged one day after 2000-11-28 [Option_Price], so ``oi_date`` is the
  previous session; the PIT bridge makes it available only from the next open;
* ``optionid`` "can be used to track specific option contracts over time": it is kept as a
  vendor identifier and mapped to our persistent ``contract_id``. A change of terms under one
  optionid (OCC adjustment) becomes a new contract generation, not a new contract;
* exercise style comes from Option_Info (``A`` / ``E``; ``?`` is refused); ``am_settlement``
  = 1 means AM settlement (at the open); ``ss_flag`` 0 standard, 1 non-standard deliverable
  (vendor IV not computed), ``E`` non-standard expiration (usually a data error: refused);
* standard monthly options expiring on a Saturday (OCC convention before February 2015) are
  mapped to the preceding session, with an issue recorded;
* ``-99.99`` is the vendor's missing-value code for implied volatility and Greeks.

Vendor-calculated quantities (implied volatility, Greeks, forward prices, index dividend
yields, the volatility surface, historical volatility, the zero curve's construction) are kept
distinguished: IV and delta stay in the diagnostic ``vendor_*`` columns of a quote, the rest
go to the ``vendor_analytics`` table, and the zero curve is labelled vendor-constructed.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from typing import Any

from amopt.data.adapters.protocol import (
    PRODUCTS,
    RawSnapshot,
    build_quote,
    product_terms,
    snapshot_id,
)
from amopt.data.calendar import NEW_YORK, TradingCalendar
from amopt.data.contracts import ContractRegistry
from amopt.data.schema import (
    AvailabilityPolicy,
    ContractTerms,
    DividendRow,
    Exercise,
    OptionQuote,
    Provenance,
    RateRow,
    Right,
    SchemaError,
    UnderlyingQuote,
    VendorAnalyticRow,
)

__all__ = [
    "COLUMNS",
    "DATASET",
    "MISSING",
    "OptionIdMap",
    "OptionMetricsBatch",
    "check_columns",
    "normalize_distributions",
    "normalize_option_prices",
    "normalize_security_prices",
    "normalize_vendor_analytics",
    "normalize_zero_curve",
    "quote_time",
    "secid_candidates",
]

DATASET = "wrds_optionmetrics_ivydb"
SOURCE = "optionmetrics"
MISSING = -99.99
CALC = "OptionMetrics"

#: canonical name -> expected WRDS column (provisional until describe_table; see module notes)
COLUMNS: dict[str, dict[str, str]] = {
    "option_price": {
        "secid": "secid",
        "date": "date",
        "symbol": "symbol",
        "exdate": "exdate",
        "cp_flag": "cp_flag",
        "strike_price": "strike_price",
        "best_bid": "best_bid",
        "best_offer": "best_offer",
        "volume": "volume",
        "open_interest": "open_interest",
        "impl_volatility": "impl_volatility",
        "delta": "delta",
        "optionid": "optionid",
        "contract_size": "contract_size",
        "ss_flag": "ss_flag",
        "am_settlement": "am_settlement",
        "expiry_indicator": "expiry_indicator",
        "last_date": "last_date",
    },
    "option_info": {"optionid": "optionid", "secid": "secid", "exercise_style": "exercise_style"},
    "security_name": {
        "secid": "secid",
        "effect_date": "effect_date",
        "ticker": "ticker",
        "issuer": "issuer",
        "cusip": "cusip",
    },
    "security_price": {
        "secid": "secid",
        "date": "date",
        "close": "close",
        "low": "low",
        "high": "high",
        "cfadj": "cfadj",
    },
    "distribution": {
        "secid": "secid",
        "record_date": "record_d",
        "ex_date": "ex_date",
        "amount": "amount",
        "declare_date": "declare_date",
        "payment_date": "payment_date",
        "distr_type": "distr_type",
        "cancel_flag": "cancel_flag",
        "currency": "currency",
    },
    "zero_curve": {"date": "date", "days": "days", "rate": "rate"},
    "forward_price": {
        "secid": "secid",
        "date": "date",
        "expiration": "expiration",
        "am_settlement": "amsettlement",
        "forward_price": "forwardprice",
    },
    "index_dividend": {"secid": "secid", "date": "date", "rate": "rate"},
    "volatility_surface": {
        "secid": "secid",
        "date": "date",
        "days": "days",
        "delta": "delta",
        "cp_flag": "cp_flag",
        "impl_volatility": "impl_volatility",
        "dispersion": "dispersion",
    },
    "historical_volatility": {
        "secid": "secid",
        "date": "date",
        "days": "days",
        "volatility": "volatility",
    },
}

QUOTE_TIME_CHANGES = ((date(2008, 3, 5), time(16, 0)), (date(2009, 7, 30), time(15, 59)))


def check_columns(dataset: str, described: Iterable[str]) -> list[str]:
    """Expected columns missing from ``describe_table`` output (empty list: mapping usable)."""
    have = {c.lower() for c in described}
    return sorted(v for v in COLUMNS[dataset].values() if v not in have)


def quote_time(d: date) -> time:
    """The documented time of the closing best bid/offer on ``d`` (manual v5.0)."""
    if d < QUOTE_TIME_CHANGES[0][0]:
        raise SchemaError(
            f"{d}: before 2008-03-05 IvyDB quotes are 'end of day' with no "
            "documented time; not ingested (no timestamp is invented)"
        )
    return QUOTE_TIME_CHANGES[0][1] if d < QUOTE_TIME_CHANGES[1][0] else QUOTE_TIME_CHANGES[1][1]


def _num(x: Any) -> float | None:
    if x is None:
        return None
    v = float(x)
    if math.isnan(v) or v == MISSING:
        return None
    return v


def _int(x: Any) -> int | None:
    v = _num(x)
    return None if v is None else round(v)


def _date(x: Any) -> date:
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    return date.fromisoformat(str(x)[:10])


def _col(row: Mapping[str, Any], dataset: str, name: str) -> Any:
    col = COLUMNS[dataset][name]
    if col not in row:
        raise SchemaError(f"{dataset}: column {col!r} missing (run check_columns first)")
    return row[col]


_SYMBOL = re.compile(r"^\s*([A-Z0-9.]{1,6})\s+(\d{6})([CP])(\d+)\s*$")


def _root(symbol: str) -> str:
    m = _SYMBOL.match(symbol or "")
    if not m:
        raise SchemaError(f"unrecognised IvyDB symbol {symbol!r}")
    return m.group(1)


@dataclass
class OptionIdMap:
    """optionid -> contract_id, with term changes recorded as generations."""

    ids: dict[int, str] = field(default_factory=dict)
    terms: dict[int, ContractTerms] = field(default_factory=dict)

    def resolve(
        self,
        optionid: int,
        terms: ContractTerms,
        on: date,
        registry: ContractRegistry,
        issues: list[str],
    ) -> str:
        cid = self.ids.get(optionid)
        if cid is None:
            cid = registry.resolve(terms, on)
            self.ids[optionid] = cid
            self.terms[optionid] = terms
            return cid
        if terms != self.terms[optionid]:
            gen = registry.adjust(cid, terms, on, f"om-optionid-terms:{optionid}:{on}")
            issues.append(
                f"optionid {optionid}: terms changed on {on} -> generation "
                f"{gen.generation} of {cid}"
            )
            self.terms[optionid] = terms
        return cid


@dataclass
class OptionMetricsBatch:
    quotes: list[OptionQuote]
    issues: list[str]
    excluded: dict[str, int]


def normalize_option_prices(
    rows: Iterable[Mapping[str, Any]],
    *,
    ticker_by_secid: Mapping[int, str],
    exercise_by_optionid: Mapping[int, str],
    calendar: TradingCalendar,
    registry: ContractRegistry,
    idmap: OptionIdMap,
    dataset_id: str = DATASET,
    provenance: Provenance = Provenance.OBSERVED,
    early_close: str = "exclude",
) -> OptionMetricsBatch:
    """Option_Price rows -> quotes. Rows are excluded (counted by reason) rather than repaired."""
    if early_close not in ("exclude",):
        raise ValueError("only early_close='exclude' is supported (no undocumented times)")
    policy = AvailabilityPolicy("public_plus_delay")  # quotes were public at their time
    quotes: list[OptionQuote] = []
    issues: list[str] = []
    excluded: dict[str, int] = {}

    def skip(reason: str) -> None:
        excluded[reason] = excluded.get(reason, 0) + 1

    for row in rows:
        d = _date(_col(row, "option_price", "date"))
        secid = int(_col(row, "option_price", "secid"))
        und = ticker_by_secid.get(secid)
        if und is None:
            skip("secid not in the confirmed universe")
            continue
        try:
            qt = quote_time(d)
        except SchemaError:
            skip("before 2008-03-05 (no documented quote time)")
            continue
        if not calendar.is_session(d):
            skip("date is not a session")
            continue
        if calendar.is_early_close(d):
            skip("early-close session (quote time undocumented)")
            continue
        ss = str(_col(row, "option_price", "ss_flag") or "0").strip()
        if ss == "E":
            skip("ss_flag=E (non-standard expiration, vendor data error)")
            continue
        optionid = int(_col(row, "option_price", "optionid"))
        style = exercise_by_optionid.get(optionid)
        if style not in ("A", "E"):
            skip("exercise style unknown (Option_Info missing or '?')")
            continue
        try:
            root = _root(str(_col(row, "option_price", "symbol")))
        except SchemaError:
            skip("unparseable symbol")
            continue
        if root not in PRODUCTS:
            skip(f"root {root} not in the product table")
            continue
        prod = PRODUCTS[root]
        am = int(_num(_col(row, "option_price", "am_settlement")) or 0) == 1
        if (prod.settle_timing == "AM") != am:
            issues.append(
                f"{root} optionid {optionid}: vendor am_settlement={int(am)} "
                f"contradicts the product table ({prod.settle_timing}); row kept "
                "out"
            )
            skip("AM/PM settlement contradicts the product table")
            continue
        if (style == "A") != (prod.exercise is Exercise.AMERICAN):
            skip("exercise style contradicts the product table")
            continue
        exp = _date(_col(row, "option_price", "exdate"))
        if exp.weekday() == 5:
            issues.append(f"{root} {exp}: Saturday expiration mapped to the preceding session")
            exp = calendar.previous_session(exp)
        size = _num(_col(row, "option_price", "contract_size"))
        deliverable = None
        if ss == "1" or (
            size is not None and size != 100.0 and prod.settlement.value == "physical"
        ):
            deliverable = f"{size:g} {prod.underlying} (non-standard, ss_flag={ss})"
        qts = datetime.combine(d, qt, tzinfo=NEW_YORK).astimezone(UTC)
        raw = RawSnapshot(SOURCE, und, qts, qts, (), d, label=qt.strftime("%H%M"))
        right = Right(str(_col(row, "option_price", "cp_flag")).strip().upper())
        strike = float(_col(row, "option_price", "strike_price")) / 1000.0
        try:
            terms = product_terms(root, exp, right, strike, deliverable=deliverable)
            cid = idmap.resolve(optionid, terms, d, registry, issues)
            q = build_quote(
                raw=raw,
                dataset_id=dataset_id,
                provenance=provenance,
                registry=registry,
                policy=policy,
                root=root,
                expiry=exp,
                right=right,
                strike=strike,
                vendor_symbol=None,
                bid=_num(_col(row, "option_price", "best_bid")),
                ask=_num(_col(row, "option_price", "best_offer")),
                bid_size=None,
                ask_size=None,
                last=None,
                volume=_int(_col(row, "option_price", "volume")),
                open_interest=_int(_col(row, "option_price", "open_interest")),
                oi_date=calendar.previous_session(d),
                vendor_iv=_num(_col(row, "option_price", "impl_volatility")),
                vendor_delta=_num(_col(row, "option_price", "delta")),
                quote_ts=qts,
                deliverable=deliverable,
                contract_id=cid,
            )
        except SchemaError as e:
            skip("schema error")
            issues.append(f"optionid {optionid} on {d}: {e}")
            continue
        quotes.append(q)
    return OptionMetricsBatch(quotes, issues, dict(sorted(excluded.items())))


def normalize_security_prices(
    rows: Iterable[Mapping[str, Any]],
    *,
    ticker_by_secid: Mapping[int, str],
    calendar: TradingCalendar,
    dataset_id: str = DATASET,
    provenance: Provenance = Provenance.OBSERVED,
) -> list[UnderlyingQuote]:
    """Security_Price -> the underlying at the official close (16:00 ET; early closes at their
    close). A negative close is the closing bid/ask average: kept as ``last`` with its sign
    removed only when the low/high fields carry the bid and ask (also negative)."""
    out = []
    for row in rows:
        secid = int(_col(row, "security_price", "secid"))
        und = ticker_by_secid.get(secid)
        d = _date(_col(row, "security_price", "date"))
        close = _num(_col(row, "security_price", "close"))
        if und is None or close is None or not calendar.is_session(d):
            continue
        ts = calendar.close_utc(d)
        lbl = "1559" if not calendar.is_early_close(d) else "early"
        sid = snapshot_id(SOURCE, dataset_id, und, d, lbl)
        bid = ask = None
        last: float | None = close
        if close < 0:
            lo, hi = (
                _num(_col(row, "security_price", "low")),
                _num(_col(row, "security_price", "high")),
            )
            last = None
            if lo is not None and hi is not None and lo < 0 and hi < 0:
                bid, ask = -lo, -hi
        out.append(
            UnderlyingQuote(
                dataset_id, provenance, sid, und, "quote", bid, ask, last, ts, ts, ts, d
            )
        )
    return out


def normalize_distributions(
    rows: Iterable[Mapping[str, Any]],
    *,
    ticker_by_secid: Mapping[int, str],
    calendar: TradingCalendar,
    dataset_id: str = DATASET,
    provenance: Provenance = Provenance.OBSERVED,
) -> tuple[list[DividendRow], list[str]]:
    """Distribution -> declared cash dividends.

    ``declare_date`` has no time of day, so the amount is treated as available from the open of
    the session AFTER the declaration date (conservative; no time is invented). Projected
    dividends (type ``%``: a yield, not a cash amount) are vendor estimates and are not turned
    into dividends; cancelled distributions are dropped with an issue; splits and other types
    are reported for the corporate-action table."""
    out: list[DividendRow] = []
    issues: list[str] = []
    for row in rows:
        secid = int(_col(row, "distribution", "secid"))
        und = ticker_by_secid.get(secid)
        if und is None:
            continue
        typ = str(_col(row, "distribution", "distr_type")).strip()
        ex = _date(_col(row, "distribution", "ex_date"))
        if str(_col(row, "distribution", "cancel_flag")).strip() == "1":
            issues.append(f"{und} {ex}: cancelled distribution dropped")
            continue
        if typ == "%":
            issues.append(f"{und} {ex}: projected dividend (vendor estimate) not ingested")
            continue
        if typ not in ("1", "5"):
            issues.append(f"{und} {ex}: distribution type {typ} -> corporate-action review")
            continue
        decl_raw = _col(row, "distribution", "declare_date")
        amount = _num(_col(row, "distribution", "amount"))
        if decl_raw is None or amount is None:
            issues.append(f"{und} {ex}: no declare date or amount; not ingested")
            continue
        decl = _date(decl_raw)
        avail = calendar.open_utc(calendar.next_session(decl))
        if not calendar.is_session(ex):
            issues.append(f"{und} {ex}: ex-date is not a session; not ingested")
            continue
        rd = _col(row, "distribution", "record_date")
        pd_ = _col(row, "distribution", "payment_date")
        out.append(
            DividendRow(
                dataset_id,
                provenance,
                f"{und}-{ex.isoformat()}-{typ}",
                und,
                "regular" if typ == "1" else "special",
                "declared",
                amount,
                str(_col(row, "distribution", "currency") or "USD"),
                ex,
                _date(rd) if rd else None,
                _date(pd_) if pd_ else None,
                None,
                avail,
                "OptionMetrics Distribution (declare_date; available next open)",
            )
        )
    return out, issues


def normalize_zero_curve(
    rows: Iterable[Mapping[str, Any]],
    *,
    calendar: TradingCalendar,
    rate_unit: str,
    dataset_id: str = DATASET,
    provenance: Provenance = Provenance.OBSERVED,
) -> list[RateRow]:
    """Zero_Curve (continuously compounded zero rates by days, ACT/365) -> rate rows.

    The manual does not state whether ``rate`` is a percent or a decimal, so the caller must
    pass ``rate_unit`` ("percent" or "decimal") after checking the sample; nothing is assumed.
    The curve is vendor-constructed (LIBOR and Eurodollar futures in the manual's description;
    its post-LIBOR construction was not documented in the version read). Availability: the
    next session's open after the curve date."""
    if rate_unit not in ("percent", "decimal"):
        raise ValueError("rate_unit must be 'percent' or 'decimal' (check the sample)")
    scale = 0.01 if rate_unit == "percent" else 1.0
    out = []
    for row in rows:
        d = _date(_col(row, "zero_curve", "date"))
        days = int(_col(row, "zero_curve", "days"))
        r = _num(_col(row, "zero_curve", "rate"))
        if r is None or days <= 0 or not calendar.is_session(d):
            continue
        out.append(
            RateRow(
                dataset_id,
                provenance,
                f"om_zero:{d.isoformat()}",
                d,
                days / 365.0,
                r,
                f"om_zero_cc_{rate_unit}",
                r * scale,
                calendar.open_utc(calendar.next_session(d)),
                "OptionMetrics Zero_Curve (vendor-constructed)",
            )
        )
    return out


_ANALYTICS: dict[str, tuple[str, str, str]] = {
    # dataset -> (kind, unit, method)
    "forward_price": (
        "forward_price",
        "price",
        "last close plus interest less projected dividends (manual v5.0)",
    ),
    "index_dividend": (
        "index_dividend_yield",
        "vendor units (unstated in manual)",
        "regression of call minus put on spot, strike, time (put-call parity)",
    ),
    "volatility_surface": (
        "volatility_surface_iv",
        "annualised volatility",
        "kernel smoothing in log days and call-equivalent delta, vega "
        "weights; options with vega < 0.5 excluded",
    ),
    "historical_volatility": (
        "historical_volatility",
        "annualised volatility",
        "close-to-close (vendor)",
    ),
}


def normalize_vendor_analytics(
    dataset: str,
    rows: Iterable[Mapping[str, Any]],
    *,
    ticker_by_secid: Mapping[int, str],
    calendar: TradingCalendar,
    dataset_id: str = DATASET,
    provenance: Provenance = Provenance.OBSERVED,
) -> list[VendorAnalyticRow]:
    """Vendor-calculated tables -> ``vendor_analytics`` rows (diagnostics, never ground truth).
    Available from the next session's open after their date (they are computed after close)."""
    kind, unit, method = _ANALYTICS[dataset]
    out = []
    for row in rows:
        und = ticker_by_secid.get(int(_col(row, dataset, "secid")))
        d = _date(_col(row, dataset, "date"))
        if und is None or not calendar.is_session(d):
            continue
        if dataset == "forward_price":
            key = (
                f"exp={_date(_col(row, dataset, 'expiration')).isoformat()};"
                f"am={int(_num(_col(row, dataset, 'am_settlement')) or 0)}"
            )
            val = _num(_col(row, dataset, "forward_price"))
        elif dataset == "index_dividend":
            key, val = "all", _num(_col(row, dataset, "rate"))
        elif dataset == "volatility_surface":
            key = (
                f"days={int(_col(row, dataset, 'days'))};delta={int(_col(row, dataset, 'delta'))}"
                f";cp={str(_col(row, dataset, 'cp_flag')).strip()}"
            )
            val = _num(_col(row, dataset, "impl_volatility"))
        else:
            key, val = (
                f"days={int(_col(row, dataset, 'days'))}",
                _num(_col(row, dataset, "volatility")),
            )
        if val is None:
            continue
        out.append(
            VendorAnalyticRow(
                dataset_id,
                provenance,
                CALC,
                kind,
                und,
                d,
                key,
                val,
                unit,
                method,
                calendar.open_utc(calendar.next_session(d)),
            )
        )
    return out


def secid_candidates(
    name_rows: Sequence[Mapping[str, Any]], tickers: Sequence[str]
) -> dict[str, list[dict[str, Any]]]:
    """Security_Name history rows grouped by requested ticker, for the user to confirm.

    A ticker can map to several secids over time (and a secid to several tickers): nothing is
    chosen automatically."""
    out: dict[str, list[dict[str, Any]]] = {t: [] for t in tickers}
    for r in name_rows:
        t = str(_col(r, "security_name", "ticker") or "").strip().upper()
        if t in out:
            out[t].append({k: r[v] for k, v in COLUMNS["security_name"].items() if v in r})
    return out
