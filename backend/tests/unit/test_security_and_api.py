from __future__ import annotations

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.errors import install_error_handlers
from app.core.logging import redact
from app.core.security import hash_password, hash_token, new_session_token, password_problems, verify_password
from app.main import app


def test_password_hash_roundtrip_and_rejection() -> None:
    h = hash_password("Correct-Horse-42")
    assert h.startswith("$argon2id$")
    assert verify_password("Correct-Horse-42", h)
    assert not verify_password("wrong-password", h)
    assert not verify_password("anything", None)


def test_session_tokens_are_random_and_only_hashes_are_stored() -> None:
    a, b = new_session_token(), new_session_token()
    assert a != b and len(a) >= 40
    assert len(hash_token(a)) == 64 and hash_token(a) != a


def test_password_policy_messages() -> None:
    assert password_problems("Short1", 12)
    assert password_problems("alllowercase-and-long-1", 12) == ["Mix upper- and lower-case letters."]
    assert password_problems("Long-Enough-Password-7", 12) == []


def test_log_redaction_removes_secrets_and_emails() -> None:
    out = redact({"password": "x", "note": "mail a@b.com with sk-abcdefghijkl", "nested": [{"api_key": "k"}]})
    assert out["password"] == "[redacted]"
    assert "a@b.com" not in out["note"] and "sk-abcdefghijkl" not in out["note"]
    assert out["nested"][0]["api_key"] == "[redacted]"


def test_health_reports_status_even_without_database() -> None:
    body = TestClient(app).get("/api/v1/health").json()
    assert body["status"] in {"ok", "degraded"}
    assert {"version", "database", "llm_provider", "time"} <= body.keys()


def test_errors_have_one_structured_shape() -> None:
    r = TestClient(app).get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert set(r.json()["error"]) == {"code", "message", "details", "request_id"}
    assert r.headers["x-content-type-options"] == "nosniff"


def test_rate_limiter_returns_429_with_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    rate_limit.store.reset()
    mini = FastAPI()
    install_error_handlers(mini)

    @mini.get("/limited", dependencies=[Depends(rate_limit.limiter("test", "rate_limit_auth"))])
    def limited() -> dict[str, bool]:
        return {"ok": True}

    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_limit_auth", 3)
    client = TestClient(mini)
    codes = [client.get("/limited").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    r = client.get("/limited")
    assert r.json()["error"]["code"] == "rate_limited" and int(r.headers["retry-after"]) >= 1
    rate_limit.store.reset()
