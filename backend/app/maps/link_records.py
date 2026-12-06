"""Link buildings to official DLD records, conservatively.

A building is linked to DLD transactions when its normalised English name equals the
normalised `building_name_en` of the transactions AND that name belongs to exactly one
building in the map area. Names shared by several buildings ("Marina Tower" can exist
twice) are left unlinked and listed, never guessed. Rent contracts have no building name,
so rents are summarised for the project the building's transactions belong to and are
labelled as project-level.

Every link says how it was made ("matched by building name"). Nothing here is a listing:
these are registered sales and rent contracts, and they are labelled as such.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from app.pipelines.normalize import area_key

MAX_SALES_SHOWN = 25
RECENT_YEARS = 3


@dataclass
class LinkResult:
    records: dict[str, dict] = field(default_factory=dict)  # building id -> records
    ambiguous_names: list[str] = field(default_factory=list)
    linked_buildings: int = 0
    linked_sales: int = 0
    status: str = "not_loaded"
    sources: list[str] = field(default_factory=list)


def latest_cleaned(data_dir: Path, dataset: str) -> Path | None:
    """The newest succeeded cleaned.parquet for a dataset, from any source."""
    import json

    best = None
    for manifest in (data_dir / "processed" / dataset).rglob("manifest.json"):
        m = json.loads(manifest.read_text(encoding="utf-8"))
        status = m.get("status") or m.get("report", {}).get("status")
        if status != "succeeded" or m.get("is_demo"):
            continue
        key = (m.get("reporting_period_end") or "", m["raw_file"]["retrieved_at"])
        if best is None or key > best[0]:
            best = (key, manifest.with_name("cleaned.parquet"), m["version_label"])
    return best[1] if best else None


def _num(v: object) -> float | None:
    return None if pd.isna(v) else round(float(v), 2)


def link(buildings: pd.DataFrame, data_dir: Path) -> LinkResult:
    result = LinkResult()
    sales_path = latest_cleaned(data_dir, "sales")
    if sales_path is None:
        return result
    sales = pd.read_parquet(sales_path)
    result.status = "loaded"
    result.sources.append(str(sales_path))
    if "building_name" not in sales or sales["building_name"].isna().all():
        result.status = "loaded_without_building_names"
        return result

    names = buildings[["source_record_id", "name_en"]].dropna()
    names = names.assign(key=names["name_en"].map(area_key))
    counts = names["key"].value_counts()
    result.ambiguous_names = sorted(counts[counts > 1].index.tolist())
    unique = names[names["key"].map(counts) == 1].set_index("key")["source_record_id"]

    sales = sales.assign(key=sales["building_name"].map(area_key))
    sales = sales[sales["key"].isin(unique.index)]
    rents_path = latest_cleaned(data_dir, "rents")
    rents = pd.read_parquet(rents_path) if rents_path else None
    if rents_path:
        result.sources.append(str(rents_path))

    for key, rows in sales.groupby("key"):
        rows = rows.sort_values("transaction_date", ascending=False)
        market = rows[rows["is_market_sale"].fillna(False) & ~rows["is_outlier"].fillna(False)]
        cutoff = rows["transaction_date"].max() - pd.DateOffset(years=RECENT_YEARS)
        recent = market[market["transaction_date"] >= cutoff]
        entry = {
            "match": "matched by building name",
            "sales_count": int(len(rows)),
            "market_sales_count": int(len(market)),
            "latest_sale": str(rows["transaction_date"].max().date()),
            "median_price_per_sqft_recent": _num(recent["price_per_sqft"].median()) if len(recent) else None,
            "median_window": f"market sales since {cutoff.date()} (outliers excluded)",
            "sales": [
                {
                    "date": str(r.transaction_date.date()),
                    "type": r.trans_group,
                    "procedure": r.procedure,
                    "amount_aed": _num(r.amount_aed),
                    "size_sqft": _num(r.size_sqft),
                    "price_per_sqft": _num(r.price_per_sqft),
                    "rooms": r.rooms_raw,
                    "registration": r.registration_type,
                    "flagged": bool(r.is_outlier),
                }
                for r in rows.head(MAX_SALES_SHOWN).itertuples()
            ],
        }
        projects = rows["project_number"].dropna().unique()
        if rents is not None and len(projects) == 1 and "project_number" in rents:
            prj = rents[(rents["project_number"] == projects[0]) & ~rents["is_outlier"].fillna(False)]
            if len(prj):
                by_beds = (
                    prj.dropna(subset=["bedrooms"])
                    .groupby("bedrooms")["annual_amount_aed"]
                    .agg(["median", "count"])
                    .reset_index()
                )
                entry["rents"] = {
                    "level": "project (rent contracts have no building name)",
                    "project_number": int(projects[0]),
                    "contracts": int(len(prj)),
                    "period": f"{prj['start_date'].min().date()} to {prj['start_date'].max().date()}",
                    "median_annual_rent_by_bedrooms": [
                        {"bedrooms": int(b), "median_aed": _num(m), "contracts": int(c)}
                        for b, m, c in by_beds.itertuples(index=False)
                    ],
                }
        result.records[str(unique[key])] = entry
        result.linked_sales += len(rows)
    result.linked_buildings = len(result.records)
    return result
