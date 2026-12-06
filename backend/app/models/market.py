"""Cleaned market facts loaded from official registers, plus precomputed segment
statistics. Column names match the cleaned pipeline outputs one-to-one (see
app/pipelines/datasets/*), and every row points back to the dataset version it
came from."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

SQFT_PER_SQM = 10.763910416709722


class _FactMixin:
    """Columns every fact table shares: provenance, location and quality flags."""

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    source_record_id: Mapped[str] = mapped_column(String(80))
    emirate_code: Mapped[str] = mapped_column(String(3), default="DXB")
    community_id: Mapped[int | None] = mapped_column(ForeignKey("communities.id"))
    area_id: Mapped[int | None] = mapped_column(Integer)  # DLD area id (Dubai Data registers only)
    area_name: Mapped[str | None] = mapped_column(String(160))
    is_outlier: Mapped[bool] = mapped_column(Boolean, default=False)
    outlier_reasons: Mapped[list[str] | None] = mapped_column(ARRAY(String(48)))


class SalesTransaction(_FactMixin, Base):
    __tablename__ = "sales_transactions"
    __table_args__ = (
        UniqueConstraint("dataset_version_id", "source_record_id"),
        Index("ix_sales_community_date", "community_id", "transaction_date"),
        Index("ix_sales_segment", "property_type", "property_sub_type", "bedrooms"),
    )

    transaction_date: Mapped[date] = mapped_column(Date, index=True)
    trans_group: Mapped[str | None] = mapped_column(String(32))  # Sales | Mortgages | Gifts
    procedure: Mapped[str | None] = mapped_column(String(120))
    registration_type: Mapped[str | None] = mapped_column(String(16))  # off_plan | ready
    is_freehold: Mapped[bool | None] = mapped_column(Boolean)
    usage: Mapped[str | None] = mapped_column(String(48))
    master_project: Mapped[str | None] = mapped_column(String(300))
    project_number: Mapped[int | None] = mapped_column(Integer)
    project_name: Mapped[str | None] = mapped_column(String(300))
    building_name: Mapped[str | None] = mapped_column(String(300))
    property_type: Mapped[str | None] = mapped_column(String(48))
    property_sub_type: Mapped[str | None] = mapped_column(String(80))
    rooms_raw: Mapped[str | None] = mapped_column(String(48))
    bedrooms: Mapped[int | None] = mapped_column(SmallInteger)  # 0 = studio
    procedure_area_sqm: Mapped[float | None] = mapped_column(Numeric(14, 2))
    property_size_sqm: Mapped[float | None] = mapped_column(Numeric(14, 2))
    size_sqm: Mapped[float | None] = mapped_column(Numeric(14, 2))
    size_sqft: Mapped[float | None] = mapped_column(Numeric(14, 2))
    amount_aed: Mapped[float] = mapped_column(Numeric(16, 2))
    price_per_sqft: Mapped[float | None] = mapped_column(Numeric(12, 2))
    dld_price_per_sqm: Mapped[float | None] = mapped_column(Numeric(14, 2))  # the register's own
    is_market_sale: Mapped[bool] = mapped_column(Boolean, default=False)
    has_parking: Mapped[bool | None] = mapped_column(Boolean)
    parking_raw: Mapped[str | None] = mapped_column(String(64))
    buyers_count: Mapped[int | None] = mapped_column(SmallInteger)
    sellers_count: Mapped[int | None] = mapped_column(SmallInteger)
    nearest_metro: Mapped[str | None] = mapped_column(String(160))
    nearest_mall: Mapped[str | None] = mapped_column(String(160))
    nearest_landmark: Mapped[str | None] = mapped_column(String(160))


class RentalContract(_FactMixin, Base):
    __tablename__ = "rental_contracts"
    __table_args__ = (
        UniqueConstraint("dataset_version_id", "source_record_id"),
        Index("ix_rent_community_date", "community_id", "start_date"),
        Index("ix_rent_segment", "property_type", "property_sub_type", "bedrooms"),
    )

    contract_id: Mapped[str | None] = mapped_column(String(40))  # Ejari contract number (Dubai Data)
    line_number: Mapped[int | None] = mapped_column(Integer)
    registration_date: Mapped[date | None] = mapped_column(Date)
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date | None] = mapped_column(Date)
    contract_days: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[str | None] = mapped_column(String(8))  # new | renew
    tenant_type: Mapped[str | None] = mapped_column(String(48))
    master_project: Mapped[str | None] = mapped_column(String(300))
    project_number: Mapped[int | None] = mapped_column(Integer)
    project_name: Mapped[str | None] = mapped_column(String(300))
    usage: Mapped[str | None] = mapped_column(String(48))
    property_type: Mapped[str | None] = mapped_column(String(80))
    property_sub_type: Mapped[str | None] = mapped_column(String(80))
    rooms_raw: Mapped[str | None] = mapped_column(String(48))
    bedrooms: Mapped[int | None] = mapped_column(SmallInteger)
    size_sqm: Mapped[float | None] = mapped_column(Numeric(14, 2))
    size_sqft: Mapped[float | None] = mapped_column(Numeric(14, 2))
    units_count: Mapped[int | None] = mapped_column(Integer)
    is_multi_unit: Mapped[bool | None] = mapped_column(Boolean)
    contract_amount_aed: Mapped[float | None] = mapped_column(Numeric(16, 2))
    annual_amount_aed: Mapped[float] = mapped_column(Numeric(16, 2))
    annualised: Mapped[bool] = mapped_column(Boolean, default=False)
    rent_per_sqft: Mapped[float | None] = mapped_column(Numeric(12, 2))
    is_freehold: Mapped[bool | None] = mapped_column(Boolean)
    parking_raw: Mapped[str | None] = mapped_column(String(64))
    nearest_metro: Mapped[str | None] = mapped_column(String(160))
    nearest_mall: Mapped[str | None] = mapped_column(String(160))
    nearest_landmark: Mapped[str | None] = mapped_column(String(160))


class ValuationRecord(_FactMixin, Base):
    """DLD valuation records (for example for mortgages). Never presented as sales."""

    __tablename__ = "valuation_records"
    __table_args__ = (
        UniqueConstraint("dataset_version_id", "source_record_id"),
        Index("ix_valuation_community_date", "community_id", "valuation_date"),
    )

    valuation_date: Mapped[date | None] = mapped_column(Date, index=True)
    property_type: Mapped[str | None] = mapped_column(String(48))
    property_sub_type: Mapped[str | None] = mapped_column(String(80))
    procedure_year: Mapped[int | None] = mapped_column(SmallInteger)
    procedure_number: Mapped[str | None] = mapped_column(String(32))
    procedure_name: Mapped[str | None] = mapped_column(String(120))
    row_status: Mapped[str | None] = mapped_column(String(32))
    actual_worth_aed: Mapped[float | None] = mapped_column(Numeric(16, 2))
    property_total_value_aed: Mapped[float | None] = mapped_column(Numeric(16, 2))
    procedure_area_sqm: Mapped[float | None] = mapped_column(Numeric(14, 2))
    property_size_sqm: Mapped[float | None] = mapped_column(Numeric(14, 2))
    procedure_area_sqft: Mapped[float | None] = mapped_column(Numeric(14, 2))
    property_size_sqft: Mapped[float | None] = mapped_column(Numeric(14, 2))
    value_per_sqft: Mapped[float | None] = mapped_column(Numeric(12, 2))
    value_basis: Mapped[str | None] = mapped_column(String(24))  # transaction_area | property_area


class MarketSegmentStat(Base):
    """Precomputed statistics per community, period and segment, rebuilt after each
    load. `community_id` NULL means the whole emirate; `segment_key` 'all' means
    every residential sale or rent in scope."""

    __tablename__ = "market_segment_stats"
    __table_args__ = (
        UniqueConstraint("emirate_code", "community_id", "granularity", "period_start", "segment_key"),
        Index("ix_segstat_lookup", "community_id", "granularity", "segment_key", "period_start"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    emirate_code: Mapped[str] = mapped_column(String(3), default="DXB")
    community_id: Mapped[int | None] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"))
    granularity: Mapped[str] = mapped_column(String(8))  # month | quarter | year | all
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    segment_key: Mapped[str] = mapped_column(String(120))
    property_type: Mapped[str | None] = mapped_column(String(48))
    property_sub_type: Mapped[str | None] = mapped_column(String(80))
    bedrooms: Mapped[int | None] = mapped_column(SmallInteger)
    sales_count: Mapped[int] = mapped_column(Integer, default=0)
    sales_value_aed: Mapped[float | None] = mapped_column(Numeric(20, 2))
    median_price_aed: Mapped[float | None] = mapped_column(Numeric(16, 2))
    p25_price_aed: Mapped[float | None] = mapped_column(Numeric(16, 2))
    p75_price_aed: Mapped[float | None] = mapped_column(Numeric(16, 2))
    median_ppsf_aed: Mapped[float | None] = mapped_column(Numeric(12, 2))
    median_size_sqft: Mapped[float | None] = mapped_column(Numeric(12, 2))
    rent_count: Mapped[int] = mapped_column(Integer, default=0)
    median_annual_rent_aed: Mapped[float | None] = mapped_column(Numeric(16, 2))
    median_rent_psf_aed: Mapped[float | None] = mapped_column(Numeric(12, 2))
    gross_yield_pct: Mapped[float | None] = mapped_column(Numeric(6, 3))
    dataset_version_ids: Mapped[list[int] | None] = mapped_column(JSONB)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OfficialPriceIndex(Base):
    """DLD's Residential Properties Sale Index, as published: one row per month, segment
    (all | flat | villa) and frequency (monthly | quarterly | yearly)."""

    __tablename__ = "official_price_index"
    __table_args__ = (UniqueConstraint("dataset_version_id", "source_record_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    source_record_id: Mapped[str] = mapped_column(String(40))
    period_start: Mapped[date] = mapped_column(Date, index=True)
    segment: Mapped[str] = mapped_column(String(16))
    frequency: Mapped[str] = mapped_column(String(16))
    index_value: Mapped[float | None] = mapped_column(Numeric(14, 6))
    price_index_value: Mapped[float | None] = mapped_column(Numeric(16, 2))
