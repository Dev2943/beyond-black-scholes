"""Pull the OptionMetrics IvyDB US research subset from WRDS, on YOUR machine.

    uv run --with wrds python scripts/wrds/optionmetrics_pull.py <step> [options]

Steps, in order (each writes under data/wrds/, which git ignores; nothing here is committed):

  discover   list optionm tables, map them to datasets, describe their columns, and check
             them against the adapter's expected names (stops if any is missing)
  secids     print every Security_Name row for SPY, SPX, XSP (QQQ, IWM with --later) so you
             can confirm the secids; write your choice to data/wrds/secids.json yourself
  estimate   row counts per year for the full 2015-2025 request, before pulling anything
  sample     pull one week (default 2023-03-13..2023-03-17) for the confirmed secids
  validate   normalize the sample with the Phase 4 adapter, screen it, and write a coverage
             and convention report (data/wrds/reports/)
  full       pull year by year; refuses unless data/wrds/APPROVED_FULL exists (you create it
             after reading the sample report and confirming the licence terms)

Credentials: the wrds package asks for your password interactively and can store it in your
own ~/.pgpass. This script never reads, prints or stores a password, and never asks for one.
Set WRDS_USERNAME in your shell to skip the username prompt.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.data.adapters.optionmetrics import COLUMNS, check_columns  # noqa: E402
from amopt.data.adapters.optionmetrics_sql import (  # noqa: E402
    count_sql,
    match_tables,
    pull_sql,
    secid_sql,
)

OUT = ROOT / "data" / "wrds"
PRIMARY = ["SPY", "SPX", "XSP"]
LATER = ["QQQ", "IWM"]
YEARS = range(2015, 2026)
MAX_DTE = 730  # days to expiry kept (two years covers every surface tenor studied)
SURFACE_DAYS = [30, 91, 182, 365]


def _connect() -> Any:
    try:
        import wrds  # type: ignore[import-not-found]
    except ImportError:
        sys.exit(
            "install on demand: uv run --with wrds python scripts/wrds/optionmetrics_pull.py ..."
        )
    return wrds.Connection(wrds_username=os.environ.get("WRDS_USERNAME"))


def _tables() -> dict[str, dict[str, str]]:
    p = OUT / "tables.json"
    if not p.exists():
        sys.exit("run `discover` first")
    return json.loads(p.read_text())


def _secids() -> dict[str, int]:
    p = OUT / "secids.json"
    if not p.exists():
        sys.exit('create data/wrds/secids.json yourself after `secids`, e.g. {"SPY": 0, ...}')
    return {k: int(v) for k, v in json.loads(p.read_text()).items()}


def _year_table(tables: dict[str, dict[str, str]], ds: str, year: int) -> str | None:
    t = tables[ds]
    return t.get(str(year)) or t.get("all")


def discover(db: Any) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    names = db.list_tables(library="optionm")
    tables = match_tables(names)
    (OUT / "tables.json").write_text(json.dumps(tables, indent=2, sort_keys=True))
    problems = []
    described: dict[str, list[str]] = {}
    for ds, by_year in tables.items():
        if not by_year:
            problems.append(f"{ds}: no table matched (edit data/wrds/tables.json by hand)")
            continue
        sample_table = by_year[sorted(by_year)[-1]]
        cols = list(db.describe_table(library="optionm", table=sample_table)["name"])
        described[ds] = cols
        missing = check_columns(ds, cols)
        if missing:
            problems.append(f"{ds} ({sample_table}): missing {missing}; available {cols}")
    (OUT / "described_columns.json").write_text(json.dumps(described, indent=2, sort_keys=True))
    years = sorted(int(y) for y in tables["option_price"] if y != "all")
    print(f"option_price years on this account: {years[:1]}..{years[-1:]}")
    if problems:
        print("STOP: the adapter's column mapping does not match WRDS:\n  " + "\n  ".join(problems))
        sys.exit(2)
    print("column mapping matches; next: secids")


def secids(db: Any, later: bool) -> None:
    tables = _tables()
    t = tables["security_name"]["all"]
    df = db.raw_sql(secid_sql(t, PRIMARY + (LATER if later else [])))
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "secid_candidates.csv", index=False)
    print(df.to_string())
    print("\nConfirm one secid per ticker (issuer, cusip, dates); write data/wrds/secids.json")


def estimate(db: Any) -> None:
    tables, ids = _tables(), _secids()
    rows = []
    for y in YEARS:
        t = _year_table(tables, "option_price", y)
        if t is None:
            rows.append((y, None))
            continue
        n = db.raw_sql(
            count_sql(
                "option_price",
                t,
                secids=list(ids.values()),
                start=date(y, 1, 1),
                end=date(y, 12, 31),
                max_days_to_expiry=MAX_DTE,
            )
        )["n"].iloc[0]
        rows.append((y, int(n)))
    total = sum(n for _, n in rows if n)
    for y, n in rows:
        print(f"{y}: {n if n is not None else 'no table'} option rows")
    print(f"total {total:,} rows (~{total * 150 / 1e9:.1f} GB as raw rows, far less as Parquet)")


def _pull(db: Any, ds: str, table: str, ids: list[int], start: date, end: date, dest: Path) -> int:
    sql = pull_sql(
        ds,
        table,
        secids=ids,
        start=start,
        end=end,
        max_days_to_expiry=MAX_DTE if ds == "option_price" else None,
        surface_days=SURFACE_DAYS if ds == "volatility_surface" else None,
    )
    df = db.raw_sql(
        sql,
        date_cols=[
            c for c in ("date", "exdate", "ex_date", "expiration") if c in COLUMNS[ds].values()
        ],
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(dest, index=False)
    return len(df)


DATASETS = [
    "option_price",
    "security_price",
    "distribution",
    "zero_curve",
    "forward_price",
    "index_dividend",
    "volatility_surface",
    "historical_volatility",
]


def sample(db: Any, start: date, end: date) -> None:
    tables, ids = _tables(), list(_secids().values())
    for ds in DATASETS:
        t = _year_table(tables, ds, start.year)
        if t is None:
            print(f"{ds}: no table for {start.year}")
            continue
        s = date(start.year - 2, 1, 1) if ds == "distribution" else start
        n = _pull(db, ds, t, ids, s, end, OUT / "sample" / f"{ds}.parquet")
        print(f"{ds}: {n} rows from {t}")
    t = tables["option_info"]["all"]
    df = db.raw_sql(
        f"SELECT {', '.join(sorted(COLUMNS['option_info'].values()))} "
        f"FROM optionm.{t} WHERE secid IN ({', '.join(map(str, ids))})"
    )
    df.to_parquet(OUT / "sample" / "option_info.parquet", index=False)
    print(f"option_info: {len(df)} rows")


def full(db: Any) -> None:
    if not (OUT / "APPROVED_FULL").exists():
        sys.exit("refusing: create data/wrds/APPROVED_FULL after reviewing the sample report")
    tables, ids = _tables(), list(_secids().values())
    for y in YEARS:
        for ds in DATASETS:
            t = _year_table(tables, ds, y)
            dest = OUT / "raw" / ds / f"{y}.parquet"
            if t is None or dest.exists():
                continue
            n = _pull(db, ds, t, ids, date(y, 1, 1), date(y, 12, 31), dest)
            print(f"{y} {ds}: {n} rows")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "step", choices=["discover", "secids", "estimate", "sample", "validate", "full"]
    )
    ap.add_argument("--later", action="store_true", help="include QQQ and IWM in secids")
    ap.add_argument("--start", type=date.fromisoformat, default=date(2023, 3, 13))
    ap.add_argument("--end", type=date.fromisoformat, default=date(2023, 3, 17))
    ap.add_argument("--zero-unit", choices=["percent", "decimal"])
    a = ap.parse_args()
    if a.step == "validate":
        from validate_sample import validate  # same folder; no WRDS connection needed

        validate(OUT, _secids(), a.zero_unit)
        return
    db = _connect()
    try:
        {
            "discover": lambda: discover(db),
            "secids": lambda: secids(db, a.later),
            "estimate": lambda: estimate(db),
            "sample": lambda: sample(db, a.start, a.end),
            "full": lambda: full(db),
        }[a.step]()
    finally:
        db.close()


if __name__ == "__main__":
    main()
