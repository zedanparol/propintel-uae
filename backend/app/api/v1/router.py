"""Version 1 API router. Endpoint modules register here as they are built."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai,
    buildings,
    data,
    economics,
    health,
    investment,
    market,
    portfolio,
    reports,
    valuation,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(investment.router)
api_router.include_router(portfolio.router)
api_router.include_router(data.router)
api_router.include_router(buildings.router)
api_router.include_router(market.router)
api_router.include_router(valuation.router)
api_router.include_router(economics.router)
api_router.include_router(ai.router)
api_router.include_router(reports.router)
