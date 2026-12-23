"""Eligibility rules and the real-data research workflows, on SIMULATED OptionMetrics-shaped
data (amopt.validation.synthetic_optionmetrics; no licensed data)."""

from __future__ import annotations

import dataclasses
import json
from datetime import date
from pathlib import Path

import pytest

from amopt.data.adapters import optionmetrics_acquire as acq
from amopt.data.adapters.optionmetrics import COLUMNS
from amopt.data.schema import Provenance, RejectionRow
from amopt.validation import eligibility as el
from amopt.validation import sample_research as sr
from amopt.validation import synthetic_optionmetrics as so

pytestmark = pytest.mark.integration


def _sample(tmp_path: Path, n_strikes: int = 11) -> tuple[Path, dict, acq.AcquisitionSpec]:  # type: ignore[type-arg]
    db = so.InMemoryWRDS(so.tables(n_strikes=n_strikes, fd_grid=120), COLUMNS)
    out = tmp_path / "wrds"
    disc = acq.run_discovery(db, out, (2022, 2023))
    acq.lookup_secids(db, out, disc, ["SPY", "SPX", "XSP"])
    (out / "secids.json").write_text(so.secids_json())
    spec = acq.AcquisitionSpec.of(acq.load_secids(out), years=(2022, 2023))
    acq.download(db, out, spec, disc, "sample")
    res = acq.validate_sample(out, spec, disc, "percent", provenance=Provenance.SYNTHETIC,
                              dataset_id="synthetic_optionmetrics")  # fmt: skip
    acq.write_reports(out, res)
    assert res.status == "PASS", res.failures
    return out, disc, spec


def test_eligibility_keeps_every_reason_and_differs_by_purpose(tmp_path: Path) -> None:
    out, disc, spec = _sample(tmp_path, n_strikes=7)
    quotes, spot, *_rest, rows = sr._load(out, spec, disc, "percent", Provenance.SYNTHETIC,
                                         "synthetic_optionmetrics")  # fmt: skip
    q = next(x for x in quotes if x.root == "SPXW" and x.right.value == "C")
    zero = dataclasses.replace(q, bid=0.0, open_interest=0)
    reasons = el.assess([zero], [], el.rules_for("calibration", "strict"), spot=spot)[0].reasons
    assert "zero_bid" in reasons
    assert "no_open_interest" in reasons  # every failing rule, not only the first
    # a zero bid is not a data error: the loose forecasting variant keeps it
    assert el.assess([zero], [], el.rules_for("forecasting", "loose"), spot=spot)[0].eligible
    rej = RejectionRow(q.dataset_id, q.provenance, q.snapshot_id, q.contract_id, q.trade_date,
                       q.underlying, "crossed", "reject", "bid > ask")  # fmt: skip
    for purpose in el.PURPOSES:
        for variant in el.VARIANTS:
            r = el.assess([q], [rej], el.rules_for(purpose, variant), spot=spot)[0]
            assert not r.eligible
            assert "screen_reject" in r.reasons
    # a contract that does not outlive the forecast horizon is not a forecasting target
    near = dataclasses.replace(q, expiry=date(2023, 3, 17), trade_date=date(2023, 3, 15))
    assert (
        "too_close_to_expiry"
        in el.assess([near], [], el.rules_for("forecasting", "base", horizon_days=5), spot=spot)[
            0
        ].reasons
    )
    s = el.summarize(el.assess(quotes, rows, el.rules_for("calibration", "base"), spot=spot))
    assert s["quotes"] == int(str(s["eligible"])) + int(str(s["excluded"]))
    with pytest.raises(ValueError, match="unknown"):
        el.rules_for("trading", "base")


def test_research_workflows_run_end_to_end_and_share_only_aggregates(tmp_path: Path) -> None:
    out, disc, spec = _sample(tmp_path)
    cfg = sr.ResearchConfig(american_iv_per_day=8, fd_grid=100, models=("heston",),
                            model_dates=1, surface_days=1)  # fmt: skip
    local, share = sr.run(out, spec, disc, "percent", provenance=Provenance.SYNTHETIC,
                          dataset_id="synthetic_optionmetrics", config=cfg)  # fmt: skip
    acq.assert_shareable(share)
    assert share["contracts"]["verified"] is True
    assert share["implied_vol"]["european_computed"] > 0
    assert share["implied_vol"]["american_computed"] > 0
    assert share["carry"]["parity_forwards"] > 0
    assert share["surfaces"]["SPX/base"]["fitted"] == 1
    assert share["models"]["heston"]["success"] == 1.0
    # the Heston truth is recovered out of sample (synthetic data from a Heston truth)
    assert share["models"]["heston"]["held_out_iv_rmse"] < 0.002
    assert set(share["cost"]["seconds"]) >= {"american_iv", "surfaces", "models"}
    assert "SYNTHETIC_OR_OBSERVED" in local
    json.dumps(share)


def test_the_workflows_refuse_an_unvalidated_sample(tmp_path: Path) -> None:
    out, disc, spec = _sample(tmp_path, n_strikes=5)
    (out / acq.VALIDATION_RECORD).unlink()
    with pytest.raises(acq.AcquisitionError, match="no PASS validation"):
        sr.run(out, spec, disc, "percent")
