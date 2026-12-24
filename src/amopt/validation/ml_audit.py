"""Phase 9 leakage audit of fitted ML methods: controls L3, L4, L5, L7, L8 and L9 of the
Phase 2V suite (docs/phase2v/framework.md), restated for the forecasting evaluator. L1, L2
and L6 are run by ``forecast_eval.leakage_checks`` for every configured method, ML included.

Corrected after the PR #12 audit (docs/phase9/review-pr12.md):

* **Missing evidence fails.** Every control needs its diagnostic; an absent or malformed
  diagnostic is a failure with the reason ``missing:<key>``, never a default pass.
* **Runtime evidence, not declarations.** Point-in-time access is checked from what the code
  actually read:
  - ``fit_max_obs_day``: the latest training observation read (recorded by the evaluator's
    guard, which refuses any day after the fit cutoff);
  - ``feature_max_offset``: the latest day any feature computation read, minus that row's
    origin (recorded by the guarded accessor in ``arch_ml``, which refuses any day after the
    row's origin).

  Declared provenance and feature names remain checked, but they do not pass a control alone.
* **Correlation is supplementary.** The largest |corr(feature, target)| is reported and flags
  an affine copy of the target (>= 0.999). It is never treated as proof of independence:
  L7 needs the access evidence too.
* The evaluator audits **every evaluated fold** (``forecast_eval.evaluate``).

Controls:
- L3: open interest only with an as-of date before the trade date. The optional volume and
  open-interest features are DISABLED (``features.origin_features`` refuses them), so the
  audit requires that none is used.
- L4: dividends announced, or forecast as declared: the dividend-input policy.
- L5: no contract listed after the origin.
- L7: no target among the features: no feature named as a target; every feature read day
  <= its row's origin; the supplementary correlation below 0.999.
- L8: the training sample ends at least h before the origin: the latest training target
  day and the latest training observation read are <= the fit cutoff <= origin - h.
- L9: no vendor IV or Greeks: every feature is in the registry with a derived source.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from amopt.forecasting.features import DIV_T, FEATURES

TARGET_NAMES = ("target", "y", "mid_t_plus_h", "iv_t_plus_h", "lsc_t_plus_h")
L7_MAX_CORR = 0.999
CONTROLS = ("L3", "L4", "L5", "L7", "L8", "L9")

__all__ = ["CONTROLS", "L7_MAX_CORR", "ml_audit"]


def _num(d: Mapping[str, Any], k: str) -> float | None:
    v = d.get(k)
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def ml_audit(
    diag: Mapping[str, Mapping[str, Any]],
    *,
    methods: Sequence[str],
    cut: int,
    origin: int,
    H: int,
    listed: Sequence[int],
    failed: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Per control: pass and the failing methods with reasons. ``diag``: fit diagnostics per
    method (from ``forecast_eval._fit_all``); ``listed``: listing days of the origin's
    targets; ``failed``: methods that could not be fitted (a lookahead refusal fails L7/L8)."""
    if not methods:
        raise ValueError("ml_audit: no method to audit")
    reg = {f.name: f for f in FEATURES}
    fails: dict[str, list[str]] = {c: [] for c in CONTROLS}
    for m in methods:
        why = (failed or {}).get(m)
        if why is not None:
            tag = f"{m}:not_fitted({why[:40]})"
            for c in CONTROLS:
                fails[c].append(tag)
            continue
        d = diag.get(m)
        if not isinstance(d, Mapping):
            for c in CONTROLS:
                fails[c].append(f"{m}:missing:diagnostics")
            continue
        fa = d.get("feature_audit")
        feats = fa.get("features") if isinstance(fa, Mapping) else None
        names: list[str] = []
        if not isinstance(fa, Mapping) or not isinstance(feats, list) or not feats:
            for c in ("L3", "L4", "L7", "L9"):
                fails[c].append(f"{m}:missing:feature_audit")
        else:
            names = [str(f.get("name")) for f in feats]
            # L3: the optional features are disabled; their use (or an absent flag) fails
            if fa.get("uses_open_interest") is not False:
                fails["L3"].append(f"{m}:open_interest_used_or_unreported")
            if any(n in ("log_volume", "log_open_interest") for n in names):
                fails["L3"].append(f"{m}:optional_feature_present")
            if fa.get("dividend_inputs") != DIV_T:
                fails["L4"].append(f"{m}:dividend_policy_missing_or_different")
            if not isinstance(fa.get("vendor_iv_or_greeks"), list):
                fails["L9"].append(f"{m}:missing:vendor_iv_or_greeks")
            elif fa["vendor_iv_or_greeks"]:
                fails["L9"].append(f"{m}:vendor_features")
            bad = [n for n in names if n not in reg or reg[n].source != "derived"]
            if bad:
                fails["L9"].append(f"{m}:unregistered_or_vendor:{','.join(bad[:3])}")
        # L7: names, runtime access evidence, supplementary correlation
        if any(n in TARGET_NAMES for n in names):
            fails["L7"].append(f"{m}:target_named_feature")
        off = _num(d, "feature_max_offset")
        if off is None:
            fails["L7"].append(f"{m}:missing:feature_max_offset")
        elif off > 0:
            fails["L7"].append(f"{m}:feature_read_after_origin(+{off:g})")
        corr = _num(d, "l7_max_abs_corr")
        if corr is None and d.get("kind") != "state":
            fails["L7"].append(f"{m}:missing:l7_max_abs_corr")
        elif corr is not None and corr >= L7_MAX_CORR:
            fails["L7"].append(f"{m}:feature_is_affine_copy_of_target({corr:.4f})")
        # L8: training ends at least h before the origin (declared AND read)
        last = _num(d, "training_last_target_day")
        read = _num(d, "fit_max_obs_day")
        if last is None:
            fails["L8"].append(f"{m}:missing:training_last_target_day")
        elif last > cut:
            fails["L8"].append(f"{m}:training_target_after_cutoff")
        if read is None:
            fails["L8"].append(f"{m}:missing:fit_max_obs_day")
        elif read > cut:
            fails["L8"].append(f"{m}:read_after_cutoff")
        if cut > origin - H:
            fails["L8"].append(f"{m}:cutoff_within_h_of_origin")
    if not listed:
        fails["L5"].append("no_targets_at_origin")
    elif any(day > origin for day in listed):
        fails["L5"] += [f"{m}:target_listed_after_origin" for m in methods]
    out: dict[str, Any] = {c: {"pass": not f, "fails": sorted(f)} for c, f in fails.items()}
    out["all_pass"] = all(out[c]["pass"] for c in CONTROLS)
    return out
