"""SQL for pulling the OptionMetrics IvyDB US subset from WRDS (run on the user's machine).

Pure functions: they build query strings and are unit-tested offline. Nothing here connects to
WRDS. Values are validated (integers, ISO dates, table names from the discovered list) before
being written into SQL, so the strings cannot carry anything but what was validated.

Table names are discovered, not assumed: :func:`match_tables` maps the names
``list_tables("optionm")`` returns on the user's account to the datasets below, using
patterns for WRDS's usual naming (yearly option-price tables such as ``opprcd2023``). The
mapping is written to a file the user can inspect and correct before anything is pulled.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import date

from amopt.data.adapters.optionmetrics import COLUMNS

__all__ = [
    "QUERY_SCOPE",
    "TABLE_PATTERNS",
    "count_sql",
    "coverage_sql",
    "match_tables",
    "pull_sql",
    "secid_sql",
]

#: dataset -> regex over optionm table names; a ``(?P<year>...)`` group marks yearly tables
TABLE_PATTERNS: dict[str, str] = {
    "option_price": r"^opprcd(?P<year>\d{4})$",
    "option_info": r"^opinfd$",
    "security_name": r"^secnmd$",
    "security_price": r"^secprd(?P<year>\d{4})?$",
    "distribution": r"^distrd$",
    "zero_curve": r"^zerocd$",
    "forward_price": r"^fwdprd(?P<year>\d{4})?$",
    "index_dividend": r"^idxdvd$",
    "volatility_surface": r"^vsurfd(?P<year>\d{4})$",
    "historical_volatility": r"^hvold(?P<year>\d{4})?$",
}

_IDENT = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


def match_tables(names: Iterable[str]) -> dict[str, dict[str, str]]:
    """dataset -> {year or "all": table}. Datasets with no match are present with ``{}``."""
    out: dict[str, dict[str, str]] = {d: {} for d in TABLE_PATTERNS}
    for n in sorted(names):
        for d, pat in TABLE_PATTERNS.items():
            m = re.match(pat, n)
            if m:
                year = m.groupdict().get("year") or "all"
                out[d][year] = n
    return out


def _table(name: str) -> str:
    if not _IDENT.match(name):
        raise ValueError(f"refusing table name {name!r}")
    return f"optionm.{name}"


def _ints(xs: Sequence[int]) -> str:
    vals = [int(x) for x in xs]
    if not vals:
        raise ValueError("an empty id list")
    return ", ".join(str(v) for v in vals)


def _iso(d: date) -> str:
    if not isinstance(d, date):
        raise TypeError("dates must be datetime.date")
    return d.isoformat()


def _cols(dataset: str) -> str:
    return ", ".join(sorted(set(COLUMNS[dataset].values())))


def secid_sql(table: str, tickers: Sequence[str]) -> str:
    """Security_Name history rows for the tickers, mapped columns only (the user confirms the
    secids). Undated name history, filtered by ticker: the lookup cannot filter by secid
    because finding the secid is its purpose."""
    for t in tickers:
        if not re.match(r"^[A-Z.]{1,6}$", t):
            raise ValueError(f"refusing ticker {t!r}")
    lst = ", ".join(f"'{t}'" for t in tickers)
    return (
        f"SELECT {_cols('security_name')} FROM {_table(table)} WHERE ticker IN ({lst}) "
        "ORDER BY secid, effect_date"
    )


_DATE_COL = {
    "option_price": "date", "option_info": None, "security_name": None, "security_price": "date",
    "distribution": "ex_date", "zero_curve": "date", "forward_price": "date",
    "index_dividend": "date", "volatility_surface": "date", "historical_volatility": "date",
}  # fmt: skip

#: why each dataset's query is scoped the way it is (documented in docs/phase5/optionmetrics.md)
QUERY_SCOPE: dict[str, str] = {
    "option_price": "confirmed secids; date window; days to expiry <= max_dte; mapped columns",
    "option_info": (
        "confirmed secids; mapped columns. Undated security-level metadata: there is no date "
        "to filter on, and every quote of a secid joins to its one row"
    ),
    "security_name": (
        "confirmed secids; mapped columns. Undated name history: the whole history of the "
        "chosen secids is needed to check that the ticker held over the research window"
    ),
    "security_price": "confirmed secids; date window; mapped columns",
    "distribution": (
        "confirmed secids; ex_date window extended back by the dividend look-back, so amounts "
        "declared before the window are known; mapped columns"
    ),
    "zero_curve": "date window; mapped columns. Market-wide: the table has no secid",
    "forward_price": "confirmed secids; date window; mapped columns",
    "index_dividend": "confirmed secids; date window; mapped columns",
    "volatility_surface": "confirmed secids; date window; tenors in surface_days; mapped columns",
    "historical_volatility": "confirmed secids; date window; mapped columns",
}


def pull_sql(dataset: str, table: str, *, secids: Sequence[int] | None,
             start: date | None = None, end: date | None = None,
             max_days_to_expiry: int | None = None,
             surface_days: Sequence[int] | None = None) -> str:  # fmt: skip
    """SELECT of the mapped columns for ``dataset``.

    Every query is filtered: by the confirmed secids (all datasets except the market-wide zero
    curve, where a secid list is refused), by the date window (all dated datasets; refused
    without one) and by the dataset's own limits. ``option_info`` and ``security_name`` are
    undated and are filtered by secid only (see :data:`QUERY_SCOPE`)."""
    where = []
    if dataset == "zero_curve":
        if secids is not None:
            raise ValueError("the zero curve has no secid: pass secids=None")
    else:
        if secids is None:
            raise ValueError(f"{dataset}: a secid filter is required")
        where.append(f"secid IN ({_ints(secids)})")
    dcol = _DATE_COL[dataset]
    if dcol is not None:
        if start is None or end is None or start > end:
            raise ValueError(f"{dataset}: a date window start <= end is required")
        where.append(f"{dcol} BETWEEN '{_iso(start)}' AND '{_iso(end)}'")
    elif start is not None or end is not None:
        raise ValueError(f"{dataset} is undated: no date window applies")
    if dataset == "option_price":
        if max_days_to_expiry is None:
            raise ValueError("option_price: max_days_to_expiry is required")
        where.append(f"(exdate - date) <= {int(max_days_to_expiry)}")
    if dataset == "volatility_surface":
        if not surface_days:
            raise ValueError("volatility_surface: surface_days are required")
        where.append(f"days IN ({_ints(surface_days)})")
    return f"SELECT {_cols(dataset)} FROM {_table(table)} WHERE " + " AND ".join(where)


def coverage_sql(table: str, secids: Sequence[int], start: date, end: date) -> str:
    """Option-price rows and first/last date per secid (instrument-specific coverage)."""
    return (
        f"SELECT secid, COUNT(*) AS n, MIN(date) AS first_date, MAX(date) AS last_date "
        f"FROM {_table(table)} WHERE secid IN ({_ints(secids)}) "
        f"AND date BETWEEN '{_iso(start)}' AND '{_iso(end)}' GROUP BY secid"
    )


def count_sql(dataset: str, table: str, **kw: object) -> str:
    """Row count of the same selection (size the pull before running it)."""
    sel = pull_sql(dataset, table, **kw)  # type: ignore[arg-type]
    return "SELECT COUNT(*) AS n FROM (" + sel + ") AS sub"
