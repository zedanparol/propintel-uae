from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import Figure, InputKind, Provenance


class InputValue(BaseModel):
    """A number plus where it came from. Unlabelled inputs are user assumptions."""

    model_config = ConfigDict(extra="forbid")

    value: float
    kind: InputKind = "assumption"
    provenance: Provenance | None = None

    @model_validator(mode="after")
    def _records_need_provenance(self) -> InputValue:
        if self.kind == "record" and (self.provenance is None or self.provenance.source is None):
            raise ValueError("An input marked as a historical record must name its source.")
        return self


def _assumption(value: float) -> InputValue:
    return InputValue(value=value)


class FinancingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    loan_amount_aed: float = Field(ge=0)
    interest_rate_annual: float = Field(ge=0, le=0.3, description="0.045 means 4.5% a year")
    term_years: int = Field(ge=1, le=35)
    loan_fees_aed: float = Field(0, ge=0)


class InvestmentRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "purchase_price_aed": {"value": 1400000},
                "annual_rent_aed": {"value": 95000},
                "vacancy_rate": {"value": 0.05},
                "service_charges_aed": {"value": 18000},
                "maintenance_aed": {"value": 4000},
                "management_fee_rate": {"value": 0.05},
                "acquisition_costs_aed": {"value": 60000},
            }
        },
    )

    purchase_price_aed: InputValue
    annual_rent_aed: InputValue
    vacancy_rate: InputValue = Field(default_factory=lambda: _assumption(0.0))
    service_charges_aed: InputValue = Field(default_factory=lambda: _assumption(0.0))
    maintenance_aed: InputValue = Field(default_factory=lambda: _assumption(0.0))
    management_fee_rate: InputValue = Field(default_factory=lambda: _assumption(0.0))
    other_expenses_aed: InputValue = Field(default_factory=lambda: _assumption(0.0))
    acquisition_costs_aed: InputValue = Field(default_factory=lambda: _assumption(0.0))
    rent_growth_rate: InputValue = Field(default_factory=lambda: _assumption(0.0))
    expense_growth_rate: InputValue = Field(default_factory=lambda: _assumption(0.0))
    appreciation_rate: InputValue = Field(
        default_factory=lambda: _assumption(0.0),
        description="Defaults to 0%: capital growth is never assumed unless you set it.",
    )
    selling_cost_rate: InputValue = Field(default_factory=lambda: _assumption(0.0))
    holding_years: int = Field(5, ge=1, le=30)
    financing: FinancingRequest | None = None


class YearRow(BaseModel):
    year: int
    gross_rent_aed: float
    rent_collected_aed: float
    operating_expenses_aed: float
    net_operating_income_aed: float
    debt_service_aed: float
    cash_flow_aed: float
    cumulative_cash_flow_aed: float
    property_value_aed: float
    loan_balance_aed: float


class InvestmentResponse(BaseModel):
    inputs: dict[str, InputValue]
    results: dict[str, Figure]
    projection: list[YearRow]
    warnings: list[str]
    disclaimer: str
    engine: str
