"""Research workflows on the validated OptionMetrics sample (run LOCALLY by the owner).

Every step reads the validated sample through the same normalization as ``validate_sample``
and writes two kinds of output:

* LOCAL, PRIVATE diagnostics (``reports/local/research_*.json``): per date, root and expiry
  results that derive from licensed data; they stay on the owner's machine (git-ignored);
* SHAREABLE, AGGREGATE-ONLY summaries (``reports/shareable/research_summary.json``): counts,
  quantiles, error statistics and fitted-parameter summaries by underlying, checked by
  :func:`amopt.data.adapters.optionmetrics_acquire.assert_shareable` (no identifiers, no
  contract-level rows), which the confirmed permissions (research, publish_aggregates) allow.

Steps (each timed, with peak memory): data quality and liquidity; contract and settlement
verification; carry (zero curve, parity forwards against the vendor forward); independently
computed European implied volatilities (index options, parity forward) and American implied
volatilities (SPY, Phase 1D FD with the cash dividends); comparison with the vendor's implied
volatility where both exist; eligibility per purpose and variant; SVI and SSVI surface
calibration with the strict/base/loose sensitivity; Merton, Heston and Bates calibration with
a held-out expiry against BSM with the SSVI surface, with failure rates and identification
diagnostics.

A five-day sample supports data engineering and preliminary calibration checks only: nothing
here is, or is reported as, forecasting performance or a backtest.
"""

from __future__ import annotations

import math
import resource
import statistics
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from amopt.calibration.deamericanize import deamericanize
from amopt.calibration.objectives import CalPoint, group_slices
from amopt.calibration.svi_fit import fit_raw_svi, fit_ssvi
from amopt.data.adapters import optionmetrics as om
from amopt.data.adapters import optionmetrics_acquire as acq
from amopt.data.calendar import TradingCalendar
from amopt.data.carry import RateCurve, parity_forward
from amopt.data.contracts import ContractRegistry
from amopt.data.dividends import YEAR_SECONDS
from amopt.data.quality import screen
from amopt.data.schema import OptionQuote, Provenance
from amopt.models.calibrate import calibrate, iv_errors, make_quotes, model_from
from amopt.pricing.american_iv import american_implied_vol
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.iv import implied_vol
from amopt.validation import eligibility as el

__all__ = ["ResearchConfig", "run"]

EXPECTED_STYLE = {  # root -> (exercise, settlement timing) per the exchange specifications
    "SPY": ("american", "PM"),
    "SPX": ("european", "AM"),
    "SPXW": ("european", "PM"),
    "XSP": ("european", "PM"),
}
STARTS: dict[str, list[tuple[float, ...]]] = {
    "merton": [(0.15, 0.5, -0.1, 0.1), (0.1, 1.5, -0.2, 0.05)],
    "heston": [(0.03, 1.5, 0.04, 0.5, -0.6), (0.06, 3.0, 0.06, 0.8, -0.4)],
    "bates": [(0.03, 1.5, 0.04, 0.5, -0.6, 0.3, -0.1, 0.1)],
}


@dataclass(frozen=True)
class ResearchConfig:
    american_iv_per_day: int = 300  # SPY American inversions per trading day (stratified)
    fd_grid: int = 300  # FD space/time steps for American IVs
    models: tuple[str, ...] = ("merton", "heston", "bates")
    model_dates: int = 2  # trading days on which the dynamic models are calibrated
    max_quotes_per_fit: int = 160
    surface_days: int | None = None  # None: every trading day of the sample


@dataclass
class _Timer:
    seconds: dict[str, float] = field(default_factory=dict)
    rss: dict[str, float] = field(default_factory=dict)

    def run(self, name: str, fn: Callable[[], Any]) -> Any:
        t0 = time.perf_counter()
        out = fn()
        self.seconds[name] = round(time.perf_counter() - t0, 2)
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        self.rss[name] = round((r if sys.platform == "darwin" else r * 1024) / 2**20, 1)
        return out


def _q(v: Sequence[float], p: float) -> float | None:
    return float(np.quantile(np.asarray(v), p)) if len(v) else None


def _dte_bucket(d: int) -> str:
    return (
        next(
            b
            for lim, b in ((7, "0-7d"), (30, "8-30d"), (90, "31-90d"), (365, "91-365d"))
            if d <= lim
        )
        if d <= 365
        else ">365d"
    )


def _mny_bucket(k: float) -> str:
    a = abs(k)
    return "atm(<5%)" if a < 0.05 else "near(5-15%)" if a < 0.15 else "far(>15%)"


def _tau(q: OptionQuote, cal: TradingCalendar) -> float:
    close = (
        cal.option_close_utc(q.expiry, q.root, expiring=True)
        if cal.is_session(q.expiry)
        else cal.close_utc(cal.previous_session(q.expiry))
    )
    return (close - q.quote_ts).total_seconds() / YEAR_SECONDS


def _mid(q: OptionQuote) -> float | None:
    if q.bid is None or q.ask is None or q.ask <= 0:
        return None
    return 0.5 * (q.bid + q.ask)


def run(
    out: Path,
    spec: acq.AcquisitionSpec,
    discovery: Mapping[str, Any],
    zero_unit: str,
    *,
    provenance: Provenance = Provenance.OBSERVED,
    dataset_id: str = om.DATASET,
    config: ResearchConfig | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run every workflow on the validated sample; returns (local, shareable)."""
    cfg = config or ResearchConfig()
    tm = _Timer()
    rec = out / acq.VALIDATION_RECORD
    if not rec.exists() or acq._read_json(rec).get("status") != "PASS":
        raise acq.AcquisitionError("no PASS validation of the sample: run `validate` first")
    if acq._read_json(rec).get("spec_sha256") != spec.sha256():
        raise acq.AcquisitionError("the validated sample belongs to another specification")
    data = tm.run(
        "load_and_normalize", lambda: _load(out, spec, discovery, zero_unit, provenance, dataset_id)
    )
    quotes, spot, curves, divs, vendor_fwd, screen_rows = data
    local: dict[str, Any] = {"SYNTHETIC_OR_OBSERVED": provenance.value}
    share: dict[str, Any] = {"provenance": provenance.value, "trading_days": len(curves)}
    local["quality"], share["quality"] = tm.run("quality", lambda: _quality(quotes, spot))
    share["contracts"] = tm.run("contracts", lambda: _contracts(quotes))
    cal = TradingCalendar()
    fwd = tm.run("carry", lambda: _forwards(quotes, curves, cal))
    share["carry"] = _carry_summary(fwd, vendor_fwd)
    ivs, iv_fail = tm.run("european_iv", lambda: _european_ivs(quotes, fwd, spot, cal))
    am, am_fail = tm.run("american_iv", lambda: _american_ivs(quotes, spot, curves, divs, cal, cfg))
    share["implied_vol"] = {
        "european_computed": len(ivs),
        "european_failed_by_reason": dict(iv_fail),
        "american_computed": len(am),
        "american_failed_by_reason": dict(am_fail),
    }
    share["vendor_iv_comparison"] = _vendor_compare(
        quotes, {**ivs, **{k: v[0] for k, v in am.items()}}
    )
    share["eligibility"] = tm.run("eligibility", lambda: _eligibility(quotes, screen_rows, spot))
    surf_local, surf_share = tm.run(
        "surfaces",
        lambda: _surfaces(quotes, screen_rows, spot, ivs, am, fwd, cal, cfg.surface_days),
    )
    local["surfaces"], share["surfaces"] = surf_local, surf_share
    mod_local, mod_share = tm.run(
        "models", lambda: _models(quotes, screen_rows, spot, ivs, fwd, cal, cfg)
    )
    local["models"], share["models"] = mod_local, mod_share
    share["cost"] = {"seconds": tm.seconds, "peak_rss_mib": tm.rss}
    share["scope_note"] = "five-day sample: data engineering and calibration checks only"
    acq.assert_shareable(share)
    return local, share


# ----------------------------------------------------------------------------- load
def _load(
    out: Path,
    spec: acq.AcquisitionSpec,
    discovery: Mapping[str, Any],
    zero_unit: str,
    provenance: Provenance,
    dataset_id: str,
) -> tuple[Any, ...]:
    parts = {p.dataset: p.path(out) for p in acq.plan(spec, discovery, "sample")}
    tick = {s: t for t, s in spec.secids}
    cal = TradingCalendar()
    info, _ = om.option_info_by_secid(acq._rows(parts["option_info"]), tick)
    batch = om.normalize_option_prices(
        acq._rows(parts["option_price"]),
        ticker_by_secid=tick,
        info_by_secid=info,
        calendar=cal,
        registry=ContractRegistry(),
        idmap=om.OptionIdMap(),
        dataset_id=dataset_id,
        provenance=provenance,
    )
    unds = om.normalize_security_prices(
        acq._rows(parts["security_price"]),
        ticker_by_secid=tick,
        calendar=cal,
        dataset_id=dataset_id,
        provenance=provenance,
    )
    dv = om.normalize_distributions(
        acq._rows(parts["distribution"]),
        ticker_by_secid=tick,
        calendar=cal,
        dataset_id=dataset_id,
        provenance=provenance,
    )
    rates = om.normalize_zero_curve(
        acq._rows(parts["zero_curve"]),
        calendar=cal,
        rate_unit=zero_unit,
        dataset_id=dataset_id,
        provenance=provenance,
    )
    by_date: dict[date, list[Any]] = defaultdict(list)
    for r in rates:
        by_date[r.curve_date].append(r)
    curves = {d: RateCurve.from_rows(rs) for d, rs in by_date.items()}
    spot = {
        (u.underlying, u.trade_date): (u.last or 0.5 * ((u.bid or 0) + (u.ask or 0))) for u in unds
    }
    vfwd = {}
    for row in acq._rows(parts["forward_price"]):
        t = tick.get(int(row["secid"]))
        if t and row.get("forwardprice") is not None:
            key = (t, row["date"], row["expiration"], int(row.get("amsettlement") or 0))
            vfwd[key] = float(row["forwardprice"])
    res = screen(batch.quotes, [acq._same_snapshot(u, batch.quotes) for u in unds])
    return batch.quotes, spot, curves, dv.dividends, vfwd, res.rows


# -------------------------------------------------------------------------- quality
def _quality(quotes: Sequence[OptionQuote], spot: Mapping[Any, float]) -> tuple[Any, Any]:
    by: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "n": 0,
            "zero_bid": 0,
            "wide": 0,
            "vendor_iv_missing": 0,
            "rel": [],
            "oi_zero": 0,
            "vol_zero": 0,
        }
    )
    buckets: Counter[str] = Counter()
    missing_b: Counter[str] = Counter()
    for q in quotes:
        g = by[f"{q.root}/{q.settle_timing}/{q.exercise.value}"]
        g["n"] += 1
        mid = _mid(q)
        g["zero_bid"] += q.bid == 0
        if mid and mid > 0 and q.bid is not None and q.ask is not None:
            rel = (q.ask - q.bid) / mid
            g["rel"].append(rel)
            g["wide"] += rel > 0.5 and (q.ask - q.bid) > 0.05
        g["vendor_iv_missing"] += q.vendor_iv is None
        g["oi_zero"] += not (q.open_interest or 0) > 0
        g["vol_zero"] += not (q.volume or 0) > 0
        s = spot.get((q.underlying, q.trade_date))
        if s:
            dte = _dte_bucket((q.expiry - q.trade_date).days)
            b = f"{dte}|{_mny_bucket(math.log(q.strike / s))}"
            buckets[b] += 1
            missing_b[b] += q.vendor_iv is None
    share = {}
    for k, g in sorted(by.items()):
        n = g["n"]
        share[k] = {
            "quotes": n,
            "zero_bid_share": round(g["zero_bid"] / n, 4),
            "wide_spread_share": round(g["wide"] / n, 4),
            "vendor_iv_missing_share": round(g["vendor_iv_missing"] / n, 4),
            "open_interest_zero_share": round(g["oi_zero"] / n, 4),
            "volume_zero_share": round(g["vol_zero"] / n, 4),
            "rel_spread_p10_p50_p90": [_q(g["rel"], p) for p in (0.1, 0.5, 0.9)],
        }
    vendor_missing = {b: round(missing_b[b] / n, 4) for b, n in sorted(buckets.items())}
    return {"buckets": dict(buckets)}, {
        "by_root": share,
        "vendor_iv_missing_share_by_dte_moneyness": vendor_missing,
    }


def _contracts(quotes: Sequence[OptionQuote]) -> dict[str, Any]:
    seen: dict[str, Counter[str]] = defaultdict(Counter)
    weekday: dict[str, Counter[str]] = defaultdict(Counter)
    nonstd = Counter[str]()
    for q in quotes:
        seen[q.root][f"{q.exercise.value}/{q.settle_timing}/{q.settlement.value}"] += 1
        weekday[q.root][q.expiry.strftime("%a")] += 1
        nonstd[q.root] += q.adjusted
    mism = {}
    for root, c in seen.items():
        exp = EXPECTED_STYLE.get(root)
        bad = {k: v for k, v in c.items() if exp is None or not k.startswith(f"{exp[0]}/{exp[1]}")}
        if bad:
            mism[root] = bad
    return {
        "style_settlement_by_root": {k: dict(v) for k, v in sorted(seen.items())},
        "expected": {k: f"{a}/{b}" for k, (a, b) in EXPECTED_STYLE.items()},
        "mismatches": mism,
        "verified": not mism,
        "expiry_weekday_by_root": {k: dict(v) for k, v in sorted(weekday.items())},
        "nonstandard_deliverable_by_root": dict(nonstd),
    }


# ---------------------------------------------------------------------------- carry
def _forwards(
    quotes: Sequence[OptionQuote], curves: Mapping[date, RateCurve], cal: TradingCalendar
) -> dict[tuple[str, date, date], tuple[float, float, str]]:
    """(root, trade date, expiry) -> (forward, discount, source) for European roots: the
    parity forward where at least 3 two-sided pairs exist, the discount from the zero curve."""
    groups: dict[tuple[str, date, date], dict[float, dict[str, float]]] = defaultdict(dict)
    taus: dict[tuple[str, date, date], float] = {}
    for q in quotes:
        if q.exercise.value != "european" or not q.bid or not q.ask:
            continue
        key = (q.root, q.trade_date, q.expiry)
        groups[key].setdefault(q.strike, {})[q.right.value] = 0.5 * (q.bid + q.ask)
        taus[key] = _tau(q, cal)
    out = {}
    for key, by_k in groups.items():
        T = taus[key]
        cv = curves.get(key[1])
        if cv is None or T <= 0:
            continue
        pairs = sorted((k, v["C"], v["P"]) for k, v in by_k.items() if "C" in v and "P" in v)
        if len(pairs) < 3:
            continue
        fit = parity_forward(
            "european", T, [p[0] for p in pairs], [p[1] for p in pairs], [p[2] for p in pairs]
        )
        if fit.ok:
            out[key] = (fit.forward, cv.discount(T), "parity")
    return out


def _carry_summary(
    fwd: Mapping[Any, tuple[float, float, str]], vendor: Mapping[Any, float]
) -> dict[str, Any]:
    rel = []
    for (root, d, exp), (F, _, _) in fwd.items():
        am = 1 if root == "SPX" else 0
        v = vendor.get(("SPX" if root in ("SPX", "SPXW") else root, d, exp, am))
        if v:
            rel.append(F / v - 1)
    return {
        "parity_forwards": len(fwd),
        "vendor_forward_matched": len(rel),
        "parity_vs_vendor_rel_diff_p50_absmax": [_q(rel, 0.5), max(map(abs, rel)) if rel else None],
    }


# ----------------------------------------------------------------------- implied vol
def _european_ivs(
    quotes: Sequence[OptionQuote],
    fwd: Mapping[Any, tuple[float, float, str]],
    spot: Mapping[Any, float],
    cal: TradingCalendar,
) -> tuple[dict[tuple[str, str], tuple[float, float, float]], Counter[str]]:
    """(snapshot, contract) -> (iv_mid, iv_bid, iv_ask) on the parity forward."""
    out: dict[tuple[str, str], tuple[float, float, float]] = {}
    fail: Counter[str] = Counter()
    for q in quotes:
        if q.exercise.value != "european":
            continue
        f = fwd.get((q.root, q.trade_date, q.expiry))
        mid = _mid(q)
        if f is None:
            fail["no_forward"] += 1
            continue
        if mid is None or mid <= 0:
            fail["no_two_sided_price"] += 1
            continue
        T = _tau(q, cal)
        F, D, _ = f
        S = spot.get((q.underlying, q.trade_date)) or F * D
        r = -math.log(D) / T
        yq = r - math.log(F / S) / T
        call = q.right.value == "C"
        iv = implied_vol(mid, S, q.strike, T, r, yq, is_call=call)
        if not iv.ok:
            fail[str(iv.status)] += 1
            continue
        lo = implied_vol(q.bid, S, q.strike, T, r, yq, is_call=call) if q.bid else None
        hi = implied_vol(q.ask, S, q.strike, T, r, yq, is_call=call) if q.ask else None
        out[(q.snapshot_id, q.contract_id)] = (
            iv.iv,
            lo.iv if lo is not None and lo.ok else math.nan,
            hi.iv if hi is not None and hi.ok else math.nan,
        )
    return out, fail


def _american_ivs(
    quotes: Sequence[OptionQuote],
    spot: Mapping[Any, float],
    curves: Mapping[date, RateCurve],
    divs: Sequence[Any],
    cal: TradingCalendar,
    cfg: ResearchConfig,
) -> tuple[dict[tuple[str, str], tuple[float, Any]], Counter[str]]:
    """SPY American IVs (Phase 1D FD with the declared cash dividends), a stratified subset of
    at most ``american_iv_per_day`` quotes per day (every expiry and both rights kept)."""
    engine = FDEngine(FDConfig(space_steps=cfg.fd_grid, time_steps=cfg.fd_grid))
    out: dict[tuple[str, str], tuple[float, Any]] = {}
    fail: Counter[str] = Counter()
    by_day: dict[date, list[OptionQuote]] = defaultdict(list)
    for q in quotes:
        if q.exercise.value == "american" and q.bid and q.ask:
            by_day[q.trade_date].append(q)
    for d, qs in sorted(by_day.items()):
        qs.sort(key=lambda q: (q.expiry, q.right.value, q.strike))
        step = max(1, math.ceil(len(qs) / cfg.american_iv_per_day))
        cv = curves.get(d)
        S = spot.get((qs[0].underlying, d))
        for q in qs[::step]:
            T = _tau(q, cal)
            if cv is None or not S or T <= 0:
                fail["no_carry_or_spot"] += 1
                continue
            # point in time: only dividends whose amount was DECLARED by the quote time
            known = [
                x
                for x in divs
                if x.underlying == q.underlying
                and x.status == "declared"
                and x.amount
                and q.trade_date < x.ex_date <= q.expiry
                and x.declaration_ts is not None
                and x.declaration_ts <= q.quote_ts
            ]
            cash = tuple(
                CashDividend((x.ex_date - q.trade_date).days / 365.0, float(x.amount))
                for x in sorted(known, key=lambda x: x.ex_date)
            )
            st = MarketState(S, cv.rate(T), 0.0, 0.2, cash)
            c = VanillaContract.of(
                "call" if q.right.value == "C" else "put", "american", q.strike, T
            )
            mid = _mid(q)
            assert mid is not None
            res = american_implied_vol(mid, c, st, engine, bid=q.bid, ask=q.ask)
            if res.ok:
                out[(q.snapshot_id, q.contract_id)] = (res.iv, (c, st, mid))
            else:
                fail[str(res.status)] += 1
    return out, fail


def _vendor_compare(
    quotes: Sequence[OptionQuote], ours: Mapping[tuple[str, str], Any]
) -> dict[str, Any]:
    """Our IV minus the vendor's, where both exist. The vendor uses its own forward, rate and
    dividend conventions (and a binomial tree for American options), so differences measure
    convention plus method, not error of either side."""
    by: dict[str, list[float]] = defaultdict(list)
    for q in quotes:
        mine = ours.get((q.snapshot_id, q.contract_id))
        if mine is None or q.vendor_iv is None:
            continue
        v = mine[0] if isinstance(mine, tuple) else mine
        by[f"{q.root}/{q.exercise.value}"].append(v - q.vendor_iv)
    return {
        k: {
            "n": len(v),
            "median_diff": _q(v, 0.5),
            "median_abs_diff": float(np.median(np.abs(v))),
            "p90_abs_diff": float(np.quantile(np.abs(v), 0.9)),
        }
        for k, v in sorted(by.items())
        if v
    }


# ----------------------------------------------------------------------- eligibility
def _eligibility(
    quotes: Sequence[OptionQuote], rows: Sequence[Any], spot: Mapping[Any, float]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for purpose in el.PURPOSES:
        for variant in el.VARIANTS:
            res = el.assess(quotes, rows, el.rules_for(purpose, variant, horizon_days=5), spot=spot)
            out[f"{purpose}/{variant}"] = el.summarize(res)
    return out


# -------------------------------------------------------------------------- surfaces
def _points(
    quotes: Sequence[OptionQuote],
    ok: set[tuple[str, str]],
    ivs: Mapping[tuple[str, str], tuple[float, float, float]],
    fwd: Mapping[Any, tuple[float, float, str]],
    cal: TradingCalendar,
    underlying: str,
    d: date,
) -> list[CalPoint]:
    pts = []
    for q in quotes:
        k_ = (q.snapshot_id, q.contract_id)
        if q.underlying != underlying or q.trade_date != d or k_ not in ok or k_ not in ivs:
            continue
        f = fwd.get((q.root, q.trade_date, q.expiry))
        if f is None:
            continue
        mid, lo, hi = ivs[k_]
        if not (math.isfinite(lo) and math.isfinite(hi) and lo <= mid <= hi):
            continue
        T = _tau(q, cal)
        pts.append(
            CalPoint(
                T,
                math.log(q.strike / f[0]),
                mid,
                lo,
                hi,
                f[0],
                f[1],
                q.right.value == "C",
                label=q.root,
            )
        )
    return pts


def _fit_surface(pts: list[CalPoint]) -> dict[str, Any]:
    slices = group_slices(pts)
    if len(slices) < 2:
        return {"status": "too_few_slices", "slices": len(slices)}
    t0 = time.perf_counter()
    ssvi: dict[str, Any]
    try:
        ss = fit_ssvi(slices, kind="power_mod", constrained=True)
        e = np.concatenate(
            [
                np.sqrt(np.maximum(ss.surface.w(s.k, i), 0) / s.T) - s.iv
                for i, s in enumerate(slices)
            ]
        )
        ssvi = {
            "success": ss.success,
            "iv_rmse": float(np.sqrt(np.mean(e * e))),
            "arbitrage_guarantee": ss.guarantee_free,
            "seconds": round(time.perf_counter() - t0, 2),
        }
    except (ValueError, RuntimeError) as exc:
        ssvi = {"success": False, "failure": type(exc).__name__}
    svi_ok, svi_rmse, prev = 0, [], None
    for s in slices:
        try:
            f = fit_raw_svi(s, mode="penalised", previous=prev)
            prev = f.wfun
            e = np.sqrt(np.maximum(f.wfun(s.k), 0) / s.T) - s.iv
            svi_rmse.append(float(np.sqrt(np.mean(e * e))))
            svi_ok += f.success
        except (ValueError, RuntimeError):
            prev = None
    return {
        "status": "fitted",
        "slices": len(slices),
        "points": len(pts),
        "ssvi": ssvi,
        "svi_slices_success": svi_ok,
        "svi_iv_rmse_median": _q(svi_rmse, 0.5),
    }


def _surfaces(
    quotes: Sequence[OptionQuote],
    rows: Sequence[Any],
    spot: Mapping[Any, float],
    ivs: Mapping[Any, Any],
    am: Mapping[Any, Any],
    fwd: Mapping[Any, Any],
    cal: TradingCalendar,
    n_days: int | None = None,
) -> tuple[Any, Any]:
    local: dict[str, Any] = {}
    agg: dict[str, list[dict[str, Any]]] = defaultdict(list)
    days = sorted({q.trade_date for q in quotes})[:n_days]
    for variant in el.VARIANTS:
        res = el.assess(quotes, rows, el.rules_for("calibration", variant), spot=spot)
        ok = {(r.snapshot_id, r.contract_id) for r in res if r.eligible}
        for u in ("SPX", "XSP"):
            for d in days:
                fit = _fit_surface(_points(quotes, ok, ivs, fwd, cal, u, d))
                local[f"{variant}|{u}|{d}"] = fit
                agg[f"{u}/{variant}"].append(fit)
    share = {}
    for k, fits in sorted(agg.items()):
        done = [f for f in fits if f["status"] == "fitted"]
        rm = [f["ssvi"]["iv_rmse"] for f in done if f["ssvi"].get("success")]
        share[k] = {
            "days": len(fits),
            "fitted": len(done),
            "ssvi_success": sum(bool(f["ssvi"].get("success")) for f in done),
            "ssvi_iv_rmse_median": _q(rm, 0.5),
            "points_median": _q([f["points"] for f in done], 0.5),
        }
    share["spy_american"] = _spy_surface(am, cal)
    return local, share


def _spy_surface(am: Mapping[Any, Any], cal: TradingCalendar) -> dict[str, Any]:
    """SPY: European-equivalent IVs by de-Americanization (a MODEL counterfactual, ADR-0023),
    counted here; fitted surfaces of de-Americanized slices are left to the model studies."""
    del cal
    n_ok = n_fail = 0
    engine = FDEngine(FDConfig(space_steps=200, time_steps=200))
    for _iv, (c, st, mid) in list(am.values())[:200]:
        d = deamericanize(mid, c, st, engine)
        n_ok += d.ok
        n_fail += not d.ok
    return {
        "deamericanized_ok": n_ok,
        "deamericanized_failed": n_fail,
        "note": "European equivalents of American quotes are model counterfactuals",
    }


# ---------------------------------------------------------------------------- models
def _models(
    quotes: Sequence[OptionQuote],
    rows: Sequence[Any],
    spot: Mapping[Any, float],
    ivs: Mapping[Any, Any],
    fwd: Mapping[Any, Any],
    cal: TradingCalendar,
    cfg: ResearchConfig,
) -> tuple[Any, Any]:
    """SPX: Merton, Heston, Bates calibrated to base-eligible OTM quotes with one expiry held
    out; BSM with an SSVI surface fitted to the same quotes as the benchmark."""
    res = el.assess(quotes, rows, el.rules_for("calibration", "base"), spot=spot)
    ok = {(r.snapshot_id, r.contract_id) for r in res if r.eligible}
    days = sorted({q.trade_date for q in quotes})[: cfg.model_dates]
    local: dict[str, Any] = {}
    stats: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    fails: Counter[str] = Counter()
    for d in days:
        pts = _points(quotes, ok, ivs, fwd, cal, "SPX", d)
        ts = sorted({p.T for p in pts})
        if len(ts) < 3:
            fails["too_few_expiries"] += 1
            continue
        hold = ts[len(ts) // 2]
        fit_pts = [p for p in pts if hold != p.T]
        held = [p for p in pts if hold == p.T]
        if len(fit_pts) > cfg.max_quotes_per_fit:
            fit_pts = fit_pts[:: math.ceil(len(fit_pts) / cfg.max_quotes_per_fit)]
        S = spot.get(("SPX", d))
        if not S or not held:
            fails["no_spot_or_held_out"] += 1
            continue
        r_d = -math.log(fit_pts[0].discount) / fit_pts[0].T
        q_d = r_d - math.log(fit_pts[0].forward / S) / fit_pts[0].T
        # one carry for the day (the models take scalar r, q): report its spread across expiries
        carry_spread = max(abs((r_d - math.log(p.forward / S) / p.T) - q_d) for p in fit_pts)
        slices = group_slices(fit_pts)
        try:
            ss = fit_ssvi(slices, kind="power_mod", constrained=True)
            sv = ss.surface
            ts_, th = [0.0, *sv.t], [0.0, *sv.theta]
            th_h = float(np.interp(hold, ts_, th))
            e = [
                math.sqrt(float(sv.w_theta(np.array([p.k]), th_h)[0]) / hold) - p.iv_mid
                for p in held
            ]
            stats["bsm_ssvi"]["held_out_iv_rmse"].append(float(np.sqrt(np.mean(np.square(e)))))
        except (ValueError, RuntimeError) as exc:
            fails[f"bsm_ssvi:{type(exc).__name__}"] += 1
        quotes_fit = make_quotes(fit_pts, S, r_d, q_d)
        for kind in cfg.models:
            f = calibrate(kind, quotes_fit, S, r_d, q_d, starts=STARTS[kind])
            ho = iv_errors(
                model_from(kind, list(f.params.values())),
                held,
                [p.iv_mid for p in held],
                S,
                r_d,
                q_d,
            )
            local[f"{d}|{kind}"] = {
                "params": f.params,
                "success": f.success,
                "message": f.message,
                "in_sample_iv_rmse": f.iv_rmse,
                "held_out_iv_rmse": ho.rmse,
                "held_out_failures": ho.failures,
                "condition_number": f.condition_number,
                "correlations": f.correlations,
                "at_bound": f.at_bound,
                "seconds": f.runtime_s,
                "carry_spread": carry_spread,
            }
            st = stats[kind]
            st["success"].append(float(f.success))
            st["seconds"].append(f.runtime_s)
            st["condition_number"].append(f.condition_number)
            if f.success:
                st["in_sample_iv_rmse"].append(f.iv_rmse)
            if ho.ok:
                st["held_out_iv_rmse"].append(ho.rmse)
            else:
                fails[f"{kind}:held_out_numerical_failure"] += 1
            if f.at_bound:
                fails[f"{kind}:parameter_at_bound"] += 1
    share: dict[str, Any] = {
        k: {
            m: (_q(v, 0.5) if m != "success" else (sum(v) / len(v) if v else None))
            for m, v in st.items()
        }
        for k, st in sorted(stats.items())
    }
    share["failures"] = dict(fails)
    share["days"] = len(days)
    share["note"] = "medians over days; held-out = the middle fitted expiry; calibration only"
    return local, share


def median_or_none(v: Sequence[float]) -> float | None:
    return statistics.median(v) if v else None
