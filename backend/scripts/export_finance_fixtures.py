"""Write shared/fixtures/finance_cases.json from the Python finance engine.

The front-end calculator test reads the same file and must reproduce every
expected value, which proves the two implementations agree. A backend test fails
if this file drifts from the engine, so regenerate it after a deliberate change:

    python backend/scripts/export_finance_fixtures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.finance import FinancingInputs, InvestmentInputs, analyse  # noqa: E402

OUT = ROOT / "shared" / "fixtures" / "finance_cases.json"

BASE = dict(
    purchase_price_aed=1_400_000,
    annual_rent_aed=95_000,
    vacancy_rate=0.05,
    service_charges_aed=18_000,
    maintenance_aed=4_000,
    management_fee_rate=0.05,
    other_expenses_aed=1_500,
    acquisition_costs_aed=60_000,
)

CASES: list[tuple[str, dict]] = [
    ("cash, no growth", BASE),
    ("cash, high vacancy, negative cash flow", {**BASE, "vacancy_rate": 0.35, "service_charges_aed": 40_000}),
    (
        "cash, growth and appreciation set by the user",
        {
            **BASE,
            "rent_growth_rate": 0.03,
            "expense_growth_rate": 0.02,
            "appreciation_rate": 0.02,
            "selling_cost_rate": 0.02,
        },
    ),
    (
        "financed 75% at 4.49% over 25 years",
        {
            **BASE,
            "financing": {
                "loan_amount_aed": 1_050_000,
                "interest_rate_annual": 0.0449,
                "term_years": 25,
                "loan_fees_aed": 7_500,
            },
        },
    ),
    (
        "financed, loan term shorter than holding period",
        {
            **BASE,
            "holding_years": 7,
            "financing": {"loan_amount_aed": 300_000, "interest_rate_annual": 0.05, "term_years": 5},
        },
    ),
    ("zero rent", {**BASE, "annual_rent_aed": 0}),
    (
        "studio-sized values",
        dict(
            purchase_price_aed=480_000,
            annual_rent_aed=42_000,
            vacancy_rate=0.08,
            service_charges_aed=9_500,
            maintenance_aed=1_500,
            management_fee_rate=0.06,
            acquisition_costs_aed=21_000,
        ),
    ),
]


def build(spec: dict) -> InvestmentInputs:
    fin = spec.get("financing")
    return InvestmentInputs(**{**spec, "financing": FinancingInputs(**fin) if fin else None})


def main() -> None:
    cases = []
    for name, spec in CASES:
        result = analyse(build(spec)).to_dict()
        cases.append({"name": name, "inputs": spec, "expected": result})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "description": (
            "Shared finance fixtures: the backend engine and the front-end calculator must both reproduce these values."
        ),
        "tolerance": {"relative": 1e-9, "absolute_aed": 0.005},
        "cases": cases,
    }
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(cases)} cases to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
