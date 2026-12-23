"""Bounded-memory streaming of WRDS (PostgreSQL) query results into Arrow / Parquet.

Why this exists (verified against the installed client, not assumed; docs/data/wrds-pipeline.md):

* ``wrds`` 3.5.0 ``Connection.raw_sql(sql, chunksize=500000, return_iter=False)`` reads with
  ``pandas.read_sql_query`` and, unless ``return_iter=True``, CONCATENATES every chunk into one
  DataFrame. Its SQLAlchemy engine is created with ``isolation_level="AUTOCOMMIT"`` and no
  ``stream_results``, so psycopg2 uses a CLIENT-SIDE cursor: the whole result set is held by the
  driver before the first chunk is returned. Measured against a local PostgreSQL 16 with the
  client's own engine, 2 million option-like rows: ``raw_sql`` default 3,409 MiB peak; with
  ``return_iter=True`` 1,972 MiB (still growing with the result).
* A SERVER-SIDE cursor (``stream_results=True``) fails on that engine ("can't use a named
  cursor outside of transactions") and works inside an explicit transaction
  (``isolation_level="REPEATABLE READ"``): peak memory then depends on the chunk size only
  (about 310 MiB at 50,000 rows, the same for 0.2, 1 and 2 million rows).

This module holds the client-independent part: the PostgreSQL type mapping (so every chunk of a
part has the SAME Arrow schema, even when a chunk is all-null in some column) and the
conversion of DB-API row tuples to Arrow without pandas. The WRDS adapter itself
(``scripts/wrds/optionmetrics_pull.py``) runs on the owner's machine with ``wrds`` installed.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any

import pyarrow as pa

__all__ = [
    "DEFAULT_CHUNK_ROWS",
    "MAX_CHUNK_ROWS",
    "PG_OID_ARROW",
    "StreamError",
    "rows_to_table",
    "schema_from_description",
]

#: Rows fetched per round trip and written per Parquet row group. Measured end to end
#: (server-side cursor -> Arrow -> zstd Parquet), peak resident memory was about
#: 180 MiB + 4.1 KiB per buffered row through pandas: 382 MiB at 50k, 589 MiB at 100k,
#: 1,006 MiB at 200k rows. The pandas-free path here buffers less. 100k keeps the peak under
#: about 0.6 GiB on a 16 GiB machine and gives row groups of a few MiB.
DEFAULT_CHUNK_ROWS = 100_000
#: Hard ceiling (about 1.2 GiB measured through pandas); larger chunks are refused.
MAX_CHUNK_ROWS = 250_000

#: PostgreSQL type OID -> Arrow type. Integers are widened to int64 and numerics/reals to
#: float64, which is what the validated sample files hold (pandas inference of the same
#: columns). An OID outside this table is an error, never a guess.
PG_OID_ARROW: dict[int, pa.DataType] = {
    16: pa.bool_(),  # bool
    18: pa.string(),  # "char"
    19: pa.string(),  # name
    20: pa.int64(),  # int8
    21: pa.int64(),  # int2
    23: pa.int64(),  # int4
    25: pa.string(),  # text
    700: pa.float64(),  # float4
    701: pa.float64(),  # float8
    1042: pa.string(),  # bpchar
    1043: pa.string(),  # varchar
    1082: pa.date32(),  # date
    1114: pa.timestamp("us"),  # timestamp
    1184: pa.timestamp("us", tz="UTC"),  # timestamptz
    1700: pa.float64(),  # numeric (Decimal -> float, as pandas coerce_float does)
}


class StreamError(RuntimeError):
    """A result cannot be streamed safely (unknown type, schema change, bad chunk)."""


def schema_from_description(description: Sequence[Sequence[Any]]) -> pa.Schema:
    """Arrow schema from a DB-API ``cursor.description`` (name, type_code, ...)."""
    fields = []
    for d in description:
        name, oid = str(d[0]), int(d[1])
        if oid not in PG_OID_ARROW:
            raise StreamError(f"column {name!r}: PostgreSQL type OID {oid} has no mapping")
        fields.append(pa.field(name, PG_OID_ARROW[oid]))
    names = [f.name for f in fields]
    if len(set(names)) != len(names):
        raise StreamError(f"duplicate column names in the result: {names}")
    return pa.schema(fields)


def _column(values: Iterable[Any], t: pa.DataType) -> pa.Array:
    if pa.types.is_floating(t):
        return pa.array(
            [None if v is None else float(v) if isinstance(v, Decimal) else v for v in values],
            type=t,
        )
    return pa.array(list(values), type=t)


def rows_to_table(rows: Sequence[Sequence[Any]], schema: pa.Schema) -> pa.Table:
    """One chunk of DB-API row tuples as an Arrow table with exactly ``schema``."""
    if rows and len(rows[0]) != len(schema):
        raise StreamError(f"row width {len(rows[0])} differs from the schema ({len(schema)})")
    cols = list(zip(*rows, strict=True)) if rows else [() for _ in schema]
    try:
        arrays = [_column(c, f.type) for c, f in zip(cols, schema, strict=True)]
    except (pa.ArrowInvalid, pa.ArrowTypeError, TypeError, ValueError) as e:
        raise StreamError(f"a chunk does not fit the result schema: {e}") from e
    return pa.Table.from_arrays(arrays, schema=schema)
