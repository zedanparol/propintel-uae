"""CPI series for the inflation analysis, from imported official data.

Series are kept apart, never spliced: the UAE annual CPI (World Bank, 2010 = 100) and the
Dubai monthly CPI (DDSE, 2021 = 100, from January 2022) answer different questions, and
mixing bases would silently distort an adjusted price. Each series says its base,
geography, frequency, source and dataset version.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from app.core.config import get_settings
from app.maps.link_records import latest_cleaned
from app.services.cpi import real_price

NOTE = "CPI-adjusted prices are a purchasing-power comparison, not an official residential property price index."


def _version(path: Path) -> str:
    return json.loads(path.with_name("manifest.json").read_text(encoding="utf-8"))["version_label"]


def series() -> dict:
    data_dir = Path(get_settings().data_dir)
    out = []
    wb = latest_cleaned(data_dir, "worldbank")
    if wb is not None:
        df = pd.read_parquet(wb)
        for code, label, unit, kind in (
            ("FP.CPI.TOTL", "UAE consumer price index", "index", "record"),
            ("FP.CPI.TOTL.ZG", "UAE inflation, consumer prices (annual %)", "%", "record"),
        ):
            rows = df[df["indicator_code"] == code].sort_values("year")
            if len(rows):
                out.append(
                    {
                        "key": f"world_bank_{code.lower().replace('.', '_')}",
                        "label": label,
                        "geography": "UAE",
                        "frequency": "annual",
                        "base": "2010=100" if unit == "index" else None,
                        "unit": unit,
                        "kind": kind,
                        "source": "World Bank, World Development Indicators (IMF International Financial Statistics)",
                        "licence": "CC BY 4.0",
                        "dataset_version": _version(wb),
                        "points": [
                            {"period": str(int(y)), "value": round(float(v), 4)}
                            for y, v in zip(rows["year"], rows["value"], strict=True)
                        ],
                    }
                )
    dubai = latest_cleaned(data_dir, "dubai_cpi")
    if dubai is not None:
        df = pd.read_parquet(dubai)
        general = df[df["series"].str.casefold() == "general index"].sort_values("period_start")
        out.append(
            {
                "key": "ddse_dubai_cpi_general",
                "label": "Dubai consumer price index, general index",
                "geography": "Dubai",
                "frequency": "monthly",
                "base": "2021=100",
                "unit": "index",
                "kind": "record",
                "source": "Dubai Data and Statistics Establishment, via Dubai Data",
                "licence": "Dubai Data Open Data Licence (as read on one dataset page; see docs/data-sources.md)",
                "dataset_version": _version(dubai),
                "points": [
                    {"period": d.strftime("%Y-%m"), "value": round(float(v), 4)}
                    for d, v in zip(general["period_start"], general["value"], strict=True)
                ],
            }
        )
    return {
        "status": "ok" if out else "unavailable",
        "message": None if out else "No CPI data imported yet.",
        "series": out,
        "missing": [] if dubai is not None else ["Dubai CPI (DDSE, 2021=100): file not imported yet"],
        "note": NOTE,
    }


def adjust(nominal_aed: float, period: str, reference: str, series_key: str) -> dict:
    """Express a nominal amount from `period` in `reference`-period AED, with one series."""
    found = next((s for s in series()["series"] if s["key"] == series_key), None)
    if found is None:
        raise KeyError(series_key)
    values = {p["period"]: p["value"] for p in found["points"]}
    if period not in values or reference not in values:
        raise KeyError(f"{series_key} has no value for {period if period not in values else reference}")
    return {
        "nominal_aed": nominal_aed,
        "real_aed": round(real_price(nominal_aed, values[period], values[reference]), 2),
        "kind": "calculated",
        "formula": "nominal x (CPI reference period / CPI historical period)",
        "cpi_period": values[period],
        "cpi_reference": values[reference],
        "series": series_key,
        "base": found["base"],
        "note": NOTE,
    }
