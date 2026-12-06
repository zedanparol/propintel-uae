"""How the analyst reads prices, rents and places from a question (app.agents.intent)."""

from __future__ import annotations

import pytest

from app.agents.intent import parse


@pytest.mark.parametrize(
    ("question", "price", "rent"),
    [
        (
            "Is a 2 bedroom apartment in Dubai Marina for 1.8 million AED a good investment if rent is 120000 a year?",
            1_800_000,
            120_000,
        ),
        ("Analyse rental yield for a property costing AED 1.4 million with rent of AED 90,000.", 1_400_000, 90_000),
        ("Analyse rental yield for AED 2,000,000 with rent of AED 100,000", 2_000_000, 100_000),
        # a monthly rent is turned into an annual one
        ("What yield would I get on a JVC studio bought for 650k renting at 4,500 per month?", 650_000, 54_000),
        ("Villa in Arabian Ranches at AED 3.2m, rented for AED 210k", 3_200_000, 210_000),
        ("Compare JVC and Dubai Hills Estate for a 1 bed flat at AED 900,000", 900_000, None),
        # sizes and years are not money
        ("Price trends in Business Bay over the last 5 years for 1,200 sq ft flats", None, None),
        ("How did prices change since 2019 in Downtown Dubai?", None, None),
    ],
)  # fmt: skip
def test_price_and_rent(question: str, price: float | None, rent: float | None) -> None:
    intent = parse(question)
    assert intent.price_aed == price
    assert intent.annual_rent_aed == rent


def test_sentence_openers_are_not_communities() -> None:
    assert parse("Price trends in Business Bay over the last 5 years").communities == ["Business Bay"]
    assert parse("Villa in Arabian Ranches at AED 3.2m").communities == ["Arabian Ranches"]
    assert parse("Price trends in Business Bay").analyses == ["research", "market"]


def test_cpi_span_follows_the_question(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.agents import tools
    from app.agents.evidence import Ledger

    series = {
        "series": [
            {
                "key": "world_bank_fp_cpi_totl",
                "source": "World Bank",
                "dataset_version": "test",
                "points": [{"period": str(y), "value": 100.0 + (y - 2010)} for y in range(2010, 2026)],
            }
        ]
    }
    monkeypatch.setattr(tools.economics, "series", lambda: series)
    ten, default = Ledger(), Ledger()
    assert tools.cpi_evidence(ten, "market", None, None, 10).ok
    assert tools.cpi_evidence(default, "market", None, None).ok
    assert [e.period for e in ten.items if e.kind == "record"] == ["2015", "2025"]
    assert [e.period for e in default.items if e.kind == "record"] == ["2022", "2025"]
