"""Source-independent cleaning functions used by every pipeline.

Rules:
- Never invent values. Anything that cannot be parsed becomes missing (NaN/None)
  and is reported as an ingestion issue with a count and sample rows.
- Never silently drop suspicious records: outliers are flagged with reasons and
  excluded from statistics and model training, but kept for audit.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

SQFT_PER_SQM = 10.763910416709722

_BEDROOM_PATTERNS = (
    re.compile(r"^\s*(\d{1,2})\s*(?:b\s*/?\s*r|br|bed(?:room)?s?|bhk)\s*$", re.IGNORECASE),
    # Ejari sub-type labels in Dubai Data's rent contracts, e.g. "3 bed rooms+hall"
    re.compile(r"^\s*(\d{1,2})\s*bed\s*-?\s*rooms?\s*(?:\+\s*hall)?\s*$", re.IGNORECASE),
    re.compile(r"^\s*(\d{1,2})\s*$"),
)
_STUDIO = re.compile(r"^\s*studio\s*$", re.IGNORECASE)
_QUOTES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'", "´": "'"})


def clean_text(value: object) -> str | None:
    """Trim, normalise Unicode and collapse whitespace; empty and placeholder values become None."""
    if value is None:
        return None
    try:
        if pd.isna(value):  # NaN, pd.NA and NaT are all "missing", not the text "<NA>"
            return None
    except (TypeError, ValueError):  # non-scalar values are left to str()
        pass
    text = unicodedata.normalize("NFKC", str(value)).translate(_QUOTES)
    text = re.sub(r"\s+", " ", text).strip()
    return None if text in {"", "-", "--", "null", "NULL", "None", "nan", "NaN", "N/A", "n/a"} else text


_PLACEHOLDERS = ["", "-", "--", "null", "NULL", "None", "nan", "NaN", "N/A", "n/a"]


def clean_text_series(series: pd.Series) -> pd.Series:
    """Vectorised clean_text for large columns (same rules, much faster than .map).
    Columns with many repeats (area names, types) are cleaned once per distinct value."""
    s = series.astype("string")
    codes, uniques = pd.factorize(s)
    if len(uniques) * 2 <= len(s):
        cleaned = _clean_strings(pd.Series(uniques, dtype="string"))
        return pd.Series(cleaned.array.take(codes, allow_fill=True), index=series.index, dtype="string")
    return _clean_strings(s)


def _clean_strings(s: pd.Series) -> pd.Series:
    s = s.str.normalize("NFKC")
    for bad, good in (("’", "'"), ("‘", "'"), ("ʼ", "'"), ("`", "'"), ("´", "'")):
        s = s.str.replace(bad, good, regex=False)
    s = s.str.replace(r"\s+", " ", regex=True).str.strip()
    return s.mask(s.isin(_PLACEHOLDERS))


def area_key(name: object) -> str | None:
    """Matching key for area and community names: case-, accent-, punctuation- and
    spacing-insensitive. 'Me’Aisem First' and "ME'AISEM  FIRST" give the same key."""
    text = clean_text(name)
    if text is None:
        return None
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip() or None


def parse_bedrooms(raw: object) -> tuple[int | None, str | None]:
    """Return (bedrooms, flag). Studio = 0. Labels that are not a bedroom count
    (e.g. 'PENTHOUSE', 'Office', 'Single Room') return (None, 'not_a_bedroom_count')."""
    text = clean_text(raw)
    if text is None:
        return None, None
    if _STUDIO.match(text):
        return 0, None
    for pattern in _BEDROOM_PATTERNS:
        m = pattern.match(text)
        if m:
            n = int(m.group(1))
            return (n, None) if 0 <= n <= 20 else (None, "implausible_bedrooms")
    return None, "not_a_bedroom_count"


def parse_bedrooms_series(rooms: pd.Series) -> tuple[pd.Series, pd.Series]:
    """parse_bedrooms over a column, evaluated once per distinct label: (bedrooms as Int16, flags)."""
    labels = rooms.dropna().unique()
    table = {label: parse_bedrooms(label) for label in labels if isinstance(label, str)}
    pairs = rooms.map(lambda v: table.get(v, (None, None)) if isinstance(v, str) else (None, None))
    beds = pd.Series([p[0] for p in pairs], index=rooms.index, dtype="Int16")
    flags = pd.Series([p[1] for p in pairs], index=rooms.index, dtype="object")
    return beds, flags


def parse_whole_numbers(
    series: pd.Series,
    report: object,
    field: str,
    *,
    max_value: int = 2**31 - 1,
    min_value: int = 0,
    label: str | None = None,
    sample_columns: Sequence[str] = (),
    df: pd.DataFrame | None = None,
) -> pd.Series:
    """Ids and counts: whole numbers from min_value to max_value, as float64 (NaN when
    missing). Present values that are not such a number (text, fractions, negatives, too
    large, or comma-grouped digits that do not form a thousands group) become missing and
    are reported as `unreadable_number` with example rows, never truncated or wrapped."""
    text = series.astype("string").str.strip()
    grouped_ok = text.str.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?") | ~text.str.contains(",", regex=False)
    values = parse_amount(series).where(grouped_ok.fillna(True).astype(bool))
    bad_value = values.notna() & (
        (values < min_value) | (values > max_value) | (values % 1 != 0) | ~np.isfinite(values)
    )
    bad = (series.notna() & values.isna()) | bad_value
    if int(bad.sum()):
        frame = df if df is not None else series.to_frame(field)
        cols = [c for c in (*sample_columns, field) if c in frame.columns]
        report.issue(  # type: ignore[attr-defined]
            "warning",
            "unreadable_number",
            f"{label or field} is not a whole number from {min_value:,} to {max_value:,}; treated as missing.",
            int(bad.sum()),
            field,
            sample_rows(frame, bad, cols),
        )
    return values.where(~bad_value & ~bad)


def sqm_to_sqft(sqm: pd.Series | float) -> pd.Series | float:
    return sqm * SQFT_PER_SQM


def parse_amount(series: pd.Series) -> pd.Series:
    """Parse money strings such as 'AED 1,250,000.00' into float AED. Unparseable -> NaN."""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype("float64")
    cleaned = series.astype("string").str.replace(r"(?i)aed|dhs?|,|\s", "", regex=True).replace({"": pd.NA, "-": pd.NA})
    return pd.to_numeric(cleaned, errors="coerce").astype("float64")


DATE_FORMAT_CANDIDATES: tuple[str, ...] = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%d-%m-%Y",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %I:%M:%S %p",
    "%m/%d/%Y",
    "%m/%d/%Y %I:%M:%S %p",
    "%Y/%m/%d",
    "%d-%b-%Y",
    "%d %b %Y",
)


def detect_date_format(series: pd.Series, candidates: Sequence[str] = DATE_FORMAT_CANDIDATES) -> str:
    """Pick the single format that parses the most non-empty sample values.

    Day-first and month-first formats can both parse days <= 12; the detector
    prefers the format that also parses the unambiguous values (day > 12), and
    raises if two formats tie, rather than guessing."""
    sample = series.dropna().astype(str).str.strip()
    sample = sample[sample != ""].head(5000)
    if sample.empty:
        raise ValueError("No date values to inspect.")
    scores = []
    for fmt in candidates:
        parsed = pd.to_datetime(sample, format=fmt, errors="coerce")
        scores.append((parsed.notna().mean(), fmt))
    scores.sort(reverse=True)
    best_score, best = scores[0]
    if best_score < 0.95:
        raise ValueError(f"No known date format fits these values (best {best} at {best_score:.0%}).")
    if len(scores) > 1 and scores[1][0] == best_score:
        raise ValueError(f"Ambiguous date format: {best} and {scores[1][1]} both fit every value.")
    return best


def implausible_dates(dates: pd.Series, earliest: str, latest_days_ahead: int = 1) -> pd.Series:
    """True where a parsed date falls outside [earliest, today + latest_days_ahead]:
    placeholders such as 0001-01-01 or 1900-01-01, or dates in the future."""
    lo = pd.Timestamp(earliest)
    hi = pd.Timestamp.today().normalize() + pd.Timedelta(days=latest_days_ahead)
    return dates.notna() & ((dates < lo) | (dates > hi))


def parse_dates(series: pd.Series, fmt: str) -> pd.Series:
    return pd.to_datetime(series.astype("string").str.strip(), format=fmt, errors="coerce")


@dataclass(frozen=True)
class DuplicateReport:
    exact_duplicates: int
    conflicting_keys: int
    kept: int


def deduplicate(df: pd.DataFrame, key: str) -> tuple[pd.DataFrame, DuplicateReport]:
    """Drop exact duplicate rows. Rows that share a key but differ in content are
    'conflicting': the first is kept and the count is reported for review."""
    before = len(df)
    df = df.drop_duplicates()
    exact = before - len(df)
    dup_mask = df.duplicated(subset=[key], keep="first")
    conflicting = int(dup_mask.sum())
    df = df.loc[~dup_mask]
    return df, DuplicateReport(exact_duplicates=exact, conflicting_keys=conflicting, kept=len(df))


def robust_outliers(
    values: pd.Series,
    groups: pd.DataFrame | None = None,
    threshold: float = 4.0,
    min_group_size: int = 20,
    min_log_scale: float = 0.05,
) -> pd.Series:
    """Flag values far from their group's median on a log scale, using the median
    absolute deviation (robust to the outliers it is looking for). Groups smaller
    than `min_group_size` are compared with the overall distribution instead."""
    logv = np.log(values.where(values > 0))
    overall_med = logv.median()
    overall_mad = (logv - overall_med).abs().median()

    # A floor on the spread (in log units, about 5%) keeps a segment of identical
    # values from producing a zero scale, which would hide real outliers in it.
    overall_scale = max(1.4826 * float(overall_mad), min_log_scale) if pd.notna(overall_mad) else np.nan
    z = (logv - overall_med).abs() / overall_scale
    if groups is not None and not groups.empty:
        keys = [groups[c] for c in groups.columns]
        med = logv.groupby(keys, dropna=False).transform("median")
        mad = (logv - med).abs().groupby(keys, dropna=False).transform("median")
        size = logv.groupby(keys, dropna=False).transform("count")
        z_group = (logv - med).abs() / (1.4826 * mad).clip(lower=min_log_scale)
        z = z_group.where(size >= min_group_size, z)
    return (z > threshold).fillna(False)


def robust_outliers_levels(
    values: pd.Series,
    levels: Sequence[pd.DataFrame],
    threshold: float = 4.0,
    min_group_size: int = 20,
    min_log_scale: float = 0.05,
) -> tuple[pd.Series, pd.Series]:
    """Like robust_outliers, but with a fallback hierarchy instead of one global baseline.
    `levels` are groupings from most to least specific (for example area + type + sub-type
    + bedrooms + year, then type + sub-type + bedrooms + year, then type + year). Each value
    is judged within the first level whose group has at least `min_group_size` values. A
    value no level can judge is not flagged and is returned in the second series, so a
    thin segment is never compared with a different market or decade.
    Returns (flagged, not_judged)."""
    logv = np.log(values.where(values > 0))
    present = logv.notna()
    decided = pd.Series(False, index=values.index)
    flagged = pd.Series(False, index=values.index)
    for groups in levels:
        keys = [groups[c] for c in groups.columns]
        med = logv.groupby(keys, dropna=False).transform("median")
        mad = (logv - med).abs().groupby(keys, dropna=False).transform("median")
        size = logv.groupby(keys, dropna=False).transform("count")
        z = (logv - med).abs() / (1.4826 * mad).clip(lower=min_log_scale)
        use = ~decided & present & (size >= min_group_size)
        flagged |= (use & (z > threshold)).fillna(False)
        decided |= use
    return flagged.astype(bool), (present & ~decided).astype(bool)


def collect_reasons(flags: dict[str, pd.Series]) -> pd.Series:
    """Combine boolean flag series into a list of reason codes per row (None when clean)."""
    if not flags:
        raise ValueError("No flags given.")
    index = next(iter(flags.values())).index
    reasons = pd.Series([[] for _ in range(len(index))], index=index, dtype=object)
    for code, mask in flags.items():
        for i in mask[mask.fillna(False)].index:
            reasons.at[i].append(code)
    return reasons.map(lambda r: r or None)


def sample_rows(df: pd.DataFrame, mask: pd.Series, columns: Iterable[str], n: int = 5) -> list[dict]:
    """A few example rows for an ingestion issue (row number plus the named columns)."""
    cols = [c for c in columns if c in df.columns]
    picked = df.loc[mask.fillna(False), cols].head(n)
    return [
        {"row": int(i) + 2, **{c: (None if pd.isna(v) else str(v)) for c, v in r.items()}} for i, r in picked.iterrows()
    ]
