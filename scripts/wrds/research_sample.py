"""Research workflows on the VALIDATED OptionMetrics sample, on your machine.

    uv run --no-sync python scripts/wrds/research_sample.py --zero-unit percent
    uv run --no-sync python scripts/wrds/research_sample.py --synthetic-dry-run /tmp/om-dry-run

Needs a PASS `validate` of the sample under the current specification. Writes
  data/wrds/reports/local/research_sample.json       PRIVATE (licensed-derived detail)
  data/wrds/reports/shareable/research_summary.json  aggregates only (checked: no identifiers)
and prints the shareable summary. --synthetic-dry-run builds a SIMULATED OptionMetrics-shaped
sample in the given folder (no WRDS connection, no licensed data) and runs the same workflows
on it, so every report can be seen before the real run. Nothing here is a forecast or a
backtest: five days support data engineering and calibration checks only.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.adapters.optionmetrics import COLUMNS  # noqa: E402
from amopt.data.licensing import Purpose  # noqa: E402
from amopt.data.schema import Provenance  # noqa: E402
from amopt.validation import sample_research as sr  # noqa: E402

OUT = ROOT / "data" / "wrds"
LICENCES = ROOT / "data" / "licences.toml"
YEARS = tuple(range(2015, 2026))


def _dry_run(folder: Path, cfg: sr.ResearchConfig) -> tuple[dict, dict]:  # type: ignore[type-arg]
    from amopt.validation import synthetic_optionmetrics as so

    if folder.exists():
        shutil.rmtree(folder)
    db = so.InMemoryWRDS(so.tables(n_strikes=15), COLUMNS)
    years = (2022, 2023)
    disc = acq.run_discovery(db, folder, years)
    acq.lookup_secids(db, folder, disc, ["SPY", "SPX", "XSP"])
    (folder / "secids.json").write_text(so.secids_json())
    spec = acq.AcquisitionSpec.of(acq.load_secids(folder), years=years)
    acq.download(db, folder, spec, disc, "sample")
    res = acq.validate_sample(
        folder,
        spec,
        disc,
        "percent",
        provenance=Provenance.SYNTHETIC,
        dataset_id="synthetic_optionmetrics",
    )
    acq.write_reports(folder, res)
    return sr.run(
        folder,
        spec,
        disc,
        "percent",
        provenance=Provenance.SYNTHETIC,
        dataset_id="synthetic_optionmetrics",
        config=cfg,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zero-unit", choices=["percent", "decimal"])
    ap.add_argument("--synthetic-dry-run", type=Path, metavar="FOLDER")
    ap.add_argument("--american-iv-per-day", type=int, default=300)
    ap.add_argument("--model-dates", type=int, default=2)
    ap.add_argument("--models", default="merton,heston,bates")
    a = ap.parse_args()
    cfg = sr.ResearchConfig(
        american_iv_per_day=a.american_iv_per_day,
        model_dates=a.model_dates,
        models=tuple(a.models.split(",")),
    )
    try:
        if a.synthetic_dry_run:
            out = a.synthetic_dry_run
            local, share = _dry_run(out, cfg)
        else:
            if a.zero_unit is None:
                sys.exit("give --zero-unit (the unit you confirmed at validation)")
            acq.require_licence(LICENCES, Purpose.RESEARCH)
            out = OUT
            disc = acq.require_discovery(OUT, YEARS)
            spec = acq.AcquisitionSpec.of(acq.load_secids(OUT), years=YEARS)
            local, share = sr.run(OUT, spec, disc, a.zero_unit, config=cfg)
    except acq.AcquisitionError as e:
        sys.exit(f"STOP: {e}")
    loc = out / "reports" / "local" / "research_sample.json"
    sh = out / "reports" / "shareable" / "research_summary.json"
    acq._write_json(loc, local)
    acq.assert_shareable(share)
    acq._write_json(sh, share)
    print(json.dumps(share, indent=2, default=str))
    print(f"\nLocal diagnostics (PRIVATE): {loc}\nShareable summary (aggregates only): {sh}")


if __name__ == "__main__":
    main()
