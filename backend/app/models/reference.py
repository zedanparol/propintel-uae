"""Reference data: emirates, communities (DLD areas) with optional licensed
boundaries, community aliases derived from the records, and projects."""

from __future__ import annotations

from datetime import date

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, Date, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class Emirate(Base):
    __tablename__ = "emirates"

    code: Mapped[str] = mapped_column(String(3), primary_key=True)  # DXB, AUH, SHJ, AJM, RAK, FUJ, UAQ
    name_en: Mapped[str] = mapped_column(String(64))
    name_ar: Mapped[str | None] = mapped_column(String(64))
    has_market_data: Mapped[bool] = mapped_column(Boolean, default=False)


class Community(TimestampMixin, Base):
    """A DLD area. `name_en` is the official DLD area name (e.g. "Marsa Dubai");
    familiar names (e.g. "Dubai Marina") live in CommunityAlias with their evidence."""

    __tablename__ = "communities"
    __table_args__ = (
        UniqueConstraint("emirate_code", "dld_area_id"),
        # Explicit GiST index (rather than GeoAlchemy's implicit one) so migrations stay plain.
        Index("ix_communities_geom", "geom", postgresql_using="gist"),
        Index(
            "ix_communities_name_trgm", "name_en", postgresql_using="gin", postgresql_ops={"name_en": "gin_trgm_ops"}
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    emirate_code: Mapped[str] = mapped_column(ForeignKey("emirates.code"), index=True)
    dld_area_id: Mapped[int | None] = mapped_column(Integer)
    name_en: Mapped[str] = mapped_column(String(160))
    name_ar: Mapped[str | None] = mapped_column(String(160))
    slug: Mapped[str] = mapped_column(String(180), unique=True)
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True)
    centroid = mapped_column(Geometry("POINT", srid=4326, spatial_index=False), nullable=True)
    boundary_source_key: Mapped[str | None] = mapped_column(String(64))
    boundary_match: Mapped[str | None] = mapped_column(String(32))  # exact | alias | manual_review

    aliases: Mapped[list[CommunityAlias]] = relationship(back_populates="community", cascade="all, delete-orphan")


class CommunityAlias(Base):
    __tablename__ = "community_aliases"
    __table_args__ = (UniqueConstraint("community_id", "alias"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(200), index=True)
    alias_type: Mapped[str] = mapped_column(String(32))  # master_project | project | boundary_name | arabic
    source: Mapped[str] = mapped_column(String(80))  # e.g. "dld_sales.master_project co-occurrence"
    evidence_count: Mapped[int] = mapped_column(Integer, default=0)

    community: Mapped[Community] = relationship(back_populates="aliases")


class Project(TimestampMixin, Base):
    """The DLD project register. Columns match the cleaned projects output; the
    escrow account number is deliberately not stored (not needed by the platform)."""

    __tablename__ = "projects"
    # One row per project number in each dataset version, like every other register.
    __table_args__ = (UniqueConstraint("dataset_version_id", "project_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_version_id: Mapped[int | None] = mapped_column(ForeignKey("dataset_versions.id"), index=True)
    source_record_id: Mapped[str | None] = mapped_column(String(80))
    project_number: Mapped[str] = mapped_column(String(32), index=True)
    project_name: Mapped[str | None] = mapped_column(String(300))
    developer_number: Mapped[str | None] = mapped_column(String(32))
    developer_name: Mapped[str | None] = mapped_column(String(300))
    master_project: Mapped[str | None] = mapped_column(String(300))
    community_id: Mapped[int | None] = mapped_column(ForeignKey("communities.id"), index=True)
    area_id: Mapped[int | None] = mapped_column(Integer)  # DLD area id (Dubai Data register only)
    area_name: Mapped[str | None] = mapped_column(String(160))
    zone_authority: Mapped[str | None] = mapped_column(String(120))
    project_type: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool | None] = mapped_column(Boolean)
    percent_completed: Mapped[float | None] = mapped_column(Numeric(5, 2))
    project_value_aed: Mapped[float | None] = mapped_column(Numeric(18, 2))
    start_date: Mapped[date | None] = mapped_column(Date)
    planned_end_date: Mapped[date | None] = mapped_column(Date)
    adoption_date: Mapped[date | None] = mapped_column(Date)
    inspection_date: Mapped[date | None] = mapped_column(Date)
    completion_date: Mapped[date | None] = mapped_column(Date)
    cancellation_date: Mapped[date | None] = mapped_column(Date)
    lands_count: Mapped[int | None] = mapped_column(Integer)
    buildings_count: Mapped[int | None] = mapped_column(Integer)
    villas_count: Mapped[int | None] = mapped_column(Integer)
    units_count: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)
    is_outlier: Mapped[bool] = mapped_column(Boolean, default=False)
    outlier_reasons: Mapped[list[str] | None] = mapped_column(ARRAY(String(48)))


class DldArea(Base):
    """DLD's area lookup (Dubai Data): DLD area id, names, and the Dubai Municipality
    community number, which joins the DLD registers to the community map."""

    __tablename__ = "dld_areas"
    __table_args__ = (UniqueConstraint("dataset_version_id", "area_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    source_record_id: Mapped[str] = mapped_column(String(16))
    area_id: Mapped[int] = mapped_column(Integer, index=True)
    name_en: Mapped[str | None] = mapped_column(String(160))
    name_ar: Mapped[str | None] = mapped_column(String(160))
    name_key: Mapped[str | None] = mapped_column(String(160), index=True)
    community_number: Mapped[str | None] = mapped_column(String(16))
    municipality_number_raw: Mapped[str | None] = mapped_column(String(16))
