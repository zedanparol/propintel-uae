"""DLD rental contract registrations (Ejari) -> cleaned rental contracts.

Header variants:
- the DLD open-data portal's "rents" CSV export (field keys or display labels, as
  defined by the portal's own page scripts);
- Dubai Data's "Rent Contracts" register (snake_case), as shown in the dataset's
  public data preview on data.dubai (checked 2026-12-02).

Record ids:
- Dubai Data's register has the Ejari contract number and a line number, so a row's
  id is "<contract_id>/<line_number>" (just the contract number when the line is
  missing), and repeated ids are de-duplicated like any other register.
- The portal export has no contract number, so each row's id is built from its own
  values: the SHA-1 of the cleaned values of ID_FIELDS in that order (missing values
  as empty text, joined with "|"; a backslash or "|" inside a value is escaped with
  a backslash), plus "#n" numbering identical rows in file order. Identical rows are
  kept, because two separate contracts can have identical details. Overlap between
  files is left to the database loader (planned), not resolved here.

The full register is millions of rows, so cleaning runs in two passes
(app.pipelines.engine): row-by-row cleaning per chunk in `prepare`, then numbering,
duplicate removal and per-segment outlier checks over the whole file in `decide`.
"""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pandas as pd

from app.pipelines.engine import Decisions, Parts, append_reason, dedupe_decision, robust_decision
from app.pipelines.framework import RunReport, SchemaError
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

NAME = "rents"
VERSION = "rents-transform/2"

COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("registration_date", ("REGISTRATION_DATE", "Registration Date")),
    ColumnSpec("start_date", ("START_DATE", "Start Date", "contract_start_date"), required=True),
    ColumnSpec("end_date", ("END_DATE", "End Date", "contract_end_date")),
    ColumnSpec("version", ("VERSION_EN", "Version", "contract_reg_type_en")),
    ColumnSpec("area_name", ("AREA_EN", "Area", "area_name_en"), required=True),
    ColumnSpec("contract_amount", ("CONTRACT_AMOUNT", "Contract Amount")),
    ColumnSpec("annual_amount", ("ANNUAL_AMOUNT", "Annual Amount")),
    ColumnSpec("is_freehold_raw", ("IS_FREE_HOLD_EN", "Is Free Hold?", "is_free_hold")),
    ColumnSpec("size_sqm", ("ACTUAL_AREA", "Property Size (sq.m)")),
    ColumnSpec("property_type", ("PROP_TYPE_EN", "Property Type", "ejari_bus_property_type_en"), required=True),
    ColumnSpec("property_sub_type", ("PROP_SUB_TYPE_EN", "Property Sub Type", "ejari_property_type_en")),
    ColumnSpec("rooms_raw", ("ROOMS", "Number of Rooms", "ejari_property_sub_type_en")),
    ColumnSpec("usage", ("USAGE_EN", "Usage", "property_usage_en")),
    ColumnSpec("nearest_metro", ("NEAREST_METRO_EN", "Nearest Metro")),
    ColumnSpec("nearest_mall", ("NEAREST_MALL_EN", "Nearest Mall")),
    ColumnSpec("nearest_landmark", ("NEAREST_LANDMARK_EN", "Nearest Landmark")),
    ColumnSpec("parking_raw", ("PARKING", "Parking")),
    ColumnSpec("units_count", ("TOTAL_PROPERTIES", "No of Units", "no_of_prop")),
    ColumnSpec("master_project", ("MASTER_PROJECT_EN", "Master Project")),
    ColumnSpec("project_name", ("PROJECT_EN", "Project", "project_name_en")),
    # Only in Dubai Data's register:
    ColumnSpec("contract_id", ("contract_id",)),
    ColumnSpec("line_number", ("line_number",)),
    ColumnSpec("area_id", ("area_id",)),
    ColumnSpec("project_number", ("project_number",)),
    ColumnSpec("tenant_type", ("tenant_type_en",)),
)

DUBAI_DATA = {
    "contract_id",
    "line_number",
    "contract_reg_type_en",
    "contract_start_date",
    "contract_end_date",
    "contract_amount",
    "annual_amount",
    "no_of_prop",
    "actual_area",
    "ejari_bus_property_type_en",
    "ejari_property_type_en",
    "ejari_property_sub_type_en",
    "property_usage_en",
    "is_free_hold",
    "tenant_type_en",
    "area_id",
    "area_name_en",
    "project_number",
    "project_name_en",
    "master_project_en",
    "nearest_landmark_en",
    "nearest_metro_en",
    "nearest_mall_en",
}
VARIANTS = {
    "dld_portal_field_keys": {a for c in COLUMNS for a in c.aliases if a.isupper()},
    "dld_portal_display_labels": {a for c in COLUMNS for a in c.aliases if not a.isupper() and a not in DUBAI_DATA},
    "dubai_data": DUBAI_DATA,
}
VARIANT_SOURCES = {
    "dld_portal_field_keys": "dld_rents",
    "dld_portal_display_labels": "dld_rents",
    "dubai_data": "dubai_data_dld",
}

# Portal record ids hash these columns in this order. Written out on purpose rather than derived from COLUMNS, so
# that adding a column later does not silently change every id. Changing it changes every id (bump VERSION if so).
ID_FIELDS = (
    "registration_date",
    "start_date",
    "end_date",
    "version",
    "area_name",
    "contract_amount",
    "annual_amount",
    "is_freehold_raw",
    "size_sqm",
    "property_type",
    "property_sub_type",
    "rooms_raw",
    "usage",
    "nearest_metro",
    "nearest_mall",
    "nearest_landmark",
    "parking_raw",
    "units_count",
    "master_project",
    "project_name",
)
AMOUNT_COLUMNS = ("annual_amount", "contract_amount")  # at least one must be in the file
DATE_COLUMNS = ("registration_date", "start_date", "end_date")
# The portal's display labels (or the only header name), used in messages.
_LABELS = {c.name: (c.aliases[1] if len(c.aliases) > 1 else c.aliases[0]) for c in COLUMNS}

DAYS_PER_YEAR = 365
MIN_CONTRACT_DAYS = 28  # shorter contracts are not annualised
MAX_UNITS = 100_000  # sanity cap on the number of units in one contract

# Plausibility bounds for flagging (never deleting) residential single-unit rents, in AED per year.
RESIDENTIAL_USAGE = "Residential"
ANNUAL_RENT_BOUNDS = (5_000, 5_000_000)
RENT_PER_SQFT_BOUNDS = (5, 1_000)
ROBUST_THRESHOLD = 4.0
MIN_SEGMENT_SIZE = 20
# Rents are compared within area, type, sub type, bedrooms AND the contract's start year: the
# register spans many years, and a 2012 rent is not an outlier just because 2025 rents are higher.
SEGMENT = ("area_name", "property_type", "property_sub_type", "bedrooms", "_year")
# Fallback groupings for thin segments, most specific first; never across years.
SEGMENT_LEVELS = (SEGMENT, ("property_type", "property_sub_type", "bedrooms", "_year"), ("property_type", "_year"))
EARLIEST_DATE = "1960-01-01"  # earlier dates in DLD files are placeholders
MAX_DAYS_AHEAD = 366  # a contract may be registered up to a year before it starts
MAX_END_DAYS_AHEAD = 366 * 31  # end (or registration) dates more than ~30 years ahead are placeholders

_VERSIONS = {"new": "new", "renew": "renew"}
_FREEHOLD = {
    "free hold": True,
    "freehold": True,
    "yes": True,
    "1": True,  # Dubai Data's is_free_hold flag
    "non free hold": False,
    "non freehold": False,
    "no": False,
    "0": False,
}

_KEPT = "Kept but flagged as suspicious and excluded from statistics."
_PSF_SAMPLE = ["source_record_id", "area_name", "property_sub_type", "annual_amount_aed", "size_sqft", "rent_per_sqft"]
# Outlier reason code -> (severity, field, message, sample columns).
_FLAGS: dict[str, tuple[str, str, str, list[str]]] = {
    "end_before_start": (
        "warning",
        "end_date",
        f"End date is before the start date, so the contract length is unknown. {_KEPT}",
        ["source_record_id", "start_date", "end_date", "annual_amount_aed"],
    ),
    "multi_unit_contract": (
        "info",
        "units_count",
        "Contract covers more than one unit, so its rent is not one unit's rent. Kept but flagged, so per-unit "
        "statistics exclude it.",
        ["source_record_id", "area_name", "units_count", "annual_amount_aed"],
    ),
    "implausible_annual_rent": (
        "warning",
        "annual_amount_aed",
        f"Annual rent for a residential single unit is outside AED {ANNUAL_RENT_BOUNDS[0]:,} to "
        f"{ANNUAL_RENT_BOUNDS[1]:,}. {_KEPT}",
        ["source_record_id", "area_name", "property_sub_type", "rooms_raw", "annual_amount_aed"],
    ),
    "implausible_rent_per_sqft": (
        "warning",
        "rent_per_sqft",
        f"Residential rent per sq ft per year is outside AED {RENT_PER_SQFT_BOUNDS[0]:,} to "
        f"{RENT_PER_SQFT_BOUNDS[1]:,}. {_KEPT}",
        _PSF_SAMPLE,
    ),
    "rent_per_sqft_far_from_segment": (
        "warning",
        "rent_per_sqft",
        f"Rent per sq ft is more than {ROBUST_THRESHOLD:g} robust deviations from the median of its segment "
        f"(area, property type, sub type, bedrooms and start year; log scale). {_KEPT}",
        _PSF_SAMPLE,
    ),
}

OUTPUT_TYPES: dict[str, str] = {
    "source_record_id": "string",
    "contract_id": "string",
    "line_number": "int32",
    "registration_date": "datetime",
    "start_date": "datetime",
    "end_date": "datetime",
    "contract_days": "int32",
    "version": "string",
    "tenant_type": "string",
    "area_id": "int32",
    "area_name": "string",
    "master_project": "string",
    "project_number": "int32",
    "project_name": "string",
    "usage": "string",
    "property_type": "string",
    "property_sub_type": "string",
    "rooms_raw": "string",
    "bedrooms": "int16",
    "size_sqm": "float",
    "size_sqft": "float",
    "units_count": "int32",
    "is_multi_unit": "bool",
    "contract_amount_aed": "float",
    "annual_amount_aed": "float",
    "annualised": "bool",
    "rent_per_sqft": "float",
    "is_freehold": "bool",
    "parking_raw": "string",
    "nearest_metro": "string",
    "nearest_mall": "string",
    "nearest_landmark": "string",
    "is_outlier": "bool",
    "outlier_reasons": "list",
}
OUTPUT_COLUMNS = list(OUTPUT_TYPES)
HELPER_TYPES = {"_flags": "string", "_digest": "string", "_year": "int16", "_robust": "bool"}


def _digests(df: pd.DataFrame) -> pd.Series:
    """SHA-1 of each row's cleaned ID_FIELDS (recipe in the module docstring)."""
    parts = [
        df[col].fillna("").str.replace("\\", "\\\\", regex=False).str.replace("|", "\\|", regex=False)
        for col in ID_FIELDS
    ]
    joined = parts[0].str.cat(parts[1:], sep="|")
    return pd.Series(
        [hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest() for text in joined],
        index=df.index,
        dtype="string",
    )


def _parse_date_column(
    df: pd.DataFrame, col: str, absent: bool, report: RunReport, ctx: dict[str, Any]
) -> tuple[pd.Series, str | None]:
    """Parse one date column with its own format, detected once per file; values that do not fit it become
    missing. A column with no values at all is allowed and stays empty."""
    label = _LABELS[col]
    formats: dict[str, str | None] = ctx.setdefault("formats", {})
    if formats.get(col) is None and df[col].notna().any():
        try:
            formats[col] = detect_date_format(df[col])
        except ValueError as exc:  # unreadable or ambiguous: fail the run and say which column
            raise ValueError(f"{label} column: {exc}") from exc
    if formats.get(col) is None:
        # Reported once for the whole file in decide(): a later chunk may still have values.
        ctx.setdefault("absent_dates", set()).update([col] if absent else [])
        formats.setdefault(col, None)
        return pd.Series(pd.NaT, index=df.index, dtype="datetime64[us]"), None
    return parse_dates(df[col], formats[col]), formats[col]


def _parse_number_column(df: pd.DataFrame, col: str, report: RunReport) -> pd.Series:
    """parse_amount, reporting text that is not a number (it becomes missing) with example rows. Text such as
    "inf" or "1e400" parses as infinity, which is not a usable number either, so it is treated the same way."""
    parsed = parse_amount(df[col])
    parsed = parsed.where(np.isfinite(parsed))
    bad = df[col].notna() & parsed.isna()
    report.issue(
        "warning",
        "unreadable_number",
        f"{_LABELS[col]} is not a number; treated as missing.",
        int(bad.sum()),
        col,
        sample_rows(df, bad, ["source_record_id", col]),
    )
    return parsed


def _canonical(df: pd.DataFrame, col: str, table: dict, code: str, message: str, report: RunReport) -> pd.Series:
    """Map labels to canonical values (case-insensitive); unknown labels become missing and are reported."""
    canon = df[col].str.lower().map(table)
    unknown = df[col].notna() & canon.isna()
    report.issue("warning", code, message, int(unknown.sum()), col, sample_rows(df, unknown, ["source_record_id", col]))
    return canon


def _ends_before_start(df: pd.DataFrame) -> pd.Series:
    """Compared on calendar dates: a time of day, if the export has one, must not make a contract that starts and
    ends on the same day look as if it ends first."""
    return (df["end_date"].dt.normalize() < df["start_date"].dt.normalize()).fillna(False).astype(bool)


def _kept(values: pd.Series, df: pd.DataFrame) -> pd.Series:
    """Values computed before a rejection, restricted to the rows that survived it. Assigning the full Series
    instead would bring every rejected row back when all rows were rejected: pandas re-indexes a frame with no
    rows to match a Series assigned to it."""
    return values.reindex(df.index)


def _whole_ids(df: pd.DataFrame, col: str, report: RunReport) -> pd.Series:
    return parse_whole_numbers(df[col], report, col, label=_LABELS[col], sample_columns=["source_record_id"], df=df)


def _resolve(raw: pd.DataFrame, report: RunReport, ctx: dict[str, Any]) -> None:
    res = resolve_headers(list(raw.columns), COLUMNS, VARIANTS)
    if not set(res.mapping.values()) & set(AMOUNT_COLUMNS):
        raise SchemaError(
            "The file is missing required columns: annual_amount or contract_amount (at least one of the Annual "
            "Amount and Contract Amount columns is needed). Found columns: " + ", ".join(list(raw.columns)[:40])
        )
    ctx["res"] = res
    ctx["id_mode"] = "contract" if "contract_id" in res.mapping.values() else "hash"
    report.issue(
        "info", "unrecognised_columns", "Columns not used by this pipeline: " + ", ".join(res.unknown), len(res.unknown)
    )


def prepare(raw: pd.DataFrame, report: RunReport, ctx: dict[str, Any]) -> pd.DataFrame:
    """Row-by-row cleaning of one chunk (keeps the chunk's row labels)."""
    n = len(raw)
    report.add_count("raw_rows", n)
    if "res" not in ctx:
        _resolve(raw, report, ctx)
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
    absent = [c.name for c in COLUMNS if c.name not in df]
    for col in absent:  # absent columns are kept empty, so every output has the same columns
        df[col] = pd.Series(pd.NA, index=df.index, dtype="string")
    report.step(
        "clean_text",
        "Normalised Unicode, quotes and spacing; turned placeholder values into missing; removed empty rows.",
        n,
        len(df),
        counts={"empty_rows_removed": int(empty.sum())},
        absent_columns_left_empty=res.missing_optional,
    )

    before = len(df)
    if ctx["id_mode"] == "contract":
        df.insert(0, "source_record_id", df["contract_id"])
        line = _whole_ids(df, "line_number", report)
        df["line_number"] = line
        no_line = line.isna() & df["contract_id"].notna()
        report.issue(
            "warning",
            "missing_line_number",
            "Line number is missing or unreadable, so the id is the contract number followed by /?; several such "
            "lines of one contract are kept, numbered #2, #3 ... and flagged as conflicting.",
            int(no_line.sum()),
            "line_number",
            sample_rows(df, no_line, ["contract_id", "line_number"]),
        )
        ids = df["contract_id"] + "/" + line.astype("Int64").astype("string").fillna("?")
        df["source_record_id"] = ids.astype("string")
        df = report.reject(
            df,
            df["contract_id"].isna(),
            "missing_record_id",
            "Contract number is missing, so the row cannot be identified or checked for duplicates.",
            "contract_id",
            ["start_date", "area_name", "annual_amount"],
        )
        report.step(
            "assign_record_ids",
            "Each row's id is its Ejari contract number and line number (contract_id/line_number); rows without a "
            "contract number were rejected. Repeated ids are checked across the whole file.",
            before,
            len(df),
            id_format="<contract_id>/<line_number> (or <contract_id>/? when the line number is missing)",
        )
    else:
        digests = _digests(df)
        df.insert(0, "source_record_id", digests)
        df["_digest"] = digests
        report.step(
            "assign_record_ids",
            "The export has no contract number, so each row's id is the SHA-1 of its cleaned values in a fixed "
            "column order, plus #n numbering identical rows in file order (numbered across the whole file). "
            "Identical rows are kept.",
            len(df),
            len(df),
            hash="sha1",
            fields=list(ID_FIELDS),
            separator="|",
            missing_values_as="empty text",
            escaping="a backslash before each backslash or | inside a value",
        )

    before = len(df)
    parsed: dict[str, pd.Series] = {}
    formats: dict[str, str | None] = {}
    for col in DATE_COLUMNS:
        parsed[col], formats[col] = _parse_date_column(df, col, col in absent, report, ctx)
    for col in ("registration_date", "end_date"):
        bad = df[col].notna() & parsed[col].isna()
        report.issue(
            "warning",
            "unreadable_date",
            f"{_LABELS[col]} is not a valid date in the format used by the rest of the column "
            f"({formats[col]}); left empty.",
            int(bad.sum()),
            col,
            sample_rows(df, bad, ["source_record_id", col]),
        )
    df = report.reject(
        df,
        parsed["start_date"].isna(),
        "bad_date",
        "Start date is missing or not a valid date, so the contract cannot be placed in time.",
        "start_date",
        ["source_record_id", "start_date", "area_name"],
    )
    df = report.reject(
        df,
        implausible_dates(_kept(parsed["start_date"], df), EARLIEST_DATE, latest_days_ahead=MAX_DAYS_AHEAD),
        "implausible_date",
        f"Start date is before {EARLIEST_DATE} or more than {MAX_DAYS_AHEAD} days in the future (a placeholder such "
        "as 1900-01-01 or 2099-01-01).",
        "start_date",
        ["source_record_id", "start_date", "area_name"],
    )
    for col in DATE_COLUMNS:
        df[col] = _kept(parsed[col], df)
    for col in ("registration_date", "end_date"):
        odd = implausible_dates(df[col], EARLIEST_DATE, latest_days_ahead=MAX_END_DAYS_AHEAD)
        report.issue(
            "warning",
            "implausible_date",
            f"{_LABELS[col]} is before {EARLIEST_DATE} or implausibly far in the future; left empty.",
            int(odd.sum()),
            col,
            sample_rows(df, odd, ["source_record_id", col]),
        )
        df[col] = df[col].where(~odd)
    report.step(
        "parse_dates",
        "Parsed registration, start and end dates, detecting each column's format separately; rejected rows "
        f"without a valid start date or with one before {EARLIEST_DATE} or over {MAX_DAYS_AHEAD} days ahead.",
        before,
        len(df),
        formats=formats,
    )

    end_before = _ends_before_start(df)
    days = (df["end_date"].dt.normalize() - df["start_date"].dt.normalize()).dt.days + 1
    df["contract_days"] = days.where(~end_before).astype("Int32")
    report.step(
        "contract_length",
        "Counted calendar days from the start date to the end date, both included (1 Jan to 31 Dec is 365 days; "
        "any time of day is ignored); left empty when the end date is missing or before the start date.",
        len(df),
        len(df),
        formula="contract_days = end_date - start_date + 1",
        counts={"end_before_start": int(end_before.sum())},
    )

    before = len(df)
    annual = _parse_number_column(df, "annual_amount", report)
    contract = _parse_number_column(df, "contract_amount", report)
    df = report.reject(
        df,
        ~(annual > 0) & ~(contract > 0),
        "non_positive_amount",
        "Neither Annual Amount nor Contract Amount is a positive number, so the row has no usable rent.",
        "annual_amount",
        ["source_record_id", "annual_amount", "contract_amount"],
    )
    df["annual_amount"] = _kept(annual, df)
    df["contract_amount"] = _kept(contract, df)
    bad_contract = df["contract_amount"] <= 0
    report.issue(
        "warning",
        "non_positive_contract_amount",
        "Contract Amount is zero or negative; treated as missing (Annual Amount is used).",
        int(bad_contract.sum()),
        "contract_amount",
        sample_rows(df, bad_contract, ["source_record_id", "annual_amount", "contract_amount"]),
    )
    df["contract_amount"] = df["contract_amount"].where(~bad_contract)
    report.step(
        "parse_amounts",
        "Parsed Annual Amount and Contract Amount as AED (DLD records are in AED; no currency conversion needed); "
        "rejected rows where neither is a positive number.",
        before,
        len(df),
        currency="AED",
    )

    before = len(df)
    reported = df["annual_amount"] > 0
    contract_days = df["contract_days"].astype("float64")
    can_annualise = ~reported & df["contract_amount"].notna() & (contract_days >= MIN_CONTRACT_DAYS)
    yearly = (df["contract_amount"] * DAYS_PER_YEAR / contract_days).round(2)
    df["annual_amount_aed"] = df["annual_amount"].where(reported, yearly.where(can_annualise))
    df["annualised"] = can_annualise.fillna(False).astype(bool)
    df = report.reject(
        df,
        df["annual_amount_aed"].isna(),
        "cannot_annualise",
        f"Annual Amount is missing, zero or negative, and Contract Amount cannot be annualised because the contract "
        f"is shorter than {MIN_CONTRACT_DAYS} days or its end date is missing, unreadable or before the start date.",
        "annual_amount_aed",
        ["source_record_id", "annual_amount", "contract_amount", "start_date", "end_date", "contract_days"],
    )
    n_annualised = int(df["annualised"].sum())
    report.add_count("annualised_rows", n_annualised)
    report.issue(
        "info",
        "annualised_from_contract_amount",
        f"Annual Amount was missing, zero or negative, so the annual rent was calculated as Contract Amount x "
        f"{DAYS_PER_YEAR} / contract days.",
        n_annualised,
        "annual_amount_aed",
        sample_rows(
            df, df["annualised"], ["source_record_id", "contract_amount", "contract_days", "annual_amount_aed"]
        ),
    )
    report.step(
        "annualise_amounts",
        f"Used Annual Amount when it is positive. Otherwise annualised Contract Amount as contract amount x "
        f"{DAYS_PER_YEAR} / contract days (rounded to 2 decimals), for contracts of at least {MIN_CONTRACT_DAYS} "
        f"days; rejected the rest.",
        before,
        len(df),
        formula=f"annual_amount_aed = contract_amount_aed * {DAYS_PER_YEAR} / contract_days",
        min_contract_days=MIN_CONTRACT_DAYS,
        counts={"annualised_rows": n_annualised},
    )

    size = _parse_number_column(df, "size_sqm", report)
    bad_size = size <= 0
    report.issue(
        "warning",
        "non_positive_size",
        "Property size is zero or negative; treated as missing.",
        int(bad_size.sum()),
        "size_sqm",
        sample_rows(df, bad_size, ["source_record_id", "size_sqm"]),
    )
    df["size_sqm"] = size.where(size > 0)
    df["size_sqft"] = sqm_to_sqft(df["size_sqm"]).round(2)
    report.step(
        "standardise_sizes",
        "Parsed property size in square metres and converted it to square feet (x 10.7639).",
        len(df),
        len(df),
        sqft_per_sqm=SQFT_PER_SQM,
    )

    units = _parse_number_column(df, "units_count", report)
    bad_units = units.notna() & ((units < 1) | (units % 1 != 0) | (units > MAX_UNITS))
    report.issue(
        "warning",
        "implausible_units_count",
        f"Number of units is not a whole number from 1 to {MAX_UNITS:,}; left empty. A stated count above one "
        "still marks the contract as multi-unit.",
        int(bad_units.sum()),
        "units_count",
        sample_rows(df, bad_units, ["source_record_id", "units_count"]),
    )
    df["units_count"] = units.where(~bad_units).astype("Int32")
    # Decided on the stated count: a count above one that is not plausible (2.5, 150000) is left empty above, but
    # it still shows that the contract is not for a single unit.
    df["is_multi_unit"] = units.gt(1).fillna(False).astype(bool)
    assumed_single = df["units_count"].isna() & ~df["is_multi_unit"]
    n_multi = int(df["is_multi_unit"].sum())
    report.add_count("multi_unit_contracts", n_multi)
    report.issue(
        "warning",
        "units_count_missing",
        "Number of units is missing, so the contract was treated as a single unit (rent per sq ft calculated and "
        "residential checks applied). This is wrong if it covers several units.",
        int(assumed_single.sum()),
        "units_count",
        sample_rows(df, assumed_single, ["source_record_id", "area_name", "property_type", "annual_amount_aed"]),
    )
    report.step(
        "count_units",
        "Read the number of units in each contract. Contracts stating more than one unit are marked multi-unit: "
        "kept, flagged and given no rent per sq ft, also when the stated count is not plausible and is left empty. "
        "A missing count is treated as a single unit.",
        len(df),
        len(df),
        max_units=MAX_UNITS,
        counts={"multi_unit_contracts": n_multi, "assumed_single_unit": int(assumed_single.sum())},
    )

    df["version"] = _canonical(
        df, "version", _VERSIONS, "unknown_version", "Version is not New or Renew; left empty.", report
    ).astype("string")
    df["is_freehold"] = _canonical(
        df,
        "is_freehold_raw",
        _FREEHOLD,
        "unknown_freehold",
        "Is Free Hold? value is not Free Hold or Non Free Hold (or 1 or 0); left empty.",
        report,
    ).astype("boolean")
    for col in ("property_type", "property_sub_type", "usage"):
        df[col] = df[col].str.title()
    for col in ("area_id", "project_number"):
        df[col] = _whole_ids(df, col, report)
    df["bedrooms"], room_flags = parse_bedrooms_series(df["rooms_raw"])
    for flag, severity, code, message in (
        (
            "not_a_bedroom_count",
            "info",
            "rooms_not_a_bedroom_count",
            "Room label is not a bedroom count; bedrooms left empty.",
        ),
        (
            "implausible_bedrooms",
            "warning",
            "implausible_bedrooms",
            "Room label gives more than 20 bedrooms; bedrooms left empty.",
        ),
    ):
        mask = room_flags.eq(flag)
        report.issue(
            severity,
            code,
            message,
            int(mask.sum()),
            "rooms_raw",
            sample_rows(df, mask, ["source_record_id", "rooms_raw"]),
        )
    report.step(
        "normalise_categories",
        "Standardised version (new or renew), freehold, property type, sub type and usage; derived bedrooms "
        "(Studio = 0) from the room label.",
        len(df),
        len(df),
    )

    single = ~df["is_multi_unit"]
    df["rent_per_sqft"] = (df["annual_amount_aed"] / df["size_sqft"]).where(single & (df["size_sqft"] > 0)).round(2)
    report.step(
        "rent_per_sqft",
        "Rent per sq ft per year = annual rent / size in sq ft (rounded to 2 decimals), for single-unit contracts "
        "with a known size.",
        len(df),
        len(df),
        formula="rent_per_sqft = annual_amount_aed / size_sqft",
    )

    residential = df["usage"].str.lower().eq(RESIDENTIAL_USAGE.lower()).fillna(False).astype(bool) & single
    unchecked = single & df["usage"].isna()
    report.issue(
        "warning",
        "usage_missing",
        "Usage is missing, so the contract cannot be identified as residential and the residential plausibility "
        "checks (rent bounds and segment outliers) were not applied to it.",
        int(unchecked.sum()),
        "usage",
        sample_rows(df, unchecked, ["source_record_id", "area_name", "property_type", "annual_amount_aed"]),
    )
    row_flags: dict[str, pd.Series] = {
        "end_before_start": _ends_before_start(df),
        "multi_unit_contract": df["is_multi_unit"],
        "implausible_annual_rent": residential & ~df["annual_amount_aed"].between(*ANNUAL_RENT_BOUNDS),
        "implausible_rent_per_sqft": residential
        & df["rent_per_sqft"].notna()
        & ~df["rent_per_sqft"].between(*RENT_PER_SQFT_BOUNDS),
    }
    flags = pd.Series(None, index=df.index, dtype="object")
    for code, mask in row_flags.items():
        mask = mask.fillna(False).astype(bool)
        flags = append_reason(flags, mask.to_numpy(), code)
        severity, field, message, columns = _FLAGS[code]
        report.issue(severity, code, message, int(mask.sum()), field, sample_rows(df, mask, columns))
    report.step(
        "flag_implausible_values",
        "Flagged contracts ending before they start and multi-unit contracts. For residential single units, also "
        "flagged annual rents and rents per sq ft outside plausible bounds. Flagged rows are kept for audit.",
        len(df),
        len(df),
        annual_rent_bounds_aed=list(ANNUAL_RENT_BOUNDS),
        rent_per_sqft_bounds_aed=list(RENT_PER_SQFT_BOUNDS),
        residential_usage=RESIDENTIAL_USAGE,
    )
    df["_flags"] = flags
    df["_year"] = df["start_date"].dt.year.astype("Int16")
    df["_robust"] = (residential & df["rent_per_sqft"].notna()).fillna(False).astype(bool)
    return df.rename(columns={"contract_amount": "contract_amount_aed"})


def decide(parts: Parts, report: RunReport, ctx: dict[str, Any]) -> Decisions:
    formats = ctx.get("formats", {})
    for col in DATE_COLUMNS:
        if formats.get(col) is None:  # no value anywhere in the file
            absent = col in ctx.get("absent_dates", set())
            message = (
                f"The file has no {_LABELS[col]} column." if absent else f"The {_LABELS[col]} column has no values."
            )
            report.issue("info", "empty_date_column", message, report.counts.get("raw_rows", 0), col)
    step = report.find_step("parse_dates")
    if step is not None:
        step.params["formats"] = {c: formats.get(c) for c in DATE_COLUMNS}
    ids = None
    suffix = None
    drop = np.array([], dtype="int64")
    conflicts = np.array([], dtype="int64")
    if ctx.get("id_mode") == "hash":
        frame = parts.columns(["_digest"])
        occurrence = frame.groupby("_digest", sort=False).cumcount() + 1
        new_ids = frame["_digest"].astype("string") + "#" + occurrence.astype("string")
        ids = pd.Series(new_ids.to_numpy(), index=frame["_rid"].to_numpy())
        repeats = (occurrence > 1).to_numpy()
        rids = frame.loc[repeats, "_rid"].to_numpy(dtype="int64")
        samples = parts.sample(rids, ["area_name", "start_date", "annual_amount_aed", "contract_amount_aed"])
        for entry, rid in zip(samples, rids, strict=False):
            entry["source_record_id"] = str(ids.get(rid))
        report.add_count("identical_rows", len(rids))
        report.issue(
            "info",
            "identical_rows",
            "Rows that exactly repeat an earlier row in this file, in every column this pipeline uses. Not removed: "
            "separate contracts can have identical details, and the export has no contract number to tell them "
            "apart. Each repeat has its own id ending #2, #3 and so on.",
            len(rids),
            "source_record_id",
            samples,
        )
        report.step(
            "number_identical_rows",
            "Numbered identical rows in file order across the whole file (#1, #2, ...), completing each row's id.",
            len(frame),
            len(frame),
            identical_rows=len(rids),
        )
    else:
        dup = dedupe_decision(
            parts,
            "source_record_id",
            report,
            key_label="contract and line number",
            sample_columns=["start_date", "area_name", "annual_amount_aed"],
        )
        drop, conflicts, suffix = dup.drop, dup.conflicts, dup.suffix
    flagged, not_judged = robust_decision(
        parts,
        value="rent_per_sqft",
        levels=[list(level) for level in SEGMENT_LEVELS],
        eligible="_robust",
        exclude=np.concatenate([drop, conflicts]),
        threshold=ROBUST_THRESHOLD,
        min_group_size=MIN_SEGMENT_SIZE,
    )
    report.issue(
        "info",
        "rent_not_compared",
        f"Residential single-unit rents whose segment had fewer than {MIN_SEGMENT_SIZE} comparable contracts even at "
        "the broadest level (type and start year), so no outlier check was possible; not flagged.",
        len(not_judged),
        "rent_per_sqft",
    )
    code = "rent_per_sqft_far_from_segment"
    severity, field, message, columns = _FLAGS[code]
    shown = [c for c in columns if c != "source_record_id"]
    samples = parts.sample(flagged, shown if ids is not None else ["source_record_id", *shown])
    if ids is not None:  # portal ids are completed (#n) only now
        for entry, rid in zip(samples, flagged, strict=False):
            entry["source_record_id"] = str(ids.get(rid))
    report.issue(severity, code, message, len(flagged), field, samples)
    report.step(
        "flag_outliers",
        f"Flagged residential single-unit rents per sq ft more than {ROBUST_THRESHOLD:g} robust deviations from the "
        "median of their segment (log scale): within area, type, sub type, bedrooms and start year; if that has "
        f"fewer than {MIN_SEGMENT_SIZE} contracts, within type, sub type, bedrooms and start year; then within type "
        "and start year. Contracts no level can judge are not flagged. Flagged rows are kept for audit.",
        None,
        None,
        robust_threshold=ROBUST_THRESHOLD,
        min_segment_size=MIN_SEGMENT_SIZE,
        levels=[[c.lstrip("_").replace("year", "start year") for c in level] for level in SEGMENT_LEVELS],
        flagged=len(flagged),
        not_judged=len(not_judged),
    )
    reasons = {code: flagged}
    if len(conflicts):
        reasons["conflicting_duplicate"] = conflicts
    return Decisions(drop=drop, reasons=reasons, ids=ids, id_suffix=suffix)


PROFILE = {
    "categorical": [
        "version",
        "usage",
        "property_type",
        "property_sub_type",
        "rooms_raw",
        "bedrooms",
        "is_freehold",
        "is_multi_unit",
        "annualised",
        "tenant_type",
    ],
    "numeric": [
        "annual_amount_aed",
        "contract_amount_aed",
        "rent_per_sqft",
        "size_sqft",
        "contract_days",
        "units_count",
    ],
    "dates": ["start_date", "registration_date", "end_date"],
}
