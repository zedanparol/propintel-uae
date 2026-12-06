"""POST /api/v1/investment/analyse: deterministic yield, cash-flow and return figures."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.errors import AppError
from app.core.rate_limit import limiter
from app.schemas.common import DISCLAIMER, Figure
from app.schemas.investment import InputValue, InvestmentRequest, InvestmentResponse, YearRow
from app.services.finance import FinancingInputs, InputError, InvestmentInputs, analyse

router = APIRouter(tags=["investment"])

ENGINE = "finance-engine/1"

FORMULAS = {
    "gross_yield_pct": "annual rent / purchase price x 100",
    "net_yield_pct": "(rent collected after vacancy - operating expenses) / total acquisition cost x 100",
    "total_acquisition_cost_aed": "purchase price + acquisition costs + loan fees",
    "operating_expenses_aed": "service charges + maintenance + other + management fee x rent collected",
    "annual_cash_flow_aed": "rent collected - operating expenses - debt service",
    "monthly_cash_flow_aed": "annual cash flow / 12",
    "break_even_occupancy_pct": "(fixed expenses + debt service) / (annual rent x (1 - management rate)) x 100",
    "cash_on_cash_return_pct": "year-1 cash flow / equity invested x 100",
    "projected_rent_collected_aed": "sum of rent collected over the holding period",
    "cumulative_cash_flow_aed": "sum of yearly cash flows over the holding period",
    "total_return_aed": "cumulative cash flow + net sale proceeds - equity invested",
}

LABELS = {
    "gross_yield_pct": ("Gross rental yield", "%"),
    "net_yield_pct": ("Net rental yield", "%"),
    "total_acquisition_cost_aed": ("Total acquisition cost", "AED"),
    "equity_invested_aed": ("Equity invested", "AED"),
    "rent_collected_aed": ("Rent collected, year 1", "AED"),
    "operating_expenses_aed": ("Operating expenses, year 1", "AED"),
    "net_operating_income_aed": ("Net operating income, year 1", "AED"),
    "annual_debt_service_aed": ("Debt service per year", "AED"),
    "annual_cash_flow_aed": ("Annual cash flow, year 1", "AED"),
    "monthly_cash_flow_aed": ("Monthly cash flow, year 1", "AED/month"),
    "break_even_occupancy_pct": ("Break-even occupancy", "%"),
    "cash_on_cash_return_pct": ("Cash-on-cash return", "%"),
    "projected_gross_rent_aed": ("Projected rent, holding period", "AED"),
    "projected_rent_collected_aed": ("Projected rent collected, holding period", "AED"),
    "cumulative_cash_flow_aed": ("Cumulative cash flow", "AED"),
    "exit_value_aed": ("Value at exit (your appreciation assumption)", "AED"),
    "net_sale_proceeds_aed": ("Net sale proceeds", "AED"),
    "total_return_aed": ("Estimated total return", "AED"),
    "total_return_pct": ("Estimated total return on equity", "%"),
}


def _warnings(result_dict: dict, req: InvestmentRequest) -> list[str]:
    w: list[str] = []
    if result_dict["annual_cash_flow_aed"] < 0:
        w.append("Cash flow is negative in year 1 under these assumptions.")
    be = result_dict["break_even_occupancy_pct"]
    if be is not None and be > 100:
        w.append("Break-even occupancy is above 100%: rent cannot cover costs even when fully let.")
    if req.appreciation_rate.value > 0:
        w.append("The exit value includes capital growth you assumed; growth is not guaranteed.")
    if req.annual_rent_aed.kind == "assumption":
        w.append("Annual rent is your assumption, not a registered rent.")
    return w


def to_inputs(req: InvestmentRequest) -> InvestmentInputs:
    """The finance engine's inputs from a request (values only; kinds stay on the request)."""
    fin = req.financing
    return InvestmentInputs(
        purchase_price_aed=req.purchase_price_aed.value,
        annual_rent_aed=req.annual_rent_aed.value,
        vacancy_rate=req.vacancy_rate.value,
        service_charges_aed=req.service_charges_aed.value,
        maintenance_aed=req.maintenance_aed.value,
        management_fee_rate=req.management_fee_rate.value,
        other_expenses_aed=req.other_expenses_aed.value,
        acquisition_costs_aed=req.acquisition_costs_aed.value,
        rent_growth_rate=req.rent_growth_rate.value,
        expense_growth_rate=req.expense_growth_rate.value,
        appreciation_rate=req.appreciation_rate.value,
        selling_cost_rate=req.selling_cost_rate.value,
        holding_years=req.holding_years,
        financing=FinancingInputs(**fin.model_dump()) if fin else None,
    )


@router.post(
    "/investment/analyse",
    response_model=InvestmentResponse,
    summary="Yield, cash flow and return for one investment scenario",
    dependencies=[Depends(limiter("default", "rate_limit_default"))],
)
def analyse_investment(req: InvestmentRequest) -> InvestmentResponse:
    """Deterministic calculation (no AI involved). Every input keeps the evidence kind
    you send (record, estimate or assumption); every output is `calculated`."""
    try:
        result = analyse(to_inputs(req))
    except InputError as exc:
        raise AppError(str(exc), code="invalid_inputs") from exc

    data = result.to_dict()
    results = {
        key: Figure(label=label, value=data[key], unit=unit, kind="calculated", formula=FORMULAS.get(key))
        for key, (label, unit) in LABELS.items()
    }
    inputs: dict[str, InputValue] = {
        name: getattr(req, name)
        for name in InvestmentRequest.model_fields
        if isinstance(getattr(req, name), InputValue)
    }
    return InvestmentResponse(
        inputs=inputs,
        results=results,
        projection=[YearRow(**row) for row in data["projection"]],
        warnings=_warnings(data, req),
        disclaimer=DISCLAIMER,
        engine=ENGINE,
    )
