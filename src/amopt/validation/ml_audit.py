"""Phase 9 leakage audit of fitted ML methods: controls L3, L4, L5, L7, L8 and L9 of the
Phase 2V suite (docs/phase2v/framework.md), restated for the forecasting evaluator. L1, L2
and L6 are run by ``forecast_eval.leakage_checks`` for every configured method, ML included.

- L3: open interest only with an as-of date before the trade date (OI features are built
  only for markets that supply them, through that rule);
- L4: dividends announced, or forecasts declared as such (the feature audit's dividend
  policy: declared amounts; declared, scheduled or forecast ex-dates; never realized dates);
- L5: no contract listed after the origin (every target's listing day <= origin);
- L7: no target among the features (no feature named as a target; max |corr(feature,
  target)| over training rows < 0.999);
- L8: the training sample ends at least h before the origin (last training target day <=
  fit cutoff <= origin - h);
- L9: no vendor IV or Greeks among the features (no feature with a vendor source).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from amopt.forecasting.features import DIV_T

TARGET_NAMES = ("target", "y", "mid_t_plus_h", "iv_t_plus_h", "lsc_t_plus_h")
L7_MAX_CORR = 0.999

__all__ = ["L7_MAX_CORR", "ml_audit"]


def ml_audit(
    diag: Mapping[str, Mapping[str, Any]],
    *,
    methods: Sequence[str],
    cut: int,
    origin: int,
    H: int,
    listed: Sequence[int],
) -> dict[str, Any]:
    """Per control: pass and the methods that fail. ``diag``: fit diagnostics per method;
    ``listed``: the listing days of the origin's targets."""
    out: dict[str, Any] = {}
    fails: dict[str, list[str]] = {c: [] for c in ("L3", "L4", "L5", "L7", "L8", "L9")}
    for m in methods:
        d = diag.get(m)
        if d is None:
            for c in fails:
                fails[c].append(f"{m}:not_fitted")
            continue
        fa = d.get("feature_audit", {})
        names = [f["name"] for f in fa.get("features", [])]
        if fa.get("uses_open_interest") and not fa.get("oi_rule_l3", False):
            fails["L3"].append(m)
        if fa.get("dividend_inputs") != DIV_T:
            fails["L4"].append(m)
        if any(n in TARGET_NAMES for n in names) or d.get("l7_max_abs_corr", 0.0) >= L7_MAX_CORR:
            fails["L7"].append(m)
        last = d.get("training_last_target_day")
        if last is not None and not (last <= cut <= origin - H):
            fails["L8"].append(m)
        if fa.get("vendor_iv_or_greeks"):
            fails["L9"].append(m)
    if any(day > origin for day in listed):
        fails["L5"] = list(methods)
    for c, f in fails.items():
        out[c] = {"pass": not f, "fails": sorted(f)}
    out["all_pass"] = all(v["pass"] for v in out.values())
    return out
