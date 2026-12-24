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
3. **economic:** its improvement over the better benchmark is at least the economic threshold
   (0.25 half-spreads of CRPS);
4. **availability and reliability:** its genuine forecasts reach at least 95% of frozen IV's
   for the style; numerical and error statuses are at most 1%; there is no lookahead
   refusal;
5. **calibration:** 80% interval coverage lies in [0.75, 0.85], and every PIT decile share
   lies in [0.05, 0.15];
6. **stability:** the improvement over the better benchmark has the same sign in at least
   two thirds of the calendar years of the evaluation;
7. **cost:** its forecast time per origin is at most 20 times frozen IV's.

Among the candidates that pass, the lowest development CRPS is selected, with ties going to
the simpler model. If none passes, the platform uses the better benchmark, and the negative
finding is reported as such. A good fit to historical prices (pricing accuracy) never enters
these criteria.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.stats import norm

__all__ = ["Criteria", "mde", "select", "style_stats"]

GENUINE_LIKE = (0, 1)  # GENUINE, FALLBACK statuses (methods.py)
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


def style_stats(rows: Sequence[Mapping[str, Any]], method: str, style: str) -> dict[str, Any]:
    """Availability, calibration and CRPS of one method on one style's eligible targets."""
    rs = [r for r in rows if r.get("style") == style]
    n = len(rs)
    st = [r["status"].get(method) for r in rs]
    gen = [r for r, s in zip(rs, st, strict=True) if s in GENUINE_LIKE and method in r]
    crps = [r[method]["crps"] for r in gen if "crps" in r[method]]
    c80 = [r[method]["c80"] for r in gen if "c80" in r[method]]
    pit = [r[method]["pit"] for r in gen if "pit" in r[method]]
    dec = (np.histogram(pit, bins=10, range=(0, 1))[0] / max(len(pit), 1)).tolist() if pit else []
    return {
        "eligible": n,
        "genuine": len(gen),
        "bad_status_share": sum(1 for s in st if s in (NUMERICAL, ERROR)) / max(n, 1),
        "crps_hs": float(np.mean(crps)) if crps else math.nan,
        "coverage80": float(np.mean(c80)) if c80 else math.nan,
        "pit_deciles": dec,
    }


def _yearly_sign(
    rows: Sequence[Mapping[str, Any]],
    cand: str,
    bench: str,
    style: str,
    year_of: Callable[[int], int],
) -> tuple[float, int]:
    """Share of calendar years whose matched mean CRPS difference is negative, and the
    number of years with data."""
    by: dict[int, list[float]] = defaultdict(list)
    for r in rows:
        if r.get("style") != style:
            continue
        s = r["status"]
        if (
            s.get(cand) in GENUINE_LIKE
            and s.get(bench) in GENUINE_LIKE
            and cand in r
            and bench in r
        ):
            by[year_of(int(r["t"]))].append(r[cand]["crps"] - r[bench]["crps"])
    if not by:
        return 0.0, 0
    return sum(1 for v in by.values() if np.mean(v) < 0) / len(by), len(by)


def select(
    runs: Mapping[int, Mapping[str, Any]],
    *,
    candidates: Sequence[str],
    styles: Sequence[str] = ("european", "american"),
    year_of: Callable[[int], int],
    criteria: Criteria = Criteria(),
) -> dict[str, Any]:
    """``runs``: per horizon, a VALID governed run's ``results.json`` content (``tests``,
    ``rows``, ``fold_audit``, ``summary``, ``status``; ``numerical`` counters optional)."""
    cr = criteria
    for H in cr.horizons:
        if H not in runs:
            raise ValueError(f"no run for h = {H}: selection needs every primary horizon")
        if runs[H].get("status") != "VALID":
            raise ValueError(f"the h = {H} run is not VALID: nothing can be selected from it")
    out: dict[str, Any] = {"criteria": cr.__dict__, "styles": {}}
    for style in styles:
        res: dict[str, Any] = {}
        for c in candidates:
            cond: dict[str, Any] = {}
            ok = True
            for H in cr.horizons:
                run = runs[H]
                rows = run["rows"]
                tests = [
                    t for t in run["tests"] if t.get("candidate") == c and t.get("style") == style
                ]
                fam = len(run["tests"])
                stats = {m: style_stats(rows, m, style) for m in (c, *cr.benchmarks)}
                best_b = min(cr.benchmarks, key=lambda b: stats[b]["crps_hs"])
                h_ok: dict[str, Any] = {}
                for b in cr.benchmarks:
                    t = next((x for x in tests if x.get("benchmark") == b), None)
                    if t is None:
                        h_ok[f"tested_vs_{b}"] = False
                        continue
                    md, stat = t.get("mean_diff"), t.get("stat")
                    se = abs(md / stat) if md is not None and stat not in (None, 0) else math.inf
                    m_ = mde(se, alpha=cr.alpha, family_size=fam, power=cr.power)
                    h_ok[f"beats_{b}"] = bool(t.get("reject_holm") and md is not None and md < 0)
                    h_ok[f"powered_vs_{b}"] = bool(
                        (t.get("n_eff_dates") or 0) >= cr.min_eff_dates
                        and m_
                        <= max(
                            cr.economic_threshold, cr.economic_relative * stats[best_b]["crps_hs"]
                        )
                    )
                    h_ok[f"mde_vs_{b}"] = m_
                improvement = stats[best_b]["crps_hs"] - stats[c]["crps_hs"]
                econ = max(cr.economic_threshold, cr.economic_relative * stats[best_b]["crps_hs"])
                h_ok["economic_threshold"] = econ
                h_ok["improvement_over_best_benchmark"] = improvement
                h_ok["economic"] = bool(improvement >= econ)
                fz = stats["frozen_iv"]["genuine"] if "frozen_iv" in stats else 0
                h_ok["availability"] = bool(
                    stats[c]["genuine"] >= cr.coverage_vs_frozen * fz and fz > 0
                )
                h_ok["reliability"] = bool(
                    stats[c]["bad_status_share"] <= cr.bad_status_share
                    and not (run.get("numerical") or {}).get(f"{c}:lookahead")
                )
                cov = stats[c]["coverage80"]
                dec = stats[c]["pit_deciles"]
                h_ok["calibration"] = bool(
                    cr.cov80[0] <= cov <= cr.cov80[1]
                    and dec
                    and all(cr.pit_decile[0] <= x <= cr.pit_decile[1] for x in dec)
                )
                share, years = _yearly_sign(rows, c, best_b, style, year_of)
                h_ok["stability"] = bool(years >= 2 and share >= cr.year_consistency)
                ms = run.get("numerical") or {}
                tf = ms.get("frozen_iv:forecast_ms")
                tc = ms.get(f"{c}:forecast_ms")
                h_ok["cost"] = bool(
                    tf is None or tc is None or tc <= cr.time_vs_frozen * max(tf, 1e-9)
                )
                h_ok["stats"] = stats[c]
                passed = all(v for k, v in h_ok.items() if isinstance(v, bool))
                h_ok["pass"] = passed
                ok = ok and passed
                cond[f"h{H}"] = h_ok
            res[c] = {"pass": ok, "conditions": cond}
        passing = [c for c, v in res.items() if v["pass"]]

        def crps1(c: str, res: dict[str, Any] = res) -> float:
            return float(res[c]["conditions"][f"h{cr.horizons[0]}"]["stats"]["crps_hs"])

        rank = {m: i for i, m in enumerate(cr.complexity)}
        chosen = (
            min(passing, key=lambda c: (round(crps1(c), 6), rank.get(c, 99))) if passing else None
        )
        b_stats = {b: style_stats(runs[cr.horizons[0]]["rows"], b, style) for b in cr.benchmarks}
        fallback = min(cr.benchmarks, key=lambda b: b_stats[b]["crps_hs"])
        out["styles"][style] = {
            "candidates": res,
            "selected": chosen,
            "platform_forecast": chosen or f"benchmark:{fallback}",
            "finding": (
                "a candidate passed every registered criterion"
                if chosen
                else "no candidate passed: the better benchmark is used (a negative finding)"
            ),
        }
    return out
