"""Buildings for the 3D property map: lookup by id and name search (file-backed)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.core.errors import NotFoundError
from app.services import buildings as service

router = APIRouter(prefix="/buildings", tags=["buildings"])


@router.get("/search")
def search_buildings(q: str = Query(..., min_length=2, max_length=80)) -> dict:
    return {"results": service.search(q)}


@router.get("/{building_id}")
def get_building(building_id: str) -> dict:
    found = service.building(building_id)
    if found is None:
        raise NotFoundError("Building not found, or building data not imported yet.")
    return found
