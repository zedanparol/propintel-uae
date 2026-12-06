"""Database connectivity and schema checks (run against a migrated PostGIS database)."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect, select, text

from app.database.base import Base
from app.database.session import get_engine, get_sessionmaker
from app.models import DataSource

pytestmark = pytest.mark.integration


def test_postgis_and_trigram_extensions_are_installed() -> None:
    with get_engine().connect() as conn:
        exts = set(conn.execute(text("SELECT extname FROM pg_extension")).scalars())
    assert {"postgis", "pg_trgm"} <= exts


def test_every_model_table_exists_after_migrations() -> None:
    existing = set(inspect(get_engine()).get_table_names())
    assert set(Base.metadata.tables) <= existing


def test_insert_and_read_back_in_a_rolled_back_transaction() -> None:
    session = get_sessionmaker()()
    try:
        session.add(
            DataSource(
                key="test_source",
                name="Test",
                publisher="Test",
                category="sales",
                access_method="manual_download",
                status="not_checked",
            )
        )
        session.flush()
        got = session.scalar(select(DataSource).where(DataSource.key == "test_source"))
        assert got is not None and got.status == "not_checked"
    finally:
        session.rollback()
        session.close()


def test_check_constraint_rejects_unknown_access_method() -> None:
    from sqlalchemy.exc import IntegrityError

    session = get_sessionmaker()()
    try:
        session.add(DataSource(key="bad", name="x", publisher="x", category="sales", access_method="scraping"))
        with pytest.raises(IntegrityError):
            session.flush()
    finally:
        session.rollback()
        session.close()
