"""World Bank indicator responses -> one row per indicator and year.

US-dollar indicators also get an AED value at the UAE dirham's official peg
(AED 3.6725 per USD, fixed since November 1997); earlier years are left in USD
only, because the peg was not formally in force."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from app.pipelines.framework import RunReport, SchemaError

NAME = "worldbank"
VERSION = "worldbank-transform/1"
AED_PER_USD = 3.6725
PEG_FROM_YEAR = 1998  # first full calendar year after the November 1997 peg


def read(path: Path) -> tuple[pd.DataFrame, str]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    meta = {}
    for m in payload.get("metadata", []):
        body = m.get("body")
        if isinstance(body, list) and len(body) > 1 and body[1]:
            info = body[1][0]
            meta[m["indicator"]] = {
                "source_note": info.get("sourceNote"),
                "source_organization": info.get("sourceOrganization"),
            }
    rows = []
    for resp in payload.get("responses", []):
        body = resp.get("body")
        if not (isinstance(body, list) and len(body) > 1):
            raise SchemaError(f"Unexpected World Bank response for {resp.get('indicator')}: {str(body)[:200]}")
        header, records = body[0], body[1] or []
        for r in records:
            rows.append(
                {
                    "indicator_code": r["indicator"]["id"],
                    "indicator_name": r["indicator"]["value"],
                    "country_iso3": r.get("countryiso3code"),
                    "year": r.get("date"),
                    "value": r.get("value"),
                    "unit": r.get("unit") or None,
                    "obs_status": r.get("obs_status") or None,
                    "source_last_updated": header.get("lastupdated"),
                    **meta.get(r["indicator"]["id"], {}),
                }
            )
    return pd.DataFrame(rows), "json"


def transform(raw: pd.DataFrame, report: RunReport) -> pd.DataFrame:
    report.counts["raw_rows"] = n = len(raw)
    if raw.empty:
        raise SchemaError("The World Bank file contains no indicator rows.")
    df = raw.copy()
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    empty = df["value"].isna()
    report.issue(
        "info",
        "no_value",
        "Years the World Bank lists without a value (not published yet or not available); left out.",
        int(empty.sum()),
        "value",
    )
    df = df.loc[~empty & df["year"].notna()]
    report.step("drop_missing_years", "Kept only years with a published value.", n, len(df))

    df["period_start"] = pd.to_datetime(df["year"].astype(str) + "-01-01")
    df["frequency"] = "annual"
    usd = df["indicator_code"].str.endswith(".CD")
    pegged = usd & (df["year"] >= PEG_FROM_YEAR)
    df["value_aed"] = (df["value"] * AED_PER_USD).where(pegged)
    report.step(
        "convert_usd_to_aed",
        f"Added AED values for US-dollar indicators at the official peg "
        f"(AED {AED_PER_USD} per USD) for {PEG_FROM_YEAR} onwards; earlier years stay in USD only.",
        len(df),
        len(df),
        aed_per_usd=AED_PER_USD,
        from_year=PEG_FROM_YEAR,
    )

    df = df.sort_values(["indicator_code", "year"]).reset_index(drop=True)
    report.counts["stored_rows"] = len(df)
    for code, g in df.groupby("indicator_code"):
        report.counts[f"years_{code}"] = len(g)
    return df


PROFILE = {"categorical": ["indicator_code", "indicator_name"], "numeric": ["value"], "dates": ["period_start"]}
