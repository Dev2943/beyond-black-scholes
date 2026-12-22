"""Synthetic point-in-time dataset, a clean reference pipeline, and deliberately leaky
variants for the L1-L9 suite (Phase 2V-B). SYNTHETIC DATA ONLY: nothing here is market data.

Dataset (one underlying, "SYN", weekday calendar from 2025-01-02):

* daily closes (GBM, seeded), published at the close; one close is **corrected** three days later
  (``revised_ts``/``supersedes_id``);
* daily open interest for 5 contracts, published at the next trading day's open (conservative);
* vendor implied volatility and delta per day (kind ``vendor_iv`` / ``vendor_greek``);
* an **announced** dividend (declared day 30, ex-date day 50) and a **forecast** dividend
  (flagged, "ex-date" day 120) and a second announced dividend declared day 140, ex-date day 160;
* a 2-for-1 **split announced** on day 60, **effective** on day 80, and one announced day 170,
  effective day 190;
* **targets**: the price of each contract h days later, published when realised (kind
  ``target``); only the evaluation layer may read them.

All ingestion times are the bulk-download time (2026-12-22): availability comes from
``published_ts``/``revised_ts``, never from ``ingested_ts``.

The clean pipeline only applies deterministic transforms (no fitted forecasting model): it reads
the PIT view, estimates a trailing volatility on a calibration window ending at origin minus the
embargo, standardises with a scaler fitted on data available at the origin, and prices the
contracts at the frozen volatility.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from numpy.typing import NDArray

from amopt.core.seeds import generator
from amopt.data.pit import PITRecord, PITStore, PITView, open_interest_record
from amopt.pricing.bsm import bsm_price
from amopt.validation.leakage import PipelineOutput, eligible_from_fold
from amopt.validation.splits import Fold, SplitConfig, walk_forward

__all__ = ["LEAKS", "SyntheticPIT", "TradingPipeline", "make_dataset"]

INGESTED = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
STRIKE_REL = (0.9, 0.95, 1.0, 1.05, 1.1)
EXPIRY_DAYS = 60  # calendar days to expiry of every contract at every origin (rolling)


def _weekdays(start: datetime, n: int) -> list[datetime]:
    out: list[datetime] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


@dataclass
class SyntheticPIT:
    store: PITStore
    dates: list[datetime]  # trade dates at 00:00 UTC
    closes: NDArray[np.float64]
    horizon: int
    label: str = "SYNTHETIC point-in-time dataset; NOT market data"

    def close_ts(self, i: int) -> datetime:
        return self.dates[i].replace(hour=21)

    def origin(self, i: int) -> datetime:
        """Forecast origin on trade date i: after the close, before the next open."""
        return self.dates[i].replace(hour=21, minute=30)

    def targets(self, i: int) -> NDArray[np.float64]:
        """Evaluation-only: the realised contract prices at i + h for origin i."""
        recs = [r for r in self.store.all() if r.kind == "target" and r.payload["origin"] == i]
        recs.sort(key=lambda r: float(r.payload["k_rel"]))
        return np.array([float(r.payload["value"]) for r in recs])


def make_dataset(
    seed: int = 0, n: int = 220, horizon: int = 5, sigma: float = 0.3, r: float = 0.03
) -> SyntheticPIT:
    rng = generator(seed, "pit_synthetic/path")
    dates = _weekdays(datetime(2025, 1, 2, tzinfo=UTC), n + horizon + 5)
    dt = 1.0 / 252.0
    z = rng.standard_normal(len(dates))
    closes = 100.0 * np.exp(np.cumsum((r - 0.5 * sigma**2) * dt + sigma * math.sqrt(dt) * z))
    recs: list[PITRecord] = []
    ct = [d.replace(hour=21) for d in dates]
    for i in range(len(dates)):
        recs.append(
            PITRecord(
                f"close-{i}",
                "underlying_close",
                "SYN",
                ct[i],
                ct[i],
                INGESTED,
                ct[i],
                {"close": float(closes[i])},
            )
        )
        if i + 1 < len(dates):
            nxt = dates[i + 1].replace(hour=14, minute=30)
            for k in STRIKE_REL:
                recs.append(
                    open_interest_record(
                        f"oi-{i}-{k}",
                        f"SYN|{k}",
                        ct[i],
                        float(1000 + 37 * i + 100 * k),
                        nxt,
                        INGESTED,
                    )
                )
        recs.append(
            PITRecord(
                f"viv-{i}",
                "vendor_iv",
                "SYN",
                ct[i],
                ct[i],
                INGESTED,
                ct[i],
                {"iv": sigma * (1.0 + 0.05 * math.sin(i))},
            )
        )
        recs.append(
            PITRecord(
                f"vdelta-{i}", "vendor_greek", "SYN", ct[i], ct[i], INGESTED, ct[i], {"delta": 0.5}
            )
        )
    # a vendor correction to close 40, issued three trading days later
    recs.append(
        PITRecord(
            "close-40-rev",
            "underlying_close",
            "SYN",
            ct[40],
            ct[40],
            INGESTED,
            ct[40],
            {"close": float(closes[40]) * 1.01},
            revised_ts=ct[43],
            supersedes_id="close-40",
        )
    )
    recs += [
        PITRecord(
            "div-a1", "dividend_announced", "SYN", ct[30], ct[30], INGESTED, ct[50], {"amount": 0.5}
        ),
        PITRecord(
            "div-f1",
            "dividend_forecast",
            "SYN",
            ct[10],
            ct[10],
            INGESTED,
            ct[120],
            {"amount": 0.55},
        ),
        PITRecord(
            "div-a2",
            "dividend_announced",
            "SYN",
            ct[140],
            ct[140],
            INGESTED,
            ct[160],
            {"amount": 0.6},
        ),
        PITRecord(
            "ca-split-1",
            "corporate_action",
            "SYN",
            ct[60],
            ct[60],
            INGESTED,
            ct[80],
            {"split_ratio": 2.0},
        ),
        PITRecord(
            "ca-split-2",
            "corporate_action",
            "SYN",
            ct[170],
            ct[170],
            INGESTED,
            ct[190],
            {"split_ratio": 2.0},
        ),
    ]
    # the price path is quoted pre-split; the stored closes are the raw (unadjusted) prints:
    # after each split's effective date the raw close halves
    factor = np.ones(len(dates))
    for eff in (80, 190):
        factor[eff:] *= 0.5
    for rec_i, rec in enumerate(recs):
        if rec.kind == "underlying_close":
            i = int(rec.record_id.split("-")[1])
            if factor[i] != 1.0:
                pay = {"close": float(rec.payload["close"]) * factor[i]}
                recs[rec_i] = PITRecord(
                    rec.record_id,
                    rec.kind,
                    rec.key,
                    rec.event_ts,
                    rec.published_ts,
                    rec.ingested_ts,
                    rec.effective_ts,
                    pay,
                    rec.revised_ts,
                    rec.supersedes_id,
                )
    # targets: contract value h days later on the (adjusted) path, published when realised
    for i in range(len(dates) - horizon):
        s_h = float(closes[i + horizon])
        for k in STRIKE_REL:
            K = k * float(closes[i])
            tau = (EXPIRY_DAYS - 7 * horizon / 5) / 365.0
            v = float(bsm_price(s_h, K, tau, r, 0.0, sigma, is_call=True).price)
            recs.append(
                PITRecord(
                    f"tgt-{i}-{k}",
                    "target",
                    f"SYN|{k}",
                    ct[i],
                    ct[i + horizon],
                    INGESTED,
                    ct[i + horizon],
                    {"value": v, "origin": i, "k_rel": k},
                )
            )
    return SyntheticPIT(PITStore(recs), dates, closes * factor, horizon)


# ------------------------------------------------------------------------- the pipeline
#: Injected leaks, each with the controls that MUST detect it.
LEAKS: dict[str, tuple[str, ...]] = {
    "future_closes": ("L1", "L2"),  # reads the raw store: volatility uses future closes
    "early_revision": ("L5",),  # applies a correction before its revision was published
    "same_day_open_interest": ("L3",),  # OI of the trade date itself (published next open)
    "forecast_dividend": ("L4",),  # forecast dividends without the config flag
    "unannounced_dividend": ("L4",),  # a dividend declared after the origin
    "early_split_adjustment": ("L5",),  # applies an announced split before it is effective
    "unannounced_split": ("L5",),  # uses a split not yet announced
    "full_sample_scaler": ("L6",),  # scaler fitted on the whole history
    # review 2, finding 2: data ALREADY PUBLISHED at the origin but outside the training fold
    "scaler_on_published_evaluation_data": ("L6",),  # all closes <= origin (eval + purged rows)
    "calibration_on_evaluation_period": ("L6",),  # window ends at origin - embargo, not at the
    #                                               fold's training cut-off (L8 alone passes it)
    "misdeclared_fit": ("L6",),  # declares training-fold inputs, actually fits on all <= origin
    "target_in_features": ("L7",),  # the target column, by name
    "renamed_target_copy": ("L7",),  # the target values under an innocent name
    "calibration_without_embargo": ("L8",),  # calibration window ends at the origin
    "vendor_iv_feature": ("L9",),  # vendor IV as a model feature
    "vendor_iv_diagnostic_without_flag": ("L9",),  # vendor IV as a diagnostic, flag unset
}


#: Walk-forward design of the synthetic pipeline: each origin belongs to a test block whose
#: training fold is purged and embargoed (amopt.validation.splits). Review 2 (finding 2).
DEFAULT_SPLIT = SplitConfig(horizon=5, initial_window=20, test_size=10, embargo=5)


@dataclass
class TradingPipeline:
    data: SyntheticPIT
    leak: str | None = None
    split: SplitConfig = DEFAULT_SPLIT
    config: Mapping[str, Any] = field(
        default_factory=lambda: {
            "allow_forecast_dividends": False,
            "vendor_fields_diagnostic": False,
            "calibration_days": 40,
            "embargo_days": 7,
        }
    )

    def fold(self, origin: datetime) -> Fold:
        """The walk-forward fold whose test block contains ``origin``."""
        idx = next(i for i, d in enumerate(self.data.dates) if d.date() == origin.date())
        for f in walk_forward(len(self.data.dates), self.split):
            if idx in f.test:
                return f
        raise ValueError(f"origin {origin.date()} is not in any test block")

    def eligible(self, origin: datetime) -> Callable[[PITRecord], bool]:
        """L6 eligibility: closes on the fold's training dates (other kinds are context)."""
        return eligible_from_fold(self.fold(origin), self.data.dates, ["underlying_close"])

    def fit_transforms(self, store: PITStore, origin: datetime) -> dict[str, NDArray[np.float64]]:
        """The pipeline's own refit from ``store`` alone (L6 passes a training-only store)."""
        return self.run(store, origin).preprocessing_params

    def _records(self, view: PITView, store: PITStore, kind: str, t: datetime) -> list[PITRecord]:
        """Honest access goes through the view; some leaks bypass it on purpose."""
        if self.leak == "future_closes" and kind == "underlying_close":
            recs = [r for r in store.all() if r.kind == kind and r.supersedes_id is None]
            view.accessed.extend(r.record_id for r in recs)
            return sorted(recs, key=lambda r: r.event_ts)
        if self.leak == "early_revision" and kind == "underlying_close":
            base = view.records(kind)
            # corrections whose original was published by t but whose REVISION was not yet
            # (once revised_ts <= t the view already shows them legitimately; adding them again
            # would duplicate a record, which is corruption, not leakage: Phase 2V v1 finding)
            fix = [
                r
                for r in store.all()
                if r.kind == kind
                and r.supersedes_id is not None
                and r.published_ts <= t < r.available_ts
            ]
            gone = {r.supersedes_id for r in fix}
            view.accessed.extend(r.record_id for r in fix)
            return sorted(
                [r for r in base if r.record_id not in gone] + fix, key=lambda r: r.event_ts
            )
        return view.records(kind)

    def run(self, store: PITStore, origin: datetime) -> PipelineOutput:
        cfg = self.config
        allow_fc = bool(cfg["allow_forecast_dividends"]) or self.leak == "forecast_dividend"
        view = store.view(origin, allow_forecast_dividends=allow_fc)
        t = origin
        closes = self._records(view, store, "underlying_close", t)
        # split adjustments: only effective ones may be applied
        if self.leak == "early_split_adjustment":
            actions = view.records("corporate_action")  # announced, maybe not yet effective
        elif self.leak == "unannounced_split":
            actions = [r for r in store.all() if r.kind == "corporate_action"]
            view.accessed.extend(r.record_id for r in actions)
        else:
            actions = view.applicable_adjustments()
        applied = [a.record_id for a in actions]

        def adj(rec: PITRecord) -> float:
            """Raw close expressed in the post-split share basis of the origin."""
            f = 1.0
            for a in actions:
                if rec.event_ts < a.effective_ts:
                    f /= float(a.payload["split_ratio"])
            return float(rec.payload["close"]) * f

        px = np.array([adj(r) for r in closes])
        ts = [r.event_ts for r in closes]
        s_now = float(px[[i for i, x in enumerate(ts) if x <= t][-1]])
        # Fitting (review 2, finding 2): the scaler and the volatility calibration use ONLY the
        # closes on the training dates of the origin's walk-forward fold (purge and embargo
        # applied). Data published by the origin but in the evaluation, purged or embargoed
        # part of the sample is not training data.
        train_days = {self.data.dates[k].date() for k in self.fold(t).train}
        emb = timedelta(days=int(cfg["embargo_days"]))
        train = [k for k, r in enumerate(closes) if r.event_ts.date() in train_days]
        if self.leak in ("scaler_on_published_evaluation_data", "misdeclared_fit"):
            scaler_idx = [k for k, x in enumerate(ts) if x <= t]
        elif self.leak == "full_sample_scaler":
            scaler_idx = list(range(len(closes)))
        else:
            scaler_idx = train
        if self.leak == "full_sample_scaler":  # raw prints of the whole store
            hist = np.array(
                [
                    float(r.payload["close"])
                    for r in store.all()
                    if r.kind == "underlying_close" and r.supersedes_id is None
                ]
            )
            scaler_ids = [
                r.record_id
                for r in store.all()
                if r.kind == "underlying_close" and r.supersedes_id is None
            ]
        else:
            hist = px[scaler_idx]
            scaler_ids = [closes[k].record_id for k in scaler_idx]
        if self.leak == "misdeclared_fit":
            scaler_ids = [closes[k].record_id for k in train]  # the declaration lies
        hr = np.diff(np.log(hist))
        mu, sd = (float(np.mean(hr)), float(np.std(hr))) if hr.size else (0.0, 1.0)
        # calibration window: the last `calibration_days` of the training fold
        last_train = ts[train[-1]] if train else t - emb
        if self.leak == "calibration_without_embargo":
            end = t
        elif self.leak == "calibration_on_evaluation_period":
            end = t - emb  # honours L8's embargo, but runs into the evaluation block
        else:
            end = last_train
        start = end - timedelta(days=int(cfg["calibration_days"]))
        # the "future_closes" leak looks forward (realised vol over the coming week) while
        # REPORTING the honest window: only reruns on modified data (L1/L2) can expose it
        w_end = t + timedelta(days=7) if self.leak == "future_closes" else end
        cal_idx = [k for k, x in enumerate(ts) if start <= x <= w_end]
        if self.leak not in (
            "calibration_without_embargo",
            "future_closes",
            "calibration_on_evaluation_period",
        ):
            cal_idx = [k for k in cal_idx if k in set(train)]
        lr = np.diff(np.log(px[cal_idx]))
        sigma_hat = float(np.std(lr, ddof=1) * math.sqrt(252.0)) if lr.size > 2 else 0.3
        cal_ids = [closes[k].record_id for k in cal_idx]
        # open interest: the latest visible value per contract (L3)
        if self.leak == "same_day_open_interest":
            oi_recs = [
                r
                for r in store.all()
                if r.kind == "open_interest" and r.event_ts.date() <= t.date()
            ]
            view.accessed.extend(r.record_id for r in oi_recs)
        else:
            oi_recs = view.records("open_interest")
        # dividends inside the option life: announced only, unless forecasts are enabled (L4)
        kinds = ["dividend_announced"] + (["dividend_forecast"] if allow_fc else [])
        divs = [r for k in kinds for r in view.records(k)]
        if self.leak == "unannounced_dividend":
            extra = [
                r
                for r in store.all()
                if r.kind == "dividend_announced" and r.record_id not in {d.record_id for d in divs}
            ]
            view.accessed.extend(r.record_id for r in extra)
            divs += extra
        life = t + timedelta(days=EXPIRY_DAYS)
        div_pv = sum(float(d.payload["amount"]) for d in divs if t < d.effective_ts <= life)
        # an announced but not yet effective split is legitimate INFORMATION
        announced_split = float(any(r.effective_ts > t for r in view.records("corporate_action")))
        ks = np.array(STRIKE_REL) * s_now
        tau = EXPIRY_DAYS / 365.0
        price = np.asarray(
            bsm_price(s_now - div_pv, ks, tau, 0.03, 0.0, max(sigma_hat, 1e-3), is_call=True).price,
            dtype=np.float64,
        )
        oi = []
        for k in STRIKE_REL:
            vals = [r for r in oi_recs if r.key == f"SYN|{k}"]
            oi.append(float(vals[-1].payload["open_interest"]) if vals else math.nan)
        z = (np.log(ks / s_now) - mu) / (sd if sd > 0 else 1.0)
        feats = {
            "log_moneyness_z": z,
            "sigma_hat": np.full(5, sigma_hat),
            "dividend_pv": np.full(5, div_pv),
            "open_interest": np.array(oi),
            "split_announced": np.full(5, announced_split),
        }
        prov: dict[str, set[str]] = {
            "log_moneyness_z": {"underlying_close"},
            "sigma_hat": {"underlying_close"},
            "dividend_pv": set(kinds),
            "open_interest": {"open_interest"},
            "split_announced": {"corporate_action"},
        }
        diags: dict[str, NDArray[np.float64]] = {}
        dprov: dict[str, set[str]] = {}
        vendor = view.records("vendor_iv")
        if self.leak == "vendor_iv_feature":
            feats["vendor_iv"] = np.full(5, float(vendor[-1].payload["iv"]))
            prov["vendor_iv"] = {"vendor_iv"}
        if self.leak == "vendor_iv_diagnostic_without_flag" or cfg["vendor_fields_diagnostic"]:
            diags["vendor_iv"] = np.full(5, float(vendor[-1].payload["iv"]))
            dprov["vendor_iv"] = {"vendor_iv"}
        if self.leak in ("target_in_features", "renamed_target_copy"):
            tg = [r for r in store.all() if r.kind == "target" and r.event_ts.date() == t.date()]
            tg.sort(key=lambda r: float(r.payload["k_rel"]))
            view.accessed.extend(r.record_id for r in tg)
            col = np.array([float(r.payload["value"]) for r in tg])
            name = "target_value" if self.leak == "target_in_features" else "carry_signal"
            feats[name] = col
            prov[name] = {"underlying_close"} if self.leak == "renamed_target_copy" else {"target"}
        return PipelineOutput(
            features=feats,
            outputs=price,
            used_records=list(view.accessed),
            feature_provenance=prov,
            diagnostics=diags,
            diagnostic_provenance=dprov,
            applied_adjustments=applied,
            calibration_window=(start, end),
            preprocessing_params={
                "return_scaler": np.array([mu, sd]),
                "volatility_calibration": np.array([sigma_hat]),
            },
            fit_records={"return_scaler": scaler_ids, "volatility_calibration": cal_ids},
            trade_date=t.replace(hour=0, minute=0),
        )
