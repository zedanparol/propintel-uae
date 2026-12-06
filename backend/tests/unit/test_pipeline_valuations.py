"""Valuations pipeline on SYNTHETIC test rows (generated here; never shown in the app)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from app.pipelines.run import ingest_file

SQFT = 10.763910416709722
HASHED_ID = r"sha1-[0-9a-f]{40}-\d+"

# DLD portal "valuations" export: field key -> display label.
LABELS = {
    "PROPERTY_TOTAL_VALUE": "Property Total Value",
    "AREA_EN": "Area",
    "ACTUAL_AREA": "Property Size (sq.m)",
    "PROCEDURE_YEAR": "Procedure Year",
    "PROCEDURE_NUMBER": "Procedure Number",
    "INSTANCE_DATE": "Transaction Date",
    "ACTUAL_WORTH": "Amount",
    "PROCEDURE_AREA": "Transaction Size (sq.m)",
    "PROPERTY_TYPE_EN": "Property Type",
    "PROP_SUB_TYPE_EN": "Property Sub Type",
}
# The same field keys, in the same order, by the canonical name the pipeline gives each one.
CANONICAL = (
    "property_total_value_aed",
    "area_name",
    "property_size_sqm",
    "procedure_year",
    "procedure_number",
    "valuation_date",
    "actual_worth_aed",
    "procedure_area_sqm",
    "property_type",
    "property_sub_type",
)


def _aed(value_per_sqft: float, size_sqm: float) -> str:
    return str(round(value_per_sqft * size_sqm * SQFT))


def _row(i: int, vpsf: float | None = None, **over: object) -> dict[str, object]:
    """One synthetic export row: transaction size 80-84 sq m, property size 10 sq m larger,
    both amounts at the same value per sq ft (about AED 1,500-1,650 unless `vpsf` is given)."""
    size = 80.0 + (i % 5)
    vpsf = 1500 + (i % 7) * 25 if vpsf is None else vpsf
    base = {
        "PROCEDURE_YEAR": "2026",
        "PROCEDURE_NUMBER": f"SYN-{i:04d}",
        "INSTANCE_DATE": f"{(i % 27) + 1:02d}-03-2026",  # day-first; days above 12 make it unambiguous
        "AREA_EN": "Synthetic Area One",
        "PROPERTY_TYPE_EN": "Unit",
        "PROP_SUB_TYPE_EN": "Flat",
        "ACTUAL_WORTH": _aed(vpsf, size),
        "PROCEDURE_AREA": str(size),
        "PROPERTY_TOTAL_VALUE": _aed(vpsf, size + 10),
        "ACTUAL_AREA": str(size + 10),
        "SOMETHING_ELSE": "x",
    }
    base.update(over)
    return base


def _documented_row_hash(row: dict[str, object]) -> str:
    """The hashed-id recipe as the module docstring states it, rebuilt independently of the module."""
    canonical = dict(zip(LABELS, CANONICAL, strict=True))
    payload = dict.fromkeys(CANONICAL) | {canonical[k]: v for k, v in row.items() if k in canonical}
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()


def _without(rows: list[dict], *keys: str) -> list[dict]:
    return [{k: v for k, v in r.items() if k not in keys} for r in rows]


def _labelled(rows: list[dict]) -> list[dict]:
    return [{LABELS.get(k, k): v for k, v in r.items()} for r in rows]


def _ingest(
    tmp: Path, rows: list[dict], name: str, columns: list[str] | None = None
) -> tuple[dict, dict, pd.DataFrame]:
    path = tmp / name
    frame = pd.DataFrame(rows, columns=columns)
    if path.suffix == ".xlsx":
        frame.to_excel(path, index=False)
    else:
        frame.to_csv(path, index=False)
    m = ingest_file("valuations", path, source_key="dld_valuations", data_dir=tmp / "data")
    report = json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]
    df = pd.read_parquet(m["outputs"]["parquet"]) if m["status"] == "succeeded" else pd.DataFrame()
    return m, report, df


def _reasons(value: object) -> list[str]:
    return [] if value is None else list(value)


@pytest.fixture
def rows() -> list[dict[str, object]]:
    out = [_row(i) for i in range(40)]
    out += [
        _row(100, INSTANCE_DATE="31-02-2026"),  # impossible date -> rejected
        _row(101, ACTUAL_WORTH="0", PROPERTY_TOTAL_VALUE="-5"),  # no positive amount -> rejected
        _row(102, ACTUAL_WORTH="", PROPERTY_TOTAL_VALUE=""),  # no amount at all -> rejected
        _row(103, AREA_EN=""),  # no area -> rejected
        _row(104, PROPERTY_TYPE_EN="N/A"),  # placeholder property type -> missing -> rejected
        _row(0),  # exact duplicate of row 0 -> removed
        _row(1, ACTUAL_WORTH="999999"),  # same procedure as row 1, different content -> conflicting
        _row(110, PROCEDURE_AREA=""),  # no transaction size -> property basis
        _row(111, ACTUAL_WORTH="about 2m"),  # unreadable amount -> missing -> property basis
        _row(112, PROCEDURE_AREA="", ACTUAL_AREA=""),  # no size at all -> no value per sq ft
        _row(113, ACTUAL_WORTH="0"),  # zero amount -> missing -> property basis
        _row(120, vpsf=40_000),  # Unit above AED 30,000 per sq ft -> implausible
        _row(121, vpsf=20, PROPERTY_TYPE_EN="Villa", PROP_SUB_TYPE_EN="Villa"),  # below AED 50 -> implausible
        _row(122, vpsf=20, PROPERTY_TYPE_EN="Land", PROP_SUB_TYPE_EN="Residential"),  # no bounds for land
        _row(123, vpsf=9_000),  # plausible on its own but far from its segment -> robust flag
        _row(130, PROCEDURE_NUMBER=""),  # no procedure number -> row-hash id
        _row(130, PROCEDURE_NUMBER=""),  # identical copy -> exact duplicate despite a different occurrence
        _row(131, PROCEDURE_YEAR=""),  # no procedure year -> row-hash id
    ]
    return out


def test_valuations_pipeline_end_to_end(rows: list[dict], tmp_path: Path) -> None:
    m, r, df = _ingest(tmp_path, rows, "synthetic_valuations.csv")
    assert m["status"] == "succeeded"
    assert r["counts"]["raw_rows"] == 58
    assert r["rejected"] == {"bad_date": 1, "missing_area": 1, "missing_property_type": 1, "no_usable_amount": 2}
    assert r["counts"]["duplicates_removed"] == 3
    assert r["counts"]["stored_rows"] == len(df) == 50
    assert [s["name"] for s in r["steps"]] == [
        "read_file",
        "map_columns",
        "clean_text",
        "build_record_ids",
        "parse_dates",
        "check_required_fields",
        "parse_amounts",
        "standardise_sizes",
        "normalise_categories",
        "deduplicate",
        "value_per_sqft",
        "flag_outliers",
    ]
    steps = {s["name"]: s for s in r["steps"]}
    assert steps["parse_dates"]["params"]["format"] == "%d-%m-%Y"
    assert "actual_worth_aed / procedure_area_sqft" in steps["value_per_sqft"]["params"]["formula"]
    bounds = {"value_per_sqft": [50, 30_000]}  # AED per sq ft, as recorded in the manifest
    assert steps["flag_outliers"]["params"]["bounds"] == {"Unit": bounds, "Villa": bounds}
    assert steps["flag_outliers"]["params"]["robust_threshold"] == 4.0
    issues = {(i["code"], i["field"]): i for i in r["issues"]}
    assert "%d-%m-%Y" in issues[("bad_date", "valuation_date")]["message"]  # says which format the file uses
    assert issues[("unrecognised_columns", None)]["count"] == 1
    assert ("possibly_not_valuations_export", None) not in issues
    assert issues[("id_from_row_hash", "source_record_id")]["count"] == 3  # counted before duplicates are removed
    unreadable = issues[("unparseable_amount", "actual_worth_aed")]
    assert unreadable["count"] == 1 and unreadable["sample_rows"][0]["actual_worth_aed"] == "about 2m"
    assert issues[("non_positive_amount", "actual_worth_aed")]["count"] == 1  # rejected rows are not counted again
    assert issues[("exact_duplicate", None)]["count"] == 2
    conflict = issues[("conflicting_duplicate", "source_record_id")]
    assert conflict["count"] == 1 and conflict["sample_rows"][0]["source_record_id"] == "2026-SYN-0001"
    assert issues[("no_value_per_sqft", "value_per_sqft")]["count"] == 1
    assert issues[("implausible_value_per_sqft", "value_per_sqft")]["count"] == 2
    assert issues[("value_per_sqft_far_from_segment", "value_per_sqft")]["count"] == 2
    assert issues[("value_per_sqft_not_compared", "value_per_sqft")]["count"] == 2  # one Villa, one Land row

    by_id = df.set_index("source_record_id")
    assert by_id.index.is_unique
    base = by_id.loc["2026-SYN-0000"]
    assert base["valuation_date"] == pd.Timestamp("2026-03-01")
    assert base["procedure_year"] == 2026 and base["procedure_number"] == "SYN-0000"
    assert base["procedure_area_sqft"] == pytest.approx(80.0 * SQFT, abs=0.01)
    assert base["property_size_sqft"] == pytest.approx(90.0 * SQFT, abs=0.01)
    assert base["value_basis"] == "transaction_area"
    assert base["value_per_sqft"] == pytest.approx(base["actual_worth_aed"] / base["procedure_area_sqft"], abs=0.01)
    assert base["value_per_sqft"] == pytest.approx(1500, abs=1)
    assert by_id.loc["2026-SYN-0001", "actual_worth_aed"] != 999_999  # the first row of a repeated procedure is kept

    for rid in ("2026-SYN-0110", "2026-SYN-0111", "2026-SYN-0113"):
        row = by_id.loc[rid]
        assert row["value_basis"] == "property_area"
        assert row["value_per_sqft"] == pytest.approx(
            row["property_total_value_aed"] / row["property_size_sqft"], abs=0.01
        )
    assert pd.isna(by_id.loc["2026-SYN-0110", "procedure_area_sqft"])
    assert pd.isna(by_id.loc["2026-SYN-0111", "actual_worth_aed"])  # "about 2m" is never guessed
    assert pd.isna(by_id.loc["2026-SYN-0113", "actual_worth_aed"])  # zero is treated as missing
    assert pd.isna(by_id.loc["2026-SYN-0112", "value_per_sqft"]) and pd.isna(by_id.loc["2026-SYN-0112", "value_basis"])

    assert "implausible_value_per_sqft" in _reasons(by_id.loc["2026-SYN-0120", "outlier_reasons"])
    assert _reasons(by_id.loc["2026-SYN-0121", "outlier_reasons"]) == ["implausible_value_per_sqft"]
    assert not by_id.loc["2026-SYN-0122", "is_outlier"]  # land has no bounds and too few rows to compare
    assert _reasons(by_id.loc["2026-SYN-0123", "outlier_reasons"]) == ["value_per_sqft_far_from_segment"]
    assert by_id.loc["2026-SYN-0123", "is_outlier"]
    assert not df.loc[df["source_record_id"].str.fullmatch(r"2026-SYN-00\d\d"), "is_outlier"].any()

    hashed = df.loc[df["source_record_id"].str.startswith("sha1-"), "source_record_id"]
    assert len(hashed) == 2 and hashed.str.fullmatch(HASHED_ID).all() and hashed.str.endswith("-0").all()
    removed = [s for s in issues[("exact_duplicate", None)]["sample_rows"] if s["source_record_id"].startswith("sha1-")]
    assert len(removed) == 1 and removed[0]["source_record_id"].endswith("-1")  # second occurrence of the same row
    assert removed[0]["source_record_id"].rsplit("-", 1)[0] + "-0" in set(hashed)

    assert not [c for c in df.columns if "price" in c]  # valuations are never labelled as sale prices
    assert r["profile"]["dates"]["valuation_date"] == {"earliest": "2026-03-01", "latest": "2026-03-27"}
    assert m["reporting_period_start"] == "2026-03-01" and m["reporting_period_end"] == "2026-03-27"
    assert "Row accounting" in Path(m["outputs"]["report"]).read_text(encoding="utf-8")


def test_display_label_headers_give_the_same_records(rows: list[dict], tmp_path: Path) -> None:
    m1, r1, keys = _ingest(tmp_path, rows, "field_keys.csv")
    m2, r2, labels = _ingest(tmp_path, _labelled(rows), "display_labels.csv")
    assert m1["status"] == m2["status"] == "succeeded"
    assert r1["steps"][1]["params"]["variant"] == "dld_portal_field_keys"
    assert r2["steps"][1]["params"]["variant"] == "dld_portal_display_labels"
    mapping = r2["steps"][1]["params"]["mapping"]
    assert mapping["Amount"] == "actual_worth_aed" and mapping["Transaction Date"] == "valuation_date"
    assert r1["rejected"] == r2["rejected"]
    cols = [c for c in keys.columns if c != "outlier_reasons"]
    pd.testing.assert_frame_equal(keys[cols], labels[cols])  # row-hash ids do not depend on the header style
    assert keys["outlier_reasons"].map(_reasons).tolist() == labels["outlier_reasons"].map(_reasons).tolist()


def test_record_ids_without_procedure_columns_are_stable_row_hashes(tmp_path: Path) -> None:
    rows = _without([_row(i) for i in range(25)], "PROCEDURE_YEAR", "PROCEDURE_NUMBER")
    rows.append(dict(rows[3]))  # identical copy -> exact duplicate
    m1, r1, forward = _ingest(tmp_path, rows, "no_procedure.csv")
    m2, _, backward = _ingest(tmp_path, list(reversed(rows)), "no_procedure_reversed.csv")
    assert m1["status"] == m2["status"] == "succeeded"
    assert r1["steps"][1]["params"]["missing_optional"] == ["procedure_year", "procedure_number"]
    assert next(i for i in r1["issues"] if i["code"] == "id_from_row_hash")["count"] == 26
    assert r1["counts"]["duplicates_removed"] == 1
    assert len(forward) == len(backward) == 25
    assert forward["source_record_id"].str.fullmatch(HASHED_ID).all() and forward["source_record_id"].is_unique
    a = forward.set_index("source_record_id")["value_per_sqft"].sort_index()
    b = backward.set_index("source_record_id")["value_per_sqft"].sort_index()
    pd.testing.assert_series_equal(a, b)  # same ids and values whatever the row order
    assert r1["steps"][3]["params"]["hash"] == "sha1"
    assert f"sha1-{_documented_row_hash(rows[0])}-0" == forward["source_record_id"].iloc[0]  # recipe as documented


def test_property_total_value_alone_is_enough(tmp_path: Path) -> None:
    rows = _without([_row(i) for i in range(25)], "ACTUAL_WORTH", "PROCEDURE_AREA")
    m, r, df = _ingest(tmp_path, rows, "total_value_only.csv")
    assert m["status"] == "succeeded"
    assert r["steps"][1]["params"]["missing_optional"] == ["actual_worth_aed", "procedure_area_sqm"]
    assert len(df) == 25 and df["actual_worth_aed"].isna().all()
    assert (df["value_basis"] == "property_area").all()
    assert df["value_per_sqft"].between(1450, 1700).all()


def test_amount_alone_is_enough_but_a_file_without_valuation_only_columns_is_flagged(tmp_path: Path) -> None:
    rows = _without([_row(i) for i in range(25)], "PROCEDURE_YEAR", "PROCEDURE_NUMBER", "PROPERTY_TOTAL_VALUE")
    m, r, df = _ingest(tmp_path, _labelled(rows), "amount_only_labels.csv")
    assert m["status"] == "succeeded"
    assert len(df) == 25 and (df["value_basis"] == "transaction_area").all()
    assert df["property_total_value_aed"].isna().all()
    warning = next(i for i in r["issues"] if i["code"] == "possibly_not_valuations_export")
    assert warning["severity"] == "warning" and warning["count"] == 25 and "sales" in warning["message"]


def test_a_file_where_every_row_is_rejected_still_reports(tmp_path: Path) -> None:
    rows = [_row(i, ACTUAL_WORTH="0", PROPERTY_TOTAL_VALUE="") for i in range(5)]
    m, r, df = _ingest(tmp_path, rows, "all_rejected.csv")
    # Nothing survived validation, so the run is a failure (nothing can be loaded), with the reasons kept.
    assert m["status"] == "failed"
    assert any(i["code"] == "no_rows_stored" for i in r["issues"])
    assert r["rejected"] == {"no_usable_amount": 5}
    assert r["counts"]["stored_rows"] == len(df) == 0
    assert m["reporting_period_start"] is None


def test_infinite_numbers_are_unreadable_and_become_missing(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)]
    rows += [
        _row(200, ACTUAL_WORTH="inf"),  # not a real amount -> missing -> property basis
        _row(201, ACTUAL_WORTH="", PROPERTY_TOTAL_VALUE="1e400"),  # too large for a number -> no amount -> rejected
        _row(202, PROCEDURE_AREA="Infinity"),  # not a real size -> missing -> property basis
    ]
    m, r, df = _ingest(tmp_path, rows, "infinite.csv")
    assert m["status"] == "succeeded"
    assert r["rejected"] == {"no_usable_amount": 1}
    issues = {(i["code"], i["field"]): i for i in r["issues"]}
    amount = issues[("unparseable_amount", "actual_worth_aed")]
    assert amount["count"] == 1 and amount["sample_rows"][0]["actual_worth_aed"] == "inf"
    size = issues[("unparseable_size", "procedure_area_sqm")]
    assert size["count"] == 1 and size["sample_rows"][0]["procedure_area_sqm"] == "Infinity"
    by_id = df.set_index("source_record_id")
    assert pd.isna(by_id.loc["2026-SYN-0200", "actual_worth_aed"])
    assert pd.isna(by_id.loc["2026-SYN-0202", "procedure_area_sqft"])
    assert (by_id.loc[["2026-SYN-0200", "2026-SYN-0202"], "value_basis"] == "property_area").all()
    numbers = df[["actual_worth_aed", "property_total_value_aed", "procedure_area_sqft", "value_per_sqft"]]
    assert not numbers.isin([float("inf"), float("-inf")]).any().any()
    assert not df["is_outlier"].any()


def test_small_segments_and_values_that_round_to_zero_are_still_compared(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)]
    rows += [
        _row(300, vpsf=9_000, AREA_EN="Synthetic Area Two"),  # alone in its segment -> compared with every Unit
        _row(301, AREA_EN="Synthetic Area Three"),  # alone in its segment, ordinary value -> not flagged
    ]
    land = {"PROPERTY_TYPE_EN": "Land", "PROP_SUB_TYPE_EN": "Residential"}
    rows += [_row(400 + i, vpsf=200, **land) for i in range(25)]
    rows.append(_row(500, ACTUAL_WORTH="1", PROCEDURE_AREA="10000", **land))  # AED 0.00001 per sq ft
    m, r, df = _ingest(tmp_path, rows, "segments.csv")
    assert m["status"] == "succeeded"
    by_id = df.set_index("source_record_id")
    assert _reasons(by_id.loc["2026-SYN-0300", "outlier_reasons"]) == ["value_per_sqft_far_from_segment"]
    assert not by_id.loc["2026-SYN-0301", "is_outlier"]
    tiny = by_id.loc["2026-SYN-0500"]
    assert tiny["value_per_sqft"] == 0.0 and tiny["value_basis"] == "transaction_area"  # stored rounded, not dropped
    assert _reasons(tiny["outlier_reasons"]) == ["value_per_sqft_far_from_segment"]  # Land has no fixed bounds
    assert by_id["is_outlier"].sum() == 2
    assert "value_per_sqft_not_compared" not in {i["code"] for i in r["issues"]}


def test_ambiguous_dates_fail_and_name_the_column(tmp_path: Path) -> None:
    rows = [_row(i, INSTANCE_DATE=f"{(i % 12) + 1:02d}/03/2026") for i in range(25)]  # day or month first?
    m, r, _ = _ingest(tmp_path, rows, "ambiguous_dates.csv")
    assert m["status"] == "failed"
    message = next(i for i in r["issues"] if i["code"] == "unreadable_values")["message"]
    assert "Transaction Date" in message and "Ambiguous date format" in message


def test_a_spreadsheet_with_a_numeric_header_is_ingested(tmp_path: Path) -> None:
    rows = [{**_row(i), 2026: "x"} for i in range(25)]  # Excel gives a numeric header cell back as a number
    m, r, df = _ingest(tmp_path, rows, "numeric_header.xlsx")
    assert m["status"] == "succeeded"
    assert r["steps"][0]["params"]["encoding"] == "excel"
    unrecognised = next(i for i in r["issues"] if i["code"] == "unrecognised_columns")
    assert "2026" in unrecognised["message"] and "SOMETHING_ELSE" in unrecognised["message"]
    assert len(df) == 25 and (df["value_basis"] == "transaction_area").all()


def test_an_empty_or_undated_file_fails_with_a_clear_message(tmp_path: Path) -> None:
    m, r, _ = _ingest(tmp_path, [], "header_only.csv", columns=list(_row(0)))
    assert m["status"] == "failed"
    issue = next(i for i in r["issues"] if i["code"] == "unreadable_values")
    assert "no data rows" in issue["message"]

    m, r, _ = _ingest(tmp_path, [_row(i, INSTANCE_DATE="") for i in range(5)], "undated.csv")
    assert m["status"] == "failed"
    issue = next(i for i in r["issues"] if i["code"] == "unreadable_values")
    assert "valuation date" in issue["message"] and "INSTANCE_DATE" in issue["message"]


def test_missing_both_amount_columns_fails_with_a_clear_message(tmp_path: Path) -> None:
    rows = _without([_row(i) for i in range(5)], "ACTUAL_WORTH", "PROPERTY_TOTAL_VALUE")
    m, r, _ = _ingest(tmp_path, rows, "no_amounts.csv")
    assert m["status"] == "failed"
    issue = next(i for i in r["issues"] if i["code"] == "schema_mismatch")
    assert "actual_worth_aed" in issue["message"] and "property_total_value_aed" in issue["message"]
    assert "ACTUAL_WORTH or Amount" in issue["message"] and "at least one of the two" in issue["message"]


def test_missing_required_column_fails_with_a_clear_message(tmp_path: Path) -> None:
    m, r, _ = _ingest(tmp_path, _without([_row(i) for i in range(5)], "PROPERTY_TYPE_EN"), "no_type.csv")
    assert m["status"] == "failed"
    issue = next(i for i in r["issues"] if i["code"] == "schema_mismatch")
    assert "property_type (PROPERTY_TYPE_EN or Property Type)" in issue["message"]


def test_every_missing_requirement_is_listed_in_one_message(tmp_path: Path) -> None:
    rows = _without([_row(i) for i in range(5)], "AREA_EN", "ACTUAL_WORTH", "PROPERTY_TOTAL_VALUE")
    m, r, _ = _ingest(tmp_path, rows, "several_missing.csv")
    assert m["status"] == "failed"
    message = next(i for i in r["issues"] if i["code"] == "schema_mismatch")["message"]
    assert "area_name (AREA_EN or Area or area_name_en)" in message  # every accepted header name is listed
    assert "actual_worth_aed" in message and "property_total_value_aed" in message
    assert "valuation_date" not in message and "property_type" not in message  # present columns are not listed
