"""Contract tests for the read-only project API."""

from fastapi.testclient import TestClient

from heatadapt.api import app

client = TestClient(app)


def test_health_endpoint_reports_service_only() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_project_endpoint_includes_scientific_notice() -> None:
    response = client.get("/api/v1/project")

    assert response.status_code == 200
    payload = response.json()
    assert payload["study_area"] == "Blantyre"
    assert "land-surface temperature is not air temperature" in payload["scientific_notice"]


def test_dataset_catalogue_exposes_provenance_and_limits() -> None:
    response = client.get("/api/v1/datasets")

    assert response.status_code == 200
    records = response.json()
    assert len(records) >= 1
    assert all(record["source_url"].startswith("https://") for record in records)
    assert all(record["limitations"] for record in records)


def test_readiness_does_not_call_downloaded_data_verified() -> None:
    response = client.get("/api/v1/data-readiness")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_sources"] == len(payload["items"])
    assert any(
        item["status"] == "downloaded"
        and item["readiness_label"] == "Downloaded · validation pending"
        for item in payload["items"]
    )
