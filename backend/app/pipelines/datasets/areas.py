"""DLD area lookup ("Lookup Dubai Community Areas" on Dubai Data) -> cleaned areas.

One row per DLD area id, with its English and Arabic names and Dubai Municipality
community number. It is the key that joins the DLD registers (which carry area_id
and area_name_en) to each other and to the community map.

Header layout: Dubai Data's file, as shown in the dataset's public data preview on
data.dubai (checked 2026-12-02): area_id, name_en, name_ar, municipality_number,
load_timestamp.
"""

from __future__ import annotations

import pandas as pd

from app.pipelines.framework import RunReport
from app.pipelines.normalize import area_key, clean_text_series, deduplicate, parse_whole_numbers, sample_rows
from app.pipelines.schema_map import ColumnSpec, resolve_headers

NAME = "areas"
VERSION = "areas-transform/1"

COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("area_id", ("area_id",), required=True),
    ColumnSpec("name_en", ("name_en",), required=True),
    ColumnSpec("name_ar", ("name_ar",)),
    ColumnSpec("municipality_number", ("municipality_number",)),
)
VARIANTS = {"dubai_data": {"area_id", "name_en", "name_ar", "municipality_number", "load_timestamp"}}
VARIANT_SOURCES = {"dubai_data": "dubai_data_dld"}
NO_NUMBER = {"0"}  # published for areas that have no community number

OUTPUT_COLUMNS = (
    "source_record_id",
    "area_id",
    "name_en",
    "name_ar",
    "name_key",
    "community_number",
    "municipality_number_raw",
)


def transform(raw: pd.DataFrame, report: RunReport) -> pd.DataFrame:
    report.counts["raw_rows"] = n = len(raw)
    res = resolve_headers(list(raw.columns), COLUMNS, VARIANTS)
    df = raw[list(res.mapping)].rename(columns=res.mapping)
    for col in [c.name for c in COLUMNS if c.name not in df]:
        df[col] = pd.Series(pd.NA, index=df.index, dtype="string")
    report.step(
        "map_columns",
        f"Matched {len(res.mapping)} columns ({res.variant}); set aside {len(res.unknown)} unrecognised columns.",
        n,
        len(df),
        variant=res.variant,
        mapping=res.mapping,
        unrecognised=res.unknown,
    )
    report.issue(
        "info", "unrecognised_columns", "Columns not used by this pipeline: " + ", ".join(res.unknown), len(res.unknown)
    )
    for col in df.columns:
        df[col] = clean_text_series(df[col])
    report.step("clean_text", "Normalised Unicode, quotes and spacing.", n, len(df))

    before = len(df)
    ids = parse_whole_numbers(df["area_id"], report, "area_id", min_value=1, df=df, sample_columns=["name_en"])
    bad = ids.isna()
    df = report.reject(
        df,
        bad,
        "missing_record_id",
        "Area id is missing or not a whole number from 1 to 2,147,483,647.",
        "area_id",
        ["area_id", "name_en"],
    )
    df["area_id"] = ids.reindex(df.index).astype("Int32")
    no_name = df["name_en"].isna()
    report.issue(
        "warning",
        "missing_name",
        "English area name is missing; the area cannot be matched by name.",
        int(no_name.sum()),
        "name_en",
        sample_rows(df, no_name, ["area_id", "name_ar"]),
    )
    report.step("parse_ids", "Parsed area ids as whole numbers; rejected rows without one.", before, len(df))

    before = len(df)
    df, dups = deduplicate(df, "area_id")
    report.issue(
        "warning", "exact_duplicate", "Identical rows appeared more than once; one copy kept.", dups.exact_duplicates
    )
    report.issue(
        "warning",
        "conflicting_duplicate",
        "Different rows shared an area id; the first was kept. Review these records.",
        dups.conflicting_keys,
        "area_id",
    )
    report.counts["duplicates_removed"] = dups.exact_duplicates + dups.conflicting_keys
    report.step("deduplicate", "Removed duplicates by area id.", before, len(df))

    df["municipality_number_raw"] = df["municipality_number"]
    placeholder = df["municipality_number"].isin(list(NO_NUMBER)).fillna(False).astype(bool)
    df["community_number"] = df["municipality_number"].mask(placeholder)
    report.issue(
        "info",
        "no_community_number",
        "Community number is published as 0 (no number given); left empty, the published value is kept in "
        "municipality_number_raw.",
        int(placeholder.sum()),
        "municipality_number",
    )
    df["name_key"] = df["name_en"].map(area_key).astype("string")
    report.step(
        "derive_keys",
        "Kept the community number unless it is published as 0, and added a name key (case, accent, punctuation "
        "and spacing removed) for matching area names in other files.",
        len(df),
        len(df),
    )
    df["source_record_id"] = df["area_id"].astype("string")
    report.counts["stored_rows"] = len(df)
    return df[list(OUTPUT_COLUMNS)].reset_index(drop=True)


PROFILE: dict[str, list[str]] = {"categorical": [], "numeric": [], "dates": []}
