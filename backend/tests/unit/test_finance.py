"""Finance engine: hand-calculated cases, edge cases and invariants."""

from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.services.finance import (
    FinancingInputs,
    InputError,
    InvestmentInputs,
    analyse,
    loan_balance,
    monthly_payment,
)

CASH = InvestmentInputs(
    purchase_price_aed=1_000_000,
    annual_rent_aed=70_000,
    vacancy_rate=0.05,
    service_charges_aed=15_000,
    maintenance_aed=5_000,
    management_fee_rate=0.05,
    other_expenses_aed=2_000,
    acquisition_costs_aed=40_000,
)


def test_cash_purchase_hand_calculated() -> None:
    r = analyse(CASH)
    # 1,000,000 + 40,000
    assert r.total_acquisition_cost_aed == 1_040_000
    # 70,000 / 1,000,000
    assert r.gross_yield_pct == pytest.approx(7.0)
    # collected 66,500; management 3,325; opex 25,325; NOI 41,175
    assert r.rent_collected_aed == pytest.approx(66_500)
    assert r.operating_expenses_aed == pytest.approx(25_325)
    assert r.net_operating_income_aed == pytest.approx(41_175)
    # 41,175 / 1,040,000
    assert r.net_yield_pct == pytest.approx(3.9591346, rel=1e-6)
    assert r.annual_cash_flow_aed == pytest.approx(41_175)
    assert r.monthly_cash_flow_aed == pytest.approx(3_431.25)
    # fixed 22,000 / (70,000 x 0.95)
    assert r.break_even_occupancy_pct == pytest.approx(33.0827068, rel=1e-6)
    assert r.cash_on_cash_return_pct is None  # no financing inputs
    assert r.projected_gross_rent_aed == pytest.approx(350_000)
    assert r.projected_rent_collected_aed == pytest.approx(332_500)
    assert r.cumulative_cash_flow_aed == pytest.approx(205_875)
    # no appreciation assumed: exit value equals the purchase price
    assert r.exit_value_aed == pytest.approx(1_000_000)
    assert r.total_return_aed == pytest.approx(165_875)
    assert len(r.projection) == 5


def test_financed_purchase_zero_interest_hand_calculated() -> None:
    inputs = InvestmentInputs(
        **{
            **CASH.__dict__,
            "financing": FinancingInputs(
                loan_amount_aed=500_000, interest_rate_annual=0.0, term_years=25, loan_fees_aed=2_500
            ),
        }
    )
    r = analyse(inputs)
    assert r.total_acquisition_cost_aed == pytest.approx(1_042_500)
    assert r.equity_invested_aed == pytest.approx(542_500)
    assert r.annual_debt_service_aed == pytest.approx(20_000)  # 500,000 / 300 months x 12
    assert r.annual_cash_flow_aed == pytest.approx(21_175)
    assert r.cash_on_cash_return_pct == pytest.approx(3.9032258, rel=1e-6)
    assert r.break_even_occupancy_pct == pytest.approx(63.1578947, rel=1e-6)  # (22,000 + 20,000) / 66,500
    assert r.projection[-1].loan_balance_aed == pytest.approx(400_000)
    assert r.net_sale_proceeds_aed == pytest.approx(600_000)
    assert r.total_return_aed == pytest.approx(163_375)


def test_mortgage_payment_matches_published_amortisation() -> None:
    # AED 800,000 over 25 years at 4.5%: the standard annuity formula gives 4,446.66 a month.
    assert round(monthly_payment(800_000, 0.045, 25), 2) == 4446.66
    assert loan_balance(800_000, 0.045, 25, 0) == pytest.approx(800_000)
    assert loan_balance(800_000, 0.045, 25, 300) == pytest.approx(0, abs=1e-6)


def test_growth_rates_compound_and_appreciation_is_opt_in() -> None:
    grown = analyse(InvestmentInputs(**{**CASH.__dict__, "rent_growth_rate": 0.03, "appreciation_rate": 0.02}))
    assert grown.projection[1].gross_rent_aed == pytest.approx(70_000 * 1.03)
    assert grown.exit_value_aed == pytest.approx(1_000_000 * 1.02**5)
    flat = analyse(CASH)
    assert flat.exit_value_aed == CASH.purchase_price_aed


def test_negative_cash_flow_is_reported_not_hidden() -> None:
    r = analyse(
        InvestmentInputs(
            purchase_price_aed=2_000_000, annual_rent_aed=40_000, vacancy_rate=0.2, service_charges_aed=45_000
        )
    )
    assert r.annual_cash_flow_aed < 0
    assert r.break_even_occupancy_pct is not None and r.break_even_occupancy_pct > 100


def test_zero_rent_has_no_break_even() -> None:
    r = analyse(InvestmentInputs(purchase_price_aed=500_000, annual_rent_aed=0))
    assert r.gross_yield_pct == 0
    assert r.break_even_occupancy_pct is None


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"purchase_price_aed": 0}, "Purchase price"),
        ({"vacancy_rate": 1.2}, "Vacancy rate"),
        ({"annual_rent_aed": -1}, "Annual rent"),
        ({"holding_years": 0}, "Holding period"),
        (
            {"financing": FinancingInputs(loan_amount_aed=2_000_000, interest_rate_annual=0.04, term_years=25)},
            "Loan amount",
        ),
    ],
)
def test_invalid_inputs_raise_plain_messages(change: dict, message: str) -> None:
    with pytest.raises(InputError, match=message):
        analyse(InvestmentInputs(**{**CASH.__dict__, **change}))


@given(
    price=st.floats(min_value=100_000, max_value=50_000_000),
    rent=st.floats(min_value=0, max_value=3_000_000),
    vacancy=st.floats(min_value=0, max_value=0.9),
    fixed=st.floats(min_value=0, max_value=500_000),
    mgmt=st.floats(min_value=0, max_value=0.2),
    acq=st.floats(min_value=0, max_value=2_000_000),
)
def test_invariants(price: float, rent: float, vacancy: float, fixed: float, mgmt: float, acq: float) -> None:
    r = analyse(
        InvestmentInputs(
            purchase_price_aed=price,
            annual_rent_aed=rent,
            vacancy_rate=vacancy,
            service_charges_aed=fixed,
            management_fee_rate=mgmt,
            acquisition_costs_aed=acq,
        )
    )
    # Net yield can never exceed gross yield: costs and vacancy only subtract.
    assert r.net_yield_pct <= r.gross_yield_pct + 1e-9
    # Monthly cash flow is exactly one twelfth of the annual figure.
    assert math.isclose(r.monthly_cash_flow_aed * 12, r.annual_cash_flow_aed, rel_tol=1e-12, abs_tol=1e-9)
    # Cumulative cash flow is the sum of the yearly rows.
    assert math.isclose(
        r.cumulative_cash_flow_aed, sum(y.cash_flow_aed for y in r.projection), rel_tol=1e-9, abs_tol=1e-6
    )
