"""Dubai Data file layouts, gzip parts, and chunked cleaning, on SYNTHETIC rows.

Column names follow the public data previews on data.dubai (checked 2026-12-02); every
value here is made up ("Synthetic Area One", ids starting SYN) and never shown in the app.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from app.pipelines.inbox import group_parts, ingest_inbox, is_table_file
from app.pipelines.run import ingest_file, ingest_files
from tests.unit.test_pipeline_rents import _row as _portal_rent
from tests.unit.test_pipeline_sales import _row as _portal_sale

SQFT = 10.763910416709722
_BLANK_AR = {"nearest_landmark_ar": "", "nearest_metro_ar": "", "nearest_mall_ar": "", "master_project_ar": ""}


def _report(manifest_or_report_path: dict | str) -> dict:
    if isinstance(manifest_or_report_path, dict):
        path = Path(manifest_or_report_path["outputs"]["manifest"])
    else:
        path = Path(manifest_or_report_path).with_name("manifest.json")
    return json.loads(path.read_text(encoding="utf-8"))


def _issues(report: dict) -> dict[str, dict]:
    return {i["code"]: i for i in report["issues"]}


def _dd_sale(i: int, **over: object) -> dict[str, object]:
    size = 70.0 + (i % 5)
    worth = round((1600 + (i % 7) * 20) * size * SQFT)
    row = {
        "transaction_id": f"1-11-2026-SYN{i:05d}",
        "procedure_id": "11",
        "trans_group_id": "1",
        "trans_group_ar": "مبايعات",
        "trans_group_en": "Sales",
        "procedure_name_ar": "بيع",
        "procedure_name_en": "Sell",
        "instance_date": f"2026-03-{(i % 27) + 1:02d}",
        "property_type_id": "3",
        "property_type_ar": "وحدة",
        "property_type_en": "Unit",
        "property_sub_type_id": "60",
        "property_sub_type_ar": "شقه سكنيه",
        "property_sub_type_en": "Flat",
        "property_usage_ar": "سكني",
        "property_usage_en": "Residential",
        "reg_type_id": "0" if i % 2 else "1",
        "reg_type_ar": "",
        "reg_type_en": "Off-Plan Properties" if i % 2 else "Existing Properties",
        "area_id": "900",
        "area_name_ar": "",
        "area_name_en": "Synthetic Area One",
        "building_name_ar": "",
        "building_name_en": "Synthetic Tower A",
        "project_number": "9001",
        "project_name_ar": "",
        "project_name_en": "Synthetic Project",
        "master_project_en": "Synthetic Master",
        "nearest_landmark_en": "",
        "nearest_metro_en": "",
        "nearest_mall_en": "",
        "rooms_ar": "",
        "rooms_en": "1 B/R",
        "has_parking": "1" if i % 3 else "0",
        "procedure_area": str(size),
        "actual_worth": str(worth),
        "meter_sale_price": str(round(worth / size, 2)),
        "rent_value": "",
        "meter_rent_price": "",
        "no_of_parties_role_1": "1",
        "no_of_parties_role_2": "1",
        "no_of_parties_role_3": "0",
        "load_timestamp": "2026-12-01 15:57:31",
        **_BLANK_AR,
    }
    row.update(over)
    return row


def _dd_rent(i: int, **over: object) -> dict[str, object]:
    day = (i % 27) + 1
    row = {
        "contract_id": f"CNTSYN{i:06d}",
        "line_number": "1",
        "contract_reg_type_id": "1",
        "contract_reg_type_ar": "",
        "contract_reg_type_en": "New",
        "contract_start_date": f"2026-02-{day:02d}",
        "contract_end_date": f"2027-02-{day:02d}",
        "contract_amount": "85000",
        "annual_amount": "85000",
        "no_of_prop": "1",
        "actual_area": str(100 + i % 5),
        "ejari_bus_property_type_id": "2",
        "ejari_bus_property_type_ar": "",
        "ejari_bus_property_type_en": "Unit",
        "ejari_property_type_id": "842",
        "ejari_property_type_ar": "",
        "ejari_property_type_en": "Flat",
        "ejari_property_sub_type_id": "2",
        "ejari_property_sub_type_ar": "",
        "ejari_property_sub_type_en": "2 bed rooms+hall",
        "property_usage_ar": "",
        "property_usage_en": "Residential",
        "is_free_hold": "1",
        "tenant_type_id": "0",
        "tenant_type_ar": "",
        "tenant_type_en": "Person",
        "area_id": "900",
        "area_name_ar": "",
        "area_name_en": "Synthetic Area One",
        "project_number": "9001",
        "project_name_ar": "",
        "project_name_en": "Synthetic Project",
        "master_project_en": "Synthetic Master",
        "nearest_landmark_en": "",
        "nearest_metro_en": "",
        "nearest_mall_en": "",
        "load_timestamp": "2026-12-01 12:18:29",
        **_BLANK_AR,
    }
    row.update(over)
    return row


def _csv(path: Path, rows: list[dict], gzip: bool = False) -> Path:
    pd.DataFrame(rows).to_csv(path, index=False, compression="gzip" if gzip else None)
    return path


def test_dubai_data_transactions_in_two_gzip_parts_are_one_dataset_version(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    part1 = [_dd_sale(i) for i in range(30)]
    part1[10] = _dd_sale(10, meter_sale_price="1")  # the register's own price disagrees: reported, kept
    part2 = [_dd_sale(i) for i in range(30, 50)]
    # an exact repeat and a conflicting repeat (same id, other amount) of part 1 rows
    part2 += [_dd_sale(3), _dd_sale(4, actual_worth="999999", meter_sale_price=str(round(999999 / 74, 2)))]
    _csv(inbox / "transactions_2026-12-01_SYN_0001.csv.gz", part1, gzip=True)
    _csv(inbox / "transactions_2026-12-01_SYN_0002.csv", part2, gzip=True)  # gzip saved without .gz

    (result,) = ingest_inbox(tmp_path)
    assert result.dataset == "sales" and result.status == "succeeded", result
    assert "dubai_data" in result.message
    m = _report(result.report)
    r = m["report"]
    assert m["source_key"] == "dubai_data_dld" and len(m["raw_files"]) == 2
    assert r["counts"]["raw_rows"] == 52 and r["counts"]["stored_rows"] == 51
    assert r["counts"]["duplicates_removed"] == 1 and r["counts"]["conflicting_duplicates_flagged"] == 1
    issues = _issues(r)
    assert issues["exact_duplicate"]["count"] == 1 and issues["conflicting_duplicate"]["count"] == 1
    assert issues["conflicting_duplicate"]["sample_rows"][0]["file"] == "transactions_2026-12-01_SYN_0002.csv"
    assert issues["dld_price_per_sqm_differs"]["count"] == 1
    assert "source_does_not_match_layout" not in issues
    read = r["steps"][0]
    assert read["name"] == "read_file" and len(read["params"]["files"]) == 2 and read["params"]["compression"] == "gzip"
    assert r["steps"][1]["params"]["variant"] == "dubai_data"
    assert r["steps"][1]["params"]["missing_optional"] == []  # portal-only columns are not "missing" here

    df = pd.read_parquet(Path(result.report).with_name("cleaned.parquet")).set_index("source_record_id")
    assert df.loc["1-11-2026-SYN00004", "amount_aed"] != 999999  # first copy keeps the plain id
    conflict = df.loc["1-11-2026-SYN00004#2"]  # the later, different copy is kept, numbered and flagged
    assert conflict["amount_aed"] == 999999 and list(conflict["outlier_reasons"]) == ["conflicting_duplicate"]
    row = df.loc["1-11-2026-SYN00000"]
    assert row["area_id"] == 900 and row["project_number"] == 9001 and row["building_name"] == "Synthetic Tower A"
    assert row["registration_type"] == "ready" and df.loc["1-11-2026-SYN00001", "registration_type"] == "off_plan"
    assert not row["has_parking"] and df.loc["1-11-2026-SYN00001", "has_parking"]
    assert pd.isna(row["is_freehold"]) and row["bedrooms"] == 1 and row["is_market_sale"]
    assert row["size_sqft"] == pytest.approx(70 * SQFT, abs=0.01)
    assert df["is_outlier"].sum() == 1
    assert sorted((tmp_path / "inbox" / "done").iterdir())  # both parts moved once imported


def test_chunked_cleaning_gives_the_same_result_as_one_pass(tmp_path: Path) -> None:
    rows = [_portal_sale(i) for i in range(60)]
    rows += [_portal_sale(0), _portal_sale(1, TRANS_VALUE="999"), _portal_sale(102, INSTANCE_DATE="31-02-2026")]
    rows += [_portal_sale(104, TRANS_VALUE=str(round(90_000 * 70 * SQFT)))]
    path = _csv(tmp_path / "sales.csv", rows)
    whole = ingest_file("sales", path, source_key="dld_sales", data_dir=tmp_path / "a")
    chunked = ingest_file("sales", path, source_key="dld_sales", data_dir=tmp_path / "b", chunk_rows=7)
    a, b = _report(whole)["report"], _report(chunked)["report"]
    assert a["counts"] == b["counts"] and a["rejected"] == b["rejected"]
    assert {(i["code"], i["field"]): i["count"] for i in a["issues"]} == {
        (i["code"], i["field"]): i["count"] for i in b["issues"]
    }
    assert [(s["name"], s["rows_in"], s["rows_out"]) for s in a["steps"][1:]] == [
        (s["name"], s["rows_in"], s["rows_out"]) for s in b["steps"][1:]
    ]
    left = pd.read_parquet(whole["outputs"]["parquet"]).sort_values("source_record_id").reset_index(drop=True)
    right = pd.read_parquet(chunked["outputs"]["parquet"]).sort_values("source_record_id").reset_index(drop=True)
    pd.testing.assert_frame_equal(left, right)


def test_portal_rent_ids_are_numbered_in_file_order_across_chunks(tmp_path: Path) -> None:
    rows = [_portal_rent(i) for i in range(30)]
    rows.insert(10, _portal_rent(0))
    rows.append(_portal_rent(0))  # three identical rows, in three different chunks below
    path = _csv(tmp_path / "rents.csv", rows)
    whole = ingest_file("rents", path, source_key="dld_rents", data_dir=tmp_path / "a")
    chunked = ingest_file("rents", path, source_key="dld_rents", data_dir=tmp_path / "b", chunk_rows=4)
    ids_a = pd.read_parquet(whole["outputs"]["parquet"])["source_record_id"].tolist()
    ids_b = pd.read_parquet(chunked["outputs"]["parquet"])["source_record_id"].tolist()
    assert ids_a == ids_b
    copies = [i for i in ids_b if i.split("#")[0] == ids_b[0].split("#")[0]]
    assert [c.split("#")[1] for c in copies] == ["1", "2", "3"]
    assert _report(chunked)["report"]["counts"]["identical_rows"] == 2


def test_dubai_data_rent_contracts_use_the_contract_number(tmp_path: Path) -> None:
    rows = [_dd_rent(i) for i in range(30)]
    rows += [_dd_rent(3), _dd_rent(4, annual_amount="90000", contract_amount="90000")]  # exact and conflicting
    rows += [_dd_rent(40, contract_id="")]  # no contract number: rejected
    rows += [_dd_rent(5, line_number="2", actual_area="300")]  # second line of contract 5: its own record
    m = ingest_file(
        "rents",
        _csv(tmp_path / "rent_contracts.csv", rows),
        source_key="dubai_data_dld",
        data_dir=tmp_path / "d",
        chunk_rows=8,
    )
    assert m["status"] == "succeeded"
    r = _report(m)["report"]
    assert r["rejected"] == {"missing_record_id": 1}
    assert r["counts"]["duplicates_removed"] == 1 and r["counts"]["stored_rows"] == 32
    assert r["steps"][1]["params"]["variant"] == "dubai_data"
    assert _issues(r)["empty_date_column"]["message"] == "The file has no Registration Date column."
    df = pd.read_parquet(m["outputs"]["parquet"]).set_index("source_record_id")
    assert df.index.str.fullmatch(r"CNTSYN\d{6}/\d(#\d)?").all()
    assert df.loc["CNTSYN000004/1", "annual_amount_aed"] == 85000  # first copy keeps the plain id
    assert df.loc["CNTSYN000004/1#2", "annual_amount_aed"] == 90000  # the conflicting copy is kept and flagged
    assert df.loc["CNTSYN000004/1#2", "is_outlier"]
    assert df.loc["CNTSYN000005/2", "size_sqm"] == 300
    row = df.loc["CNTSYN000000/1"]
    assert row["bedrooms"] == 2 and row["is_freehold"] and row["tenant_type"] == "Person"
    assert row["area_id"] == 900 and row["contract_id"] == "CNTSYN000000" and row["line_number"] == 1
    assert row["property_type"] == "Unit" and row["property_sub_type"] == "Flat" and row["contract_days"] == 366


def test_a_layout_from_another_source_is_refused_before_anything_is_recorded(tmp_path: Path) -> None:
    rows = [_dd_sale(i) for i in range(25)]
    with pytest.raises(ValueError, match="Import the file with the source dubai_data_dld"):
        ingest_file("sales", _csv(tmp_path / "t.csv", rows), source_key="dld_sales", data_dir=tmp_path / "d")
    assert not (tmp_path / "d" / "raw").exists()  # no provenance with the wrong licence was written


def test_the_same_file_twice_is_refused(tmp_path: Path) -> None:
    a = _csv(tmp_path / "x_0001.csv", [_dd_sale(i) for i in range(5)])
    b = tmp_path / "x_0002.csv"
    b.write_bytes(a.read_bytes())
    with pytest.raises(ValueError, match="more than once"):
        ingest_files("sales", [a, b], source_key="dubai_data_dld", data_dir=tmp_path / "d")


def test_a_truncated_gzip_part_fails_with_a_report_instead_of_crashing(tmp_path: Path) -> None:
    full = _csv(tmp_path / "full.csv.gz", [_dd_sale(i) for i in range(3000)], gzip=True)
    cut = tmp_path / "cut.csv.gz"
    cut.write_bytes(full.read_bytes()[: full.stat().st_size // 2])
    m = ingest_file("sales", cut, source_key="dubai_data_dld", data_dir=tmp_path / "d", chunk_rows=500)
    assert m["status"] == "failed"
    assert "incomplete or damaged" in _issues(_report(m)["report"])["unreadable_file"]["message"]
    assert not Path(m["outputs"]["parquet"]).with_name("cleaned.parquet.partial").exists()


def test_dubai_data_valuations(tmp_path: Path) -> None:
    def row(i: int) -> dict[str, object]:
        size = 900 + i
        return {
            "procedure_name_en": "Property Evaluation",
            "procedure_name_ar": "",
            "actual_worth": str(size * 1500),
            "procedure_year": "2025",
            "property_type_en": "Land",
            "property_type_ar": "",
            "procedure_id": "24",
            "procedure_area": str(size),
            "property_sub_type_id": "62",
            "procedure_number": str(1000 + i),
            "instance_date": f"2025-01-{(i % 27) + 1:02d} 00:00:00",
            "area_name_en": "Synthetic Area One",
            "area_name_ar": "",
            "area_id": "900",
            "load_timestamp": "2026-12-01 15:57:08",
            "property_type_id": "1",
            "property_sub_type_en": "Commercial",
            "property_sub_type_ar": "",
            "actual_area": str(size),
            "row_status_code": "COMPLETED",
            "property_total_value": str(size * 1500),
        }

    path = _csv(tmp_path / "valuations.csv", [row(i) for i in range(25)])
    m = ingest_file("valuations", path, source_key="dubai_data_dld", data_dir=tmp_path / "d")
    assert m["status"] == "succeeded"
    r = _report(m)["report"]
    assert r["steps"][1]["params"]["variant"] == "dubai_data"
    df = pd.read_parquet(m["outputs"]["parquet"]).set_index("source_record_id")
    assert df.loc["2025-1000", "area_id"] == 900 and df.loc["2025-1000", "row_status"] == "COMPLETED"
    assert df.loc["2025-1000", "procedure_name"] == "Property Evaluation"


def test_dubai_data_projects_keep_arabic_names_and_known_statuses(tmp_path: Path) -> None:
    def row(i: int, status: str) -> dict[str, object]:
        return {
            "project_id": str(500 + i),
            "project_number": str(9000 + i),
            "project_name": f"مشروع تجريبي {i}",
            "developer_id": "1",
            "developer_number": "77",
            "developer_name": "مطور تجريبي",
            "master_developer_number": "77",
            "master_developer_name": "",
            "project_start_date": "2024-01-15",
            "project_end_date": "2027-06-30",
            "completion_date": "",
            "cancellation_date": "",
            "project_status": status,
            "project_status_ar": "",
            "percent_completed": "40",
            "no_of_lands": "1",
            "no_of_buildings": "1",
            "no_of_villas": "0",
            "no_of_units": "120",
            "area_id": "900",
            "area_name_en": "Synthetic Area One",
            "master_project_en": "Synthetic Master",
            "zoning_authority_en": "Synthetic Authority",
            "project_description_en": "Synthetic residential building",
            "load_timestamp": "2026-12-01 15:09:02",
        }

    rows = [row(i, "ACTIVE") for i in range(10)] + [row(20, "NOT_STARTED"), row(21, "FINISHED")]
    m = ingest_file("projects", _csv(tmp_path / "projects.csv", rows), source_key="dubai_data_dld", data_dir=tmp_path)
    assert m["status"] == "succeeded"
    issues = _issues(_report(m)["report"])
    assert issues["names_in_arabic"]["count"] == 12 and "unknown_status" not in issues
    df = pd.read_parquet(m["outputs"]["parquet"]).set_index("project_number")
    assert df.loc["9020", "status"] == "NOT_STARTED" and not df.loc["9020", "is_active"]
    assert df.loc["9000", "area_id"] == 900 and df.loc["9000", "units_count"] == 120


def test_area_lookup(tmp_path: Path) -> None:
    rows = [
        {"name_ar": "", "area_id": "900", "municipality_number": "311", "load_timestamp": "x", "name_en": "Synthetic"},
        {"name_ar": "", "area_id": "901", "municipality_number": "0", "load_timestamp": "x", "name_en": "Me’Aisem 1"},
        {"name_ar": "", "area_id": "901", "municipality_number": "0", "load_timestamp": "x", "name_en": "Me’Aisem 1"},
        {"name_ar": "", "area_id": "902", "municipality_number": "312", "load_timestamp": "x", "name_en": "Other"},
        {"name_ar": "", "area_id": "902", "municipality_number": "999", "load_timestamp": "x", "name_en": "Other"},
        {"name_ar": "", "area_id": "", "municipality_number": "1", "load_timestamp": "x", "name_en": "No id"},
    ]
    m = ingest_file("areas", _csv(tmp_path / "lkp_areas.csv", rows), source_key="dubai_data_dld", data_dir=tmp_path)
    assert m["status"] == "succeeded"
    r = _report(m)["report"]
    assert r["rejected"] == {"missing_record_id": 1} and r["counts"]["duplicates_removed"] == 2
    df = pd.read_parquet(m["outputs"]["parquet"]).set_index("area_id")
    assert df.loc[900, "community_number"] == "311" and df.loc[902, "community_number"] == "312"
    assert pd.isna(df.loc[901, "community_number"]) and df.loc[901, "municipality_number_raw"] == "0"
    assert df.loc[901, "name_key"] == "me aisem 1"
    assert m["reporting_period_start"] is None


def test_dld_sale_index_is_reshaped_and_gaps_are_reported(tmp_path: Path) -> None:
    months = [d for d in pd.date_range("2024-01-01", "2025-12-01", freq="MS") if d != pd.Timestamp("2025-06-01")]
    rows = []
    for k, d in enumerate(months):
        row = {"first_date_of_month": d.strftime("%Y-%m-%d"), "load_timestamp": "x"}
        for seg in ("all", "flat", "villa"):
            row[f"{seg}_monthly_index"] = str(1 + k / 100)
            row[f"{seg}_monthly_price_index"] = str(1_000_000 + k * 1000)
            for freq in ("quarterly", "yearly"):
                row[f"{seg}_{freq}_index"] = ""
                row[f"{seg}_{freq}_price_index"] = ""
        rows.append(row)
    m = ingest_file("sale_index", _csv(tmp_path / "idx.csv", rows), source_key="dubai_data_dld", data_dir=tmp_path)
    assert m["status"] == "succeeded"
    r = _report(m)["report"]
    assert r["counts"]["stored_rows"] == 23 * 3 and _issues(r)["missing_months"]["count"] == 3
    df = pd.read_parquet(m["outputs"]["parquet"])
    first = df[(df["segment"] == "flat") & (df["period_start"] == pd.Timestamp("2024-01-01"))].iloc[0]
    assert first["frequency"] == "monthly" and first["index_value"] == 1 and first["price_index_value"] == 1_000_000


def test_dubai_cpi_checks(tmp_path: Path) -> None:
    divisions = [f"Synthetic division {k}" for k in range(13)]
    rows = []
    for month in range(1, 13):
        for k, name in enumerate(["General Index", *divisions]):
            if name == "General Index" and month == 6:
                continue  # a month without the general index
            weight = "100" if k == 0 else ("10" if k == 1 else "7.5")
            rows.append(
                {
                    "Month": "x",
                    "Type": name,
                    "Year": "2023",
                    "Value": str(105 + month / 10),
                    "Month_Number": str(month),
                    "Weight": weight,
                    "sort_id": str(k),
                }
            )
    m = ingest_file("dubai_cpi", _csv(tmp_path / "cpi.csv", rows), source_key="ddse_cpi", data_dir=tmp_path)
    assert m["status"] == "succeeded"
    r = _report(m)["report"]
    issues = _issues(r)
    assert issues["general_index_missing"]["count"] == 1 and issues["missing_months"]["count"] == 1
    assert "weights_do_not_add_up" not in issues
    df = pd.read_parquet(m["outputs"]["parquet"])
    assert len(df) == 14 * 12 - 1 and (df["base"] == "2021=100").all()
    assert m["reporting_period_start"] == "2023-01-01" and m["reporting_period_end"] == "2023-12-01"


def test_inbox_groups_numbered_parts_and_ignores_json(tmp_path: Path) -> None:
    names = ["t_2026_0002.csv.gz", "t_2026_0001.csv.gz", "rents.csv", "t_2026_0001.json.gz", "note.txt"]
    for n in names:
        (tmp_path / n).write_bytes(b"a,b\n1,2\n")
    files = [p for p in tmp_path.iterdir() if is_table_file(p)]
    groups = [[p.name for p in g] for g in group_parts(files)]
    assert groups == [["rents.csv"], ["t_2026_0001.csv.gz", "t_2026_0002.csv.gz"]]


def test_parts_with_different_columns_are_refused(tmp_path: Path) -> None:
    a = _csv(tmp_path / "x_0001.csv", [_dd_sale(i) for i in range(5)])
    b = _csv(tmp_path / "x_0002.csv", [{k: v for k, v in _dd_sale(i).items() if k != "rooms_en"} for i in range(5)])
    with pytest.raises(ValueError, match="not parts of one dataset"):
        ingest_files("sales", [a, b], source_key="dubai_data_dld", data_dir=tmp_path / "d")
