"""Schemas shared by every endpoint: evidence kinds, provenance, figures, pagination.

Every number the API returns says what kind of evidence it is:

- record          official historical records, and plain statistics of them
                  (counts, sums, medians) with their sample size
- estimate        a machine-learning prediction, with its interval where justified
- calculated      a deterministic formula applied to other figures
- assumption      a value the user chose
- interpretation  AI-generated text
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

EvidenceKind = Literal["record", "estimate", "calculated", "assumption", "interpretation"]
InputKind = Literal["record", "estimate", "assumption"]
Unit = Literal["AED", "AED/sqft", "AED/month", "%", "sqft", "sqm", "count", "years", "ratio", "index"]

DISCLAIMER = (
    "PropIntel outputs are informational. They are not an official or certified valuation, "
    "not financial advice, and not a guarantee of returns. Historical records describe past "
    "registered deals, not properties currently for sale."
)


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str | None = Field(None, max_length=200, description="Dataset name, e.g. 'DLD rental contracts'")
    dataset_version: str | None = Field(None, max_length=120)
    period_start: date | None = None
    period_end: date | None = None
    sample_size: int | None = Field(None, ge=0)
    retrieved_at: datetime | None = None
    licence: str | None = Field(None, max_length=200)
    is_demo: bool = Field(False, description="True when the figure comes from bundled demo scenarios")


class Figure(BaseModel):
    label: str
    value: float | None
    unit: Unit
    kind: EvidenceKind
    formula: str | None = None
    provenance: Provenance | None = None
    note: str | None = None


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
