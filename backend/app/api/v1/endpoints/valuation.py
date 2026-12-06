"""POST /api/v1/valuation/predict: model estimate of a property's value, never an official valuation."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services import valuation as service

router = APIRouter(prefix="/valuation", tags=["valuation"])


class ValuationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    community: str = Field(
        ..., min_length=2, max_length=160, description="DLD area name, e.g. 'Al Barsha South Fourth'"
    )
    property_type: Literal["Unit", "Villa"]
    property_sub_type: str | None = Field(None, max_length=80)
    bedrooms: int | None = Field(None, ge=0, le=20, description="0 = studio")
    size_sqft: float | None = Field(None, gt=0, le=200_000)
    size_sqm: float | None = Field(None, gt=0, le=20_000)
    registration_type: Literal["off_plan", "ready"] | None = None
    has_parking: bool | None = None
    project_number: int | None = Field(None, ge=0)

    @model_validator(mode="after")
    def _size(self) -> ValuationRequest:
        if self.size_sqft is None and self.size_sqm is None:
            raise ValueError("Give size_sqft or size_sqm.")
        return self


@router.post("/predict")
def predict(body: ValuationRequest) -> dict:
    return service.predict(body.model_dump())
