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
    "TABLE_PATTERNS",
    "count_sql",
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
    """Every Security_Name history row for the tickers (the user confirms the secids)."""
    for t in tickers:
        if not re.match(r"^[A-Z.]{1,6}$", t):
            raise ValueError(f"refusing ticker {t!r}")
    lst = ", ".join(f"'{t}'" for t in tickers)
    return f"SELECT * FROM {_table(table)} WHERE ticker IN ({lst}) ORDER BY secid, effect_date"


_DATE_COL = {
    "option_price": "date", "option_info": None, "security_price": "date",
    "distribution": "ex_date", "zero_curve": "date", "forward_price": "date",
    "index_dividend": "date", "volatility_surface": "date", "historical_volatility": "date",
}  # fmt: skip


def pull_sql(dataset: str, table: str, *, secids: Sequence[int] | None, start: date, end: date,
             max_days_to_expiry: int | None = None,
             surface_days: Sequence[int] | None = None) -> str:  # fmt: skip
    """SELECT of the mapped columns for ``dataset`` between ``start`` and ``end``.

    Filters keep the pull to what the research uses: the confirmed secids, the date window,
    optionally a maximum time to expiry (options) and a subset of surface tenors."""
    where = []
    if secids is not None and dataset not in ("zero_curve",):
        where.append(f"secid IN ({_ints(secids)})")
    dcol = _DATE_COL[dataset]
    if dcol is not None:
        where.append(f"{dcol} BETWEEN '{_iso(start)}' AND '{_iso(end)}'")
    if dataset == "option_price" and max_days_to_expiry is not None:
        where.append(f"(exdate - date) <= {int(max_days_to_expiry)}")
    if dataset == "volatility_surface" and surface_days:
        where.append(f"days IN ({_ints(surface_days)})")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    return f"SELECT {_cols(dataset)} FROM {_table(table)}{clause}"


def count_sql(dataset: str, table: str, **kw: object) -> str:
    """Row count of the same selection (size the pull before running it)."""
    sel = pull_sql(dataset, table, **kw)  # type: ignore[arg-type]
    return "SELECT COUNT(*) AS n FROM (" + sel + ") AS sub"
