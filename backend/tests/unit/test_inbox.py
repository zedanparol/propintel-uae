"""Inbox import on SYNTHETIC files."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.pipelines.inbox import detect_dataset, ingest_inbox
from tests.unit.test_pipeline_sales import _row


def _rent_row(i: int) -> dict[str, str]:
    return {
        "REGISTRATION_DATE": f"{(i % 27) + 1:02d}-02-2026",
        "START_DATE": f"{(i % 27) + 1:02d}-03-2026",
        "END_DATE": f"{(i % 27) + 1:02d}-03-2027",
        "VERSION_EN": "New",
        "AREA_EN": "Synthetic Area One",
        "CONTRACT_AMOUNT": "85000",
        "ANNUAL_AMOUNT": "85000",
        "ACTUAL_AREA": "70",
        "PROP_TYPE_EN": "Unit",
        "PROP_SUB_TYPE_EN": "Flat",
        "ROOMS": "1 B/R",
        "USAGE_EN": "Residential",
        "TOTAL_PROPERTIES": "1",
    }


def test_detect_dataset_recognises_verified_layouts_and_refuses_unknown_ones() -> None:
    assert detect_dataset(list(_row(0).keys())).dataset == "sales"
    assert detect_dataset(list(_rent_row(0).keys())).dataset == "rents"
    unknown = detect_dataset(["transaction_id", "instance_date", "actual_worth", "area_name_en"])
    assert unknown.dataset is None  # snake_case layouts are not guessed until verified against a real file


def test_inbox_imports_recognised_files_and_leaves_the_rest(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    pd.DataFrame([_row(i) for i in range(30)]).to_csv(inbox / "Transactions.csv", index=False)
    pd.DataFrame([_rent_row(i) for i in range(30)]).to_csv(inbox / "Rents.csv", index=False)
    pd.DataFrame({"foo": [1], "bar": [2]}).to_csv(inbox / "mystery.csv", index=False)

    results = {r.file: r for r in ingest_inbox(tmp_path)}
    assert results["Transactions.csv"].dataset == "sales" and results["Transactions.csv"].status == "succeeded"
    assert results["Rents.csv"].dataset == "rents" and results["Rents.csv"].status == "succeeded"
    assert results["mystery.csv"].status == "skipped"
    assert (inbox / "done" / "Transactions.csv").exists() and (inbox / "mystery.csv").exists()
    assert (inbox / "mystery.csv.not-imported.txt").exists()
    assert any((tmp_path / "raw" / "dld_sales" / "sales").glob("*Transactions.csv"))
    assert any((tmp_path / "processed" / "rents").rglob("cleaned.parquet"))
