"""Phase 10A model selection on the development period (docs/phase10/acceptance-protocol.md).

``select`` applies the registered acceptance criteria to VALID governed runs, one per
horizon. It works separately for each exercise style and returns every condition with its
value, so a rejection is explained. A candidate is SELECTED for a style only if, at EVERY
primary horizon (1 and 5):

1. **statistical:** it beats each benchmark (probabilistic persistence and frozen IV):
   Holm-rejected, negative mean CRPS difference over matched genuine targets;
2. **power:** the comparison has at least ``min_eff_dates`` effective dates, and its minimum
   detectable effect (MDE) at the registered power is at most the economic threshold;
   otherwise a non-rejection is not evidence of equality and nothing is selected on it;
3. **economic:** its improvement over the better benchmark reaches the economic threshold
   (the larger of 10% of that benchmark's CRPS and 0.25 half-spreads);
4. **availability and reliability:** its GENUINE forecasts reach at least 95% of frozen IV's
   genuine forecasts for the style; numerical and error statuses are at most 1%; the
   lookahead counter is recorded and zero;
5. **calibration:** on its genuine forecasts, 80% interval coverage lies in [0.75, 0.85],
   and every PIT decile share lies in [0.05, 0.15];
6. **stability:** the matched improvement over the better benchmark has the same sign in at
   least two thirds of the calendar years of the evaluation;
7. **cost:** its recorded forecast time is at most 20 times frozen IV's.

**Genuine predictions only (PR #13 F2).** A FALLBACK forecast is the method declining to
predict and substituting something simpler. It is counted and reported
(``fallback_share``), but never counts as the method's own prediction in any criterion.

**Matched comparisons (PR #13 F3).** Economic improvements, the choice of the better
benchmark, the stability years and the ranking of passing candidates all use the SAME
targets for every method compared: those where all of them made a genuine forecast. They
are weighted like the DM tests: equal weight per underlying within a date, then equal
weight per date (``inference.date_level`` with ``forecast_eval.chain_codes``). A candidate
cannot gain by forecasting an easier subset of contracts, or a date with more contracts.

**Evidence is required (PR #13 F4).** Every measurement a criterion needs must be present
in the run: the tests with their statistics, the eligible rows, and the recorded counters
(``<method>:forecast_ms`` and ``<method>:lookahead`` for the candidate and frozen IV). A
missing measurement FAILS the criterion it supports and is listed under
``missing_evidence``; it never passes by default.

Among the candidates that pass, the lowest matched development CRPS is selected (the first
primary horizon, then the next), over the targets common to every passing candidate and both
benchmarks, with ties going to the simpler model. If none passes, or the passing candidates
cannot be ranked on matched targets, the platform uses the better benchmark, and the finding
is reported as such. A good fit to historical prices (pricing accuracy) never enters these
criteria.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.stats import norm

from amopt.validation.forecast_eval import chain_codes
from amopt.validation.inference import date_level

__all__ = ["Criteria", "matched_date_losses", "mde", "select", "style_stats"]

GENUINE, FALLBACK = 0, 1  # statuses (amopt.forecasting.methods)
NUMERICAL, ERROR = 3, 5


@dataclass(frozen=True)
class Criteria:
    horizons: tuple[int, ...] = (1, 5)
    benchmarks: tuple[str, ...] = ("persistence_dist", "frozen_iv")
    alpha: float = 0.05
    power: float = 0.8
    min_eff_dates: int = 250
    economic_threshold: float = 0.25  # absolute floor, half-spreads of CRPS
    #: the roadmap's provisional relative threshold (REQ-L11): at least 10% of the better
    #: benchmark's CRPS; the economic threshold is the larger of the two
    economic_relative: float = 0.10
    coverage_vs_frozen: float = 0.95
    bad_status_share: float = 0.01
    cov80: tuple[float, float] = (0.75, 0.85)
    pit_decile: tuple[float, float] = (0.05, 0.15)
    year_consistency: float = 2 / 3
    time_vs_frozen: float = 20.0
    #: tie-break: simpler first
    complexity: tuple[str, ...] = (
        "frozen_iv",
        "sticky_strike",
        "sticky_moneyness",
        "historical_joint",
        "garch",
        "ml_resid_ridge",
        "ml_direct_ridge",
        "g_lsc_boot",
        "ml_resid_gbdt",
    )


def mde(se: float, *, alpha: float, family_size: int, power: float) -> float:
    """Minimum detectable mean difference of a two-sided test at the first (strictest) Holm
    step, alpha / m, with the given power: (z_{1 - alpha/(2m)} + z_power) * se."""
    if not (se > 0 and math.isfinite(se)):
        return math.inf
    return float((norm.ppf(1 - alpha / (2 * family_size)) + norm.ppf(power)) * se)


def _genuine(r: Mapping[str, Any], m: str) -> bool:
    return r["status"].get(m) == GENUINE and m in r and "crps" in r[m]


def style_stats(rows: Sequence[Mapping[str, Any]], method: str, style: str) -> dict[str, Any]:
    """Availability and calibration of one method on one style's eligible targets, from its
    GENUINE forecasts only. Fallbacks are counted separately. ``own_crps_hs`` is the mean
    over the method's own genuine targets: descriptive only, never used to compare methods
    (comparisons use :func:`matched_date_losses`)."""
    rs = [r for r in rows if r.get("style") == style]
    n = len(rs)
    st = [r["status"].get(method) for r in rs]
    gen = [r for r in rs if _genuine(r, method)]
    crps = [r[method]["crps"] for r in gen]
    c80 = [r[method]["c80"] for r in gen if "c80" in r[method]]
    pit = [r[method]["pit"] for r in gen if "pit" in r[method]]
    dec = (np.histogram(pit, bins=10, range=(0, 1))[0] / len(pit)).tolist() if pit else []
    return {
        "eligible": n,
        "genuine": len(gen),
        "fallback": sum(1 for s in st if s == FALLBACK),
        "fallback_share": sum(1 for s in st if s == FALLBACK) / max(n, 1),
        "bad_status_share": sum(1 for s in st if s in (NUMERICAL, ERROR)) / max(n, 1),
        "own_crps_hs": float(np.mean(crps)) if crps else math.nan,
        "coverage80": float(np.mean(c80)) if c80 else math.nan,
        "coverage80_n": len(c80),
        "pit_deciles": dec,
    }


I64 = NDArray[np.int64]
F64 = NDArray[np.float64]


def matched_date_losses(
    rows: Sequence[Mapping[str, Any]], methods: Sequence[str], style: str
) -> tuple[I64, dict[str, F64], int]:
    """Date-level CRPS of each method over the targets where EVERY method made a genuine
    forecast, weighted as the DM tests weigh them. Returns (dates, {method: loss per date},
    number of matched targets)."""
    rs = [r for r in rows if r.get("style") == style and all(_genuine(r, m) for m in methods)]
    if not rs:
        return np.array([], np.int64), {m: np.array([]) for m in methods}, 0
    t = np.array([r["t"] for r in rs])
    u = chain_codes([r["u"] for r in rs])
    out: dict[str, F64] = {}
    dates = np.array([], np.int64)
    for m in methods:
        dates, out[m] = date_level(t, np.array([r[m]["crps"] for r in rs]), u)
    return dates, out, len(rs)


def _yearly_sign(
    dates: I64,
    diff: F64,
    year_of: Callable[[int], int],
) -> tuple[float, int]:
    """Share of calendar years whose mean date-level difference is negative, and the number
    of years with data."""
    by: dict[int, list[float]] = defaultdict(list)
    for d, x in zip(dates.tolist(), diff.tolist(), strict=True):
        by[year_of(int(d))].append(x)
    if not by:
        return 0.0, 0
    return sum(1 for v in by.values() if np.mean(v) < 0) / len(by), len(by)


_TEST_KEYS = ("mean_diff", "stat", "n_eff_dates", "reject_holm")


def _counter(run: Mapping[str, Any], key: str, missing: list[str]) -> float | None:
    num = run.get("numerical")
    if not isinstance(num, Mapping):
        missing.append("numerical")
        return None
    v = num.get(key)
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        missing.append(f"numerical:{key}")
        return None
    return float(v)


def _horizon_conditions(
    run: Mapping[str, Any],
    c: str,
    style: str,
    year_of: Callable[[int], int],
    cr: Criteria,
) -> dict[str, Any]:
    rows = run["rows"]
    missing: list[str] = []
    h: dict[str, Any] = {}
    stats = {m: style_stats(rows, m, style) for m in (c, *cr.benchmarks)}
    if stats[c]["eligible"] == 0:
        missing.append(f"rows:{style}")
    # matched: candidate and BOTH benchmarks genuine on the same targets
    dates, loss, n_matched = matched_date_losses(rows, (c, *cr.benchmarks), style)
    h["matched_targets"], h["matched_dates"] = n_matched, int(dates.size)
    if n_matched == 0:
        missing.append("matched_targets")
        best_b, econ, improvement = cr.benchmarks[-1], math.inf, math.nan
    else:
        mean = {m: float(np.mean(v)) for m, v in loss.items()}
        best_b = min(cr.benchmarks, key=lambda b: mean[b])
        econ = max(cr.economic_threshold, cr.economic_relative * mean[best_b])
        improvement = mean[best_b] - mean[c]
        h["matched_crps_hs"] = mean
    h["better_benchmark"] = best_b
    h["economic_threshold"] = econ
    h["improvement_over_best_benchmark"] = improvement
    h["economic"] = bool(n_matched > 0 and improvement >= econ)
    tests = [t for t in run["tests"] if t.get("candidate") == c and t.get("style") == style]
    fam = len(run["tests"])
    for b in cr.benchmarks:
        t = next((x for x in tests if x.get("benchmark") == b), None)
        if t is None:
            missing.append(f"test:{c}-{b}")
            h[f"beats_{b}"] = h[f"powered_vs_{b}"] = False
            continue
        absent = [k for k in _TEST_KEYS if t.get(k) is None]
        if absent:
            missing += [f"test:{c}-{b}:{k}" for k in absent]
        md, stat = t.get("mean_diff"), t.get("stat")
        se = abs(md / stat) if md is not None and stat not in (None, 0) else math.inf
        m_ = mde(se, alpha=cr.alpha, family_size=fam, power=cr.power)
        h[f"mde_vs_{b}"] = m_
        h[f"beats_{b}"] = bool(t.get("reject_holm") is True and md is not None and md < 0)
        n_eff = t.get("n_eff_dates")
        h[f"powered_vs_{b}"] = bool(n_eff is not None and n_eff >= cr.min_eff_dates and m_ <= econ)
    fz = stats["frozen_iv"]["genuine"] if "frozen_iv" in stats else 0
    if fz == 0:
        missing.append("frozen_iv:genuine")
    h["availability"] = bool(fz > 0 and stats[c]["genuine"] >= cr.coverage_vs_frozen * fz)
    look = _counter(run, f"{c}:lookahead", missing)
    h["reliability"] = bool(
        stats[c]["eligible"] > 0
        and stats[c]["bad_status_share"] <= cr.bad_status_share
        and look is not None
        and look == 0
    )
    cov, dec = stats[c]["coverage80"], stats[c]["pit_deciles"]
    if not dec or not math.isfinite(cov):
        missing.append(f"{c}:calibration")
    h["calibration"] = bool(
        math.isfinite(cov)
        and cr.cov80[0] <= cov <= cr.cov80[1]
        and dec
        and all(cr.pit_decile[0] <= x <= cr.pit_decile[1] for x in dec)
    )
    if n_matched:
        share, years = _yearly_sign(dates, loss[c] - loss[best_b], year_of)
    else:
        share, years = 0.0, 0
    h["stability_share"], h["stability_years"] = share, years
    h["stability"] = bool(years >= 2 and share >= cr.year_consistency)
    tc = _counter(run, f"{c}:forecast_ms", missing)
    tf = _counter(run, "frozen_iv:forecast_ms", missing)
    h["cost"] = bool(tc is not None and tf is not None and tc <= cr.time_vs_frozen * max(tf, 1.0))
    h["stats"] = stats[c]
    h["missing_evidence"] = sorted(set(missing))
    h["pass"] = all(v for k, v in h.items() if isinstance(v, bool))
    return h


def _rank(
    runs: Mapping[int, Mapping[str, Any]], passing: Sequence[str], style: str, cr: Criteria
) -> tuple[list[str], dict[str, Any]]:
    """Passing candidates ordered by matched CRPS over the targets common to all of them and
    both benchmarks (first primary horizon, then the next), ties to the simpler model.
    Empty if any horizon has fewer than ``min_eff_dates`` common matched dates."""
    rank = {m: i for i, m in enumerate(cr.complexity)}
    info: dict[str, Any] = {}
    keys: dict[str, list[float]] = {c: [] for c in passing}
    for H in cr.horizons:
        dates, loss, n = matched_date_losses(runs[H]["rows"], (*passing, *cr.benchmarks), style)
        info[f"h{H}"] = {"common_matched_targets": n, "common_matched_dates": int(dates.size),
                         "crps_hs": {m: float(np.mean(v)) if v.size else math.nan
                                     for m, v in loss.items()}}  # fmt: skip
        if dates.size < cr.min_eff_dates:
            return [], info
        for c in passing:
            keys[c].append(round(float(np.mean(loss[c])), 6))
    return sorted(passing, key=lambda c: (*keys[c], rank.get(c, 99))), info


def select(
    runs: Mapping[int, Mapping[str, Any]],
    *,
    candidates: Sequence[str],
    styles: Sequence[str] = ("european", "american"),
    year_of: Callable[[int], int],
    criteria: Criteria = Criteria(),
) -> dict[str, Any]:
    """``runs``: per horizon, a VALID governed run's ``results.json`` content (``horizon``,
    ``tests``, ``rows``, ``numerical``, ``status``). Check that the runs belong together
    first (``real_research.check_selection_runs``)."""
    cr = criteria
    for H in cr.horizons:
        if H not in runs:
            raise ValueError(f"no run for h = {H}: selection needs every primary horizon")
        run = runs[H]
        if run.get("status") != "VALID":
            raise ValueError(f"the h = {H} run is not VALID: nothing can be selected from it")
        if run.get("horizon") != H:
            raise ValueError(
                f"the run given for h = {H} was evaluated at horizon {run.get('horizon')!r}"
            )
        for k in ("rows", "tests"):
            if not isinstance(run.get(k), list):
                raise ValueError(f"the h = {H} run has no {k}: the selection evidence is missing")
    out: dict[str, Any] = {"criteria": cr.__dict__, "styles": {}}
    for style in styles:
        res: dict[str, Any] = {}
        for c in candidates:
            cond = {f"h{H}": _horizon_conditions(runs[H], c, style, year_of, cr)
                    for H in cr.horizons}  # fmt: skip
            res[c] = {"pass": all(v["pass"] for v in cond.values()), "conditions": cond}
        passing = [c for c, v in res.items() if v["pass"]]
        order, ranking = _rank(runs, passing, style, cr) if passing else ([], {})
        chosen = order[0] if order else None
        H0 = cr.horizons[0]
        bd, bl, _ = matched_date_losses(runs[H0]["rows"], cr.benchmarks, style)
        fallback = (
            min(cr.benchmarks, key=lambda b: float(np.mean(bl[b]))) if bd.size else "frozen_iv"
        )
        if chosen:
            finding = "a candidate passed every registered criterion"
        elif passing:
            finding = ("candidates passed, but too few targets are common to all of them to rank "
                       "them on matched observations: the better benchmark is used")  # fmt: skip
        else:
            finding = "no candidate passed: the better benchmark is used (a negative finding)"
        out["styles"][style] = {
            "candidates": res,
            "passing": passing,
            "ranking": {"order": order, **ranking},
            "selected": chosen,
            "platform_forecast": chosen or f"benchmark:{fallback}",
            "finding": finding,
        }
    return out
