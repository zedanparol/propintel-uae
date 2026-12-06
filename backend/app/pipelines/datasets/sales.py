"""DLD sale, mortgage and gift transactions -> cleaned transactions.

Header variants:
- the DLD open-data portal's CSV export: field keys (TRANS_VALUE) or display labels
  ("Amount"), as defined by the portal's own page scripts;
- Dubai Data's "Real Estate Transactions" register (snake_case, e.g. actual_worth),
  as shown in the dataset's public data preview on data.dubai (checked 2026-12-02).

The full register is millions of rows, so cleaning runs in two passes
(app.pipelines.engine): row-by-row cleaning per chunk here in `prepare`, then
duplicate removal and per-segment outlier checks over the whole file in `decide`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.pipelines.engine import Decisions, Parts, append_reason, dedupe_decision, robust_decision
from app.pipelines.framework import RunReport
from app.pipelines.normalize import (
    SQFT_PER_SQM,
    clean_text_series,
    detect_date_format,
    implausible_dates,
    parse_amount,
    parse_bedrooms_series,
    parse_dates,
    parse_whole_numbers,
    sample_rows,
    sqm_to_sqft,
)
from app.pipelines.schema_map import ColumnSpec, resolve_headers

NAME = "sales"
VERSION = "sales-transform/3"
EARLIEST_DATE = "1960-01-01"  # earlier dates in DLD files are placeholders

COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("source_record_id", ("TRANSACTION_NUMBER", "Transaction Number", "transaction_id"), required=True),
    ColumnSpec("transaction_date", ("INSTANCE_DATE", "Transaction Date"), required=True),
    ColumnSpec("trans_group", ("GROUP_EN", "Transaction Type", "trans_group_en"), required=True),
    ColumnSpec("procedure", ("PROCEDURE_EN", "Transaction sub type", "procedure_name_en")),
    ColumnSpec("registration_type", ("IS_OFFPLAN_EN", "Registration type", "reg_type_en")),
    ColumnSpec("is_freehold_raw", ("IS_FREE_HOLD_EN", "Is Free Hold?")),
    ColumnSpec("usage", ("USAGE_EN", "Usage", "property_usage_en")),
    ColumnSpec("area_name", ("AREA_EN", "Area", "area_name_en"), required=True),
    ColumnSpec("property_type", ("PROP_TYPE_EN", "Property Type", "property_type_en"), required=True),
    ColumnSpec("property_sub_type", ("PROP_SB_TYPE_EN", "Property Sub Type", "property_sub_type_en")),
    ColumnSpec("amount_aed", ("TRANS_VALUE", "Amount", "actual_worth"), required=True),
    ColumnSpec("procedure_area_sqm", ("PROCEDURE_AREA", "Transaction Size (sq.m)")),
    ColumnSpec("property_size_sqm", ("ACTUAL_AREA", "Property Size (sq.m)")),
    ColumnSpec("rooms_raw", ("ROOMS_EN", "Room(s)")),
    ColumnSpec("parking_raw", ("PARKING", "Parking", "has_parking")),
    ColumnSpec("nearest_metro", ("NEAREST_METRO_EN", "Nearest Metro")),
    ColumnSpec("nearest_mall", ("NEAREST_MALL_EN", "Nearest Mall")),
    ColumnSpec("nearest_landmark", ("NEAREST_LANDMARK_EN", "Nearest Landmark")),
    ColumnSpec("buyers_count", ("TOTAL_BUYER", "No. of Buyer")),
    ColumnSpec("sellers_count", ("TOTAL_SELLER", "No. of Seller")),
    ColumnSpec("master_project", ("MASTER_PROJECT_EN", "Master Project")),
    ColumnSpec("project_name", ("PROJECT_EN", "Project", "project_name_en")),
    # Only in Dubai Data's register:
    ColumnSpec("area_id", ("area_id",)),
    ColumnSpec("project_number", ("project_number",)),
    ColumnSpec("building_name", ("building_name_en",)),
    ColumnSpec("dld_price_per_sqm", ("meter_sale_price",)),
)

# Dubai Data's headers, as published. Several equal a portal field key once lower-cased
# (instance_date, procedure_area, rooms_en ...), so they need no alias of their own.
DUBAI_DATA = {
    "transaction_id",
    "instance_date",
    "trans_group_en",
    "procedure_name_en",
    "reg_type_en",
    "property_usage_en",
    "area_id",
    "area_name_en",
    "property_type_en",
    "property_sub_type_en",
    "actual_worth",
    "procedure_area",
    "meter_sale_price",
    "rooms_en",
    "has_parking",
    "nearest_metro_en",
    "nearest_mall_en",
    "nearest_landmark_en",
    "master_project_en",
    "project_number",
    "project_name_en",
    "building_name_en",
}
VARIANTS = {
    "dld_portal_field_keys": {a for c in COLUMNS for a in c.aliases if a.isupper()},
    "dld_portal_display_labels": {a for c in COLUMNS for a in c.aliases if not a.isupper() and a not in DUBAI_DATA},
    "dubai_data": DUBAI_DATA,
}
VARIANT_SOURCES = {
    "dld_portal_field_keys": "dld_sales",
    "dld_portal_display_labels": "dld_sales",
    "dubai_data": "dubai_data_dld",
}

# Plausibility bounds for flagging (never deleting) market sales of homes.
BOUNDS = {
    "Unit": {"size_sqft": (150, 40_000), "price_per_sqft": (100, 20_000)},
    "Villa": {"size_sqft": (500, 80_000), "price_per_sqft": (100, 20_000)},
}
# Prices are compared within area, type, sub-type, bedrooms AND year: the register spans
# decades, and a 2008 price is not an outlier just because 2025 prices are higher.
SEGMENT = ("area_name", "property_type", "property_sub_type", "bedrooms", "_year")
# Fallback groupings for thin segments, most specific first; never across years.
SEGMENT_LEVELS = (SEGMENT, ("property_type", "property_sub_type", "bedrooms", "_year"), ("property_type", "_year"))
ROBUST_THRESHOLD = 4.0
MIN_SEGMENT_SIZE = 20
DLD_PRICE_TOLERANCE = 0.01  # our AED per sq m vs the register's meter_sale_price

_GROUPS = {"sales": "Sales", "mortgages": "Mortgages", "mortgage": "Mortgages", "gifts": "Gifts", "gift": "Gifts"}
_REG = {
    "off-plan": "off_plan",
    "off plan": "off_plan",
    "off-plan properties": "off_plan",
    "offplan": "off_plan",
    "ready": "ready",
    "existing properties": "ready",
    "existing": "ready",
}
_FREEHOLD = {
    "free hold": True,
    "freehold": True,
    "yes": True,
    "non free hold": False,
    "non freehold": False,
    "no": False,
}
_KEPT = "kept but excluded from statistics and model training"

OUTPUT_TYPES: dict[str, str] = {
    "source_record_id": "string",
    "transaction_date": "datetime",
    "trans_group": "string",
    "procedure": "string",
    "registration_type": "string",
    "is_freehold": "bool",
    "usage": "string",
    "area_id": "int32",
    "area_name": "string",
    "master_project": "string",
    "project_number": "int32",
    "project_name": "string",
    "building_name": "string",
    "property_type": "string",
    "property_sub_type": "string",
    "rooms_raw": "string",
    "bedrooms": "int16",
    "procedure_area_sqm": "float",
    "property_size_sqm": "float",
    "size_sqm": "float",
    "size_sqft": "float",
    "amount_aed": "float",
    "price_per_sqft": "float",
    "dld_price_per_sqm": "float",
    "is_market_sale": "bool",
    "has_parking": "bool",
    "parking_raw": "string",
    "buyers_count": "int16",
    "sellers_count": "int16",
    "nearest_metro": "string",
    "nearest_mall": "string",
    "nearest_landmark": "string",
    "is_outlier": "bool",
    "outlier_reasons": "list",
}
OUTPUT_COLUMNS = tuple(OUTPUT_TYPES)
HELPER_TYPES = {"_flags": "string", "_year": "int16", "_robust": "bool"}


def _canon(series: pd.Series, table: dict) -> pd.Series:
    return series.str.lower().map(table)


# Largest accepted value per whole-number column (party counts are stored as small integers).
_WHOLE_MAX = {"buyers_count": 32_767, "sellers_count": 32_767, "area_id": 2**31 - 1, "project_number": 2**31 - 1}


def prepare(raw: pd.DataFrame, report: RunReport, ctx: dict[str, Any]) -> pd.DataFrame:
    """Row-by-row cleaning of one chunk (keeps the chunk's row labels)."""
    n = len(raw)
    report.add_count("raw_rows", n)
    if "res" not in ctx:
        ctx["res"] = res = resolve_headers(list(raw.columns), COLUMNS, VARIANTS)
        report.issue(
            "info",
            "unrecognised_columns",
            "Columns not used by this pipeline: " + ", ".join(res.unknown),
            len(res.unknown),
        )
    res = ctx["res"]
    df = raw[list(res.mapping)].rename(columns=res.mapping)
    report.step(
        "map_columns",
        f"Matched {len(res.mapping)} columns ({res.variant}); set aside {len(res.unknown)} unrecognised columns.",
        n,
        len(df),
        variant=res.variant,
        mapping=res.mapping,
        unrecognised=res.unknown,
        missing_optional=res.missing_optional,
    )

    for col in df.columns:
        df[col] = clean_text_series(df[col])
    empty = df.isna().all(axis=1)
    df = df.loc[~empty]
    report.step(
        "clean_text",
        "Normalised Unicode, quotes and spacing; turned placeholder values into missing.",
        n,
        len(df),
        counts={"empty_rows_removed": int(empty.sum())},
    )

    before = len(df)
    if ctx.get("date_format") is None and df["transaction_date"].notna().any():
        ctx["date_format"] = detect_date_format(df["transaction_date"])
    fmt = ctx.get("date_format")
    df["transaction_date"] = (
        parse_dates(df["transaction_date"], fmt)
        if fmt
        else pd.Series(pd.NaT, index=df.index, dtype="datetime64[us]")  # no dates seen yet: all rejected below
    )
    df = report.reject(
        df,
        df["transaction_date"].isna(),
        "bad_date",
        "Transaction date is missing or unreadable.",
        "transaction_date",
        ["source_record_id", "transaction_date"],
    )
    df = report.reject(
        df,
        implausible_dates(df["transaction_date"], EARLIEST_DATE),
        "implausible_date",
        f"Transaction date is before {EARLIEST_DATE} or in the future (a placeholder such as 1900-01-01).",
        "transaction_date",
        ["source_record_id", "transaction_date"],
    )
    report.step(
        "parse_dates",
        f"Parsed transaction dates using the detected format {fmt}; rejected dates before {EARLIEST_DATE} "
        "or after tomorrow.",
        before,
        len(df),
        format=fmt,
        earliest=EARLIEST_DATE,
    )

    before = len(df)
    df["amount_aed"] = parse_amount(df["amount_aed"])
    df = report.reject(
        df,
        df["amount_aed"].isna() | (df["amount_aed"] <= 0),
        "non_positive_amount",
        "Amount is missing, zero or negative.",
        "amount_aed",
        ["source_record_id", "amount_aed"],
    )
    report.step(
        "parse_amounts",
        "Parsed amounts as AED (DLD records are in AED; no currency conversion needed).",
        before,
        len(df),
        currency="AED",
    )

    for col in ("procedure_area_sqm", "property_size_sqm", "dld_price_per_sqm"):
        if col in df:
            df[col] = parse_amount(df[col])
    for col in ("buyers_count", "sellers_count", "area_id", "project_number"):
        if col in df:
            df[col] = parse_whole_numbers(
                df[col], report, col, max_value=_WHOLE_MAX[col], sample_columns=["source_record_id"], df=df
            )
    sizes = df.get("property_size_sqm", pd.Series(np.nan, index=df.index, dtype="float64"))
    if "procedure_area_sqm" in df:
        sizes = sizes.where(sizes > 0, df["procedure_area_sqm"])
    bad_size = sizes.notna() & (sizes <= 0)
    report.issue(
        "warning",
        "non_positive_size",
        "Property size is zero or negative; treated as missing.",
        int(bad_size.sum()),
        "property_size_sqm",
    )
    df["size_sqm"] = sizes.where(sizes > 0)
    df["size_sqft"] = sqm_to_sqft(df["size_sqm"]).round(2)
    report.step(
        "standardise_sizes",
        "Used property size (falling back to transaction size) and converted square metres to square feet (x 10.7639).",
        len(df),
        len(df),
        sqft_per_sqm=SQFT_PER_SQM,
    )

    if "dld_price_per_sqm" in df and "procedure_area_sqm" in df:
        ours = df["amount_aed"] / df["procedure_area_sqm"].where(df["procedure_area_sqm"] > 0)
        theirs = df["dld_price_per_sqm"].where(df["dld_price_per_sqm"] > 0)
        differs = (ours / theirs - 1).abs() > DLD_PRICE_TOLERANCE
        report.issue(
            "warning",
            "dld_price_per_sqm_differs",
            "The register's own price per sq m (meter_sale_price) differs by more than 1% from amount / "
            "transaction size; both are kept as published. Many such rows would point to a parsing problem.",
            int(differs.sum()),
            "dld_price_per_sqm",
            sample_rows(df, differs, ["source_record_id", "amount_aed", "procedure_area_sqm", "dld_price_per_sqm"]),
        )
        report.step(
            "check_dld_price_per_sqm",
            "Cross-checked the register's price per sq m against amount / transaction size (tolerance 1%).",
            len(df),
            len(df),
            tolerance=DLD_PRICE_TOLERANCE,
            counts={"compared": int((ours.notna() & theirs.notna()).sum()), "differing": int(differs.sum())},
        )

    df["trans_group"] = _canon(df["trans_group"], _GROUPS)
    for col, table, out, code, what in (
        ("registration_type", _REG, "registration_type", "unknown_registration_type", "Registration type"),
        ("is_freehold_raw", _FREEHOLD, "is_freehold", "unknown_freehold", "Freehold value"),
    ):
        if col not in df:
            df[out] = pd.NA
            continue
        raw_label = df[col]
        df[out] = _canon(raw_label, table)
        unknown = raw_label.notna() & df[out].isna()
        report.issue(
            "warning",
            code,
            f"{what} is not one of the known labels ({', '.join(sorted(set(table)))}); left empty.",
            int(unknown.sum()),
            col,
            sample_rows(df.assign(**{col: raw_label}), unknown, ["source_record_id", col]),
        )
    for col in ("property_type", "property_sub_type", "usage"):
        if col in df:
            df[col] = df[col].str.title()
    unknown_group = df["trans_group"].isna()
    report.issue(
        "warning",
        "unknown_transaction_type",
        "Transaction type is not Sales, Mortgages or Gifts.",
        int(unknown_group.sum()),
        "trans_group",
    )
    rooms = df["rooms_raw"] if "rooms_raw" in df else pd.Series(pd.NA, index=df.index, dtype="string")
    df["bedrooms"], room_flags = parse_bedrooms_series(rooms)
    report.issue(
        "info",
        "rooms_not_a_bedroom_count",
        "Room label is not a bedroom count (for example PENTHOUSE or Office); bedrooms left empty.",
        int((room_flags == "not_a_bedroom_count").sum()),
        "rooms_raw",
    )
    report.issue(
        "warning",
        "implausible_bedrooms",
        "Room label gives more than 20 bedrooms; bedrooms left empty.",
        int((room_flags == "implausible_bedrooms").sum()),
        "rooms_raw",
        sample_rows(df, room_flags == "implausible_bedrooms", ["source_record_id", "rooms_raw"]),
    )
    if "parking_raw" in df:
        # A missing parking value stays unknown; "0"/"no" means no parking; anything else (1, a bay code) means parking.
        no = df["parking_raw"].str.lower().isin(["0", "no", "n", "false"])
        df["has_parking"] = (~no).astype("boolean").where(df["parking_raw"].notna(), pd.NA)
    report.step(
        "normalise_categories",
        "Standardised transaction type, registration type, freehold, property type "
        "and usage; derived bedrooms (Studio = 0) from the room label.",
        len(df),
        len(df),
    )

    before = len(df)
    df = report.reject(
        df,
        df["source_record_id"].isna(),
        "missing_record_id",
        "Transaction number is missing, so the row cannot be identified or checked for duplicates.",
        "source_record_id",
        ["transaction_date", "area_name", "amount_aed"],
    )
    report.step(
        "require_record_id",
        "Rejected rows without a transaction number (duplicates are checked by it across the whole file).",
        before,
        len(df),
    )

    df["is_market_sale"] = df["trans_group"].eq("Sales").fillna(False).astype(bool)
    df["price_per_sqft"] = (df["amount_aed"] / df["size_sqft"]).where(df["size_sqft"] > 0).round(2)
    home = df["is_market_sale"] & df["property_type"].isin(list(BOUNDS))
    flags = pd.Series(None, index=df.index, dtype="object")
    for code, column in (("implausible_size", "size_sqft"), ("implausible_price_per_sqft", "price_per_sqft")):
        mask = pd.Series(False, index=df.index)
        for ptype, bounds in BOUNDS.items():
            lo, hi = bounds[column]
            mask |= home & df["property_type"].eq(ptype) & df[column].notna() & ~df[column].between(lo, hi)
        mask = mask.fillna(False).astype(bool)
        flags = append_reason(flags, mask.to_numpy(), code)
        report.issue(
            "warning",
            code,
            f"Flagged as suspicious ({code.replace('_', ' ')}); {_KEPT}.",
            int(mask.sum()),
            "price_per_sqft",
            sample_rows(df, mask, ["source_record_id", "area_name", "amount_aed", "size_sqft"]),
        )
    report.step(
        "flag_implausible_values",
        "Flagged market sales of units and villas whose size or price per sq ft is outside plausible bounds. "
        "Flagged rows are kept for audit.",
        len(df),
        len(df),
        bounds=BOUNDS,
    )
    df["_flags"] = flags
    df["_year"] = df["transaction_date"].dt.year.astype("Int16")
    df["_robust"] = (home & df["price_per_sqft"].notna()).fillna(False).astype(bool)
    return df


def decide(parts: Parts, report: RunReport, ctx: dict[str, Any]) -> Decisions:
    dup = dedupe_decision(
        parts,
        "source_record_id",
        report,
        key_label="transaction number",
        sample_columns=["transaction_date", "area_name", "amount_aed"],
    )
    flagged, not_judged = robust_decision(
        parts,
        value="price_per_sqft",
        levels=[list(level) for level in SEGMENT_LEVELS],
        eligible="_robust",
        exclude=np.concatenate([dup.drop, dup.conflicts]),
        threshold=ROBUST_THRESHOLD,
        min_group_size=MIN_SEGMENT_SIZE,
    )
    report.issue(
        "info",
        "price_not_compared",
        f"Market sales of units and villas whose segment had fewer than {MIN_SEGMENT_SIZE} comparable sales even at "
        "the broadest level (type and year), so no outlier check was possible; not flagged.",
        len(not_judged),
        "price_per_sqft",
    )
    code = "price_per_sqft_far_from_segment"
    report.issue(
        "warning",
        code,
        f"Flagged as suspicious ({code.replace('_', ' ')}); {_KEPT}.",
        len(flagged),
        "price_per_sqft",
        parts.sample(flagged, ["source_record_id", "area_name", "amount_aed", "size_sqft", "price_per_sqft"]),
    )
    report.step(
        "flag_outliers",
        f"Flagged market sales of units and villas whose price per sq ft is more than {ROBUST_THRESHOLD:g} robust "
        "deviations from the median of their segment (log scale). A sale is compared within area, type, sub-type, "
        "bedrooms and year; if that segment has fewer than "
        f"{MIN_SEGMENT_SIZE} sales, within type, sub-type, bedrooms and year; then within type and year. Sales no "
        "level can judge are not flagged. Flagged rows are kept for audit.",
        None,
        None,
        robust_threshold=ROBUST_THRESHOLD,
        min_segment_size=MIN_SEGMENT_SIZE,
        levels=[[c.lstrip("_").replace("year", "transaction year") for c in level] for level in SEGMENT_LEVELS],
        flagged=len(flagged),
        not_judged=len(not_judged),
    )
    return Decisions(
        drop=dup.drop,
        reasons={code: flagged, "conflicting_duplicate": dup.conflicts},
        id_suffix=dup.suffix,
    )


def finish_part(part: pd.DataFrame, report: RunReport, ctx: dict[str, Any]) -> None:
    report.add_count("market_sales", int(part["is_market_sale"].fillna(False).astype(bool).sum()))


PROFILE = {
    "categorical": [
        "trans_group",
        "procedure",
        "registration_type",
        "usage",
        "property_type",
        "property_sub_type",
        "rooms_raw",
        "bedrooms",
        "is_freehold",
    ],
    "numeric": ["amount_aed", "size_sqft", "price_per_sqft"],
    "dates": ["transaction_date"],
}
