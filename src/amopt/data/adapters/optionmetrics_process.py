"""Incremental, bounded-memory processing of the full OptionMetrics download (local only).

``process`` turns each monthly ``option_price`` part into normalized option quotes and the
quality-screen rows, one trade date at a time, so memory is set by the largest trading day
(tens of thousands of rows), not by the month or the dataset. Outputs (git-ignored, private)::

    data/wrds/normalized/option_quotes/<YYYY-MM>.parquet   one row group per trade date
    data/wrds/normalized/rejections/<YYYY-MM>.parquet      every screen reason (reject + flag)
    data/wrds/normalized/optionid_terms/<YYYY-MM>.parquet  optionid -> terms hash at month end
    data/wrds/normalized/manifest.json                     inputs, code hash, outputs, counts

A month is skipped when its input part's sha256, the processing code's hash and its outputs'
sha256 all match the manifest (``incremental``); anything else is recomputed and replaced
atomically. Contract ids are deterministic in the contract terms (``contract_id_for``), so
months can be processed independently; a change of an optionid's terms ACROSS a month
boundary (a corporate-action adjustment the per-month map cannot see) is detected from the
``optionid_terms`` side files and reported in the manifest, never ignored.
"""

from __future__ import annotations

import hashlib
import os
from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from amopt.core.hashing import canonical_sha256
from amopt.data.adapters import optionmetrics as om
from amopt.data.adapters import optionmetrics_acquire as acq
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry, terms_key
from amopt.data.quality import screen
from amopt.data.schema import Provenance, to_row
from amopt.data.store import arrow_schema

__all__ = ["code_sha256", "process"]

_SOURCES = ("optionmetrics.py", "optionmetrics_process.py")


def code_sha256() -> str:
    """Hash of the normalization code (this module, the adapter and the quality screen)."""
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for name in _SOURCES:
        h.update((here / name).read_bytes())
    h.update((here.parent / "quality.py").read_bytes())
    return h.hexdigest()


def _atomic_write(table: pa.Table, dest: Path, groups: list[pa.Table] | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    with pq.ParquetWriter(tmp, table.schema, compression="zstd") as w:
        for g in groups if groups is not None else [table]:
            w.write_table(g)
    with tmp.open("rb") as fh:
        os.fsync(fh.fileno())
    os.replace(tmp, dest)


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
    opt_keys = sorted(k for k in parts if k.startswith("option_price/"))
    unds_by_year: dict[str, list[Any]] = {}
    prev_terms: pa.Table | None = None
    for key in opt_keys:
        label = key.split("/", 1)[1]
        src_sha = dman[key]["sha256"]
        outs = {
            n: base / n / f"{label}.parquet"
            for n in ("option_quotes", "rejections", "optionid_terms")
        }
        ent = man["months"].get(label)
        fresh = (
            ent is not None
            and ent.get("input_sha256") == src_sha
            and ent.get("code_sha256") == code
            and all(p.exists() and acq._file_sha(p) == ent["outputs"][n] for n, p in outs.items())
        )
        if fresh:
            prev_terms = pq.read_table(outs["optionid_terms"])
            yield f"{label}: up to date; skipped"
            continue
        year = label[:4]
        if year not in unds_by_year:
            sp = parts.get(f"security_price/{year}") or parts.get(f"security_price/{label}")
            assert sp is not None
            unds_by_year[year] = om.normalize_security_prices(
                acq._rows(sp.path(out)),
                ticker_by_secid=tick,
                calendar=cal,
                dataset_id=dataset_id,
                provenance=provenance,
            )
        unds = unds_by_year[year]
        registry, idmap = ContractRegistry(), om.OptionIdMap()
        tb = pq.read_table(parts[key].path(out))
        excluded: Counter[str] = Counter()
        reasons: Counter[str] = Counter()
        q_groups: list[pa.Table] = []
        r_groups: list[pa.Table] = []
        n_quotes = n_rows = 0
        for d in sorted(set(tb.column("date").to_pylist())) if tb.num_rows else []:
            day = tb.filter(pc.equal(tb.column("date"), pa.scalar(d, tb.schema.field("date").type)))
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
            excluded.update(batch.excluded)
            day_unds = [acq._same_snapshot(u, batch.quotes) for u in unds if u.trade_date == d]
            res = screen(batch.quotes, day_unds)
            reasons.update(res.reasons())
            q_groups.append(
                pa.Table.from_pylist([to_row(q) for q in batch.quotes], schema=q_schema)
            )
            r_groups.append(pa.Table.from_pylist([to_row(r) for r in res.rows], schema=r_schema))
            n_quotes += len(batch.quotes)
        empty_q, empty_r = q_schema.empty_table(), r_schema.empty_table()
        _atomic_write(empty_q, outs["option_quotes"], q_groups or [empty_q])
        _atomic_write(empty_r, outs["rejections"], r_groups or [empty_r])
        terms = pa.table(
            {
                "optionid": pa.array(list(idmap.terms), pa.int64()),
                "terms_sha256": pa.array(
                    [canonical_sha256(terms_key(t)) for t in idmap.terms.values()], pa.string()
                ),
            }
        )
        _atomic_write(terms, outs["optionid_terms"])
        boundary: list[int] = []
        if prev_terms is not None and terms.num_rows and prev_terms.num_rows:
            j = terms.join(prev_terms, "optionid", join_type="inner", right_suffix="_prev")
            changed = pc.not_equal(j.column("terms_sha256"), j.column("terms_sha256_prev"))
            boundary = sorted(j.filter(changed).column("optionid").to_pylist())
        prev_terms = terms
        man["months"][label] = {
            "input_sha256": src_sha,
            "code_sha256": code,
            "outputs": {n: acq._file_sha(p) for n, p in outs.items()},
            "rows_in": n_rows,
            "quotes": n_quotes,
            "excluded_by_reason": dict(sorted(excluded.items())),
            "screen_reasons": dict(sorted(reasons.items())),
            "optionid_terms_changed_at_month_start": len(boundary),
        }
        acq._write_json(mpath, man)
        yield (
            f"{label}: {n_rows:,} rows -> {n_quotes:,} quotes; excluded "
            f"{sum(excluded.values()):,}; boundary term changes {len(boundary)}"
        )
