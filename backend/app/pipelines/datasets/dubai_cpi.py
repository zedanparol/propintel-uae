"""Dubai consumer price index, base year 2021 (Dubai Data and Statistics
Establishment) -> one row per month and series.

Series are the general index and its divisions, named as published ("General
Index", "Food and beverages", ...), with their basket weights. Values stay on the
publisher's 2021 = 100 base; rebasing or chain-linking to another base happens in
app.services.cpi, never here.

Header layout: Dubai Data's file, as shown in the dataset's public data preview on
data.dubai (checked 2026-12-02): Year, Month, Month_Number, Type, Value, Weight,
Arabic month, type and weight columns, and sort_id.
"""

from __future__ import annotations

import pandas as pd

from app.pipelines.framework import RunReport
from app.pipelines.normalize import clean_text_series, deduplicate, parse_amount, sample_rows
from app.pipelines.schema_map import ColumnSpec, resolve_headers

NAME = "dubai_cpi"
VERSION = "dubai-cpi-transform/1"
BASE = "2021=100"
GENERAL = "general index"
WEIGHT_TOLERANCE = 0.5  # division weights should add up to 100
BASE_TOLERANCE = 0.5  # the 2021 average of the general index should be 100

COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("year", ("Year",), required=True),
    ColumnSpec("month_number", ("Month_Number",)),
    ColumnSpec("month_name", ("Month",)),
    ColumnSpec("series", ("Type",), required=True),
    ColumnSpec("series_ar", ("النوع",)),
    ColumnSpec("value", ("Value",), required=True),
    ColumnSpec("weight", ("Weight",)),
)
VARIANTS = {
    "dubai_data": {"Year", "Month", "Month_Number", "Type", "Value", "Weight", "الشهر", "النوع", "الوزن", "sort_id"}
}
VARIANT_SOURCES = {"dubai_data": "ddse_cpi"}
_MONTHS = {m.lower(): i for i, m in enumerate(pd.date_range("2000-01-01", periods=12, freq="MS").strftime("%B"), 1)}

OUTPUT_COLUMNS = ("source_record_id", "period_start", "series", "series_ar", "value", "weight", "base")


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
    year = parse_amount(df["year"])
    month = parse_amount(df["month_number"])
    month = month.where(month.notna(), df["month_name"].str.lower().map(_MONTHS).astype("float64"))
    ok = year.between(1990, 2100) & month.between(1, 12) & (year % 1 == 0) & (month % 1 == 0)
    df = report.reject(
        df, ~ok.fillna(False), "bad_date", "Year or month is missing or not valid.", "year", ["year", "month_name"]
    )
    parts = pd.DataFrame({"year": year[df.index].astype(int), "month": month[df.index].astype(int), "day": 1})
    df["period_start"] = pd.to_datetime(parts).astype("datetime64[us]")
    report.step(
        "parse_dates", "Built each row's month from Year and Month_Number (or the month name).", before, len(df)
    )

    before = len(df)
    value = _decimal(df["value"])
    unreadable = df["value"].notna() & value.isna()
    df = report.reject(
        df,
        unreadable,
        "unreadable_value",
        "Index value is not a number (or has a comma that is not a thousands separator, such as 113,44).",
        "value",
        ["year", "month_name", "series", "value"],
    )
    value = value.reindex(df.index)
    df = report.reject(
        df.assign(value=value),
        value.isna() | (value <= 0),
        "non_positive_value",
        "Index value is missing, zero or negative.",
        "value",
        ["year", "month_name", "series", "value"],
    )
    weight = _decimal(df["weight"], allow_grouping=False)
    bad_weight = df["weight"].notna() & weight.isna()
    report.issue(
        "warning",
        "unreadable_number",
        "Weight is not a number (a comma in a weight is ambiguous: weights are below 100); left empty.",
        int(bad_weight.sum()),
        "weight",
        sample_rows(df, bad_weight, ["year", "month_name", "series", "weight"]),
    )
    df["weight"] = weight
    report.step("parse_values", f"Parsed index values (base {BASE}, as published) and basket weights.", before, len(df))

    before = len(df)
    df["series_key"] = df["series"].str.strip().str.lower()
    df = _dedupe(df, report)
    report.step("deduplicate", "Kept one value per month and series.", before, len(df))

    general = df[df["series_key"] == GENERAL]
    periods = set(df["period_start"])
    lacking = len(periods - set(general["period_start"]))
    report.issue(
        "warning",
        "general_index_missing",
        "Months without a General Index value.",
        lacking,
        "series",
    )
    divisions = df[df["series_key"] != GENERAL].groupby("period_start")["weight"].sum(min_count=1)
    off = divisions[(divisions - 100).abs() > WEIGHT_TOLERANCE]
    report.issue(
        "warning",
        "weights_do_not_add_up",
        f"Division weights add up to more than {WEIGHT_TOLERANCE} away from 100 in these months.",
        len(off),
        "weight",
        [{"period": str(p.date()), "sum_of_weights": round(float(w), 3)} for p, w in off.head(5).items()],
    )
    base_year = general[general["period_start"].dt.year == 2021]
    base_check: dict[str, object] = {"months_in_2021": int(len(base_year))}
    if len(base_year) == 12:
        average = float(base_year["value"].mean())
        base_check["average_2021"] = round(average, 3)
        report.issue(
            "warning",
            "base_year_not_100",
            f"The 2021 average of the General Index is {average:.2f}, not 100 within {BASE_TOLERANCE}.",
            int(abs(average - 100) > BASE_TOLERANCE),
            "value",
        )
    months = (
        pd.period_range(general["period_start"].min(), general["period_start"].max(), freq="M") if len(general) else []
    )
    gaps = len(set(months) - set(general["period_start"].dt.to_period("M")))
    report.issue("warning", "missing_months", "Months missing from the General Index series.", gaps, "period_start")
    report.step(
        "check_series",
        "Checked that every month has a General Index, that division weights add up to 100, that the 2021 average "
        "is 100 (when all of 2021 is present) and that the monthly series has no gaps.",
        len(df),
        len(df),
        base_check=base_check,
        months_without_general_index=lacking,
        missing_months=gaps,
    )

    df["base"] = BASE
    df["source_record_id"] = (df["period_start"].dt.strftime("%Y-%m") + ":" + df["series"]).astype("string")
    report.counts["stored_rows"] = len(df)
    return df[list(OUTPUT_COLUMNS)].sort_values(["series", "period_start"]).reset_index(drop=True)


def _decimal(text: pd.Series, allow_grouping: bool = True) -> pd.Series:
    """Numbers with a decimal point. A comma is accepted only as a thousands separator in a
    well-formed group (1,234.5); any other comma (113,44) is ambiguous and gives missing."""
    s = text.astype("string").str.strip()
    has_comma = s.str.contains(",", regex=False).fillna(False)
    grouped = s.str.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?").fillna(False) if allow_grouping else has_comma & False
    return parse_amount(s.where(~has_comma | grouped))


def _dedupe(df: pd.DataFrame, report: RunReport) -> pd.DataFrame:
    df = df.assign(_key=df["period_start"].dt.strftime("%Y-%m") + ":" + df["series_key"])
    distinct = df.drop_duplicates()
    samples = sample_rows(distinct, distinct["_key"].duplicated(keep=False), ["_key", "value"])
    df, dups = deduplicate(df, "_key")
    report.issue(
        "warning", "exact_duplicate", "Identical rows appeared more than once; one copy kept.", dups.exact_duplicates
    )
    report.issue(
        "warning",
        "conflicting_duplicate",
        "The same month and series appeared with different values; the first was kept.",
        dups.conflicting_keys,
        "value",
        samples,
    )
    report.counts["duplicates_removed"] = dups.exact_duplicates + dups.conflicting_keys
    return df.drop(columns="_key")


PROFILE = {"categorical": ["series"], "numeric": ["value", "weight"], "dates": ["period_start"]}
