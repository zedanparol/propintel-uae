"""Shared test configuration.

Integration tests need PostgreSQL + PostGIS (DATABASE_URL). Locally they are
skipped when no database answers; in CI, REQUIRE_DB=1 turns a missing database
into a failure instead of a skip."""

from __future__ import annotations

import os

import pytest


def _database_ok() -> bool:
    from app.database.session import database_status

    return database_status().get("database") == "ok"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if not any("integration" in item.keywords for item in items):
        return
    if _database_ok():
        return
    if os.environ.get("REQUIRE_DB") == "1":
        raise pytest.UsageError("REQUIRE_DB=1 but the database at DATABASE_URL is not reachable.")
    skip = pytest.mark.skip(reason="No database reachable at DATABASE_URL (start it with ./scripts/dev.ps1 db).")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)
