"""CPI series and CPI adjustment of a historical amount."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.core.errors import NotFoundError
from app.services import economics as service

router = APIRouter(prefix="/economics", tags=["economics"])


@router.get("/cpi")
def cpi_series() -> dict:
    return service.series()


@router.get("/cpi/adjust")
def cpi_adjust(
    amount_aed: float = Query(..., gt=0),
    period: str = Query(..., max_length=7, description="Period of the amount, e.g. 2015 or 2023-04"),
    reference: str = Query(..., max_length=7, description="Reference period, e.g. 2025"),
    series: str = Query("world_bank_fp_cpi_totl", max_length=60),
) -> dict:
    try:
        return service.adjust(amount_aed, period, reference, series)
    except KeyError as exc:
        raise NotFoundError(f"No CPI value available: {exc.args[0]}") from exc
