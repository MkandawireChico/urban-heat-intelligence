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

    block = api._production_storage_block(path, "POST")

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
def test_render_blocks_local_filesystem_monitoring_evidence_even_with_postgres(
    monkeypatch, path: str
) -> None:
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(api, "postgres_enabled", lambda: True)

    block = api._production_storage_block(path, "GET")

    assert block is not None
    assert block["code"] == "durable_evidence_storage_unavailable"


def test_render_allows_database_backed_workspace_when_postgres_is_enabled(monkeypatch) -> None:
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")
    monkeypatch.setattr(api, "postgres_enabled", lambda: True)

    assert api._production_storage_block("/api/v1/decisions", "POST") is None
    assert api._production_storage_block("/api/v1/monitoring-plans", "PUT") is None


def test_local_development_keeps_sqlite_demo_storage_available(monkeypatch) -> None:
    monkeypatch.delenv("RENDER_SERVICE_ID", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setattr(api, "postgres_enabled", lambda: False)

    assert api._production_storage_block("/api/v1/decisions", "POST") is None
    assert api._production_storage_block(
        "/api/v1/monitoring-plans/example/observations/OUT-1/2026-01-01/evidence",
        "POST",
    ) is None
