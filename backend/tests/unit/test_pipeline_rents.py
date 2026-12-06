"""Rents pipeline on SYNTHETIC test rows (generated here; never shown in the app)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from app.pipelines.datasets.rents import COLUMNS, ID_FIELDS
from app.pipelines.run import ingest_file

SQFT = 10.763910416709722
LABELS = {
    "REGISTRATION_DATE": "Registration Date",
    "START_DATE": "Start Date",
    "END_DATE": "End Date",
    "VERSION_EN": "Version",
    "AREA_EN": "Area",
    "CONTRACT_AMOUNT": "Contract Amount",
    "ANNUAL_AMOUNT": "Annual Amount",
    "IS_FREE_HOLD_EN": "Is Free Hold?",
    "ACTUAL_AREA": "Property Size (sq.m)",
    "PROP_TYPE_EN": "Property Type",
    "PROP_SUB_TYPE_EN": "Property Sub Type",
    "ROOMS": "Number of Rooms",
    "USAGE_EN": "Usage",
    "NEAREST_METRO_EN": "Nearest Metro",
    "NEAREST_MALL_EN": "Nearest Mall",
    "NEAREST_LANDMARK_EN": "Nearest Landmark",
    "PARKING": "Parking",
    "TOTAL_PROPERTIES": "No of Units",
    "MASTER_PROJECT_EN": "Master Project",
    "PROJECT_EN": "Project",
}


def _day(ts: pd.Timestamp) -> str:
    return ts.strftime("%d-%m-%Y")


def _row(i: int, **over: object) -> dict[str, object]:
    start = pd.Timestamp(2026, 3, (i % 27) + 1)  # day-first; days above 12 make the format unambiguous
    annual = str(100_000 + (i % 9) * 500)
    base = {
        "REGISTRATION_DATE": _day(start - pd.Timedelta(days=20)),
        "START_DATE": _day(start),
        "END_DATE": _day(start + pd.DateOffset(years=1) - pd.Timedelta(days=1)),  # a one-year lease: 365 days
        "VERSION_EN": "New",
        "AREA_EN": "Synthetic Area One",
        "CONTRACT_AMOUNT": annual,
        "ANNUAL_AMOUNT": annual,
        "IS_FREE_HOLD_EN": "Free Hold",
        "ACTUAL_AREA": str(80.0 + (i % 5)),
        "PROP_TYPE_EN": "Unit",
        "PROP_SUB_TYPE_EN": "Flat",
        "ROOMS": "1 B/R",
        "USAGE_EN": "Residential",
        "NEAREST_METRO_EN": "Synthetic Metro",
        "NEAREST_MALL_EN": "Synthetic Mall",
        "NEAREST_LANDMARK_EN": "Synthetic Landmark",
        "PARKING": "1",
        "TOTAL_PROPERTIES": "1",
        "MASTER_PROJECT_EN": "Synthetic Master",
        "PROJECT_EN": f"SYN-{i:04d}",  # a synthetic tag to find rows again: the export has no contract number
        "SOMETHING_ELSE": "x",
    }
    base.update(over)
    return base


def _write(tmp: Path, rows: list[dict], name: str = "synthetic_rents.csv") -> Path:
    p = tmp / name
    pd.DataFrame(rows).to_csv(p, index=False)
    return p


def _report(m: dict) -> dict:
    return json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]


@pytest.fixture
def rents_csv(tmp_path: Path) -> Path:
    rows = [_row(i) for i in range(40)]
    rows += [
        _row(0),
        _row(0),  # two more copies of row 0: all three kept, each with its own id
        _row(100, START_DATE="31-02-2026"),  # impossible start date -> rejected
        _row(101, START_DATE=""),  # no start date -> rejected
        _row(102, ANNUAL_AMOUNT="", CONTRACT_AMOUNT="0"),  # no positive amount -> rejected
        # 20 days: too short to annualise, and no annual amount -> rejected
        _row(103, ANNUAL_AMOUNT="0", CONTRACT_AMOUNT="5000", START_DATE="01-03-2026", END_DATE="20-03-2026"),
        # 184 days and no annual amount -> annualised from the contract amount
        _row(104, ANNUAL_AMOUNT="", CONTRACT_AMOUNT="50000", START_DATE="01-03-2026", END_DATE="31-08-2026"),
        _row(105, TOTAL_PROPERTIES="12", ANNUAL_AMOUNT="1500000", CONTRACT_AMOUNT="1500000"),  # multi-unit
        _row(106, START_DATE="15-03-2026", END_DATE="14-03-2025"),  # ends before it starts
        _row(107, VERSION_EN="RENEW"),
        _row(108, VERSION_EN="Extension"),  # unknown version -> empty + warning
        _row(109, ANNUAL_AMOUNT="3000", CONTRACT_AMOUNT="3000"),  # implausibly low rent
        _row(110, ANNUAL_AMOUNT="2000000", CONTRACT_AMOUNT="2000000"),  # implausible rent per sq ft for a 1-bed
        _row(111, USAGE_EN="Commercial", PROP_SUB_TYPE_EN="Office", ROOMS="Office", ANNUAL_AMOUNT="2000000"),
        _row(112, ROOMS="Studio"),
        _row(113, ACTUAL_AREA=""),  # no size -> no rent per sq ft
        _row(114, ACTUAL_AREA="abc", ROOMS=""),  # unreadable size -> empty + warning; no room label
        _row(115, ANNUAL_AMOUNT="", END_DATE=""),  # no annual amount and no end date -> cannot annualise
    ]
    return _write(tmp_path, rows)


def test_rents_pipeline_end_to_end(rents_csv: Path, tmp_path: Path) -> None:
    m = ingest_file("rents", rents_csv, source_key="dld_rents", data_dir=tmp_path / "data")
    assert m["status"] == "succeeded"
    r = _report(m)
    assert r["counts"]["raw_rows"] == 58
    assert r["rejected"] == {"bad_date": 2, "non_positive_amount": 1, "cannot_annualise": 2}
    assert r["counts"]["stored_rows"] == 53
    assert r["counts"]["identical_rows"] == 2
    assert r["counts"]["annualised_rows"] == 1
    assert r["counts"]["multi_unit_contracts"] == 1
    issues = {(i["code"], i["field"]): i for i in r["issues"]}
    assert issues[("identical_rows", "source_record_id")]["severity"] == "info"
    assert issues[("identical_rows", "source_record_id")]["count"] == 2
    assert issues[("end_before_start", "end_date")]["severity"] == "warning"
    assert issues[("end_before_start", "end_date")]["count"] == 1
    assert issues[("unknown_version", "version")]["sample_rows"][0]["version"] == "Extension"
    assert issues[("unreadable_number", "size_sqm")]["sample_rows"][0]["size_sqm"] == "abc"
    assert issues[("rooms_not_a_bedroom_count", "rooms_raw")]["count"] == 1  # a blank room label is not counted
    assert issues[("bad_date", "start_date")]["sample_rows"][0]["start_date"] == "31-02-2026"
    steps = {s["name"]: s for s in r["steps"]}
    assert [s["name"] for s in r["steps"]][:4] == ["read_file", "map_columns", "clean_text", "assign_record_ids"]
    annualise = steps["annualise_amounts"]["params"]
    assert annualise["formula"] == "annual_amount_aed = contract_amount_aed * 365 / contract_days"
    assert annualise["min_contract_days"] == 28
    assert steps["parse_dates"]["params"]["formats"] == {
        "registration_date": "%d-%m-%Y",
        "start_date": "%d-%m-%Y",
        "end_date": "%d-%m-%Y",
    }

    df = pd.read_parquet(m["outputs"]["parquet"])
    assert len(df) == 53
    assert df["source_record_id"].str.fullmatch(r"[0-9a-f]{40}#\d+").all()
    assert df["source_record_id"].is_unique

    copies = df.loc[df["project_name"] == "SYN-0000", "source_record_id"]
    assert copies.str[:40].nunique() == 1  # identical rows share the hash ...
    assert list(copies.str.split("#").str[1]) == ["1", "2", "3"]  # ... and are numbered in file order

    by_tag = df.loc[df["project_name"] != "SYN-0000"].set_index("project_name")
    row = by_tag.loc["SYN-0104"]  # annualised from the contract amount
    assert bool(row["annualised"]) and row["contract_days"] == 184
    assert row["annual_amount_aed"] == pytest.approx(50_000 * 365 / 184, abs=0.01)
    assert row["contract_amount_aed"] == 50_000
    assert int(by_tag["annualised"].sum()) == 1

    row = by_tag.loc["SYN-0105"]  # multi-unit: kept, flagged, no rent per sq ft
    assert bool(row["is_multi_unit"]) and row["units_count"] == 12 and pd.isna(row["rent_per_sqft"])
    assert list(row["outlier_reasons"]) == ["multi_unit_contract"]

    row = by_tag.loc["SYN-0106"]  # end before start: kept, flagged, no contract length
    assert list(row["outlier_reasons"]) == ["end_before_start"] and pd.isna(row["contract_days"])
    assert row["annual_amount_aed"] == 103_500

    assert by_tag.loc["SYN-0001", "version"] == "new" and by_tag.loc["SYN-0107", "version"] == "renew"
    assert pd.isna(by_tag.loc["SYN-0108", "version"])
    assert list(by_tag.loc["SYN-0109", "outlier_reasons"]) == [
        "implausible_annual_rent",
        "implausible_rent_per_sqft",
        "rent_per_sqft_far_from_segment",
    ]
    assert "implausible_rent_per_sqft" in by_tag.loc["SYN-0110", "outlier_reasons"]
    assert "implausible_annual_rent" not in by_tag.loc["SYN-0110", "outlier_reasons"]
    assert not bool(by_tag.loc["SYN-0111", "is_outlier"])  # commercial: residential bounds do not apply
    assert pd.isna(by_tag.loc["SYN-0111", "bedrooms"])
    assert by_tag.loc["SYN-0112", "bedrooms"] == 0 and by_tag.loc["SYN-0001", "bedrooms"] == 1
    assert pd.isna(by_tag.loc["SYN-0113", "rent_per_sqft"])
    assert pd.isna(by_tag.loc["SYN-0114", "size_sqm"]) and pd.isna(by_tag.loc["SYN-0114", "bedrooms"])

    row = by_tag.loc["SYN-0001"]
    assert row["contract_days"] == 365 and bool(row["is_freehold"]) and not bool(row["is_multi_unit"])
    assert row["size_sqft"] == pytest.approx(81.0 * SQFT, abs=0.01)
    assert row["rent_per_sqft"] == pytest.approx(100_500 / (81.0 * SQFT), abs=0.01)
    assert row["start_date"] == pd.Timestamp("2026-03-02") and row["end_date"] == pd.Timestamp("2027-03-01")

    base = df.loc[df["project_name"].str.fullmatch(r"SYN-00\d\d")]
    assert len(base) == 42 and not base["is_outlier"].any()
    assert m["reporting_period_start"] == "2026-03-01" and m["reporting_period_end"] == "2026-03-27"
    assert "Row accounting" in Path(m["outputs"]["report"]).read_text(encoding="utf-8")


def test_record_id_follows_the_documented_recipe(tmp_path: Path) -> None:
    # Written out here so that a change to the recipe (which changes every id) is a deliberate one.
    assert ID_FIELDS == (
        "registration_date",
        "start_date",
        "end_date",
        "version",
        "area_name",
        "contract_amount",
        "annual_amount",
        "is_freehold_raw",
        "size_sqm",
        "property_type",
        "property_sub_type",
        "rooms_raw",
        "usage",
        "nearest_metro",
        "nearest_mall",
        "nearest_landmark",
        "parking_raw",
        "units_count",
        "master_project",
        "project_name",
    )
    rows = [_row(i) for i in range(25)]
    rows[0].update(MASTER_PROJECT_EN="Back\\slash", PROJECT_EN="Tower|One")  # values that need escaping
    # Without escaping, these two would both join to "...|x|y|z" and get the same hash.
    rows += [_row(500, MASTER_PROJECT_EN="x|y", PROJECT_EN="z"), _row(500, MASTER_PROJECT_EN="x", PROJECT_EN="y|z")]
    m = ingest_file("rents", _write(tmp_path, rows), source_key="dld_rents", data_dir=tmp_path / "d")
    field_key = {c.name: c.aliases[0] for c in COLUMNS}

    def escape(value: str) -> str:
        return value.replace("\\", "\\\\").replace("|", "\\|")

    text = "|".join(escape(str(rows[0][field_key[f]])) for f in ID_FIELDS)
    expected = hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest() + "#1"
    ids = pd.read_parquet(m["outputs"]["parquet"])["source_record_id"]
    assert ids.iloc[0] == expected
    assert ids.iloc[-1] != ids.iloc[-2] and ids.iloc[-1].endswith("#1") and ids.iloc[-2].endswith("#1")
    assert _report(m)["counts"]["identical_rows"] == 0


def test_display_label_headers_give_the_same_records(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(30)] + [_row(0)]
    keys = ingest_file("rents", _write(tmp_path, rows, "keys.csv"), source_key="dld_rents", data_dir=tmp_path / "a")
    labelled = [{LABELS.get(k, k): v for k, v in r.items()} for r in rows]
    labels = ingest_file(
        "rents", _write(tmp_path, labelled, "labels.csv"), source_key="dld_rents", data_dir=tmp_path / "b"
    )
    assert keys["status"] == labels["status"] == "succeeded"
    assert _report(keys)["steps"][1]["params"]["variant"] == "dld_portal_field_keys"
    assert _report(labels)["steps"][1]["params"]["variant"] == "dld_portal_display_labels"
    assert _report(labels)["steps"][1]["params"]["missing_optional"] == []
    a = pd.read_parquet(keys["outputs"]["parquet"])
    b = pd.read_parquet(labels["outputs"]["parquet"])
    assert a["source_record_id"].iloc[-1].endswith("#2")
    pd.testing.assert_frame_equal(a, b)  # ids and values depend on the data, not on the header style


def test_contract_amount_alone_is_annualised(tmp_path: Path) -> None:
    rows = [{k: v for k, v in _row(i).items() if k != "ANNUAL_AMOUNT"} for i in range(25)]
    m = ingest_file("rents", _write(tmp_path, rows), source_key="dld_rents", data_dir=tmp_path / "d")
    assert m["status"] == "succeeded"
    assert _report(m)["counts"]["annualised_rows"] == 25
    df = pd.read_parquet(m["outputs"]["parquet"])
    assert df["annualised"].all()
    assert (df["annual_amount_aed"] - df["contract_amount_aed"]).abs().max() < 0.01  # one-year leases: x 365 / 365


def test_empty_optional_date_columns_are_allowed(tmp_path: Path) -> None:
    rows = [_row(i, REGISTRATION_DATE="", END_DATE="") for i in range(25)]
    m = ingest_file("rents", _write(tmp_path, rows), source_key="dld_rents", data_dir=tmp_path / "d")
    assert m["status"] == "succeeded"
    r = _report(m)
    assert r["counts"]["stored_rows"] == 25 and r["rejected"] == {}
    assert {i["field"] for i in r["issues"] if i["code"] == "empty_date_column"} == {"registration_date", "end_date"}
    df = pd.read_parquet(m["outputs"]["parquet"])
    assert df["end_date"].isna().all() and df["contract_days"].isna().all()
    assert not df["annualised"].any()


def test_unreadable_values_become_missing_and_are_reported(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)]
    rows += [
        _row(200, END_DATE="99-99-2027"),  # unreadable end date -> empty, so no contract length
        _row(201, TOTAL_PROPERTIES="0"),  # impossible unit count -> empty (treated as one unit)
        _row(202, CONTRACT_AMOUNT="-100"),  # negative contract amount -> empty; the annual amount is used
        _row(203, IS_FREE_HOLD_EN="Maybe"),  # unknown freehold label -> empty
        _row(204, ANNUAL_AMOUNT="lots"),  # unreadable annual amount -> annualised from the contract amount
        # exactly 28 days, the shortest contract that is annualised
        _row(205, ANNUAL_AMOUNT="", CONTRACT_AMOUNT="7700", START_DATE="01-03-2026", END_DATE="28-03-2026"),
        _row(206, USAGE_EN=""),  # no usage -> residential checks cannot apply
        _row(207, ACTUAL_AREA="inf"),  # parses as infinity, which is not a usable size -> empty + warning
        _row(208, REGISTRATION_DATE="30-02-2026"),  # impossible registration date -> empty + warning
    ]
    m = ingest_file("rents", _write(tmp_path, rows), source_key="dld_rents", data_dir=tmp_path / "d")
    assert m["status"] == "succeeded"
    r = _report(m)
    assert r["rejected"] == {} and r["counts"]["stored_rows"] == 34 and r["counts"]["annualised_rows"] == 2
    issues = {(i["code"], i["field"]): i for i in r["issues"]}
    expected = {
        ("unreadable_date", "end_date"): ("end_date", "99-99-2027"),
        ("unreadable_date", "registration_date"): ("registration_date", "30-02-2026"),
        ("implausible_units_count", "units_count"): ("units_count", "0"),
        ("units_count_missing", "units_count"): ("source_record_id", None),  # the 0 above: assumed one unit
        ("non_positive_contract_amount", "contract_amount"): ("contract_amount", "-100.0"),
        ("unknown_freehold", "is_freehold_raw"): ("is_freehold_raw", "Maybe"),
        ("unreadable_number", "annual_amount"): ("annual_amount", "lots"),
        ("unreadable_number", "size_sqm"): ("size_sqm", "inf"),
        ("usage_missing", "usage"): ("source_record_id", None),
    }
    for key, (column, value) in expected.items():
        assert issues[key]["severity"] == "warning" and issues[key]["count"] == 1, key
        if value is not None:
            assert issues[key]["sample_rows"][0][column] == value, key

    by_tag = pd.read_parquet(m["outputs"]["parquet"]).set_index("project_name")
    assert pd.isna(by_tag.loc["SYN-0200", "end_date"]) and pd.isna(by_tag.loc["SYN-0200", "contract_days"])
    assert pd.isna(by_tag.loc["SYN-0201", "units_count"]) and not bool(by_tag.loc["SYN-0201", "is_multi_unit"])
    assert pd.notna(by_tag.loc["SYN-0201", "rent_per_sqft"])
    assert (
        pd.isna(by_tag.loc["SYN-0202", "contract_amount_aed"])
        and by_tag.loc["SYN-0202", "annual_amount_aed"] == 102_000
    )
    assert pd.isna(by_tag.loc["SYN-0203", "is_freehold"])
    assert bool(by_tag.loc["SYN-0204", "annualised"]) and by_tag.loc["SYN-0204", "annual_amount_aed"] == 103_000
    row = by_tag.loc["SYN-0205"]
    assert bool(row["annualised"]) and row["contract_days"] == 28
    assert row["annual_amount_aed"] == pytest.approx(7_700 * 365 / 28, abs=0.01)
    assert pd.isna(by_tag.loc["SYN-0207", "size_sqm"]) and pd.isna(by_tag.loc["SYN-0207", "rent_per_sqft"])
    assert pd.isna(by_tag.loc["SYN-0208", "registration_date"])
    assert not by_tag["is_outlier"].any()


def test_a_stated_unit_count_above_one_marks_a_multi_unit_contract(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)]
    rows += [
        _row(300, TOTAL_PROPERTIES="2.5"),  # not a whole number -> left empty, but still more than one unit
        _row(301, TOTAL_PROPERTIES="150000"),  # above the cap -> left empty, but still more than one unit
        _row(302, TOTAL_PROPERTIES=""),  # no count -> treated as one unit, with a warning
    ]
    m = ingest_file("rents", _write(tmp_path, rows), source_key="dld_rents", data_dir=tmp_path / "d")
    r = _report(m)
    issues = {(i["code"], i["field"]): i for i in r["issues"]}
    assert issues[("implausible_units_count", "units_count")]["count"] == 2
    assert issues[("units_count_missing", "units_count")]["count"] == 1
    assert issues[("units_count_missing", "units_count")]["severity"] == "warning"
    assert r["counts"]["multi_unit_contracts"] == 2
    by_tag = pd.read_parquet(m["outputs"]["parquet"]).set_index("project_name")
    for tag in ("SYN-0300", "SYN-0301"):
        row = by_tag.loc[tag]
        assert pd.isna(row["units_count"]) and bool(row["is_multi_unit"]) and pd.isna(row["rent_per_sqft"]), tag
        assert list(row["outlier_reasons"]) == ["multi_unit_contract"], tag
    row = by_tag.loc["SYN-0302"]
    assert pd.isna(row["units_count"]) and not bool(row["is_multi_unit"]) and pd.notna(row["rent_per_sqft"])


def test_a_file_without_a_units_column_reports_every_contract_as_assumed_single(tmp_path: Path) -> None:
    rows = [{k: v for k, v in _row(i).items() if k != "TOTAL_PROPERTIES"} for i in range(25)]
    m = ingest_file("rents", _write(tmp_path, rows), source_key="dld_rents", data_dir=tmp_path / "d")
    assert m["status"] == "succeeded"
    issues = {(i["code"], i["field"]): i for i in _report(m)["issues"]}
    assert issues[("units_count_missing", "units_count")]["count"] == 25


def test_time_of_day_does_not_change_the_contract_length(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)]
    for row in rows:  # a one-year lease that ends earlier in the day than it started is still 365 days
        row.update(START_DATE=row["START_DATE"] + " 11:00:00", END_DATE=row["END_DATE"] + " 10:00:00")
    rows[0]["END_DATE"] = rows[0]["START_DATE"].replace("11:00:00", "09:00:00")  # same day, earlier time
    m = ingest_file("rents", _write(tmp_path, rows), source_key="dld_rents", data_dir=tmp_path / "d")
    r = _report(m)
    assert {s["name"]: s for s in r["steps"]}["parse_dates"]["params"]["formats"]["end_date"] == "%d-%m-%Y %H:%M:%S"
    by_tag = pd.read_parquet(m["outputs"]["parquet"]).set_index("project_name")
    assert (by_tag.drop(index="SYN-0000")["contract_days"] == 365).all()
    row = by_tag.loc["SYN-0000"]  # starts and ends on the same day: one day, not "ends before it starts"
    assert row["contract_days"] == 1 and not bool(row["is_outlier"])


@pytest.mark.parametrize(
    ("over", "code"),
    [
        ({"START_DATE": ""}, "bad_date"),
        ({"ANNUAL_AMOUNT": "", "CONTRACT_AMOUNT": "0"}, "non_positive_amount"),
    ],
)
def test_when_every_row_is_rejected_each_is_counted_once(tmp_path: Path, over: dict, code: str) -> None:
    # Regression: pandas re-indexes an empty frame to a Series assigned to it, which brought rejected rows back.
    rows = [_row(i, **over) for i in range(25)]
    m = ingest_file("rents", _write(tmp_path, rows), source_key="dld_rents", data_dir=tmp_path / "d")
    r = _report(m)
    assert r["rejected"] == {code: 25}
    assert r["counts"]["stored_rows"] == 0
    assert len(pd.read_parquet(m["outputs"]["parquet"])) == 0


@pytest.mark.parametrize(
    ("dropped", "expected"),
    [
        (("START_DATE",), ("start_date",)),
        (("AREA_EN", "PROP_TYPE_EN"), ("area_name", "property_type")),
        (("ANNUAL_AMOUNT", "CONTRACT_AMOUNT"), ("annual_amount", "contract_amount")),
    ],
)
def test_missing_required_columns_fail_with_a_clear_message(
    tmp_path: Path, dropped: tuple[str, ...], expected: tuple[str, ...]
) -> None:
    rows = [{k: v for k, v in _row(i).items() if k not in dropped} for i in range(5)]
    m = ingest_file("rents", _write(tmp_path, rows, "bad.csv"), source_key="dld_rents", data_dir=tmp_path / "d")
    assert m["status"] == "failed"
    issue = _report(m)["issues"][0]
    assert issue["code"] == "schema_mismatch"
    assert all(name in issue["message"] for name in expected)
