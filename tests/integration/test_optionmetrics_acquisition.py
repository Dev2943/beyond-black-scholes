"""The WRDS acquisition controls, offline, against a fake WRDS (synthetic rows; no licensed
data). Each control is shown to catch an intentional failure: failed or stale discovery,
schema drift in an earlier annual table, unconfirmed secids, missing licence authorization,
unbound approval, partial / corrupted / stale / unexpected files, duplicate downloads,
missing sample files, zero normalized rows, and identifiers in a shareable report.

Secids 900001-900003 are invented; table names follow the user's WRDS discovery output."""

from __future__ import annotations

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
    assert len([p for p in full if p.dataset == "option_price"]) == len(YEARS)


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
    with pytest.raises(ConnectionError):
        acq.download(db, out, spec, disc, "sample")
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
