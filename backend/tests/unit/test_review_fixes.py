"""Regression tests for problems found in the 2026-12 code review (SYNTHETIC rows only)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import pytest

from app.pipelines.inbox import group_parts, ingest_inbox, is_table_file, part_problem
from app.pipelines.normalize import robust_outliers_levels
from app.pipelines.run import ingest_file
from tests.unit.test_dubai_data_layouts import _dd_rent, _dd_sale
from tests.unit.test_pipeline_rents import _row as _portal_rent
from tests.unit.test_pipeline_sales import _row as _portal_sale

REPO = Path(__file__).resolve().parents[3]


def _report(m: dict) -> dict:
    return json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]


def _csv(path: Path, rows: list[dict], **kw: object) -> Path:
    pd.DataFrame(rows).to_csv(path, index=False, **kw)
    return path


def test_env_example_can_be_loaded_as_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    values = {}
    for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    monkeypatch.setitem(os.environ, "ALLOWED_ORIGINS", values["ALLOWED_ORIGINS"])
    assert Settings().allowed_origins == ["http://localhost:3000"]


def test_constant_step_settings_are_not_summed_across_chunks(tmp_path: Path) -> None:
    rows = [_portal_rent(i) for i in range(30)]
    m = ingest_file("rents", _csv(tmp_path / "r.csv", rows), source_key="dld_rents", data_dir=tmp_path, chunk_rows=5)
    steps = {s["name"]: s["params"] for s in _report(m)["steps"]}
    assert steps["annualise_amounts"]["min_contract_days"] == 28
    assert steps["count_units"]["max_units"] == 100_000
    assert steps["clean_text"]["empty_rows_removed"] == 0  # a counter: summed over 6 chunks


def test_rent_placeholder_start_dates_are_rejected(tmp_path: Path) -> None:
    rows = [_dd_rent(i) for i in range(25)]
    rows += [_dd_rent(90, contract_start_date="1900-01-01"), _dd_rent(91, contract_start_date="2099-01-01")]
    m = ingest_file("rents", _csv(tmp_path / "r.csv", rows), source_key="dubai_data_dld", data_dir=tmp_path)
    assert _report(m)["rejected"] == {"implausible_date": 2}


def test_rent_date_column_empty_in_the_first_chunk_is_not_called_empty(tmp_path: Path) -> None:
    rows = [_dd_rent(i, contract_end_date="") for i in range(10)] + [_dd_rent(i) for i in range(10, 30)]
    m = ingest_file(
        "rents", _csv(tmp_path / "r.csv", rows), source_key="dubai_data_dld", data_dir=tmp_path, chunk_rows=10
    )
    r = _report(m)
    messages = [i["message"] for i in r["issues"] if i["code"] == "empty_date_column"]
    assert messages == ["The file has no Registration Date column."]  # end dates exist later in the file
    assert {s["name"]: s for s in r["steps"]}["parse_dates"]["params"]["formats"]["end_date"] == "%Y-%m-%d"


def test_thin_segments_fall_back_within_the_same_year_not_across_decades() -> None:
    # 2025: 40 sales near 2,000/sqft in one area. 2008: 5 sales near 700/sqft in another area (a thin segment).
    values = pd.Series([2000.0 + i for i in range(40)] + [700.0, 710.0, 690.0, 705.0, 695.0])
    year = pd.Series([2025] * 40 + [2008] * 5)
    area = pd.Series(["A"] * 40 + ["B"] * 5)
    levels = [pd.DataFrame({"area": area, "year": year}), pd.DataFrame({"year": year})]
    flagged, not_judged = robust_outliers_levels(values, levels, min_group_size=20)
    assert not flagged.any()  # the 2008 prices are not "outliers" against 2025 prices
    assert not_judged.sum() == 5  # no level had enough 2008 sales to judge them


def test_encoding_error_after_the_first_megabyte_fails_the_run(tmp_path: Path) -> None:
    path = _csv(tmp_path / "big.csv", [_portal_sale(i) for i in range(12_000)])
    with path.open("ab") as fh:
        fh.write(b"SYN-BAD,01-03-2026,Sales,\xff\xfe broken\n")
    m = ingest_file("sales", path, source_key="dld_sales", data_dir=tmp_path / "d", chunk_rows=1000)
    assert m["status"] == "failed"
    issue = next(i for i in _report(m)["issues"] if i["code"] == "unreadable_values")
    assert "not valid utf-8-sig" in issue["message"]


def test_inbox_does_not_take_years_for_part_numbers_and_waits_for_missing_parts(tmp_path: Path) -> None:
    for name in ("sales_2025.csv", "sales_2026.csv", "t_0002.csv.gz", "rents_0001.csv"):
        (tmp_path / name).write_bytes(b"a,b\n1,2\n")
    groups = group_parts([p for p in tmp_path.iterdir() if is_table_file(p)])
    names = [[p.name for p in g] for g in groups]
    assert ["sales_2025.csv"] in names and ["sales_2026.csv"] in names
    assert part_problem([tmp_path / "t_0002.csv.gz"]) is not None  # part 1 still missing
    assert part_problem([tmp_path / "rents_0001.csv"]) is None


def test_inbox_failure_leaves_a_note_and_keeps_going(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    good = _csv(inbox / "transactions.csv.gz", [_dd_sale(i) for i in range(3000)], compression="gzip")
    damaged = inbox / "rents.csv.gz"
    data = _csv(tmp_path / "r.csv.gz", [_dd_rent(i) for i in range(3000)], compression="gzip").read_bytes()
    damaged.write_bytes(data[: len(data) // 2])
    results = {r.file: r for r in ingest_inbox(tmp_path)}
    assert results["transactions.csv.gz"].status == "succeeded" and good.exists() is False
    assert results["rents.csv.gz"].status in ("failed", "skipped")  # caught while reading, or while cleaning
    assert results["rents.csv.gz"].message
    assert (inbox / "rents.csv.gz.not-imported.txt").exists()


def test_dubai_cpi_with_published_arabic_columns_and_a_decimal_comma(tmp_path: Path) -> None:
    rows = []
    names = ["General Index", *[f"Synthetic division {k}" for k in range(13)]]
    for month in range(1, 13):
        for k, name in enumerate(names):
            rows.append(
                {
                    "Month": "x",
                    "الشهر": "x",
                    "Type": name,
                    "النوع": f"سلسلة {k}",
                    "Year": "2023",
                    "Value": "113,44" if (month, k) == (3, 2) else str(105 + month / 10),
                    "Month_Number": str(month),
                    "Weight": "100" if k == 0 else ("10" if k == 1 else "7.5"),
                    "الوزن": "x",
                    "sort_id": str(k),
                }
            )
    m = ingest_file("dubai_cpi", _csv(tmp_path / "cpi.csv", rows), source_key="ddse_cpi", data_dir=tmp_path)
    r = _report(m)
    assert r["rejected"] == {"unreadable_value": 1}  # 113,44 is ambiguous, never read as 11344
    unrecognised = next(i for i in r["issues"] if i["code"] == "unrecognised_columns")["message"]
    assert "الشهر" in unrecognised and "الوزن" in unrecognised and "النوع" not in unrecognised
    df = pd.read_parquet(m["outputs"]["parquet"])
    assert df["series_ar"].notna().all() and df["value"].max() < 200


def test_sale_index_month_published_twice_is_not_blended(tmp_path: Path) -> None:
    def row(day: str, value: str) -> dict:
        out = {"first_date_of_month": day}
        for seg in ("all", "flat", "villa"):
            for freq in ("monthly", "quarterly", "yearly"):
                out[f"{seg}_{freq}_index"] = value if freq == "monthly" else ""
                out[f"{seg}_{freq}_price_index"] = ""
        return out

    rows = [row("2024-01-01", "1.0"), row("2024-02-01", "1.1"), row("2024-02-01", "9.9")]
    m = ingest_file("sale_index", _csv(tmp_path / "i.csv", rows), source_key="dubai_data_dld", data_dir=tmp_path)
    r = _report(m)
    assert next(i for i in r["issues"] if i["code"] == "conflicting_duplicate")["count"] == 1
    df = pd.read_parquet(m["outputs"]["parquet"])
    feb = df[(df["period_start"] == pd.Timestamp("2024-02-01")) & (df["segment"] == "all")]
    assert feb["index_value"].tolist() == [1.1]
    assert str(df["price_index_value"].dtype) == "float64"  # an all-empty measure keeps its type


def test_out_of_range_counts_and_ids_are_reported_not_crashing(tmp_path: Path) -> None:
    rows = [_portal_sale(i) for i in range(25)] + [_portal_sale(99, TOTAL_BUYER="40000")]
    m = ingest_file("sales", _csv(tmp_path / "s.csv", rows), source_key="dld_sales", data_dir=tmp_path)
    assert m["status"] == "succeeded"
    issue = next(i for i in _report(m)["issues"] if i["code"] == "unreadable_number")
    assert issue["field"] == "buyers_count" and issue["count"] == 1
