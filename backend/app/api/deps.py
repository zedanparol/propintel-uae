"""Shared API dependencies: database session, current user, role checks, CSRF."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AuthError, ForbiddenError
from app.core.security import hash_token
from app.database.session import get_db
from app.models import User, UserSession

DbSession = Annotated[Session, Depends(get_db)]

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _session_from_request(request: Request, db: Session) -> UserSession | None:
    token = request.cookies.get(get_settings().session_cookie_name)
    if not token:
        return None
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    now = datetime.now(UTC)
    if sess is None or sess.revoked_at is not None or sess.expires_at <= now:
        return None
    # Touch at most once a minute to avoid a write per request.
    if sess.last_seen_at is None or now - sess.last_seen_at > timedelta(minutes=1):
        sess.last_seen_at = now
        db.commit()
    return sess


def optional_user(request: Request, db: DbSession) -> User | None:
    sess = _session_from_request(request, db)
    if sess is None:
        return None
    user = db.get(User, sess.user_id)
    return user if user and user.is_active else None


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise AuthError("Sign in to use this feature.")
    return user


def require_admin(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise ForbiddenError("This action needs an administrator account.")
    return user


def check_origin(request: Request) -> None:
    """CSRF defence for cookie-authenticated writes: the Origin (or Referer) of an
    unsafe request must be one of the configured front-end origins."""
    if request.method not in UNSAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is None:
        referer = request.headers.get("referer")
        if referer:
            parts = referer.split("/")
            origin = "/".join(parts[:3]) if len(parts) >= 3 else None
    allowed = set(get_settings().allowed_origins)
    # Same-origin calls proxied by the Next.js server carry the front-end origin;
    # server-to-server calls without any Origin are allowed only when no cookie is sent.
    if origin is None and get_settings().session_cookie_name not in request.cookies:
        return
    if origin not in allowed:
        raise ForbiddenError("Request origin not allowed.", code="bad_origin")


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]
AdminUser = Annotated[User, Depends(require_admin)]
