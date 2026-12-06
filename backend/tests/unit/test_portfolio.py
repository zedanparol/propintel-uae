"""Portfolio Simulator and Data Sources catalogue."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.finance import FinancingInputs, InputError, InvestmentInputs, analyse
from app.services.portfolio import Scenario, apply_scenario, simulate

client = TestClient(app)

JVC = InvestmentInputs(purchase_price_aed=750_000, annual_rent_aed=60_000, vacancy_rate=0.05, service_charges_aed=9_000)
MARINA = InvestmentInputs(
    purchase_price_aed=1_800_000,
    annual_rent_aed=120_000,
    service_charges_aed=30_000,
    maintenance_aed=4_000,
    financing=FinancingInputs(loan_amount_aed=1_200_000, interest_rate_annual=0.045, term_years=25),
)


def test_neutral_scenario_equals_base_and_totals_add_up() -> None:
    base, scen, notes = simulate([JVC, MARINA], Scenario(), holding_years=5)
    assert base.totals == scen.totals
    assert notes == [[], []]
    a, b = analyse(JVC), analyse(MARINA)
    t = base.totals
    assert t.annual_cash_flow_aed == pytest.approx(a.annual_cash_flow_aed + b.annual_cash_flow_aed)
    assert t.gross_yield_pct == pytest.approx(180_000 / 2_550_000 * 100)
    assert t.net_yield_pct == pytest.approx(
        (a.net_operating_income_aed + b.net_operating_income_aed)
        / (a.total_acquisition_cost_aed + b.total_acquisition_cost_aed)
        * 100
    )
    assert t.cash_on_cash_return_pct == pytest.approx(t.annual_cash_flow_aed / t.equity_invested_aed * 100)
    assert [y.year for y in base.years] == [1, 2, 3, 4, 5]
    assert base.years[-1].cumulative_cash_flow_aed == pytest.approx(t.cumulative_cash_flow_aed)


def test_scenario_changes_inputs_not_formulas() -> None:
    s = Scenario(rent_change=-0.1, vacancy_change_points=0.05, expense_change=0.2, interest_rate_change_points=0.01)
    changed, notes = apply_scenario(MARINA, s)
    assert changed.annual_rent_aed == pytest.approx(108_000)
    assert changed.vacancy_rate == pytest.approx(0.05)
    assert changed.service_charges_aed == pytest.approx(36_000)
    assert changed.maintenance_aed == pytest.approx(4_800)
    assert changed.financing is not None and changed.financing.interest_rate_annual == pytest.approx(0.055)
    assert changed.appreciation_rate == 0  # growth is never assumed
    assert notes == []
    base, scen, _ = simulate([MARINA], s, holding_years=5)
    assert scen.totals.annual_cash_flow_aed < base.totals.annual_cash_flow_aed
    assert scen.results[0] == analyse(changed)


def test_limits_are_reported_not_hidden() -> None:
    _, notes = apply_scenario(JVC, Scenario(vacancy_change_points=0.95))
    assert notes == ["vacancy limited to 95%"]
    _, notes = apply_scenario(JVC, Scenario(vacancy_change_points=-0.5))
    assert notes == ["vacancy limited to 0%"]


def test_bad_inputs_name_the_property() -> None:
    bad = InvestmentInputs(purchase_price_aed=0, annual_rent_aed=1)
    with pytest.raises(InputError, match="Property 2"):
        simulate([JVC, bad], Scenario(), holding_years=5)
    with pytest.raises(InputError):
        simulate([], Scenario(), holding_years=5)


def test_portfolio_endpoint() -> None:
    body = {
        "properties": [
            {
                "name": "1 bed, JVC",
                "investment": {"purchase_price_aed": {"value": 750000}, "annual_rent_aed": {"value": 60000}},
            },
            {
                "name": "Villa",
                "investment": {
                    "purchase_price_aed": {"value": 3000000},
                    "annual_rent_aed": {"value": 150000},
                    "appreciation_rate": {"value": 0.03},
                },
            },
        ],
        "scenario": {"rent_change": -0.2},
        "holding_years": 7,
    }
    r = client.post("/api/v1/investment/portfolio", json=body)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["scenario_is_neutral"] is False
    assert len(j["base"]["years"]) == 7
    assert j["base"]["totals"]["gross_yield_pct"] == pytest.approx(210_000 / 3_750_000 * 100)
    assert j["scenario"]["totals"]["gross_rent_aed"] == pytest.approx(168_000)
    assert [p["name"] for p in j["properties"]] == ["1 bed, JVC", "Villa"]
    assert any("growth is not guaranteed" in w for w in j["warnings"])
    assert any("2 of 2 rents are your assumptions" in w for w in j["warnings"])

    r = client.post("/api/v1/investment/portfolio", json={**body, "scenario": {"rent_change": 5}})
    assert r.status_code == 422
    r = client.post("/api/v1/investment/portfolio", json={"properties": []})
    assert r.status_code == 422


def test_data_sources_reads_local_provenance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.data_sources import catalogue

    raw = tmp_path / "raw" / "world_bank" / "worldbank"
    raw.mkdir(parents=True)
    (raw / "f.json.provenance.json").write_text(
        json.dumps(
            {"source_key": "world_bank", "dataset": "worldbank", "original_filename": "f.json", "sha256": "ab" * 32}
        )
    )
    out = tmp_path / "processed" / "worldbank" / "v1"
    out.mkdir(parents=True)
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "source_key": "world_bank",
                "dataset": "worldbank",
                "reporting_period_start": "2000-01-01",
                "reporting_period_end": "2024-01-01",
                "report": {"status": "succeeded", "counts": {"raw_rows": 10, "stored_rows": 8}, "issues": []},
            }
        )
    )
    (tmp_path / "raw" / "junk").mkdir()
    (tmp_path / "raw" / "junk" / "x").mkdir()
    (tmp_path / "raw" / "junk" / "x" / "bad.provenance.json").write_text("{not json")

    c = catalogue(tmp_path)
    by = {s["key"]: s for s in c["sources"]}
    wb = by["world_bank"]["local"]
    assert wb["state"] == "imported"
    assert wb["imports"][0]["stored_rows"] == 8 and wb["imports"][0]["period_end"] == "2024-01-01"
    assert wb["raw_files"][0]["sha256"] == "ab" * 6
    assert by["dld_sales"]["local"] == {"state": "not_imported", "raw_files": [], "imports": []}
    assert c["summary"]["imported"] == 1

    empty = catalogue(tmp_path / "missing")
    assert empty["summary"]["imported"] == 0

    r = client.get("/api/v1/data/sources")
    assert r.status_code == 200
    assert len(r.json()["sources"]) == len(by)
