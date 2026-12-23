"""Incremental, bounded-memory processing of the full OptionMetrics download (local only).

``process`` turns each monthly ``option_price`` part into normalized option quotes and the
quality-screen rows, one trade date at a time. Only the ``date`` column of a month is read in
full (4 bytes per row); each trade date is then assembled from the row groups that contain
it, decoded ONE ROW GROUP AT A TIME, normalized, screened and written as its own row group
before the next date is read. Peak memory is therefore set by the largest trading day plus
one downloaded row group, not by the month (measured: docs/data/wrds-pipeline.md). If the
server returned the month unordered, each date may touch every row group; that costs
time (more decoding), not memory. Outputs (git-ignored, private)::

    data/wrds/normalized/option_quotes/<YYYY-MM>.parquet   one row group per trade date
    data/wrds/normalized/rejections/<YYYY-MM>.parquet      every screen reason (reject + flag)
    data/wrds/normalized/optionid_terms/<YYYY-MM>.parquet  optionid -> terms hash at month end
    data/wrds/normalized/manifest.json                     dependencies, outputs, counts

A month is reused only when its recorded ``dependencies`` equal the current ones exactly and
its outputs still have their recorded sha256. The dependencies are: the sha256 of every
downloaded part the month reads or may depend on (its option-price month, the security
prices of its year, option info, security names, and every dividend part up to its year);
the acquisition-specification and discovery hashes; the secids; the mode, dataset id and
provenance; the output schemas; the implementation (every module that shapes the output,
plus pyarrow's version); and the previous month's ``optionid_terms`` sha256, because the
boundary check reads it. Anything else is recomputed and replaced atomically. A change of an
optionid's terms ACROSS a month boundary (a corporate-action adjustment the per-month map
cannot see) is detected from the ``optionid_terms`` side files and reported, never ignored.
"""

from __future__ import annotations

import hashlib
import inspect
import os
from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from amopt.core import hashing as _hashing
from amopt.core.hashing import canonical_sha256
from amopt.data import calendar as _calendar
from amopt.data import contracts as _contracts
from amopt.data import quality as _quality
from amopt.data import schema as _schema
from amopt.data import store as _store
from amopt.data.adapters import optionmetrics as om
from amopt.data.adapters import optionmetrics_acquire as acq
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry, terms_key
from amopt.data.quality import screen
from amopt.data.schema import Provenance, to_row
from amopt.data.store import arrow_schema

__all__ = ["code_sha256", "implementation_files", "process"]

#: the acquisition helpers that processing calls (hashed by source, not the whole module, so
#: a change to the download code alone does not force hours of reprocessing)
_ACQ_FUNCTIONS = ("_rows", "_same_snapshot")
TERMS_SCHEMA = pa.schema([("optionid", pa.int64()), ("terms_sha256", pa.string())])


def implementation_files() -> list[str]:
    """Every module whose code shapes the normalized output."""
    mods = (om, _calendar, _contracts, _quality, _schema, _store, _hashing)
    return sorted({str(Path(inspect.getfile(m)).resolve()) for m in mods} | {__file__})


def code_sha256() -> str:
    """Hash of the implementation: the modules above, the acquisition helpers processing
    calls, and pyarrow's version (it writes the files)."""
    h = hashlib.sha256()
    for f in implementation_files():
        h.update(Path(f).name.encode() + b"\0" + Path(f).read_bytes())
    for name in _ACQ_FUNCTIONS:
        h.update(inspect.getsource(getattr(acq, name)).encode())
    h.update(f"pyarrow={pa.__version__}".encode())
    return h.hexdigest()


def _schemas_sha256(*schemas: pa.Schema) -> str:
    return hashlib.sha256(
        b"\0".join(sc.to_string(show_schema_metadata=True).encode() for sc in schemas)
    ).hexdigest()


def _input_keys(label: str, parts: Mapping[str, acq.Part]) -> list[str]:
    """The downloaded parts that month ``label`` reads or may depend on."""
    year = label[:4]
    keys = [f"option_price/{label}"]
    for k in parts:
        ds, _, part_label = k.partition("/")
        if ds in ("option_info", "security_name") or (
            ds == "security_price" and part_label in (year, label)
        ):
            keys.append(k)
        elif ds == "distribution" and part_label[:4] <= year:
            keys.append(k)  # dividends declared in earlier years may still be pending
    return sorted(keys)


class _DayWriter:
    """Writes one row group per call to ``<dest>.tmp``; ``commit`` fsyncs and renames."""

    def __init__(self, dest: Path, schema: pa.Schema) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        self.dest, self.tmp, self.schema = dest, dest.with_name(dest.name + ".tmp"), schema
        self.w: pq.ParquetWriter | None = pq.ParquetWriter(self.tmp, schema, compression="zstd")
        self.groups = 0

    def write(self, t: pa.Table) -> None:
        assert self.w is not None
        self.w.write_table(t)
        self.groups += 1

    def commit(self) -> None:
        assert self.w is not None
        if self.groups == 0:
            self.w.write_table(self.schema.empty_table())
        self.w.close()
        self.w = None
        with self.tmp.open("rb") as fh:
            os.fsync(fh.fileno())
        os.replace(self.tmp, self.dest)

    def abort(self) -> None:
        if self.w is not None:
            self.w.close()
            self.w = None
        self.tmp.unlink(missing_ok=True)


def _days(pf: pq.ParquetFile) -> tuple[list[Any], list[set[Any]]]:
    """The month's trade dates, and the dates present in each row group (reading only the
    ``date`` column, one row group at a time)."""
    per_group: list[set[Any]] = []
    for g in range(pf.metadata.num_row_groups):
        col = pf.read_row_group(g, columns=["date"]).column("date")
        per_group.append(set(pc.unique(col).to_pylist()))
    return sorted(set().union(*per_group)), per_group


def _day_table(pf: pq.ParquetFile, d: Any, groups: list[int]) -> pa.Table:
    pieces = []
    for g in groups:
        rg = pf.read_row_group(g)
        pieces.append(
            rg.filter(pc.equal(rg.column("date"), pa.scalar(d, rg.schema.field("date").type)))
        )
        del rg
    return pa.concat_tables(pieces) if len(pieces) > 1 else pieces[0]


def process(
    out: Path,
    spec: acq.AcquisitionSpec,
    discovery: Mapping[str, Any],
    *,
    mode: str = "full",
    provenance: Provenance = Provenance.OBSERVED,
    dataset_id: str = om.DATASET,
) -> Iterator[str]:
    """Normalize every downloaded month (see module notes); yields progress lines."""
    problems = acq.verify(out, spec, discovery, mode)
    if problems:
        raise acq.AcquisitionError(f"the {mode} download is not complete and intact: {problems[0]}")
    parts = {p.key: p for p in acq.plan(spec, discovery, mode)}
    dman = acq._read_json(acq._manifest_path(out, mode))["parts"]
    tick = {s: t for t, s in spec.secids}
    info, _ = om.option_info_by_secid(acq._rows(parts["option_info/all"].path(out)), tick)
    cal = TradingCalendar()
    code = code_sha256()
    base = out / "normalized"
    mpath = base / "manifest.json"
    man: dict[str, Any] = acq._read_json(mpath) if mpath.exists() else {"months": {}}
    q_schema, r_schema = arrow_schema("option_quotes"), arrow_schema("rejections")
    common = {
        "spec_sha256": spec.sha256(),
        "discovery_sha256": acq.discovery_sha(discovery),
        "secids": sorted([t, int(sid)] for t, sid in spec.secids),
        "mode": mode,
        "dataset_id": dataset_id,
        "provenance": provenance.value,
        "schemas_sha256": _schemas_sha256(q_schema, r_schema, TERMS_SCHEMA),
        "implementation_sha256": code,
    }
    opt_keys = sorted(k for k in parts if k.startswith("option_price/"))
    unds_by_year: dict[str, list[Any]] = {}
    prev_terms: pa.Table | None = None
    prev_terms_sha: str | None = None
    lock = acq._lock(base, ".process.lock", "processing run")
    try:
        for key in opt_keys:
            label = key.split("/", 1)[1]
            outs = {
                n: base / n / f"{label}.parquet"
                for n in ("option_quotes", "rejections", "optionid_terms")
            }
            deps = common | {
                "inputs": {k: dman[k]["sha256"] for k in _input_keys(label, parts)},
                "previous_month_terms_sha256": prev_terms_sha,
            }
            ent = man["months"].get(label)
            fresh = (
                ent is not None
                and ent.get("dependencies") == deps
                and all(
                    p.exists() and acq._file_sha(p) == ent["outputs"][n] for n, p in outs.items()
                )
            )
            if fresh:
                assert ent is not None
                prev_terms = pq.read_table(outs["optionid_terms"])
                prev_terms_sha = ent["outputs"]["optionid_terms"]
                yield f"{label}: up to date; skipped"
                continue
            if ent is not None:
                changed = sorted(
                    k for k in deps if (ent.get("dependencies") or {}).get(k) != deps[k]
                )
                yield f"{label}: recomputing (changed: {', '.join(changed) or 'outputs'})"
            year = label[:4]
            if year not in unds_by_year:
                sp = parts.get(f"security_price/{year}") or parts.get(f"security_price/{label}")
                assert sp is not None
                unds_by_year = {year: om.normalize_security_prices(
                    acq._rows(sp.path(out)),
                    ticker_by_secid=tick,
                    calendar=cal,
                    dataset_id=dataset_id,
                    provenance=provenance,
                )}  # fmt: skip
            unds = unds_by_year[year]
            registry, idmap = ContractRegistry(), om.OptionIdMap()
            pf = pq.ParquetFile(parts[key].path(out))
            excluded: Counter[str] = Counter()
            reasons: Counter[str] = Counter()
            n_quotes = n_rows = 0
            wq, wr = (
                _DayWriter(outs["option_quotes"], q_schema),
                _DayWriter(outs["rejections"], r_schema),
            )
            try:
                days, per_group = _days(pf) if pf.metadata.num_rows else ([], [])
                for d in days:
                    day = _day_table(pf, d, [g for g, ds in enumerate(per_group) if d in ds])
                    n_rows += day.num_rows
                    batch = om.normalize_option_prices(
                        day.to_pylist(),
                        ticker_by_secid=tick,
                        info_by_secid=info,
                        calendar=cal,
                        registry=registry,
                        idmap=idmap,
                        dataset_id=dataset_id,
                        provenance=provenance,
                    )
                    del day
                    excluded.update(batch.excluded)
                    day_unds = [
                        acq._same_snapshot(u, batch.quotes) for u in unds if u.trade_date == d
                    ]
                    res = screen(batch.quotes, day_unds)
                    reasons.update(res.reasons())
                    wq.write(
                        pa.Table.from_pylist([to_row(q) for q in batch.quotes], schema=q_schema)
                    )
                    wr.write(pa.Table.from_pylist([to_row(r) for r in res.rows], schema=r_schema))
                    n_quotes += len(batch.quotes)
                    del batch, res
                wq.commit()
                wr.commit()
            except BaseException:
                wq.abort()
                wr.abort()
                raise
            terms = pa.table(
                {
                    "optionid": pa.array(list(idmap.terms), pa.int64()),
                    "terms_sha256": pa.array(
                        [canonical_sha256(terms_key(t)) for t in idmap.terms.values()], pa.string()
                    ),
                },
                schema=TERMS_SCHEMA,
            )
            tw = _DayWriter(outs["optionid_terms"], TERMS_SCHEMA)
            tw.write(terms)
            tw.commit()
            boundary: list[int] = []
            if prev_terms is not None and terms.num_rows and prev_terms.num_rows:
                j = terms.join(prev_terms, "optionid", join_type="inner", right_suffix="_prev")
                changed_ids = pc.not_equal(j.column("terms_sha256"), j.column("terms_sha256_prev"))
                boundary = sorted(j.filter(changed_ids).column("optionid").to_pylist())
            prev_terms = terms
            outputs = {n: acq._file_sha(p) for n, p in outs.items()}
            prev_terms_sha = outputs["optionid_terms"]
            man["months"][label] = {
                "dependencies": deps,
                "outputs": outputs,
                "rows_in": n_rows,
                "quotes": n_quotes,
                "trade_dates": len(days),
                "excluded_by_reason": dict(sorted(excluded.items())),
                "screen_reasons": dict(sorted(reasons.items())),
                "optionid_terms_changed_at_month_start": len(boundary),
            }
            acq._write_json(mpath, man)
            yield (
                f"{label}: {n_rows:,} rows -> {n_quotes:,} quotes; excluded "
                f"{sum(excluded.values()):,}; boundary term changes {len(boundary)}"
            )
    finally:
        lock.release()
