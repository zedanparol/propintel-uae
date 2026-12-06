"""DLD valuation transactions -> cleaned valuation records.

These are DLD valuation records: the value recorded for a property in a DLD valuation
procedure (for example a valuation for a mortgage). They are NOT sale prices. They
must never be presented as sales, mixed into sales statistics, or used as sale prices
for model training.

Header variants are the DLD open-data portal's "valuations" CSV export (field keys
or display labels, as defined by the portal's own page scripts), and Dubai Data's file,
whose column names come from its public data preview (JSON keys, 2026-12-02) and are
assumed to match the CSV headers until a downloaded file confirms them.

Record ids are "<PROCEDURE_YEAR>-<PROCEDURE_NUMBER>" when both are present. Otherwise
the id is "sha1-<SHA-1 of the row's cleaned values>-<occurrence>", where the hash
covers every recognised column under its canonical name (so it does not depend on
the header style) and the occurrence number (0 for the first time those exact values
appear in the file) keeps ids unique and deterministic for a given file. Exactly: the
SHA-1 of the UTF-8 JSON object mapping each of the ten canonical column names to its
cleaned text (null when missing), keys sorted, separators "," and ":", non-ASCII kept.
Changing this recipe changes every hashed id, so bump VERSION if it changes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import numpy as np
import pandas as pd

from app.pipelines.framework import RunReport, SchemaError
from app.pipelines.normalize import (
    SQFT_PER_SQM,
    clean_text_series,
    collect_reasons,
    detect_date_format,
    parse_amount,
    parse_dates,
    parse_whole_numbers,
    robust_outliers,
    sample_rows,
    sqm_to_sqft,
)
from app.pipelines.schema_map import ColumnSpec, Resolution, resolve_headers

NAME = "valuations"
VERSION = "valuations-transform/2"

COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("valuation_date", ("INSTANCE_DATE", "Transaction Date"), required=True),
    ColumnSpec("area_name", ("AREA_EN", "Area", "area_name_en"), required=True),
    ColumnSpec("property_type", ("PROPERTY_TYPE_EN", "Property Type"), required=True),
    ColumnSpec("property_sub_type", ("PROP_SUB_TYPE_EN", "Property Sub Type", "property_sub_type_en")),
    ColumnSpec("procedure_year", ("PROCEDURE_YEAR", "Procedure Year")),
    ColumnSpec("procedure_number", ("PROCEDURE_NUMBER", "Procedure Number")),
    ColumnSpec("actual_worth_aed", ("ACTUAL_WORTH", "Amount")),
    ColumnSpec("property_total_value_aed", ("PROPERTY_TOTAL_VALUE", "Property Total Value")),
    ColumnSpec("procedure_area_sqm", ("PROCEDURE_AREA", "Transaction Size (sq.m)")),
    ColumnSpec("property_size_sqm", ("ACTUAL_AREA", "Property Size (sq.m)")),
    # Only in Dubai Data's register:
    ColumnSpec("area_id", ("area_id",)),
    ColumnSpec("procedure_name", ("procedure_name_en",)),
    ColumnSpec("row_status", ("row_status_code",)),
)

# Dubai Data's "Property Valuation Records" headers, as shown in its public data preview
# (checked 2026-12-02). Several equal a portal field key once lower-cased.
DUBAI_DATA = {
    "procedure_number",
    "procedure_year",
    "procedure_name_en",
    "instance_date",
    "area_id",
    "area_name_en",
    "property_type_en",
    "property_sub_type_en",
    "procedure_area",
    "actual_area",
    "actual_worth",
    "property_total_value",
    "row_status_code",
}
# The ten columns whose values make a hashed id (fixed: adding a column must not change ids).
HASH_FIELDS = (
    "valuation_date",
    "area_name",
    "property_type",
    "property_sub_type",
    "procedure_year",
    "procedure_number",
    "actual_worth_aed",
    "property_total_value_aed",
    "procedure_area_sqm",
    "property_size_sqm",
)

VARIANTS = {
    "dld_portal_field_keys": {a for c in COLUMNS for a in c.aliases if a.isupper()},
    "dld_portal_display_labels": {a for c in COLUMNS for a in c.aliases if not a.isupper() and a not in DUBAI_DATA},
    "dubai_data": DUBAI_DATA,
}
VARIANT_SOURCES = {
    "dld_portal_field_keys": "dld_valuations",
    "dld_portal_display_labels": "dld_valuations",
    "dubai_data": "dubai_data_dld",
}

# The file needs at least one of these columns, and every kept row needs at least one positive amount.
AMOUNTS = {"actual_worth_aed": "Amount (the valued amount)", "property_total_value_aed": "Property Total Value"}
SIZES = {"procedure_area_sqm": "Transaction Size (sq.m)", "property_size_sqm": "Property Size (sq.m)"}
# Columns of the valuations export that the DLD transactions (sales) export does not have.
VALUATION_ONLY = {
    "procedure_year": "Procedure Year",
    "procedure_number": "Procedure Number",
    "property_total_value_aed": "Property Total Value",
}

# Plausibility bounds (AED per sq ft) for flagging, never deleting, valuations of homes.
BOUNDS = {"Unit": {"value_per_sqft": (50, 30_000)}, "Villa": {"value_per_sqft": (50, 30_000)}}
SEGMENT = ["area_name", "property_type", "property_sub_type"]
ROBUST_THRESHOLD = 4.0
MIN_SEGMENT_SIZE = 20
MIN_LOG_SCALE = 0.05  # floor on a segment's spread (log units, about 5%) so identical values cannot hide an outlier
HASH_PREFIX = "sha1-"
_ID_FORMAT = "<procedure_year>-<procedure_number>; sha1-<40 hex digits>-<occurrence> when either is missing"


def _described(spec: ColumnSpec) -> str:
    return f"{spec.name} ({' or '.join(spec.aliases)})"


def _resolve(headers: list[str]) -> Resolution:
    """Match the file's headers, then check every requirement at once (including "at least one of the two
    amounts", which ColumnSpec cannot express) so a single message lists everything that is missing."""
    res = resolve_headers(headers, tuple(replace(c, required=False) for c in COLUMNS), VARIANTS)
    found = set(res.mapping.values())
    missing = [_described(c) for c in COLUMNS if c.required and c.name not in found]
    if not found & set(AMOUNTS):
        missing.append(" or ".join(_described(c) for c in COLUMNS if c.name in AMOUNTS) + ", at least one of the two")
    if missing:
        raise SchemaError(
            "The file is missing required columns: "
            + "; ".join(missing)
            + ". Found columns: "
            + ", ".join(headers[:40])
        )
    return res


def _parse_number(series: pd.Series) -> pd.Series:
    """parse_amount, except that infinities ("inf", "Infinity", or values too large for a number such as
    "1e400") are treated as unreadable and become missing instead of being kept as a real amount or size."""
    values = parse_amount(series)
    return values.where(np.isfinite(values))


def _row_digest(values: dict[str, object]) -> str:
    """SHA-1 of one row's cleaned values, keyed by canonical column name (not a security use)."""
    payload = {k: (None if pd.isna(v) else str(v)) for k, v in values.items()}
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()


def _record_ids(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Return (ids, hashed): procedure-based ids, or row-hash ids where year or number is missing."""
    ids = (df["procedure_year"] + "-" + df["procedure_number"]).astype("string")
    hashed = ids.isna()
    if hashed.any():
        cols = list(HASH_FIELDS)
        digests = pd.Series(
            [
                _row_digest(dict(zip(cols, values, strict=True)))
                for values in df.loc[hashed, cols].itertuples(index=False, name=None)
            ],
            index=df.index[hashed.to_numpy()],
            dtype="string",
        )
        occurrence = digests.groupby(digests).cumcount().astype("string")
        ids = ids.mask(hashed, HASH_PREFIX + digests + "-" + occurrence)
    return ids, hashed


def _report_unusable_numbers(
    df: pd.DataFrame, col: str, label: str, parsed: pd.Series, kind: str, report: RunReport
) -> None:
    """Report values that are not readable numbers, or are zero or negative; both are stored as missing."""
    num = parsed.loc[df.index]
    unreadable = df[col].notna() & num.isna()
    report.issue(
        "warning",
        f"unparseable_{kind}",
        f"{label} is not a readable number; treated as missing.",
        int(unreadable.sum()),
        col,
        sample_rows(df, unreadable, ["source_record_id", col]),
    )
    non_positive = num.notna() & (num <= 0)
    report.issue(
        "warning",
        f"non_positive_{kind}",
        f"{label} is zero or negative; treated as missing.",
        int(non_positive.sum()),
        col,
        sample_rows(df, non_positive, ["source_record_id", col]),
    )


def _split_duplicates(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Exact duplicates match on every value except the record id, so identical rows without a
    procedure number (which differ only in their occurrence number) still count as duplicates.
    Conflicting rows share a record id but differ in content; the first is kept."""
    content = [c for c in df.columns if c != "source_record_id"]
    exact = df.duplicated(subset=content, keep="first")
    conflicting = df.loc[~exact].duplicated(subset=["source_record_id"], keep="first")
    return exact, conflicting.reindex(df.index, fill_value=False)


def _far_from_segment(df: pd.DataFrame, values: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Robust outliers within (area, property type, sub-type), run separately for each property type
    so that small segments fall back to their own property type rather than to every type at once.
    Property types with fewer than MIN_SEGMENT_SIZE priced rows are not compared at all.

    `values` is the unrounded value per sq ft: a tiny value that rounds to 0.00 has no logarithm, so
    comparing the stored (rounded) value would let the most extreme low values through unflagged."""
    far = pd.Series(False, index=df.index)
    not_compared = pd.Series(False, index=df.index)
    priced = df.loc[values.notna()]
    for _, rows in priced.groupby("property_type", sort=True):
        if len(rows) < MIN_SEGMENT_SIZE:
            not_compared.loc[rows.index] = True
            continue
        far.loc[rows.index] = robust_outliers(
            values.loc[rows.index],
            rows[SEGMENT].astype("string"),
            threshold=ROBUST_THRESHOLD,
            min_group_size=MIN_SEGMENT_SIZE,
            min_log_scale=MIN_LOG_SCALE,
        )
    return far, not_compared


def transform(raw: pd.DataFrame, report: RunReport) -> pd.DataFrame:
    report.counts["raw_rows"] = n = len(raw)
    raw = raw.rename(columns=str)  # spreadsheets can have numeric headers (e.g. 2026); headers are matched as text
    res = _resolve(list(raw.columns))
    df = raw[list(res.mapping)].rename(columns=res.mapping)
    for col in [c.name for c in COLUMNS if c.name not in df]:  # absent columns stay empty
        df[col] = pd.Series(pd.NA, index=df.index, dtype="string")
    df = df[[c.name for c in COLUMNS]]
    report.step(
        "map_columns",
        f"Matched {len(res.mapping)} columns ({res.variant}); set aside {len(res.unknown)} unrecognised columns; "
        f"left {len(res.missing_optional)} absent optional columns empty.",
        n,
        len(df),
        variant=res.variant,
        mapping=res.mapping,
        unrecognised=res.unknown,
        missing_optional=res.missing_optional,
    )
    report.issue(
        "info", "unrecognised_columns", "Columns not used by this pipeline: " + ", ".join(res.unknown), len(res.unknown)
    )
    # Seven of the ten display labels are identical in the DLD transactions (sales) export, so a sales file
    # saved with display labels passes the required-column check. Warn when nothing valuation-only is present.
    if not set(res.mapping.values()) & set(VALUATION_ONLY):
        report.issue(
            "warning",
            "possibly_not_valuations_export",
            "The file has none of the valuation-only columns (" + ", ".join(VALUATION_ONLY.values()) + "). "
            "Without them it cannot be told apart from a DLD transactions (sales) export saved with display "
            "labels, so confirm this is a valuations export before loading it: sales must never be stored as "
            "valuations.",
            len(df),
        )

    for col in df.columns:
        df[col] = clean_text_series(df[col])
    empty = df.isna().all(axis=1)
    df = df.loc[~empty]
    # Whole numbers, checked and reported (never truncated): the year also forms the record id.
    year = parse_whole_numbers(
        df["procedure_year"], report, "procedure_year", min_value=1960, max_value=2100, label="Procedure Year", df=df
    )
    df["procedure_year"] = year.astype("Int64").astype("string")
    df["area_id"] = parse_whole_numbers(df["area_id"], report, "area_id", min_value=1, df=df)
    report.step(
        "clean_text",
        "Normalised Unicode, quotes and spacing; turned placeholder values into missing.",
        n,
        len(df),
        empty_rows_removed=int(empty.sum()),
    )
    if df.empty:  # fail loudly: an export with nothing in it should not pass as a successful load
        raise ValueError("The file has no data rows: it has only a header, or every row is empty.")

    ids, hashed = _record_ids(df)
    df.insert(0, "source_record_id", ids)
    report.issue(
        "warning",
        "id_from_row_hash",
        "Procedure year or procedure number is missing, so the record id is a SHA-1 hash of the row's cleaned "
        "values instead of the DLD procedure number. These rows cannot be traced back to a DLD procedure.",
        int(hashed.sum()),
        "source_record_id",
        sample_rows(df, hashed, ["source_record_id", "procedure_year", "procedure_number", "valuation_date"]),
    )
    report.step(
        "build_record_ids",
        "Built record ids from procedure year and number; where either was missing, used a SHA-1 hash of the "
        "row's cleaned values plus its occurrence number in the file.",
        len(df),
        len(df),
        id_format=_ID_FORMAT,
        hash="sha1",
        hashed_fields=list(HASH_FIELDS),
        from_procedure=int((~hashed).sum()),
        from_row_hash=int(hashed.sum()),
    )

    before = len(df)
    if df["valuation_date"].isna().all():
        raise ValueError(
            "Every row is missing the valuation date (column INSTANCE_DATE or Transaction Date), so no row can "
            "be dated and the date format cannot be checked."
        )
    try:
        fmt = detect_date_format(df["valuation_date"])
    except ValueError as exc:  # unreadable or ambiguous dates: fail the run and say which column
        raise ValueError(f"Valuation date column (INSTANCE_DATE or Transaction Date): {exc}") from exc
    dates = parse_dates(df["valuation_date"], fmt)
    df = report.reject(
        df,
        dates.isna(),
        "bad_date",
        "Valuation date (Transaction Date) is missing, is not a real date, or is not written in the date format "
        f"the rest of the file uses ({fmt}).",
        "valuation_date",
        ["source_record_id", "valuation_date"],
    )
    df["valuation_date"] = dates.loc[df.index]
    report.step(
        "parse_dates",
        f"Parsed valuation dates using the detected format {fmt}; removed rows without a readable date.",
        before,
        len(df),
        format=fmt,
    )

    before = len(df)
    df = report.reject(
        df,
        df["area_name"].isna(),
        "missing_area",
        "Area is missing, so the valuation cannot be placed in an area.",
        "area_name",
        ["source_record_id", "area_name", "property_type"],
    )
    df = report.reject(
        df,
        df["property_type"].isna(),
        "missing_property_type",
        "Property type is missing, so the valuation cannot be placed in a segment.",
        "property_type",
        ["source_record_id", "area_name", "property_type"],
    )
    report.step(
        "check_required_fields",
        "Removed rows without an area or a property type, which every valuation needs.",
        before,
        len(df),
    )

    before = len(df)
    parsed = {col: _parse_number(df[col]) for col in AMOUNTS}
    positive = {col: s.where(s > 0) for col, s in parsed.items()}
    df = report.reject(
        df,
        positive["actual_worth_aed"].isna() & positive["property_total_value_aed"].isna(),
        "no_usable_amount",
        "Neither Amount (the valued amount) nor Property Total Value is a positive number "
        "(both are missing, unreadable, zero or negative).",
        None,
        ["source_record_id", *AMOUNTS],
    )
    for col, label in AMOUNTS.items():
        _report_unusable_numbers(df, col, label, parsed[col], "amount", report)
        df[col] = positive[col].loc[df.index]
    report.step(
        "parse_amounts",
        "Parsed Amount (the valued amount) and Property Total Value as AED (DLD records are in AED; no currency "
        "conversion). Unreadable, zero or negative amounts became missing; rows with neither amount positive "
        "were removed.",
        before,
        len(df),
        currency="AED",
    )

    for col, label in SIZES.items():
        sizes = _parse_number(df[col])
        _report_unusable_numbers(df, col, label, sizes, "size", report)
        df[col] = sizes.where(sizes > 0)
        df[col.removesuffix("_sqm") + "_sqft"] = sqm_to_sqft(df[col]).round(2)
    report.step(
        "standardise_sizes",
        "Parsed transaction size and property size in square metres (unreadable, zero or negative sizes became "
        "missing) and converted each to square feet (x 10.7639).",
        len(df),
        len(df),
        sqft_per_sqm=SQFT_PER_SQM,
    )

    for col in ("property_type", "property_sub_type"):
        df[col] = df[col].str.title()
    report.step("normalise_categories", "Standardised property type and sub-type to title case.", len(df), len(df))

    before = len(df)
    exact, conflicting = _split_duplicates(df)
    dup_cols = ["source_record_id", "valuation_date", "area_name", *AMOUNTS]
    report.issue(
        "warning",
        "exact_duplicate",
        "Identical rows appeared more than once; one copy kept.",
        int(exact.sum()),
        None,
        sample_rows(df, exact, dup_cols),
    )
    report.issue(
        "warning",
        "conflicting_duplicate",
        "Different rows shared a procedure year and number; the first was kept. Review these records.",
        int(conflicting.sum()),
        "source_record_id",
        sample_rows(df, conflicting, dup_cols),
    )
    df = df.loc[~(exact | conflicting)]
    report.counts["duplicates_removed"] = int(exact.sum()) + int(conflicting.sum())
    report.step(
        "deduplicate",
        "Removed exact duplicate rows (compared on every value except the record id) and kept the first row "
        "for repeated procedure ids.",
        before,
        len(df),
        exact=int(exact.sum()),
        conflicting=int(conflicting.sum()),
    )

    by_transaction = df["actual_worth_aed"].gt(0) & df["procedure_area_sqft"].gt(0)
    by_property = ~by_transaction & df["property_total_value_aed"].gt(0) & df["property_size_sqft"].gt(0)
    per_transaction = df["actual_worth_aed"] / df["procedure_area_sqft"]
    per_property = df["property_total_value_aed"] / df["property_size_sqft"]
    unrounded = per_transaction.where(by_transaction, per_property.where(by_property))
    df["value_per_sqft"] = unrounded.round(2)
    df["value_basis"] = (
        pd.Series(pd.NA, index=df.index, dtype="string")
        .mask(by_transaction, "transaction_area")
        .mask(by_property, "property_area")
    )
    no_value = df["value_per_sqft"].isna()
    report.issue(
        "info",
        "no_value_per_sqft",
        "No value per sq ft: neither Amount with Transaction Size nor Property Total Value with Property Size "
        "is available as positive numbers.",
        int(no_value.sum()),
        "value_per_sqft",
        sample_rows(df, no_value, ["source_record_id", *AMOUNTS, *SIZES]),
    )
    report.step(
        "value_per_sqft",
        "Calculated value per sq ft as Amount / Transaction Size in sq ft where both are positive, otherwise "
        "Property Total Value / Property Size in sq ft where both are positive; the basis used is stored per row "
        "in value_basis. Rounded to 2 decimals.",
        len(df),
        len(df),
        formula="value_per_sqft = actual_worth_aed / procedure_area_sqft (value_basis transaction_area), else "
        "property_total_value_aed / property_size_sqft (value_basis property_area)",
        transaction_area=int(by_transaction.sum()),
        property_area=int(by_property.sum()),
        no_value=int(no_value.sum()),
    )

    flags: dict[str, pd.Series] = {}
    implausible = pd.Series(False, index=df.index)  # checked on the stored value, so a flag agrees with what is shown
    for ptype, b in BOUNDS.items():
        lo, hi = b["value_per_sqft"]
        is_t = df["property_type"].eq(ptype).fillna(False).astype(bool) & df["value_per_sqft"].notna()
        implausible |= is_t & ~df["value_per_sqft"].between(lo, hi)
    flags["implausible_value_per_sqft"] = implausible
    far, not_compared = _far_from_segment(df, unrounded)
    flags["value_per_sqft_far_from_segment"] = far
    df["outlier_reasons"] = collect_reasons(flags)
    df["is_outlier"] = df["outlier_reasons"].notna()

    ranges = "; ".join(f"{t}: AED {b['value_per_sqft'][0]:,} to {b['value_per_sqft'][1]:,}" for t, b in BOUNDS.items())
    messages = {
        "implausible_value_per_sqft": f"Value per sq ft is outside the plausible range for its property type "
        f"({ranges}). Kept for audit but excluded from statistics and model training.",
        "value_per_sqft_far_from_segment": f"Value per sq ft is more than {ROBUST_THRESHOLD:g} robust deviations "
        "(log scale) from the median of its area, property type and sub-type (or of its whole property type when "
        f"that segment has fewer than {MIN_SEGMENT_SIZE} rows with a value per sq ft). Kept for audit but excluded "
        "from statistics and model training.",
    }
    flag_cols = ["source_record_id", "area_name", "property_type", "property_sub_type", "value_per_sqft", "value_basis"]
    for code, mask in flags.items():
        report.issue(
            "warning", code, messages[code], int(mask.sum()), "value_per_sqft", sample_rows(df, mask, flag_cols)
        )
    types_not_compared = sorted(str(t) for t in df.loc[not_compared, "property_type"].unique())
    report.issue(
        "info",
        "value_per_sqft_not_compared",
        f"Fewer than {MIN_SEGMENT_SIZE} rows of this property type have a value per sq ft in the file, so these "
        f"rows were not compared with a segment median ({', '.join(types_not_compared)}).",
        int(not_compared.sum()),
        "value_per_sqft",
        sample_rows(df, not_compared, flag_cols),
    )
    report.counts["outliers_flagged"] = int(df["is_outlier"].sum())
    report.step(
        "flag_outliers",
        f"Flagged values per sq ft outside the plausible range ({ranges}), and values more than "
        f"{ROBUST_THRESHOLD:g} robust deviations from the median of their area, property type and sub-type "
        f"(log scale; segments under {MIN_SEGMENT_SIZE} rows are compared with their whole property type, and "
        f"property types under {MIN_SEGMENT_SIZE} priced rows are not compared). Flagged rows are kept for audit.",
        len(df),
        len(df),
        bounds=BOUNDS,
        robust_threshold=ROBUST_THRESHOLD,
        min_segment_size=MIN_SEGMENT_SIZE,
        min_log_scale=MIN_LOG_SCALE,
        segment=SEGMENT,
        types_not_compared=types_not_compared,
    )

    report.counts["stored_rows"] = len(df)
    report.counts["with_value_per_sqft"] = int(df["value_per_sqft"].notna().sum())
    df["area_id"] = df["area_id"].astype("Int32")
    df["procedure_year"] = pd.to_numeric(df["procedure_year"]).astype("Int16")
    return df.reset_index(drop=True)


PROFILE = {
    "categorical": ["property_type", "property_sub_type", "value_basis", "procedure_year"],
    "numeric": [
        "actual_worth_aed",
        "property_total_value_aed",
        "procedure_area_sqft",
        "property_size_sqft",
        "value_per_sqft",
    ],
    "dates": ["valuation_date"],
}
