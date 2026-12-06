"""World Bank pipeline on a small recorded-shape payload (values are SYNTHETIC)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from app.pipelines.run import ingest_file


def _payload() -> dict:
    def series(code: str, name: str, values: dict[str, float | None]) -> dict:
        return {
            "indicator": code,
            "url": f"https://api.worldbank.org/v2/country/ARE/indicator/{code}?format=json",
            "body": [
                {"page": 1, "pages": 1, "total": len(values), "lastupdated": "2026-11-11"},
                [
                    {
                        "indicator": {"id": code, "value": name},
                        "countryiso3code": "ARE",
                        "date": y,
                        "value": v,
                        "unit": "",
                        "obs_status": "",
                        "decimal": 1,
                    }
                    for y, v in values.items()
                ],
            ],
        }

    return {
        "connector": "worldbank-connector/1",
        "retrieved_at": "2026-12-01T12:00:00+00:00",
        "country": "ARE",
        "responses": [
            series("FP.CPI.TOTL", "Consumer price index (2010 = 100)", {"2025": 120.0, "2024": 118.5, "2023": None}),
            series("NY.GDP.MKTP.CD", "GDP (current US$)", {"2024": 500.0, "1990": 50.0}),
        ],
        "metadata": [],
    }


def test_worldbank_payload_becomes_annual_observations(tmp_path: Path) -> None:
    raw = tmp_path / "wb.json"
    raw.write_text(json.dumps(_payload()), encoding="utf-8")
    m = ingest_file("worldbank", raw, source_key="world_bank", retrieval_method="download", data_dir=tmp_path / "d")
    assert m["status"] == "succeeded"
    df = pd.read_parquet(m["outputs"]["parquet"])
    assert len(df) == 4  # the 2023 CPI year has no value and is left out
    cpi = df[df["indicator_code"] == "FP.CPI.TOTL"].set_index("year")
    assert cpi.loc[2025, "value"] == 120.0 and pd.isna(cpi.loc[2025, "value_aed"])  # CPI is an index, not money
    gdp = df[df["indicator_code"] == "NY.GDP.MKTP.CD"].set_index("year")
    assert gdp.loc[2024, "value_aed"] == pytest.approx(500.0 * 3.6725)
    assert pd.isna(gdp.loc[1990, "value_aed"])  # before the formal peg: USD only
    assert m["reporting_period_start"] == "1990-01-01" and m["reporting_period_end"] == "2025-01-01"
