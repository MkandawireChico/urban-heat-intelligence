"""Short-lived signed identities for artifact review and separation of duties."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import time


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def issue_token(subject: str, roles: list[str], lifetime_seconds: int = 3600) -> str:
    """Issue a deployment-local HS256 token for an identified reviewer."""
    secret = os.getenv("HEATADAPT_REVIEWER_TOKEN_SECRET", "")
    if len(secret) < 32:
        raise ValueError("HEATADAPT_REVIEWER_TOKEN_SECRET must contain at least 32 characters")
    if not isinstance(subject, str) or not re.fullmatch(r"[A-Za-z0-9._@-]{2,200}", subject) or not roles:
        raise ValueError("A subject and at least one role are required")
    allowed = {"artifact_reviewer", "artifact_approver"}
    if any(role not in allowed for role in roles):
        raise ValueError(f"Roles must be selected from: {', '.join(sorted(allowed))}")
    now = int(time.time())
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps({
        "sub": subject, "roles": sorted(set(roles)),
        "aud": "urban-heat-intelligence-review", "iat": now,
        "exp": now + max(60, min(lifetime_seconds, 86400)),
    }, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = _b64(hmac.new(secret.encode(), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Issue a short-lived UHI artifact review identity token.")
    parser.add_argument("--subject", required=True, help="Stable account ID, not a display name.")
    parser.add_argument("--role", action="append", choices=["artifact_reviewer", "artifact_approver"], required=True)
    parser.add_argument("--lifetime-seconds", type=int, default=3600)
    args = parser.parse_args()
    print(issue_token(args.subject, args.role, args.lifetime_seconds))


if __name__ == "__main__":
    main()
