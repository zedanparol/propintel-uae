from __future__ import annotations

import pytest

from app.services.cpi import CpiError, chain_link, inflation_rate, real_price, rebase


def test_real_price_formula() -> None:
    # AED 1,000,000 paid when CPI was 80, expressed in reference-period AED (CPI 100).
    assert real_price(1_000_000, cpi_at_price=80, cpi_reference=100) == pytest.approx(1_250_000)
    assert real_price(1_000_000, cpi_at_price=100, cpi_reference=100) == pytest.approx(1_000_000)


def test_real_price_rejects_non_positive_cpi() -> None:
    with pytest.raises(CpiError):
        real_price(1_000_000, cpi_at_price=0, cpi_reference=100)


def test_rebase_sets_base_period_to_100() -> None:
    out = rebase({"2020": 95.0, "2021": 100.0, "2022": 104.0}, "2020")
    assert out["2020"] == pytest.approx(100.0)
    assert out["2022"] == pytest.approx(104.0 / 95.0 * 100)


def test_chain_link_uses_overlap_ratio_and_keeps_published_values() -> None:
    old = {"2013": 90.0, "2014": 95.0}  # older base
    new = {"2014": 100.0, "2015": 102.0}  # newer base
    linked, factor = chain_link(old, new, "2014")
    assert factor == pytest.approx(100.0 / 95.0)
    assert linked["2013"] == pytest.approx(90.0 * 100.0 / 95.0)
    assert linked["2014"] == 100.0  # published value of the new series wins
    assert list(linked) == ["2013", "2014", "2015"]


def test_inflation_rate() -> None:
    assert inflation_rate({"2023": 100.0, "2024": 103.0}, "2024", "2023") == pytest.approx(3.0)
