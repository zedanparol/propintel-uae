"""File-backed building lookup for the 3D map (works before the database is available).

Reads the newest cleaned buildings file (Overture, ODbL) without geometry, and links DLD
records conservatively (app.maps.link_records). Loaded once per data version and cached.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.core.config import get_settings
from app.maps.link_records import LinkResult, latest_cleaned, link

COLUMNS = [
    "source_record_id",
    "name_en",
    "name_ar",
    "height_m",
    "num_floors",
    "render_height_m",
    "height_basis",
    "building_class",
    "footprint_sqm",
    "centroid_lon",
    "centroid_lat",
    "data_sources",
    "is_outlier",
]
BASIS_TEXT = {
    "published": "Height as published in the Overture building data.",
    "estimated_from_floors": "Estimated: floors x 3.2 m. Not a measurement.",
    "unknown": "Height unknown: no height or floor count in the source.",
}
AVAILABILITY = (
    "No licensed listings source: whether units are available now is not shown. Registered sales and rents "
    "are DLD records, not listings."
)


@dataclass
class BuildingStore:
    frame: pd.DataFrame  # indexed by building id
    links: LinkResult
    version: str


def _load(path: str, mtime: float, data_dir: str) -> BuildingStore:  # mtime: part of the cache key
    df = pd.read_parquet(path, columns=COLUMNS).set_index("source_record_id")
    links = link(df.reset_index(), Path(data_dir))
    return BuildingStore(df, links, Path(path).parent.name)


_cached = lru_cache(maxsize=2)(_load)


def store() -> BuildingStore | None:
    data_dir = Path(get_settings().data_dir)
    path = latest_cleaned(data_dir, "buildings")
    if path is None:
        return None
    return _cached(str(path), path.stat().st_mtime, str(data_dir))


def _clean(v: object) -> object:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    return v.item() if hasattr(v, "item") else v


def building(building_id: str) -> dict | None:
    s = store()
    if s is None or building_id not in s.frame.index:
        return None
    row = {k: _clean(v) for k, v in s.frame.loc[building_id].items()}
    return {
        "id": building_id,
        **row,
        "height_basis_text": BASIS_TEXT.get(row["height_basis"], ""),
        "availability": AVAILABILITY,
        "records_status": s.links.status,
        "records": s.links.records.get(building_id),
        "provenance": {
            "buildings": f"Overture Maps buildings, cleaned version {s.version} (ODbL)",
            "records": "Dubai Land Department via Dubai Data; linked by exact, unique building name",
        },
    }


def search(q: str, limit: int = 10) -> list[dict]:
    s = store()
    if s is None or len(q.strip()) < 2:
        return []
    needle = q.strip().casefold()
    names = s.frame[["name_en", "name_ar", "centroid_lon", "centroid_lat", "render_height_m"]].dropna(
        subset=["name_en", "name_ar"], how="all"
    )
    hit = names["name_en"].fillna("").str.casefold().str.contains(needle, regex=False) | names["name_ar"].fillna(
        ""
    ).str.contains(q.strip(), regex=False)
    out = names[hit].head(limit)
    return [
        {
            "id": i,
            "name_en": _clean(r.name_en),
            "name_ar": _clean(r.name_ar),
            "lon": float(r.centroid_lon),
            "lat": float(r.centroid_lat),
            "render_height_m": float(r.render_height_m),
        }
        for i, r in out.iterrows()
    ]
