"""POST /api/v1/investment/portfolio: the Portfolio Simulator. Several properties, one shared
holding period, and a scenario (rent, vacancy, expenses, capital growth, interest rate) applied
to all of them. Deterministic: every figure comes from the finance engine."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.endpoints.investment import ENGINE, FORMULAS, to_inputs
from app.core.errors import AppError
from app.core.rate_limit import limiter
from app.schemas.common import DISCLAIMER
from app.schemas.investment import InvestmentRequest
from app.services.finance import InputError, InvestmentResult
from app.services.portfolio import MAX_PROPERTIES, PortfolioRun, Scenario, simulate

router = APIRouter(tags=["investment"])

PORTFOLIO_FORMULAS = {
    **FORMULAS,
    "gross_yield_pct": "sum of annual rents / sum of purchase prices x 100",
    "net_yield_pct": "sum of net operating income / sum of total acquisition costs x 100",
    "cash_on_cash_return_pct": "sum of year-1 cash flows / sum of equity invested x 100",
    "total_return_pct": "sum of estimated total returns / sum of equity invested x 100",
}


class PortfolioProperty(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    investment: InvestmentRequest


class ScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rent_change: float = Field(0, ge=-0.9, le=1, description="-0.1 means rents 10% lower")
    vacancy_change_points: float = Field(0, ge=-0.95, le=0.95, description="0.05 means vacancy 5 points higher")
    expense_change: float = Field(0, ge=-0.9, le=2, description="Applies to service charges, maintenance and other")
    appreciation_rate: float | None = Field(
        None, ge=-0.5, le=0.5, description="Replaces every property's capital growth; null keeps each one's own"
    )
    interest_rate_change_points: float = Field(0, ge=-0.3, le=0.3, description="0.01 means loans 1 point dearer")


class PortfolioRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "properties": [
                    {
                        "name": "1 bed, JVC",
                        "investment": {
                            "purchase_price_aed": {"value": 750000},
                            "annual_rent_aed": {"value": 60000},
                            "vacancy_rate": {"value": 0.05},
                            "service_charges_aed": {"value": 9000},
                        },
                    }
                ],
                "scenario": {"rent_change": -0.1, "vacancy_change_points": 0.05},
                "holding_years": 5,
            }
        },
    )

    properties: list[PortfolioProperty] = Field(min_length=1, max_length=MAX_PROPERTIES)
    scenario: ScenarioRequest = Field(default_factory=ScenarioRequest)
    holding_years: int = Field(5, ge=1, le=30)


class RunOut(BaseModel):
    totals: dict[str, float | int | None]
    years: list[dict[str, float | int]]


class PropertyOut(BaseModel):
    name: str
    rent_kind: str
    price_kind: str
    base: dict[str, float | None]
    scenario: dict[str, float | None]
    scenario_notes: list[str]


class PortfolioResponse(BaseModel):
    base: RunOut
    scenario: RunOut
    scenario_applied: ScenarioRequest
    scenario_is_neutral: bool
    properties: list[PropertyOut]
    formulas: dict[str, str]
    warnings: list[str]
    disclaimer: str
    engine: str


PROPERTY_KEYS = (
    "total_acquisition_cost_aed",
    "equity_invested_aed",
    "gross_yield_pct",
    "net_yield_pct",
    "annual_cash_flow_aed",
    "monthly_cash_flow_aed",
    "break_even_occupancy_pct",
    "cumulative_cash_flow_aed",
    "exit_value_aed",
    "total_return_aed",
)


def _pick(r: InvestmentResult) -> dict[str, float | None]:
    d = r.to_dict()
    return {k: d[k] for k in PROPERTY_KEYS}


def _run(run: PortfolioRun) -> RunOut:
    return RunOut(totals=asdict(run.totals), years=[asdict(y) for y in run.years])


def _warnings(req: PortfolioRequest, base: PortfolioRun, scen: PortfolioRun) -> list[str]:
    w: list[str] = []
    for label, run in (("your assumptions", base), ("the scenario", scen)):
        t = run.totals
        if t.annual_cash_flow_aed < 0:
            w.append(f"The portfolio's year-1 cash flow is negative under {label}.")
        elif t.properties_with_negative_cash_flow:
            n = t.properties_with_negative_cash_flow
            w.append(f"{n} propert{'y has' if n == 1 else 'ies have'} negative year-1 cash flow under {label}.")
    growth = req.scenario.appreciation_rate
    if growth is not None and growth > 0 or any(p.investment.appreciation_rate.value > 0 for p in req.properties):
        w.append("Exit values include capital growth you assumed; growth is not guaranteed.")
    assumed = sum(1 for p in req.properties if p.investment.annual_rent_aed.kind == "assumption")
    if assumed:
        w.append(f"{assumed} of {len(req.properties)} rents are your assumptions, not registered rents.")
    return w


@router.post(
    "/investment/portfolio",
    response_model=PortfolioResponse,
    summary="Portfolio Simulator: several properties under your assumptions and a scenario",
    dependencies=[Depends(limiter("default", "rate_limit_default"))],
)
def simulate_portfolio(req: PortfolioRequest) -> PortfolioResponse:
    """Runs each property through the finance engine on your assumptions (base) and again with
    the scenario applied, over one shared holding period, and adds the results up. No AI."""
    s = req.scenario
    scenario = Scenario(
        rent_change=s.rent_change,
        vacancy_change_points=s.vacancy_change_points,
        expense_change=s.expense_change,
        appreciation_rate=s.appreciation_rate,
        interest_rate_change_points=s.interest_rate_change_points,
    )
    try:
        base, scen, notes = simulate([to_inputs(p.investment) for p in req.properties], scenario, req.holding_years)
    except InputError as exc:
        raise AppError(str(exc), code="invalid_inputs") from exc
    props = [
        PropertyOut(
            name=p.name,
            rent_kind=p.investment.annual_rent_aed.kind,
            price_kind=p.investment.purchase_price_aed.kind,
            base=_pick(b),
            scenario=_pick(x),
            scenario_notes=n,
        )
        for p, b, x, n in zip(req.properties, base.results, scen.results, notes, strict=True)
    ]
    return PortfolioResponse(
        base=_run(base),
        scenario=_run(scen),
        scenario_applied=s,
        scenario_is_neutral=scenario.is_neutral(),
        properties=props,
        formulas=PORTFOLIO_FORMULAS,
        warnings=_warnings(req, base, scen),
        disclaimer=DISCLAIMER,
        engine=ENGINE,
    )
