"""Market analytics from imported DLD records: overview, communities, trends."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from app.services import market as service

router = APIRouter(prefix="/market", tags=["market"])


@router.get("/overview")
def market_overview(
    months: int = Query(12, ge=0, le=600, description="Trailing window in months; 0 for all history"),
) -> dict:
    return service.overview(months)


@router.get("/communities")
def market_communities(months: int = Query(12, ge=0, le=600), limit: int = Query(50, ge=1, le=500)) -> dict:
    return service.communities(months, limit)


@router.get("/trends")
def market_trends(
    freq: Literal["M", "Q"] = "Q",
    community: str | None = Query(None, max_length=160),
    property_type: str | None = Query(None, max_length=48),
) -> dict:
    return service.trends(freq, community, property_type)
