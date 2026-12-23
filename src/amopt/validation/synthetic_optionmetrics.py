"""SIMULATED OptionMetrics IvyDB-shaped tables and an in-memory WRDS stand-in (no market data).

Used to test the acquisition, processing and research workflows end to end without licensed
data, and to give the owner a dry run of every report before running it on the real sample.
Every number here is generated:

* index options (SPX AM monthlies, SPXW PM weeklies, XSP PM) are European prices of a Heston
  truth (COS) on a forward with a continuous index yield;
* SPY options are AMERICAN prices of the Phase 1D FD engine with a discrete cash dividend
  inside the window, at the Heston truth's implied volatility for the same moneyness and
  maturity (so the smile is realistic, the exercise style is right, and nothing is quoted from
  a vendor);
* quotes are mid +/- a half-spread rounded to the tick (bids below a tick become 0, so zero
  bids and wide spreads appear where they do in markets); vendor implied volatilities are the
  truth plus noise, with the documented missing code -99.99 for zero bids and a random 8%.

Secids 900001-900003 are invented. Table names follow the owner's discovery output.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date, timedelta
from typing import Any

import numpy as np
import pyarrow as pa

from amopt.models.dynamics import Heston
from amopt.pricing.bsm import bsm_price
from amopt.pricing.contracts import CashDividend, MarketState, VanillaContract
from amopt.pricing.fd import FDConfig, FDEngine
from amopt.pricing.fourier import cos_price
from amopt.pricing.iv import implied_vol

__all__ = ["DAYS", "SECIDS", "InMemoryWRDS", "tables"]

SECIDS = {"SPY": 900001, "SPX": 900002, "XSP": 900003}
DAYS = tuple(date(2023, 3, d) for d in (13, 14, 15, 16, 17))
TRUTH = Heston(0.035, 2.0, 0.045, 0.6, -0.7)
RATE_PCT = 4.6
INDEX_YIELD = 0.016
SPY_DIV = (date(2023, 3, 17), 1.506)  # ex-date inside the window, declared before it


def _round(x: float, tick: float, up: bool) -> float:
    f = math.ceil if up else math.floor
    return round(f(x / tick - 1e-9 if up else x / tick + 1e-9) * tick, 4)


def _quote(mid: float, tick: float, rng: np.random.Generator) -> tuple[float, float]:
    half = max(tick / 2, 0.02 * mid * (1 + rng.uniform(0, 1.5)))
    bid = _round(mid - half, tick, up=False)
    ask = _round(mid + half, tick, up=True)
    return max(bid, 0.0), max(ask, tick)


def tables(
    seed: int = 7, n_strikes: int = 15, *, fd_grid: int = 200
) -> dict[str, list[dict[str, Any]]]:
    rng = np.random.default_rng(seed)
    r = math.log(1 + RATE_PCT / 100)  # treat the percent rate as continuously compounded
    spx0 = 3900.0
    path = spx0 * np.exp(np.cumsum(rng.normal(0, 0.01, len(DAYS))))
    expiries = {
        "SPX": [(date(2023, 4, 21), 1), (date(2023, 6, 16), 1)],  # AM monthlies (3rd Friday)
        "SPXW": [(date(2023, 3, 24), 0), (date(2023, 3, 31), 0), (date(2023, 9, 29), 0)],
        "XSP": [(date(2023, 3, 24), 0), (date(2023, 4, 21), 0)],
        "SPY": [(date(2023, 3, 24), 0), (date(2023, 4, 21), 0), (date(2023, 6, 16), 0)],
    }
    ks = np.linspace(-0.22, 0.12, n_strikes)
    fd = FDEngine(FDConfig(space_steps=fd_grid, time_steps=fd_grid))
    opts: list[dict[str, Any]] = []
    sec: list[dict[str, Any]] = []
    fwd: list[dict[str, Any]] = []
    oid = 1
    ids: dict[tuple[str, date, str, int], int] = {}
    for d, spx in zip(DAYS, path, strict=True):
        spot = {"SPX": float(spx), "XSP": float(spx) / 10, "SPY": float(spx) / 10 - 1.3}
        for u, s in spot.items():
            sec.append(
                {
                    "secid": SECIDS[u],
                    "date": d,
                    "close": round(s, 2),
                    "low": s * 0.99,
                    "high": s * 1.01,
                    "cfadj": 1.0,
                }
            )
        for root, exps in expiries.items():
            u = "SPX" if root == "SPXW" else root
            S = spot[u]
            q = 0.0 if u == "SPY" else INDEX_YIELD
            tick = 0.05 if u == "SPX" else 0.01
            step = 5.0 if u == "SPX" else 1.0
            for exp, am in exps:
                T = (exp - d).days / 365.0
                if T <= 0:
                    continue
                F = S * math.exp((r - q) * T)
                if u == "SPX":
                    fwd.append(
                        {
                            "secid": SECIDS[u],
                            "date": d,
                            "expiration": exp,
                            "amsettlement": am,
                            "forwardprice": round(F, 4),
                        }
                    )
                for k in ks:
                    K = round(F * math.exp(k * math.sqrt(max(T, 1 / 52) / 0.25)) / step) * step
                    if K <= 0:
                        continue
                    for cp in ("C", "P"):
                        call = cp == "C"
                        # truth IV of the index smile at this forward moneyness and maturity
                        pr = cos_price(
                            lambda uu, t: TRUTH.cf(uu, t, r, INDEX_YIELD),
                            100.0,
                            100.0 * K / F * math.exp((r - INDEX_YIELD) * T),
                            T,
                            r,
                            INDEX_YIELD,
                            is_call=call,
                        )
                        Kn = 100.0 * K / F * math.exp((r - INDEX_YIELD) * T)
                        iv = implied_vol(pr.value, 100.0, Kn, T, r, INDEX_YIELD, is_call=call)
                        if not (pr.ok and iv.ok):
                            continue
                        sig = iv.iv
                        if u == "SPY":
                            divs = tuple(
                                CashDividend((SPY_DIV[0] - d).days / 365.0 + 1e-6, SPY_DIV[1])
                                for _ in [0]
                                if d < SPY_DIV[0] < exp
                            )
                            st = MarketState(S, r, 0.0, sig, divs)
                            c = VanillaContract.of("call" if call else "put", "american", K, T)
                            p = fd.price(c, st)
                            if not p.ok:
                                continue
                            mid = p.value
                        else:
                            mid = float(bsm_price(S, K, T, r, q, sig, is_call=call).price)
                        bid, ask = _quote(mid, tick, rng)
                        sym_root = root if u != "SPX" or root == "SPXW" else "SPX"
                        key = (sym_root, exp, cp, round(K * 1000))
                        if key not in ids:
                            ids[key] = oid
                            oid += 1
                        missing = bid == 0 or rng.uniform() < 0.08
                        vend = -99.99 if missing else round(sig + rng.normal(0, 0.002), 5)
                        opts.append(
                            {
                                "secid": SECIDS[u],
                                "date": d,
                                "symbol": f"{sym_root} {exp:%y%m%d}{cp}{round(K * 1000)}",
                                "exdate": exp,
                                "cp_flag": cp,
                                "strike_price": round(K * 1000),
                                "best_bid": bid,
                                "best_offer": ask,
                                "volume": int(rng.poisson(40)) if bid > 0 else 0,
                                "open_interest": int(rng.poisson(500))
                                if rng.uniform() > 0.05
                                else 0,
                                "impl_volatility": vend,
                                "delta": 0.5,
                                "optionid": ids[key],
                                "contract_size": 100,
                                "ss_flag": "0",
                                "am_settlement": am,
                                "expiry_indicator": "w" if root in ("SPXW",) else None,
                                "last_date": d,
                            }
                        )
    return {
        "opprcd2022": [],
        "opprcd2023": opts,
        "opinfd": [
            {
                "secid": SECIDS["SPY"],
                "div_convention": "x",
                "exercise_style": "A",
                "am_set_flag": "0",
            },
            {
                "secid": SECIDS["SPX"],
                "div_convention": "I",
                "exercise_style": "E",
                "am_set_flag": "1",
            },
            {
                "secid": SECIDS["XSP"],
                "div_convention": "I",
                "exercise_style": "E",
                "am_set_flag": "0",
            },
        ],
        "secnmd": [
            {
                "secid": s,
                "effect_date": date(2000, 1, 3),
                "ticker": t,
                "issuer": "SYNTH",
                "cusip": "00000000",
            }
            for t, s in SECIDS.items()
        ],
        "secprd": sec,
        "distrd": [
            {
                "secid": SECIDS["SPY"],
                "record_date": SPY_DIV[0] + timedelta(days=3),
                "seq_num": 1,
                "ex_date": SPY_DIV[0],
                "amount": SPY_DIV[1],
                "adj_factor": 1.0,
                "declare_date": date(2023, 3, 10),
                "payment_date": date(2023, 4, 28),
                "link_secid": None,
                "distr_type": "1",
                "frequency": None,
                "currency": "USD",
                "approx_flag": None,
                "cancel_flag": "0",
                "liquid_flag": None,
            }
        ],
        "zerocd": [
            {"date": d, "days": n, "rate": RATE_PCT}
            for d in DAYS
            for n in (7, 30, 91, 182, 365, 730)
        ],
        "fwdprd2022": [],
        "fwdprd2023": fwd,
        "idxdvd": [{"secid": SECIDS["SPX"], "date": d, "rate": 100 * INDEX_YIELD} for d in DAYS],
        "vsurfd2022": [],
        "vsurfd2023": [
            {
                "secid": SECIDS["SPX"],
                "date": d,
                "days": 30,
                "delta": 50,
                "cp_flag": "C",
                "impl_volatility": 0.2,
                "dispersion": 0.01,
            }
            for d in DAYS
        ],
        "hvold2022": [],
        "hvold2023": [
            {"secid": SECIDS["SPY"], "date": d, "days": 30, "volatility": 0.18} for d in DAYS
        ],
    }


class InMemoryWRDS:
    """Evaluates the SQL shapes that :mod:`amopt.data.adapters.optionmetrics_sql` generates
    against in-memory tables (a stand-in for WRDS in tests and dry runs; it is not a SQL
    engine)."""

    def __init__(
        self,
        tables_: dict[str, list[dict[str, Any]]],
        columns: dict[str, dict[str, str]] | None = None,
    ) -> None:
        self.tables = tables_
        self._columns = columns or {}

    def list_tables(self, library: str) -> list[str]:
        if library != "optionm":
            raise ValueError("only the optionm library is simulated")
        return sorted(self.tables)

    def describe_table(self, library: str, table: str) -> list[str]:
        rows = self.tables[table]
        if rows:
            return list(rows[0])
        base = re.sub(r"\d{4}$", "", table)
        for t, rs in self.tables.items():
            if re.sub(r"\d{4}$", "", t) == base and rs:
                return list(rs[0])
        return list(self._columns.get(base, {}).values())

    def iter_sql(self, sql: str, chunk_rows: int) -> Any:
        t = self.raw_sql(sql)
        if t.num_rows == 0:
            yield t
        for i in range(0, t.num_rows, chunk_rows):
            yield t.slice(i, chunk_rows)

    def raw_sql(self, sql: str) -> pa.Table:
        count = sql.startswith("SELECT COUNT(*)")
        group = "GROUP BY secid" in sql
        inner = sql[sql.index("(") + 1 : sql.rindex(")")] if count else sql
        m = re.search(r"FROM optionm\.(\w+)", inner)
        if m is None:
            raise ValueError("unsupported query")
        rows = self.tables[m.group(1)]
        cols = [c.strip() for c in inner.split(" FROM ")[0][len("SELECT ") :].split(",")]

        def ints(rx: str) -> set[int] | None:
            mm = re.search(rx, inner)
            return {int(x) for x in mm.group(1).split(",")} if mm else None

        secids, days = ints(r"secid IN \(([^)]*)\)"), ints(r"days IN \(([^)]*)\)")
        tick = re.search(r"ticker IN \(([^)]*)\)", inner)
        tickers = {t.strip(" '") for t in tick.group(1).split(",")} if tick else None
        btw = re.search(r"(\w+) BETWEEN '([\d-]+)' AND '([\d-]+)'", inner)
        dte = re.search(r"\(exdate - date\) <= (\d+)", inner)
        out: list[dict[str, Any]] = []
        for rr in rows:
            if secids is not None and rr["secid"] not in secids:
                continue
            if tickers is not None and rr["ticker"] not in tickers:
                continue
            if days is not None and rr["days"] not in days:
                continue
            if btw and not (
                date.fromisoformat(btw.group(2))
                <= rr[btw.group(1)]
                <= date.fromisoformat(btw.group(3))
            ):
                continue
            if dte and (rr["exdate"] - rr["date"]).days > int(dte.group(1)):
                continue
            out.append(rr)
        if group:
            agg: dict[int, list[date]] = {}
            for rr in out:
                agg.setdefault(rr["secid"], []).append(rr["date"])
            return pa.Table.from_pylist(
                [
                    {"secid": s, "n": len(v), "first_date": min(v), "last_date": max(v)}
                    for s, v in sorted(agg.items())
                ]
            )
        if count:
            return pa.Table.from_pylist([{"n": len(out)}])
        return (
            pa.Table.from_pylist([{c: rr[c] for c in cols} for rr in out])
            if out
            else (pa.table({c: pa.array([], pa.null()) for c in cols}))
        )

    def close(self) -> None:
        return None


def secids_json() -> str:
    return json.dumps(SECIDS)
