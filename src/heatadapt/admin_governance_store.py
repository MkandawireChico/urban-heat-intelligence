"""Transactional PostgreSQL repository for administrator account governance.

All local state transitions and audit events share one PostgreSQL transaction.
Selected transitions accept a caller-supplied Auth callback while holding the
relevant row lock. Supabase Auth and PostgreSQL remain separate systems, so a
successful Auth update followed by a failed database commit needs reconciliation.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from heatadapt.postgres_store import _connect, postgres_enabled


class AdminGovernanceUnavailable(RuntimeError):
    """Durable administrator governance storage is unavailable."""


class AdminGovernanceConflict(RuntimeError):
    """A requested governance transition conflicts with current state."""


class AdminGovernanceNotFound(RuntimeError):
    """A requested governance record does not exist."""


INVITABLE_ROLES = frozenset({"artifact_reviewer", "artifact_approver"})
INVITATION_STATES = frozenset({"pending", "accepted", "expired", "revoked"})
ACCOUNT_STATES = frozenset({"active", "suspended"})
RECOVERY_STATES = frozenset({"pending", "verified", "completed", "expired", "revoked", "rejected"})
SUCCESSION_STATES = frozenset(
    {"pending", "approved", "rejected", "completed", "cancelled", "expired"}
)


def _require_storage() -> None:
    if not postgres_enabled():
        raise AdminGovernanceUnavailable(
            "Administrator governance PostgreSQL persistence is not enabled"
        )


def run_with_governance_lock(operation: Callable[[], Any]) -> Any:
    """Run an Auth governance operation while holding the shared transaction lock."""
    _require_storage()
    with _connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        return operation()


def bootstrap_first_platform_admin(
    *,
    auth_subject: str,
    email: str,
    operator_reference: str,
    provision_auth_role: Callable[[], None],
) -> dict[str, Any]:
    """Provision the first platform admin under a database-serialized one-time claim.

    The caller must independently verify that no Auth user already has the
    platform_admin role and that the selected account is eligible. The callback
    performs the Supabase Auth update while the singleton bootstrap row is locked.
    """
    _require_storage()
    normalized_subject = auth_subject.strip()
    normalized_email = email.strip().lower()
    normalized_operator = operator_reference.strip()
    if not normalized_subject or not normalized_email or not normalized_operator:
        raise ValueError("Bootstrap identity and operator reference are required")

    with _connect() as connection:
        marker = connection.execute(
            """
            SELECT completed
              FROM uhi.admin_governance_bootstrap
             WHERE singleton = true
             FOR UPDATE
            """
        ).fetchone()
        if marker is None:
            raise AdminGovernanceUnavailable(
                "Bootstrap marker is missing; apply the governance migration"
            )
        if marker["completed"]:
            raise AdminGovernanceConflict(
                "First platform administrator has already been provisioned"
            )

        # The lock serializes concurrent bootstrap operators. PostgreSQL rolls
        # back the marker and audit if the Auth update raises an exception.
        provision_auth_role()

        row = connection.execute(
            """
            UPDATE uhi.admin_governance_bootstrap
               SET completed = true,
                   provisioned_subject = %s,
                   completed_by = %s,
                   completed_at = now(),
                   operator_reference = %s
             WHERE singleton = true AND completed = false
            RETURNING completed, provisioned_subject, completed_by,
                      completed_at, operator_reference
            """,
            (normalized_subject, f"bootstrap_operator:{normalized_operator}", normalized_operator),
        ).fetchone()
        if row is None:
            raise AdminGovernanceConflict("Bootstrap marker changed during provisioning")
        _insert_audit(
            connection,
            actor_subject=f"bootstrap_operator:{normalized_operator}",
            action="first_platform_admin_provisioned",
            outcome="succeeded",
            target_subject=normalized_subject,
            target_email=normalized_email,
            reason="Explicit trusted operator bootstrap",
            details={"operator_reference": normalized_operator},
        )
    return dict(row)


def _digest_token(token: str) -> bytes:
    if not isinstance(token, str) or len(token) < 32 or len(token) > 512:
        raise ValueError("Governance token is invalid")
    return hashlib.sha256(token.encode("utf-8")).digest()


def _insert_audit(
    connection: psycopg.Connection[dict[str, Any]],
    *,
    actor_subject: str,
    action: str,
    outcome: str,
    target_subject: str | None = None,
    actor_email: str | None = None,
    target_email: str | None = None,
    reason: str | None = None,
    request_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Insert an audit event inside the caller's current transaction."""
    if not actor_subject.strip() or not action.strip():
        raise ValueError("Audit actor and action are required")
    if outcome not in {"succeeded", "rejected", "failed"}:
        raise ValueError("Audit outcome is invalid")
    row = connection.execute(
        """
        INSERT INTO uhi.admin_audit_events
            (actor_subject, actor_email, action, target_subject, target_email,
             outcome, reason, request_id, details, event_hash)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING event_id, chain_position, event_uuid, occurred_at,
                  encode(previous_event_hash, 'hex') AS previous_event_hash,
                  encode(event_hash, 'hex') AS event_hash
        """,
        (
            actor_subject,
            actor_email,
            action,
            target_subject,
            target_email,
            outcome,
            reason,
            request_id,
            Jsonb(details or {}),
            bytes(32),
        ),
    ).fetchone()
    if row is None:
        raise AdminGovernanceUnavailable("Administrator audit insert returned no record")
    return dict(row)


def append_admin_audit_event(**event: Any) -> dict[str, Any]:
    """Append an independently auditable event in a single database transaction."""
    _require_storage()
    with _connect() as connection:
        return _insert_audit(connection, **event)


def list_admin_audit_events(
    *, limit: int = 100, before_event_id: int | None = None
) -> dict[str, Any]:
    """Read a bounded audit page and verify chain positions and database hashes."""
    _require_storage()
    if not 1 <= limit <= 500:
        raise ValueError("Audit page size must be between 1 and 500")
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT event_id, chain_position, event_uuid, occurred_at,
                   actor_subject, actor_email, action, target_subject,
                   target_email, outcome, reason, request_id, details,
                   encode(previous_event_hash, 'hex') AS previous_event_hash,
                   encode(event_hash, 'hex') AS event_hash,
                   encode(
                     extensions.digest(
                       convert_to(jsonb_build_object(
                         'event_uuid', event_uuid,
                         'occurred_at', occurred_at,
                         'actor_subject', actor_subject,
                         'actor_email', actor_email,
                         'action', action,
                         'target_subject', target_subject,
                         'target_email', target_email,
                         'outcome', outcome,
                         'reason', reason,
                         'request_id', request_id,
                         'details', details,
                         'previous_event_hash',
                           CASE WHEN previous_event_hash IS NULL THEN NULL
                                ELSE encode(previous_event_hash, 'hex') END
                       )::text, 'UTF8'),
                       'sha256'
                     ), 'hex'
                   ) AS calculated_event_hash
              FROM uhi.admin_audit_events
             WHERE (%s IS NULL OR event_id < %s)
             ORDER BY event_id DESC
             LIMIT %s
            """,
            (before_event_id, before_event_id, limit),
        ).fetchall()
        head = connection.execute(
            """
            SELECT last_chain_position,
                   encode(last_event_hash, 'hex') AS last_event_hash
              FROM uhi.admin_audit_chain_head
             WHERE singleton = true
            """
        ).fetchone()
    events = [dict(row) for row in reversed(rows)]
    verified = all(
        row["event_hash"] == row["calculated_event_hash"]
        and row["chain_position"] > 0
        and (
            row["previous_event_hash"] is None
            if row["chain_position"] == 1
            else row["previous_event_hash"] is not None
        )
        for row in events
    )
    for previous, current in zip(events, events[1:], strict=False):
        if (
            current["chain_position"] != previous["chain_position"] + 1
            or current["previous_event_hash"] != previous["event_hash"]
        ):
            verified = False
    if events and head:
        latest = events[-1]
        if latest["chain_position"] == head["last_chain_position"]:
            verified = verified and latest["event_hash"] == head["last_event_hash"]
    next_cursor = rows[-1]["event_id"] if len(rows) == limit else None
    return {
        "verified": verified,
        "events": events,
        "next_before_event_id": next_cursor,
        "chain_head": dict(head) if head else None,
        "verification_scope": (
            "The returned page is hash-checked and adjacent events within the page "
            "are chain-checked. A page beginning after event 1 does not prove the "
            "integrity of omitted earlier events."
        ),
    }


def create_invitation(
    *,
    email: str,
    roles: Iterable[str],
    raw_token: str,
    actor_subject: str,
    expires_at: datetime,
    request_id: str | None = None,
    validate_actor: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Create a pending invitation; return only its non-secret metadata."""
    _require_storage()
    normalized_email = email.strip().lower()
    selected_roles = sorted(set(roles))
    if not normalized_email or len(normalized_email) > 320:
        raise ValueError("Invitation email is invalid")
    if not selected_roles or not set(selected_roles).issubset(INVITABLE_ROLES):
        raise ValueError("Invitation roles are not permitted")
    if expires_at.tzinfo is None or expires_at <= datetime.now(UTC):
        raise ValueError("Invitation expiry must be a future timezone-aware timestamp")
    digest = _digest_token(raw_token)
    try:
        with _connect() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
            if validate_actor is not None:
                validate_actor()
            row = connection.execute(
                """
                INSERT INTO uhi.admin_invitations
                    (email, assigned_roles, token_digest, created_by, expires_at)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING invitation_id, email, assigned_roles, status,
                          created_by, created_at, expires_at, last_sent_at,
                          resend_count, version
                """,
                (normalized_email, selected_roles, digest, actor_subject, expires_at),
            ).fetchone()
            if row is None:
                raise AdminGovernanceUnavailable("Invitation insert returned no record")
            result = dict(row)
            _insert_audit(
                connection,
                actor_subject=actor_subject,
                action="administrator_invitation_created",
                outcome="succeeded",
                target_email=normalized_email,
                request_id=request_id,
                details={"invitation_id": str(result["invitation_id"]), "roles": selected_roles},
            )
    except psycopg.errors.UniqueViolation as error:
        raise AdminGovernanceConflict(
            "A pending invitation already exists for this email"
        ) from error
    return result


def get_invitation_by_token(raw_token: str) -> dict[str, Any] | None:
    """Resolve an invitation using a one-way token digest, never the raw token."""
    _require_storage()
    digest = _digest_token(raw_token)
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT invitation_id, email, assigned_roles, status, expires_at, version
              FROM uhi.admin_invitations
             WHERE token_digest = %s
            """,
            (digest,),
        ).fetchone()
    return dict(row) if row else None


def get_invitation(invitation_id: UUID) -> dict[str, Any] | None:
    """Fetch one invitation's administrator-safe metadata by identifier."""
    _require_storage()
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT invitation_id, email, assigned_roles, status, created_by,
                   created_at, expires_at, last_sent_at, resend_count,
                   accepted_by, accepted_at, revoked_by, revoked_at,
                   revoke_reason, version
              FROM uhi.admin_invitations
             WHERE invitation_id = %s
            """,
            (invitation_id,),
        ).fetchone()
    return dict(row) if row else None


def transition_invitation(
    invitation_id: UUID,
    *,
    expected_version: int,
    new_status: str,
    actor_subject: str,
    reason: str | None = None,
    accepted_subject: str | None = None,
    new_token: str | None = None,
    new_expiry: datetime | None = None,
    request_id: str | None = None,
    validate_actor: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Perform a version-checked invitation lifecycle transition and audit it."""
    _require_storage()
    if new_status not in INVITATION_STATES:
        raise ValueError("Invitation status is invalid")
    if new_status == "accepted" and not accepted_subject:
        raise ValueError("Accepted invitations require an authenticated subject")
    if new_status == "revoked" and not (reason and len(reason.strip()) >= 10):
        raise ValueError("Revocation requires a reason of at least 10 characters")
    with _connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        if validate_actor is not None:
            validate_actor()
        current = connection.execute(
            "SELECT * FROM uhi.admin_invitations WHERE invitation_id = %s FOR UPDATE",
            (invitation_id,),
        ).fetchone()
        if current is None:
            raise AdminGovernanceNotFound("Invitation was not found")
        resend_transition = new_status == "pending"
        allowed_current_states = {"pending", "expired"} if resend_transition else {"pending"}
        if (
            current["version"] != expected_version
            or current["status"] not in allowed_current_states
        ):
            raise AdminGovernanceConflict(
                "Invitation changed or is no longer eligible for this transition"
            )
        if new_status == "accepted" and current["expires_at"] <= datetime.now(UTC):
            raise AdminGovernanceConflict("Invitation has expired")
        if new_status == "expired" and current["expires_at"] > datetime.now(UTC):
            raise AdminGovernanceConflict("Invitation expiry time has not been reached")
        if new_status == "pending":
            if current["resend_count"] >= 5:
                raise AdminGovernanceConflict("Invitation resend limit has been reached")
            if new_token is None or new_expiry is None or new_expiry.tzinfo is None:
                raise ValueError("Resending requires a new token and timezone-aware expiry")
            if new_expiry <= datetime.now(UTC):
                raise ValueError("Resend expiry must be in the future")
            token_digest = _digest_token(new_token)
            try:
                row = connection.execute(
                    """
                    UPDATE uhi.admin_invitations
                       SET token_digest = %s, expires_at = %s, last_sent_at = now(),
                           status = 'pending', resend_count = resend_count + 1,
                           version = version + 1
                     WHERE invitation_id = %s
                    RETURNING invitation_id, email, assigned_roles, status, expires_at,
                              last_sent_at, resend_count, version
                    """,
                    (token_digest, new_expiry, invitation_id),
                ).fetchone()
            except psycopg.errors.UniqueViolation as error:
                raise AdminGovernanceConflict(
                    "Another pending invitation already exists for this email"
                ) from error
            action = "administrator_invitation_resent"
        else:
            row = connection.execute(
                """
                UPDATE uhi.admin_invitations
                   SET status = %s, accepted_by = %s,
                       accepted_at = CASE WHEN %s = 'accepted' THEN now() ELSE accepted_at END,
                       revoked_by = CASE WHEN %s = 'revoked' THEN %s ELSE revoked_by END,
                       revoked_at = CASE WHEN %s = 'revoked' THEN now() ELSE revoked_at END,
                       revoke_reason = CASE WHEN %s = 'revoked' THEN %s ELSE revoke_reason END,
                       version = version + 1
                 WHERE invitation_id = %s
                RETURNING invitation_id, email, assigned_roles, status, expires_at, version
                """,
                (
                    new_status,
                    accepted_subject,
                    new_status,
                    new_status,
                    actor_subject,
                    new_status,
                    new_status,
                    reason,
                    invitation_id,
                ),
            ).fetchone()
            action = f"administrator_invitation_{new_status}"
        if row is None:
            raise AdminGovernanceUnavailable("Invitation update returned no record")
        _insert_audit(
            connection,
            actor_subject=actor_subject,
            action=action,
            outcome="succeeded",
            target_email=current["normalized_email"],
            reason=reason,
            request_id=request_id,
            details={"invitation_id": str(invitation_id), "status": new_status},
        )
    return dict(row)


def set_account_state(
    auth_subject: str,
    *,
    email: str,
    status: str,
    actor_subject: str,
    reason: str,
    expected_version: int | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Set application-side account state with optimistic concurrency and audit."""
    _require_storage()
    if status not in ACCOUNT_STATES:
        raise ValueError("Account state is invalid")
    if status == "suspended" and len(reason.strip()) < 10:
        raise ValueError("Suspension requires a reason of at least 10 characters")
    normalized_email = email.strip().lower()
    with _connect() as connection:
        # Serialize all administrator account transitions while the external Auth
        # update and the durable governance state change are coordinated.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        current = connection.execute(
            "SELECT * FROM uhi.admin_account_states WHERE auth_subject = %s FOR UPDATE",
            (auth_subject,),
        ).fetchone()
        if current is None:
            if expected_version not in (None, 0):
                raise AdminGovernanceConflict("Account state version does not match")
            row = connection.execute(
                """
                INSERT INTO uhi.admin_account_states
                    (auth_subject, normalized_email, status, reason, changed_by,
                     reinstated_by, reinstated_at)
                VALUES (%s, %s, %s, %s, %s,
                        CASE WHEN %s = 'active' THEN %s ELSE NULL END,
                        CASE WHEN %s = 'active' THEN now() ELSE NULL END)
                RETURNING *
                """,
                (
                    auth_subject,
                    normalized_email,
                    status,
                    reason or None,
                    actor_subject,
                    status,
                    actor_subject,
                    status,
                ),
            ).fetchone()
        else:
            if expected_version is None or current["version"] != expected_version:
                raise AdminGovernanceConflict("Account state version does not match")
            row = connection.execute(
                """
                UPDATE uhi.admin_account_states
                   SET normalized_email = %s, status = %s, reason = %s,
                       changed_by = %s, changed_at = now(),
                       reinstated_by = CASE WHEN %s = 'active' THEN %s ELSE NULL END,
                       reinstated_at = CASE WHEN %s = 'active' THEN now() ELSE NULL END,
                       version = version + 1
                 WHERE auth_subject = %s
                RETURNING *
                """,
                (
                    normalized_email,
                    status,
                    reason or None,
                    actor_subject,
                    status,
                    actor_subject,
                    status,
                    auth_subject,
                ),
            ).fetchone()
        if row is None:
            raise AdminGovernanceUnavailable("Account-state update returned no record")
        _insert_audit(
            connection,
            actor_subject=actor_subject,
            action=f"administrator_account_{status}",
            outcome="succeeded",
            target_subject=auth_subject,
            target_email=normalized_email,
            reason=reason,
            request_id=request_id,
            details={"version": row["version"]},
        )
    return dict(row)


def create_recovery_request(
    *,
    auth_subject: str | None,
    email: str,
    raw_token: str,
    expires_at: datetime,
    request_context: dict[str, Any] | None = None,
    validate_request: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Create a token-digest-only recovery request without disclosing account existence."""
    _require_storage()
    normalized_email = email.strip().lower()
    if not normalized_email or expires_at.tzinfo is None or expires_at <= datetime.now(UTC):
        raise ValueError("Recovery request details are invalid")
    digest = _digest_token(raw_token)
    with _connect() as connection:
        # Serialize recovery issuance with suspension and other governance writes.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        if validate_request is not None:
            validate_request()
        row = connection.execute(
            """
            INSERT INTO uhi.admin_recovery_requests
                (auth_subject, normalized_email, token_digest, expires_at, request_context)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING recovery_id, status, requested_at, expires_at, version
            """,
            (auth_subject, normalized_email, digest, expires_at, Jsonb(request_context or {})),
        ).fetchone()
        if row is None:
            raise AdminGovernanceUnavailable("Recovery request insert returned no record")
        _insert_audit(
            connection,
            actor_subject=str((request_context or {}).get("created_by") or "system:admin-recovery"),
            action="administrator_recovery_requested",
            outcome="succeeded",
            target_subject=auth_subject,
            target_email=normalized_email,
            reason=str(
                (request_context or {}).get("reason") or "Administrator-assisted account recovery"
            ),
            details={"recovery_id": str(row["recovery_id"]), "expires_at": expires_at.isoformat()},
        )
    return dict(row)


def get_recovery_request_by_token(raw_token: str) -> dict[str, Any]:
    """Resolve a recovery token by digest without returning the digest."""
    _require_storage()
    if not raw_token or len(raw_token) > 512:
        raise AdminGovernanceNotFound("Recovery token was not found")
    digest = _digest_token(raw_token)
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT recovery_id, auth_subject, normalized_email, status,
                   requested_at, expires_at, verified_at, completed_at, version
              FROM uhi.admin_recovery_requests
             WHERE token_digest = %s
            """,
            (digest,),
        ).fetchone()
    if row is None:
        raise AdminGovernanceNotFound("Recovery token was not found")
    return dict(row)


def list_recovery_requests(*, limit: int = 100) -> list[dict[str, Any]]:
    """List bounded recovery metadata without exposing token digests or raw tokens."""
    _require_storage()
    if not 1 <= limit <= 200:
        raise ValueError("Recovery list limit must be between 1 and 200")
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT recovery_id, auth_subject, normalized_email, status,
                   requested_at, expires_at, verified_at, completed_at,
                   reviewed_by, review_reason, version
              FROM uhi.admin_recovery_requests
             ORDER BY requested_at DESC, recovery_id DESC
             LIMIT %s
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def complete_recovery_with_auth_update(
    recovery_id: UUID,
    *,
    expected_version: int,
    actor_subject: str,
    reason: str,
    update_auth: Callable[[], None],
    request_id: str | None = None,
) -> dict[str, Any]:
    """Complete a verified recovery after applying the password change in Supabase."""
    _require_storage()
    if len(reason.strip()) < 10:
        raise ValueError("A recovery completion reason is required")
    with _connect() as connection:
        # Share the account-governance lock with suspension and reinstatement.
        # This prevents recovery from racing an administrator account transition.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        current = connection.execute(
            "SELECT * FROM uhi.admin_recovery_requests WHERE recovery_id = %s FOR UPDATE",
            (recovery_id,),
        ).fetchone()
        if current is None:
            raise AdminGovernanceNotFound("Recovery request was not found")
        if current["version"] != expected_version or current["status"] != "verified":
            raise AdminGovernanceConflict("Recovery request changed or is not verified")
        if current["expires_at"] <= datetime.now(UTC):
            raise AdminGovernanceConflict("Recovery request has expired")
        update_auth()
        row = connection.execute(
            """
            UPDATE uhi.admin_recovery_requests
               SET status = 'completed', completed_at = now(),
                   reviewed_by = %s, review_reason = %s, version = version + 1
             WHERE recovery_id = %s
            RETURNING recovery_id, status, requested_at, expires_at,
                      verified_at, completed_at, version
            """,
            (actor_subject, reason.strip(), recovery_id),
        ).fetchone()
        if row is None:
            raise AdminGovernanceUnavailable("Recovery completion returned no record")
        _insert_audit(
            connection,
            actor_subject=actor_subject,
            action="administrator_recovery_completed",
            outcome="succeeded",
            target_subject=current["auth_subject"],
            target_email=current["normalized_email"],
            reason=reason.strip(),
            request_id=request_id,
            details={"recovery_id": str(recovery_id), "version": row["version"]},
        )
    return dict(row)


def transition_recovery_request(
    recovery_id: UUID,
    *,
    expected_version: int,
    new_status: str,
    actor_subject: str,
    reason: str,
    request_id: str | None = None,
    validate_actor: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Version-check a recovery state change and record it atomically."""
    _require_storage()
    if new_status not in RECOVERY_STATES:
        raise ValueError("Recovery status is invalid")
    with _connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        if validate_actor is not None:
            validate_actor()
        current = connection.execute(
            "SELECT * FROM uhi.admin_recovery_requests WHERE recovery_id = %s FOR UPDATE",
            (recovery_id,),
        ).fetchone()
        if current is None:
            raise AdminGovernanceNotFound("Recovery request was not found")
        if current["version"] != expected_version or current["status"] not in {
            "pending",
            "verified",
        }:
            raise AdminGovernanceConflict("Recovery request changed or is not actionable")
        if new_status == "verified" and current["expires_at"] <= datetime.now(UTC):
            raise AdminGovernanceConflict("Recovery request has expired")
        row = connection.execute(
            """
            UPDATE uhi.admin_recovery_requests
               SET status = %s,
                   verified_at = CASE WHEN %s = 'verified' THEN now() ELSE verified_at END,
                   completed_at = CASE WHEN %s = 'completed' THEN now() ELSE completed_at END,
                   reviewed_by = %s, review_reason = %s, version = version + 1
             WHERE recovery_id = %s
            RETURNING recovery_id, status, requested_at, expires_at, version
            """,
            (new_status, new_status, new_status, actor_subject, reason, recovery_id),
        ).fetchone()
        if row is None:
            raise AdminGovernanceUnavailable("Recovery transition returned no record")
        _insert_audit(
            connection,
            actor_subject=actor_subject,
            action=f"administrator_recovery_{new_status}",
            outcome="succeeded",
            target_subject=current["auth_subject"],
            target_email=current["normalized_email"],
            reason=reason,
            request_id=request_id,
            details={"recovery_id": str(recovery_id)},
        )
    return dict(row)


def create_succession_request(
    *,
    outgoing_subject: str,
    incoming_subject: str,
    actor_subject: str,
    reason: str,
    expires_at: datetime,
    validate_participants: Callable[[], None] | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Create a two-person succession request without changing Auth roles."""
    _require_storage()
    if outgoing_subject == incoming_subject or len(reason.strip()) < 10:
        raise ValueError("Succession request details are invalid")
    if expires_at.tzinfo is None or expires_at <= datetime.now(UTC):
        raise ValueError("Succession expiry must be a future timezone-aware timestamp")
    with _connect() as connection:
        # Keep participant validation and proposal creation in the shared
        # governance critical section used by account-state and succession writes.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        if validate_participants is not None:
            validate_participants()
        row = connection.execute(
            """
            INSERT INTO uhi.admin_succession_requests
                (outgoing_subject, incoming_subject, requested_by, reason, expires_at)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING succession_id, outgoing_subject, incoming_subject,
                      requested_by, reason, status, requested_at, expires_at, version
            """,
            (outgoing_subject, incoming_subject, actor_subject, reason, expires_at),
        ).fetchone()
        if row is None:
            raise AdminGovernanceUnavailable("Succession request insert returned no record")
        _insert_audit(
            connection,
            actor_subject=actor_subject,
            action="administrator_succession_requested",
            outcome="succeeded",
            target_subject=incoming_subject,
            reason=reason,
            request_id=request_id,
            details={
                "succession_id": str(row["succession_id"]),
                "outgoing_subject": outgoing_subject,
            },
        )
    return dict(row)


def approve_succession_request(
    succession_id: UUID,
    *,
    expected_version: int,
    approver_subject: str,
    validate_approver: Callable[[], None] | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Record one independent approval after revalidating authority under the governance lock."""
    _require_storage()
    with _connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        if validate_approver is not None:
            validate_approver()
        current = connection.execute(
            "SELECT * FROM uhi.admin_succession_requests WHERE succession_id = %s FOR UPDATE",
            (succession_id,),
        ).fetchone()
        if current is None:
            raise AdminGovernanceNotFound("Succession request was not found")
        if current["version"] != expected_version or current["status"] not in {
            "pending",
            "approved",
        }:
            raise AdminGovernanceConflict("Succession request changed or is not actionable")
        if current["expires_at"] <= datetime.now(UTC):
            raise AdminGovernanceConflict("Succession request has expired")
        if approver_subject in {
            current["requested_by"],
            current["outgoing_subject"],
            current["incoming_subject"],
        }:
            raise AdminGovernanceConflict("Requester and succession principals cannot approve")
        if current["first_approver"] is None:
            row = connection.execute(
                """
                UPDATE uhi.admin_succession_requests
                   SET first_approver = %s, first_approved_at = now(),
                       status = 'pending', version = version + 1
                 WHERE succession_id = %s
                RETURNING succession_id, status, first_approver, second_approver, version
                """,
                (approver_subject, succession_id),
            ).fetchone()
            action = "administrator_succession_first_approval"
        else:
            if current["first_approver"] == approver_subject:
                raise AdminGovernanceConflict("Succession requires a second distinct approver")
            row = connection.execute(
                """
                UPDATE uhi.admin_succession_requests
                   SET second_approver = %s, second_approved_at = now(),
                       status = 'approved', version = version + 1
                 WHERE succession_id = %s
                RETURNING succession_id, status, first_approver, second_approver, version
                """,
                (approver_subject, succession_id),
            ).fetchone()
            action = "administrator_succession_second_approval"
        if row is None:
            raise AdminGovernanceUnavailable("Succession approval returned no record")
        _insert_audit(
            connection,
            actor_subject=approver_subject,
            action=action,
            outcome="succeeded",
            target_subject=current["incoming_subject"],
            reason=current["reason"],
            request_id=request_id,
            details={"succession_id": str(succession_id), "status": row["status"]},
        )
    return dict(row)


def record_reviewer_role_change(
    *,
    actor_subject: str,
    actor_email: str | None,
    target_subject: str,
    target_email: str | None,
    previous_roles: list[str],
    new_roles: list[str],
    phase: str,
    outcome: str,
    reason: str | None = None,
) -> dict[str, Any]:
    """Persist a reviewer-role change phase before/after the external Auth operation."""
    _require_storage()
    if phase not in {"requested", "completed"}:
        raise ValueError("Reviewer role audit phase is invalid")
    if not set(previous_roles).issubset(INVITABLE_ROLES) or not set(new_roles).issubset(
        INVITABLE_ROLES
    ):
        raise ValueError("Reviewer role audit contains an unsupported role")
    with _connect() as connection:
        return _insert_audit(
            connection,
            actor_subject=actor_subject,
            actor_email=actor_email,
            action=f"reviewer_roles_{phase}",
            target_subject=target_subject,
            target_email=target_email,
            outcome=outcome,
            reason=reason,
            details={
                "previous_roles": sorted(set(previous_roles)),
                "new_roles": sorted(set(new_roles)),
            },
        )


def read_reviewer_role_audit(*, limit: int = 10000) -> dict[str, Any]:
    """Read the complete reviewer-role audit chain and verify every stored event."""
    _require_storage()
    if not 1 <= limit <= 10000:
        raise ValueError("Audit limit must be between 1 and 10000")
    with _connect() as connection:
        rows = connection.execute(
            """
            WITH chain AS (
                SELECT event_id, chain_position, event_uuid, occurred_at,
                       actor_subject, actor_email, action, target_subject,
                       target_email, outcome, reason, request_id, details,
                       previous_event_hash, event_hash,
                       row_number() OVER (ORDER BY chain_position) AS expected_position,
                       lag(event_hash) OVER (ORDER BY chain_position) AS expected_previous_hash,
                       extensions.digest(
                         convert_to(jsonb_build_object(
                           'event_uuid', event_uuid,
                           'occurred_at', occurred_at,
                           'actor_subject', actor_subject,
                           'actor_email', actor_email,
                           'action', action,
                           'target_subject', target_subject,
                           'target_email', target_email,
                           'outcome', outcome,
                           'reason', reason,
                           'request_id', request_id,
                           'details', details,
                           'previous_event_hash',
                             CASE WHEN previous_event_hash IS NULL THEN NULL
                                  ELSE encode(previous_event_hash, 'hex') END
                         )::text, 'UTF8'),
                         'sha256'
                       ) AS calculated_hash
                  FROM uhi.admin_audit_events
            )
            SELECT event_id, chain_position, event_uuid, occurred_at,
                   actor_subject, actor_email, action, target_subject,
                   target_email, outcome, reason, request_id, details,
                   encode(previous_event_hash, 'hex') AS previous_event_hash,
                   encode(event_hash, 'hex') AS event_hash,
                   chain_position = expected_position
                     AND event_hash = calculated_hash
                     AND previous_event_hash IS NOT DISTINCT FROM expected_previous_hash
                     AS event_verified
              FROM chain
             ORDER BY chain_position
             LIMIT %s
            """,
            (limit,),
        ).fetchall()
        total_row = connection.execute(
            "SELECT count(*) AS event_count FROM uhi.admin_audit_events"
        ).fetchone()
        if total_row is None:
            raise AdminGovernanceUnavailable("Audit event count query returned no record")
        total = total_row["event_count"]
        head = connection.execute(
            """
            SELECT last_chain_position,
                   encode(last_event_hash, 'hex') AS last_event_hash
              FROM uhi.admin_audit_chain_head
             WHERE singleton = true
            """
        ).fetchone()
    events = [dict(row) for row in rows]
    page_complete = len(events) == total
    verified = page_complete and all(row["event_verified"] for row in events)
    if total == 0:
        verified = bool(
            head and head["last_chain_position"] is None and head["last_event_hash"] is None
        )
    elif page_complete and events:
        last = events[-1]
        verified = verified and (
            head is not None
            and head["last_chain_position"] == last["chain_position"]
            and head["last_event_hash"] == last["event_hash"]
        )
    return {
        "verified": verified,
        "event_count": total,
        "events": events,
        "truncated": not page_complete,
        "chain_head": dict(head) if head else None,
    }


def import_legacy_reviewer_role_events(events: list[dict[str, Any]]) -> dict[str, int]:
    """Import a pre-validated JSONL audit history once, preserving legacy evidence."""
    _require_storage()
    imported = 0
    skipped = 0
    with _connect() as connection:
        for event in events:
            legacy_hash = event.get("event_sha256")
            actor_subject = event.get("actor_subject")
            target_subject = event.get("target_subject")
            if (
                not isinstance(legacy_hash, str)
                or not legacy_hash
                or not isinstance(actor_subject, str)
                or not actor_subject
                or not isinstance(target_subject, str)
                or not target_subject
            ):
                raise ValueError("Legacy audit event is missing required identity or digest fields")
            request_id = f"legacy-reviewer-role-audit:{legacy_hash}"
            existing = connection.execute(
                """
                SELECT event_id FROM uhi.admin_audit_events
                 WHERE action = 'reviewer_roles_legacy_imported'
                   AND request_id = %s
                 LIMIT 1
                """,
                (request_id,),
            ).fetchone()
            if existing:
                skipped += 1
                continue
            previous_roles = event.get("previous_roles", [])
            new_roles = event.get("new_roles", [])
            if (
                not isinstance(previous_roles, list)
                or not isinstance(new_roles, list)
                or not set(previous_roles).issubset(INVITABLE_ROLES)
                or not set(new_roles).issubset(INVITABLE_ROLES)
            ):
                raise ValueError("Legacy audit event contains unsupported role values")
            _insert_audit(
                connection,
                actor_subject=actor_subject,
                action="reviewer_roles_legacy_imported",
                target_subject=target_subject,
                outcome="succeeded",
                request_id=request_id,
                details={
                    "legacy_changed_at_utc": event.get("changed_at_utc"),
                    "legacy_event_sha256": legacy_hash,
                    "legacy_previous_event_sha256": event.get("previous_event_sha256"),
                    "previous_roles": sorted(set(previous_roles)),
                    "new_roles": sorted(set(new_roles)),
                    "legacy_schema_version": event.get("schema_version"),
                },
            )
            imported += 1
    return {"imported": imported, "skipped": skipped}


def expire_due_invitations(
    *, limit: int = 200, actor_subject: str = "system:invitation-expiry"
) -> dict[str, Any]:
    """Expire due pending invitations in a bounded, audited transaction."""
    _require_storage()
    if not 1 <= limit <= 500:
        raise ValueError("Expiry batch size must be between 1 and 500")
    expired: list[dict[str, Any]] = []
    with _connect() as connection:
        # Use the same lock as invitation acceptance and administrator changes.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        rows = connection.execute(
            """
            SELECT invitation_id, normalized_email
              FROM uhi.admin_invitations
             WHERE status = 'pending' AND expires_at <= now()
             ORDER BY expires_at, invitation_id
             LIMIT %s
             FOR UPDATE SKIP LOCKED
            """,
            (limit,),
        ).fetchall()
        for current in rows:
            row = connection.execute(
                """
                UPDATE uhi.admin_invitations
                   SET status = 'expired', version = version + 1
                 WHERE invitation_id = %s AND status = 'pending'
                RETURNING invitation_id, email, assigned_roles, status,
                          expires_at, version
                """,
                (current["invitation_id"],),
            ).fetchone()
            if row is None:
                continue
            _insert_audit(
                connection,
                actor_subject=actor_subject,
                action="administrator_invitation_expired",
                outcome="succeeded",
                target_email=current["normalized_email"],
                details={"invitation_id": str(current["invitation_id"])},
            )
            expired.append(dict(row))
    return {"expired_count": len(expired), "invitations": expired}


def list_invitations(
    *, limit: int = 100, before_created_at: datetime | None = None
) -> dict[str, Any]:
    """List invitation metadata without exposing token digests."""
    _require_storage()
    if not 1 <= limit <= 200:
        raise ValueError("Invitation page size must be between 1 and 200")
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT invitation_id, email, assigned_roles, status, created_by,
                   created_at, expires_at, last_sent_at, resend_count,
                   accepted_by, accepted_at, revoked_by, revoked_at,
                   revoke_reason, version
              FROM uhi.admin_invitations
             WHERE (%s IS NULL OR created_at < %s)
             ORDER BY created_at DESC, invitation_id DESC
             LIMIT %s
            """,
            (before_created_at, before_created_at, limit + 1),
        ).fetchall()
    has_more = len(rows) > limit
    page = [dict(row) for row in rows[:limit]]
    next_cursor = page[-1]["created_at"].isoformat() if has_more and page else None
    return {"invitations": page, "has_more": has_more, "next_before_created_at": next_cursor}


def accept_invitation(
    raw_token: str,
    *,
    auth_subject: str,
    authenticated_email: str,
    provision_auth_roles: Callable[[list[str]], None],
    request_id: str | None = None,
) -> dict[str, Any]:
    """Consume a pending invitation once, binding it to the verified Auth email.

    The Auth role update runs while the invitation row is locked. The local
    acceptance state and audit event commit together. Supabase Auth and
    PostgreSQL remain separate systems; a commit failure after Auth succeeds
    requires reconciliation rather than blind retry.
    """
    _require_storage()
    subject = auth_subject.strip()
    email = authenticated_email.strip().lower()
    if not subject or not email:
        raise ValueError("Authenticated account identity is required")
    digest = _digest_token(raw_token)
    with _connect() as connection:
        # Serialize invitation acceptance with account suspension and
        # reinstatement. The Auth role callback runs while this lock is held,
        # so a concurrent suspension cannot pass between the status check
        # and role provisioning.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        current = connection.execute(
            """
            SELECT invitation_id, normalized_email, assigned_roles, status,
                   expires_at, version
              FROM uhi.admin_invitations
             WHERE token_digest = %s
             FOR UPDATE
            """,
            (digest,),
        ).fetchone()
        if current is None:
            raise AdminGovernanceNotFound("Invitation token is invalid")
        if current["status"] != "pending":
            raise AdminGovernanceConflict("Invitation is no longer pending")
        if current["expires_at"] <= datetime.now(UTC):
            raise AdminGovernanceConflict("Invitation has expired")
        if current["normalized_email"] != email:
            raise AdminGovernanceConflict(
                "Invitation email does not match the authenticated account"
            )
        roles = sorted(set(current["assigned_roles"]))
        if not roles or not set(roles).issubset(INVITABLE_ROLES):
            raise AdminGovernanceConflict("Invitation contains unsupported roles")

        provision_auth_roles(roles)

        row = connection.execute(
            """
            UPDATE uhi.admin_invitations
               SET status = 'accepted', accepted_by = %s, accepted_at = now(),
                   version = version + 1
             WHERE invitation_id = %s AND status = 'pending' AND version = %s
            RETURNING invitation_id, email, assigned_roles, status,
                      accepted_by, accepted_at, version
            """,
            (subject, current["invitation_id"], current["version"]),
        ).fetchone()
        if row is None:
            raise AdminGovernanceConflict("Invitation changed during acceptance")
        _insert_audit(
            connection,
            actor_subject=subject,
            action="administrator_invitation_accepted",
            outcome="succeeded",
            target_subject=subject,
            target_email=email,
            request_id=request_id,
            details={"invitation_id": str(current["invitation_id"]), "roles": roles},
        )
    return dict(row)


def get_account_state(auth_subject: str) -> dict[str, Any]:
    """Return an account's durable governance state, defaulting to active version zero."""
    _require_storage()
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT auth_subject, normalized_email, status, reason, changed_by,
                   changed_at, reinstated_by, reinstated_at,
                   roles_before_suspension, version
              FROM uhi.admin_account_states
             WHERE auth_subject = %s
            """,
            (auth_subject,),
        ).fetchone()
    if row is None:
        return {
            "auth_subject": auth_subject,
            "status": "active",
            "roles_before_suspension": [],
            "version": 0,
        }
    return dict(row)


def transition_account_state_with_auth_update(
    auth_subject: str,
    *,
    email: str,
    status: str,
    actor_subject: str,
    reason: str,
    roles_before_suspension: list[str],
    update_auth: Callable[[str, list[str]], None],
    expected_version: int,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Coordinate a Supabase account ban/role change with a locked audited DB transition.

    Supabase Auth and PostgreSQL are separate systems. A database commit failure
    after the Auth callback succeeds requires operator reconciliation.
    """
    _require_storage()
    if status not in ACCOUNT_STATES:
        raise ValueError("Account state is invalid")
    if len(reason.strip()) < 10:
        raise ValueError("A reason of at least 10 characters is required")
    subject = auth_subject.strip()
    normalized_email = email.strip().lower()
    roles = sorted(set(roles_before_suspension))
    allowed_roles = {"artifact_reviewer", "artifact_approver", "platform_admin"}
    if not subject or not normalized_email or not set(roles).issubset(allowed_roles):
        raise ValueError("A valid administrator account is required")
    if status == "suspended" and not roles:
        raise ValueError("Suspension requires at least one existing administrator role")

    with _connect() as connection:
        # Serialize this Auth-changing transition with invitation acceptance
        # and recovery completion before reading state or invoking Auth.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        current = connection.execute(
            "SELECT * FROM uhi.admin_account_states WHERE auth_subject = %s FOR UPDATE",
            (subject,),
        ).fetchone()
        current_status = current["status"] if current else "active"
        current_version = current["version"] if current else 0
        if current_version != expected_version:
            raise AdminGovernanceConflict("Account state version does not match")
        if current_status == status:
            raise AdminGovernanceConflict("Account is already in the requested state")

        if status == "suspended":
            if current_status != "active":
                raise AdminGovernanceConflict("Only active accounts can be suspended")
            restore_roles = roles
            update_auth("suspended", [])
        else:
            if current is None or current_status != "suspended":
                raise AdminGovernanceConflict("Only suspended accounts can be reinstated")
            saved_roles = current.get("roles_before_suspension") or []
            if not saved_roles or not set(saved_roles).issubset(allowed_roles):
                raise AdminGovernanceConflict("Saved account roles are missing or invalid")
            restore_roles = sorted(set(saved_roles))
            update_auth("active", restore_roles)

        if current is None:
            row = connection.execute(
                """
                INSERT INTO uhi.admin_account_states
                    (auth_subject, normalized_email, status, reason, changed_by,
                     roles_before_suspension)
                VALUES (%s, %s, 'suspended', %s, %s, %s)
                RETURNING auth_subject, normalized_email, status, reason,
                          changed_by, changed_at, reinstated_by, reinstated_at,
                          roles_before_suspension, version
                """,
                (subject, normalized_email, reason.strip(), actor_subject, Jsonb(restore_roles)),
            ).fetchone()
        else:
            row = connection.execute(
                """
                UPDATE uhi.admin_account_states
                   SET normalized_email = %s, status = %s, reason = %s,
                       changed_by = %s, changed_at = now(),
                       reinstated_by = CASE WHEN %s = 'active' THEN %s ELSE NULL END,
                       reinstated_at = CASE WHEN %s = 'active' THEN now() ELSE NULL END,
                       roles_before_suspension = CASE WHEN %s = 'suspended' THEN %s::jsonb WHEN %s = 'active' THEN '[]'::jsonb ELSE roles_before_suspension END,
                       version = version + 1
                 WHERE auth_subject = %s
                RETURNING auth_subject, normalized_email, status, reason,
                          changed_by, changed_at, reinstated_by, reinstated_at,
                          roles_before_suspension, version
                """,
                (
                    normalized_email,
                    status,
                    reason.strip(),
                    actor_subject,
                    status,
                    actor_subject,
                    status,
                    status,
                    Jsonb(restore_roles),
                    status,
                    subject,
                ),
            ).fetchone()
        if row is None:
            raise AdminGovernanceUnavailable("Account-state transition returned no record")

        _insert_audit(
            connection,
            actor_subject=actor_subject,
            action=f"administrator_account_{status}",
            outcome="succeeded",
            target_subject=subject,
            target_email=normalized_email,
            reason=reason.strip(),
            request_id=request_id,
            details={
                "version": row["version"],
                "roles": restore_roles,
                "auth_ban_applied": status == "suspended",
            },
        )
    return dict(row)


def get_succession_request(succession_id: UUID) -> dict[str, Any]:
    """Fetch a succession request without exposing unrelated account data."""
    _require_storage()
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT succession_id, outgoing_subject, incoming_subject, requested_by,
                   reason, status, requested_at, expires_at, first_approver,
                   first_approved_at, second_approver, second_approved_at,
                   completed_at, version
              FROM uhi.admin_succession_requests
             WHERE succession_id = %s
            """,
            (succession_id,),
        ).fetchone()
    if row is None:
        raise AdminGovernanceNotFound("Succession request was not found")
    return dict(row)


def list_succession_requests(*, limit: int = 100) -> list[dict[str, Any]]:
    """List bounded succession metadata including approval identities and versions."""
    _require_storage()
    if not 1 <= limit <= 200:
        raise ValueError("Succession list limit must be between 1 and 200")
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT succession_id, outgoing_subject, incoming_subject, requested_by,
                   reason, status, requested_at, expires_at, first_approver,
                   first_approved_at, second_approver, second_approved_at,
                   completed_at, version
              FROM uhi.admin_succession_requests
             ORDER BY requested_at DESC, succession_id DESC
             LIMIT %s
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def transition_succession_request(
    succession_id: UUID,
    *,
    expected_version: int,
    new_status: str,
    actor_subject: str,
    reason: str,
    validate_actor: Callable[[], None] | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Reject, cancel or expire a succession request with an audit event."""
    _require_storage()
    if new_status not in {"rejected", "cancelled", "expired"}:
        raise ValueError("Succession transition is invalid")
    if len(reason.strip()) < 10:
        raise ValueError("A reason of at least 10 characters is required")
    with _connect() as connection:
        # Serialize decision transitions with approvals and administrator transfers.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        if validate_actor is not None:
            validate_actor()
        current = connection.execute(
            "SELECT * FROM uhi.admin_succession_requests WHERE succession_id = %s FOR UPDATE",
            (succession_id,),
        ).fetchone()
        if current is None:
            raise AdminGovernanceNotFound("Succession request was not found")
        if current["version"] != expected_version or current["status"] not in {
            "pending",
            "approved",
        }:
            raise AdminGovernanceConflict("Succession request changed or is no longer actionable")
        if new_status == "expired" and current["expires_at"] > datetime.now(UTC):
            raise AdminGovernanceConflict("Succession request has not expired")
        row = connection.execute(
            """
            UPDATE uhi.admin_succession_requests
               SET status = %s, reason = %s, version = version + 1
             WHERE succession_id = %s
            RETURNING succession_id, outgoing_subject, incoming_subject, requested_by,
                      reason, status, requested_at, expires_at, first_approver,
                      first_approved_at, second_approver, second_approved_at,
                      completed_at, version
            """,
            (new_status, reason.strip(), succession_id),
        ).fetchone()
        if row is None:
            raise AdminGovernanceUnavailable("Succession transition returned no record")
        _insert_audit(
            connection,
            actor_subject=actor_subject,
            action=f"administrator_succession_{new_status}",
            outcome="succeeded",
            target_subject=current["incoming_subject"],
            reason=reason.strip(),
            request_id=request_id,
            details={"succession_id": str(succession_id), "version": row["version"]},
        )
    return dict(row)


def complete_succession_with_auth_update(
    succession_id: UUID,
    *,
    expected_version: int,
    actor_subject: str,
    update_auth: Callable[[str, str], None],
    request_id: str | None = None,
) -> dict[str, Any]:
    """Transfer platform-admin authority only after two distinct approvals."""
    _require_storage()
    with _connect() as connection:
        # Serialize succession with invitation, recovery and account-state changes.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (731904260118,))
        current = connection.execute(
            "SELECT * FROM uhi.admin_succession_requests WHERE succession_id = %s FOR UPDATE",
            (succession_id,),
        ).fetchone()
        if current is None:
            raise AdminGovernanceNotFound("Succession request was not found")
        if current["version"] != expected_version or current["status"] != "approved":
            raise AdminGovernanceConflict(
                "Succession requires two approvals and the current version"
            )
        if current["expires_at"] <= datetime.now(UTC):
            raise AdminGovernanceConflict("Succession request has expired")
        if (
            not current["first_approver"]
            or not current["second_approver"]
            or current["first_approver"] == current["second_approver"]
        ):
            raise AdminGovernanceConflict("Two distinct approvals are required")
        if actor_subject not in {current["outgoing_subject"], current["requested_by"]}:
            raise AdminGovernanceConflict(
                "Only the outgoing administrator or requester may execute the approved transfer"
            )
        update_auth(current["outgoing_subject"], current["incoming_subject"])
        row = connection.execute(
            """
            UPDATE uhi.admin_succession_requests
               SET status = 'completed', completed_at = now(), version = version + 1
             WHERE succession_id = %s
            RETURNING succession_id, outgoing_subject, incoming_subject, requested_by,
                      reason, status, requested_at, expires_at, first_approver,
                      first_approved_at, second_approver, second_approved_at,
                      completed_at, version
            """,
            (succession_id,),
        ).fetchone()
        if row is None:
            raise AdminGovernanceUnavailable("Succession completion returned no record")
        _insert_audit(
            connection,
            actor_subject=actor_subject,
            action="administrator_succession_completed",
            outcome="succeeded",
            target_subject=current["incoming_subject"],
            reason=current["reason"],
            request_id=request_id,
            details={
                "succession_id": str(succession_id),
                "outgoing_subject": current["outgoing_subject"],
                "first_approver": current["first_approver"],
                "second_approver": current["second_approver"],
                "version": row["version"],
            },
        )
    return dict(row)
