"""Leakage test suite L1-L9 (Phase 2V-B).

The nine controls, verbatim in intent from the handover (Part 4, section 3):

* L1  rerun the pipeline at origin t with all rows of published_ts > t deleted; outputs identical.
* L2  perturb future rows with random noise; outputs unchanged.
* L3  oi_date < trade date for any open interest used.
* L4  only announced dividends appear unless a forecast is explicitly enabled.
* L5  no adjusted contract or action with effective_ts or published_ts > t is visible/applied.
      (An action *announced* by t with a later effective date is legitimate information; its
      *adjustment* must not be applied before effective_ts.)
* L6  scalers, other transforms AND calibrations are fitted on the eligible training fold only
      (after purge and embargo). Review 2 (finding 2): comparing with a rerun on data truncated
      at the origin was insufficient, because evaluation-period and purged/embargoed rows can
      already be published at the origin. L6 now requires the fold (``training_eligible``):
      (a) every record a transform declares it was fitted on is eligible, and (b) the pipeline's
      own refit on a store holding ONLY eligible records of the fitted kinds reproduces every
      parameter exactly (this catches fits whose declared inputs are not what they used).
* L7  no target column appears in the feature matrix (by name or by value).
* L8  the calibration sample ends at least the embargo before the test origin.
* L9  vendor-computed implied volatility and Greeks are excluded from features unless a config
      flag marks them as diagnostic (and then they may appear only as diagnostics).

"Future" means not yet available at t: ``available_ts > t`` (publication, or the correction's
revision time; see :mod:`amopt.data.pit`).

A pipeline is anything with ``config`` (a mapping) and ``run(store, origin) -> PipelineOutput``.
The output carries an audit trail (records used, adjustments applied, calibration window,
preprocessing parameters, feature provenance), so the checks audit what was *used*, not only
what was returned. Checks L1, L2 and L6 rerun the pipeline on modified stores; the others
inspect the audit trail.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray

from amopt.core.seeds import generator
from amopt.data.pit import PITRecord, PITStore

__all__ = [
    "CHECKS",
    "CheckResult",
    "LeakageReport",
    "PipelineOutput",
    "ResearchPipeline",
    "eligible_from_fold",
    "leakage_suite",
]

VENDOR_KINDS = frozenset({"vendor_iv", "vendor_greek"})


@dataclass
class PipelineOutput:
    features: dict[str, NDArray[np.float64]]  # the model feature matrix, by column
    outputs: NDArray[np.float64]  # whatever the pipeline produces (forecasts, prices, ...)
    used_records: list[str]  # record ids read through the PIT view (its access log)
    feature_provenance: dict[str, set[str]] = field(default_factory=dict)  # column -> kinds
    diagnostics: dict[str, NDArray[np.float64]] = field(default_factory=dict)  # not model inputs
    diagnostic_provenance: dict[str, set[str]] = field(default_factory=dict)
    applied_adjustments: list[str] = field(default_factory=list)
    calibration_window: tuple[datetime, datetime] | None = None
    preprocessing_params: dict[str, NDArray[np.float64]] = field(default_factory=dict)
    #: transform / calibration name -> record ids it was fitted on (required for L6)
    fit_records: dict[str, list[str]] = field(default_factory=dict)
    trade_date: datetime | None = None  # the trading date the forecast is made on


class ResearchPipeline(Protocol):
    config: Mapping[str, Any]

    def run(self, store: PITStore, origin: datetime) -> PipelineOutput: ...

    def fit_transforms(self, store: PITStore, origin: datetime) -> dict[str, NDArray[np.float64]]:
        """Fit every transform and calibration from ``store`` alone (used by L6 with a store that
        holds only eligible training records of the fitted kinds)."""
        ...


def eligible_from_fold(
    fold: Any, dates: Sequence[datetime], fitted_kinds: Sequence[str]
) -> Callable[[PITRecord], bool]:
    """Eligibility for L6: records of ``fitted_kinds`` are eligible iff their event date is a
    training origin of ``fold`` (amopt.validation.splits.Fold, purge and embargo applied);
    records of other kinds are context and are kept."""
    train_days = {dates[i].date() for i in fold.train}
    kinds = set(fitted_kinds)

    def ok(r: PITRecord) -> bool:
        return r.kind not in kinds or r.event_ts.date() in train_days

    return ok


@dataclass(frozen=True)
class CheckResult:
    check: str
    passed: bool
    detail: str


@dataclass
class LeakageReport:
    origin: datetime
    results: list[CheckResult]

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results)

    def failed(self) -> list[str]:
        return [r.check for r in self.results if not r.passed]


def _same(a: PipelineOutput, b: PipelineOutput) -> tuple[bool, str]:
    if set(a.features) != set(b.features):
        return False, "feature columns differ"
    for k in a.features:
        if not np.array_equal(a.features[k], b.features[k], equal_nan=True):
            return False, f"feature {k!r} differs"
    if not np.array_equal(a.outputs, b.outputs, equal_nan=True):
        return False, "outputs differ"
    return True, "identical"


def _l1(p: ResearchPipeline, store: PITStore, t: datetime, base: PipelineOutput) -> CheckResult:
    ok, why = _same(base, p.run(store.without_future(t), t))
    return CheckResult("L1", ok, f"future rows deleted: {why}")


def _l2(
    p: ResearchPipeline, store: PITStore, t: datetime, base: PipelineOutput, seed: int
) -> CheckResult:
    rng = generator(seed, "leakage/L2")

    def noisy(r: PITRecord) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in r.payload.items():
            if isinstance(v, int | float) and not isinstance(v, bool):
                x = float(v)  # sign-preserving noise: prices stay positive, others shift
                out[k] = (
                    x * float(np.exp(0.5 * rng.standard_normal()))
                    if x > 0
                    else (x + float(rng.standard_normal()))
                )
            else:
                out[k] = v
        return out

    ok, why = _same(base, p.run(store.perturbed_future(t, noisy), t))
    return CheckResult("L2", ok, f"future rows perturbed: {why}")


def _used(store: PITStore, out: PipelineOutput) -> list[PITRecord]:
    by_id = {r.record_id: r for r in store.all()}
    return [by_id[i] for i in dict.fromkeys(out.used_records) if i in by_id]


def _l3(store: PITStore, t: datetime, out: PipelineOutput) -> CheckResult:
    trade = (out.trade_date or t).date()
    bad = [
        r.record_id
        for r in _used(store, out)
        if r.kind == "open_interest" and not (r.event_ts.date() < trade and r.available_ts <= t)
    ]
    return CheckResult(
        "L3",
        not bad,
        f"open interest not from before the trade date: {bad}"
        if bad
        else "every open interest used has oi_date < trade date",
    )


def _l4(p: ResearchPipeline, store: PITStore, t: datetime, out: PipelineOutput) -> CheckResult:
    allow = bool(p.config.get("allow_forecast_dividends", False))
    used = _used(store, out)
    bad = [r.record_id for r in used if r.kind == "dividend_forecast" and not allow]
    bad += [r.record_id for r in used if r.kind == "dividend_announced" and r.available_ts > t]
    return CheckResult(
        "L4",
        not bad,
        f"forecast or unannounced dividends used: {bad}"
        if bad
        else "only announced dividends used",
    )


def _l5(store: PITStore, t: datetime, out: PipelineOutput) -> CheckResult:
    used = _used(store, out)
    by_id = {r.record_id: r for r in store.all()}
    bad = [r.record_id for r in used if r.available_ts > t]
    for i in out.applied_adjustments:
        r = by_id.get(i)
        if r is None or r.effective_ts > t or r.available_ts > t:
            bad.append(i)
    return CheckResult(
        "L5",
        not bad,
        f"records not yet published, or adjustments not yet effective, were used/applied: {bad}"
        if bad
        else "no future publication used; no adjustment applied early",
    )


def _l6(
    p: ResearchPipeline,
    store: PITStore,
    t: datetime,
    base: PipelineOutput,
    eligible: Callable[[PITRecord], bool] | None,
) -> CheckResult:
    if eligible is None:
        return CheckResult(
            "L6", False, "the eligible training fold is required (training_eligible)"
        )
    by_id = {r.record_id: r for r in store.all()}
    undeclared = [k for k in base.preprocessing_params if k not in base.fit_records]
    if undeclared:
        return CheckResult("L6", False, f"fit data not declared for {undeclared}")
    bad = {
        k: [i for i in ids if i not in by_id or not eligible(by_id[i])]
        for k, ids in base.fit_records.items()
    }
    bad = {k: v for k, v in bad.items() if v}
    if bad:
        n = {k: len(v) for k, v in bad.items()}
        return CheckResult("L6", False, f"fitted on records outside the training fold: {n}")
    refit_fn = getattr(p, "fit_transforms", None)
    if refit_fn is None:
        return CheckResult("L6", False, "the pipeline cannot be refitted on the training fold")
    refit = refit_fn(PITStore(r for r in store.all() if eligible(r)), t)
    if set(refit) != set(base.preprocessing_params):
        return CheckResult("L6", False, "refit parameter sets differ")
    for k, v in base.preprocessing_params.items():
        if not np.array_equal(v, refit[k], equal_nan=True):
            return CheckResult("L6", False, f"{k!r} differs from a refit on the training fold only")
    return CheckResult("L6", True, f"{len(refit)} transforms equal refits on the training fold")


def _l7(
    out: PipelineOutput, target_names: Sequence[str], target_values: NDArray[np.float64] | None
) -> CheckResult:
    bad = [c for c in out.features if any(n in c for n in target_names)]
    bad += [c for c, k in out.feature_provenance.items() if "target" in k]
    if target_values is not None:
        tv = np.asarray(target_values, dtype=np.float64).ravel()
        for c, col in out.features.items():
            x = np.asarray(col, dtype=np.float64).ravel()
            if x.size == tv.size and x.size > 1 and np.std(x) > 0 and np.std(tv) > 0:
                if abs(np.corrcoef(x, tv)[0, 1]) > 1.0 - 1e-9:
                    bad.append(f"{c} (equals the target up to an affine map)")
            elif x.size == tv.size and np.array_equal(x, tv):
                bad.append(f"{c} (equals the target)")
    return CheckResult(
        "L7",
        not bad,
        f"target information in features: {sorted(set(bad))}"
        if bad
        else "no target column in the feature matrix",
    )


def _l8(p: ResearchPipeline, t: datetime, out: PipelineOutput, embargo: timedelta) -> CheckResult:
    if out.calibration_window is None:
        return CheckResult("L8", True, "no calibration step")
    end = out.calibration_window[1]
    ok = end <= t - embargo
    return CheckResult(
        "L8",
        ok,
        f"calibration ends {end.isoformat()}, origin - embargo {(t - embargo).isoformat()}",
    )


def _l9(p: ResearchPipeline, out: PipelineOutput) -> CheckResult:
    diag_ok = bool(p.config.get("vendor_fields_diagnostic", False))
    bad = [c for c, k in out.feature_provenance.items() if k & VENDOR_KINDS]
    unknown = [c for c in out.features if c not in out.feature_provenance]
    bad += [f"{c} (no provenance)" for c in unknown]  # unattributed columns cannot be cleared
    if not diag_ok:
        bad += [
            f"{c} (diagnostic without the flag)"
            for c, k in out.diagnostic_provenance.items()
            if k & VENDOR_KINDS
        ]
    return CheckResult(
        "L9",
        not bad,
        f"vendor IV/Greeks used as features: {bad}"
        if bad
        else "vendor IV/Greeks excluded from features",
    )


CHECKS = ("L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9")


def leakage_suite(
    pipeline: ResearchPipeline,
    store: PITStore,
    origin: datetime,
    *,
    embargo: timedelta,
    target_names: Sequence[str] = ("target",),
    target_values: NDArray[np.float64] | None = None,
    seed: int = 0,
    checks: Sequence[str] = CHECKS,
    training_eligible: Callable[[PITRecord], bool] | None = None,
) -> LeakageReport:
    """Run the requested checks at one origin."""
    base = pipeline.run(store, origin)
    run: dict[str, Callable[[], CheckResult]] = {
        "L1": lambda: _l1(pipeline, store, origin, base),
        "L2": lambda: _l2(pipeline, store, origin, base, seed),
        "L3": lambda: _l3(store, origin, base),
        "L4": lambda: _l4(pipeline, store, origin, base),
        "L5": lambda: _l5(store, origin, base),
        "L6": lambda: _l6(pipeline, store, origin, base, training_eligible),
        "L7": lambda: _l7(base, target_names, target_values),
        "L8": lambda: _l8(pipeline, origin, base, embargo),
        "L9": lambda: _l9(pipeline, base),
    }
    return LeakageReport(origin, [run[c]() for c in checks])
