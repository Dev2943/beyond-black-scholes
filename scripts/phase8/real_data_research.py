"""Phase 8 real-data research entry point (LOCAL ONLY, on the owner's Mac).

    uv run --no-sync python scripts/phase8/real_data_research.py prepare
    uv run --no-sync python scripts/phase8/real_data_research.py evaluate --horizon 1

``prepare`` streams the processed OptionMetrics months (data/wrds/normalized/, written by
`optionmetrics_pull.py process`) into the compact private panel
data/wrds/research/phase8/panel.parquet, under configs/phase8/REAL-8-protocol.toml. It reads
one trading day at a time (memory bounded by a day), and never opens a month of the sealed
holdout (2024-2025).

``evaluate`` runs the protocol-v2 evaluation of the registered methods on the panel's
walk-forward folds up to validation_end. It refuses unless the matching registration
(configs/phase8/REAL-8-H<h>.toml) is in artifacts/phase8/registry.jsonl. It writes the full
results to data/wrds/reports/local/phase8/ (PRIVATE: they contain contract-level rows) and
aggregates only to data/wrds/reports/shareable/phase8/ (checked by assert_shareable).

Nothing here connects to WRDS, reads a password, or writes outside data/ (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import pyarrow.parquet as pq  # noqa: E402

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.licensing import Purpose  # noqa: E402
from amopt.forecasting.arch_g import G_METHODS  # noqa: E402
from amopt.forecasting.engine import TableCache  # noqa: E402
from amopt.forecasting.real_data import RealMarket, RealProtocol, prepare_panel  # noqa: E402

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


def _inputs(
    proto: RealProtocol,
) -> tuple[dict[str, dict[date, float]], dict[str, list[Any]], dict[date, float], dict[str, float]]:
    """Spots, dividends, rates and index yields from the raw annual parts, up to the
    validation end (holdout years are not read)."""
    secids = acq.load_secids(OUT)
    label_of = {secids[t]: t for t in proto.underlyings if t in secids}
    years = range(proto.start.year, proto.validation_end.year + 1)
    spots: dict[str, dict[date, float]] = {u: {} for u in label_of.values()}
    for r in _rows("security_price", years):
        u = label_of.get(r["secid"])
        if u and r["close"] is not None and r["date"] <= proto.validation_end:
            spots[u][r["date"]] = abs(float(r["close"]))  # a negative close is a bid/ask mean
    divs: dict[str, list[Any]] = {u: [] for u in label_of.values()}
    for r in _rows("distribution", range(proto.start.year - 1, proto.validation_end.year + 1)):
        u = label_of.get(r["secid"])
        if (
            u
            and str(r.get("distr_type")) == "1"
            and str(r.get("cancel_flag", "0")) != "1"
            and r["ex_date"]
            and r["amount"]
        ):
            decl = r.get("declare_date") or r["ex_date"]
            divs[u].append((r["ex_date"], float(r["amount"]), decl))
    by_date: dict[date, list[tuple[int, float]]] = {}
    for r in _rows("zero_curve", years):
        by_date.setdefault(r["date"], []).append((int(r["days"]), float(r["rate"])))
    rates = {
        d: math.log(1 + min(v, key=lambda x: abs(x[0] - 30))[1] / 100) for d, v in by_date.items()
    }
    yields: dict[str, float] = {}
    ywe = date.fromisoformat(str(_toml()["splits"]["yield_window_end"]))
    for u, sid in ((u, s) for s, u in label_of.items() if not proto.american[u]):
        vals = [
            float(r["rate"])
            for r in _rows("index_dividend", years)
            if r["secid"] == sid and proto.start <= r["date"] <= ywe
        ]
        yields[u] = math.log(1 + sum(vals) / len(vals) / 100) if vals else 0.0
    return spots, divs, rates, yields


def _toml() -> dict[str, Any]:
    import tomllib

    return tomllib.loads(PROTOCOL.read_text())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("step", choices=["prepare", "evaluate"])
    ap.add_argument("--horizon", type=int, choices=[1, 5, 20], default=1)
    a = ap.parse_args()
    acq.require_licence(LICENCES, Purpose.RESEARCH)
    proto = RealProtocol.from_toml(PROTOCOL)
    spots, divs, rates, yields = _inputs(proto)
    proto = replace(proto, index_yield=yields)
    if a.step == "prepare":
        for line in prepare_panel(OUT / "normalized", spots, proto, PANEL):
            print(line, flush=True)
        return
    from amopt.validation import forecast_eval as fe
    from amopt.validation.governance import Preregistration, Registry

    cfg_path = ROOT / "configs" / "phase8" / f"REAL-8-H{a.horizon}.toml"
    if not cfg_path.exists():
        sys.exit(f"STOP: {cfg_path.name} does not exist; write and register it first")
    prereg = Preregistration.from_toml(cfg_path)
    reg = Registry(REG)
    if prereg.experiment_id not in {e["experiment_id"] for e in reg.verify()}:
        sys.exit(f"STOP: {prereg.experiment_id} is not registered (register before running)")
    reg.check_unchanged(prereg)
    mk = RealMarket.from_panel(PANEL, proto, dividends=divs, rates=rates)
    tables = TableCache(rate=0.0)  # rates come from rate_on(day)
    obs = fe.observe_all(mk, tables, mk.holdout_start - 1)  # type: ignore[arg-type]
    t = _toml()["splits"]
    cfg = fe.EvalConfig(
        horizon=a.horizon,
        n_draws=200,
        initial_window=int(t["initial_window"]),
        test_size=int(t["test_size"]),
        origin_step=5 if a.horizon == 20 else 1,
        methods=(*(m for m in fe.METHODS_V2 if m != "har_rv"), *G_METHODS),
    )
    res = fe.evaluate(mk, tables, obs, cfg, progress=print)  # type: ignore[arg-type]
    summ = fe.summarize(res, cfg.methods)
    local = OUT / "reports" / "local" / "phase8" / f"real-h{a.horizon}.json"
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_text(json.dumps({"summary": summ, "rows": res["rows"]}, default=str))
    share = {
        "availability": summ["availability"],
        "n_eligible": summ["n_eligible"],
        "own_genuine": summ["own_genuine"],
        "common": summ["common"],
    }
    acq.assert_shareable(json.loads(json.dumps(share, default=str)))
    sp = OUT / "reports" / "shareable" / "phase8" / f"real-h{a.horizon}-summary.json"
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(share, indent=1, default=str))
    reg.log("results", prereg.experiment_id, {"local": str(local.relative_to(ROOT))})
    print(f"private: {local}\nshareable: {sp}")


if __name__ == "__main__":
    main()
