"""Cross-dataset guards in the orchestrator (SYNTHETIC rows)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from app.pipelines.run import ingest_file
from tests.unit.test_pipeline_sales import _row, _write


def _report(m: dict) -> dict:
    return json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]


def test_sales_export_uploaded_as_valuations_is_refused(tmp_path: Path) -> None:
    labels = {
        "TRANSACTION_NUMBER": "Transaction Number",
        "INSTANCE_DATE": "Transaction Date",
        "GROUP_EN": "Transaction Type",
        "AREA_EN": "Area",
        "PROP_TYPE_EN": "Property Type",
        "PROP_SB_TYPE_EN": "Property Sub Type",
        "TRANS_VALUE": "Amount",
        "ACTUAL_AREA": "Property Size (sq.m)",
        "PROCEDURE_AREA": "Transaction Size (sq.m)",
        "ROOMS_EN": "Room(s)",
    }
    rows = [{labels[k]: v for k, v in _row(i).items() if k in labels} for i in range(25)]
    with pytest.raises(ValueError, match="looks like a DLD sales export"):  # refused before anything is recorded
        ingest_file("valuations", _write(tmp_path, rows), source_key="dld_valuations", data_dir=tmp_path / "d")
    assert not (tmp_path / "d" / "raw").exists()


def test_run_that_stores_no_rows_is_failed(tmp_path: Path) -> None:
    rows = [_row(i, TRANS_VALUE="-1") for i in range(10)]
    m = ingest_file("sales", _write(tmp_path, rows), source_key="dld_sales", data_dir=tmp_path / "d")
    assert m["status"] == "failed"
    assert any(i["code"] == "no_rows_stored" for i in _report(m)["issues"])


def test_missing_transaction_numbers_are_rejected_not_merged(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)] + [_row(200, TRANSACTION_NUMBER=""), _row(201, TRANSACTION_NUMBER="")]
    m = ingest_file("sales", _write(tmp_path, rows), source_key="dld_sales", data_dir=tmp_path / "d")
    r = _report(m)
    assert r["rejected"].get("missing_record_id") == 2
    assert r["counts"]["duplicates_removed"] == 0


def test_placeholder_dates_are_rejected(tmp_path: Path) -> None:
    rows = [_row(i) for i in range(25)] + [_row(300, INSTANCE_DATE="01-01-1900")]
    m = ingest_file("sales", _write(tmp_path, rows), source_key="dld_sales", data_dir=tmp_path / "d")
    assert _report(m)["rejected"].get("implausible_date") == 1


def test_blank_room_labels_are_not_counted_as_non_bedroom_labels(tmp_path: Path) -> None:
    rows = [_row(i, ROOMS_EN="") for i in range(25)]
    m = ingest_file("sales", _write(tmp_path, rows), source_key="dld_sales", data_dir=tmp_path / "d")
    assert not any(i["code"] == "rooms_not_a_bedroom_count" for i in _report(m)["issues"])


def test_sales_output_schema_is_fixed_whatever_the_input_columns(tmp_path: Path) -> None:
    keep = {"TRANSACTION_NUMBER", "INSTANCE_DATE", "GROUP_EN", "AREA_EN", "PROP_TYPE_EN", "TRANS_VALUE"}
    rows = [{k: v for k, v in _row(i).items() if k in keep} for i in range(25)]
    m = ingest_file("sales", _write(tmp_path, rows), source_key="dld_sales", data_dir=tmp_path / "d")
    from app.pipelines.datasets.sales import OUTPUT_COLUMNS

    assert list(pd.read_parquet(m["outputs"]["parquet"]).columns) == list(OUTPUT_COLUMNS)
