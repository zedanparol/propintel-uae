"""POST /api/v1/reports/generate: a PDF investment analysis report.

Every figure comes from the tool that owns it (finance engine, DLD records, valuation model,
World Bank CPI). Sections whose data is missing say so in the PDF.
"""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import AppError
from app.core.rate_limit import limiter
from app.reports.gather import PropertyDetails, gather
from app.reports.pdf import render
from app.schemas.investment import InvestmentRequest
from app.services.finance import FinancingInputs, InputError, InvestmentInputs

router = APIRouter(prefix="/reports", tags=["reports"])


class PropertyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    community: str | None = Field(None, max_length=160)
    property_type: Literal["Unit", "Villa"] | None = None
    bedrooms: int | None = Field(None, ge=0, le=20)
    size_sqft: float | None = Field(None, gt=0, le=200_000)
    title: str | None = Field(None, max_length=120)


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    property: PropertyIn = Field(default_factory=PropertyIn)
    investment: InvestmentRequest
    analysis_run_id: str | None = Field(None, pattern=r"^[0-9a-f-]{36}$")


def _inputs(req: InvestmentRequest) -> tuple[InvestmentInputs, dict[str, str]]:
    fin = req.financing
    inputs = InvestmentInputs(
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
    kinds = {"purchase_price_aed": req.purchase_price_aed.kind, "annual_rent_aed": req.annual_rent_aed.kind}
    return inputs, kinds


@router.post(
    "/generate",
    summary="Generate a PDF investment analysis report",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The report as a PDF file."}},
    dependencies=[Depends(limiter("default", "rate_limit_default"))],
)
def generate(body: ReportRequest) -> Response:
    inputs, kinds = _inputs(body.investment)
    p = body.property
    try:
        data = gather(
            PropertyDetails(p.community, p.property_type, p.bedrooms, p.size_sqft, p.title),
            inputs,
            kinds,
            body.analysis_run_id,
        )
    except InputError as exc:
        raise AppError(str(exc), code="invalid_inputs") from exc
    pdf = render(data)
    slug = re.sub(r"[^a-z0-9]+", "-", (p.title or p.community or "scenario").lower()).strip("-")[:40] or "scenario"
    name = f"propintel-report-{slug}-{data.generated_at:%Y%m%d}.pdf"
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
