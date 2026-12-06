from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.pipelines.normalize import (
    SQFT_PER_SQM,
    area_key,
    clean_text,
    collect_reasons,
    deduplicate,
    detect_date_format,
    parse_amount,
    parse_bedrooms,
    parse_dates,
    robust_outliers,
    sample_rows,
    sqm_to_sqft,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Studio", (0, None)),
        ("1 B/R", (1, None)),
        ("2 b/r", (2, None)),
        ("3BR", (3, None)),
        ("4 Bedrooms", (4, None)),
        ("PENTHOUSE", (None, "not_a_bedroom_count")),
        ("Office", (None, "not_a_bedroom_count")),
        ("99 B/R", (None, "implausible_bedrooms")),
        (None, (None, None)),
        ("  ", (None, None)),
    ],
)
def test_parse_bedrooms(raw: object, expected: tuple) -> None:
    assert parse_bedrooms(raw) == expected


def test_area_key_ignores_case_quotes_spacing_and_accents() -> None:
    assert area_key("Me’Aisem First") == area_key("ME'AISEM  FIRST") == "me aisem first"
    assert area_key("Al Barsha South Fourth") == "al barsha south fourth"
    assert area_key("Café District") == "cafe district"
    assert area_key("  ") is None


def test_clean_text_treats_placeholders_as_missing() -> None:
    assert clean_text(" N/A ") is None
    assert clean_text(float("nan")) is None
    assert clean_text("  Dubai   Marina ") == "Dubai Marina"


def test_square_metres_to_square_feet() -> None:
    assert sqm_to_sqft(100) == pytest.approx(1076.391, rel=1e-6)
    assert pytest.approx(10.7639104) == SQFT_PER_SQM


def test_parse_amount_handles_currency_text_and_bad_values() -> None:
    s = pd.Series(["AED 1,250,000.00", "980000", "Dhs 15,000", "n/a", ""])
    out = parse_amount(s)
    assert out.iloc[0] == 1_250_000 and out.iloc[1] == 980_000 and out.iloc[2] == 15_000
    assert np.isnan(out.iloc[3]) and np.isnan(out.iloc[4])


def test_detect_date_format_prefers_the_unambiguous_reading() -> None:
    s = pd.Series(["03-02-2024", "25-12-2023", "14-01-2024"])  # day 25 rules out month-first
    fmt = detect_date_format(s)
    assert fmt == "%d-%m-%Y"
    assert parse_dates(s, fmt).iloc[0] == pd.Timestamp("2024-02-03")


def test_detect_date_format_refuses_to_guess_when_ambiguous() -> None:
    with pytest.raises(ValueError, match="Ambiguous"):
        detect_date_format(pd.Series(["03/02/2024", "04/05/2023"]))


def test_iso_dates_detected() -> None:
    assert detect_date_format(pd.Series(["2024-03-15", "2023-12-01"])) == "%Y-%m-%d"


def test_deduplicate_separates_exact_and_conflicting_duplicates() -> None:
    df = pd.DataFrame(
        {"id": ["a", "a", "b", "b", "c"], "amount": [1, 1, 2, 3, 4]}  # a = exact dup, b = conflicting
    )
    out, rep = deduplicate(df, "id")
    assert rep.exact_duplicates == 1 and rep.conflicting_keys == 1 and rep.kept == 3
    assert list(out["id"]) == ["a", "b", "c"]


def test_robust_outliers_flags_extremes_within_groups() -> None:
    rng = np.random.default_rng(7)
    normal = pd.Series(rng.normal(1500, 150, 200))
    values = pd.concat([normal, pd.Series([15, 150_000])], ignore_index=True)  # two absurd price-per-sqft values
    groups = pd.DataFrame({"segment": ["flat"] * len(values)})
    flags = robust_outliers(values, groups)
    assert bool(flags.iloc[-1]) and bool(flags.iloc[-2])
    assert flags.iloc[:200].mean() < 0.02  # ordinary values are not flagged


def test_small_groups_fall_back_to_overall_distribution() -> None:
    values = pd.Series([1000.0] * 50 + [1100.0, 900.0, 50_000.0])
    groups = pd.DataFrame({"segment": ["big"] * 50 + ["tiny"] * 3})
    flags = robust_outliers(values, groups, min_group_size=20)
    assert bool(flags.iloc[-1]) and not bool(flags.iloc[-2])


def test_collect_reasons_and_sample_rows() -> None:
    df = pd.DataFrame({"amount": [0, 10, -5], "id": ["x", "y", "z"]})
    reasons = collect_reasons({"non_positive_amount": df["amount"] <= 0, "negative": df["amount"] < 0})
    assert reasons.tolist() == [["non_positive_amount"], None, ["non_positive_amount", "negative"]]
    rows = sample_rows(df, df["amount"] <= 0, ["id", "amount"])
    assert rows[0] == {"row": 2, "id": "x", "amount": "0"}
