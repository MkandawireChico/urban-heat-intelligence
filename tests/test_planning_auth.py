"""Server-side authentication boundary tests for planning APIs."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient

import heatadapt.api as api


@pytest.mark.auth_boundary
@pytest.mark.parametrize(
    "path,method",
    [
        ("/api/v1/equity/metrics/calculate", "post"),
        ("/api/v1/scenarios/rank-sensitivity", "post"),
        ("/api/v1/decisions", "get"),
        ("/api/v1/decisions/example", "get"),
        ("/api/v1/decisions/example/history", "get"),
        ("/api/v1/decisions", "post"),
        ("/api/v1/decisions/example", "put"),
        ("/api/v1/monitoring-plans", "get"),
        ("/api/v1/monitoring-plans", "post"),
        ("/api/v1/monitoring-plans/example", "get"),
        ("/api/v1/monitoring-plans/example", "put"),
        ("/api/v1/monitoring-plans/example/history", "get"),
        ("/api/v1/monitoring-plans/example/report.pdf", "get"),
        ("/api/v1/monitoring-plans/example/report-consistency", "get"),
        ("/api/v1/monitoring-plans/example/audit-export", "get"),
        ("/api/v1/monitoring-plans/example/observations/OUT-1/2026-01-01/evidence", "post"),
        ("/api/v1/monitoring-plans/example/observations/OUT-1/2026-01-01/evidence", "get"),
        ("/api/v1/monitoring-plans/example/observations/OUT-1/2026-01-01/review", "post"),
        ("/api/v1/monitoring-imports/example", "get"),
        ("/api/v1/monitoring-imports/example/cancel", "post"),
        ("/api/v1/monitoring-imports/example/commit", "post"),
        ("/api/v1/monitoring-imports/preview", "post"),
        ("/api/v1/monitoring-alerts", "get"),
        ("/api/v1/monitoring-alert-reviews", "get"),
        ("/api/v1/monitoring-alert-reviews", "post"),
        ("/api/v1/monitoring-evidence/integrity", "get"),
        ("/api/v1/monitoring-evidence/example/content", "get"),
        ("/api/v1/interventions/monitoring-assess", "post"),
        ("/api/v1/interventions/feasibility-assess", "post"),
        ("/api/v1/interventions/portfolio-optimise", "post"),
        ("/api/v1/interventions/portfolio-stress-test", "post"),
    ],
)
def test_planning_routes_reject_missing_session(path: str, method: str) -> None:
    response = getattr(TestClient(api.app), method)(path)
    assert response.status_code == 401


@pytest.mark.auth_boundary
def test_planning_route_rejects_malformed_authorization_header() -> None:
    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Basic invalid"}
    )
    assert response.status_code == 401
    assert "Bearer" in response.json()["detail"]


@pytest.mark.auth_boundary
def test_planning_route_rejects_invalid_or_revoked_supabase_token(monkeypatch) -> None:
    def reject_token(request, timeout):
        raise HTTPError(request.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(api, "urlopen", reject_token)
    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Bearer expired-token"}
    )
    assert response.status_code == 401
    assert "invalid, expired or revoked" in response.json()["detail"]


@pytest.mark.auth_boundary
def test_planning_route_rejects_anonymous_supabase_account(monkeypatch) -> None:
    class AuthResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
                    "is_anonymous": True,
                    "app_metadata": {},
                }
            ).encode()

    monkeypatch.setattr(api, "urlopen", lambda request, timeout: AuthResponse())
    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Bearer anonymous-token"}
    )
    assert response.status_code == 401
    assert "registered Supabase account" in response.json()["detail"]


@pytest.mark.auth_boundary
def test_planning_route_rejects_suspended_supabase_account(monkeypatch) -> None:
    class AuthResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
                    "is_anonymous": False,
                    "banned_until": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                    "app_metadata": {},
                }
            ).encode()

    monkeypatch.setattr(api, "urlopen", lambda request, timeout: AuthResponse())
    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Bearer suspended-token"}
    )
    assert response.status_code == 401
    assert "suspended" in response.json()["detail"]


@pytest.mark.auth_boundary
@pytest.mark.parametrize("banned_until", [123, [], " ", "not-a-timestamp", "2026-12-26T17:00:00"])
def test_planning_route_rejects_malformed_supabase_ban_status(monkeypatch, banned_until) -> None:
    class AuthResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
                    "is_anonymous": False,
                    "banned_until": banned_until,
                    "app_metadata": {},
                }
            ).encode()

    monkeypatch.setattr(api, "urlopen", lambda request, timeout: AuthResponse())
    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Bearer malformed-ban-status"}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Supabase account status is invalid"


@pytest.mark.auth_boundary
def test_planning_route_fails_closed_when_governance_account_state_is_unavailable(
    monkeypatch,
) -> None:
    class AuthResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
                    "is_anonymous": False,
                    "app_metadata": {"heatadapt_roles": ["artifact_reviewer"]},
                }
            ).encode()

    def unavailable(subject):
        raise api.AdminGovernanceUnavailable("database unavailable")

    monkeypatch.setattr(api, "urlopen", lambda request, timeout: AuthResponse())
    monkeypatch.setattr(api, "get_account_state", unavailable)
    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Bearer governance-unavailable"}
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "Administrator account state could not be verified"


@pytest.mark.auth_boundary
def test_valid_supabase_session_reaches_planning_handler(monkeypatch) -> None:
    monkeypatch.setattr(
        api,
        "_supabase_identity_from_authorization",
        lambda authorization, required=True: {
            "subject": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
            "email": "planner@example.org",
            "email_confirmed_at": "2026-01-01T00:00:00Z",
            "app_metadata": {},
            "roles": [],
        },
    )
    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Bearer valid-session"}
    )
    assert response.status_code == 200


@pytest.mark.auth_boundary
def test_public_scientific_project_endpoint_stays_anonymous() -> None:
    client = TestClient(api.app)
    response = client.get("/api/v1/project")
    assert response.status_code == 200
    evidence = client.get("/api/v1/evidence")
    assert evidence.status_code == 200


@pytest.mark.auth_boundary
def test_cors_preflight_allows_authorized_put_requests() -> None:
    response = TestClient(api.app).options(
        "/api/v1/decisions/example",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "PUT" in response.headers["access-control-allow-methods"]
    actual = TestClient(api.app).get("/api/v1/project", headers={"Origin": "http://localhost:5173"})
    assert actual.status_code == 200
    exposed = actual.headers["access-control-expose-headers"].lower()
    for header in (
        "x-monitoring-snapshot-id",
        "x-monitoring-record-version",
        "x-monitoring-record-hash",
        "x-monitoring-evidence-snapshot-id",
        "x-monitoring-report-snapshot-id",
    ):
        assert header in exposed


@pytest.mark.auth_boundary
@pytest.mark.parametrize(
    "path,filename,content_type",
    [
        ("/api/v1/data-intake/artifacts", "candidate.csv", "text/csv"),
        ("/api/v1/data-intake/geojson", "boundary.geojson", "application/geo+json"),
    ],
)
def test_data_intake_uploads_reject_missing_session(
    path: str, filename: str, content_type: str
) -> None:
    response = TestClient(api.app).post(
        path,
        data={
            "dataset_id": "auth-boundary-test",
            "source_name": "Test source",
            "source_url": "https://example.org/source",
            "licence": "Test licence",
            "source_version": "1",
            "intended_use": "Authentication boundary regression test",
        },
        files={"file": (filename, b"{}", content_type)},
    )
    assert response.status_code == 401


@pytest.mark.auth_boundary
def test_reviewer_role_update_preserves_platform_admin_role(monkeypatch) -> None:
    target_id = "c9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13"
    updates = []
    lock_state = {"held": False, "operations": 0}

    def governance_lock(operation):
        lock_state["held"] = True
        lock_state["operations"] += 1
        try:
            return operation()
        finally:
            lock_state["held"] = False

    monkeypatch.setattr(api, "run_with_governance_lock", governance_lock)
    monkeypatch.setattr(
        api,
        "_require_platform_admin",
        lambda authorization: {
            "subject": "a9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
            "email": "admin@example.org",
        },
    )
    monkeypatch.setattr(api, "get_reviewer_role_audit", lambda authorization: {"verified": True})
    monkeypatch.setattr(
        api, "get_account_state", lambda subject: {"status": "active", "version": 0}
    )

    def audit_event(**kwargs):
        assert lock_state["held"] is True

    monkeypatch.setattr(api, "record_reviewer_role_change", audit_event)

    def auth_request(method, path, payload=None):
        assert lock_state["held"] is True
        if method == "GET":
            if path == "users/a9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13":
                return {
                    "id": "a9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
                    "email": "admin@example.org",
                    "app_metadata": {"heatadapt_roles": ["platform_admin"]},
                }
            return {
                "id": target_id,
                "email": "target@example.org",
                "app_metadata": {
                    "heatadapt_roles": ["platform_admin", "artifact_reviewer"],
                    "other": "preserve",
                },
            }
        updates.append(payload)
        return {"id": target_id}

    monkeypatch.setattr(api, "_supabase_admin_request", auth_request)
    result = api.update_reviewer_account_roles(
        target_id,
        api.ReviewerRoleAssignmentRequest(roles=["artifact_approver"]),
        authorization="Bearer admin-token",
    )
    assert updates[0]["app_metadata"]["heatadapt_roles"] == ["artifact_approver", "platform_admin"]
    assert updates[0]["app_metadata"]["other"] == "preserve"
    assert result["roles"] == ["artifact_approver"]
    assert lock_state["operations"] == 1
    assert lock_state["held"] is False


@pytest.mark.auth_boundary
def test_reviewer_role_update_rejects_suspended_target(monkeypatch) -> None:
    target_id = "d9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13"
    actor_id = "a9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13"
    monkeypatch.setattr(api, "run_with_governance_lock", lambda operation: operation())
    monkeypatch.setattr(
        api,
        "_require_platform_admin",
        lambda authorization: {
            "subject": "a9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
            "email": "admin@example.org",
        },
    )
    monkeypatch.setattr(api, "get_reviewer_role_audit", lambda authorization: {"verified": True})
    monkeypatch.setattr(
        api,
        "get_account_state",
        lambda subject: {
            "status": "suspended" if subject == target_id else "active",
            "version": 2,
        },
    )

    def fake_auth_request(method, path, payload=None):
        subject = path.removeprefix("users/")
        if subject == actor_id:
            return {
                "id": actor_id,
                "email": "admin@example.org",
                "app_metadata": {"heatadapt_roles": ["platform_admin"]},
            }
        return {
            "id": target_id,
            "email": "target@example.org",
            "app_metadata": {"heatadapt_roles": []},
        }

    monkeypatch.setattr(api, "_supabase_admin_request", fake_auth_request)
    with pytest.raises(api.HTTPException) as error:
        api.update_reviewer_account_roles(
            target_id,
            api.ReviewerRoleAssignmentRequest(roles=["artifact_reviewer"]),
            authorization="Bearer admin-token",
        )
    assert error.value.status_code == 409


@pytest.mark.auth_boundary
@pytest.mark.parametrize("ban_offset,expected", [(-60, False), (60, True)])
def test_platform_admin_roster_checks_actual_ban_expiry(ban_offset, expected) -> None:
    expiry = (datetime.now(UTC) + timedelta(seconds=ban_offset)).isoformat()
    assert api._supabase_account_is_currently_banned({"banned_until": expiry}) is expected


@pytest.mark.auth_boundary
def test_platform_admin_roster_treats_missing_ban_as_active() -> None:
    assert api._supabase_account_is_currently_banned({"banned_until": None}) is False
    assert api._supabase_account_is_currently_banned({}) is False


@pytest.mark.auth_boundary
@pytest.mark.parametrize("ban_value", [123, "", " ", "not-a-timestamp", "2026-12-26T17:00:00"])
def test_platform_admin_roster_rejects_malformed_ban_expiry(ban_value) -> None:
    with pytest.raises(api.HTTPException) as error:
        api._supabase_account_is_currently_banned({"banned_until": ban_value})
    assert error.value.status_code == 502


@pytest.mark.auth_boundary
@pytest.mark.parametrize(
    "ban_value,expected",
    [
        (None, False),
        ("", None),
        ("not-a-timestamp", None),
    ],
)
def test_succession_account_ban_status_uses_expiry_validation(ban_value, expected) -> None:
    if expected is None:
        with pytest.raises(api.HTTPException) as error:
            api._supabase_account_is_currently_banned({"banned_until": ban_value})
        assert error.value.status_code == 502
    else:
        assert api._supabase_account_is_currently_banned({"banned_until": ban_value}) is expected


@pytest.mark.auth_boundary
def test_succession_account_with_expired_ban_is_eligible_for_transfer_check() -> None:
    expired = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    assert api._supabase_account_is_currently_banned({"banned_until": expired}) is False


@pytest.mark.auth_boundary
def test_succession_account_with_current_ban_is_ineligible_for_transfer_check() -> None:
    active = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
    assert api._supabase_account_is_currently_banned({"banned_until": active}) is True


@pytest.mark.auth_boundary
def test_recovery_account_validation_accepts_confirmed_privileged_account() -> None:
    account = {
        "email": "Admin@Example.org",
        "email_confirmed_at": "2026-01-01T00:00:00Z",
        "app_metadata": {"heatadapt_roles": ["artifact_reviewer"]},
    }
    assert api._validated_administrator_recovery_email(account) == "admin@example.org"


@pytest.mark.auth_boundary
@pytest.mark.parametrize(
    "account",
    [
        {
            "email": "admin@example.org",
            "email_confirmed_at": "2026-01-01T00:00:00Z",
            "app_metadata": {"heatadapt_roles": []},
        },
        {
            "email": "admin@example.org",
            "email_confirmed_at": None,
            "app_metadata": {"heatadapt_roles": ["platform_admin"]},
        },
        {
            "email": "admin@example.org",
            "email_confirmed_at": "2026-01-01T00:00:00Z",
            "app_metadata": {"heatadapt_roles": ["unknown_role"]},
        },
        {
            "email": "admin@example.org",
            "email_confirmed_at": "2026-01-01T00:00:00Z",
            "banned_until": "not-a-timestamp",
            "app_metadata": {"heatadapt_roles": ["platform_admin"]},
        },
    ],
)
def test_recovery_account_validation_rejects_ineligible_current_account(account) -> None:
    with pytest.raises(api.HTTPException):
        api._validated_administrator_recovery_email(account)


@pytest.mark.auth_boundary
def test_recovery_account_validation_rejects_currently_banned_account() -> None:
    account = {
        "email": "admin@example.org",
        "email_confirmed_at": "2026-01-01T00:00:00Z",
        "banned_until": (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
        "app_metadata": {"heatadapt_roles": ["platform_admin"]},
    }
    with pytest.raises(api.HTTPException) as error:
        api._validated_administrator_recovery_email(account)
    assert error.value.status_code == 409


@pytest.mark.auth_boundary
def test_invitation_acceptance_provisions_only_confirmed_authenticated_identity(
    monkeypatch,
) -> None:
    subject = "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13"
    principal = {
        "subject": subject,
        "email": "reviewer@example.org",
        "email_confirmed_at": "2026-01-01T00:00:00Z",
        "app_metadata": {
            "heatadapt_roles": ["platform_admin"],
            "custom_metadata": "preserve",
        },
        "roles": ["platform_admin"],
    }
    updates = []
    accepted_calls = []

    monkeypatch.setattr(
        api,
        "_supabase_identity_from_authorization",
        lambda authorization: principal,
    )
    monkeypatch.setattr(
        api,
        "get_account_state",
        lambda auth_subject: {"status": "active", "version": 0},
    )

    def auth_request(method, path, payload=None):
        updates.append((method, path, payload))
        if method == "GET":
            return {
                "id": subject,
                "email": "reviewer@example.org",
                "email_confirmed_at": "2026-01-01T00:00:00Z",
                "app_metadata": {
                    "heatadapt_roles": ["platform_admin"],
                    "custom_metadata": "fresh-value",
                    "concurrent_setting": "preserve-me",
                },
            }
        return {"id": subject}

    def accept_stub(token, *, auth_subject, authenticated_email, provision_auth_roles):
        accepted_calls.append((token, auth_subject, authenticated_email))
        provision_auth_roles(["artifact_reviewer"])
        return {
            "invitation_id": "invitation-1",
            "status": "accepted",
            "assigned_roles": ["artifact_reviewer"],
        }

    monkeypatch.setattr(api, "_supabase_admin_request", auth_request)
    monkeypatch.setattr(api, "accept_invitation", accept_stub)

    result = api.accept_administrator_invitation(
        api.AdministratorInvitationAcceptRequest(invitation_token="x" * 64),
        authorization="Bearer confirmed-session",
    )

    assert accepted_calls == [("x" * 64, subject, "reviewer@example.org")]
    assert updates[0][0:2] == ("GET", f"users/{subject}")
    assert updates[1][0:2] == ("PUT", f"users/{subject}")
    metadata = updates[1][2]["app_metadata"]
    assert metadata["heatadapt_roles"] == ["artifact_reviewer", "platform_admin"]
    assert metadata["custom_metadata"] == "fresh-value"
    assert metadata["concurrent_setting"] == "preserve-me"
    assert result["assigned_roles"] == ["artifact_reviewer"]


@pytest.mark.auth_boundary
def test_invitation_acceptance_rejects_unconfirmed_email_before_consuming_token(
    monkeypatch,
) -> None:
    principal = {
        "subject": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
        "email": "reviewer@example.org",
        "email_confirmed_at": None,
        "app_metadata": {},
        "roles": [],
    }
    consumed = []
    monkeypatch.setattr(
        api,
        "_supabase_identity_from_authorization",
        lambda authorization: principal,
    )
    monkeypatch.setattr(
        api,
        "accept_invitation",
        lambda *args, **kwargs: consumed.append(True),
    )

    with pytest.raises(api.HTTPException) as error:
        api.accept_administrator_invitation(
            api.AdministratorInvitationAcceptRequest(invitation_token="x" * 64),
            authorization="Bearer unconfirmed-session",
        )

    assert error.value.status_code == 403
    assert consumed == []


@pytest.mark.auth_boundary
def test_invitation_acceptance_propagates_auth_role_update_failure(monkeypatch) -> None:
    principal = {
        "subject": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
        "email": "reviewer@example.org",
        "email_confirmed_at": "2026-01-01T00:00:00Z",
        "app_metadata": {"heatadapt_roles": []},
        "roles": [],
    }
    monkeypatch.setattr(
        api,
        "_supabase_identity_from_authorization",
        lambda authorization: principal,
    )
    monkeypatch.setattr(
        api,
        "get_account_state",
        lambda auth_subject: {"status": "active", "version": 0},
    )

    def auth_request(method, path, payload=None):
        raise api.HTTPException(status_code=503, detail="Supabase Auth update failed")

    def accept_stub(token, *, auth_subject, authenticated_email, provision_auth_roles):
        provision_auth_roles(["artifact_reviewer"])
        raise AssertionError("Invitation acceptance must stop when Auth role provisioning fails")

    monkeypatch.setattr(api, "_supabase_admin_request", auth_request)
    monkeypatch.setattr(api, "accept_invitation", accept_stub)

    with pytest.raises(api.HTTPException) as error:
        api.accept_administrator_invitation(
            api.AdministratorInvitationAcceptRequest(invitation_token="x" * 64),
            authorization="Bearer confirmed-session",
        )

    assert error.value.status_code == 503


@pytest.mark.auth_boundary
def test_invitation_acceptance_rechecks_suspension_before_role_provisioning(monkeypatch) -> None:
    subject = "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13"
    principal = {
        "subject": subject,
        "email": "reviewer@example.org",
        "email_confirmed_at": "2026-01-01T00:00:00Z",
        "app_metadata": {},
        "roles": [],
    }
    auth_updates = []
    monkeypatch.setattr(
        api,
        "_supabase_identity_from_authorization",
        lambda authorization: principal,
    )
    monkeypatch.setattr(
        api,
        "get_account_state",
        lambda auth_subject: {"status": "suspended", "version": 2},
    )
    monkeypatch.setattr(
        api,
        "_supabase_admin_request",
        lambda method, path, payload=None: auth_updates.append((method, path, payload)),
    )
    monkeypatch.setattr(
        api,
        "accept_invitation",
        lambda token, *, auth_subject, authenticated_email, provision_auth_roles: (
            provision_auth_roles(["artifact_reviewer"])
        ),
    )

    with pytest.raises(api.HTTPException) as error:
        api.accept_administrator_invitation(
            api.AdministratorInvitationAcceptRequest(invitation_token="x" * 64),
            authorization="Bearer suspended-session",
        )

    assert error.value.status_code == 409
    assert auth_updates == []


@pytest.mark.auth_boundary
def test_account_suspension_preserves_latest_supabase_metadata(monkeypatch) -> None:
    target_id = "c9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13"
    reads = 0
    writes = []
    monkeypatch.setattr(
        api,
        "_require_platform_admin",
        lambda authorization: {
            "subject": "a9c76f4a-7d9d-4c21-b5b6-c2b3e9a30d13",
            "email": "admin@example.org",
        },
    )

    def auth_request(method, path, payload=None):
        nonlocal reads
        if method == "GET":
            reads += 1
            return {
                "id": target_id,
                "email": "target@example.org",
                "app_metadata": {
                    "heatadapt_roles": ["artifact_reviewer"],
                    "setting_added_concurrently": "keep-this",
                },
            }
        writes.append(payload)
        return {"id": target_id}

    def transition(*args, update_auth, **kwargs):
        update_auth("suspended", [])
        return {"auth_subject": target_id, "status": "suspended", "version": 1}

    monkeypatch.setattr(api, "_supabase_admin_request", auth_request)
    monkeypatch.setattr(api, "transition_account_state_with_auth_update", transition)
    result = api.suspend_administrator_account(
        uuid.UUID(target_id),
        api.AdministratorAccountStateRequest(
            reason="Security review requires account suspension", expected_version=0
        ),
        authorization="Bearer admin-token",
    )

    assert reads == 2
    assert writes[0]["app_metadata"]["heatadapt_roles"] == []
    assert writes[0]["app_metadata"]["setting_added_concurrently"] == "keep-this"
    assert writes[0]["app_metadata"]["heatadapt_account_suspended"] is True
    assert result["account"]["status"] == "suspended"


@pytest.mark.auth_boundary
def test_account_reinstatement_preserves_latest_supabase_metadata(monkeypatch) -> None:
    target_id = "d9c76f4a-7d9d-4c21-b5c6-c2b3e9a30d13"
    reads = 0
    writes = []
    monkeypatch.setattr(
        api,
        "_require_platform_admin",
        lambda authorization: {
            "subject": "a9c76f4a-7d9d-4c21-b5b6-c2b3e9a30d13",
            "email": "admin@example.org",
        },
    )

    def auth_request(method, path, payload=None):
        nonlocal reads
        if method == "GET":
            reads += 1
            return {
                "id": target_id,
                "email": "target@example.org",
                "app_metadata": {
                    "heatadapt_roles": [],
                    "setting_added_concurrently": "keep-this",
                },
            }
        writes.append(payload)
        return {"id": target_id}

    def transition(*args, update_auth, **kwargs):
        update_auth("active", ["artifact_reviewer"])
        return {"auth_subject": target_id, "status": "active", "version": 2}

    monkeypatch.setattr(api, "_supabase_admin_request", auth_request)
    monkeypatch.setattr(api, "transition_account_state_with_auth_update", transition)
    result = api.reinstate_administrator_account(
        uuid.UUID(target_id),
        api.AdministratorAccountStateRequest(
            reason="Approved reinstatement after review", expected_version=1
        ),
        authorization="Bearer admin-token",
    )

    assert reads == 2
    assert writes[0]["app_metadata"]["heatadapt_roles"] == ["artifact_reviewer"]
    assert writes[0]["app_metadata"]["setting_added_concurrently"] == "keep-this"
    assert writes[0]["app_metadata"]["heatadapt_account_suspended"] is False
    assert result["account"]["status"] == "active"


@pytest.mark.auth_boundary
def test_governance_account_refresh_rejects_concurrent_role_change(monkeypatch) -> None:
    monkeypatch.setattr(
        api,
        "_supabase_admin_request",
        lambda method, path, payload=None: {
            "id": "c9c76f4a-7d9d-4c21-b5c6-c2b3e9a30d13",
            "email": "target@example.org",
            "app_metadata": {"heatadapt_roles": ["artifact_approver"]},
        },
    )
    with pytest.raises(api.HTTPException) as error:
        api._fresh_governance_account_metadata(
            "c9c76f4a-7d9d-4c21-b5c6-c2b3e9a30d13",
            "target@example.org",
            ["artifact_reviewer"],
        )
    assert error.value.status_code == 409


@pytest.mark.auth_boundary
def test_platform_admin_suspension_rechecks_last_admin_inside_transition(monkeypatch) -> None:
    target_id = "c9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13"
    roster_checks = []
    auth_writes = []
    monkeypatch.setattr(
        api,
        "_require_platform_admin",
        lambda authorization: {
            "subject": "a9c76f4a-7d9d-4c21-b5b6-c2b3e9a30d13",
            "email": "admin@example.org",
        },
    )
    monkeypatch.setattr(
        api,
        "_supabase_admin_request",
        lambda method, path, payload=None: (
            {
                "id": target_id,
                "email": "target@example.org",
                "app_metadata": {"heatadapt_roles": ["platform_admin", "artifact_reviewer"]},
            }
            if method == "GET" and path == f"users/{target_id}"
            else auth_writes.append(payload) or {"id": target_id}
        ),
    )

    def roster_guard(subject):
        roster_checks.append(subject)
        if len(roster_checks) == 2:
            raise api.HTTPException(
                status_code=409,
                detail="The last active platform administrator cannot be suspended",
            )

    def transition(*args, update_auth, **kwargs):
        update_auth("suspended", [])

    monkeypatch.setattr(api, "_assert_another_active_platform_admin", roster_guard)
    monkeypatch.setattr(api, "transition_account_state_with_auth_update", transition)

    with pytest.raises(api.HTTPException) as error:
        api.suspend_administrator_account(
            uuid.UUID(target_id),
            api.AdministratorAccountStateRequest(
                reason="Security review requires account suspension",
                expected_version=0,
            ),
            authorization="Bearer admin-token",
        )

    assert error.value.status_code == 409
    assert roster_checks == [target_id, target_id]
    assert auth_writes == []


@pytest.mark.auth_boundary
def test_recovery_rechecks_suspension_inside_password_update(monkeypatch) -> None:
    subject = "c9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13"
    recovery_id = uuid.uuid4()
    state_reads = []
    auth_calls = []

    monkeypatch.setattr(
        api,
        "get_recovery_request_by_token",
        lambda token: {
            "recovery_id": recovery_id,
            "auth_subject": subject,
            "normalized_email": "admin@example.org",
            "status": "verified",
            "expires_at": datetime.now(UTC) + timedelta(minutes=10),
            "version": 2,
        },
    )
    monkeypatch.setattr(
        api,
        "get_account_state",
        lambda auth_subject: (
            state_reads.append(auth_subject)
            or {
                "status": "active" if len(state_reads) == 1 else "suspended",
                "version": len(state_reads),
            }
        ),
    )

    def auth_request(method, path, payload=None):
        auth_calls.append((method, path, payload))
        if method == "GET":
            return {
                "id": subject,
                "email": "admin@example.org",
                "email_confirmed_at": "2026-01-01T00:00:00Z",
                "app_metadata": {"heatadapt_roles": ["platform_admin"]},
            }
        return {"id": subject}

    def complete_stub(*args, update_auth, **kwargs):
        update_auth()
        return {"recovery_id": recovery_id, "status": "completed", "version": 3}

    monkeypatch.setattr(api, "_supabase_admin_request", auth_request)
    monkeypatch.setattr(api, "complete_recovery_with_auth_update", complete_stub)

    with pytest.raises(api.HTTPException) as error:
        api.complete_administrator_recovery(
            api.AdministratorRecoveryCompleteRequest(
                recovery_token="r" * 64,
                email="admin@example.org",
                new_password="NewSecurePassword123!",
            )
        )

    assert error.value.status_code == 403
    assert state_reads == [subject, subject]
    assert auth_calls == [
        ("GET", f"users/{subject}", None),
    ]


@pytest.mark.auth_boundary
def test_recovery_rechecks_current_email_and_privileged_roles_before_password_update(
    monkeypatch,
) -> None:
    subject = "d9c76f4a-7d9d-4c21-b5c6-c2b3e9a30d13"
    recovery_id = uuid.uuid4()
    auth_calls = []
    state_reads = []

    monkeypatch.setattr(
        api,
        "get_recovery_request_by_token",
        lambda token: {
            "recovery_id": recovery_id,
            "auth_subject": subject,
            "normalized_email": "admin@example.org",
            "status": "verified",
            "expires_at": datetime.now(UTC) + timedelta(minutes=10),
            "version": 2,
        },
    )
    monkeypatch.setattr(
        api,
        "get_account_state",
        lambda auth_subject: state_reads.append(auth_subject) or {"status": "active", "version": 1},
    )

    def auth_request(method, path, payload=None):
        auth_calls.append((method, path, payload))
        if method == "GET":
            roles = ["platform_admin"] if len(auth_calls) == 1 else []
            return {
                "id": subject,
                "email": "admin@example.org",
                "email_confirmed_at": "2026-01-01T00:00:00Z",
                "app_metadata": {"heatadapt_roles": roles},
            }
        return {"id": subject}

    def complete_stub(*args, update_auth, **kwargs):
        update_auth()
        return {"recovery_id": recovery_id, "status": "completed", "version": 3}

    monkeypatch.setattr(api, "_supabase_admin_request", auth_request)
    monkeypatch.setattr(api, "complete_recovery_with_auth_update", complete_stub)

    with pytest.raises(api.HTTPException) as error:
        api.complete_administrator_recovery(
            api.AdministratorRecoveryCompleteRequest(
                recovery_token="r" * 64,
                email="admin@example.org",
                new_password="NewSecurePassword123!",
            )
        )

    assert error.value.status_code == 409
    assert len(state_reads) == 2
    assert [call[0] for call in auth_calls] == ["GET", "GET"]


@pytest.mark.auth_boundary
def test_account_state_transition_holds_shared_governance_lock_during_auth_update(
    monkeypatch,
) -> None:
    import heatadapt.admin_governance_store as governance_store

    statements = []
    callback_observations = []

    class FakeCursor:
        def __init__(self, row):
            self.row = row

        def fetchone(self):
            return self.row

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def execute(self, statement, parameters=None):
            statements.append(statement)
            if "SELECT pg_advisory_xact_lock" in statement:
                return FakeCursor(None)
            if "SELECT * FROM uhi.admin_account_states" in statement:
                return FakeCursor(None)
            if "INSERT INTO uhi.admin_account_states" in statement:
                return FakeCursor(
                    {
                        "auth_subject": "account-subject",
                        "normalized_email": "account@example.org",
                        "status": "suspended",
                        "reason": "Security review requires account suspension",
                        "changed_by": "admin-subject",
                        "version": 1,
                    }
                )
            raise AssertionError("Unexpected SQL: " + statement)

    monkeypatch.setattr(governance_store, "_require_storage", lambda: None)
    monkeypatch.setattr(governance_store, "_connect", lambda: FakeConnection())
    monkeypatch.setattr(governance_store, "_insert_audit", lambda *args, **kwargs: None)

    def update_auth(status, roles):
        callback_observations.append((status, roles, list(statements)))

    result = governance_store.transition_account_state_with_auth_update(
        "account-subject",
        email="account@example.org",
        status="suspended",
        actor_subject="admin-subject",
        reason="Security review requires account suspension",
        roles_before_suspension=["artifact_reviewer"],
        update_auth=update_auth,
        expected_version=0,
    )

    assert result["status"] == "suspended"
    assert "pg_advisory_xact_lock" in statements[0]
    assert "SELECT * FROM uhi.admin_account_states" in statements[1]
    assert callback_observations
    assert callback_observations[0][0:2] == ("suspended", [])
    assert "pg_advisory_xact_lock" in callback_observations[0][2][0]


@pytest.mark.auth_boundary
def test_succession_completion_holds_shared_governance_lock_during_auth_update(monkeypatch) -> None:
    import heatadapt.admin_governance_store as governance_store

    statements = []
    callback_observations = []
    succession_id = uuid.uuid4()

    class FakeCursor:
        def __init__(self, row):
            self.row = row

        def fetchone(self):
            return self.row

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def execute(self, statement, parameters=None):
            statements.append(statement)
            if "pg_advisory_xact_lock" in statement:
                return FakeCursor(None)
            if "SELECT * FROM uhi.admin_succession_requests" in statement:
                return FakeCursor(
                    {
                        "succession_id": succession_id,
                        "version": 3,
                        "status": "approved",
                        "expires_at": datetime.now(UTC) + timedelta(minutes=10),
                        "first_approver": "approver-one",
                        "second_approver": "approver-two",
                        "outgoing_subject": "outgoing",
                        "incoming_subject": "incoming",
                        "requested_by": "requester",
                        "reason": "Approved administrator succession transfer",
                    }
                )
            if "UPDATE uhi.admin_succession_requests" in statement:
                return FakeCursor(
                    {"succession_id": succession_id, "status": "completed", "version": 4}
                )
            raise AssertionError("Unexpected SQL: " + statement)

    monkeypatch.setattr(governance_store, "_require_storage", lambda: None)
    monkeypatch.setattr(governance_store, "_connect", lambda: FakeConnection())
    monkeypatch.setattr(governance_store, "_insert_audit", lambda *args, **kwargs: None)

    def update_auth(outgoing, incoming):
        callback_observations.append((outgoing, incoming, list(statements)))

    result = governance_store.complete_succession_with_auth_update(
        succession_id, expected_version=3, actor_subject="outgoing", update_auth=update_auth
    )
    assert result["status"] == "completed"
    assert "pg_advisory_xact_lock" in statements[0]
    assert callback_observations[0][0:2] == ("outgoing", "incoming")
    assert "pg_advisory_xact_lock" in callback_observations[0][2][0]


def test_invitation_acceptance_holds_shared_governance_lock_during_auth_update(monkeypatch) -> None:
    import heatadapt.admin_governance_store as governance_store

    statements = []
    callback_observations = []
    invitation_id = uuid.uuid4()

    class FakeCursor:
        def __init__(self, row):
            self.row = row

        def fetchone(self):
            return self.row

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def execute(self, statement, parameters=None):
            statements.append(statement)
            if "SELECT pg_advisory_xact_lock" in statement:
                return FakeCursor(None)
            if "FROM uhi.admin_invitations" in statement:
                return FakeCursor(
                    {
                        "invitation_id": invitation_id,
                        "normalized_email": "reviewer@example.org",
                        "assigned_roles": ["artifact_reviewer"],
                        "status": "pending",
                        "expires_at": datetime.now(UTC) + timedelta(hours=1),
                        "version": 4,
                    }
                )
            if "UPDATE uhi.admin_invitations" in statement:
                return FakeCursor(
                    {
                        "invitation_id": invitation_id,
                        "email": "reviewer@example.org",
                        "assigned_roles": ["artifact_reviewer"],
                        "status": "accepted",
                        "accepted_by": "auth-subject",
                        "accepted_at": datetime.now(UTC),
                        "version": 5,
                    }
                )
            raise AssertionError(f"Unexpected SQL: {statement}")

    monkeypatch.setattr(governance_store, "_require_storage", lambda: None)
    monkeypatch.setattr(governance_store, "_connect", lambda: FakeConnection())
    monkeypatch.setattr(governance_store, "_insert_audit", lambda *args, **kwargs: None)

    def provision_roles(roles):
        callback_observations.append((roles, list(statements)))

    result = governance_store.accept_invitation(
        "i" * 64,
        auth_subject="auth-subject",
        authenticated_email="reviewer@example.org",
        provision_auth_roles=provision_roles,
    )

    assert result["status"] == "accepted"
    assert "pg_advisory_xact_lock" in statements[0]
    assert "FROM uhi.admin_invitations" in statements[1]
    assert callback_observations
    assert callback_observations[0][0] == ["artifact_reviewer"]
    assert "pg_advisory_xact_lock" in callback_observations[0][1][0]


@pytest.mark.auth_boundary
@pytest.mark.parametrize("mismatched_account", ["outgoing", "incoming"])
def test_succession_proposal_rejects_supabase_account_id_mismatch(
    monkeypatch, mismatched_account
) -> None:
    outgoing_id = str(uuid.uuid4())
    incoming_id = str(uuid.uuid4())
    calls = []

    monkeypatch.setattr(
        api,
        "_require_platform_admin",
        lambda authorization: {"subject": str(uuid.uuid4()), "roles": ["platform_admin"]},
    )

    def fake_supabase_request(method, path, payload=None):
        calls.append(path)
        if path == f"users/{outgoing_id}":
            returned_id = str(uuid.uuid4()) if mismatched_account == "outgoing" else outgoing_id
            return {
                "id": returned_id,
                "app_metadata": {"heatadapt_roles": ["platform_admin"]},
            }
        returned_id = str(uuid.uuid4()) if mismatched_account == "incoming" else incoming_id
        return {
            "id": returned_id,
            "email_confirmed_at": "2026-01-01T00:00:00Z",
            "app_metadata": {"heatadapt_roles": ["artifact_reviewer"]},
        }

    monkeypatch.setattr(api, "_supabase_admin_request", fake_supabase_request)

    request = api.AdministratorSuccessionCreateRequest(
        outgoing_user_id=outgoing_id,
        incoming_user_id=incoming_id,
        reason="Transfer administrator responsibility",
    )
    with pytest.raises(api.HTTPException) as error:
        api.create_administrator_succession(request, authorization="Bearer test")
    assert error.value.status_code == 502
    assert calls == [f"users/{outgoing_id}", f"users/{incoming_id}"]


@pytest.mark.auth_boundary
def test_succession_approval_revalidates_approver_inside_shared_governance_lock(
    monkeypatch,
) -> None:
    import heatadapt.admin_governance_store as governance_store

    statements = []
    observations = []
    succession_id = uuid.uuid4()
    approver_id = str(uuid.uuid4())

    class FakeCursor:
        def __init__(self, row):
            self.row = row

        def fetchone(self):
            return self.row

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def execute(self, statement, parameters=None):
            statements.append(statement)
            if "pg_advisory_xact_lock" in statement:
                return FakeCursor(None)
            if "SELECT * FROM uhi.admin_succession_requests" in statement:
                return FakeCursor(
                    {
                        "succession_id": succession_id,
                        "version": 1,
                        "status": "pending",
                        "expires_at": datetime.now(UTC) + timedelta(minutes=10),
                        "first_approver": None,
                        "second_approver": None,
                        "requested_by": "requester",
                        "outgoing_subject": "outgoing",
                        "incoming_subject": "incoming",
                        "reason": "Approved administrator succession transfer",
                    }
                )
            if "UPDATE uhi.admin_succession_requests" in statement:
                return FakeCursor(
                    {
                        "succession_id": succession_id,
                        "status": "pending",
                        "first_approver": approver_id,
                        "second_approver": None,
                        "version": 2,
                    }
                )
            raise AssertionError("Unexpected SQL: " + statement)

    def validate_approver():
        observations.append(list(statements))

    monkeypatch.setattr(governance_store, "_require_storage", lambda: None)
    monkeypatch.setattr(governance_store, "_connect", lambda: FakeConnection())
    monkeypatch.setattr(governance_store, "_insert_audit", lambda *args, **kwargs: None)
    result = governance_store.approve_succession_request(
        succession_id,
        expected_version=1,
        approver_subject=approver_id,
        validate_approver=validate_approver,
    )
    assert result["version"] == 2
    assert statements[0].find("pg_advisory_xact_lock") >= 0
    assert observations == [[statements[0]]]


@pytest.mark.auth_boundary
@pytest.mark.parametrize(
    ("roles", "account_state", "banned", "expected_status"),
    [
        (["platform_admin"], "active", False, None),
        (["artifact_reviewer"], "active", False, 409),
        (["platform_admin"], "suspended", False, 409),
        (["platform_admin"], "active", True, 409),
    ],
)
def test_succession_execution_rechecks_both_approvers_current_authority(
    monkeypatch, roles, account_state, banned, expected_status
) -> None:
    approver_one = str(uuid.uuid4())
    approver_two = str(uuid.uuid4())
    succession = {"first_approver": approver_one, "second_approver": approver_two}
    requested = []

    def fake_auth_request(method, path, payload=None):
        subject = path.split("/")[-1]
        requested.append(path)
        current_roles = ["platform_admin"] if subject == approver_one else roles
        return {"id": subject, "app_metadata": {"heatadapt_roles": current_roles}}

    monkeypatch.setattr(api, "_supabase_admin_request", fake_auth_request)
    monkeypatch.setattr(
        api,
        "_supabase_account_is_currently_banned",
        lambda account: banned and account["id"] == approver_two,
    )
    monkeypatch.setattr(
        api,
        "get_account_state",
        lambda subject: {
            "status": "active" if subject == approver_one else account_state
        },
    )

    if expected_status is None:
        api._validate_current_succession_approvers(
            succession, {"platform_admin", "artifact_reviewer", "artifact_approver"}
        )
    else:
        with pytest.raises(api.HTTPException) as error:
            api._validate_current_succession_approvers(
                succession, {"platform_admin", "artifact_reviewer", "artifact_approver"}
            )
        assert error.value.status_code == expected_status

    expected_approvers = {f"users/{approver_one}", f"users/{approver_two}"}
    if expected_status is None:
        assert set(requested) == expected_approvers
    else:
        assert requested
        assert set(requested).issubset(expected_approvers)


def test_succession_transition_revalidates_actor_after_shared_lock(monkeypatch) -> None:
    from heatadapt.admin_governance_store import transition_succession_request

    statements = []
    actor_checks = []
    current = {
        "version": 3,
        "status": "pending",
        "expires_at": datetime.now(UTC) + timedelta(hours=1),
        "incoming_subject": str(uuid.uuid4()),
    }

    class FakeCursor:
        def execute(self, query, params=None):
            statements.append(query.strip())

        def fetchone(self):
            return current

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            cursor = FakeCursor()
            cursor.execute(query, params)
            return cursor

    monkeypatch.setattr("heatadapt.admin_governance_store._require_storage", lambda: None)
    monkeypatch.setattr("heatadapt.admin_governance_store._connect", lambda: FakeConnection())
    monkeypatch.setattr(
        "heatadapt.admin_governance_store._insert_audit", lambda *args, **kwargs: {}
    )
    original_execute = FakeCursor.execute

    def checked_execute(self, query, params=None):
        if query.strip().startswith("UPDATE uhi.admin_succession_requests"):
            assert actor_checks == ["validated"]
        original_execute(self, query, params)

    monkeypatch.setattr(FakeCursor, "execute", checked_execute)

    def validate_actor():
        assert statements[0] == "SELECT pg_advisory_xact_lock(%s)"
        actor_checks.append("validated")

    transition_succession_request(
        uuid.uuid4(),
        expected_version=3,
        new_status="rejected",
        actor_subject=str(uuid.uuid4()),
        reason="Administrative succession decision review",
        validate_actor=validate_actor,
    )
    assert actor_checks == ["validated"]
    assert statements[0] == "SELECT pg_advisory_xact_lock(%s)"


def test_succession_creation_validates_participants_after_shared_lock(monkeypatch) -> None:
    from heatadapt.admin_governance_store import create_succession_request

    statements = []
    participant_checks = []

    class FakeCursor:
        def execute(self, query, params=None):
            statements.append(query.strip())

        def fetchone(self):
            return {
                "succession_id": uuid.uuid4(),
                "outgoing_subject": "outgoing",
                "incoming_subject": "incoming",
                "requested_by": "actor",
                "reason": "Administrative succession proposal review",
                "status": "pending",
                "requested_at": datetime.now(UTC),
                "expires_at": datetime.now(UTC) + timedelta(hours=1),
                "version": 1,
            }

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            cursor = FakeCursor()
            cursor.execute(query, params)
            return cursor

    monkeypatch.setattr("heatadapt.admin_governance_store._require_storage", lambda: None)
    monkeypatch.setattr("heatadapt.admin_governance_store._connect", lambda: FakeConnection())
    monkeypatch.setattr(
        "heatadapt.admin_governance_store._insert_audit", lambda *args, **kwargs: {}
    )

    def validate_participants():
        assert statements == ["SELECT pg_advisory_xact_lock(%s)"]
        participant_checks.append("validated")

    create_succession_request(
        outgoing_subject="outgoing",
        incoming_subject="incoming",
        actor_subject="actor",
        reason="Administrative succession proposal review",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        validate_participants=validate_participants,
    )
    assert participant_checks == ["validated"]
    assert statements[0] == "SELECT pg_advisory_xact_lock(%s)"
    assert statements[1].startswith("INSERT INTO uhi.admin_succession_requests")


def test_recovery_creation_revalidates_request_after_shared_lock(monkeypatch) -> None:
    from heatadapt.admin_governance_store import create_recovery_request

    statements = []
    checks = []

    class FakeCursor:
        def execute(self, query, params=None):
            statements.append(query.strip())

        def fetchone(self):
            return {
                "recovery_id": uuid.uuid4(),
                "status": "pending",
                "requested_at": datetime.now(UTC),
                "expires_at": datetime.now(UTC) + timedelta(minutes=30),
                "version": 1,
            }

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            cursor = FakeCursor()
            cursor.execute(query, params)
            return cursor

    monkeypatch.setattr("heatadapt.admin_governance_store._require_storage", lambda: None)
    monkeypatch.setattr("heatadapt.admin_governance_store._connect", lambda: FakeConnection())
    monkeypatch.setattr(
        "heatadapt.admin_governance_store._insert_audit", lambda *args, **kwargs: {}
    )

    def validate_request():
        assert statements == ["SELECT pg_advisory_xact_lock(%s)"]
        checks.append("validated")

    create_recovery_request(
        auth_subject=str(uuid.uuid4()),
        email="admin@example.org",
        raw_token="r" * 64,
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
        request_context={"created_by": str(uuid.uuid4()), "reason": "Verified recovery request"},
        validate_request=validate_request,
    )
    assert checks == ["validated"]
    assert statements[1].startswith("INSERT INTO uhi.admin_recovery_requests")


def test_governance_callback_runs_after_shared_lock(monkeypatch) -> None:
    from heatadapt.admin_governance_store import run_with_governance_lock

    statements = []

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            statements.append(query.strip())

    monkeypatch.setattr("heatadapt.admin_governance_store._require_storage", lambda: None)
    monkeypatch.setattr("heatadapt.admin_governance_store._connect", lambda: FakeConnection())

    def operation():
        assert statements == ["SELECT pg_advisory_xact_lock(%s)"]
        return "completed"

    assert run_with_governance_lock(operation) == "completed"
    assert len(statements) == 1


def test_invitation_transition_revalidates_actor_after_shared_lock(monkeypatch) -> None:
    from heatadapt.admin_governance_store import transition_invitation

    statements = []
    callbacks = []

    class FakeCursor:
        def execute(self, query, params=None):
            statements.append(query.strip())

        def fetchone(self):
            return {
                "invitation_id": uuid.uuid4(),
                "normalized_email": "reviewer@example.org",
                "version": 1,
                "status": "pending",
                "expires_at": datetime.now(UTC) + timedelta(hours=1),
                "resend_count": 0,
            }

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            cursor = FakeCursor()
            cursor.execute(query, params)
            return cursor

    monkeypatch.setattr("heatadapt.admin_governance_store._require_storage", lambda: None)
    monkeypatch.setattr("heatadapt.admin_governance_store._connect", lambda: FakeConnection())
    monkeypatch.setattr(
        "heatadapt.admin_governance_store._insert_audit", lambda *args, **kwargs: {}
    )

    def validate_actor():
        assert statements[0] == "SELECT pg_advisory_xact_lock(%s)"
        callbacks.append(True)

    transition_invitation(
        uuid.uuid4(),
        expected_version=1,
        new_status="revoked",
        actor_subject=str(uuid.uuid4()),
        reason="Administrative request confirmed",
        validate_actor=validate_actor,
    )
    assert callbacks == [True]
    assert statements[1].startswith("SELECT * FROM uhi.admin_invitations")


def test_invitation_creation_revalidates_actor_after_shared_lock(monkeypatch) -> None:
    from heatadapt.admin_governance_store import create_invitation

    statements = []
    callbacks = []

    class FakeCursor:
        def execute(self, query, params=None):
            statements.append(query.strip())

        def fetchone(self):
            return {
                "invitation_id": uuid.uuid4(),
                "email": "reviewer@example.org",
                "assigned_roles": ["artifact_reviewer"],
                "status": "pending",
                "created_by": str(uuid.uuid4()),
                "created_at": datetime.now(UTC),
                "expires_at": datetime.now(UTC) + timedelta(hours=1),
                "last_sent_at": None,
                "resend_count": 0,
                "version": 1,
            }

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            cursor = FakeCursor()
            cursor.execute(query, params)
            return cursor

    monkeypatch.setattr("heatadapt.admin_governance_store._require_storage", lambda: None)
    monkeypatch.setattr("heatadapt.admin_governance_store._connect", lambda: FakeConnection())
    monkeypatch.setattr(
        "heatadapt.admin_governance_store._insert_audit", lambda *args, **kwargs: {}
    )

    def validate_actor():
        assert statements == ["SELECT pg_advisory_xact_lock(%s)"]
        callbacks.append(True)

    create_invitation(
        email="reviewer@example.org",
        roles=["artifact_reviewer"],
        raw_token="i" * 64,
        actor_subject=str(uuid.uuid4()),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        validate_actor=validate_actor,
    )
    assert callbacks == [True]
    assert statements[1].startswith("INSERT INTO uhi.admin_invitations")


def test_recovery_transition_revalidates_actor_after_shared_lock(monkeypatch) -> None:
    from heatadapt.admin_governance_store import transition_recovery_request

    statements = []
    callbacks = []

    class FakeCursor:
        def execute(self, query, params=None):
            statements.append(query.strip())

        def fetchone(self):
            return {
                "recovery_id": uuid.uuid4(),
                "auth_subject": "auth-subject",
                "normalized_email": "admin@example.org",
                "version": 1,
                "status": "pending",
            }

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            cursor = FakeCursor()
            cursor.execute(query, params)
            return cursor

    monkeypatch.setattr("heatadapt.admin_governance_store._require_storage", lambda: None)
    monkeypatch.setattr("heatadapt.admin_governance_store._connect", lambda: FakeConnection())
    monkeypatch.setattr(
        "heatadapt.admin_governance_store._insert_audit", lambda *args, **kwargs: {}
    )

    def validate_actor():
        assert statements == ["SELECT pg_advisory_xact_lock(%s)"]
        callbacks.append(True)

    transition_recovery_request(
        uuid.uuid4(),
        expected_version=1,
        new_status="revoked",
        actor_subject=str(uuid.uuid4()),
        reason="Administrative request confirmed",
        validate_actor=validate_actor,
    )
    assert callbacks == [True]
    assert statements[1].startswith("SELECT * FROM uhi.admin_recovery_requests")


def test_invitation_expiry_sweep_acquires_shared_governance_lock_before_rows(monkeypatch) -> None:
    from heatadapt.admin_governance_store import expire_due_invitations

    statements = []

    class FakeCursor:
        def __init__(self, rows=None):
            self.rows = rows or []

        def execute(self, query, params=None):
            statements.append(query.strip())

        def fetchall(self):
            return self.rows

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            cursor = FakeCursor()
            cursor.execute(query, params)
            return cursor

    monkeypatch.setattr("heatadapt.admin_governance_store._require_storage", lambda: None)
    monkeypatch.setattr("heatadapt.admin_governance_store._connect", lambda: FakeConnection())
    result = expire_due_invitations(limit=10)
    assert result == {"expired_count": 0, "invitations": []}
    assert statements[0] == "SELECT pg_advisory_xact_lock(%s)"
    assert statements[1].startswith("SELECT invitation_id, normalized_email")
