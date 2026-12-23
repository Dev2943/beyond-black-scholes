"""Measure the peak memory of `process` (normalization) on SYNTHETIC full downloads.

    UV_SYSTEM_CERTS=1 uv run --no-sync python scripts/wrds/measure_processing.py \
        --rows-per-day 60000 --days 22 [--shuffle]

Builds a full-mode download offline (the fake WRDS of the acquisition tests; invented secids;
no licensed data). The month 2023-03 receives ``--days`` trading days with ``--rows-per-day``
option rows each, generated lazily. ``--shuffle`` interleaves the dates across row groups, as
a server that ignores date order would. Normalization then runs in a fresh subprocess, so its
peak resident memory (ru_maxrss) belongs to processing alone, not to the download.
Acquisition memory is measured separately by scripts/wrds/check_streaming.py.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "integration"))

import numpy as np  # noqa: E402
import pyarrow as pa  # noqa: E402

MONTH = (2023, 3)


def _days(n: int) -> list[date]:
    d, out = date(*MONTH, 1), []
    while len(out) < n and d.month == MONTH[1]:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    if len(out) < n:
        raise SystemExit(f"2023-03 has only {len(out)} weekdays")
    return out


def _option_chunks(days: list[date], per_day: int, chunk: int, shuffle: bool) -> Any:
    """SPY option rows for ``days`` (optionid fixed per contract), in Arrow chunks."""
    import test_optionmetrics_acquisition as t

    k = np.arange(per_day)
    exps = [date(2023, 4, 21) + timedelta(days=7 * i) for i in range(12)]
    exp = [exps[i % 12] for i in k]
    cp = np.where((k // 12) % 2 == 0, "C", "P")
    strike = 300_000 + 50 * (k // 24)
    sym = [f"SPY {e:%y%m%d}{c}{s:08d}" for e, c, s in zip(exp, cp, strike, strict=True)]
    order = [(di, j) for di in range(len(days)) for j in range(0, per_day, chunk)]
    if shuffle:
        np.random.default_rng(0).shuffle(order)
    base = t._opt(t.SPY, "x", 0, "C", 0, 0, days[0])
    for di, j in order:
        d = days[di]
        sl = slice(j, min(j + chunk, per_day))
        n = sl.stop - sl.start
        cols = {c: pa.array([v] * n) for c, v in base.items()}
        cols |= {
            "date": pa.array([d] * n, pa.date32()),
            "last_date": pa.array([d] * n, pa.date32()),
            "symbol": pa.array(sym[sl]),
            "exdate": pa.array(exp[sl], pa.date32()),
            "cp_flag": pa.array(cp[sl].tolist()),
            "strike_price": pa.array(strike[sl].astype(np.int64)),
            "optionid": pa.array((10_000_000 + k[sl]).astype(np.int64)),
        }
        yield pa.table(cols)


def build(out_root: Path, per_day: int, n_days: int, shuffle: bool) -> None:
    import test_optionmetrics_acquisition as t

    from amopt.data.adapters import optionmetrics_acquire as acq

    days = _days(n_days)
    db = t._db()
    db["secprd"] = [
        {"secid": s, "date": d, "close": c, "low": c - 1, "high": c + 1, "cfadj": 1.0}
        for d in days
        for s, c in ((t.SPY, 395.0), (t.SPX, 3950.0), (t.XSP, 395.0))
    ]
    db["zerocd"] = [{"date": d, "days": 30, "rate": 4.6} for d in days]
    db["opprcd2023"] = [r for r in db["opprcd2023"] if r["secid"] != t.SPY]

    class Gen(t.StreamingFake):
        def iter_sql(self, sql: str, chunk_rows: int) -> Any:
            m = re.search(r"FROM optionm\.opprcd2023 .*date BETWEEN '([\d-]+)'", sql)
            if m and date.fromisoformat(m.group(1)) == date(*MONTH, 1):
                gen = list(_option_chunks(days, per_day, chunk_rows, shuffle))
                rest = self.raw_sql(sql)
                if rest.num_rows:
                    gen.append(rest.select(gen[0].column_names).cast(gen[0].schema))
                yield from gen
                return
            yield from super().iter_sql(sql, chunk_rows)

    g = Gen(db)
    out, disc, spec = t._setup(out_root, g)
    acq.download(g, out, spec, disc, "full", config=t._cfg(chunk_rows=50_000))


CHILD = """
import json, resource, sys, time
sys.path.insert(0, {src!r})
from pathlib import Path
from amopt.data.adapters import optionmetrics_acquire as acq, optionmetrics_process as proc
from amopt.data.schema import Provenance
out = Path({out!r})
disc = acq._read_json(out / "discovery.json")
spec = acq.AcquisitionSpec.of(acq.load_secids(out), years=(2022, 2023))
t0 = time.perf_counter()
lines = list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE,
                          dataset_id="sample_fixtures"))
r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
peak = r if sys.platform == "darwin" else r * 1024
print(json.dumps({{"peak_rss_mib": round(peak / 2**20),
                   "seconds": round(time.perf_counter() - t0, 1),
                   "month": [x for x in lines if x.startswith("2023-03")]}}))
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows-per-day", type=int, required=True)
    ap.add_argument("--days", type=int, required=True)
    ap.add_argument("--shuffle", action="store_true")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, a.rows_per_day, a.days, a.shuffle)
        child = CHILD.format(src=str(ROOT / "src"), out=str(root / "wrds"))
        res = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True)
        if res.returncode:
            raise SystemExit(res.stderr[-3000:])
        r = json.loads(res.stdout.strip().splitlines()[-1])
    r |= {"rows_per_day": a.rows_per_day, "days": a.days, "shuffled": a.shuffle}
    print(json.dumps(r))


if __name__ == "__main__":
    main()
