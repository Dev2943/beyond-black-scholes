"""Acquire the OptionMetrics IvyDB US research subset from WRDS, on YOUR machine.

    uv run --with wrds python scripts/wrds/optionmetrics_pull.py <step> [options]

Steps, in order. Each one checks that the previous ones succeeded; all output goes under
data/wrds/, which git ignores. The controls live in amopt.data.adapters.optionmetrics_acquire.

  discover   map optionm tables to datasets; check the mapped columns on EVERY table the
             research years need, and year coverage. Only a clean run writes discovery.json
  authorize  record your PERSONAL authorization for local research downloads in the
             git-ignored data/wrds/authorization.json (interactive; generic: it does not
             approve any specification). Add --retain-until YYYY-MM-DD before `full`
  secids     Security_Name candidates for SPY, SPX, XSP (QQQ, IWM with --later) ->
             data/wrds/secid_candidates.parquet; then write data/wrds/secids.json yourself
  estimate   row counts of every part of the full request (auxiliary tables included) and
             option coverage per secid and year -> data/wrds/estimate.json + spec hash
  sample     download the one-week sample (same tables and filters as full)
  verify     check a download against its manifest (--mode sample|full)
  validate   normalize the sample; writes reports/local/ (keep private) and reports/shareable/
             (aggregate counts only); exits 1 unless everything required is present
  approve    bind the full acquisition to the reviewed specification (retype its hash), its
             estimate, the current discovery manifest and a PASS sample validation
  full       download 2015-2025 part by part; resumable; refuses without a matching approval

Credentials: the wrds package asks for your password (and Duo) itself and can store it in your
own ~/.pgpass. This script never reads, prints or stores a password. Set WRDS_USERNAME to skip
the username prompt.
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

import pyarrow as pa  # noqa: E402

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.licensing import Purpose  # noqa: E402

OUT = ROOT / "data" / "wrds"
LICENCES = ROOT / "data" / "licences.toml"
PRIMARY = ["SPY", "SPX", "XSP"]
LATER = ["QQQ", "IWM"]
YEARS = tuple(range(2015, 2026))


class WRDS:
    """Adapts wrds.Connection to the Connection protocol (pandas -> pyarrow)."""

    def __init__(self) -> None:
        try:
            import wrds  # type: ignore[import-not-found]
        except ImportError:
            sys.exit("run with: uv run --with wrds python scripts/wrds/optionmetrics_pull.py ...")
        self._db = wrds.Connection(wrds_username=os.environ.get("WRDS_USERNAME"))

    def list_tables(self, library: str) -> list[str]:
        return list(self._db.list_tables(library=library))

    def describe_table(self, library: str, table: str) -> list[str]:
        return [str(c) for c in self._db.describe_table(library=library, table=table)["name"]]

    def raw_sql(self, sql: str) -> pa.Table:
        return pa.Table.from_pandas(self._db.raw_sql(sql), preserve_index=False)

    def close(self) -> None:
        self._db.close()


def _spec(a: argparse.Namespace) -> acq.AcquisitionSpec:
    return acq.AcquisitionSpec.of(
        acq.load_secids(OUT), years=YEARS, sample_start=a.start, sample_end=a.end
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "step",
        choices=["discover", "authorize", "secids", "estimate", "sample", "verify",
                 "validate", "approve", "full"],
    )  # fmt: skip
    ap.add_argument("--later", action="store_true", help="include QQQ and IWM in secids")
    ap.add_argument("--start", type=date.fromisoformat, default=date(2023, 3, 13))
    ap.add_argument("--end", type=date.fromisoformat, default=date(2023, 3, 17))
    ap.add_argument("--zero-unit", choices=["percent", "decimal"])
    ap.add_argument("--mode", choices=["sample", "full"], default="sample")
    ap.add_argument("--name", help="your name, for authorize and approve")
    ap.add_argument("--spec-sha256", help="the specification hash printed by estimate")
    ap.add_argument("--retain-until", type=date.fromisoformat, help="authorize: deletion date")
    a = ap.parse_args()
    try:
        run(a)
    except acq.AcquisitionError as e:
        sys.exit(f"STOP: {e}")


def run(a: argparse.Namespace) -> None:
    if a.step == "authorize":
        print(acq.AUTH_STATEMENT, "\n")
        if input("Type AUTHORIZE to record this on this machine: ").strip() != "AUTHORIZE":
            sys.exit("not recorded")
        p = acq.record_authorization(
            OUT, a.name or "", date.today(), acq.AUTH_STATEMENT, retain_until=a.retain_until
        )
        print(f"recorded in {p} (git-ignored; not in the public licence register)")
        if a.retain_until is None:
            print("retention deadline not set: re-run with --retain-until before `full`")
        return
    if a.step == "verify":
        disc = acq.require_discovery(OUT, YEARS)
        probs = acq.verify(OUT, _spec(a), disc, a.mode)
        print("\n".join(probs) if probs else f"{a.mode}: complete and intact")
        sys.exit(1 if probs else 0)
    if a.step == "validate":
        acq.require_licence(LICENCES, Purpose.RESEARCH)
        disc = acq.require_discovery(OUT, YEARS)
        res = acq.validate_sample(OUT, _spec(a), disc, a.zero_unit)
        loc, sh = acq.write_reports(OUT, res)
        print(json.dumps(res.shareable, indent=2, default=str))
        print(f"\n{res.status}. Local diagnostics (private): {loc}\nShareable summary: {sh}")
        sys.exit(0 if res.status == "PASS" else 1)
    if a.step == "approve":
        disc = acq.require_discovery(OUT, YEARS)
        spec = _spec(a)
        acq.approve(OUT, spec, disc, a.spec_sha256 or "", a.name or "")
        print(f"approved specification {spec.sha256()}")
        return
    db: Any = WRDS()
    try:
        if a.step == "discover":
            m = acq.run_discovery(db, OUT, YEARS)
            print(f"discovery OK: {len(m['described'])} tables checked for {YEARS[0]}-{YEARS[-1]}")
            print(f"option_price years available: {m['option_price_years_available']}")
            print(f"gaps: {m['option_price_year_gaps'] or 'none'}")
        elif a.step == "secids":
            acq.require_acquisition(LICENCES, OUT)
            disc = acq.require_discovery(OUT, YEARS)
            t = acq.lookup_secids(db, OUT, disc, PRIMARY + (LATER if a.later else []))
            print(t.to_pandas().to_string())
            print("\nConfirm one secid per ticker; write data/wrds/secids.json yourself")
        elif a.step == "estimate":
            disc = acq.require_discovery(OUT, YEARS)
            spec = _spec(a)
            est = acq.estimate(db, OUT, spec, disc)
            for k, v in est["rows_by_dataset"].items():
                print(f"{k:24s} {v:>15,}")
            print(f"{'total':24s} {est['total_rows']:>15,}")
            if est["secids_without_option_rows"]:
                print(f"secids with no option rows: {est['secids_without_option_rows']}")
            print(f"\nspecification hash (retype it to approve): {spec.sha256()}")
        elif a.step in ("sample", "full"):
            acq.require_acquisition(LICENCES, OUT, need_retention=a.step == "full")
            disc = acq.require_discovery(OUT, YEARS)
            spec = _spec(a)
            if a.step == "full":
                acq.require_approval(OUT, spec, disc)
            log: list[str] = []
            try:
                acq.download(db, OUT, spec, disc, a.step, log=log)
            finally:
                print("\n".join(log))
            probs = acq.verify(OUT, spec, disc, a.step)
            print("\n".join(probs) if probs else f"{a.step}: complete and intact")
    finally:
        db.close()


if __name__ == "__main__":
    main()
