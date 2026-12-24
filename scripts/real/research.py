"""Real-data research workflow (LOCAL ONLY, on the owner's Mac). One entry point for every
phase from the PR #12 corrections on; docs/real-data/workflow.md has the full sequence.

    uv run --no-sync python scripts/real/research.py prepare --zero-unit percent
    uv run --no-sync python scripts/real/research.py fingerprints --zero-unit percent
    uv run --no-sync python scripts/real/research.py smoke --zero-unit percent [--sessions 260]
    uv run --no-sync python scripts/real/research.py draft --zero-unit percent --prefix REAL-10A-DEV
    uv run --no-sync python scripts/real/research.py register \
        --registration configs/real/drafts/REAL-10A-DEV-H1.toml
    uv run --no-sync python scripts/real/research.py authorize --experiment REAL-10A-DEV-H1 \
        --name "Dev Golakiya" --statement "I authorize evaluating REAL-10A-DEV-H1 on 2015-2023"
    uv run --no-sync python scripts/real/research.py evaluate --zero-unit percent \
        --registration configs/real/drafts/REAL-10A-DEV-H1.toml [--rerun-reason "..."]

Paths (all git-ignored, private):
- panel: data/wrds/research/real/panel.parquet;
- registry: artifacts/real/registry.jsonl;
- reports: data/wrds/reports/local/<experiment>/<stamp>/ (private) and
  data/wrds/reports/shareable/<experiment>/<stamp>.json (aggregates, checked by
  assert_shareable).

Supporting inputs come from the validated adapters (``amopt.forecasting.real_inputs``). The
sealed holdout (2024-2025) is never read. Nothing here connects to WRDS or reads a password.
``smoke`` scores no target. ``evaluate`` refuses unless the experiment is registered,
authorized by the owner and bound to this exact code, lock, vintage and inputs.
"""

from __future__ import annotations

import argparse
import json
import resource
import sys
import time
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.data.adapters import optionmetrics_acquire as acq  # noqa: E402
from amopt.data.licensing import Purpose  # noqa: E402
from amopt.forecasting.real_data import (  # noqa: E402
    RealMarket,
    RealProtocol,
    holdout_months,
    prepare_panel,
)
from amopt.forecasting.real_inputs import supporting_inputs  # noqa: E402
from amopt.validation import real_registration as rg  # noqa: E402
from amopt.validation import real_research as rr  # noqa: E402
from amopt.validation.governance import Preregistration, Registry  # noqa: E402
from amopt.validation.runtime_spec import code_sha256, lock_sha256, validate_runtime  # noqa: E402

OUT = ROOT / "data" / "wrds"
PROTOCOL = ROOT / "configs" / "real" / "protocol.toml"
PANEL = OUT / "research" / "real" / "panel.parquet"
REG = ROOT / "artifacts" / "real" / "registry.jsonl"
LICENCES = ROOT / "data" / "licences.toml"
DRAFTS = ROOT / "configs" / "real" / "drafts"


def _protocol() -> tuple[RealProtocol, Any]:
    raw = tomllib.loads(PROTOCOL.read_text())
    return RealProtocol.from_toml(PROTOCOL), raw["splits"]


def _inputs(proto: RealProtocol, splits: Any, zero_unit: str) -> Any:
    years = range(proto.start.year, proto.validation_end.year + 1)
    return supporting_inputs(
        OUT, secids=acq.load_secids(OUT), underlyings=list(proto.underlyings),
        american=proto.american, years=years, last_day=proto.validation_end,
        yield_window=(proto.start, splits["yield_window_end"]), zero_unit=zero_unit,
    )  # fmt: skip


def _vintage() -> str:
    """The acquisition manifest of the full download (its UTC times and part hashes)."""
    m = acq._manifest_path(OUT, "full")
    return rr.file_sha256(m) if m.exists() else "missing"


def _binding(inp: Any) -> dict[str, Any]:
    return {
        "code": code_sha256(ROOT),
        "lock": lock_sha256(ROOT),
        "vintage": _vintage(),
        "inputs": {
            "panel_sha256": rr.file_sha256(PANEL),
            "inputs_sha256": rr.fingerprint_inputs(inp.fingerprint_view()),
            "protocol_sha256": rr.file_sha256(PROTOCOL),
        },
    }


def _market(proto: RealProtocol, inp: Any) -> RealMarket:
    return RealMarket.from_panel(PANEL, proto, spots=inp.spots, dividends=inp.dividends,
                                 curves=inp.curves, input_report=inp.report)  # fmt: skip


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("step", choices=["prepare", "fingerprints", "smoke", "draft", "register",
                                     "authorize", "evaluate"])  # fmt: skip
    ap.add_argument("--zero-unit", choices=["percent", "decimal"])
    ap.add_argument("--registration", type=Path)
    ap.add_argument("--experiment")
    ap.add_argument("--name")
    ap.add_argument("--statement")
    ap.add_argument("--prefix", default="REAL-10A-DEV")
    ap.add_argument("--rerun-reason")
    ap.add_argument("--resume", type=Path, help="evaluate: an incomplete run directory to resume")
    ap.add_argument("--sessions", type=int, default=260)
    return ap


def main(argv: list[str] | None = None) -> None:
    a = build_parser().parse_args(argv)
    if a.step == "register":
        p = Preregistration.from_toml(a.registration)
        errs = validate_runtime(p, rr.supported_methods())
        if errs:
            sys.exit("STOP: not registrable:\n  " + "\n  ".join(errs))
        print(json.dumps(Registry(REG).register(p), indent=1))
        return
    if a.step == "authorize":
        if a.registration is None or a.experiment is None:
            sys.exit("authorize needs --experiment and --registration (the file you reviewed)")
        print(
            json.dumps(
                rr.authorize(
                    REG,
                    a.experiment,
                    registration=a.registration,
                    by=a.name or "",
                    statement=a.statement or "",
                ),
                indent=1,
            )
        )
        return
    if a.zero_unit is None:
        sys.exit("--zero-unit is required (the owner confirmed 'percent' on the sample)")
    acq.require_licence(LICENCES, Purpose.RESEARCH)
    proto, splits = _protocol()
    inp = _inputs(proto, splits, a.zero_unit)
    proto = replace(proto, index_yield=inp.yields)
    if a.step == "prepare":
        for line in prepare_panel(OUT / "normalized", inp.spots, proto, PANEL):
            print(line, flush=True)
        (PANEL.parent / "inputs-report.json").write_text(
            json.dumps(inp.report, indent=1, default=str)
        )
        print("supporting inputs:", json.dumps(inp.report, default=str))
        return
    binding = _binding(inp)
    if a.step == "fingerprints":
        print(json.dumps(binding, indent=1))
        return
    mk = _market(proto, inp)
    if a.step == "draft":
        from amopt.data.readiness import verified_coverage

        cov = verified_coverage(OUT)
        hm = holdout_months(OUT / "normalized", proto)
        if not hm:
            raise SystemExit("the verified manifests show no holdout month with quotes")
        hold = (
            f"the sealed final holdout: {hm[0]} to {hm[-1]} ({len(hm)} months with quotes; "
            f"coverage {cov.first_month} to {cov.last_month} from the verified acquisition and "
            f"normalization manifests; empty partitions {', '.join(cov.empty) or 'none'} are "
            f"not coverage; the last month is "
            f"{'SHORT in the download' if cov.last_month_short else 'not short in the download'}"
            f"; {cov.sessions_excluded_by_rule()} early-close sessions have no quotes by rule; "
            f"coverage fingerprint "
            f"{cov.fingerprint()[:16]}); never read by the development workflow; "
            f"the development evaluation ends {proto.validation_end}"
        )
        for p in rg.draft(rg.DraftConfig(a.prefix), DRAFTS, binding=binding, days=mk.days,
                          holdout_start=mk.holdout_start, holdout=hold):  # fmt: skip
            print("validated draft (not registered):", p)
        return
    if a.step == "smoke":
        from amopt.forecasting.arch_g import G_METHODS
        from amopt.forecasting.arch_ml import ML_METHODS
        from amopt.forecasting.engine import TableCache
        from amopt.validation import forecast_eval as fe

        t0 = time.perf_counter()
        tables = TableCache(rate=float("nan"))
        last = min(a.sessions, mk.n_days) - 1
        obs = fe.observe_all(mk, tables, last)  # type: ignore[arg-type]
        print(f"observed {last + 1} sessions in {time.perf_counter() - t0:.0f} s")
        names = (*fe.METHODS_V2, *G_METHODS, *ML_METHODS)  # every implemented method
        _, failed, _, cost = fe._fit_all(mk, obs, names, last, 1)  # type: ignore[arg-type]
        print("methods fitted:", len(names), "\nfit failures:", failed)
        print("fit seconds:", {k: round(v, 2) for k, v in cost.items()})
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(f"peak memory {peak / 2**30 if sys.platform == 'darwin' else peak / 2**20:.2f} GiB")
        print("market:", json.dumps(mk.params, default=str)[:2000])
        print("no target was scored (no real-market outcome was examined)")
        return
    if a.registration is None:
        sys.exit("evaluate needs --registration")
    seeds = dict(tomllib.loads(a.registration.read_text()).get("seeds", {}))
    res = rr.run_registered(
        registration=a.registration, registry=REG, market=mk,
        actual_binding=binding | {"seeds": seeds},
        out_local=OUT / "reports" / "local", out_shareable=OUT / "reports" / "shareable",
        assert_shareable=acq.assert_shareable, rerun_reason=a.rerun_reason, progress=print,
        resume=a.resume,
    )  # fmt: skip
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
