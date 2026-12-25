"""OptionMetrics IvyDB US (via WRDS) ingestion adapter (Phase 5 acquisition; file source).

Field semantics follow the **IvyDB US Reference Manual v5.0 (rev. 01/12/2021)**, read
2026-12-22 (a library-hosted copy). Column NAMES are checked against the user's WRDS account:

* 2026-12-22, the user's ``discover`` run (schema metadata only, no rows) showed ``opinfd`` has
  ``secid, div_convention, exercise_style, am_set_flag`` (no ``optionid``) and ``distrd`` uses
  ``record_date`` (not ``record_d``); both mappings are corrected here. Every other mapped name
  was present in the latest annual table of its dataset; earlier annual tables are checked by
  the corrected ``discover`` before anything is pulled (:func:`check_columns` on each table).

Conventions implemented (manual v5.0; section names in brackets):

* **Option_Info is security-level**: one row per ``secid`` holding the exercise style (``A`` /
  ``E``; anything else is refused), the dividend convention and ``am_set_flag``. It is joined
  to Option_Price on ``secid`` (many quotes to one info row); a secid with no row, or with
  several distinct rows, is excluded as missing / ambiguous. ``am_set_flag`` describes the
  security, not a series: SPX carries both AM (SPX) and PM (SPXW) series, so it is recorded and
  never used to classify a quote. Option_Info has no date: the style is today's classification,
  and it must also agree with the product table for the root (ETF options American, SPX/XSP
  European), so no historical style rests on the vendor field alone.
* **Settlement is per series**, from Option_Price ``am_settlement`` (1 = AM, 0 = PM; anything
  else, including null, is refused, never defaulted). It must be one of the root's listed
  settlements (``PRODUCTS[root].timings()``): SPX AM, SPXW PM, SPY PM, XSP AM or PM by series
  (XSP has been listed both ways; see the product table).
* **Root** comes from the OSI-style ``symbol``; its expiry, right and strike must agree with
  ``exdate``, ``cp_flag`` and ``strike_price`` (each disagreement is its own exclusion). This
  checks the strike scaling (``strike_price`` = strike x 1000 [Option_Price]) on every row.
* ``optionid`` (Option_Price) "can be used to track specific option contracts over time": it
  maps to our persistent ``contract_id``; a change of terms under one optionid is a new
  generation, not a new contract. A missing optionid, or two rows for one (optionid, date),
  excludes the rows.
* best bid / best offer are closing quotes taken at **15:59 ET from 2009-07-30**, 16:00 ET from
  2008-03-05 to 2009-07-29, "end of day" before [Option_Price]: ``quote_ts`` is that documented
  OBSERVATION time. Earlier dates and early-close sessions are refused (no time is invented).
* **Availability is not observation.** The vendor's end-of-day file is released after the close
  at an undocumented time, so every IvyDB row is available only from the **open of the next
  session** (``VENDOR_RELEASE``; ``AvailabilityPolicy("vendor_release")``). A 15:59 prediction
  origin therefore sees neither that day's 15:59 option quotes nor its 16:00 underlying close.
* **Vintage.** A WRDS download is today's corrected vintage: rows carry ``vintage_known=False``
  and the PIT view hides them unless a study opts in and is labelled accordingly.
* the underlying close is the official 16:00 ET close (one minute after the option quotes:
  Wallmeier, J. Futures Markets 44(5), 2024); a negative close is the bid/ask average on a day
  without a trade [Security_Price]; index secids are ``index_value`` rows;
* open interest is lagged one day after 2000-11-28 [Option_Price]: ``oi_date`` is the previous
  session, and the PIT bridge makes it available no earlier than the row itself;
* ``ss_flag`` 0 standard, 1 non-standard deliverable, ``E`` non-standard expiration (refused);
  any other value, including null, is refused. ``contract_size`` other than 100 marks the
  contract non-standard; a missing contract size is refused;
* ``-99.99`` is the documented missing-value code for implied volatility and Greeks; a negative
  bid or offer is refused rather than read as a code;
* Distribution: ``record_date``; ``seq_num`` distinguishes several distributions on one ex-date;
  ``approx_flag`` other than 0 / blank, non-USD currency, cancelled, projected (``%``) and
  non-cash types are not ingested (counted by reason).

Vendor-calculated quantities (implied volatility, Greeks, forward prices, index dividend
yields, the volatility surface, historical volatility, the zero curve's construction) are kept
distinguished: IV and delta stay in the diagnostic ``vendor_*`` columns of a quote, the rest
go to the ``vendor_analytics`` table, and the zero curve is labelled vendor-constructed.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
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
    Settlement,
    UnderlyingQuote,
    VendorAnalyticRow,
)

__all__ = [
    "COLUMNS",
    "COLUMNS_SHA256",
    "DATASET",
    "DECLARATION_REASONS",
    "MISSING",
    "DistributionBatch",
    "OptionIdMap",
    "OptionInfo",
    "OptionMetricsBatch",
    "check_columns",
    "normalize_distributions",
    "normalize_option_prices",
    "normalize_security_prices",
    "normalize_vendor_analytics",
    "normalize_zero_curve",
    "option_info_by_secid",
    "quote_time",
    "secid_candidates",
    "vendor_release",
]

DATASET = "wrds_optionmetrics_ivydb"
SOURCE = "optionmetrics"
MISSING = -99.99
CALC = "OptionMetrics"
VENDOR_POLICY = AvailabilityPolicy("vendor_release")
AVAILABILITY_ASSUMPTION = (
    "IvyDB rows available from the open of the session after their date (vendor end-of-day "
    "release time undocumented; conservative); values are today's corrected WRDS vintage"
)

#: canonical name -> WRDS column (see the module notes for what was checked and when)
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
    # security-level (no optionid, no date): checked against the user's WRDS account 2026-12-22
    "option_info": {
        "secid": "secid",
        "div_convention": "div_convention",
        "exercise_style": "exercise_style",
        "am_set_flag": "am_set_flag",
    },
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
    # checked against the user's WRDS account 2026-12-22 (record_date, not record_d)
    "distribution": {
        "secid": "secid",
        "record_date": "record_date",
        "seq_num": "seq_num",
        "ex_date": "ex_date",
        "amount": "amount",
        "adj_factor": "adj_factor",
        "declare_date": "declare_date",
        "payment_date": "payment_date",
        "distr_type": "distr_type",
        "frequency": "frequency",
        "currency": "currency",
        "approx_flag": "approx_flag",
        "cancel_flag": "cancel_flag",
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
#: fingerprint of the mapping: a discovery manifest is current only for this exact mapping
COLUMNS_SHA256 = hashlib.sha256(json.dumps(COLUMNS, sort_keys=True).encode()).hexdigest()

QUOTE_TIME_CHANGES = ((date(2008, 3, 5), time(16, 0)), (date(2009, 7, 30), time(15, 59)))


def check_columns(dataset: str, described: Iterable[str]) -> list[str]:
    """Expected columns missing from ``describe_table`` output (empty list: mapping usable)."""
    have = {c.lower() for c in described}
    return sorted(v for v in COLUMNS[dataset].values() if v not in have)


def quote_time(d: date) -> time:
    """The documented OBSERVATION time of the closing best bid/offer on ``d`` (manual v5.0)."""
    if d < QUOTE_TIME_CHANGES[0][0]:
        raise SchemaError(
            f"{d}: before 2008-03-05 IvyDB quotes are 'end of day' with no "
            "documented time; not ingested (no timestamp is invented)"
        )
    return QUOTE_TIME_CHANGES[0][1] if d < QUOTE_TIME_CHANGES[1][0] else QUOTE_TIME_CHANGES[1][1]


def vendor_release(calendar: TradingCalendar, d: date) -> datetime:
    """When an IvyDB row dated ``d`` is treated as available: the next session's open."""
    return calendar.open_utc(calendar.next_session(d))


def _num(x: Any) -> float | None:
    """A number, or None for null / NaN / the documented -99.99 code (IV and Greeks only)."""
    if x is None:
        return None
    v = float(x)
    if math.isnan(v) or v == MISSING:
        return None
    return v


def _plain(x: Any) -> float | None:
    """A number with no missing-value code (prices, sizes): null / NaN -> None."""
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def _flag(x: Any) -> str | None:
    """A one-character vendor flag as text ('0', '1', 'E', ...); None for null / NaN."""
    if x is None:
        return None
    if isinstance(x, float):
        if math.isnan(x):
            return None
        if x.is_integer():
            return str(int(x))
    if isinstance(x, int):
        return str(x)
    t = str(x).strip()
    return t or None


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


@dataclass(frozen=True)
class ParsedSymbol:
    root: str
    expiry: date
    right: str
    strike_x1000: int


def parse_symbol(symbol: str) -> ParsedSymbol:
    m = _SYMBOL.match(symbol or "")
    if not m:
        raise SchemaError("unrecognised IvyDB symbol")
    y, mo, d = int(m.group(2)[:2]), int(m.group(2)[2:4]), int(m.group(2)[4:])
    try:
        exp = date(2000 + y, mo, d)
    except ValueError as e:
        raise SchemaError("symbol carries an invalid date") from e
    return ParsedSymbol(m.group(1), exp, m.group(3), int(m.group(4)))


@dataclass(frozen=True)
class OptionInfo:
    """One Option_Info row (security-level)."""

    secid: int
    exercise_style: str | None  # raw vendor value; only "A" and "E" are accepted downstream
    div_convention: str | None
    am_set_flag: str | None  # security-level; recorded, never used to classify a series


def option_info_by_secid(
    rows: Iterable[Mapping[str, Any]], secids: Iterable[int]
) -> tuple[dict[int, OptionInfo], dict[str, int]]:
    """Option_Info rows -> one row per secid of the universe.

    Cardinality is checked rather than assumed: a universe secid with no row is reported as
    missing, one with two or more DISTINCT rows as ambiguous, and neither enters the mapping
    (exact duplicate rows collapse and are counted)."""
    want = {int(s) for s in secids}
    seen: dict[int, set[OptionInfo]] = {}
    counts: Counter[str] = Counter()
    for r in rows:
        sid = int(_col(r, "option_info", "secid"))
        if sid not in want:
            counts["option_info rows outside the universe"] += 1
            continue
        info = OptionInfo(
            sid,
            _flag(_col(r, "option_info", "exercise_style")),
            _flag(_col(r, "option_info", "div_convention")),
            _flag(_col(r, "option_info", "am_set_flag")),
        )
        if sid in seen and info in seen[sid]:
            counts["option_info exact duplicate rows"] += 1
        seen.setdefault(sid, set()).add(info)
    out: dict[int, OptionInfo] = {}
    for sid in sorted(want):
        got = seen.get(sid, set())
        if not got:
            counts["option_info missing for a universe secid"] += 1
        elif len(got) > 1:
            counts["option_info ambiguous for a universe secid"] += 1
        else:
            out[sid] = next(iter(got))
    return out, dict(sorted(counts.items()))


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
    #: row-level messages (may carry identifiers: LOCAL diagnostics only, never shared)
    issues: list[str]
    #: aggregate counts by reason (shareable)
    excluded: dict[str, int]
    #: aggregate counts of accepted quotes by category (shareable)
    stats: dict[str, int] = field(default_factory=dict)


def normalize_option_prices(
    rows: Iterable[Mapping[str, Any]],
    *,
    ticker_by_secid: Mapping[int, str],
    info_by_secid: Mapping[int, OptionInfo],
    calendar: TradingCalendar,
    registry: ContractRegistry,
    idmap: OptionIdMap,
    dataset_id: str = DATASET,
    provenance: Provenance = Provenance.OBSERVED,
    early_close: str = "exclude",
) -> OptionMetricsBatch:
    """Option_Price rows -> quotes. Rows are excluded (counted by reason) rather than repaired,
    and no field is defaulted: an unknown or contradictory value is an exclusion."""
    if early_close not in ("exclude",):
        raise ValueError("only early_close='exclude' is supported (no undocumented times)")
    rows = list(rows)
    quotes: list[OptionQuote] = []
    issues: list[str] = []
    excluded: Counter[str] = Counter()
    stats: Counter[str] = Counter()
    keys: Counter[tuple[Any, Any]] = Counter(
        (r.get(COLUMNS["option_price"]["optionid"]), r.get(COLUMNS["option_price"]["date"]))
        for r in rows
    )

    for row in rows:
        reason, q = _one_option(
            row, keys, ticker_by_secid, info_by_secid, calendar, registry, idmap,
            dataset_id, provenance, issues,
        )  # fmt: skip
        if q is None:
            excluded[reason] += 1
            continue
        quotes.append(q)
        ind = _flag(row.get(COLUMNS["option_price"]["expiry_indicator"])) or "blank"
        stats[f"{q.underlying}/{q.root}/{q.settle_timing}/{q.exercise.value}"] += 1
        stats[f"expiry_indicator:{q.root}:{ind}"] += 1
    return OptionMetricsBatch(quotes, issues, dict(sorted(excluded.items())), dict(stats))


def _one_option(
    row: Mapping[str, Any],
    keys: Counter[tuple[Any, Any]],
    ticker_by_secid: Mapping[int, str],
    info_by_secid: Mapping[int, OptionInfo],
    calendar: TradingCalendar,
    registry: ContractRegistry,
    idmap: OptionIdMap,
    dataset_id: str,
    provenance: Provenance,
    issues: list[str],
) -> tuple[str, OptionQuote | None]:
    c = "option_price"
    d = _date(_col(row, c, "date"))
    secid = int(_col(row, c, "secid"))
    und = ticker_by_secid.get(secid)
    if und is None:
        return "secid not in the confirmed universe", None
    try:
        qt = quote_time(d)
    except SchemaError:
        return "before 2008-03-05 (no documented quote time)", None
    if not calendar.is_session(d):
        return "date is not a session", None
    if calendar.is_early_close(d):
        return "early-close session (quote time undocumented)", None
    oid_raw = _col(row, c, "optionid")
    if _plain(oid_raw) is None:
        return "optionid missing", None
    optionid = int(oid_raw)
    if keys[(oid_raw, _col(row, c, "date"))] > 1:
        return "duplicate (optionid, date) rows", None
    info = info_by_secid.get(secid)
    if info is None:
        return "no unambiguous Option_Info row for the secid", None
    if info.exercise_style not in ("A", "E"):
        return "exercise style unknown in Option_Info", None
    ss = _flag(_col(row, c, "ss_flag"))
    if ss not in ("0", "1", "E"):
        return "ss_flag missing or unrecognised", None
    if ss == "E":
        return "ss_flag=E (non-standard expiration, vendor data error)", None
    try:
        sym = parse_symbol(str(_col(row, c, "symbol")))
    except SchemaError:
        return "unparseable symbol", None
    root = sym.root
    if root not in PRODUCTS:
        return f"root {root} not in the product table", None
    prod = PRODUCTS[root]
    if prod.underlying != und:
        return "root does not belong to the secid's underlying", None
    if (info.exercise_style == "A") != (prod.exercise is Exercise.AMERICAN):
        return "exercise style contradicts the product table", None
    am = _flag(_col(row, c, "am_settlement"))
    if am not in ("0", "1"):
        return "am_settlement missing or unrecognised", None
    timing = "AM" if am == "1" else "PM"
    if timing not in prod.timings():
        issues.append(f"{root} optionid {optionid}: vendor am_settlement={am} vs {prod.timings()}")
        return "AM/PM settlement contradicts the product table", None
    cp = _flag(_col(row, c, "cp_flag"))
    if cp not in ("C", "P"):
        return "cp_flag unrecognised", None
    if cp != sym.right:
        return "symbol right differs from cp_flag", None
    k_raw = _plain(_col(row, c, "strike_price"))
    if k_raw is None or k_raw <= 0:
        return "strike missing or non-positive", None
    if round(k_raw) != sym.strike_x1000:
        return "symbol strike differs from strike_price (x1000 convention)", None
    exp = _date(_col(row, c, "exdate"))
    if sym.expiry != exp:
        return "symbol expiry differs from exdate", None
    if exp < d:
        return "exdate before the quote date", None
    if exp.weekday() == 5:
        issues.append(f"{root} {exp}: Saturday expiration mapped to the preceding session")
        exp = calendar.previous_session(exp)
    size = _plain(_col(row, c, "contract_size"))
    if size is None or size <= 0:
        return "contract_size missing or non-positive", None
    bid, ask = _plain(_col(row, c, "best_bid")), _plain(_col(row, c, "best_offer"))
    if (bid is not None and bid < 0) or (ask is not None and ask < 0):
        return "negative best_bid or best_offer", None
    vol, oi = _plain(_col(row, c, "volume")), _plain(_col(row, c, "open_interest"))
    if (vol is not None and vol < 0) or (oi is not None and oi < 0):
        return "negative volume or open interest", None
    deliverable = None
    if ss == "1" or size != 100.0:
        what = prod.underlying if prod.settlement is Settlement.PHYSICAL else "cash"
        deliverable = f"{size:g} {what} (non-standard, ss_flag={ss})"
    qts = datetime.combine(d, qt, tzinfo=NEW_YORK).astimezone(UTC)
    raw = RawSnapshot(SOURCE, und, qts, qts, (), d, label=qt.strftime("%H%M"))
    right = Right(cp)
    strike = k_raw / 1000.0
    try:
        terms = product_terms(
            root, exp, right, strike, deliverable=deliverable, settle_timing=timing
        )
        cid = idmap.resolve(optionid, terms, d, registry, issues)
        q = build_quote(
            raw=raw,
            dataset_id=dataset_id,
            provenance=provenance,
            registry=registry,
            policy=VENDOR_POLICY,
            root=root,
            expiry=exp,
            right=right,
            strike=strike,
            vendor_symbol=None,
            bid=bid,
            ask=ask,
            bid_size=None,
            ask_size=None,
            last=None,
            volume=None if vol is None else round(vol),
            open_interest=None if oi is None else round(oi),
            oi_date=calendar.previous_session(d),
            vendor_iv=_num(_col(row, c, "impl_volatility")),
            vendor_delta=_num(_col(row, c, "delta")),
            quote_ts=qts,
            deliverable=deliverable,
            contract_id=cid,
            settle_timing=timing,
            published_ts=vendor_release(calendar, d),
            vintage_known=False,
        )
    except SchemaError as e:
        issues.append(f"optionid {optionid} on {d}: {e}")
        return "schema error", None
    return "", q


def _is_index(underlying: str) -> bool:
    return any(
        p.underlying == underlying and p.settlement is Settlement.CASH for p in PRODUCTS.values()
    )


def normalize_security_prices(
    rows: Iterable[Mapping[str, Any]],
    *,
    ticker_by_secid: Mapping[int, str],
    calendar: TradingCalendar,
    dataset_id: str = DATASET,
    provenance: Provenance = Provenance.OBSERVED,
) -> list[UnderlyingQuote]:
    """Security_Price -> the underlying at the official close (16:00 ET; early closes at their
    close), available from the next open (vendor release), corrected vintage. A negative close
    is the closing bid/ask average: kept as bid/ask only when low/high carry them (negative)."""
    out = []
    for row in rows:
        secid = int(_col(row, "security_price", "secid"))
        und = ticker_by_secid.get(secid)
        d = _date(_col(row, "security_price", "date"))
        close = _plain(_col(row, "security_price", "close"))
        if und is None or close is None or not calendar.is_session(d):
            continue
        ts = calendar.close_utc(d)
        sid = snapshot_id(SOURCE, dataset_id, und, d, "close")
        bid = ask = None
        last: float | None = close
        if close < 0:
            lo, hi = (
                _plain(_col(row, "security_price", "low")),
                _plain(_col(row, "security_price", "high")),
            )
            last = None
            if lo is not None and hi is not None and lo < 0 and hi < 0:
                bid, ask = -lo, -hi
        kind = "index_value" if _is_index(und) else "quote"
        out.append(
            UnderlyingQuote(
                dataset_id,
                provenance,
                sid,
                und,
                kind,
                bid,
                ask,
                last,
                ts,
                vendor_release(calendar, d),
                ts,
                d,
                vintage_known=False,
            )
        )
    return out


@dataclass
class DistributionBatch:
    dividends: list[DividendRow]
    issues: list[str]  # LOCAL diagnostics (carry dates and tickers)
    excluded: dict[str, int]  # shareable counts by reason
    #: shareable counts of rows KEPT with a noted condition, by reason
    flagged: dict[str, int] = field(default_factory=dict)
    #: shareable exclusion counts per underlying and reason
    excluded_by_underlying: dict[str, dict[str, int]] = field(default_factory=dict)
    #: LOCAL: (underlying, ex-date, amount or None, reason) of each excluded row with an ex-date
    excluded_rows: list[tuple[str, date, float | None, str]] = field(default_factory=list)


#: a declaration this long before its ex-date is not a plausible declaration of that dividend
#: (quarterly ETF dividends are declared days to weeks ahead); it is treated as missing
MAX_DECLARATION_LEAD_DAYS = 366
_NO_DECLARATION = "no declare date or amount"
_BAD_DECLARATION = "declaration date invalid (placeholder or outside the calendar range)"
_EARLY_DECLARATION = (
    f"declaration date implausible (more than {MAX_DECLARATION_LEAD_DAYS} days before the ex-date)"
)
#: the exclusion reasons that mean "no usable declaration date"
DECLARATION_REASONS = frozenset({_NO_DECLARATION, _BAD_DECLARATION, _EARLY_DECLARATION})


def _in_calendar(x: Any, calendar: TradingCalendar) -> date | None:
    """The date of a vendor date field, or None when it is outside the calendar's range: the
    IvyDB manual documents no missing-date value, and a placeholder such as 1900-01-01 is not
    a date of the period (it would crash the calendar or, worse, make data public too early)."""
    d = _date(x)
    return d if calendar.start <= d <= calendar.end else None


def normalize_distributions(
    rows: Iterable[Mapping[str, Any]],
    *,
    ticker_by_secid: Mapping[int, str],
    calendar: TradingCalendar,
    dataset_id: str = DATASET,
    provenance: Provenance = Provenance.OBSERVED,
) -> DistributionBatch:
    """Distribution -> declared cash dividends.

    ``declare_date`` has no time of day, so an amount is available from the open of the
    session AFTER the declaration date (conservative; no time is invented). The manual gives
    the declaration date "if available" and documents no missing-date value. A declaration
    date outside the calendar range (a placeholder such as 1900-01-01) or more than
    ``MAX_DECLARATION_LEAD_DAYS`` before the ex-date is treated as MISSING, so the row is
    excluded and counted, never given another date: an early placeholder would otherwise make
    the amount public too early (lookahead). A declaration after the ex-date is kept, public
    only after it, and counted in ``flagged``. Out-of-range record or payment dates (recorded
    only) become unknown and are counted; an out-of-range ex-date excludes the row.
    Projected (``%``) dividends are vendor estimates, not dividends; cancelled ones, non-USD
    amounts, rows with an ``approx_flag`` set (meaning not confirmed in the manual read) and
    non-cash types are not ingested. ``seq_num`` keeps distributions on one ex-date apart."""
    out: list[DividendRow] = []
    issues: list[str] = []
    excluded: Counter[str] = Counter()
    flagged: Counter[str] = Counter()
    by_und: dict[str, Counter[str]] = {}
    c = "distribution"

    dropped: list[tuple[str, date, float | None, str]] = []

    def drop(und: str, reason: str, note: str | None = None, ex_: date | None = None,
             amount_: float | None = None) -> None:  # fmt: skip
        excluded[reason] += 1
        by_und.setdefault(und, Counter())[reason] += 1
        if note:
            issues.append(note)
        if ex_ is not None:
            dropped.append((und, ex_, amount_, reason))

    for row in rows:
        und = ticker_by_secid.get(int(_col(row, c, "secid")))
        if und is None:
            excluded["secid not in the confirmed universe"] += 1
            continue
        typ = _flag(_col(row, c, "distr_type")) or ""
        ex_raw = _col(row, c, "ex_date")
        ex_ok = _in_calendar(ex_raw, calendar) if ex_raw is not None else None
        if ex_ok is None:
            drop(und, "ex-date missing or outside the calendar range",
                 f"{und}: ex-date {ex_raw!r} missing or outside the calendar range")  # fmt: skip
            continue
        ex = ex_ok
        if _flag(_col(row, c, "cancel_flag")) not in (None, "0"):
            drop(und, "cancelled", f"{und} {ex}: cancelled distribution dropped")
            continue
        if typ == "%":
            drop(und, "projected (vendor estimate)")
            continue
        if typ not in ("1", "5"):
            drop(und, f"distribution type {typ or 'blank'} (corporate-action review)",
                 f"{und} {ex}: distribution type {typ} -> corporate-action review")  # fmt: skip
            continue
        if _flag(_col(row, c, "approx_flag")) not in (None, "0"):
            drop(und, "approx_flag set (meaning unconfirmed)")
            continue
        cur = _flag(_col(row, c, "currency")) or ""
        if cur != "USD":
            drop(und, "currency not USD")
            continue
        decl_raw = _col(row, c, "declare_date")
        amount = _plain(_col(row, c, "amount"))
        if decl_raw is None or amount is None or amount < 0:
            drop(und, _NO_DECLARATION, f"{und} {ex}: declare_date {decl_raw!r}, amount {amount!r}"
                 " -> excluded", ex, amount)  # fmt: skip
            continue
        decl = _in_calendar(decl_raw, calendar)
        if decl is None:  # never replaced by another date: the amount's publication is unknown
            drop(und, _BAD_DECLARATION, f"{und} {ex}: declare_date {decl_raw!r}, amount {amount}"
                 " -> excluded", ex, amount)  # fmt: skip
            continue
        if (ex - decl).days > MAX_DECLARATION_LEAD_DAYS:
            drop(und, _EARLY_DECLARATION, f"{und} {ex}: declare_date {decl}, amount {amount}"
                 " -> excluded", ex, amount)  # fmt: skip
            continue
        if not calendar.is_session(ex):
            drop(und, "ex-date is not a session")
            continue
        if decl > ex:  # kept: public only from the session after the (late) declaration
            flagged["declaration after the ex-date (kept; public after the declaration)"] += 1
        seq = _flag(_col(row, c, "seq_num")) or "0"
        rd, pd_ = (_col(row, c, k) for k in ("record_date", "payment_date"))
        for k, v in (("record", rd), ("payment", pd_)):
            if v is not None and _in_calendar(v, calendar) is None:
                flagged[f"{k} date placeholder or outside the calendar range (set unknown)"] += 1
        rd = rd if rd is not None and _in_calendar(rd, calendar) else None
        pd_ = pd_ if pd_ is not None and _in_calendar(pd_, calendar) else None
        out.append(
            DividendRow(
                dataset_id,
                provenance,
                f"{und}-{ex.isoformat()}-{typ}-{seq}",
                und,
                "regular" if typ == "1" else "special",
                "declared",
                amount,
                cur,
                ex,
                _date(rd) if rd else None,
                _date(pd_) if pd_ else None,
                None,
                calendar.open_utc(calendar.next_session(decl)),
                "OptionMetrics Distribution (declare_date; available next open)",
                vintage_known=False,
            )
        )
    return DistributionBatch(
        out,
        issues,
        dict(sorted(excluded.items())),
        dict(sorted(flagged.items())),
        {u: dict(sorted(v.items())) for u, v in sorted(by_und.items())},
        dropped,
    )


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
    The curve is vendor-constructed. Available from the next session's open."""
    if rate_unit not in ("percent", "decimal"):
        raise ValueError("rate_unit must be 'percent' or 'decimal' (check the sample)")
    scale = 0.01 if rate_unit == "percent" else 1.0
    out = []
    for row in rows:
        d = _date(_col(row, "zero_curve", "date"))
        days = int(_col(row, "zero_curve", "days"))
        r = _plain(_col(row, "zero_curve", "rate"))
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
                vendor_release(calendar, d),
                "OptionMetrics Zero_Curve (vendor-constructed)",
                vintage_known=False,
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
    Available from the next session's open after their date; corrected vintage."""
    kind, unit, method = _ANALYTICS[dataset]
    out = []
    for row in rows:
        und = ticker_by_secid.get(int(_col(row, dataset, "secid")))
        d = _date(_col(row, dataset, "date"))
        if und is None or not calendar.is_session(d):
            continue
        if dataset == "forward_price":
            am = _flag(_col(row, dataset, "am_settlement"))
            key = (
                f"exp={_date(_col(row, dataset, 'expiration')).isoformat()};"
                f"am={am if am in ('0', '1') else '?'}"
            )
            val = _plain(_col(row, dataset, "forward_price"))
        elif dataset == "index_dividend":
            key, val = "all", _plain(_col(row, dataset, "rate"))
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
                vendor_release(calendar, d),
                vintage_known=False,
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
