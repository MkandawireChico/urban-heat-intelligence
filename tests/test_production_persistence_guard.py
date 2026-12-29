"""Production persistence guards prevent writes to ephemeral application storage."""

import pytest

import heatadapt.api as api


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/decisions",
        "/api/v1/decisions/example",
        "/api/v1/monitoring-plans",
        "/api/v1/monitoring-plans/example",
        "/api/v1/monitoring-imports/preview",
        "/api/v1/monitoring-alert-reviews",
    ],
)
def test_render_blocks_database_backed_workspace_when_postgres_is_disabled(
    monkeypatch, path: str
) -> None:
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(api, "postgres_enabled", lambda: False)

    block = api._production_storage_block(path)

    assert block is not None
    assert block["code"] == "durable_database_storage_unavailable"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/monitoring-evidence/integrity",
        "/api/v1/monitoring-evidence/example/content",
        "/api/v1/monitoring-plans/example/observations/OUT-1/2026-01-01/evidence",
    ],
)
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/data-intake/artifacts",
        "/api/v1/data-intake/artifacts/example/reviews",
        "/api/v1/data-intake/geojson",
    ],
)
def test_render_blocks_local_filesystem_data_intake_even_with_postgres(
    monkeypatch, path: str
) -> None:
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(api, "postgres_enabled", lambda: True)

    block = api._production_storage_block(path)

    assert block is not None
    assert block["code"] == "durable_artifact_storage_unavailable"
    assert "No file was saved" in block["message"]


def test_render_blocks_local_filesystem_monitoring_evidence_even_with_postgres(
    monkeypatch, path: str
) -> None:
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(api, "postgres_enabled", lambda: True)

    block = api._production_storage_block(path)

    assert block is not None
    assert block["code"] == "durable_evidence_storage_unavailable"


def test_render_allows_database_backed_workspace_when_postgres_is_enabled(monkeypatch) -> None:
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(api, "postgres_enabled", lambda: True)

    assert api._production_storage_block("/api/v1/decisions") is None
    assert api._production_storage_block("/api/v1/monitoring-plans") is None


def test_local_development_keeps_sqlite_demo_storage_available(monkeypatch) -> None:
    monkeypatch.delenv("RENDER_SERVICE_ID", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setattr(api, "postgres_enabled", lambda: False)

    assert api._production_storage_block("/api/v1/decisions") is None
    assert api._production_storage_block("/api/v1/data-intake/artifacts") is None
    assert api._production_storage_block("/api/v1/data-intake/geojson") is None
    assert api._production_storage_block(
        "/api/v1/monitoring-plans/example/observations/OUT-1/2026-01-01/evidence"
    ) is None


@pytest.mark.auth_boundary
def test_render_api_returns_503_for_decisions_when_postgres_is_disabled(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(api, "postgres_enabled", lambda: False)
    monkeypatch.setattr(
        api,
        "_supabase_identity_from_authorization",
        lambda authorization, required=True: {"subject": "test-user", "roles": []},
    )

    response = TestClient(api.app).get(
        "/api/v1/decisions", headers={"Authorization": "Bearer verified-session"}
    )

    assert response.status_code == 503
    assert response.json()["code"] == "durable_database_storage_unavailable"


@pytest.mark.auth_boundary
def test_render_api_returns_503_for_data_intake_until_object_storage_exists(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(
        api,
        "_supabase_identity_from_authorization",
        lambda authorization, required=True: {"subject": "test-user", "roles": []},
    )

    response = TestClient(api.app).get(
        "/api/v1/data-intake/artifacts",
        headers={"Authorization": "Bearer verified-session"},
    )

    assert response.status_code == 503
    assert response.json()["code"] == "durable_artifact_storage_unavailable"
    assert "No file was saved" in response.json()["detail"]


@pytest.mark.auth_boundary
def test_render_api_returns_503_for_evidence_until_object_storage_exists(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(api, "postgres_enabled", lambda: True)
    monkeypatch.setattr(
        api,
        "_supabase_identity_from_authorization",
        lambda authorization, required=True: {"subject": "test-user", "roles": []},
    )

    response = TestClient(api.app).get(
        "/api/v1/monitoring-evidence/integrity",
        headers={"Authorization": "Bearer verified-session"},
    )

    assert response.status_code == 503
    assert response.json()["code"] == "durable_evidence_storage_unavailable"
