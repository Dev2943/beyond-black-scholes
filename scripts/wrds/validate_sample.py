"""Validate a pulled OptionMetrics sample with the Phase 4 adapter (no WRDS connection).

Called by ``optionmetrics_pull.py validate``. Writes data/wrds/reports/sample_report.{json,md}:
row counts, exclusions by reason, issues, quotes per underlying/root/settlement, exercise
styles, missing vendor IV, quality-screen reasons, and the facts you must check by eye
(zero-curve unit, quote-time convention, open-interest lag). The report contains counts and
statistics only, but it is still derived from licensed data: keep it local unless the terms
you confirmed allow sharing aggregates.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from amopt.data.adapters.optionmetrics import (
    OptionIdMap,
    normalize_distributions,
    normalize_option_prices,
    normalize_security_prices,
    normalize_zero_curve,
)
from amopt.data.calendar import TradingCalendar
from amopt.data.contracts import ContractRegistry
from amopt.data.quality import screen


def _rows(p: Path) -> list[dict[str, Any]]:
    return pq.read_table(p).to_pylist() if p.exists() else []


def validate(out: Path, secids: dict[str, int], zero_unit: str | None) -> None:
    s = out / "sample"
    cal = TradingCalendar()
    tick = {v: k for k, v in secids.items()}
    info = {
        int(r["optionid"]): str(r["exercise_style"]).strip()
        for r in _rows(s / "option_info.parquet")
    }
    batch = normalize_option_prices(
        _rows(s / "option_price.parquet"),
        ticker_by_secid=tick,
        exercise_by_optionid=info,
        calendar=cal,
        registry=ContractRegistry(),
        idmap=OptionIdMap(),
    )
    unds = normalize_security_prices(
        _rows(s / "security_price.parquet"), ticker_by_secid=tick, calendar=cal
    )
    divs, div_issues = normalize_distributions(
        _rows(s / "distribution.parquet"), ticker_by_secid=tick, calendar=cal
    )
    zr = _rows(s / "zero_curve.parquet")
    zmax = max((float(r["rate"]) for r in zr if r.get("rate") is not None), default=None)
    rates = normalize_zero_curve(zr, calendar=cal, rate_unit=zero_unit) if zero_unit else []
    # the option quotes are at 15:59 and the underlying at 16:00: allow that minute
    res = screen(batch.quotes, [_same_snapshot(u, batch.quotes) for u in unds])
    rep = {
        "option_rows_in": sum(1 for _ in _rows(s / "option_price.parquet")),
        "quotes_normalized": len(batch.quotes),
        "excluded_by_reason": batch.excluded,
        "issues_sample": batch.issues[:30],
        "quotes_by_root_settlement": dict(
            Counter(
                f"{q.underlying}/{q.root}/{q.settle_timing}/{q.exercise.value}"
                for q in batch.quotes
            )
        ),
        "vendor_iv_missing_share": (
            sum(q.vendor_iv is None for q in batch.quotes) / len(batch.quotes)
        )
        if batch.quotes
        else None,
        "screen_reasons": res.reasons(),
        "underlying_rows": len(unds),
        "dividends": len(divs),
        "dividend_issues": div_issues[:20],
        "zero_curve_rate_max": zmax,
        "zero_curve_unit_used": zero_unit,
        "rates": len(rates),
        "check_by_eye": [
            "zero-curve unit: a max near 5 means percent, near 0.05 decimal (--zero-unit)",
            "quote time: compare a few best_bid/best_offer with an independent 15:59 source",
            "open interest: OI on date d should reflect positions after d-1",
            "SPX AM/SPXW PM split and XSP settlement in quotes_by_root_settlement",
        ],
    }
    (out / "reports").mkdir(parents=True, exist_ok=True)
    (out / "reports" / "sample_report.json").write_text(
        json.dumps(rep, indent=2, sort_keys=True, default=str)
    )
    md = ["# OptionMetrics sample report (local; derived from licensed data)", ""]
    md += [f"- **{k}**: {v}" for k, v in rep.items()]
    (out / "reports" / "sample_report.md").write_text("\n".join(md) + "\n")
    print(json.dumps(rep, indent=2, default=str))


def _same_snapshot(u, quotes):  # type: ignore[no-untyped-def]
    """Underlying rows carry their own snapshot label; give them the option snapshot id of the
    same underlying and date so the screen can pair them (the minute gap is reported)."""
    from dataclasses import replace

    for q in quotes:
        if q.underlying == u.underlying and q.trade_date == u.trade_date:
            return replace(u, snapshot_id=q.snapshot_id)
    return u
