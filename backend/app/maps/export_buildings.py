"""Export cleaned buildings as a grid of small GeoJSON cells for the 3D map.

The browser loads only the cells in view, so hundreds of thousands of buildings stay
fast without a tile server. Each cell holds the footprints with compact properties:
  id, n (English name), na (Arabic name), h (drawing height, m), mh (base height, m),
  b (height basis: p published, e estimated from floors, u unknown), f (floors),
  r (1 when official DLD records are linked).
With the open Overture places, divisions and streets layers in data/raw (see app.maps.enrich):
  ns ("p" when the name comes from a place inside the building, not the building data),
  k (kind code), c (colour), w (window style: g glass, s stone), a (area index), s (street
  index), pl (number of places inside). labels.json holds the area and street names;
  places/<cell>.json the places inside each building.
index.json lists the cells, their counts and bounds, the data versions and the credits.
Records linked to buildings are written per cell under records/.

Usage: python -m app.maps.export_buildings <cleaned buildings parquet> <output dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd
import shapely
import shapely.geometry

from app.core.config import get_settings
from app.maps.enrich import KIND_LABELS, Enrichment, appearance, enrich
from app.maps.heights import estimate_unknown_heights
from app.maps.link_records import link

CELL_DEG = 0.02  # about 2 km
_BASIS = {"published": "p", "estimated_from_floors": "e", "estimated_from_grid": "g", "unknown": "u"}
CREDITS = [
    "Buildings: Overture Maps Foundation, © OpenStreetMap contributors and others (ODbL)",
    "Base map: OpenFreeMap © OpenMapTiles, data from OpenStreetMap",
]


def _round(coords: object) -> object:
    """Nested coordinate tuples -> lists of [lon, lat] rounded to 6 decimals (about 0.1 m)."""
    if isinstance(coords, list | tuple) and len(coords) >= 2 and isinstance(coords[0], int | float):
        return [round(float(coords[0]), 6), round(float(coords[1]), 6)]
    return [_round(c) for c in coords]  # type: ignore[union-attr]


def _geometry(geom: object) -> dict:
    m = shapely.geometry.mapping(geom)
    return {"type": m["type"], "coordinates": _round(m["coordinates"])}


def _latest_raw(data_dir: Path, source: str, dataset: str) -> Path | None:
    files = sorted((data_dir / "raw" / source / dataset).glob("*.parquet"))
    return files[-1] if files else None


def _parts_by_parent(parts: Path | None) -> dict[str, pd.DataFrame]:
    """Above-ground building parts whose height is known (published or from floors), by building.
    A building drawn from its parts shows towers and podiums at their own heights."""
    if parts is None:
        return {}
    p = pd.read_parquet(parts)
    p = p[~p["is_underground"].fillna(False) & (p["height_basis"] != "unknown") & p["parent_building_id"].notna()]
    return {str(k): g for k, g in p.groupby("parent_building_id")}


def export(
    parquet: Path,
    out_dir: Path,
    data_dir: Path | None = None,
    parts: Path | None = None,
    height_grid: Path | None = None,
) -> dict:
    data_dir = Path(data_dir or get_settings().data_dir)
    df = pd.read_parquet(parquet)
    df = df[~df["is_underground"].fillna(False)]
    grid_stats = None
    if height_grid is not None:
        df, grid_stats = estimate_unknown_heights(df, height_grid)
    by_parent = _parts_by_parent(parts)
    links = link(df, data_dir)
    layers = {
        "places": _latest_raw(data_dir, "overture_places", "places"),
        "areas": _latest_raw(data_dir, "overture_divisions", "division_areas"),
        "roads": _latest_raw(data_dir, "overture_transportation", "road_segments"),
    }
    extra: Enrichment | None = None
    if any(layers.values()):
        extra = enrich(df, layers["places"], layers["areas"], layers["roads"])
    look = extra.table if extra is not None else None
    df = df.assign(
        cx=(df["centroid_lon"] / CELL_DEG).apply(math.floor),
        cy=(df["centroid_lat"] / CELL_DEG).apply(math.floor),
    )
    # Overwrite in place: on Windows a synced or served folder often cannot be deleted.
    for sub in ("cells", "records", "places"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
        for old in (out_dir / sub).glob("*.json"):
            old.unlink(missing_ok=True)
    cells = {}
    for (cx, cy), rows in df.groupby(["cx", "cy"]):
        key = f"{cx}_{cy}"
        geoms = shapely.from_wkb(rows["geometry_wkb"].to_numpy())
        features = []
        cell_records = {}
        cell_places = {}
        for row, geom in zip(rows.itertuples(), geoms, strict=True):
            has = row.source_record_id in links.records
            if has:
                cell_records[row.source_record_id] = links.records[row.source_record_id]
            props = {
                "id": row.source_record_id,
                "h": float(row.render_height_m),
                "b": _BASIS[row.height_basis],
            }
            if not pd.isna(row.min_height_m) and row.min_height_m > 0:
                props["mh"] = float(row.min_height_m)
            if not pd.isna(row.name_en):
                props["n"] = row.name_en
            if not pd.isna(row.name_ar):
                props["na"] = row.name_ar
            if not pd.isna(row.num_floors):
                props["f"] = int(row.num_floors)
            if has:
                props["r"] = 1
            if look is not None:
                e = look.loc[row.source_record_id]
                if "n" not in props and isinstance(e.place_name, str):
                    props["n"] = e.place_name
                    props["ns"] = "p"
                    if "na" not in props and isinstance(e.place_name_ar, str):
                        props["na"] = e.place_name_ar
                props["k"] = e.kind
                props["c"] = e.colour
                if e.windows:
                    props["w"] = e.windows
                if e.area >= 0:
                    props["a"] = int(e.area)
                if e.road >= 0:
                    props["s"] = int(e.road)
                inside = extra.places.get(row.source_record_id) if extra else None
                if inside:
                    props["pl"] = inside["n"]
                    cell_places[row.source_record_id] = inside
            sub_parts = by_parent.get(row.source_record_id)
            if sub_parts is None:
                features.append({"type": "Feature", "properties": props, "geometry": _geometry(geom)})
                continue
            part_geoms = shapely.from_wkb(sub_parts["geometry_wkb"].to_numpy())
            for part, pgeom in zip(sub_parts.itertuples(), part_geoms, strict=True):
                pprops = {
                    **props,
                    "id": part.source_record_id,
                    "pid": row.source_record_id,
                    "h": float(part.render_height_m),
                    "b": _BASIS[part.height_basis],
                }
                pprops.pop("mh", None)
                if "k" in props:  # a part's look follows its own height (a 360 m part is glass, not stone)
                    colour, windows = appearance(row.source_record_id, props["k"], float(part.render_height_m), None)
                    pprops["c"] = colour
                    pprops.pop("w", None)
                    if windows:
                        pprops["w"] = windows
                if not pd.isna(part.min_height_m) and part.min_height_m > 0:
                    pprops["mh"] = float(part.min_height_m)
                features.append({"type": "Feature", "properties": pprops, "geometry": _geometry(pgeom)})
        (out_dir / "cells" / f"{key}.json").write_text(
            json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )
        if cell_places:
            (out_dir / "places" / f"{key}.json").write_text(
                json.dumps(cell_places, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"
            )
        if cell_records:
            (out_dir / "records" / f"{key}.json").write_text(
                json.dumps(cell_records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"
            )
        cells[key] = {
            "count": len(features),
            "bounds": [cx * CELL_DEG, cy * CELL_DEG, (cx + 1) * CELL_DEG, (cy + 1) * CELL_DEG],
            "records": len(cell_records),
        }
    manifest = json.loads(parquet.with_name("manifest.json").read_text(encoding="utf-8"))
    index = {
        "cell_deg": CELL_DEG,
        "cells": cells,
        "buildings": int(len(df)),
        "bounds": [
            float(df["centroid_lon"].min()),
            float(df["centroid_lat"].min()),
            float(df["centroid_lon"].max()),
            float(df["centroid_lat"].max()),
        ],
        "height_basis": df["height_basis"].value_counts().to_dict(),
        "buildings_version": manifest["version_label"],
        "buildings_drawn_from_parts": len(by_parent),
        "height_grid": (
            {**grid_stats, "source": "GHS-BUILT-H R2023A ANBH (2018), European Commission JRC, CC BY 4.0"}
            if grid_stats
            else None
        ),
        "buildings_licence": "ODbL 1.0",
        "records": {
            "status": links.status,
            "linked_buildings": links.linked_buildings,
            "linked_sales": links.linked_sales,
            "ambiguous_names": len(links.ambiguous_names),
            "method": "exact match of normalised building name, unique names only",
            "source": "Dubai Land Department, via Dubai Data",
        },
        "availability": "No licensed listings source: availability of flats is not shown.",
        "names": (
            {
                **extra.stats,
                "method": "Building name from the Overture building data; otherwise from a building-level place "
                "(hotel, mall, school, '... Tower') inside the footprint or within about 20 m. Other buildings get "
                "a description (kind, area, nearest named street), not a name.",
                "kinds": KIND_LABELS,
            }
            if extra
            else None
        ),
        "credits": CREDITS
        + (["Estimated heights: GHS-BUILT-H R2023A (JRC), © European Union, CC BY 4.0"] if grid_stats else [])
        + (["Places: Overture Maps Foundation (CDLA-Permissive-2.0, Apache-2.0, CC0)"] if layers["places"] else [])
        + (
            ["Areas and streets: Overture Maps Foundation, © OpenStreetMap contributors (ODbL)"]
            if layers["areas"] or layers["roads"]
            else []
        ),
    }
    (out_dir / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
    (out_dir / "labels.json").write_text(
        json.dumps(
            {"areas": extra.areas if extra else [], "streets": extra.roads if extra else []},
            separators=(",", ":"),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    # Search rows: [id, English name, Arabic name, lon, lat, height, name source ("o" building data, "p" place)]
    search = []
    place_names: dict[str, tuple[str | None, str | None]] = {}
    if look is not None:
        named_by_place = look[look["place_name"].notna()]
        place_names = {
            i: (n, a if isinstance(a, str) else None)
            for i, n, a in zip(
                named_by_place.index, named_by_place["place_name"], named_by_place["place_name_ar"], strict=True
            )
        }
    for r in df.itertuples():
        en = r.name_en if not pd.isna(r.name_en) else None
        ar = r.name_ar if not pd.isna(r.name_ar) else None
        src = "o"
        if en is None and ar is None and r.source_record_id in place_names:
            en, ar = place_names[r.source_record_id]
            src = "p"
        if en is None and ar is None:
            continue
        search.append(
            [r.source_record_id, en, ar, float(r.centroid_lon), float(r.centroid_lat), float(r.render_height_m), src]
        )
    (out_dir / "names.json").write_text(json.dumps(search, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    (out_dir / "ambiguous_names.json").write_text(
        json.dumps(links.ambiguous_names, ensure_ascii=False, indent=0), encoding="utf-8"
    )
    return index


if __name__ == "__main__":
    args = sys.argv[1:] + [""] * 4
    info = export(
        Path(args[0]),
        Path(args[1]),
        parts=Path(args[2]) if args[2] else None,
        height_grid=Path(args[3]) if args[3] else None,
    )
    print(f"{info['buildings']:,} buildings in {len(info['cells'])} cells; records: {info['records']}")
