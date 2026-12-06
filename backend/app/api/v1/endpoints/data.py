"""GET /api/v1/data/sources: every source the platform knows, its licence and checked status,
and what this installation has imported from it (files, rows, coverage period)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.services.data_sources import catalogue

router = APIRouter(tags=["data"])


@router.get(
    "/data/sources",
    summary="Data sources: register, licences, and local imports",
    dependencies=[Depends(limiter("default", "rate_limit_default"))],
)
def data_sources() -> dict[str, Any]:
    """Read-only. Register facts come from the documented source checks; local files and import
    runs are read from the data folder's provenance files and run manifests."""
    return catalogue(get_settings().data_dir)
