"""Supabase-backed API authentication and coarse-grained role checks.

The API delegates access-token validation to Supabase Auth's user endpoint.
Application roles are read only from server-managed app_metadata, never
from user-editable metadata or request payloads.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
WRITE_ROLES = frozenset({"admin", "analyst", "reviewer"})


def _supabase_auth_config() -> tuple[str, str] | None:
    """Return the public project URL and publishable key when configured."""
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not url or not key:
        return None
    return url, key


async def resolve_supabase_user(request: Request) -> dict[str, Any] | None:
    """Validate a bearer token with Supabase Auth and return its user record."""
    config = _supabase_auth_config()
    if config is None:
        return None

    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None

    url, publishable_key = config
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{url}/auth/v1/user",
                headers={
                    "apikey": publishable_key,
                    "authorization": f"Bearer {token.strip()}",
                },
            )
        if response.status_code != 200:
            return None
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return None

    return payload if isinstance(payload, dict) and payload.get("id") else None


async def require_authenticated(request: Request) -> JSONResponse | None:
    """Require a valid Supabase identity for protected record reads."""
    user = await resolve_supabase_user(request)
    if user is None:
        return JSONResponse(
            status_code=401,
            content={"detail": "Sign in with an authorised UHI account."},
        )

    app_metadata = user.get("app_metadata")
    app_metadata = app_metadata if isinstance(app_metadata, dict) else {}
    role = app_metadata.get("uhi_role")
    request.state.uhi_user = {
        "id": user["id"],
        "email": user.get("email"),
        "role": role if isinstance(role, str) else "viewer",
    }
    return None


async def require_write_access(request: Request) -> JSONResponse | None:
    """Require a valid Supabase user with a server-assigned UHI write role."""
    user = await resolve_supabase_user(request)
    if user is None:
        return JSONResponse(
            status_code=401,
            content={"detail": "Sign in with an authorised UHI account."},
        )

    app_metadata = user.get("app_metadata")
    app_metadata = app_metadata if isinstance(app_metadata, dict) else {}
    role = app_metadata.get("uhi_role")
    if not isinstance(role, str) or role not in WRITE_ROLES:
        return JSONResponse(
            status_code=403,
            content={"detail": "Your account does not have permission to change project records."},
        )

    request.state.uhi_user = {
        "id": user["id"],
        "email": user.get("email"),
        "role": role,
    }
    return None
