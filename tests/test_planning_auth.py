"""Server-side authentication boundary tests for planning APIs."""

import json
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
            return json.dumps({
                "id": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
                "is_anonymous": True,
                "app_metadata": {},
            }).encode()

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
            return json.dumps({
                "id": "b9c76f4a-7d9d-4c21-b5f6-c2b3e9a30d13",
                "is_anonymous": False,
                "banned_until": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                "app_metadata": {},
            }).encode()

    monkeypatch.setattr(api, "urlopen", lambda request, timeout: AuthResponse())
    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Bearer suspended-token"}
    )
    assert response.status_code == 401
    assert "suspended" in response.json()["detail"]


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
    actual = TestClient(api.app).get(
        "/api/v1/project", headers={"Origin": "http://localhost:5173"}
    )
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
