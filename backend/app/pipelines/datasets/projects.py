"""DLD project register -> cleaned projects (one row per DLD project number).

Header variants are the DLD open-data portal's "projects" CSV export (field keys
or display labels, as defined by the portal's own page scripts), and Dubai Data's file,
whose column names come from its public data preview (JSON keys, 2026-12-02) and are
assumed to match the CSV headers until a downloaded file confirms them.

Data minimisation: the export's escrow account number is recognised (so it is not
reported as an unknown column) and dropped straight after the headers are mapped.
The platform does not need it, so it is never cleaned, sampled or stored.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.pipelines.framework import RunReport
from app.pipelines.normalize import (
    clean_text_series,
    collect_reasons,
    deduplicate,
    detect_date_format,
    parse_amount,
    parse_dates,
    parse_whole_numbers,
    sample_rows,
)
from app.pipelines.schema_map import ColumnSpec, resolve_headers

NAME = "projects"
VERSION = "projects-transform/1"

COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("project_number", ("PROJECT_NUMBER", "Project Number"), required=True),
    ColumnSpec("project_name", ("PROJECT_EN", "Project Name", "project_name"), required=True),
    ColumnSpec("developer_number", ("DEVELOPER_NUMBER", "Developer Number")),
    ColumnSpec("developer_name", ("DEVELOPER_EN", "Developer Name", "developer_name")),
    ColumnSpec("start_date", ("START_DATE", "Start Date", "project_start_date")),
    ColumnSpec("planned_end_date", ("END_DATE", "End Date", "project_end_date")),
    ColumnSpec("adoption_date", ("ADOPTION_DATE", "Adoption Date")),
    ColumnSpec("project_type", ("PRJ_TYPE_EN", "Project Type")),
    ColumnSpec("project_value_aed", ("PROJECT_VALUE", "Project Value")),
    ColumnSpec("escrow_account_number", ("ESCROW_ACCOUNT_NUMBER", "Escrow Account Number")),
    ColumnSpec("status", ("PROJECT_STATUS", "Project Status")),
    ColumnSpec("percent_completed", ("PERCENT_COMPLETED", "Completed (%)")),
    ColumnSpec("inspection_date", ("INSPECTION_DATE", "Inspection Date")),
    ColumnSpec("completion_date", ("COMPLETION_DATE", "Completion Date")),
    ColumnSpec("description", ("DESCRIPTION_EN", "Description", "project_description_en")),
    ColumnSpec("area_name", ("AREA_EN", "Area", "area_name_en"), required=True),
    ColumnSpec("zone_authority", ("ZONE_EN", "Zone Authority", "zoning_authority_en")),
    ColumnSpec("lands_count", ("CNT_LAND", "Total Lands", "no_of_lands")),
    ColumnSpec("buildings_count", ("CNT_BUILDING", "Total Buildings", "no_of_buildings")),
    ColumnSpec("villas_count", ("CNT_VILLA", "Total Villas", "no_of_villas")),
    ColumnSpec("units_count", ("CNT_UNIT", "Total Units", "no_of_units")),
    ColumnSpec("master_project", ("MASTER_PROJECT_EN", "Master Project")),
    # Only in Dubai Data's register:
    ColumnSpec("cancellation_date", ("cancellation_date",)),
    ColumnSpec("area_id", ("area_id",)),
)

# Dubai Data's "Real Estate Projects" headers, as shown in its public data preview
# (checked 2026-12-02). Its project and developer names are in Arabic there.
DUBAI_DATA = {
    "project_id",
    "project_number",
    "project_name",
    "developer_id",
    "developer_number",
    "developer_name",
    "master_developer_number",
    "master_developer_name",
    "project_start_date",
    "project_end_date",
    "completion_date",
    "cancellation_date",
    "project_status",
    "percent_completed",
    "no_of_lands",
    "no_of_buildings",
    "no_of_villas",
    "no_of_units",
    "area_id",
    "area_name_en",
    "master_project_en",
    "zoning_authority_en",
    "project_description_en",
}

VARIANTS = {
    "dld_portal_field_keys": {a for c in COLUMNS for a in c.aliases if a.isupper()},
    "dld_portal_display_labels": {a for c in COLUMNS for a in c.aliases if not a.isupper() and a not in DUBAI_DATA},
    "dubai_data": DUBAI_DATA,
}
VARIANT_SOURCES = {
    "dld_portal_field_keys": "dld_projects",
    "dld_portal_display_labels": "dld_projects",
    "dubai_data": "dubai_data_dld",
}

# Recognised so it is not reported as unknown, then dropped at once: the platform does not need it.
NOT_KEPT = ("escrow_account_number",)
REQUIRED = tuple(c.name for c in COLUMNS if c.required)
DATES = ("start_date", "planned_end_date", "adoption_date", "inspection_date", "completion_date", "cancellation_date")
COUNTS = ("lands_count", "buildings_count", "villas_count", "units_count")
PERCENT_RANGE = (0.0, 100.0)
# Largest whole number a float holds exactly. A bigger "count" cannot be real and would not convert to an integer.
MAX_COUNT = 2**53
# One unit for every date column (an all-empty column would otherwise come out with a different unit).
DATE_DTYPE = "datetime64[us]"

KNOWN_STATUSES = (
    "ACTIVE",
    "FINISHED",
    "CANCELLED",
    "FRIEZED",  # DLD's own spelling; kept as published
    "UNDER_REVIEWING",
    "CONDITIONAL_ACTIVATING",
    "UNDER_CANCELATION_DECISION",
    "UNDER_CANCELATION_NOTIFICATION",
    "NOT_STARTED",  # seen in Dubai Data's register
)

OUTPUT_COLUMNS = (
    "source_record_id",
    "project_number",
    "project_name",
    "developer_number",
    "developer_name",
    "master_project",
    "area_id",
    "area_name",
    "zone_authority",
    "project_type",
    "status",
    "is_active",
    "percent_completed",
    "project_value_aed",
    "start_date",
    "planned_end_date",
    "adoption_date",
    "inspection_date",
    "completion_date",
    "cancellation_date",
    "lands_count",
    "buildings_count",
    "villas_count",
    "units_count",
    "description",
    "is_outlier",
    "outlier_reasons",
)

# The portal's display labels, used in messages so admins can find the column in the file.
_LABEL = {c.name: next(a for a in c.aliases if not a.isupper()) for c in COLUMNS}
_ID = ["project_number", "project_name"]


def _human_format(fmt: str) -> str:
    """'%d-%m-%Y' -> 'DD-MM-YYYY', for messages admins read."""
    for code, text in (
        ("%Y", "YYYY"),
        ("%m", "MM"),
        ("%d", "DD"),
        ("%b", "Mon"),
        ("%H", "hh"),
        ("%I", "hh"),
        ("%M", "mm"),
        ("%S", "ss"),
        ("%p", "AM/PM"),
    ):
        fmt = fmt.replace(code, text)
    return fmt


def _samples(df: pd.DataFrame, mask: pd.Series, columns: list[str]) -> list[dict]:
    """sample_rows, with dates written as YYYY-MM-DD."""
    view = df[[c for c in columns if c in df]]
    for col in view.columns:
        if pd.api.types.is_datetime64_any_dtype(view[col]):
            view = view.assign(**{col: view[col].dt.strftime("%Y-%m-%d")})
    return sample_rows(view, mask, columns)


def _warn(report: RunReport, df: pd.DataFrame, mask: pd.Series, code: str, message: str, col: str) -> None:
    """A warning for values left empty; samples show the value as it was in the file."""
    report.issue("warning", code, message, int(mask.sum()), col, _samples(df, mask, [*_ID, col]))


def _plain_number(text: pd.Series) -> pd.Series:
    """Numbers written plainly, optionally followed by a % sign. Commas are not accepted:
    in a percentage a comma is as likely a decimal comma as a thousands separator."""
    return pd.to_numeric(text.str.replace(r"\s*%$", "", regex=True), errors="coerce").astype("float64")


# A comma is read as a thousands separator only in groups of three ("1,250,000.50"). parse_amount drops every
# comma, so without this check a decimal comma ("1234,56") or a stray one ("1,5") would become another number.
_GROUPED_NUMBER = r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?"


def _stray_commas(text: pd.Series) -> pd.Series:
    """True where a value has a comma that is not a thousands separator (for example '1234,56' or '1,5')."""
    core = text.str.replace(r"(?i)aed|dhs?|\s", "", regex=True)  # what parse_amount strips, except commas
    return (core.str.contains(",", regex=False) & ~core.str.fullmatch(_GROUPED_NUMBER)).fillna(False).astype(bool)


def transform(raw: pd.DataFrame, report: RunReport) -> pd.DataFrame:
    report.counts["raw_rows"] = n = len(raw)
    res = resolve_headers(list(raw.columns), COLUMNS, VARIANTS)
    df = raw[list(res.mapping)].rename(columns=res.mapping)
    added = [c.name for c in COLUMNS if c.name not in df and c.name not in NOT_KEPT]
    for col in added:
        df[col] = pd.Series(pd.NA, index=df.index, dtype="string")
    report.step(
        "map_columns",
        f"Matched {len(res.mapping)} columns ({res.variant}); set aside {len(res.unknown)} unrecognised columns"
        + (f"; added {len(added)} optional columns the file does not have, left empty." if added else "."),
        n,
        len(df),
        variant=res.variant,
        mapping=res.mapping,
        unrecognised=res.unknown,
        missing_optional=res.missing_optional,
        added_empty=added,
    )
    report.issue(
        "info", "unrecognised_columns", "Columns not used by this pipeline: " + ", ".join(res.unknown), len(res.unknown)
    )

    dropped = [c for c in NOT_KEPT if c in df]
    df = df.drop(columns=dropped)
    report.step(
        "drop_unneeded_columns",
        "Dropped the escrow account number straight after reading the headers: the platform does not need it, "
        "so it is not kept (data minimisation)."
        if dropped
        else "The file has no escrow account number column, so nothing needed dropping.",
        n,
        len(df),
        dropped=dropped,
        reason="not needed by the platform (data minimisation)",
    )

    for col in df.columns:
        df[col] = clean_text_series(df[col])
    empty = df.isna().all(axis=1)
    df = df.loc[~empty]
    report.step(
        "clean_text",
        "Normalised Unicode, quotes and spacing; turned placeholder values into missing; removed rows with no values.",
        n,
        len(df),
        empty_rows_removed=int(empty.sum()),
    )

    before = len(df)
    for col, code, message in (
        ("project_number", "missing_project_number", "Project number is missing, so the project cannot be identified."),
        ("project_name", "missing_project_name", "Project name is missing; it is required for every project."),
        ("area_name", "missing_area_name", "Area is missing, so the project cannot be placed in a community."),
    ):
        df = report.reject(df, df[col].isna(), code, message, col, [*_ID, "area_name", "developer_name"])
    df["source_record_id"] = df["project_number"]
    report.step(
        "reject_incomplete_rows",
        "Rejected rows without a project number, project name or area (all three are required); "
        "the project number is the record id.",
        before,
        len(df),
        required=list(REQUIRED),
    )

    # Before values are parsed, so issue counts below refer to unique projects.
    before = len(df)
    distinct = df.drop_duplicates()
    repeated = distinct.duplicated(subset=["source_record_id"], keep=False)
    df, dups = deduplicate(df, "source_record_id")
    report.issue(
        "warning",
        "exact_duplicate",
        "Rows identical in every kept column appeared more than once (the escrow account number and "
        "unrecognised columns are not compared); one copy kept.",
        dups.exact_duplicates,
    )
    report.issue(
        "warning",
        "conflicting_duplicate",
        "Different rows shared a project number; the first was kept. Review these records.",
        dups.conflicting_keys,
        "source_record_id",
        _samples(distinct, repeated, [*_ID, "developer_name", "status", "project_value_aed"]),
    )
    report.counts["duplicates_removed"] = dups.exact_duplicates + dups.conflicting_keys
    report.step(
        "deduplicate",
        "Removed exact duplicates (compared on the kept columns only) and kept the first row for repeated "
        "project numbers.",
        before,
        len(df),
        exact=dups.exact_duplicates,
        conflicting=dups.conflicting_keys,
    )

    formats: dict[str, str | None] = {}
    for col in DATES:
        text = df[col]
        if text.isna().all():
            formats[col] = None
            df[col] = pd.Series(pd.NaT, index=df.index, dtype=DATE_DTYPE)
            continue
        try:
            fmt = detect_date_format(text)
        except ValueError as exc:  # unknown or ambiguous format: fail loudly, naming the column, never guess
            raise ValueError(f"{_LABEL[col]} column: {_human_format(str(exc))}") from exc
        parsed = parse_dates(text, fmt).astype(DATE_DTYPE)
        _warn(
            report,
            df,
            text.notna() & parsed.isna(),
            "unreadable_date",
            f"{_LABEL[col]} is not a valid date in this column's format ({_human_format(fmt)}); left empty.",
            col,
        )
        df[col] = parsed
        formats[col] = fmt
    found = [f"{_LABEL[c]} {_human_format(f)}" for c, f in formats.items() if f]
    blank = [_LABEL[c] for c, f in formats.items() if not f]
    report.step(
        "parse_dates",
        "Parsed each date column with the format detected for that column ("
        + (", ".join(found) or "no column had dates")
        + "); unreadable dates left empty."
        + (f" Empty in every row: {', '.join(blank)}." if blank else ""),
        len(df),
        len(df),
        formats=formats,
    )

    text = df["project_value_aed"]
    value = parse_amount(text)
    finite = np.isfinite(value)
    stray = finite & _stray_commas(text)
    readable = finite & ~stray
    _warn(
        report,
        df,
        text.notna() & ~finite,
        "unreadable_number",
        "Project Value is not a number; left empty.",
        "project_value_aed",
    )
    _warn(
        report,
        df,
        stray,
        "ambiguous_comma",
        "Project Value has a comma that is not a thousands separator (it may be a decimal comma); "
        "left empty rather than guessed.",
        "project_value_aed",
    )
    _warn(
        report,
        df,
        readable & (value <= 0),
        "non_positive_project_value",
        "Project Value is zero or negative; left empty.",
        "project_value_aed",
    )
    df["project_value_aed"] = value.where(readable & (value > 0))
    report.step(
        "parse_project_value",
        "Parsed project value as AED (DLD records are in AED; no currency conversion needed). A comma is read "
        "only as a thousands separator in groups of three; unreadable, zero or negative values, and values with "
        "any other comma, left empty.",
        len(df),
        len(df),
        currency="AED",
        must_be_above=0,
        comma_rule="thousands separator in groups of three only",
    )

    lo, hi = PERCENT_RANGE
    text = df["percent_completed"]
    pct = _plain_number(text)
    readable = np.isfinite(pct)
    inside = pct.between(lo, hi)
    _warn(
        report,
        df,
        text.notna() & ~readable,
        "unreadable_number",
        "Completed (%) is not a number; left empty.",
        "percent_completed",
    )
    _warn(
        report,
        df,
        readable & ~inside,
        "percent_out_of_range",
        f"Completed (%) is outside {lo:g} to {hi:g}; left empty.",
        "percent_completed",
    )
    df["percent_completed"] = pct.where(readable & inside)
    report.step(
        "parse_percent_completed",
        f"Parsed the completion percentage (a trailing % sign is allowed; commas are not, since a decimal comma "
        f"cannot be told apart from a thousands separator); values outside {lo:g} to {hi:g} or unreadable "
        "left empty.",
        len(df),
        len(df),
        minimum=lo,
        maximum=hi,
    )

    for col in COUNTS:
        text = df[col]
        num = parse_amount(text)
        number = np.isfinite(num) & (num.abs() < MAX_COUNT)
        stray = number & _stray_commas(text)
        readable = number & ~stray
        negative = readable & (num < 0)
        fractional = readable & (num >= 0) & (num % 1 != 0)
        _warn(
            report,
            df,
            text.notna() & ~number,
            "unreadable_number",
            f"{_LABEL[col]} is not a number (or is too large to be a count); left empty.",
            col,
        )
        _warn(
            report,
            df,
            stray,
            "ambiguous_comma",
            f"{_LABEL[col]} has a comma that is not a thousands separator; left empty rather than guessed.",
            col,
        )
        _warn(report, df, negative, "negative_count", f"{_LABEL[col]} is negative; left empty.", col)
        _warn(report, df, fractional, "fractional_count", f"{_LABEL[col]} is not a whole number; left empty.", col)
        df[col] = num.where(readable & ~negative & ~fractional).astype("Int64")
    report.step(
        "parse_counts",
        "Parsed total lands, buildings, villas and units as whole numbers (a comma is read only as a thousands "
        "separator in groups of three); negative, fractional or unreadable counts, and counts with any other "
        "comma, left empty.",
        len(df),
        len(df),
        columns=list(COUNTS),
        minimum=0,
        maximum_exclusive=MAX_COUNT,
        comma_rule="thousands separator in groups of three only",
    )

    text = df["status"]
    status = text.str.upper().str.replace(" ", "_", regex=False)
    unknown = status.notna() & ~status.isin(KNOWN_STATUSES)
    report.issue(
        "info",
        "unknown_status",
        "Project status is not one of the known DLD values; kept as given (upper-cased).",
        int(unknown.sum()),
        "status",
        _samples(df, unknown, [*_ID, "status"]),
    )
    df["status"] = status
    df["is_active"] = status.eq("ACTIVE").astype("boolean")
    report.step(
        "normalise_status",
        "Upper-cased the project status and replaced spaces with underscores (so 'Under Reviewing' reads "
        "UNDER_REVIEWING); is_active is true only for ACTIVE and left empty when the status is missing.",
        len(df),
        len(df),
        known_statuses=list(KNOWN_STATUSES),
    )

    flags = {
        "completion_before_start": df["completion_date"] < df["start_date"],
        "planned_end_before_start": df["planned_end_date"] < df["start_date"],
    }
    df["outlier_reasons"] = collect_reasons(flags)
    df["is_outlier"] = df["outlier_reasons"].notna()
    for code, col, message in (
        ("completion_before_start", "completion_date", "Completion Date is before Start Date"),
        ("planned_end_before_start", "planned_end_date", "End Date (planned) is before Start Date"),
    ):
        report.issue(
            "warning",
            code,
            f"{message}; kept but flagged for review.",
            int(flags[code].sum()),
            col,
            _samples(df, flags[code], [*_ID, "start_date", col]),
        )
    report.counts["outliers_flagged"] = int(df["is_outlier"].sum())
    report.step(
        "flag_date_order",
        "Flagged projects whose completion date or planned end date is before their start date. "
        "Flagged rows are kept for review.",
        len(df),
        len(df),
        rules={
            "completion_before_start": "completion_date < start_date",
            "planned_end_before_start": "planned_end_date < start_date",
        },
    )

    report.counts["stored_rows"] = len(df)
    report.counts["active_projects"] = int(df["is_active"].sum())
    df["area_id"] = parse_whole_numbers(df["area_id"], report, "area_id", min_value=1, df=df).astype("Int32")
    arabic = df["project_name"].str.contains(r"[؀-ۿ]", regex=True).fillna(False).astype(bool)
    report.issue(
        "info",
        "names_in_arabic",
        "Project name is in Arabic, as published. English names may be available from the transactions register "
        "under the same project number; that link has not yet been checked on downloaded files.",
        int(arabic.sum()),
        "project_name",
    )
    return df[list(OUTPUT_COLUMNS)].reset_index(drop=True)


PROFILE = {
    "categorical": [
        "status",
        "is_active",
        "project_type",
        "zone_authority",
        "area_name",
        "developer_name",
        "master_project",
    ],
    "numeric": [
        "percent_completed",
        "project_value_aed",
        "lands_count",
        "buildings_count",
        "villas_count",
        "units_count",
    ],
    "dates": list(DATES),  # start_date first: it sets the reporting period
}
