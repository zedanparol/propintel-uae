"""Overture Maps buildings (GeoParquet) -> cleaned buildings for the 3D map.

Only some buildings have a published height or floor count (in a Dubai Marina pilot,
13% and 17%). So every building gets a `render_height` with its `height_basis`:
- "published": Overture's `height`, in metres, as published;
- "estimated_from_floors": floors x FLOOR_HEIGHT_M, an estimate, shown as one;
- "unknown": no height information; drawn at DEFAULT_HEIGHT_M in a muted style.
A guessed height is never presented as a measurement.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely

from app.pipelines.framework import RunReport, SchemaError
from app.pipelines.normalize import clean_text_series, sample_rows

NAME = "buildings"
VERSION = "buildings-transform/1"
FLOOR_HEIGHT_M = 3.2  # typical storey height used for estimates
DEFAULT_HEIGHT_M = 6.0  # drawing height when nothing is known
MAX_PLAUSIBLE_HEIGHT_M = 850.0  # Burj Khalifa is 828 m
MAX_PLAUSIBLE_FLOORS = 170
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON_AT_EQUATOR = 111_320.0
COLUMNS: tuple = ()  # not a tabular CSV dataset; read() handles the file
REQUIRED = ("id", "geometry")
_ARABIC = r"[؀-ۿ]"

OUTPUT_COLUMNS = (
    "source_record_id",
    "parent_building_id",
    "name_en",
    "name_ar",
    "height_m",
    "num_floors",
    "min_height_m",
    "render_height_m",
    "height_basis",
    "building_class",
    "subtype",
    "is_underground",
    "footprint_sqm",
    "centroid_lon",
    "centroid_lat",
    "data_sources",
    "geometry_wkb",
    "is_outlier",
    "outlier_reasons",
)


def read(path) -> tuple[pd.DataFrame, str]:
    table = pq.read_table(path)
    missing = [c for c in REQUIRED if c not in table.schema.names]
    if missing:
        raise SchemaError(f"Not an Overture buildings file: missing {', '.join(missing)}.")
    return table.to_pandas(), "geoparquet"


def _pairs(common: object) -> dict:
    """Overture's names.common as {language: name}: a map comes back as a list (or array) of
    (key, value) pairs, or of {"key": ..., "value": ...} structs, depending on the reader."""
    out: dict = {}
    if common is None:
        return out
    if isinstance(common, dict):
        return dict(common)
    for item in list(common):
        if isinstance(item, dict):
            key, value = item.get("key"), item.get("value")
        elif isinstance(item, list | tuple) and len(item) == 2:
            key, value = item
        else:
            continue
        if key:
            out[key] = value
    return out


def _names(values: pd.Series) -> tuple[pd.Series, pd.Series]:
    """English and Arabic names from Overture's names struct (primary + common[lang])."""
    en, ar = [], []
    for v in values:
        e = a = None
        if isinstance(v, dict):
            common = _pairs(v.get("common"))
            primary = v.get("primary")
            e = common.get("en")
            a = common.get("ar")
            if primary and not e and not pd.Series([primary]).str.contains(_ARABIC).iloc[0]:
                e = primary
            if primary and not a and pd.Series([primary]).str.contains(_ARABIC).iloc[0]:
                a = primary
        en.append(e)
        ar.append(a)
    return pd.Series(en, index=values.index, dtype="string"), pd.Series(ar, index=values.index, dtype="string")


def _sources(values: pd.Series) -> pd.Series:
    out = []
    for v in values:
        names = (
            sorted({s.get("dataset") for s in v if isinstance(s, dict) and s.get("dataset")}) if v is not None else []
        )
        out.append(", ".join(names) or None)
    return pd.Series(out, index=values.index, dtype="string")


def transform(raw: pd.DataFrame, report: RunReport) -> pd.DataFrame:
    report.counts["raw_rows"] = n = len(raw)
    df = pd.DataFrame(index=raw.index)
    df["source_record_id"] = raw["id"].astype("string")
    # Building parts (Overture type building_part) point to their building; whole buildings have none.
    df["parent_building_id"] = raw["building_id"].astype("string") if "building_id" in raw else pd.NA
    df["name_en"], df["name_ar"] = _names(raw["names"]) if "names" in raw else (pd.NA, pd.NA)
    for col in ("name_en", "name_ar"):
        df[col] = clean_text_series(df[col])
    report.step("map_columns", "Took id, names, heights, floors, class and geometry from the Overture file.", n, n)

    before = len(df)
    geoms = shapely.from_wkb(raw["geometry"].to_numpy())
    bad_geom = pd.Series(shapely.is_empty(geoms) | ~shapely.is_valid(geoms), index=df.index)
    df = report.reject(
        df, bad_geom, "bad_geometry", "Footprint is empty or not a valid polygon.", "geometry", ["source_record_id"]
    )
    geoms = geoms[~bad_geom.to_numpy()]
    centroids = shapely.centroid(geoms)
    lon = shapely.get_x(centroids)
    lat = shapely.get_y(centroids)
    df["centroid_lon"], df["centroid_lat"] = lon.round(6), lat.round(6)
    # Area in square metres on a local equirectangular projection (accurate to well under 1% at building scale).
    scale = np.cos(np.radians(lat)) * M_PER_DEG_LON_AT_EQUATOR
    local = shapely.transform(
        geoms,
        lambda xy: np.column_stack([xy[:, 0], xy[:, 1] * M_PER_DEG_LAT]),
    )
    df["footprint_sqm"] = (shapely.area(local) * scale).round(1)
    df["geometry_wkb"] = shapely.to_wkb(geoms)
    report.step(
        "geometry",
        "Rejected empty or invalid footprints; computed each footprint's centroid and its area in square metres "
        "(local equirectangular projection).",
        before,
        len(df),
    )

    kept = raw.loc[df.index]
    height = pd.to_numeric(kept.get("height"), errors="coerce")
    floors = pd.to_numeric(kept.get("num_floors"), errors="coerce")
    df["height_m"] = height.round(2)
    df["num_floors"] = floors.astype("Int16")
    df["min_height_m"] = pd.to_numeric(kept.get("min_height"), errors="coerce").round(2)
    df["building_class"] = kept.get("class").astype("string") if "class" in kept else pd.NA
    df["subtype"] = kept.get("subtype").astype("string") if "subtype" in kept else pd.NA
    df["is_underground"] = kept.get("is_underground").astype("boolean") if "is_underground" in kept else pd.NA
    df["data_sources"] = _sources(kept["sources"]) if "sources" in kept else pd.NA

    flags = pd.Series(None, index=df.index, dtype="object")
    tall = height > MAX_PLAUSIBLE_HEIGHT_M
    many = floors > MAX_PLAUSIBLE_FLOORS
    nonpos = height <= 0
    for code, mask, field, message in (
        (
            "implausible_height",
            tall | nonpos,
            "height_m",
            f"Height is not above 0 or exceeds {MAX_PLAUSIBLE_HEIGHT_M:g} m.",
        ),
        ("implausible_floors", many, "num_floors", f"More than {MAX_PLAUSIBLE_FLOORS} floors."),
    ):
        mask = mask.fillna(False).astype(bool)
        flags = flags.where(~mask, flags.map(lambda r, c=code: f"{r},{c}" if isinstance(r, str) else c))
        report.issue(
            "warning",
            code,
            message + " Flagged; drawn as unknown height.",
            int(mask.sum()),
            field,
            sample_rows(df.assign(height_m=height, num_floors=floors), mask, ["source_record_id", field]),
        )
    usable_height = height.where(~(tall | nonpos).fillna(False))
    usable_floors = floors.where(~many.fillna(False) & (floors > 0))
    df["render_height_m"] = usable_height.fillna(usable_floors * FLOOR_HEIGHT_M).fillna(DEFAULT_HEIGHT_M).round(1)
    df["height_basis"] = np.where(
        usable_height.notna(), "published", np.where(usable_floors.notna(), "estimated_from_floors", "unknown")
    )
    df["outlier_reasons"] = flags.map(lambda r: r.split(",") if isinstance(r, str) else None)
    df["is_outlier"] = df["outlier_reasons"].notna()
    basis = df["height_basis"].value_counts().to_dict()
    report.step(
        "heights",
        f"Height for drawing: the published height when plausible; otherwise floors x {FLOOR_HEIGHT_M} m (an "
        f"estimate); otherwise {DEFAULT_HEIGHT_M} m, marked unknown. Each building records which basis was used.",
        len(df),
        len(df),
        counts={f"basis_{k}": int(v) for k, v in basis.items()},
        floor_height_m=FLOOR_HEIGHT_M,
        default_height_m=DEFAULT_HEIGHT_M,
    )
    for k, v in basis.items():
        report.counts[f"height_{k}"] = int(v)

    before = len(df)
    dup = df["source_record_id"].duplicated(keep="first")
    report.issue("warning", "duplicate_id", "The same Overture id appeared twice; first kept.", int(dup.sum()))
    df = df.loc[~dup]
    report.counts["duplicates_removed"] = int(dup.sum())
    report.step("deduplicate", "Kept one row per Overture id.", before, len(df))
    report.counts["stored_rows"] = len(df)
    report.counts["named_buildings"] = int(
        df["name_en"].notna().sum() + (df["name_en"].isna() & df["name_ar"].notna()).sum()
    )
    return df[list(OUTPUT_COLUMNS)].reset_index(drop=True)


PROFILE = {
    "categorical": ["height_basis", "building_class", "subtype"],
    "numeric": ["render_height_m", "height_m", "footprint_sqm"],
    "dates": [],
}
