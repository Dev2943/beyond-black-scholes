"""Phase 8/9 real-data research entry point (LOCAL ONLY, on the owner's Mac).

    uv run --no-sync python scripts/phase8/real_data_research.py prepare
    uv run --no-sync python scripts/phase8/real_data_research.py fingerprints
    uv run --no-sync python scripts/phase8/real_data_research.py smoke
    uv run --no-sync python scripts/phase8/real_data_research.py evaluate \
        --registration configs/phase8/REAL-8-H1.toml [--rerun-reason "..."]

``prepare`` streams the processed OptionMetrics months (data/wrds/normalized/) into the
private panel data/wrds/research/phase8/panel.parquet under
configs/phase8/REAL-8-protocol.toml. It reads one trading day at a time and never opens a
month of the sealed holdout (2024-2025).

``fingerprints`` prints the sha256 of the panel, of its supporting inputs and of the protocol.
Copy them into the ``[real_data]`` section of the registration BEFORE registering it.

``smoke [--sessions N]`` builds the market and observes the first N sessions (default 260,
about a year of the training period). It fits each method once at the end of that window
and reports availability, failures, timings and peak memory only: no target is scored, so
no real-market outcome is examined.

``evaluate`` runs a registered experiment through amopt.validation.real_research
(registration, runtime parameters and fingerprints checked; leakage checks and registered
inference executed; VALID only if every leakage check passes; nothing overwritten).

Nothing here connects to WRDS, reads a password, or writes outside data/ (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import pyarrow.parquet as pq  # noqa: E402

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.licensing import Purpose  # noqa: E402
from amopt.forecasting.real_data import RealMarket, RealProtocol, prepare_panel  # noqa: E402
from amopt.validation import real_research as rr  # noqa: E402

OUT = ROOT / "data" / "wrds"
PROTOCOL = ROOT / "configs" / "phase8" / "REAL-8-protocol.toml"
PANEL = OUT / "research" / "phase8" / "panel.parquet"
REG = ROOT / "artifacts" / "phase8" / "registry.jsonl"
LICENCES = ROOT / "data" / "licences.toml"


def _rows(ds: str, years: range) -> list[dict[str, Any]]:
    """Raw rows of an annual part of the full download (small tables only)."""
    out: list[dict[str, Any]] = []
    for y in years:
        p = OUT / "full" / ds / f"{y}.parquet"
        if p.exists():
            out += pq.read_table(p).to_pylist()
    return out


def inputs(proto: RealProtocol, yield_window_end: date) -> dict[str, Any]:
    """Spots, dividends, zero curves and index yields from the raw annual parts, up to the
    validation end (holdout years are not read)."""
    secids = acq.load_secids(OUT)
    label_of = {secids[t]: t for t in proto.underlyings if t in secids}
    years = range(proto.start.year, proto.validation_end.year + 1)
    spots: dict[str, dict[date, float]] = {u: {} for u in label_of.values()}
    for r in _rows("security_price", years):
        u = label_of.get(r["secid"])
        if u and r["close"] is not None and r["date"] <= proto.validation_end:
            # IvyDB: a negative close is the mean of the closing bid and ask (Reference Manual)
            spots[u][r["date"]] = abs(float(r["close"]))
    divs: dict[str, list[tuple[date, float, date | None]]] = {u: [] for u in label_of.values()}
    for r in _rows("distribution", range(proto.start.year - 1, proto.validation_end.year + 1)):
        u = label_of.get(r["secid"])
        ok = str(r.get("distr_type")) == "1" and str(r.get("cancel_flag", "0")) != "1"
        if u and ok and r["ex_date"] and r["amount"] and r["ex_date"] <= proto.validation_end:
            divs[u].append((r["ex_date"], float(r["amount"]), r.get("declare_date")))
    curves: dict[date, list[tuple[int, float]]] = {}
    for r in _rows("zero_curve", years):
        if r["date"] <= proto.validation_end:
            curves.setdefault(r["date"], []).append((int(r["days"]), float(r["rate"])))
    yields: dict[str, float] = {}
    for sid, u in label_of.items():
        if proto.american[u]:
            continue  # cash dividends are explicit for the ETF
        vals = [
            float(r["rate"])
            for r in _rows("index_dividend", years)
            if r["secid"] == sid and proto.start <= r["date"] <= yield_window_end
        ]
        # IvyDB Index_Dividend: "the annualized dividend yield", continuously compounded
        # (Reference Manual, Calculations). The unit is not stated: it is CHECKED, not
        # assumed (a percent yield of an equity index lies between 0.2 and 10).
        if not vals:
            yields[u] = 0.0
            continue
        med = sorted(vals)[len(vals) // 2]
        if 0.2 <= med <= 10:
            yields[u] = sum(vals) / len(vals) / 100.0
        elif 0.002 <= med <= 0.1:
            yields[u] = sum(vals) / len(vals)
        else:
            sys.exit(f"STOP: the index dividend yield of {u} has median {med}: unit unclear")
    return {"spots": spots, "dividends": divs, "curves": curves, "yields": yields}


def _protocol() -> tuple[RealProtocol, date]:
    import tomllib

    raw = tomllib.loads(PROTOCOL.read_text())
    return RealProtocol.from_toml(PROTOCOL), raw["splits"]["yield_window_end"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("step", choices=["prepare", "fingerprints", "smoke", "evaluate"])
    ap.add_argument("--registration", type=Path)
    ap.add_argument("--rerun-reason")
    ap.add_argument("--sessions", type=int, default=260)
    a = ap.parse_args()
    acq.require_licence(LICENCES, Purpose.RESEARCH)
    proto, ywe = _protocol()
    inp = inputs(proto, ywe)
    proto = replace(proto, index_yield=inp["yields"])
    if a.step == "prepare":
        for line in prepare_panel(OUT / "normalized", inp["spots"], proto, PANEL):
            print(line, flush=True)
        return
    fp = {
        "panel_sha256": rr.file_sha256(PANEL),
        "inputs_sha256": rr.fingerprint_inputs(inp),
        "protocol_sha256": rr.file_sha256(PROTOCOL),
    }
    if a.step == "fingerprints":
        print(json.dumps(fp, indent=1))
        return
    mk = RealMarket.from_panel(
        PANEL, proto, spots=inp["spots"], dividends=inp["dividends"], curves=inp["curves"]
    )
    print(json.dumps(mk.params, indent=1, default=str))
    if a.step == "smoke":
        from amopt.forecasting.engine import TableCache
        from amopt.validation import forecast_eval as fe

        t0 = time.perf_counter()
        tables = TableCache(rate=float("nan"))
        last = min(a.sessions, mk.n_days) - 1
        obs = fe.observe_all(mk, tables, last)  # type: ignore[arg-type]
        fails: dict[str, int] = {}
        for o in obs.values():
            for k, v in o.failures.items():
                fails[k] = fails.get(k, 0) + v
        print(f"observed {last + 1} sessions in {time.perf_counter() - t0:.0f} s; failures {fails}")
        from amopt.forecasting.arch_ml import ML_METHODS

        # Phase 9: the ML methods are fitted too (cost and failures only; nothing is scored)
        names = (*fe.METHODS_V2, *ML_METHODS)
        _, failed, _, cost = fe._fit_all(mk, obs, names, last, 1)  # type: ignore[arg-type]
        print("fit failures:", failed, "\nfit seconds:", {k: round(v, 2) for k, v in cost.items()})
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_gib = peak / 2**30 if sys.platform == "darwin" else peak / 2**20  # bytes on macOS
        print(f"peak memory {peak_gib:.2f} GiB; American tables built {tables.built}")
        print("no target was scored (no real-market outcome was examined)")
        return
    if a.registration is None:
        sys.exit("evaluate needs --registration")
    spec = rr.RunSpec.from_registration(a.registration)
    # the runtime parameters are the registered ones; the fingerprints are recomputed here
    # and must equal the registered values (run_registered refuses otherwise)
    actual = replace(spec, **fp)
    res = rr.run_registered(
        registration=a.registration,
        registry=REG,
        market=mk,
        actual=actual,
        out_local=OUT / "reports" / "local" / "phase8",
        out_shareable=OUT / "reports" / "shareable" / "phase8",
        assert_shareable=acq.assert_shareable,
        rerun_reason=a.rerun_reason,
        progress=print,
    )
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
