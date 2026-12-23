"""The WRDS acquisition controls, offline, against a fake WRDS (synthetic rows; no licensed
data). Each control is shown to catch an intentional failure: failed or stale discovery,
schema drift in an earlier annual table, unconfirmed secids, missing licence authorization,
unbound approval, partial / corrupted / stale / unexpected files, duplicate downloads,
missing sample files, zero normalized rows, and identifiers in a shareable report.

Secids 900001-900003 are invented; table names follow the user's WRDS discovery output."""

from __future__ import annotations

import itertools
import math
import re
import shutil
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pyarrow as pa
import pytest

from amopt.data.adapters import optionmetrics_acquire as acq
from amopt.data.adapters.optionmetrics import COLUMNS
from amopt.data.adapters.optionmetrics_sql import (
    QUERY_SCOPE,
    count_sql,
    match_tables,
    pull_sql,
    secid_sql,
)
from amopt.data.licensing import Purpose, load_registry
from amopt.data.schema import Provenance

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
SPY, SPX, XSP = 900001, 900002, 900003  # invented
YEARS = (2022, 2023)
D = date(2023, 3, 15)


def _opt(secid: int, sym: str, k: int, cp: str, am: int, oid: int, d: date) -> dict[str, Any]:
    return {
        "secid": secid, "date": d, "symbol": sym, "exdate": date(2023, 4, 21), "cp_flag": cp,
        "strike_price": k, "best_bid": 1.0, "best_offer": 1.1, "volume": 5,
        "open_interest": 10, "impl_volatility": 0.2, "delta": 0.4, "optionid": oid,
        "contract_size": 100, "ss_flag": "0", "am_settlement": am, "expiry_indicator": None,
        "last_date": d,
    }  # fmt: skip


def _db(
    *, drop_xsp: bool = False, old_schema_2022: bool = False
) -> dict[str, list[dict[str, Any]]]:
    days = [date(2023, 3, d) for d in (13, 14, 15, 16, 17)]
    opts = []
    for i, d in enumerate(days):
        opts += [
            _opt(SPY, "SPY 230421C400000", 400000, "C", 0, 1, d),
            _opt(SPX, "SPX 230421C4000000", 4000000, "C", 1, 2, d),
            _opt(SPX, "SPXW 230421C4000000", 4000000, "C", 0, 3, d),
        ]
        if not drop_xsp:
            opts.append(_opt(XSP, "XSP 230421C400000", 400000, "C", 0, 4, d))
        del i
    op2022 = [dict(r, date=date(2022, 6, 1)) for r in opts[:3]]
    if old_schema_2022:
        op2022 = [{k: v for k, v in r.items() if k != "am_settlement"} for r in op2022]
    sec = [
        {"secid": s, "date": d, "close": c, "low": c - 1, "high": c + 1, "cfadj": 1.0}
        for d in days
        for s, c in ((SPY, 395.0), (SPX, 3950.0), (XSP, 395.0))
    ]
    return {
        "opprcd2022": op2022,
        "opprcd2023": opts,
        "opinfd": [
            {"secid": SPY, "div_convention": "x", "exercise_style": "A", "am_set_flag": "0"},
            {"secid": SPX, "div_convention": "I", "exercise_style": "E", "am_set_flag": "1"},
            {"secid": XSP, "div_convention": "I", "exercise_style": "E", "am_set_flag": "0"},
        ],
        "secnmd": [
            {
                "secid": s,
                "effect_date": date(2000, 1, 3),
                "ticker": t,
                "issuer": "SYNTH",
                "cusip": "00000000",
            }
            for s, t in ((SPY, "SPY"), (SPX, "SPX"), (XSP, "XSP"), (900009, "SPY"))
        ],
        "secprd": sec,
        "distrd": [
            {
                "secid": SPY,
                "record_date": date(2022, 12, 19),
                "seq_num": 1,
                "ex_date": date(2022, 12, 16),
                "amount": 1.78,
                "adj_factor": 1.0,
                "declare_date": date(2022, 12, 15),
                "payment_date": date(2023, 1, 31),
                "link_secid": None,
                "distr_type": "1",
                "frequency": None,
                "currency": "USD",
                "approx_flag": None,
                "cancel_flag": "0",
                "liquid_flag": None,
            },
        ],
        "zerocd": [{"date": d, "days": 30, "rate": 4.6} for d in days],
        "fwdprd2022": [],
        "fwdprd2023": [
            {
                "secid": SPX,
                "date": D,
                "expiration": date(2023, 4, 21),
                "amsettlement": 1,
                "forwardprice": 3960.0,
            }
        ],
        "idxdvd": [{"secid": SPX, "date": D, "rate": 1.6}],
        "vsurfd2022": [],
        "vsurfd2023": [
            {
                "secid": SPX,
                "date": D,
                "days": 30,
                "delta": 50,
                "cp_flag": "C",
                "impl_volatility": 0.2,
                "dispersion": 0.01,
            }
        ],
        "hvold2022": [],
        "hvold2023": [{"secid": SPY, "date": D, "days": 30, "volatility": 0.18}],
    }


class FakeWRDS:
    """Evaluates exactly the SQL shapes the module generates against in-memory tables."""

    def __init__(self, tables: dict[str, list[dict[str, Any]]]) -> None:
        self.tables = tables
        self.calls: list[str] = []
        self.fail_after: int | None = None

    def list_tables(self, library: str) -> list[str]:
        assert library == "optionm"
        return sorted(self.tables)

    def describe_table(self, library: str, table: str) -> list[str]:
        rows = self.tables[table]
        if rows:
            return list(rows[0])
        name = re.sub(r"\d{4}$", "", table)  # empty annual table: same schema as its dataset
        ds = {"fwdprd": "forward_price", "vsurfd": "volatility_surface",
              "hvold": "historical_volatility"}[name]  # fmt: skip
        return list(COLUMNS[ds].values())

    def raw_sql(self, sql: str) -> pa.Table:
        self.calls.append(sql)
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            raise ConnectionError("simulated dropped connection")
        count = sql.startswith("SELECT COUNT(*)")
        group = "GROUP BY secid" in sql
        inner = sql[sql.index("(") + 1 : sql.rindex(")")] if count else sql
        table = re.search(r"FROM optionm\.(\w+)", inner).group(1)  # type: ignore[union-attr]
        rows = self.tables[table]
        cols = [c.strip() for c in inner.split(" FROM ")[0][len("SELECT ") :].split(",")]

        def ints(rx: str) -> set[int] | None:
            m = re.search(rx, inner)
            return {int(x) for x in m.group(1).split(",")} if m else None

        secids, days = ints(r"secid IN \(([^)]*)\)"), ints(r"days IN \(([^)]*)\)")
        tick = re.search(r"ticker IN \(([^)]*)\)", inner)
        tickers = {t.strip(" '") for t in tick.group(1).split(",")} if tick else None
        btw = re.search(r"(\w+) BETWEEN '([\d-]+)' AND '([\d-]+)'", inner)
        dte = re.search(r"\(exdate - date\) <= (\d+)", inner)
        out = []
        for r in rows:
            if secids is not None and r["secid"] not in secids:
                continue
            if tickers is not None and r["ticker"] not in tickers:
                continue
            if days is not None and r["days"] not in days:
                continue
            if btw and not (date.fromisoformat(btw.group(2)) <= r[btw.group(1)]
                            <= date.fromisoformat(btw.group(3))):  # fmt: skip
                continue
            if dte and (r["exdate"] - r["date"]).days > int(dte.group(1)):
                continue
            out.append(r)
        if group:
            agg: dict[int, list[date]] = {}
            for r in out:
                agg.setdefault(r["secid"], []).append(r["date"])
            return pa.Table.from_pylist([
                {"secid": s, "n": len(v), "first_date": min(v), "last_date": max(v)}
                for s, v in sorted(agg.items())
            ])  # fmt: skip
        if count:
            return pa.Table.from_pylist([{"n": len(out)}])
        for c in cols:
            if rows and c not in rows[0]:
                raise KeyError(f'column "{c}" does not exist')
        return pa.Table.from_pylist([{c: r[c] for c in cols} for r in out]) if out else (
            pa.table({c: pa.array([], pa.null()) for c in cols})
        )  # fmt: skip


@pytest.fixture
def lic(tmp_path: Path) -> Path:
    p = tmp_path / "licences.toml"
    shutil.copy(ROOT / "data" / "licences.toml", p)
    return p


def _setup(tmp_path: Path, db: FakeWRDS) -> tuple[Path, dict[str, Any], acq.AcquisitionSpec]:
    out = tmp_path / "wrds"
    disc = acq.run_discovery(db, out, YEARS)
    acq.lookup_secids(db, out, disc, ["SPY", "SPX", "XSP"])
    (out / "secids.json").write_text('{"SPY": 900001, "SPX": 900002, "XSP": 900003}')
    spec = acq.AcquisitionSpec.of(acq.load_secids(out), years=YEARS)
    return out, disc, spec


# ----------------------------------------------------------------------------------- SQL
def test_every_query_is_filtered_and_scoped() -> None:
    sql = pull_sql("option_price", "opprcd2023", secids=[1, 2], start=D, end=D,
                   max_days_to_expiry=730)  # fmt: skip
    assert "secid IN (1, 2)" in sql
    assert "date BETWEEN '2023-03-15' AND '2023-03-15'" in sql
    assert "(exdate - date) <= 730" in sql
    assert pull_sql("option_info", "opinfd", secids=[1]).endswith("WHERE secid IN (1)")
    with pytest.raises(ValueError, match="secid filter"):
        pull_sql("option_info", "opinfd", secids=None)
    with pytest.raises(ValueError, match="date window"):
        pull_sql("security_price", "secprd", secids=[1])
    with pytest.raises(ValueError, match="undated"):
        pull_sql("security_name", "secnmd", secids=[1], start=D, end=D)
    with pytest.raises(ValueError, match="no secid"):
        pull_sql("zero_curve", "zerocd", secids=[1], start=D, end=D)
    with pytest.raises(ValueError, match="max_days_to_expiry"):
        pull_sql("option_price", "opprcd2023", secids=[1], start=D, end=D)
    with pytest.raises(ValueError, match="table name"):
        pull_sql("zero_curve", "zerocd; DROP TABLE x", secids=None, start=D, end=D)
    with pytest.raises(ValueError, match="ticker"):
        secid_sql("secnmd", ["SPY'); --"])
    with pytest.raises((TypeError, ValueError)):
        pull_sql("option_price", "opprcd2023", secids=["1 OR 1=1"], start=D, end=D,  # type: ignore[list-item]
                 max_days_to_expiry=1)  # fmt: skip
    assert "SELECT *" not in secid_sql("secnmd", ["SPY"])
    assert count_sql("zero_curve", "zerocd", secids=None, start=D, end=D).startswith(
        "SELECT COUNT(*)"
    )
    assert set(QUERY_SCOPE) == set(acq.DATASETS)
    t = match_tables(["opprcd2014", "opprcd2015", "secnmd", "opinfd", "stdopd"])
    assert t["option_price"] == {"2014": "opprcd2014", "2015": "opprcd2015"}
    assert t["volatility_surface"] == {}


def test_sample_and_full_share_dependencies_and_filters(tmp_path: Path) -> None:
    db = FakeWRDS(_db())
    _, disc, spec = _setup(tmp_path, db)
    sample, full = acq.plan(spec, disc, "sample"), acq.plan(spec, disc, "full")
    assert {p.dataset for p in sample} == {p.dataset for p in full} == set(acq.DATASETS)
    undated = {p.dataset: p.sql for p in sample if p.dataset in acq.UNDATED}
    assert undated == {p.dataset: p.sql for p in full if p.dataset in acq.UNDATED}
    for p in sample + full:
        assert ("secid IN" in p.sql) is (p.dataset != "zero_curve")
        assert ("BETWEEN" in p.sql) is (p.dataset not in acq.UNDATED)
    # v2 partitioning: option prices by calendar month, every other dated dataset by year
    assert len([p for p in full if p.dataset == "option_price"]) == 12 * len(YEARS)
    assert len([p for p in full if p.dataset == "security_price"]) == len(YEARS)


# ----------------------------------------------------------------------------- discovery
def test_discovery_checks_every_annual_table_and_leaves_nothing_on_failure(tmp_path: Path) -> None:
    out = tmp_path / "wrds"
    good = acq.run_discovery(FakeWRDS(_db()), out, YEARS)
    assert good["ok"]
    assert "opprcd2022" in good["described"]
    assert (out / "discovery.json").exists()
    # an EARLIER annual table lacks a mapped column: the old discovery checked only the latest
    with pytest.raises(acq.AcquisitionError, match=r"opprcd2022.*am_settlement"):
        acq.run_discovery(FakeWRDS(_db(old_schema_2022=True)), out, YEARS)
    assert not (out / "discovery.json").exists()  # the stale success was removed
    assert (out / "discovery_failed.json").exists()
    with pytest.raises(acq.AcquisitionError, match="no successful discovery"):
        acq.require_discovery(out, YEARS)
    with pytest.raises(acq.AcquisitionError, match=r"no table for \[2021\]"):
        acq.run_discovery(FakeWRDS(_db()), out, (2021, 2022, 2023))


def test_discovery_manifest_must_be_current(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "wrds"
    acq.run_discovery(FakeWRDS(_db()), out, YEARS)
    assert acq.require_discovery(out, YEARS)["ok"]
    with pytest.raises(acq.AcquisitionError, match="older than 30 days"):
        acq.require_discovery(out, YEARS, now=datetime.now(UTC) + timedelta(days=31))
    with pytest.raises(acq.AcquisitionError, match="requested years"):
        acq.require_discovery(out, (2015, 2023))
    monkeypatch.setattr(acq, "COLUMNS_SHA256", "changed")
    with pytest.raises(acq.AcquisitionError, match="mapping changed"):
        acq.require_discovery(out, YEARS)


# -------------------------------------------------------------------------------- secids
def test_secids_must_come_from_the_lookup(tmp_path: Path) -> None:
    db = FakeWRDS(_db())
    out = tmp_path / "wrds"
    disc = acq.run_discovery(db, out, YEARS)
    (out / "secids.json").write_text('{"SPY": 900001}')
    with pytest.raises(acq.AcquisitionError, match="run `secids` first"):
        acq.load_secids(out)
    acq.lookup_secids(db, out, disc, ["SPY", "SPX"])
    assert acq.load_secids(out) == {"SPY": SPY}
    for bad, msg in (
        ('{"SPY": 123456}', "not among the Security_Name candidates"),
        ('{"SPY": 900001, "SPX": 900001}', "not among|share one secid"),
        ('{"SPY": true}', "positive integer"),
        ('{"AAPL": 900001}', "research universe"),
        ("[]", "non-empty object"),
    ):
        (out / "secids.json").write_text(bad)
        with pytest.raises(acq.AcquisitionError, match=msg):
            acq.load_secids(out)


# ------------------------------------------------------------------------------- licence
def test_personal_authorization_is_local_and_the_register_is_not_edited(
    tmp_path: Path, lic: Path
) -> None:
    """Finding 4: the authorization used to be written into the tracked licence register.
    It now goes to the git-ignored data/wrds/authorization.json; the register is unchanged."""
    out = tmp_path / "wrds"
    before = lic.read_bytes()
    acq.require_licence(lic, Purpose.ACQUIRE_LOCAL)  # dataset terms permit local acquisition
    with pytest.raises(acq.AcquisitionError, match="no local authorization"):
        acq.require_acquisition(lic, out)
    with pytest.raises(acq.AcquisitionError, match="verbatim"):
        acq.record_authorization(out, "Test User", date(2026, 12, 22), "yes")
    p = acq.record_authorization(out, "Test User", date(2026, 12, 22), acq.AUTH_STATEMENT)
    assert p.parent == out
    assert lic.read_bytes() == before  # the tracked register was not touched
    acq.require_acquisition(lic, out)
    with pytest.raises(acq.AcquisitionError, match="retention deadline"):
        acq.require_acquisition(lic, out, need_retention=True)
    acq.record_authorization(out, "Test User", date(2026, 12, 22), acq.AUTH_STATEMENT,
                             retain_until=date(2027, 5, 31))  # fmt: skip
    acq.require_acquisition(lic, out, need_retention=True)
    with pytest.raises(acq.AcquisitionError, match="has passed"):
        acq.require_authorization(out, today=date(2027, 6, 1))
    p.write_text(p.read_text().replace(acq.AUTH_STATEMENT[:20], "Something else entirely"))
    with pytest.raises(acq.AcquisitionError, match="another statement"):
        acq.require_authorization(out)


def test_the_authorization_is_generic_and_precedes_any_specification(tmp_path: Path) -> None:
    """Finding 3: the statement used to authorize "the subset described in estimate.json",
    which does not exist when `authorize` runs. It now names no specification, and the
    specification is approved separately after estimate and sample validation."""
    assert "estimate.json" not in acq.AUTH_STATEMENT
    assert "separate approval" in acq.AUTH_STATEMENT
    out = tmp_path / "wrds"
    acq.record_authorization(out, "Test User", date(2026, 12, 22), acq.AUTH_STATEMENT)
    assert not (out / "estimate.json").exists()  # authorized with no specification in sight


def test_the_repository_register_records_dataset_terms_only() -> None:
    lic = load_registry(ROOT / "data" / "licences.toml")["wrds_optionmetrics_ivydb"]
    assert lic.status == "available"
    assert lic.permitted == {Purpose.ACQUIRE_LOCAL, Purpose.RESEARCH, Purpose.PUBLISH_AGGREGATES}
    assert Purpose.REDISTRIBUTE not in lic.permitted  # raw rows stay private
    assert Purpose.COMMIT_TO_GIT not in lic.permitted
    assert lic.retain_until is None  # personal: kept in the local authorization
    text = (ROOT / "data" / "licences.toml").read_text()
    assert "authorized_by" not in text


# --------------------------------------------------------------------- estimate / approve
def _validated(tmp_path: Path) -> tuple[FakeWRDS, Path, dict[str, Any], acq.AcquisitionSpec]:
    db = FakeWRDS(_db())
    out, disc, spec = _setup(tmp_path, db)
    acq.estimate(db, out, spec, disc)
    acq.download(db, out, spec, disc, "sample")
    res = acq.validate_sample(out, spec, disc, "percent", provenance=Provenance.SAMPLE,
                              dataset_id="sample_fixtures")  # fmt: skip
    assert res.status == "PASS", res.failures
    acq.write_reports(out, res)
    return db, out, disc, spec


def test_full_acquisition_is_bound_to_the_reviewed_specification(tmp_path: Path) -> None:
    db = FakeWRDS(_db())
    out, disc, spec = _setup(tmp_path, db)
    with pytest.raises(acq.AcquisitionError, match="run `estimate` first"):
        acq.approve(out, spec, disc, spec.sha256(), "Test User")
    est = acq.estimate(db, out, spec, disc)
    assert set(est["rows_by_dataset"]) == set(acq.DATASETS)  # auxiliary tables included
    assert est["total_rows"] == sum(r["rows"] for r in est["parts"])
    assert est["secids_without_option_rows"] == []
    (out / "APPROVED_FULL").touch()  # the old empty marker
    with pytest.raises(acq.AcquisitionError, match="not an approval"):
        acq.require_approval(out, spec, disc)
    (out / "APPROVED_FULL").unlink()
    _, out, disc, spec = _validated(tmp_path / "v")
    with pytest.raises(acq.AcquisitionError, match="does not match"):
        acq.approve(out, spec, disc, "0" * 64, "Test User")
    acq.approve(out, spec, disc, spec.sha256(), "Test User")
    acq.require_approval(out, spec, disc)
    other = acq.AcquisitionSpec.of({"SPY": SPY}, years=YEARS)
    with pytest.raises(acq.AcquisitionError, match="another specification"):
        acq.require_approval(out, other, disc)
    est_p = out / "estimate.json"
    est_p.write_text(est_p.read_text().replace('"total_rows"', '"total_rows" '))
    with pytest.raises(acq.AcquisitionError, match="changed after the approval"):
        acq.require_approval(out, spec, disc)


def test_approval_requires_a_passing_sample_validation(tmp_path: Path) -> None:
    """Finding 1: approval used to need only the estimate. It now needs a PASS validation of a
    sample drawn under the same specification and the current discovery manifest."""
    db = FakeWRDS(_db())
    out, disc, spec = _setup(tmp_path, db)
    acq.estimate(db, out, spec, disc)
    with pytest.raises(acq.AcquisitionError, match="no successful sample validation"):
        acq.approve(out, spec, disc, spec.sha256(), "Test User")
    acq.download(db, out, spec, disc, "sample")
    failed = acq.validate_sample(out, spec, disc, None)  # unit not confirmed: FAIL
    acq.write_reports(out, failed)
    assert not (out / acq.VALIDATION_RECORD).exists()
    with pytest.raises(acq.AcquisitionError, match="no successful sample validation"):
        acq.approve(out, spec, disc, spec.sha256(), "Test User")
    passed = acq.validate_sample(out, spec, disc, "percent", provenance=Provenance.SAMPLE,
                                 dataset_id="sample_fixtures")  # fmt: skip
    acq.write_reports(out, passed)
    acq.approve(out, spec, disc, spec.sha256(), "Test User")


def test_approval_follows_the_current_discovery_and_the_validated_sample(tmp_path: Path) -> None:
    db, out, disc, spec = _validated(tmp_path)
    acq.approve(out, spec, disc, spec.sha256(), "Test User")
    # a fresh discovery with a different table layout is another manifest
    db.tables["secprd2023"] = db.tables["secprd"]
    disc2 = acq.run_discovery(db, out, YEARS)
    assert acq.discovery_sha(disc2) != acq.discovery_sha(disc)
    with pytest.raises(acq.AcquisitionError, match="discovery changed after the approval"):
        acq.require_approval(out, spec, disc2)
    with pytest.raises(acq.AcquisitionError, match="another discovery"):
        acq.approve(out, spec, disc2, spec.sha256(), "Test User")
    # tampering with the validated sample invalidates the approval
    _, out3, disc3, spec3 = _validated(tmp_path / "b")
    acq.approve(out3, spec3, disc3, spec3.sha256(), "Test User")
    man = out3 / "sample" / "manifest.json"
    man.write_text(man.read_text() + " ")
    with pytest.raises(acq.AcquisitionError, match="sample changed after it was validated"):
        acq.require_approval(out3, spec3, disc3)
    _, out4, disc4, spec4 = _validated(tmp_path / "c")
    acq.approve(out4, spec4, disc4, spec4.sha256(), "Test User")
    rec = out4 / acq.VALIDATION_RECORD
    rec.write_text(rec.read_text().replace('"PASS"', '"PASS" '))
    with pytest.raises(acq.AcquisitionError, match="validation changed after the approval"):
        acq.require_approval(out4, spec4, disc4)


# ---------------------------------------------------------------------- download / verify
def test_download_is_verified_resumable_and_never_duplicated(tmp_path: Path) -> None:
    db = FakeWRDS(_db())
    out, disc, spec = _setup(tmp_path, db)
    db.calls.clear()
    db.fail_after = 4  # the connection drops after four parts
    no_retry = acq.DownloadConfig(retry=acq.RetryPolicy(attempts=1))
    with pytest.raises(ConnectionError):
        acq.download(db, out, spec, disc, "sample", config=no_retry)
    probs = acq.verify(out, spec, disc, "sample")
    assert any("not downloaded (partial acquisition)" in p for p in probs)
    db.fail_after = None
    stray_tmp = out / "sample" / "zero_curve" / "2023.parquet.tmp"
    stray_tmp.parent.mkdir(parents=True, exist_ok=True)
    stray_tmp.write_bytes(b"half a file")
    log: list[str] = []
    acq.download(db, out, spec, disc, "sample", log=log)  # resumes
    assert sum("skipped" in x for x in log) == 4
    assert any("temporary" in x for x in log)
    assert acq.verify(out, spec, disc, "sample") == []
    n_calls = len(db.calls)
    acq.download(db, out, spec, disc, "sample")  # nothing left to do: no query runs
    assert len(db.calls) == n_calls
    # corruption is detected and never silently overwritten
    victim = next(
        p.path(out) for p in acq.plan(spec, disc, "sample") if p.dataset == "option_price"
    )
    victim.write_bytes(victim.read_bytes() + b"x")
    assert any("sha256 mismatch" in p for p in acq.verify(out, spec, disc, "sample"))
    with pytest.raises(acq.AcquisitionError, match="sha256 mismatch"):
        acq.download(db, out, spec, disc, "sample")
    victim.unlink()
    assert any("missing file" in p for p in acq.verify(out, spec, disc, "sample"))
    # an unknown file in the acquisition folder is refused
    (out / "sample" / "option_price" / "1999.parquet").write_bytes(b"")
    with pytest.raises(acq.AcquisitionError, match="unexpected file"):
        acq.download(db, out, spec, disc, "sample")
    # a manifest from another specification is refused
    other = acq.AcquisitionSpec.of({"SPY": SPY}, years=YEARS)
    with pytest.raises(acq.AcquisitionError, match="another specification"):
        acq.download(db, out, other, disc, "sample")


# ------------------------------------------------------------------------------ validate
def _sample(tmp_path: Path, **kw: Any) -> tuple[Path, dict[str, Any], acq.AcquisitionSpec]:
    db = FakeWRDS(_db(**kw))
    out, disc, spec = _setup(tmp_path, db)
    acq.download(db, out, spec, disc, "sample")
    return out, disc, spec


def test_validation_passes_only_when_everything_required_is_present(tmp_path: Path) -> None:
    out, disc, spec = _sample(tmp_path)
    res = acq.validate_sample(out, spec, disc, "percent", provenance=Provenance.SAMPLE,
                              dataset_id="sample_fixtures")  # fmt: skip
    assert res.status == "PASS", res.failures
    sh = res.shareable
    assert sh["quotes_by_underlying"] == {"SPX": 10, "SPY": 5, "XSP": 5}
    assert sh["quotes_by_underlying_root_settlement_style"] == {
        "SPX/SPX/AM/european": 5, "SPX/SPXW/PM/european": 5, "SPY/SPY/PM/american": 5,
        "XSP/XSP/PM/european": 5,
    }  # fmt: skip
    assert sh["dividends_ingested"] == 1  # declared before the window: the look-back works
    assert sh["zero_curve_rate_max"] == 4.6
    loc, shp = acq.write_reports(out, res)
    assert loc.parent.name == "local"
    assert shp.parent.name == "shareable"
    text = shp.read_text()
    assert "900001" not in text  # no identifiers in the shareable summary
    assert "SPY 230421" not in text
    assert "900001" in loc.read_text()  # the local diagnostics keep row-level detail
    no_unit = acq.validate_sample(out, spec, disc, None, provenance=Provenance.SAMPLE,
                                  dataset_id="sample_fixtures")  # fmt: skip
    assert no_unit.status == "FAIL"
    assert any("unit not confirmed" in f for f in no_unit.failures)


def test_validation_fails_on_zero_rows_or_missing_files(tmp_path: Path) -> None:
    out, disc, spec = _sample(tmp_path / "a", drop_xsp=True)
    res = acq.validate_sample(out, spec, disc, "percent", provenance=Provenance.SAMPLE,
                              dataset_id="sample_fixtures")  # fmt: skip
    assert res.status == "FAIL"
    assert "XSP: zero normalized option quotes in the sample" in res.failures
    out2, disc2, spec2 = _sample(tmp_path / "b")
    next(p.path(out2) for p in acq.plan(spec2, disc2, "sample")
         if p.dataset == "zero_curve").unlink()  # fmt: skip
    res2 = acq.validate_sample(out2, spec2, disc2, "percent")
    assert res2.status == "FAIL"
    assert any("missing file" in f for f in res2.failures)
    empty = tmp_path / "c"
    empty.mkdir()
    res3 = acq.validate_sample(empty, spec2, disc2, "percent")
    assert res3.status == "FAIL"
    assert res3.failures == ["sample: no manifest (nothing downloaded)"]


def test_validation_fails_when_the_screen_rejects_every_quote(tmp_path: Path) -> None:
    """Finding 2: a sample whose normalized quotes were ALL rejected by the quality screen
    used to pass. Crossed markets (bid above offer) are rejected by the Phase 4 screen."""
    tables = _db()
    tables["opprcd2023"] = [
        dict(r, best_bid=2.0, best_offer=1.0) if r["secid"] == XSP else r
        for r in tables["opprcd2023"]
    ]
    db = FakeWRDS(tables)
    out, disc, spec = _setup(tmp_path, db)
    acq.download(db, out, spec, disc, "sample")
    res = acq.validate_sample(out, spec, disc, "percent", provenance=Provenance.SAMPLE,
                              dataset_id="sample_fixtures")  # fmt: skip
    assert res.shareable["quotes_by_underlying"]["XSP"] == 5  # normalized ...
    assert "XSP" not in res.shareable["quotes_accepted_by_screen_by_underlying"]  # ... rejected
    assert res.status == "FAIL"
    assert "XSP: every normalized quote was rejected by the quality screen" in res.failures
    acq.write_reports(out, res)
    assert not (out / acq.VALIDATION_RECORD).exists()


def test_shareable_reports_refuse_identifiers() -> None:
    acq.assert_shareable({"counts": {"SPX/SPXW/PM/european": 3}, "share": 0.25, "ok": True})
    for bad in (
        {"issues": ["optionid 123456789 on 2023-03-15: terms changed"]},
        {"x": "SPXW 230421C4000000"},
        {"rows": [{"secid": 1}]},
        {"cusip": "78462F103"},
        {"note": "a" * 200},
    ):
        with pytest.raises(acq.AcquisitionError, match="shareable report"):
            acq.assert_shareable(bad)


# ===================================================== full-acquisition hardening (v2 pipeline)
# Simulated WRDS responses only: chunked streaming, interruptions, low disk and memory limits,
# corruption, duplicates, schema drift, reconciliation and the v1 -> v2 sample migration.
from collections.abc import Iterator  # noqa: E402
from decimal import Decimal  # noqa: E402

import pyarrow.parquet as pq  # noqa: E402

from amopt.data.adapters import wrds_stream as ws  # noqa: E402


class StreamingFake(FakeWRDS):
    """FakeWRDS plus ``iter_sql``: yields the result lazily in chunks with one schema, and can
    fail transiently in the middle of a part (after ``fail_chunks`` chunks, ``fail_times``)."""

    def __init__(self, tables: dict[str, list[dict[str, Any]]]) -> None:
        super().__init__(tables)
        self.fail_chunks: int | None = None
        self.fail_times = 0
        self.fail_exc: type[Exception] = ConnectionError
        self.streamed: list[str] = []
        self.reconnects = 0
        self.schema_drift = False

    def reconnect(self) -> None:
        self.reconnects += 1

    def iter_sql(self, sql: str, chunk_rows: int) -> Iterator[pa.Table]:
        self.streamed.append(sql)
        t = self.raw_sql(sql)
        for i, j in enumerate(range(0, max(t.num_rows, 1), chunk_rows)):
            if self.fail_chunks is not None and i == self.fail_chunks and self.fail_times > 0:
                self.fail_times -= 1
                raise self.fail_exc("simulated connection reset mid-part")
            chunk = t.slice(j, chunk_rows)
            if self.schema_drift and i == 1:
                chunk = chunk.cast(pa.schema([pa.field(f.name, pa.string()) for f in chunk.schema]))
            yield chunk


def _big_db(per_day: int = 40) -> dict[str, list[dict[str, Any]]]:
    """The fixture tables with many option rows per day (unique optionid per row)."""
    t = _db()
    days = [date(2023, 3, d) for d in (13, 14, 15, 16, 17)] + [date(2023, 1, 5), date(2023, 7, 3)]
    rows = []
    for d in days:
        for k in range(per_day):
            rows.append(_opt(SPY, f"SPY 230421C{400000 + 1000 * k:06d}", 400000 + 1000 * k, "C",
                             0, 10_000 + k, d))  # fmt: skip
    t["opprcd2023"] = rows + [r for r in t["opprcd2023"] if r["secid"] != SPY]
    return t


def _cfg(**kw: Any) -> acq.DownloadConfig:
    retry = acq.RetryPolicy(attempts=3, delays_s=(1, 2))
    base: dict[str, Any] = {"chunk_rows": 1000, "retry": retry}
    return acq.DownloadConfig(**(base | kw))


def test_stream_schema_comes_from_the_database_types() -> None:
    desc = [("secid", 23), ("date", 1082), ("best_bid", 1700), ("symbol", 1043), ("x", 701)]
    sch = ws.schema_from_description(desc)
    assert [str(f.type) for f in sch] == ["int64", "date32[day]", "double", "string", "double"]
    t = ws.rows_to_table([(1, date(2023, 1, 3), Decimal("1.25"), "A", None),
                          (2, None, None, None, 2.0)], sch)  # fmt: skip
    assert t.column("best_bid").to_pylist() == [1.25, None]
    empty = ws.rows_to_table([(None, None, None, None, None)], sch)  # all-null chunk
    assert empty.schema.equals(sch)
    with pytest.raises(ws.StreamError, match="OID 9999"):
        ws.schema_from_description([("weird", 9999)])
    with pytest.raises(ws.StreamError, match="row width"):
        ws.rows_to_table([(1, 2)], sch)
    with pytest.raises(acq.AcquisitionError, match="chunk_rows"):
        acq.DownloadConfig(chunk_rows=ws.MAX_CHUNK_ROWS + 1)


def test_monthly_option_parts_tile_each_year_and_change_the_specification(tmp_path: Path) -> None:
    db = StreamingFake(_db())
    _, disc, spec = _setup(tmp_path, db)
    full = [p for p in acq.plan(spec, disc, "full") if p.dataset == "option_price"]
    for y in YEARS:
        wins = [w for p in full if p.label.startswith(str(y)) if (w := acq._window(p.sql))]
        assert len(wins) == 12
        assert wins[0][0] == date(y, 1, 1)
        assert wins[-1][1] == date(y, 12, 31)
        for a, b in itertools.pairwise(wins):
            assert b[0] - a[1] == timedelta(days=1)  # contiguous, no overlap, no gap
    assert len({p.key for p in full}) == len(full)
    # the partitioning is part of the specification: a new hash, the old one recognisable
    assert spec.sha256() != spec.legacy_v1_sha256()
    assert "partitioning" in spec.to_dict()
    # the sample plan (the validated week) is unchanged by the new partitioning
    assert [p.label for p in acq.plan(spec, disc, "sample") if p.dataset == "option_price"] == [
        "2023"
    ]


def test_parts_are_streamed_in_chunks_into_row_groups(tmp_path: Path) -> None:
    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    msgs: list[str] = []
    m = acq.download(db, out, spec, disc, "sample", config=_cfg(chunk_rows=50),
                     progress=msgs.append)  # fmt: skip
    e = m["parts"]["option_price/2023"]
    assert e["rows"] == 5 * 40 + 5 * 3  # 40 SPY rows a day plus one SPX, SPXW and XSP row
    assert e["row_groups"] == math.ceil(e["rows"] / 50)
    assert e["compression"] == "zstd"
    assert pq.ParquetFile(acq.Part("sample", "option_price", "2023", "", "").path(out)).metadata \
        .row_group(0).column(0).compression == "ZSTD"  # fmt: skip
    assert db.streamed  # data parts came through iter_sql, not raw_sql
    assert any("rows/s" in x and "peak RSS" in x and "free" in x for x in msgs)
    assert acq.verify(out, spec, disc, "sample", deep=True) == []


def test_a_transient_failure_mid_part_is_retried_from_a_clean_file(tmp_path: Path) -> None:
    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    db.fail_chunks, db.fail_times = 2, 2  # two resets in the middle of the first part
    slept: list[float] = []
    m = acq.download(db, out, spec, disc, "sample", config=_cfg(chunk_rows=20),
                     sleep=slept.append)  # fmt: skip
    assert slept == [1, 2]
    assert db.reconnects == 2
    assert not list((out / "sample").rglob("*.tmp"))
    assert acq.verify(out, spec, disc, "sample", deep=True) == []
    assert sum(e["rows"] for e in m["parts"].values()) == sum(
        pq.read_metadata(p.path(out)).num_rows for p in acq.plan(spec, disc, "sample")
    )


def test_exhausted_retries_leave_nothing_half_written_and_resume_completes(tmp_path: Path) -> None:
    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    db.fail_chunks, db.fail_times = 1, 99
    with pytest.raises(ConnectionError):
        acq.download(
            db, out, spec, disc, "sample", config=_cfg(chunk_rows=20), sleep=lambda _: None
        )
    assert not list((out / "sample").rglob("*.tmp"))
    assert not (out / "sample" / ".download.lock").exists()
    assert any("not downloaded" in p for p in acq.verify(out, spec, disc, "sample"))
    db.fail_times = 0
    acq.download(db, out, spec, disc, "sample", config=_cfg(chunk_rows=20))
    assert acq.verify(out, spec, disc, "sample", deep=True) == []


def test_non_transient_errors_are_not_retried(tmp_path: Path) -> None:
    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    db.fail_chunks, db.fail_times, db.fail_exc = 0, 1, ValueError
    slept: list[float] = []
    with pytest.raises(ValueError, match="simulated"):
        acq.download(db, out, spec, disc, "sample", config=_cfg(), sleep=slept.append)
    assert slept == []


def test_a_killed_run_and_a_concurrent_run_are_handled(tmp_path: Path) -> None:
    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    base = out / "sample"
    base.mkdir(parents=True)
    # a killed run: a stale lock (no such process) and a half-written part
    (base / ".download.lock").write_text("999999999")
    (base / "option_price").mkdir()
    (base / "option_price" / "2023.parquet.tmp").write_bytes(b"PAR1 half")
    log: list[str] = []
    acq.download(db, out, spec, disc, "sample", config=_cfg(), log=log)
    assert any("incomplete temporary" in x for x in log)
    assert acq.verify(out, spec, disc, "sample") == []
    # a live lock refuses a second concurrent download. Since the PR #9 review the lock is a
    # kernel flock held by the running process (a pid written to a file is no longer a
    # lock: see test_pr9_review.py for the empty-file and pid-reuse cases)
    holder = acq._lock(base)
    try:
        with pytest.raises(acq.AcquisitionError, match="another download"):
            acq.download(db, out, spec, disc, "sample", config=_cfg())
        assert any(".download.lock" in p for p in acq.verify(out, spec, disc, "sample"))
    finally:
        holder.release()


def test_low_disk_space_stops_before_a_part_is_written(tmp_path: Path) -> None:
    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    acq.estimate(db, out, spec, disc)
    with pytest.raises(acq.AcquisitionError, match="GiB free"):
        acq.download(db, out, spec, disc, "sample", config=_cfg(), disk_free=lambda p: 10**6)
    assert not list((out / "sample").rglob("*.parquet"))


def test_a_memory_limit_stops_after_the_current_part_and_keeps_progress(tmp_path: Path) -> None:
    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    with pytest.raises(acq.AcquisitionError, match="peak memory"):
        acq.download(db, out, spec, disc, "sample", config=_cfg(max_rss_bytes=1))
    done = acq._read_json(out / "sample" / "manifest.json")["parts"]
    assert len(done) == 1  # the finished part is kept and verified
    log: list[str] = []
    acq.download(db, out, spec, disc, "sample", config=_cfg(), log=log)
    assert sum("skipped" in x for x in log) == 1
    assert acq.verify(out, spec, disc, "sample") == []


def test_duplicates_window_violations_and_schema_drift_stop_a_part(tmp_path: Path) -> None:
    t = _big_db()
    t["opprcd2023"].append(dict(t["opprcd2023"][0]))  # an exact duplicate (optionid, date)
    db = StreamingFake(t)
    out, disc, spec = _setup(tmp_path, db)
    with pytest.raises(acq.AcquisitionError, match="duplicate"):
        acq.download(db, out, spec, disc, "sample", config=_cfg())
    assert "option_price/2023" not in acq._read_json(out / "sample" / "manifest.json")["parts"]
    db2 = StreamingFake(_big_db())
    out2, disc2, spec2 = _setup(tmp_path / "b", db2)
    real = db2.raw_sql

    def shifted(sql: str) -> pa.Table:  # the database returns a row outside the window
        tb = real(sql)
        if "opprcd2023" in sql and tb.num_rows and "date" in tb.column_names:
            col = tb.column_names.index("date")
            tb = tb.set_column(col, "date", pa.array([date(2023, 9, 1)] * tb.num_rows))
        return tb

    db2.raw_sql = shifted  # type: ignore[method-assign]
    with pytest.raises(acq.AcquisitionError, match="outside the part window"):
        acq.download(db2, out2, spec2, disc2, "sample", config=_cfg())
    db3 = StreamingFake(_big_db())
    out3, disc3, spec3 = _setup(tmp_path / "c", db3)
    db3.schema_drift = True
    with pytest.raises(acq.AcquisitionError, match="schema changed"):
        acq.download(db3, out3, spec3, disc3, "sample", config=_cfg(chunk_rows=20))


def test_full_download_reconciles_with_the_estimate_and_vintage_changes_need_a_reason(
    tmp_path: Path,
) -> None:
    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    acq.estimate(db, out, spec, disc)
    acq.download(db, out, spec, disc, "full", config=_cfg())
    assert acq.verify(out, spec, disc, "full", deep=True) == []
    rep = acq.reconcile(out, spec)
    assert rep["status"] == "MATCH"
    assert rep["downloaded_rows"] == rep["estimate_rows"]
    # a vendor vintage change after the estimate: rows added to one month
    shutil.rmtree(out / "full")
    db.tables["opprcd2023"].append(
        _opt(SPX, "SPXW 230421C4100000", 4100000, "C", 0, 77, date(2023, 7, 5))
    )
    acq.download(db, out, spec, disc, "full", config=_cfg())
    rep = acq.reconcile(out, spec)
    assert rep["status"] == "DIFFERENCES"
    assert [d["key"] for d in rep["differences"]] == ["option_price/2023-07"]
    with pytest.raises(acq.AcquisitionError, match="20 characters"):
        acq.accept_reconciliation(out, spec, "vintage", "Test User")
    acq.accept_reconciliation(out, spec, "OptionMetrics vintage update between estimate and pull",
                              "Test User")  # fmt: skip
    assert acq.reconcile(out, spec)["status"] == "DIFFERENCES_ACCEPTED"


def test_a_v1_sample_migrates_without_bypassing_any_gate(tmp_path: Path) -> None:
    db, out, disc, spec = _validated(tmp_path)
    acq.estimate(db, out, spec, disc)
    acq.approve(out, spec, disc, spec.sha256(), "Test User")
    # rewrite the chain as v1 code would have left it: everything bound to the v1 hash
    man = out / "sample" / "manifest.json"
    m = acq._read_json(man)
    m["spec_sha256"] = spec.legacy_v1_sha256()
    acq._write_json(man, m)
    files_before = {p: p.read_bytes() for p in (out / "sample").rglob("*.parquet")}
    notes = acq.migrate_sample_v1(out, spec, disc)
    assert any("next: validate" in n for n in notes)
    assert (out / "sample" / "manifest.v1.json").exists()
    assert {p: p.read_bytes() for p in (out / "sample").rglob("*.parquet")} == files_before
    for gone in ("estimate.json", str(acq.VALIDATION_RECORD), "APPROVED_FULL.json"):
        assert not (out / gone).exists()
    assert acq.verify(out, spec, disc, "sample") == []
    # every gate must be passed again under the new hash
    with pytest.raises(acq.AcquisitionError, match="no approval"):
        acq.require_approval(out, spec, disc)
    with pytest.raises(acq.AcquisitionError, match="run `estimate` first"):
        acq.approve(out, spec, disc, spec.sha256(), "Test User")
    acq.estimate(db, out, spec, disc)
    with pytest.raises(acq.AcquisitionError, match="no successful sample validation"):
        acq.approve(out, spec, disc, spec.sha256(), "Test User")
    res = acq.validate_sample(out, spec, disc, "percent", provenance=Provenance.SAMPLE,
                              dataset_id="sample_fixtures")  # fmt: skip
    acq.write_reports(out, res)
    with pytest.raises(acq.AcquisitionError, match="does not match"):
        acq.approve(out, spec, disc, spec.legacy_v1_sha256(), "Test User")  # old hash refused
    acq.approve(out, spec, disc, spec.sha256(), "Test User")
    acq.require_approval(out, spec, disc)
    with pytest.raises(acq.AcquisitionError, match="already belongs"):
        acq.migrate_sample_v1(out, spec, disc)


def test_migration_refuses_a_changed_or_foreign_sample(tmp_path: Path) -> None:
    _, out, disc, spec = _validated(tmp_path)
    man = out / "sample" / "manifest.json"
    m = acq._read_json(man)
    m["spec_sha256"] = spec.legacy_v1_sha256()
    acq._write_json(man, m)
    victim = next(iter((out / "sample" / "option_price").glob("*.parquet")))
    victim.write_bytes(victim.read_bytes() + b"x")
    with pytest.raises(acq.AcquisitionError, match="sha256 mismatch"):
        acq.migrate_sample_v1(out, spec, disc)
    m["spec_sha256"] = "0" * 64
    acq._write_json(man, m)
    with pytest.raises(acq.AcquisitionError, match="download the sample again"):
        acq.migrate_sample_v1(out, spec, disc)


def test_full_processing_is_incremental_and_bounded_by_trading_day(tmp_path: Path) -> None:
    from amopt.data.adapters import optionmetrics_process as proc

    db = StreamingFake(_big_db())
    out, disc, spec = _setup(tmp_path, db)
    with pytest.raises(acq.AcquisitionError, match="not complete"):
        list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE,
                          dataset_id="sample_fixtures"))  # fmt: skip
    acq.download(db, out, spec, disc, "full", config=_cfg())
    lines = list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE,
                              dataset_id="sample_fixtures"))  # fmt: skip
    assert len(lines) == 12 * len(YEARS)
    man = acq._read_json(out / "normalized" / "manifest.json")["months"]
    assert man["2023-03"]["rows_in"] == 5 * 40 + 5 * 3
    assert man["2023-03"]["quotes"] + sum(man["2023-03"]["excluded_by_reason"].values()) == \
        man["2023-03"]["rows_in"]  # fmt: skip
    qf = pq.ParquetFile(out / "normalized" / "option_quotes" / "2023-03.parquet")
    assert qf.metadata.num_row_groups == 5  # one per trade date
    again = list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE,
                              dataset_id="sample_fixtures"))  # fmt: skip
    assert all("skipped" in x for x in again)
    (out / "normalized" / "option_quotes" / "2023-03.parquet").write_bytes(b"corrupt")
    redo = list(proc.process(out, spec, disc, provenance=Provenance.SAMPLE,
                             dataset_id="sample_fixtures"))  # fmt: skip
    assert [x for x in redo if "skipped" not in x] == [x for x in redo if x.startswith("2023-03")]
