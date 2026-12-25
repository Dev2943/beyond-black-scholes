"""The pre-registered SPY dividend sensitivity analysis (Phase 10A readiness, owner's
approval of 2026-12-25).

Three SPY distribution rows have an invalid declaration date (the undocumented 1900-01-01
placeholder). The adapter excludes them and never re-dates them (hotfix H2), and none of
them has a kept dividend on the same ex-date: the market does not know these three
dividends. The primary experiment is unchanged. This SECONDARY analysis repeats the
registered SPY (American) comparisons without the rows a missing dividend could have
touched, to show whether the primary result depends on them.

**The window.** A dividend matters to a SPY valuation only between the session it becomes
public and its ex-date. The affected dividends' declaration dates are unknown and are not
invented. Instead, the window length L is the longest declaration lead observed among the
kept SPY dividends: the sessions from the first session a dividend was public to its
ex-date. A comparison row at origin t with horizon H spans the sessions t..t + H (origin
observation, frozen schedules, target observation). It is excluded when that span meets
[E - L, E] for a lost ex-date session E, that is when E - L - H <= t <= E. Not excluded:
the unadjusted ex-day return of each lost dividend, one return among the development
sessions, which later fits keep; this is stated in the registration.

**Retrospective, not forecasting performance.** Choosing the windows uses information no
forecaster had at the forecast time: that these dividends are missing from the data. The
analysis is therefore reported beside the primary results and labelled as such, has its own
Holm family (the registered American-style primary comparisons, within this analysis only),
and is never used for model selection.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from amopt.data.calendar import TradingCalendar

__all__ = ["SECTION", "excluded_origins", "registration_section", "run_sensitivity", "spec_of"]

SECTION = "spy_dividends"
KIND = "retrospective sensitivity analysis (secondary; never used for selection)"


def registration_section(
    lost_ex_dates: Sequence[date],
    kept: Sequence[tuple[date, float, date]],
    *,
    period: tuple[date, date],
    underlying: str = "SPY",
    cal: TradingCalendar | None = None,
) -> dict[str, Any] | None:
    """The registration's ``[sensitivity.spy_dividends]`` content, or None if no dividend is
    lost. ``kept``: the underlying's kept dividends as (ex date, amount, first public
    session), from the validated adapters. ``period``: the development sessions' first and
    last day; a lost dividend outside it cannot touch a row and is only counted."""
    if not lost_ex_dates:
        return None
    inside = [d for d in lost_ex_dates if period[0] <= d <= period[1]]
    outside = len(lost_ex_dates) - len(inside)
    cal = cal or TradingCalendar()
    leads = [len(cal.sessions(known, ex)) - 1 for ex, _a, known in kept if known <= ex]
    if not leads:
        raise ValueError(f"no kept {underlying} dividend gives a declaration lead: no window")
    L = max(leads)
    return {
        "id": "SENS-SPY-DIV",
        "kind": KIND,
        "underlying": underlying,
        "style": "american",
        "lost_ex_dates": [d.isoformat() for d in sorted(inside)],
        "lost_outside_period": outside,
        "declaration_lead_sessions": int(L),
        "lead_basis": f"the longest lead, in sessions from the first session the dividend was "
        f"public to its ex-date, among the {len(leads)} kept {underlying} dividends "
        f"(median {sorted(leads)[len(leads) // 2]})",
        "rule": "a comparison row of the underlying at origin t is excluded when its span "
        "[t, t + H] meets [E - L, E] for a lost ex-date session E, i.e. E - L - H <= t <= E",
        "not_excluded": "the unadjusted ex-day return of each lost dividend stays in later fits "
        "(one return among the development sessions)",
        "family": "Holm over the registered american-style primary comparisons, within this "
        "analysis only",
        "statement": "Retrospective: the windows use information no forecaster had at the "
        "forecast time (that these dividends are missing from the data). Reported beside the "
        "primary results; never used for model selection; the primary family is unchanged.",
    }


def spec_of(content: Mapping[str, Any]) -> dict[str, Any] | None:
    """The registered section, checked; None if the registration has none."""
    sec = (content.get("sensitivity") or {}).get(SECTION)
    if sec is None:
        return None
    need = ("id", "underlying", "style", "lost_ex_dates", "declaration_lead_sessions")
    missing = [k for k in need if k not in sec]
    if missing:
        raise ValueError(f"[sensitivity.{SECTION}] lacks {missing}")
    if int(sec["declaration_lead_sessions"]) < 0:
        raise ValueError(f"[sensitivity.{SECTION}] needs a declaration lead >= 0")
    return dict(sec)


def excluded_origins(spec: Mapping[str, Any], days: Sequence[date], H: int) -> set[int]:
    """Origin sessions t with E - L - H <= t <= E for a lost ex-date session E. An ex-date
    that is not a development session is an error (it cannot be placed)."""
    L = int(spec["declaration_lead_sessions"])
    pos = {d: i for i, d in enumerate(days)}
    out: set[int] = set()
    for s in spec["lost_ex_dates"]:
        e = pos.get(date.fromisoformat(s))
        if e is None:
            raise ValueError(f"lost ex-date {s} is not a development session")
        out.update(range(max(0, e - L - H), e + 1))
    return out


def run_sensitivity(
    res: Mapping[str, Any],
    spec: Mapping[str, Any],
    pairs: Sequence[tuple[str, str, str]],
    *,
    days: Sequence[date],
    H: int,
    origin_step: int,
) -> dict[str, Any]:
    """The registered comparisons ``pairs`` (hypothesis, candidate, benchmark) of the
    section's style, repeated without the excluded rows of the underlying; Holm within."""
    from amopt.validation import forecast_eval as fe

    drop = excluded_origins(spec, days, H)
    u = spec["underlying"]
    rows = res["rows"]
    kept = [r for r in rows if not (r.get("u") == u and r["t"] in drop)]
    n_drop = len(rows) - len(kept)
    tests: list[dict[str, Any]] = []
    for hid, c, b in pairs:
        got = fe.dm_family({"rows": kept}, [(c, b)], H, origin_step=origin_step,
                           style=spec["style"])  # fmt: skip
        tests += [dict(x, hypothesis=hid, style=spec["style"]) for x in got]
    fe.holm_adjust(tests)
    return {
        "id": spec["id"],
        "kind": spec.get("kind", KIND),
        "underlying": u,
        "excluded_origin_sessions": len(drop),
        "excluded_rows": n_drop,
        "rows_kept": len(kept),
        "tests": tests,
        "statement": spec.get("statement", ""),
    }
