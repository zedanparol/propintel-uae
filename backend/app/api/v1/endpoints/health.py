from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings
from app.database.session import database_status

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    database: str
    postgis: str | None
    llm_provider: str
    time: datetime


@router.get("/health", response_model=HealthResponse, summary="Service health")
def health() -> HealthResponse:
    """Liveness plus dependency status. Returns 200 even when the database is down,
    so the status fields can be read; `status` is `degraded` in that case."""
    s = get_settings()
    db = database_status()
    return HealthResponse(
        status="ok" if db["database"] == "ok" else "degraded",
        version=s.app_version,
        environment=s.app_env,
        database=db["database"] or "unavailable",
        postgis=db.get("postgis"),
        llm_provider="openai" if s.openai_enabled else "offline",
        time=datetime.now(UTC),
    )
