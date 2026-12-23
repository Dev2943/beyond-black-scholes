"""Reproduce the client-behaviour measurements of docs/data/wrds-pipeline.md section 1.

Needs a scratch environment with the WRDS client and a throwaway local PostgreSQL (no WRDS
account, no licensed data; Python 3.12 for the pgserver wheels):

    uv venv -p 3.12 /tmp/pgenv
    VIRTUAL_ENV=/tmp/pgenv uv pip install wrds==3.5.0 pgserver pyarrow scipy \\
        "exchange_calendars>=4.6,<5"
    /tmp/pgenv/bin/python scripts/wrds/check_streaming.py setup
    for m in raw_sql_default raw_sql_iter stream_engine; do
        /tmp/pgenv/bin/python scripts/wrds/check_streaming.py $m; done

Each mode runs in its own process so that its peak resident memory is its own.
"""

from __future__ import annotations

import importlib.util
import resource
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA = Path("/tmp/amopt-pgcheck")
ROWS = 2_000_000


def _server() -> Any:
    import pgserver  # type: ignore[import-not-found]

    return pgserver.get_server(str(DATA), cleanup_mode=None)


def _client() -> Any:
    import wrds  # type: ignore[import-not-found]

    db = wrds.Connection(
        autoconnect=False,
        wrds_username="postgres",
        wrds_hostname="localhost",
        wrds_port=5432,
        wrds_dbname="postgres",
        wrds_connect_args={"host": str(DATA)},
    )
    db._Connection__make_sa_engine_conn(raise_err=True)  # the client's own AUTOCOMMIT engine
    return db


def main() -> None:
    mode = sys.argv[1]
    srv = _server()
    if mode == "setup":
        srv.psql(
            "DROP TABLE IF EXISTS opprcd; CREATE TABLE opprcd AS SELECT g AS optionid, "
            "108105 AS secid, DATE '2023-01-03' + (g % 250) AS date, DATE '2023-06-16' AS "
            "exdate, 'C' AS cp_flag, (g % 5000) * 1000 AS strike_price, 1.5 + (g % 97) / 10.0 "
            "AS best_bid, 1.6 + (g % 97) / 10.0 AS best_offer, g % 1000 AS volume, g % 7000 AS "
            "open_interest, 0.2 + (g % 50) / 1000.0 AS impl_volatility, 0.5 AS delta, "
            "'SPX 230616C' || (g % 5000)::text AS symbol, 100 AS contract_size, '0' AS ss_flag "
            f"FROM generate_series(1, {ROWS}) g; ANALYZE opprcd;"
        )
        print("created opprcd with", ROWS, "rows")
        return
    db = _client()
    t0, n = time.time(), 0
    if mode == "raw_sql_default":
        n = len(db.raw_sql("SELECT * FROM opprcd"))
    elif mode == "raw_sql_iter":
        for c in db.raw_sql("SELECT * FROM opprcd", chunksize=250_000, return_iter=True):
            n += len(c)
    elif mode == "stream_engine":
        spec = importlib.util.spec_from_file_location(
            "pull", ROOT / "scripts/wrds/optionmetrics_pull.py"
        )
        assert spec is not None
        assert spec.loader is not None
        pull = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pull)
        for tb in pull.stream_engine(db.engine, "SELECT * FROM opprcd", 100_000):
            n += tb.num_rows
    else:
        sys.exit(f"unknown mode {mode}")
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    rss = (r if sys.platform == "darwin" else r * 1024) / 2**20
    print(f"{mode}: rows={n} peak_rss_MiB={rss:.0f} seconds={time.time() - t0:.1f}")


if __name__ == "__main__":
    main()
