"""Official economic series (CPI and macro indicators) with base-period tracking."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class EconomicSeries(TimestampMixin, Base):
    __tablename__ = "economic_series"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(96), unique=True)  # e.g. fcsc_cpi_uae_all_items
    name: Mapped[str] = mapped_column(String(240))
    name_ar: Mapped[str | None] = mapped_column(String(240))  # as published (e.g. the Dubai CPI's Arabic series name)
    indicator: Mapped[str] = mapped_column(String(32))  # cpi | inflation | gdp | population ...
    geography: Mapped[str] = mapped_column(String(64))  # UAE | Dubai | Abu Dhabi
    frequency: Mapped[str] = mapped_column(String(16))  # monthly | quarterly | annual
    unit: Mapped[str] = mapped_column(String(64))
    base_period: Mapped[str | None] = mapped_column(String(32))  # base of the stored values, e.g. "2021=100"
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), index=True)
    dataset_version_id: Mapped[int | None] = mapped_column(ForeignKey("dataset_versions.id"))
    rebasing_notes: Mapped[str | None] = mapped_column(Text)

    observations: Mapped[list[EconomicObservation]] = relationship(
        back_populates="series", cascade="all, delete-orphan", order_by="EconomicObservation.period_start"
    )


class EconomicObservation(Base):
    __tablename__ = "economic_observations"

    series_id: Mapped[int] = mapped_column(ForeignKey("economic_series.id", ondelete="CASCADE"), primary_key=True)
    period_start: Mapped[date] = mapped_column(Date, primary_key=True)
    period_label: Mapped[str] = mapped_column(String(16))  # 2024-03 | 2024-Q1 | 2024 (derived by the loader)
    dataset_version_id: Mapped[int | None] = mapped_column(ForeignKey("dataset_versions.id"), index=True)
    source_record_id: Mapped[str | None] = mapped_column(String(80))
    value: Mapped[float] = mapped_column(Numeric(18, 6))
    original_value: Mapped[float | None] = mapped_column(Numeric(18, 6))
    weight: Mapped[float | None] = mapped_column(Numeric(9, 4))  # basket weight of a CPI division
    original_base: Mapped[str | None] = mapped_column(String(32))
    is_rebased: Mapped[bool] = mapped_column(Boolean, default=False)

    series: Mapped[EconomicSeries] = relationship(back_populates="observations")
