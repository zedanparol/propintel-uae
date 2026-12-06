"""Sales pipeline on SYNTHETIC test rows (generated here; never shown in the app)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from app.pipelines.files import register_raw_file, sha256_of
from app.pipelines.run import ingest_file

SQFT = 10.763910416709722


def _row(i: int, **over: object) -> dict[str, object]:
    size_sqm = 70.0 + (i % 5)
    ppsf = 1600 + (i % 7) * 20
    base = {
        "TRANSACTION_NUMBER": f"SYN-{i:04d}",
        "INSTANCE_DATE": f"{(i % 27) + 1:02d}-03-2026",  # day-first, days up to 27 make it unambiguous
        "GROUP_EN": "Sales",
        "PROCEDURE_EN": "Sell",
        "IS_OFFPLAN_EN": "Ready",
        "IS_FREE_HOLD_EN": "Free Hold",
        "USAGE_EN": "Residential",
        "AREA_EN": "Synthetic Area One",
        "PROP_TYPE_EN": "Unit",
        "PROP_SB_TYPE_EN": "Flat",
        "TRANS_VALUE": str(round(ppsf * size_sqm * SQFT)),
        "PROCEDURE_AREA": str(size_sqm),
        "ACTUAL_AREA": str(size_sqm),
        "ROOMS_EN": "1 B/R",
        "PARKING": "1",
        "MASTER_PROJECT_EN": "Synthetic Master",
        "PROJECT_EN": "Synthetic Tower",
        "SOMETHING_ELSE": "x",
    }
    base.update(over)
    return base


def _write(tmp: Path, rows: list[dict], name: str = "synthetic_sales.csv") -> Path:
    p = tmp / name
    pd.DataFrame(rows).to_csv(p, index=False)
    return p


@pytest.fixture
def sales_csv(tmp_path: Path) -> Path:
    rows = [_row(i) for i in range(40)]
    rows += [
        _row(100, ROOMS_EN="Studio"),
        _row(101, ROOMS_EN="PENTHOUSE"),
        _row(102, INSTANCE_DATE="31-02-2026"),  # impossible date -> rejected
        _row(103, TRANS_VALUE="-5"),  # negative amount -> rejected
        _row(0),  # exact duplicate of row 0 -> removed
        _row(1, TRANS_VALUE="999"),  # same number as row 1, different content -> conflicting
        _row(104, TRANS_VALUE=str(round(90_000 * 70 * SQFT))),  # absurd price per sq ft -> flagged
        _row(105, GROUP_EN="Mortgages"),
        _row(106, ACTUAL_AREA="", PROCEDURE_AREA=""),  # no size -> no price per sq ft
    ]
    return _write(tmp_path, rows)


def test_sales_pipeline_end_to_end(sales_csv: Path, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    m = ingest_file("sales", sales_csv, source_key="dld_sales", data_dir=data_dir)
    assert m["status"] == "succeeded"
    r = json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]
    assert r["counts"]["raw_rows"] == 49
    assert r["rejected"] == {"bad_date": 1, "non_positive_amount": 1}
    assert r["counts"]["duplicates_removed"] == 1  # the exact copy
    assert r["counts"]["conflicting_duplicates_flagged"] == 1  # same number, other amount: kept as SYN-0001#2
    assert r["counts"]["stored_rows"] == 46
    codes = {i["code"] for i in r["issues"]}
    assert {"exact_duplicate", "conflicting_duplicate", "unrecognised_columns", "implausible_price_per_sqft"} <= codes
    assert [s["name"] for s in r["steps"]][:3] == ["read_file", "map_columns", "clean_text"]

    df = pd.read_parquet(m["outputs"]["parquet"])
    by_id = df.set_index("source_record_id")
    assert by_id.loc["SYN-0100", "bedrooms"] == 0
    assert pd.isna(by_id.loc["SYN-0101", "bedrooms"])
    assert by_id.loc["SYN-0000", "size_sqft"] == pytest.approx(70.0 * SQFT, abs=0.01)
    assert by_id.loc["SYN-0001", "amount_aed"] != 999  # the first copy of a conflicting number keeps the plain id
    assert by_id.loc["SYN-0001#2", "amount_aed"] == 999 and bool(by_id.loc["SYN-0001#2", "is_outlier"])
    assert bool(by_id.loc["SYN-0104", "is_outlier"])
    assert "implausible_price_per_sqft" in by_id.loc["SYN-0104", "outlier_reasons"]
    assert not bool(by_id.loc["SYN-0105", "is_market_sale"])
    assert pd.isna(by_id.loc["SYN-0106", "price_per_sqft"])
    assert df.loc[df["source_record_id"].str.match(r"SYN-00\d\d"), "is_outlier"].mean() < 0.05
    assert m["reporting_period_start"] == "2026-03-01" and m["reporting_period_end"] <= "2026-03-31"
    assert "Row accounting" in Path(m["outputs"]["report"]).read_text(encoding="utf-8")


def test_raw_file_is_stored_unchanged_and_idempotently(sales_csv: Path, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    a = register_raw_file(
        sales_csv, source_key="dld_sales", dataset="sales", retrieval_method="manual", data_dir=data_dir
    )
    b = register_raw_file(
        sales_csv, source_key="dld_sales", dataset="sales", retrieval_method="manual", data_dir=data_dir
    )
    assert a.stored_path == b.stored_path
    stored = data_dir / a.stored_path
    assert sha256_of(stored) == sha256_of(sales_csv) == a.sha256
    assert stored.with_name(stored.name + ".provenance.json").exists()


def test_display_label_headers_are_recognised(tmp_path: Path) -> None:
    labels = {
        "TRANSACTION_NUMBER": "Transaction Number",
        "INSTANCE_DATE": "Transaction Date",
        "GROUP_EN": "Transaction Type",
        "AREA_EN": "Area",
        "PROP_TYPE_EN": "Property Type",
        "TRANS_VALUE": "Amount",
        "ACTUAL_AREA": "Property Size (sq.m)",
        "ROOMS_EN": "Room(s)",
    }
    rows = [{labels.get(k, k): v for k, v in _row(i).items() if k in labels} for i in range(25)]
    m = ingest_file("sales", _write(tmp_path, rows, "labels.csv"), source_key="dld_sales", data_dir=tmp_path / "d")
    assert m["status"] == "succeeded"
    steps = json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]["steps"]
    assert steps[1]["params"]["variant"] == "dld_portal_display_labels"


def test_missing_required_columns_fail_with_a_clear_message(tmp_path: Path) -> None:
    rows = [{k: v for k, v in _row(i).items() if k != "TRANS_VALUE"} for i in range(5)]
    m = ingest_file("sales", _write(tmp_path, rows, "bad.csv"), source_key="dld_sales", data_dir=tmp_path / "d")
    assert m["status"] == "failed"
    issue = json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]["issues"][0]
    assert issue["code"] == "schema_mismatch" and "amount_aed" in issue["message"]


def test_unknown_source_is_refused(sales_csv: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unknown source"):
        ingest_file("sales", sales_csv, source_key="made_up", data_dir=tmp_path)
