"""PDF investment reports: every section present, missing data stated, figures from the tools."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import pypdf
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.pipelines.run import ingest_file
from app.reports import gather as gather_module
from app.reports.gather import PropertyDetails, Section, _signal, gather
from app.services import market
from app.services.finance import FinancingInputs, InvestmentInputs, analyse
from tests.unit.test_dubai_data_layouts import _dd_rent, _dd_sale

SECTIONS = [
    "1. Investment summary",
    "2. Property details",
    "3. Comparable historical transactions",
    "4. Estimated valuation",
    "5. Rental analysis",
    "6. Gross and net yield",
    "7. Financial assumptions",
    "8. 5-year scenario",
    "9. Market trends",
    "10. Risk analysis",
    "11. Data sources",
    "12. Model and data limitations",
    "13. Report date and disclaimer",
]

BODY = {
    "property": {"community": "Synthetic Area One", "property_type": "Unit", "bedrooms": 1, "size_sqft": 780},
    "investment": {
        "purchase_price_aed": {"value": 1_250_000},
        "annual_rent_aed": {"value": 85_000},
        "vacancy_rate": {"value": 0.05},
        "service_charges_aed": {"value": 15_000},
        "maintenance_aed": {"value": 3_000},
        "acquisition_costs_aed": {"value": 52_000},
        "financing": {"loan_amount_aed": 900_000, "interest_rate_annual": 0.05, "term_years": 25},
        "holding_years": 5,
    },
}


def _text(pdf_bytes: bytes) -> str:
    return "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf_bytes)).pages)


@pytest.fixture
def empty_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "data"
    monkeypatch.setattr(market, "get_settings", lambda: Settings(data_dir=data))
    monkeypatch.setattr(gather_module, "get_settings", lambda: Settings(data_dir=data))
    market._read.cache_clear()
    return data


def test_report_pdf_has_every_section_and_says_what_is_missing(empty_data: Path) -> None:
    r = TestClient(app).post("/api/v1/reports/generate", json=BODY)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith('attachment; filename="propintel-report-synthetic-area-one-')
    text = _text(r.content)
    for heading in SECTIONS:
        assert heading in text, heading
    assert "No DLD transactions are imported yet, so there are no comparable sales." in text
    assert "not a certified property valuation" in text
    # figures come from the finance engine
    expected = analyse(
        InvestmentInputs(
            purchase_price_aed=1_250_000,
            annual_rent_aed=85_000,
            vacancy_rate=0.05,
            service_charges_aed=15_000,
            maintenance_aed=3_000,
            acquisition_costs_aed=52_000,
            financing=FinancingInputs(900_000, 0.05, 25),
        )
    )
    assert f"{expected.gross_yield_pct:,.2f}%" in text and f"{expected.net_yield_pct:,.2f}%" in text


def test_report_uses_registered_sales_and_rents_when_imported(empty_data: Path, tmp_path: Path) -> None:
    sales = [_dd_sale(i) for i in range(40)]
    rents = [_dd_rent(i, ejari_property_sub_type_en="1 bed room+hall") for i in range(35)]
    pd.DataFrame(sales).to_csv(tmp_path / "s.csv", index=False)
    pd.DataFrame(rents).to_csv(tmp_path / "r.csv", index=False)
    ingest_file("sales", tmp_path / "s.csv", source_key="dubai_data_dld", data_dir=empty_data)
    ingest_file("rents", tmp_path / "r.csv", source_key="dubai_data_dld", data_dir=empty_data)
    market._read.cache_clear()

    inputs = InvestmentInputs(purchase_price_aed=1_250_000, annual_rent_aed=85_000)
    d = gather(PropertyDetails("Synthetic Area One", "Unit", 1, 780), inputs, {})
    assert d.comparables.available and d.comparables.data["count"] == 40 and len(d.comparables.data["rows"]) == 12
    assert d.rents.available and d.rents.data["median_annual_rent_aed"] == 85_000
    assert any(s["name"] == market.SALES_SOURCE for s in d.sources)
    # costs left at zero are flagged; the rent matches the records, so no "above upper quartile" flag
    titles = {x.title for x in d.risks}
    assert "Costs not entered" in titles and "Rent above most registered contracts" not in titles


def test_sensitivity_and_risk_rules() -> None:
    i = InvestmentInputs(
        purchase_price_aed=2_000_000,
        annual_rent_aed=80_000,
        service_charges_aed=30_000,
        financing=FinancingInputs(1_500_000, 0.06, 25),
        appreciation_rate=0.03,
    )
    d = gather(PropertyDetails(), i, {})
    names = [s["scenario"] for s in d.sensitivity]
    assert names == [
        "Your assumptions",
        "Rent 10% lower",
        "Vacancy 5 points higher",
        "Interest rate 1 point higher",
        "Value at exit 10% lower",
    ]
    assert d.sensitivity[1]["net_yield_pct"] < d.sensitivity[0]["net_yield_pct"]
    titles = {x.title for x in d.risks}
    assert {
        "Negative cash flow",
        "Borrowing costs more than the property yields",
        "Return depends on assumed growth",
    } <= titles
    assert not d.comparables.available and "community" in (d.comparables.reason or "").lower()


def test_price_signal_wording_follows_the_design_plan() -> None:
    val = Section(
        True,
        data={
            "interval": {"value_low_aed": 1_000_000, "value_high_aed": 1_200_000, "level": 0.8},
            "comparable_sales": 64,
        },
    )
    assert _signal(900_000, val)["label"] == "Potentially undervalued"
    assert _signal(1_100_000, val)["label"] == "Fairly priced"
    above = _signal(1_300_000, val)
    assert above["label"] == "Potentially overpriced" and "80% interval, 64 comparable sales" in above["text"]
    assert _signal(1_100_000, Section(False, "no model")) is None


def test_report_rejects_bad_inputs() -> None:
    bad = {**BODY, "investment": {**BODY["investment"], "purchase_price_aed": {"value": 0}}}
    r = TestClient(app).post("/api/v1/reports/generate", json=bad)
    assert r.status_code in (400, 422)
