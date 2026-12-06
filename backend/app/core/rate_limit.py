"""A small sliding-window rate limiter.

In-memory, per process: correct for a single API instance (the default
deployment). For several instances, swap `_Store` for a Redis-backed one with the
same interface."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import RateLimitError


class _Store:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_s: float) -> tuple[bool, float]:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= window_s:
                q.popleft()
            if len(q) >= limit:
                return False, window_s - (now - q[0])
            q.append(now)
            return True, 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


store = _Store()


def client_key(request: Request) -> str:
    if get_settings().trust_proxy_headers:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def limiter(bucket: str, per_minute_setting: str):
    """FastAPI dependency factory: `Depends(limiter("ai", "rate_limit_ai"))`."""

    def _dep(request: Request) -> None:
        limit = int(getattr(get_settings(), per_minute_setting))
        ok, retry = store.hit(f"{bucket}:{client_key(request)}", limit, 60.0)
        if not ok:
            raise RateLimitError(
                "Too many requests. Wait a moment and try again.",
                details={"retry_after": max(1, int(retry) + 1), "bucket": bucket},
            )

    return _dep
