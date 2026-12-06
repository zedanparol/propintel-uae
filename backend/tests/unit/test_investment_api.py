from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.main import app

client = TestClient(app)

PAYLOAD = {
    "purchase_price_aed": {
        "value": 1_000_000,
        "kind": "estimate",
        "provenance": {"source": "PropIntel valuation model"},
    },
    "annual_rent_aed": {
        "value": 70_000,
        "kind": "record",
        "provenance": {"source": "DLD rental contracts", "sample_size": 412},
    },
    "vacancy_rate": {"value": 0.05},
    "service_charges_aed": {"value": 15_000},
    "maintenance_aed": {"value": 5_000},
    "management_fee_rate": {"value": 0.05},
    "other_expenses_aed": {"value": 2_000},
    "acquisition_costs_aed": {"value": 40_000},
}


@pytest.fixture(autouse=True)
def _fresh_limits() -> None:
    rate_limit.store.reset()


def test_analyse_returns_calculated_figures_with_formulas() -> None:
    r = client.post("/api/v1/investment/analyse", json=PAYLOAD)
    assert r.status_code == 200, r.text
    body = r.json()
    gross = body["results"]["gross_yield_pct"]
    assert gross["value"] == pytest.approx(7.0) and gross["kind"] == "calculated" and gross["formula"]
    assert body["results"]["net_yield_pct"]["value"] == pytest.approx(3.9591346, rel=1e-6)
    assert all(f["kind"] == "calculated" for f in body["results"].values())
    assert len(body["projection"]) == 5
    assert "not an official" in body["disclaimer"]


def test_input_evidence_kinds_are_echoed_unchanged() -> None:
    body = client.post("/api/v1/investment/analyse", json=PAYLOAD).json()
    assert body["inputs"]["annual_rent_aed"]["kind"] == "record"
    assert body["inputs"]["purchase_price_aed"]["kind"] == "estimate"
    assert body["inputs"]["vacancy_rate"]["kind"] == "assumption"


def test_record_input_without_a_source_is_rejected() -> None:
    bad = {**PAYLOAD, "annual_rent_aed": {"value": 70_000, "kind": "record"}}
    r = client.post("/api/v1/investment/analyse", json=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_engine_level_validation_returns_plain_message() -> None:
    bad = {**PAYLOAD, "financing": {"loan_amount_aed": 5_000_000, "interest_rate_annual": 0.04, "term_years": 25}}
    r = client.post("/api/v1/investment/analyse", json=bad)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_inputs"
    assert "Loan amount cannot exceed the purchase price" in r.json()["error"]["message"]


def test_unknown_fields_are_rejected() -> None:
    r = client.post("/api/v1/investment/analyse", json={**PAYLOAD, "surprise": 1})
    assert r.status_code == 422


def test_warnings_flag_assumed_growth_and_negative_cash_flow() -> None:
    risky = {
        **PAYLOAD,
        "annual_rent_aed": {"value": 20_000},  # costs 22,950 > collected 19,000
        "appreciation_rate": {"value": 0.03},
    }
    warnings = client.post("/api/v1/investment/analyse", json=risky).json()["warnings"]
    assert any("negative" in w for w in warnings)
    assert any("growth is not guaranteed" in w for w in warnings)
    assert any("your assumption" in w for w in warnings)
