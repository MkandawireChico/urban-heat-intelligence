"""Explicit one-time bootstrap of the first Urban Heat Intelligence platform admin.

Run only from a trusted operator workstation after applying the governance
migration and configuring the server-only Supabase and PostgreSQL credentials.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from heatadapt.admin_governance_store import (
    AdminGovernanceConflict,
    AdminGovernanceUnavailable,
    bootstrap_first_platform_admin,
)


def _admin_request(
    method: str, path: str, secret: str, base_url: str, payload: dict[str, Any] | None = None
) -> Any:
    body = None if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
    request = Request(
        f"{base_url}/auth/v1/admin/{path.lstrip('/')}",
        data=body,
        headers={
            "apikey": secret,
            "Authorization": f"Bearer {secret}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=15) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else {}
    except HTTPError as error:
        raise RuntimeError(
            f"Supabase Auth Admin API rejected the bootstrap request (HTTP {error.code})"
        ) from error
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(
            "Supabase Auth Admin API is unavailable or returned invalid data"
        ) from error


def _all_users(secret: str, base_url: str) -> list[dict[str, Any]]:
    users: list[dict[str, Any]] = []
    for page in range(1, 1001):
        result = _admin_request("GET", f"users?page={page}&per_page=100", secret, base_url)
        page_users = result.get("users", []) if isinstance(result, dict) else None
        if not isinstance(page_users, list):
            raise RuntimeError("Supabase returned an invalid account list; refusing bootstrap")
        users.extend(user for user in page_users if isinstance(user, dict))
        if len(page_users) < 100:
            return users
    raise RuntimeError("Supabase account pagination exceeded the safety limit; refusing bootstrap")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision the first platform administrator exactly once."
    )
    parser.add_argument("--user-id", required=True, help="Existing Supabase Auth user UUID")
    parser.add_argument(
        "--confirm-user-id", required=True, help="Repeat --user-id exactly to confirm the target"
    )
    parser.add_argument(
        "--operator-reference", required=True, help="Change-ticket or approved operator reference"
    )
    args = parser.parse_args()

    try:
        target_id = str(uuid.UUID(args.user_id))
    except (ValueError, TypeError, AttributeError):
        parser.error("--user-id must be a valid UUID")
    if args.confirm_user_id != target_id:
        parser.error("--confirm-user-id must exactly match the normalized --user-id")
    if not 3 <= len(args.operator_reference.strip()) <= 120:
        parser.error("--operator-reference must contain 3 to 120 characters")

    project_url = os.getenv(
        "HEATADAPT_SUPABASE_URL", "https://vkpurosmomfwuegsjfsz.supabase.co"
    ).rstrip("/")
    secret = os.getenv("HEATADAPT_SUPABASE_SERVICE_ROLE_KEY", "")
    parsed = urlparse(project_url)
    if parsed.scheme != "https" or not parsed.netloc or not secret:
        print(
            "Missing valid HEATADAPT_SUPABASE_URL or server-only HEATADAPT_SUPABASE_SERVICE_ROLE_KEY.",
            file=sys.stderr,
        )
        return 2
    if os.getenv("UHI_ENABLE_PERSISTENCE", "").lower() != "true" or not os.getenv("DATABASE_URL"):
        print(
            "PostgreSQL persistence is not enabled. Set DATABASE_URL and UHI_ENABLE_PERSISTENCE=true.",
            file=sys.stderr,
        )
        return 2

    try:
        users = _all_users(secret, project_url)
        existing_admins = []
        target = None
        for user in users:
            metadata = user.get("app_metadata")
            metadata = metadata if isinstance(metadata, dict) else {}
            roles = metadata.get("heatadapt_roles", [])
            if isinstance(roles, list) and "platform_admin" in roles:
                existing_admins.append(str(user.get("id", "")))
            if user.get("id") == target_id:
                target = user
        if existing_admins:
            raise RuntimeError(
                "A platform administrator already exists in Supabase Auth. "
                "Bootstrap stopped; use the documented recovery/reconciliation procedure."
            )
        if target is None:
            raise RuntimeError("The requested Supabase Auth account was not found.")
        email = target.get("email")
        if not isinstance(email, str) or not email.strip():
            raise RuntimeError("The target account has no verified email identity.")
        if not target.get("email_confirmed_at"):
            raise RuntimeError("The target account email is not confirmed.")
        metadata = target.get("app_metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        current_roles = metadata.get("heatadapt_roles", [])
        if not isinstance(current_roles, list):
            raise RuntimeError("Target account has malformed app_metadata roles.")

        def provision_auth_role() -> None:
            _admin_request(
                "PUT",
                f"users/{target_id}",
                secret,
                project_url,
                {
                    "app_metadata": {
                        **metadata,
                        "heatadapt_roles": sorted(set(current_roles) | {"platform_admin"}),
                    }
                },
            )

        result = bootstrap_first_platform_admin(
            auth_subject=target_id,
            email=email,
            operator_reference=args.operator_reference.strip(),
            provision_auth_role=provision_auth_role,
        )
    except (AdminGovernanceConflict, AdminGovernanceUnavailable, RuntimeError, ValueError) as error:
        print(f"Bootstrap failed: {error}", file=sys.stderr)
        return 1

    print("First platform administrator provisioned.")
    print(f"User ID: {result['provisioned_subject']}")
    print(f"Completed at: {result['completed_at']}")
    print(f"Operator reference: {result['operator_reference']}")
    print("Keep this output with the approved change record. Do not share service credentials.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
