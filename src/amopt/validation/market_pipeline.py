"""Phase 2V validation on the Phase 4 market-data schema.

This module joins the stored tables to the corrected validation framework:

* :func:`session_folds`: walk-forward folds (purge, embargo; :mod:`amopt.validation.splits`)
  over exchange-calendar *sessions*, not weekdays;
* :func:`contract_targets`: contract-level future targets, the quote mid ``h`` sessions after
  each origin, as PIT ``target`` records published when the evaluation quote was. A target is
  missing (counted, never filled) when the evaluation quote is absent or rejected; a contract
  that expires before its evaluation session has no target;
* :func:`research_store`: one PIT store with quotes, underlyings, open interest, dividends,
  actions, rates and targets, so :func:`amopt.validation.leakage.leakage_suite` audits a
  pipeline on real-schema data exactly as it did on the Phase 2V synthetic store;
* :class:`MidCarryProbe`: an INTEGRATION PROBE, not a forecasting model. It returns each
  contract's origin mid (no fitting of anything predictive) and fits one declared transform,
  the median relative spread on the training fold, so every leakage check including L6 has
  something to audit. ``leak`` modes make it read evaluation-period data, to show the suite
  catches that on this schema. No forecasting model is built or tuned in Phase 4.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import numpy as np
from numpy.typing import NDArray

from amopt.data.calendar import NEW_YORK, TradingCalendar
from amopt.data.pit import PITRecord, PITStore
from amopt.data.pit_bridge import build_pit_store
from amopt.data.schema import CorporateActionRow, DividendRow, OptionQuote, RateRow, UnderlyingQuote
from amopt.validation.leakage import PipelineOutput
from amopt.validation.splits import Fold, SplitConfig, walk_forward

__all__ = [
    "MidCarryProbe",
    "TargetSummary",
    "contract_targets",
    "research_store",
    "session_eligible",
    "session_folds",
]


def session_folds(sessions: Sequence[date], cfg: SplitConfig) -> list[Fold]:
    """Walk-forward folds whose indices are positions in ``sessions`` (calendar sessions)."""
    if list(sessions) != sorted(set(sessions)):
        raise ValueError("sessions must be strictly increasing")
    return walk_forward(len(sessions), cfg)


@dataclass
class TargetSummary:
    horizon: int
    produced: int = 0
    missing_eval_quote: int = 0
    rejected_eval_quote: int = 0
    expired_before_eval: int = 0
    beyond_sample: int = 0
    by_provenance: dict[str, int] = field(default_factory=dict)


def contract_targets(
    quotes: Sequence[OptionQuote],
    calendar: TradingCalendar,
    horizon: int,
    rejected: Iterable[tuple[str, str]] = (),
) -> tuple[list[PITRecord], TargetSummary]:
    """Targets: mid of the same contract ``horizon`` sessions after each origin quote."""
    if horizon < 1:
        raise ValueError("horizon must be >= 1 session")
    bad = set(rejected)
    by_day: dict[tuple[str, date], OptionQuote] = {}
    for q in quotes:
        key = (q.contract_id, q.trade_date)
        if key in by_day:
            raise ValueError(f"two quotes for {q.contract_id} on {q.trade_date}")
        by_day[key] = q
    last_day = max(q.trade_date for q in quotes)
    summ = TargetSummary(horizon)
    out: list[PITRecord] = []
    for (cid, d), q in sorted(by_day.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        if (q.snapshot_id, cid) in bad:
            continue  # no valid origin quote: no target from this origin
        ev = calendar.offset(d, horizon)
        if q.expiry < ev:
            summ.expired_before_eval += 1
            continue
        if ev > last_day:
            summ.beyond_sample += 1
            continue
        e = by_day.get((cid, ev))
        if e is None:
            summ.missing_eval_quote += 1
            continue
        if (e.snapshot_id, cid) in bad or e.mid is None:
            summ.rejected_eval_quote += 1
            continue
        if e.provenance != q.provenance:
            raise ValueError(f"{cid}: origin and evaluation quotes differ in provenance")
        out.append(
            PITRecord(
                f"tgt:h{horizon}:{cid}:{d.isoformat()}",
                "target",
                cid,
                e.quote_ts,
                e.published_ts,
                e.ingested_ts or e.retrieved_ts,
                e.quote_ts,
                {
                    "contract_id": cid,
                    "origin_session": d.isoformat(),
                    "eval_session": ev.isoformat(),
                    "horizon": horizon,
                    "mid_eval": e.mid,
                    "provenance": e.provenance.value,
                },
            )
        )
        summ.produced += 1
        summ.by_provenance[e.provenance.value] = summ.by_provenance.get(e.provenance.value, 0) + 1
    return out, summ


def research_store(
    calendar: TradingCalendar,
    quotes: Sequence[OptionQuote],
    underlyings: Iterable[UnderlyingQuote] = (),
    dividends: Iterable[DividendRow] = (),
    actions: Iterable[CorporateActionRow] = (),
    rates: Iterable[RateRow] = (),
    targets: Iterable[PITRecord] = (),
) -> PITStore:
    st = build_pit_store(calendar, quotes, underlyings, dividends, actions, rates)
    for t in targets:
        st.add(t)
    return st


def session_eligible(fold: Fold, sessions: Sequence[date], fitted_kinds: Sequence[str]) -> Any:
    """L6 eligibility on sessions: fitted kinds are eligible iff their event *session* is a
    training session of ``fold``; other kinds are context."""
    train = {sessions[i] for i in fold.train}
    kinds = set(fitted_kinds)

    def ok(r: PITRecord) -> bool:
        return r.kind not in kinds or r.event_ts.astimezone(NEW_YORK).date() in train

    return ok


@dataclass
class MidCarryProbe:
    """Integration probe (see module notes). ``leak``: None, "target", "eval_quote",
    "spread_on_eval" (fits its transform on evaluation-period quotes)."""

    calendar: TradingCalendar
    sessions: Sequence[date]
    fold_of: Mapping[date, Fold]
    leak: str | None = None
    config: Mapping[str, Any] = field(
        default_factory=lambda: {
            "allow_forecast_dividends": False,
            "vendor_fields_diagnostic": True,
        }
    )

    def _train_days(self, origin_day: date) -> list[date]:
        f = self.fold_of[origin_day]
        return sorted(self.sessions[i] for i in f.train)

    @staticmethod
    def _spread(quotes: Sequence[PITRecord]) -> tuple[NDArray[np.float64], list[str]]:
        rel = [
            ((r.payload["ask"] - r.payload["bid"]) / r.payload["mid"], r.record_id)
            for r in quotes
            if r.payload.get("mid") and r.payload["mid"] > 0
        ]
        if not rel:
            return np.array([np.nan]), []
        return np.array([float(np.median([x for x, _ in rel]))]), sorted(i for _, i in rel)

    def _fit(self, store: PITStore, origin: datetime) -> tuple[NDArray[np.float64], list[str]]:
        d = origin.astimezone(NEW_YORK).date()
        if self.leak == "spread_on_eval":
            quotes = [r for r in store.all() if r.kind == "quote" and "contract_id" in r.payload]
        else:
            train = set(self._train_days(d))
            quotes = [
                r
                for r in store.view(origin).records("quote")
                if "contract_id" in r.payload and r.event_ts.astimezone(NEW_YORK).date() in train
            ]
        return self._spread(quotes)

    def fit_transforms(self, store: PITStore, origin: datetime) -> dict[str, NDArray[np.float64]]:
        return {"spread_scale": self._fit(store, origin)[0]}

    def run(self, store: PITStore, origin: datetime) -> PipelineOutput:
        d = origin.astimezone(NEW_YORK).date()
        view = store.view(origin)
        latest: dict[str, PITRecord] = {}
        for r in view.records("quote"):
            if "contract_id" in r.payload and r.payload.get("mid") is not None:
                latest[r.key] = r  # records() is sorted by event time: keep the latest
        ids = sorted(latest)
        mids = np.array([float(latest[i].payload["mid"]) for i in ids])
        features: dict[str, NDArray[np.float64]] = {"origin_mid": mids}
        prov: dict[str, set[str]] = {"origin_mid": {"quote"}}
        if self.leak == "target":
            tg = {
                r.key: r
                for r in store.all()
                if r.kind == "target" and r.payload["origin_session"] == d.isoformat()
            }
            features["future_mid"] = np.array(
                [float(tg[i].payload["mid_eval"]) if i in tg else np.nan for i in ids]
            )
            prov["future_mid"] = {"target"}
        if self.leak == "eval_quote":
            evq = [
                r
                for r in store.all()
                if r.kind == "quote" and r.available_ts > origin and r.payload.get("mid")
            ]
            m = float(np.mean([r.payload["mid"] for r in evq])) if evq else np.nan
            features["eval_mid_mean"] = np.full(mids.shape, m)
            prov["eval_mid_mean"] = {"quote"}
            view.accessed.extend(r.record_id for r in evq)
        scale, fit_ids = self._fit(store, origin)
        train = self._train_days(d)
        window = (
            (self.calendar.open_utc(train[0]), self.calendar.close_utc(train[-1]))
            if train
            else None
        )
        return PipelineOutput(
            features=features,
            outputs=mids,
            used_records=list(view.accessed),
            feature_provenance=prov,
            preprocessing_params={"spread_scale": scale},
            fit_records={"spread_scale": fit_ids},
            trade_date=origin,
            calibration_window=window,
        )
