"""Provenance: where every record came from, when, under which licence, and what
was done to it on the way into the database."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

ACCESS_METHODS = (
    "documented_api",
    "official_file_download",
    "undocumented_web_endpoint",
    "manual_download",
    "unavailable",
)
SOURCE_STATUSES = ("available", "partial", "unavailable", "not_checked")
VERSION_STATUSES = ("pending", "validated", "loaded", "failed", "superseded")


class DataSource(TimestampMixin, Base):
    """A publisher's dataset family, e.g. DLD sale transactions or FCSC CPI."""

    __tablename__ = "data_sources"
    __table_args__ = (
        CheckConstraint(f"access_method IN {ACCESS_METHODS}", name="access_method"),
        CheckConstraint(f"status IN {SOURCE_STATUSES}", name="status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    publisher: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(32))  # sales, rents, valuations, projects, cpi, macro, boundaries
    emirate_code: Mapped[str | None] = mapped_column(String(3))  # None = federal / international
    homepage_url: Mapped[str | None] = mapped_column(Text)
    access_method: Mapped[str] = mapped_column(String(32), default="manual_download")
    access_detail: Mapped[str | None] = mapped_column(Text)
    licence_name: Mapped[str | None] = mapped_column(String(200))
    licence_url: Mapped[str | None] = mapped_column(Text)
    attribution: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="not_checked")
    status_detail: Mapped[str | None] = mapped_column(Text)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    versions: Mapped[list[DatasetVersion]] = relationship(back_populates="source")


class DatasetVersion(TimestampMixin, Base):
    """One version of a dataset: one retrieved or uploaded file, or the numbered parts of one
    file (listed in dataset_version_files). For several parts, sha256 is the combined digest
    and original_filename/raw_path/size_bytes describe part 1. Raw files are kept unchanged."""

    __tablename__ = "dataset_versions"
    __table_args__ = (
        UniqueConstraint("source_id", "sha256"),
        CheckConstraint(f"status IN {VERSION_STATUSES}", name="status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="RESTRICT"), index=True)
    version_label: Mapped[str] = mapped_column(String(120))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reporting_period_start: Mapped[date | None] = mapped_column(Date)
    reporting_period_end: Mapped[date | None] = mapped_column(Date)
    original_filename: Mapped[str] = mapped_column(String(300))
    raw_path: Mapped[str] = mapped_column(Text)
    processed_path: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    schema_fingerprint: Mapped[str | None] = mapped_column(String(64))
    column_mapping: Mapped[dict | None] = mapped_column(JSONB)
    row_count_raw: Mapped[int | None] = mapped_column(Integer)
    row_count_valid: Mapped[int | None] = mapped_column(Integer)
    row_count_rejected: Mapped[int | None] = mapped_column(Integer)
    row_count_duplicates: Mapped[int | None] = mapped_column(Integer)
    row_count_loaded: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    licence_name: Mapped[str | None] = mapped_column(String(200))
    retrieval_method: Mapped[str | None] = mapped_column(String(32))  # download | upload | api
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    notes: Mapped[str | None] = mapped_column(Text)

    source: Mapped[DataSource] = relationship(back_populates="versions")
    runs: Mapped[list[IngestionRun]] = relationship(back_populates="dataset_version")


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    pipeline: Mapped[str] = mapped_column(String(32))
    triggered_by: Mapped[str] = mapped_column(String(32), default="cli")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="running")
    stage_counts: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)

    dataset_version: Mapped[DatasetVersion] = relationship(back_populates="runs")
    issues: Mapped[list[IngestionIssue]] = relationship(back_populates="run", cascade="all, delete-orphan")
    steps: Mapped[list[TransformationStep]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="TransformationStep.step_order"
    )


class IngestionIssue(Base):
    """Validation findings, aggregated per code and field with a few sample rows."""

    __tablename__ = "ingestion_issues"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_runs.id", ondelete="CASCADE"), index=True)
    severity: Mapped[str] = mapped_column(String(8))  # error | warning | info
    code: Mapped[str] = mapped_column(String(48))
    field: Mapped[str | None] = mapped_column(String(80))
    message: Mapped[str] = mapped_column(Text)
    count: Mapped[int] = mapped_column(Integer, default=1)
    sample_rows: Mapped[list | None] = mapped_column(JSONB)

    run: Mapped[IngestionRun] = relationship(back_populates="issues")


class TransformationStep(Base):
    """The record of every transformation applied between raw and stored data."""

    __tablename__ = "transformation_steps"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_runs.id", ondelete="CASCADE"), index=True)
    step_order: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    rows_in: Mapped[int | None] = mapped_column(Integer)
    rows_out: Mapped[int | None] = mapped_column(Integer)
    params: Mapped[dict | None] = mapped_column(JSONB)

    run: Mapped[IngestionRun] = relationship(back_populates="steps")


class DatasetVersionFile(Base):
    """Every raw file of a dataset version (Dubai Data splits large registers into parts)."""

    __tablename__ = "dataset_version_files"
    __table_args__ = (UniqueConstraint("dataset_version_id", "part_no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    part_no: Mapped[int] = mapped_column(Integer)
    original_filename: Mapped[str] = mapped_column(String(300))
    raw_path: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    encoding: Mapped[str | None] = mapped_column(String(32))
    compression: Mapped[str | None] = mapped_column(String(16))
