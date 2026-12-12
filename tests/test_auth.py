from __future__ import annotations

import asyncio

from fastapi import Request
from fastapi.responses import JSONResponse

from heatadapt.auth import require_authenticated, require_write_access, resolve_supabase_user


def make_request(headers: list[tuple[bytes, bytes]] | None = None) -> Request:
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/decisions",
            "raw_path": b"/api/v1/decisions",
            "query_string": b"",
            "headers": headers or [],
            "server": ("testserver", 80),
            "client": ("testclient", 123),
        }
    )


def test_missing_supabase_configuration_fails_closed(monkeypatch) -> None:
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY", raising=False)

    assert asyncio.run(resolve_supabase_user(make_request())) is None
    denial = asyncio.run(require_write_access(make_request()))

    assert isinstance(denial, JSONResponse)
    assert denial.status_code == 401


def test_missing_bearer_token_fails_closed(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")

    assert asyncio.run(resolve_supabase_user(make_request())) is None


def test_bearer_scheme_is_required(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")

    request = make_request([(b"authorization", b"Basic abc123")])
    assert asyncio.run(resolve_supabase_user(request)) is None


def test_user_metadata_does_not_grant_a_role(monkeypatch) -> None:
    from heatadapt import auth

    async def fake_user(_request: Request):
        return {"id": "user-1", "app_metadata": {}, "user_metadata": {"uhi_role": "admin"}}

    monkeypatch.setattr(auth, "resolve_supabase_user", fake_user)
    denial = asyncio.run(require_write_access(make_request()))

    assert isinstance(denial, JSONResponse)
    assert denial.status_code == 403


def test_authorised_role_is_attached_to_request(monkeypatch) -> None:
    from heatadapt import auth

    async def fake_user(_request: Request):
        return {
            "id": "user-1",
            "email": "analyst@example.org",
            "app_metadata": {"uhi_role": "analyst"},
        }

    monkeypatch.setattr(auth, "resolve_supabase_user", fake_user)
    request = make_request()
    denial = asyncio.run(require_write_access(request))

    assert denial is None
    assert request.state.uhi_user == {
        "id": "user-1",
        "email": "analyst@example.org",
        "role": "analyst",
    }


def test_authenticated_viewer_can_read_protected_records(monkeypatch) -> None:
    from heatadapt import auth

    async def fake_user(_request: Request):
        return {"id": "user-2", "email": "viewer@example.org", "app_metadata": {}}

    monkeypatch.setattr(auth, "resolve_supabase_user", fake_user)
    request = make_request()
    denial = asyncio.run(require_authenticated(request))

    assert denial is None
    assert request.state.uhi_user["role"] == "viewer"


def test_unauthenticated_user_cannot_read_protected_records(monkeypatch) -> None:
    from heatadapt import auth

    async def fake_user(_request: Request):
        return None

    monkeypatch.setattr(auth, "resolve_supabase_user", fake_user)
    denial = asyncio.run(require_authenticated(make_request()))

    assert isinstance(denial, JSONResponse)
    assert denial.status_code == 401
