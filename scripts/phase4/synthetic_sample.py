"""Build the Phase 4 SYNTHETIC sample end to end and write its reports (reproducible).

    uv run --no-sync python -I scripts/phase4/synthetic_sample.py

Steps: generate seeded synthetic SPY-like / SPX-like chains (provenance "synthetic"), screen
them (structural rules plus the arbitrage-bound check), write them to a Parquet store under
``artifacts/phase4/store`` (git-ignored), build and verify the dataset manifest, write the
data-quality report, build h = 1 contract targets, and run the matched European-American panel.
Outputs that are committed (docs/phase4/data/) are small summaries of synthetic data only.

Nothing written here is market data or evidence about markets.
"""

from __future__ import annotations

import json
import shutil
import sys
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.data.audit import build_report, render_markdown  # noqa: E402
from amopt.data.calendar import TradingCalendar  # noqa: E402
from amopt.data.carry import RateCurve  # noqa: E402
from amopt.data.datasets import build_manifest, verify_manifest, write_manifest  # noqa: E402
from amopt.data.dividends import YEAR_SECONDS, pricing_dividends  # noqa: E402
from amopt.data.licensing import load_registry  # noqa: E402
from amopt.data.quality import screen  # noqa: E402
from amopt.data.store import ParquetStore  # noqa: E402
from amopt.validation.comparative import match_panel, summarize  # noqa: E402
from amopt.validation.data_quality import CarryInputs, bound_check  # noqa: E402
from amopt.validation.market_pipeline import contract_targets, research_store  # noqa: E402
from amopt.validation.synthetic_chains import SyntheticChainConfig, generate  # noqa: E402

OUT = ROOT / "docs" / "phase4" / "data"
ART = ROOT / "artifacts" / "phase4"
CREATED = datetime(2026, 12, 22, tzinfo=UTC)  # fixed so the manifest is reproducible


def main() -> None:
    cal = TradingCalendar()
    cfg = SyntheticChainConfig(start=date(2026, 3, 2), n_sessions=10)
    syn = generate(cfg, cal)
    by: dict[date, list] = {}  # type: ignore[type-arg]
    for r in syn.rates:
        by.setdefault(r.curve_date, []).append(r)
    curves = {d: RateCurve.from_rows(v) for d, v in by.items()}
    pit = research_store(cal, syn.quotes, syn.underlyings, syn.dividends)

    def divs(q):  # type: ignore[no-untyped-def]
        close = cal.option_close_utc(q.expiry, q.root, expiring=True)
        return pricing_dividends(pit.view(q.quote_ts), "SPY", q.quote_ts, close)[0]

    def carry(q, u):  # type: ignore[no-untyped-def]
        T = (cal.option_close_utc(q.expiry, q.root, expiring=True) - q.quote_ts).total_seconds()
        r = curves[q.trade_date].rate(T / YEAR_SECONDS)
        if q.underlying == "SPY":
            return CarryInputs(r, 0.0, divs(q))
        return CarryInputs(r, cfg.spx_yield, ())  # the generator's yield (synthetic only)

    res = screen(syn.quotes, syn.underlyings, extra_checks=[bound_check(carry, cal)])
    if ART.exists():
        shutil.rmtree(ART)
    st = ParquetStore(
        ART / "store", load_registry(ROOT / "data" / "licences.toml"), clock=lambda: CREATED
    )
    for table, rows in (
        ("option_quotes", syn.quotes),
        ("underlying_quotes", syn.underlyings),
        ("rejections", res.rows),
        ("dividends", syn.dividends),
        ("rates", syn.rates),
    ):
        st.write(table, rows)
    m = build_manifest(st, "synthetic_chains", CREATED)
    mpath = write_manifest(m, ART / "manifest.json")
    verify_manifest(st, mpath)
    rep = build_report(st, cal)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "synthetic_quality_report.json").write_text(
        json.dumps(rep, indent=2, sort_keys=True, default=str) + "\n"
    )
    (OUT / "synthetic_quality_report.md").write_text(render_markdown(rep))
    (OUT / "synthetic_manifest.json").write_text(
        json.dumps(asdict(m), indent=2, sort_keys=True) + "\n"
    )
    rej = {(r.snapshot_id, r.contract_id) for r in res.rows if r.severity == "reject"}
    summaries = {}
    for h in (1, 5):
        _, s = contract_targets(syn.quotes, cal, h, rej)
        summaries[f"h{h}"] = asdict(s)
    pairs = []
    for s in syn.sessions[:2]:
        eu = [q for q in syn.quotes if q.underlying == "SPX" and q.trade_date == s]
        am = [q for q in syn.quotes if q.underlying == "SPY" and q.trade_date == s]
        pairs += match_panel(cal, eu, am, syn.underlyings, curves, divs)
    panel = {
        "label": "SYNTHETIC - not market data; eep_model is a model output",
        "pairs": len(pairs),
        "targets": summaries,
        "screen_reasons": res.reasons(),
        "summary": summarize(pairs),
    }
    (OUT / "synthetic_matched_panel.json").write_text(
        json.dumps(panel, indent=2, sort_keys=True) + "\n"
    )
    print(f"quotes {len(syn.quotes)}, rejected {len(res.rejected)}, reasons {res.reasons()}")
    print(f"fingerprint {m.fingerprint}")
    print(f"targets {summaries}")
    print(f"matched pairs {len(pairs)}")


if __name__ == "__main__":
    main()
