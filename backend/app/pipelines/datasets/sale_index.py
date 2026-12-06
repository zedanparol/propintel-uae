"""DLD Residential Properties Sale Index (on Dubai Data) -> one row per month, segment
and frequency.

This is DLD's own official index. The file has one row per month and, for each
segment (all, flat, villa) and frequency (monthly, quarterly, yearly), two columns:
"<segment>_<frequency>_index" and "<segment>_<frequency>_price_index". They are kept
under those names, as published; their methodology is DLD's and is not restated here.

Header layout: Dubai Data's file, as shown in the dataset's public data preview on
data.dubai (checked 2026-12-02).
"""

from __future__ import annotations

import pandas as pd

from app.pipelines.framework import RunReport
from app.pipelines.normalize import clean_text_series, detect_date_format, parse_amount, parse_dates, sample_rows
from app.pipelines.schema_map import ColumnSpec, resolve_headers

NAME = "sale_index"
VERSION = "sale-index-transform/1"
SEGMENTS = ("all", "flat", "villa")
FREQUENCIES = ("monthly", "quarterly", "yearly")
MEASURES = ("index", "price_index")

COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("first_date_of_month", ("first_date_of_month",), required=True),
    *(
        ColumnSpec(f"{s}_{f}_{m}", (f"{s}_{f}_{m}",), required=(f == "monthly"))
        for s in SEGMENTS
        for f in FREQUENCIES
        for m in MEASURES
    ),
)
VARIANTS = {"dubai_data": {c.name for c in COLUMNS} | {"load_timestamp"}}
VARIANT_SOURCES = {"dubai_data": "dubai_data_dld"}

OUTPUT_COLUMNS = ("source_record_id", "period_start", "segment", "frequency", "index_value", "price_index_value")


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

    before = len(df)
    fmt = detect_date_format(df["first_date_of_month"])
    df["period_start"] = parse_dates(df["first_date_of_month"], fmt)
    df = report.reject(
        df,
        df["period_start"].isna(),
        "bad_date",
        "Month is missing or unreadable.",
        "first_date_of_month",
        ["first_date_of_month"],
    )
    not_first = df["period_start"].dt.day != 1
    report.issue(
        "warning",
        "not_first_of_month",
        "Date is not the first day of a month; kept as published.",
        int(not_first.sum()),
        "first_date_of_month",
        sample_rows(df, not_first, ["first_date_of_month"]),
    )
    report.step("parse_dates", f"Parsed the month using the detected format {fmt}.", before, len(df), format=fmt)

    value_cols = [c.name for c in COLUMNS if c.name != "first_date_of_month"]
    for col in value_cols:
        parsed = parse_amount(df[col])
        bad = df[col].notna() & parsed.isna()
        report.issue(
            "warning",
            "unreadable_number",
            f"{col} is not a number; left empty.",
            int(bad.sum()),
            col,
            sample_rows(df, bad, [col]),
        )
        df[col] = parsed
    # One row per month BEFORE reshaping, so two published rows for a month are never blended into one.
    before = len(df)
    wide = df[["period_start", *value_cols]]
    exact = wide.duplicated(keep="first")
    distinct = wide.loc[~exact]
    conflicting = distinct.duplicated(subset=["period_start"], keep="first")
    report.issue(
        "warning", "exact_duplicate", "The same month appeared twice with identical values; one kept.", int(exact.sum())
    )
    report.issue(
        "warning",
        "conflicting_duplicate",
        "The same month appeared more than once with different values; the first row was kept whole and the "
        "others set aside. Review these months.",
        int(conflicting.sum()),
        "first_date_of_month",
        sample_rows(df.loc[distinct.index], conflicting, ["first_date_of_month"]),
    )
    df = df.loc[distinct.index[~conflicting.to_numpy()]]
    report.counts["duplicates_removed"] = int(exact.sum() + conflicting.sum())
    report.step("deduplicate", "Kept one published row per month.", before, len(df))

    long = df.melt(id_vars=["period_start"], value_vars=value_cols, var_name="column", value_name="value")
    parts = long["column"].str.extract(r"^(?P<segment>[a-z]+)_(?P<frequency>[a-z]+)_(?P<measure>price_index|index)$")
    long = pd.concat([long, parts], axis=1)
    out = (
        long.set_index(["period_start", "segment", "frequency", "measure"])["value"]
        .unstack("measure")
        .reindex(columns=list(MEASURES))
        .astype("float64")
        .reset_index()
    )
    out.columns.name = None
    out = out[out[list(MEASURES)].notna().any(axis=1)]
    report.step(
        "reshape",
        "One row per month, segment (all, flat, villa) and frequency (monthly, quarterly, yearly), with the "
        "file's index and price_index values as published; combinations with no value are left out.",
        len(df),
        len(out),
    )

    monthly = out[out["frequency"] == "monthly"]
    gaps = {}
    for segment, sub in monthly.groupby("segment"):
        months = pd.period_range(sub["period_start"].min(), sub["period_start"].max(), freq="M")
        missing = len(set(months) - set(sub["period_start"].dt.to_period("M")))
        if missing:
            gaps[segment] = missing
    report.issue(
        "warning",
        "missing_months",
        "Monthly series have gaps between their first and last month: "
        + ", ".join(f"{k} {v}" for k, v in gaps.items()),
        sum(gaps.values()),
    )
    report.step("check_coverage", "Checked each monthly series for missing months.", len(out), len(out), gaps=gaps)

    out["source_record_id"] = (
        out["period_start"].dt.strftime("%Y-%m") + ":" + out["segment"] + ":" + out["frequency"]
    ).astype("string")
    out = out.rename(columns={"index": "index_value", "price_index": "price_index_value"})
    report.counts["stored_rows"] = len(out)
    return out[list(OUTPUT_COLUMNS)].sort_values(["segment", "frequency", "period_start"]).reset_index(drop=True)


PROFILE = {
    "categorical": ["segment", "frequency"],
    "numeric": ["index_value", "price_index_value"],
    "dates": ["period_start"],
}
