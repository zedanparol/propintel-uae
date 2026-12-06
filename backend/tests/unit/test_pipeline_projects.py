"""Projects pipeline on SYNTHETIC test rows (generated here; never shown in the app)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from app.pipelines.datasets.projects import OUTPUT_COLUMNS
from app.pipelines.run import ingest_file

# The DLD portal's display label for each field key of the "projects" export.
LABELS = {
    "PROJECT_NUMBER": "Project Number",
    "PROJECT_EN": "Project Name",
    "DEVELOPER_NUMBER": "Developer Number",
    "DEVELOPER_EN": "Developer Name",
    "START_DATE": "Start Date",
    "END_DATE": "End Date",
    "ADOPTION_DATE": "Adoption Date",
    "PRJ_TYPE_EN": "Project Type",
    "PROJECT_VALUE": "Project Value",
    "ESCROW_ACCOUNT_NUMBER": "Escrow Account Number",
    "PROJECT_STATUS": "Project Status",
    "PERCENT_COMPLETED": "Completed (%)",
    "INSPECTION_DATE": "Inspection Date",
    "COMPLETION_DATE": "Completion Date",
    "DESCRIPTION_EN": "Description",
    "AREA_EN": "Area",
    "ZONE_EN": "Zone Authority",
    "CNT_LAND": "Total Lands",
    "CNT_BUILDING": "Total Buildings",
    "CNT_VILLA": "Total Villas",
    "CNT_UNIT": "Total Units",
    "MASTER_PROJECT_EN": "Master Project",
}


def _row(i: int, **over: object) -> dict[str, object]:
    base = {
        "PROJECT_NUMBER": f"SYN-{i:04d}",
        "PROJECT_EN": f"Synthetic Project {i:04d}",
        "DEVELOPER_NUMBER": f"SYN-DEV-{i % 3}",
        "DEVELOPER_EN": f"Synthetic Developer {i % 3}",
        "START_DATE": f"{(i % 27) + 1:02d}-01-2024",  # DD-MM-YYYY; days up to 27 make it unambiguous
        "END_DATE": f"{(i % 27) + 1:02d}-06-2027",
        "ADOPTION_DATE": "",  # empty in every row, which is allowed
        "PRJ_TYPE_EN": "Normal",
        "PROJECT_VALUE": str(50_000_000 + i * 1_000),
        "ESCROW_ACCOUNT_NUMBER": f"SYN-ESCROW-{i:04d}",
        "PROJECT_STATUS": "ACTIVE",
        "PERCENT_COMPLETED": str(10 + i % 80),
        "INSPECTION_DATE": f"2025-{(i % 12) + 1:02d}-15",  # YYYY-MM-DD: each column has its own format
        "COMPLETION_DATE": "",
        "DESCRIPTION_EN": "Synthetic description",
        "AREA_EN": "Synthetic Area One",
        "ZONE_EN": "Synthetic Zone Authority",
        "CNT_LAND": "1",
        "CNT_BUILDING": "2",
        "CNT_VILLA": "0",
        "CNT_UNIT": str(100 + i),
        "MASTER_PROJECT_EN": "Synthetic Master",
        "SOMETHING_ELSE": "x",
    }
    base.update(over)
    return base


def _write(tmp: Path, rows: list[dict], name: str = "synthetic_projects.csv") -> Path:
    p = tmp / name
    pd.DataFrame(rows).to_csv(p, index=False)
    return p


def _ingest(path: Path, data_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    m = ingest_file("projects", path, source_key="dld_projects", data_dir=data_dir)
    return m, json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    tmp = tmp_path_factory.mktemp("projects")
    rows = [_row(i) for i in range(30)]  # file lines 2-31
    rows += [  # _row(100 + k) is at file line 32 + k
        _row(100, PROJECT_STATUS="FINISHED", PERCENT_COMPLETED="100", COMPLETION_DATE="2026/03/01"),  # YYYY/MM/DD
        _row(101, PROJECT_STATUS="FINISHED", PERCENT_COMPLETED="100", COMPLETION_DATE="2023/12/31"),  # before start
        _row(102, PERCENT_COMPLETED="150"),  # above 100 -> empty + warning
        _row(103, PERCENT_COMPLETED="-5"),  # below 0 -> empty + warning
        _row(104, PERCENT_COMPLETED="0"),
        _row(105, PERCENT_COMPLETED="45.5%"),
        _row(106, PERCENT_COMPLETED="about half"),  # not a number -> empty + warning
        _row(107, START_DATE="31-02-2024"),  # impossible date -> empty + warning, project kept
        _row(108, PROJECT_VALUE="0"),  # non-positive -> empty + warning
        _row(109, PROJECT_VALUE="AED 1,250,000"),
        _row(110, CNT_UNIT="-3"),  # negative -> empty + warning
        _row(111, CNT_UNIT="2.5"),  # not whole -> empty + warning
        _row(112, CNT_UNIT="1,200", CNT_LAND="1e20"),  # absurd count -> empty + warning (must not crash)
        _row(113, PROJECT_STATUS="under  reviewing"),
        _row(114, PROJECT_STATUS=""),
        _row(115, PROJECT_STATUS="Paused"),  # not a known DLD status -> kept, info issue
        _row(116, PROJECT_NUMBER=""),  # rejected
        _row(117, PROJECT_EN=""),  # rejected
        _row(118, AREA_EN="N/A"),  # placeholder -> missing -> rejected
        _row(119, END_DATE="01-01-2023"),  # planned end before start -> flagged
        _row(0),  # exact duplicate of row 0 -> removed (file line 52)
        _row(1, PROJECT_VALUE="999"),  # same number as row 1, different content -> first kept (file line 53)
    ]
    m, report = _ingest(_write(tmp, rows), tmp / "data")
    df = pd.read_parquet(m["outputs"]["parquet"])
    return {
        "manifest": m,
        "report": report,
        "df": df,
        "by_id": df.set_index("source_record_id"),
        "issues": {(i["code"], i["field"]): i for i in report["issues"]},
    }


def test_row_accounting_and_step_order(run: dict[str, Any]) -> None:
    m, r = run["manifest"], run["report"]
    assert m["status"] == "succeeded"
    assert r["counts"]["raw_rows"] == 52
    assert r["rejected"] == {"missing_project_number": 1, "missing_project_name": 1, "missing_area_name": 1}
    assert r["counts"]["duplicates_removed"] == 2
    assert r["counts"]["stored_rows"] == len(run["df"]) == 47
    assert r["counts"]["active_projects"] == 42  # all but 2 FINISHED, UNDER_REVIEWING, PAUSED and one missing
    assert [s["name"] for s in r["steps"]] == [
        "read_file",
        "map_columns",
        "drop_unneeded_columns",
        "clean_text",
        "reject_incomplete_rows",
        "deduplicate",
        "parse_dates",
        "parse_project_value",
        "parse_percent_completed",
        "parse_counts",
        "normalise_status",
        "flag_date_order",
    ]
    assert r["steps"][1]["params"]["variant"] == "dld_portal_field_keys"
    assert r["steps"][1]["params"]["unrecognised"] == ["SOMETHING_ELSE"]
    assert list(run["df"].columns) == list(OUTPUT_COLUMNS)
    assert m["reporting_period_start"] == "2024-01-01" and m["reporting_period_end"] == "2024-01-27"
    assert "Row accounting" in Path(m["outputs"]["report"]).read_text(encoding="utf-8")


def test_rows_missing_required_values_are_rejected_with_reasons(run: dict[str, Any]) -> None:
    issues, by_id = run["issues"], run["by_id"]
    no_number = issues[("missing_project_number", "project_number")]
    assert no_number["severity"] == "error" and no_number["count"] == 1
    assert no_number["sample_rows"][0]["row"] == 48  # file line of the rejected row
    assert no_number["sample_rows"][0]["project_name"] == "Synthetic Project 0116"
    assert issues[("missing_project_name", "project_name")]["sample_rows"][0]["project_number"] == "SYN-0117"
    assert issues[("missing_area_name", "area_name")]["sample_rows"][0]["project_number"] == "SYN-0118"
    assert not {"SYN-0117", "SYN-0118"} & set(by_id.index)


def test_escrow_account_number_is_recognised_then_dropped(run: dict[str, Any]) -> None:
    m, r, df = run["manifest"], run["report"], run["df"]
    mapping = r["steps"][1]["params"]
    assert mapping["mapping"]["ESCROW_ACCOUNT_NUMBER"] == "escrow_account_number"
    assert "ESCROW_ACCOUNT_NUMBER" not in mapping["unrecognised"]
    drop = r["steps"][2]
    assert drop["name"] == "drop_unneeded_columns" and drop["params"]["dropped"] == ["escrow_account_number"]
    assert "does not need" in drop["description"]
    assert not any("escrow" in c for c in df.columns)
    for col in df.columns:
        assert not df[col].astype(str).str.contains("SYN-ESCROW", regex=False).any(), col
    for path in (m["outputs"]["manifest"], m["outputs"]["report"]):
        assert "SYN-ESCROW" not in Path(path).read_text(encoding="utf-8")


def test_dates_use_each_columns_own_format_and_order_is_flagged(run: dict[str, Any]) -> None:
    r, by_id, issues = run["report"], run["by_id"], run["issues"]
    step = next(s for s in r["steps"] if s["name"] == "parse_dates")
    assert step["params"]["formats"] == {
        "start_date": "%d-%m-%Y",
        "planned_end_date": "%d-%m-%Y",
        "adoption_date": None,  # empty in every row: nothing to detect, not an error
        "inspection_date": "%Y-%m-%d",
        "completion_date": "%Y/%m/%d",
        "cancellation_date": None,  # a Dubai Data column the portal export does not have
    }
    assert "Adoption Date" in step["description"]
    assert by_id.loc["SYN-0003", "start_date"] == pd.Timestamp("2024-01-04")
    assert by_id.loc["SYN-0003", "planned_end_date"] == pd.Timestamp("2027-06-04")
    assert by_id.loc["SYN-0003", "inspection_date"] == pd.Timestamp("2025-04-15")
    assert by_id.loc["SYN-0100", "completion_date"] == pd.Timestamp("2026-03-01")
    assert by_id["adoption_date"].isna().all()
    for col in ("start_date", "planned_end_date", "adoption_date", "inspection_date", "completion_date"):
        assert str(run["df"][col].dtype) == "datetime64[us]", col

    assert pd.isna(by_id.loc["SYN-0107", "start_date"])  # impossible date left empty; the project is kept
    bad = issues[("unreadable_date", "start_date")]
    assert bad["severity"] == "warning" and bad["count"] == 1
    assert bad["sample_rows"][0]["start_date"] == "31-02-2024" and bad["sample_rows"][0]["row"] == 39

    assert bool(by_id.loc["SYN-0101", "is_outlier"])  # completion before start: flagged, not removed
    assert list(by_id.loc["SYN-0101", "outlier_reasons"]) == ["completion_before_start"]
    early = issues[("completion_before_start", "completion_date")]
    assert early["severity"] == "warning" and early["count"] == 1
    assert early["sample_rows"][0]["start_date"] == "2024-01-21"
    assert early["sample_rows"][0]["completion_date"] == "2023-12-31"
    assert list(by_id.loc["SYN-0119", "outlier_reasons"]) == ["planned_end_before_start"]
    assert not bool(by_id.loc["SYN-0100", "is_outlier"])
    assert r["counts"]["outliers_flagged"] == 2


def test_percent_completed_outside_0_to_100_becomes_missing(run: dict[str, Any]) -> None:
    by_id, issues = run["by_id"], run["issues"]
    assert by_id.loc["SYN-0104", "percent_completed"] == 0
    assert by_id.loc["SYN-0100", "percent_completed"] == 100
    assert by_id.loc["SYN-0105", "percent_completed"] == 45.5  # a trailing % sign is accepted
    for pid in ("SYN-0102", "SYN-0103", "SYN-0106"):
        assert pd.isna(by_id.loc[pid, "percent_completed"]), pid
    outside = issues[("percent_out_of_range", "percent_completed")]
    assert outside["severity"] == "warning" and outside["count"] == 2
    assert {s["percent_completed"] for s in outside["sample_rows"]} == {"150", "-5"}
    unreadable = issues[("unreadable_number", "percent_completed")]
    assert unreadable["count"] == 1 and unreadable["sample_rows"][0]["percent_completed"] == "about half"


def test_project_value_and_counts(run: dict[str, Any]) -> None:
    df, by_id, issues = run["df"], run["by_id"], run["issues"]
    assert by_id.loc["SYN-0109", "project_value_aed"] == 1_250_000
    assert pd.isna(by_id.loc["SYN-0108", "project_value_aed"])
    assert issues[("non_positive_project_value", "project_value_aed")]["count"] == 1
    for col in ("lands_count", "buildings_count", "villas_count", "units_count"):
        assert str(df[col].dtype) == "Int64", col
    assert by_id.loc["SYN-0112", "units_count"] == 1200
    assert by_id.loc["SYN-0000", "villas_count"] == 0  # zero is a valid count
    assert pd.isna(by_id.loc["SYN-0110", "units_count"]) and pd.isna(by_id.loc["SYN-0111", "units_count"])
    assert issues[("negative_count", "units_count")]["count"] == 1
    assert issues[("fractional_count", "units_count")]["sample_rows"][0]["units_count"] == "2.5"
    assert pd.isna(by_id.loc["SYN-0112", "lands_count"])  # 1e20 cannot be a count; reported, not converted
    assert issues[("unreadable_number", "lands_count")]["sample_rows"][0]["lands_count"] == "1e20"


def test_status_is_upper_cased_and_is_active_derived(run: dict[str, Any]) -> None:
    by_id, issues = run["by_id"], run["issues"]
    assert by_id.loc["SYN-0000", "status"] == "ACTIVE" and bool(by_id.loc["SYN-0000", "is_active"])
    assert by_id.loc["SYN-0100", "status"] == "FINISHED" and not bool(by_id.loc["SYN-0100", "is_active"])
    assert by_id.loc["SYN-0113", "status"] == "UNDER_REVIEWING" and not bool(by_id.loc["SYN-0113", "is_active"])
    assert pd.isna(by_id.loc["SYN-0114", "status"]) and pd.isna(by_id.loc["SYN-0114", "is_active"])  # not guessed
    assert by_id.loc["SYN-0115", "status"] == "PAUSED"
    unknown = issues[("unknown_status", "status")]
    assert unknown["severity"] == "info" and unknown["count"] == 1


def test_exact_duplicates_removed_and_conflicting_repeats_keep_the_first(run: dict[str, Any]) -> None:
    by_id, issues = run["by_id"], run["issues"]
    assert by_id.index.is_unique
    assert issues[("exact_duplicate", None)]["count"] == 1
    conflict = issues[("conflicting_duplicate", "source_record_id")]
    assert conflict["count"] == 1
    assert {s["row"] for s in conflict["sample_rows"]} == {3, 53}  # both copies are shown for review
    assert by_id.loc["SYN-0001", "project_value_aed"] == 50_001_000  # the first copy is kept, not the 999


def test_display_label_headers_give_the_same_result(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)]
    labelled = [{LABELS.get(k, k): v for k, v in r.items()} for r in rows]
    m_keys, r_keys = _ingest(_write(tmp_path, rows, "keys.csv"), tmp_path / "a")
    m_labels, r_labels = _ingest(_write(tmp_path, labelled, "labels.csv"), tmp_path / "b")
    assert m_keys["status"] == m_labels["status"] == "succeeded"
    assert r_keys["steps"][1]["params"]["variant"] == "dld_portal_field_keys"
    assert r_labels["steps"][1]["params"]["variant"] == "dld_portal_display_labels"
    assert r_labels["steps"][1]["params"]["unrecognised"] == ["SOMETHING_ELSE"]
    assert r_labels["steps"][2]["params"]["dropped"] == ["escrow_account_number"]
    pd.testing.assert_frame_equal(
        pd.read_parquet(m_keys["outputs"]["parquet"]), pd.read_parquet(m_labels["outputs"]["parquet"])
    )


def test_file_with_only_the_required_columns(tmp_path: Path) -> None:
    keep = ("PROJECT_NUMBER", "PROJECT_EN", "AREA_EN")
    rows = [{k: v for k, v in _row(i).items() if k in keep} for i in range(3)]
    m, r = _ingest(_write(tmp_path, rows, "minimal.csv"), tmp_path / "d")
    assert m["status"] == "succeeded"
    df = pd.read_parquet(m["outputs"]["parquet"])
    assert list(df.columns) == list(OUTPUT_COLUMNS) and len(df) == 3  # absent columns are added empty
    assert df["start_date"].isna().all() and df["units_count"].isna().all() and df["is_active"].isna().all()
    assert r["steps"][2]["params"]["dropped"] == []
    assert m["reporting_period_start"] is None


def test_missing_required_column_fails_with_a_clear_message(tmp_path: Path) -> None:
    rows = [{k: v for k, v in _row(i).items() if k != "AREA_EN"} for i in range(5)]
    m, r = _ingest(_write(tmp_path, rows, "bad.csv"), tmp_path / "d")
    assert m["status"] == "failed"
    issue = r["issues"][0]
    assert issue["code"] == "schema_mismatch" and "area_name" in issue["message"]


def test_ambiguous_date_column_fails_and_names_the_column(tmp_path: Path) -> None:
    rows = [_row(i, INSPECTION_DATE=f"{(i % 12) + 1:02d}/03/2025") for i in range(25)]  # day or month first?
    m, r = _ingest(_write(tmp_path, rows, "ambiguous.csv"), tmp_path / "d")
    assert m["status"] == "failed"
    issue = next(i for i in r["issues"] if i["code"] == "unreadable_values")
    assert "Inspection Date" in issue["message"] and "Ambiguous" in issue["message"]
    assert "DD/MM/YYYY" in issue["message"] and "%" not in issue["message"]  # formats written for admins


def test_commas_that_are_not_thousands_separators_are_not_guessed(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)]
    rows += [
        _row(200, PROJECT_VALUE="1234,56"),  # a decimal comma: must not become 123,456
        _row(201, PROJECT_VALUE="AED 1,250,000.50"),  # proper thousands separators
        _row(202, CNT_UNIT="1,5"),  # must not become 15
        _row(203, CNT_UNIT="12,345"),
        _row(204, PROJECT_VALUE="12,3a"),  # not a number at all: reported as unreadable, not as a comma problem
    ]
    m, r = _ingest(_write(tmp_path, rows, "commas.csv"), tmp_path / "d")
    assert m["status"] == "succeeded"
    by_id = pd.read_parquet(m["outputs"]["parquet"]).set_index("source_record_id")
    assert pd.isna(by_id.loc["SYN-0200", "project_value_aed"])
    assert by_id.loc["SYN-0201", "project_value_aed"] == 1_250_000.5
    assert pd.isna(by_id.loc["SYN-0202", "units_count"])
    assert by_id.loc["SYN-0203", "units_count"] == 12_345
    assert pd.isna(by_id.loc["SYN-0204", "project_value_aed"])
    issues = {(i["code"], i["field"]): i for i in r["issues"]}
    value = issues[("ambiguous_comma", "project_value_aed")]
    assert value["severity"] == "warning" and value["count"] == 1
    assert value["sample_rows"][0]["project_value_aed"] == "1234,56"
    units = issues[("ambiguous_comma", "units_count")]
    assert units["count"] == 1 and units["sample_rows"][0]["units_count"] == "1,5"
    unreadable = issues[("unreadable_number", "project_value_aed")]
    assert unreadable["count"] == 1 and unreadable["sample_rows"][0]["project_value_aed"] == "12,3a"
    step = next(s for s in r["steps"] if s["name"] == "parse_project_value")
    assert step["params"]["comma_rule"] == "thousands separator in groups of three only"


def test_rows_differing_only_in_escrow_are_one_project_and_no_escrow_value_is_kept(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)]
    rows.append(_row(3, ESCROW_ACCOUNT_NUMBER="SYN-ESCROW-SECOND"))  # same project, second escrow account
    m, r = _ingest(_write(tmp_path, rows, "two_escrows.csv"), tmp_path / "d")
    assert m["status"] == "succeeded"
    df = pd.read_parquet(m["outputs"]["parquet"])
    assert len(df) == 25 and df["source_record_id"].is_unique
    issues = {(i["code"], i["field"]): i for i in r["issues"]}
    assert issues[("exact_duplicate", None)]["count"] == 1
    assert "escrow account number" in issues[("exact_duplicate", None)]["message"]
    assert ("conflicting_duplicate", "source_record_id") not in issues
    for path in (m["outputs"]["manifest"], m["outputs"]["report"]):
        assert "SYN-ESCROW" not in Path(path).read_text(encoding="utf-8")
