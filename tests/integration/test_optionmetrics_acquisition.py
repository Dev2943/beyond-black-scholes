"""The WRDS acquisition helpers, offline: table discovery, SQL construction, and the sample
validation step run on a hand-written sample (no WRDS connection, no licensed data)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from amopt.data.adapters.optionmetrics_sql import count_sql, match_tables, pull_sql, secid_sql

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


def test_table_discovery() -> None:
    names = [
        "opprcd2014",
        "opprcd2015",
        "opprcd2023",
        "secnmd",
        "secprd2023",
        "zerocd",
        "distrd",
        "idxdvd",
        "fwdprd2023",
        "vsurfd2023",
        "hvold2023",
        "opinfd",
        "stdopd",
    ]
    t = match_tables(names)
    assert t["option_price"] == {"2014": "opprcd2014", "2015": "opprcd2015", "2023": "opprcd2023"}
    assert t["security_name"] == {"all": "secnmd"}
    assert t["volatility_surface"] == {"2023": "vsurfd2023"}
    assert match_tables(["foo"])["zero_curve"] == {}


def test_sql_is_built_only_from_validated_values() -> None:
    sql = pull_sql(
        "option_price",
        "opprcd2023",
        secids=[108105, 109820],
        start=date(2023, 3, 13),
        end=date(2023, 3, 17),
        max_days_to_expiry=730,
    )
    assert sql.startswith("SELECT ")
    assert "FROM optionm.opprcd2023 WHERE secid IN (108105, 109820)" in sql
    assert "date BETWEEN '2023-03-13' AND '2023-03-17'" in sql
    assert "(exdate - date) <= 730" in sql
    assert "strike_price" in sql
    assert "best_offer" in sql
    z = pull_sql("zero_curve", "zerocd", secids=[1], start=date(2023, 1, 1), end=date(2023, 1, 2))
    assert "secid" not in z.split("WHERE")[1]  # the zero curve has no secid
    assert count_sql(
        "zero_curve", "zerocd", secids=None, start=date(2023, 1, 1), end=date(2023, 1, 2)
    ).startswith("SELECT COUNT(*)")
    with pytest.raises(ValueError, match="table name"):
        pull_sql(
            "zero_curve",
            "zerocd; DROP TABLE x",
            secids=None,
            start=date(2023, 1, 1),
            end=date(2023, 1, 2),
        )
    with pytest.raises(ValueError, match="ticker"):
        secid_sql("secnmd", ["SPY'); --"])
    with pytest.raises((TypeError, ValueError)):
        pull_sql(
            "option_price",
            "opprcd2023",
            secids=["1 OR 1=1"],  # type: ignore[list-item]
            start=date(2023, 1, 1),
            end=date(2023, 1, 2),
        )
    assert "ticker IN ('SPY', 'SPX')" in secid_sql("secnmd", ["SPY", "SPX"])


def _write(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)


def test_validate_step_on_a_hand_written_sample(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "validate_sample", ROOT / "scripts" / "wrds" / "validate_sample.py"
    )
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_sample"] = mod
    spec.loader.exec_module(mod)
    s = tmp_path / "sample"
    base = {
        "secid": 1001,
        "symbol": "SPY 230421C400000",
        "exdate": date(2023, 4, 21),
        "cp_flag": "C",
        "strike_price": 400000,
        "best_bid": 9.85,
        "best_offer": 9.92,
        "volume": 10,
        "open_interest": 100,
        "impl_volatility": 0.2,
        "delta": 0.5,
        "optionid": 11,
        "contract_size": 100,
        "ss_flag": "0",
        "am_settlement": 0,
        "expiry_indicator": None,
        "last_date": date(2023, 3, 15),
    }
    _write(
        s / "option_price.parquet",
        [{**base, "date": date(2023, 3, 15)}, {**base, "date": date(2023, 3, 16)}],
    )
    _write(s / "option_info.parquet", [{"optionid": 11, "secid": 1001, "exercise_style": "A"}])
    _write(
        s / "security_price.parquet",
        [
            {
                "secid": 1001,
                "date": date(2023, 3, d),
                "close": 395.0,
                "low": 390.0,
                "high": 396.0,
                "cfadj": 1.0,
            }
            for d in (15, 16)
        ],
    )
    _write(s / "zero_curve.parquet", [{"date": date(2023, 3, 15), "days": 30, "rate": 4.6}])
    mod.validate(tmp_path, {"SPY": 1001}, "percent")
    rep = json.loads((tmp_path / "reports" / "sample_report.json").read_text())
    assert rep["quotes_normalized"] == 2
    assert rep["quotes_by_root_settlement"] == {"SPY/SPY/PM/american": 2}
    assert rep["zero_curve_rate_max"] == 4.6
    assert rep["rates"] == 1
    assert "underlying_missing" not in rep["screen_reasons"]
    assert "underlying_desync" not in rep["screen_reasons"]  # 15:59 vs 16:00 is within limits
