"""Engine and session management. All queries go through SQLAlchemy with bound
parameters; raw SQL strings are only ever built from constants, never user input."""

from __future__ import annotations

import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    s = get_settings()
    return create_engine(
        s.database_url,
        pool_size=s.db_pool_size,
        pool_pre_ping=True,
        echo=s.db_echo,
        # Fail fast instead of hanging when the database is unreachable.
        connect_args={"connect_timeout": s.db_connect_timeout_s},
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: one session per request."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional scope for scripts and pipelines."""
    session = get_sessionmaker()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


_UNAVAILABLE_FOR_S = 30.0
_last_failure: tuple[float, dict[str, str | None]] | None = None


def database_status() -> dict[str, str | None]:
    """Report database and PostGIS availability for the health endpoint.

    A failed connection can take many seconds (a timeout per resolved address), so a failure is
    remembered for 30 s: health checks stay fast while the database is down."""
    global _last_failure
    if _last_failure and time.monotonic() - _last_failure[0] < _UNAVAILABLE_FOR_S:
        return _last_failure[1]
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            postgis = conn.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
            ).scalar_one_or_none()
            _last_failure = None
            return {"database": "ok", "postgis": postgis}
    except Exception as exc:  # noqa: BLE001 - surfaced as a status, not raised
        result: dict[str, str | None] = {"database": "unavailable", "postgis": None, "error": type(exc).__name__}
        _last_failure = (time.monotonic(), result)
        return result
