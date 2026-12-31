"""Contract tests for the read-only project API."""

import hashlib
import json

import numpy as np
from fastapi import HTTPException
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile
from rasterio.transform import Affine, from_origin
from rasterio.warp import transform_geom

from heatadapt.api import app
from heatadapt.artifact_intake import (
    compare_raster_grids,
    compare_raster_validity_support,
    inspect_artifact,
    validate_dataset_profile,
)

client = TestClient(app)


def _tiny_geotiff_bytes(
    *,
    resolution: float = 100.0,
    dtype: str = "float32",
    count: int = 1,
    crs: str | None = "EPSG:32736",
    nodata: float = -9999.0,
    fill_value: float = 1.0,
    rotation: float = 0.0,
) -> bytes:
    """Build a small in-memory GeoTIFF fixture for metadata-only intake tests."""
    profile = {
        "driver": "GTiff",
        "width": 10,
        "height": 10,
        "count": count,
        "dtype": dtype,
        "transform": Affine(resolution, rotation, 500000, 0, -resolution, 8000000),
        "nodata": nodata,
    }
    if crs:
        profile["crs"] = crs
    with MemoryFile() as memory_file:
        with memory_file.open(**profile) as dataset:
            for band in range(1, count + 1):
                dataset.write(np.full((10, 10), fill_value, dtype=dtype), band)
        return memory_file.read()


def test_health_endpoint_reports_service_only() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_service_root_exposes_health_and_api_documentation() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "service": "urban-heat-intelligence-api",
        "status": "ok",
        "health": "/health",
        "documentation": "/docs",
        "openapi": "/openapi.json",
    }


def test_database_health_endpoint_reports_render_storage_guards(monkeypatch) -> None:
    monkeypatch.setattr("heatadapt.api.check_database_connection", lambda: None)
    monkeypatch.setattr("heatadapt.api.postgres_enabled", lambda: False)
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")

    response = client.get("/health/database")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "connected",
        "schema": "uhi",
        "application_role": "uhi_app",
        "persistence_enabled": False,
        "planning_record_store": "blocked_on_render",
        "evidence_attachment_store": "disabled_on_render",
        "data_intake_storage": "disabled_on_render",
    }


def test_database_health_endpoint_reports_postgres_store_when_enabled(monkeypatch) -> None:
    monkeypatch.setattr("heatadapt.api.check_database_connection", lambda: None)
    monkeypatch.setattr("heatadapt.api.postgres_enabled", lambda: True)
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-test")

    response = client.get("/health/database")

    assert response.status_code == 200
    assert response.json()["persistence_enabled"] is True
    assert response.json()["planning_record_store"] == "postgres"
    assert response.json()["evidence_attachment_store"] == "disabled_on_render"
    assert response.json()["data_intake_storage"] == "disabled_on_render"


def test_database_health_endpoint_returns_safe_diagnostic(monkeypatch) -> None:
    from heatadapt.postgres_store import DatabaseConnectionError

    def unavailable():
        raise DatabaseConnectionError("authentication_failed", "28P01")

    monkeypatch.setattr("heatadapt.api.check_database_connection", unavailable)

    response = client.get("/health/database")

    assert response.status_code == 503
    assert response.json()["detail"] == {
        "message": "Database connection unavailable",
        "reason": "authentication_failed",
        "sqlstate": "28P01",
    }


def test_database_health_endpoint_does_not_expose_private_error(monkeypatch) -> None:
    from heatadapt.postgres_store import DatabaseConnectionError

    def unavailable():
        raise DatabaseConnectionError("connection_failed", "08006")

    monkeypatch.setattr("heatadapt.api.check_database_connection", unavailable)

    response = client.get("/health/database")

    assert response.status_code == 503
    assert "password" not in response.text.lower()
    assert "private connection detail" not in response.text


def test_project_endpoint_includes_scientific_notice() -> None:
    response = client.get("/api/v1/project")

    assert response.status_code == 200
    payload = response.json()
    assert payload["study_area"] == "Blantyre"
    assert "land-surface temperature is not air temperature" in payload["scientific_notice"]


def test_integrated_dataset_and_detail_endpoints() -> None:
    response = client.get("/api/v1/integrated-dataset")
    assert response.status_code == 200
    payload = response.json()
    assert payload["record_type"] == "blantyre_planning_area_integrated_dataset"
    assert payload["area_count"] == 26
    assert payload["area_id_field"] == "ID_"
    assert payload["overall_status"] == "review_required"
    assert len(payload["records"]) == 26
    identifiers = [record["ID_"] for record in payload["records"]]
    assert len(set(identifiers)) == 26

    detail = client.get("/api/v1/planning-areas/AFRMWI31531")
    assert detail.status_code == 200
    detail_payload = detail.json()
    assert detail_payload["area_id"] == "AFRMWI31531"
    assert detail_payload["record"]["ID_"] == "AFRMWI31531"

    missing = client.get("/api/v1/planning-areas/NOT-A-PLANNING-AREA")
    assert missing.status_code == 404


def test_integrated_indicator_catalogue_and_readiness_endpoints() -> None:
    catalogue = client.get("/api/v1/indicator-catalogue")
    assert catalogue.status_code == 200
    payload = catalogue.json()
    assert payload["indicator_count"] == 15
    assert payload["overall_review_status"] == "review_required"
    assert len(payload["indicators"]) == 15
    assert all(item["review_status"] == "review_required" for item in payload["indicators"])

    review = client.get("/api/v1/indicator-review")
    assert review.status_code == 200
    review_payload = review.json()
    assert review_payload["indicator_count"] == 15
    assert review_payload["status"] == "review_required"
    assert review_payload["summary"]["approved_for_screening"] == 0

    readiness = client.get("/api/v1/indicator-readiness")
    assert readiness.status_code == 200
    readiness_payload = readiness.json()
    assert readiness_payload["indicator_count"] == 15
    assert readiness_payload["area_count"] == 26
    assert readiness_payload["comparison_readiness"]["approved_comparisons"] == 0


def test_integrated_dataset_csv_export() -> None:
    response = client.get("/api/v1/integrated-dataset.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "blantyre_26_area_integrated_dataset.csv" in response.headers["content-disposition"]


def test_integrated_endpoints_are_public_without_auth() -> None:
    for path in (
        "/api/v1/integrated-dataset",
        "/api/v1/indicator-catalogue",
        "/api/v1/indicator-review",
        "/api/v1/indicator-readiness",
    ):
        response = client.get(path)
        assert response.status_code == 200
        assert "authorization" not in response.headers


def test_integrated_dataset_missing_file_is_503(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv(
        "HEATADAPT_INTEGRATED_DATASET_PATH",
        str(tmp_path / "missing-integrated.json"),
    )
    response = client.get("/api/v1/integrated-dataset")
    assert response.status_code == 503
    assert "No canonical integrated" in response.json()["detail"]


def test_integrated_dataset_malformed_json_is_422(monkeypatch, tmp_path) -> None:
    path = tmp_path / "malformed.json"
    path.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("HEATADAPT_INTEGRATED_DATASET_PATH", str(path))
    response = client.get("/api/v1/integrated-dataset")
    assert response.status_code == 422
    assert "failed JSON validation" in response.json()["detail"]


def test_integrated_dataset_rejects_nonfinite_value(monkeypatch, tmp_path) -> None:
    path = tmp_path / "integrated.json"
    payload = json.loads(
        __import__("pathlib")
        .Path("data/processed/blantyre_26_area_integrated_dataset.json")
        .read_text()
    )
    payload["records"][0]["worldpop_population_estimate_people"] = float("inf")
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("HEATADAPT_INTEGRATED_DATASET_PATH", str(path))
    response = client.get("/api/v1/integrated-dataset")
    assert response.status_code == 422
    assert "non-finite" in response.json()["detail"]


def test_integrated_dataset_source_checksum_mismatch_is_409(monkeypatch, tmp_path) -> None:
    path = tmp_path / "integrated.json"
    payload = json.loads(
        __import__("pathlib")
        .Path("data/processed/blantyre_26_area_integrated_dataset.json")
        .read_text()
    )
    payload["sources"]["worldpop"]["sha256"] = "0" * 64
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("HEATADAPT_INTEGRATED_DATASET_PATH", str(path))
    response = client.get("/api/v1/integrated-dataset")
    assert response.status_code == 409
    assert "checksum mismatch" in response.json()["detail"]


def test_integrated_dataset_json_csv_id_mismatch_is_422(monkeypatch, tmp_path) -> None:
    path = tmp_path / "integrated.json"
    payload = json.loads(
        __import__("pathlib")
        .Path("data/processed/blantyre_26_area_integrated_dataset.json")
        .read_text()
    )
    csv_path = tmp_path / "integrated.csv"
    csv_path.write_text("ID_\nUNKNOWN\n", encoding="utf-8")
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("HEATADAPT_INTEGRATED_DATASET_PATH", str(path))
    response = client.get("/api/v1/integrated-dataset")
    assert response.status_code == 422
    assert "JSON and CSV" in response.json()["detail"]


def test_indicator_profile_missing_file_is_503(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv(
        "HEATADAPT_INDICATOR_PROFILE_PATH",
        str(tmp_path / "missing-profile.json"),
    )
    response = client.get("/api/v1/indicator-catalogue")
    assert response.status_code == 503
    assert "No indicator profile" in response.json()["detail"]


def test_indicator_review_missing_file_is_503(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv(
        "HEATADAPT_INDICATOR_REVIEW_PATH",
        str(tmp_path / "missing-review.json"),
    )
    response = client.get("/api/v1/indicator-review")
    assert response.status_code == 503
    assert "No indicator review" in response.json()["detail"]


def test_indicator_readiness_missing_file_is_503(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv(
        "HEATADAPT_INDICATOR_READINESS_PATH",
        str(tmp_path / "missing-readiness.json"),
    )
    response = client.get("/api/v1/indicator-readiness")
    assert response.status_code == 503
    assert "No indicator analytical-readiness" in response.json()["detail"]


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
    downloaded_items = [item for item in payload["items"] if item["status"] == "downloaded"]
    assert downloaded_items
    assert all("verified" not in item["readiness_label"].lower() for item in downloaded_items)


def test_sentinel3_slstr_is_registered_as_review_required_evidence() -> None:
    catalogue = client.get("/api/v1/datasets")
    assert catalogue.status_code == 200
    source = next(item for item in catalogue.json() if item["dataset_id"] == "sentinel3-slstr-lst")
    assert source["status"] == "assessed"
    assert "1 km" in source["spatial_resolution"]

    readiness = client.get("/api/v1/data-readiness")
    assert readiness.status_code == 200
    readiness_item = next(item for item in readiness.json()["items"] if item["dataset_id"] == "sentinel3-slstr-lst")
    assert readiness_item["readiness_label"] == "Assessed · review required"
    assert readiness.json()["total_sources"] == 12
    assert readiness.json()["assessed_sources"] == 3
    readiness_by_id = {item["dataset_id"]: item for item in readiness.json()["items"]}
    assert readiness_by_id["landsat-collection-2-level-2"]["readiness_label"] == "Assessed · held"
    assert "0.1378%" in readiness_by_id["landsat-collection-2-level-2"]["note"]
    assert readiness_by_id["sentinel-2-level-2a"]["readiness_label"] == "Downloaded · review required"
    assert "November summaries are not integrated" in readiness_by_id["sentinel-2-level-2a"]["note"]
    assert readiness_by_id["worldpop-population"]["readiness_label"] == "Downloaded · review required"
    assert readiness_by_id["openstreetmap-malawi"]["readiness_label"] == "Downloaded · review required"
    assert readiness_by_id["esa-worldcover-2021"]["readiness_label"] == "Downloaded · review required"

    provenance = client.get("/api/v1/source-provenance")
    assert provenance.status_code == 200
    record = next(item for item in provenance.json()["items"] if item["dataset_id"] == "sentinel3-slstr-lst")
    assert record["provenance_status"] == "partial"
    assert record["source_version"] == "SL__LST.004.08.00"
    assert record["artifact_reference"] == "web/public/data/sentinel3_slstr_lst_2025_planning_areas.json"
    assert record["validation_status"] == "not_started"
    assert record["acquired_at"] is not None
    assert record["source_sha256"] is None
    assert "acquired_at" not in record["missing_fields"]
    assert "source_sha256" in record["missing_fields"]


def test_boundary_endpoint_reports_missing_geometry_without_fabricating_it(
    monkeypatch, tmp_path
) -> None:
    missing_path = tmp_path / "missing.geojson"
    monkeypatch.setenv("HEATADAPT_BOUNDARY_GEOJSON", str(missing_path))

    response = client.get("/api/v1/boundary")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "missing"
    assert payload["geojson"] is None
    assert payload["feature_count"] is None
    assert "Not a legally authoritative" in payload["authority_note"]
    assert payload["source_url"].startswith("https://datacatalog.worldbank.org/")
    assert payload["expected_feature_count"] == 26
    assert payload["source_crs"] == "EPSG:32736"
    assert payload["output_crs"] == "EPSG:4326"


def test_boundary_endpoint_returns_only_structurally_validated_geojson(
    monkeypatch, tmp_path
) -> None:
    boundary_path = tmp_path / "wards.geojson"
    feature_template = {
        "type": "Feature",
        "properties": {"TA_NAME": "Test Ward"},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[34.0, -15.7], [34.1, -15.7], [34.1, -15.8], [34.0, -15.7]]],
        },
    }
    payload = {
        "type": "FeatureCollection",
        "features": [feature_template for _ in range(26)],
    }
    boundary_path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("HEATADAPT_BOUNDARY_GEOJSON", str(boundary_path))

    response = client.get("/api/v1/boundary")

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "available"
    assert result["feature_count"] == 26
    assert result["geojson"]["type"] == "FeatureCollection"
    assert "does not certify" in result["validation_note"]


def test_boundary_endpoint_marks_invalid_geojson_without_returning_geometry(
    monkeypatch, tmp_path
) -> None:
    boundary_path = tmp_path / "invalid.geojson"
    boundary_path.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    monkeypatch.setenv("HEATADAPT_BOUNDARY_GEOJSON", str(boundary_path))

    response = client.get("/api/v1/boundary")

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "invalid"
    assert result["geojson"] is None


def test_intervention_catalogue_is_reference_only() -> None:
    from heatadapt.api import interventions

    payload = interventions()
    assert payload.status == "reference_catalogue"
    assert len(payload.interventions) >= 5
    assert "not a systematic evidence review" in payload.notice
    for item in payload.interventions:
        assert item.planning_requirements
        assert item.lifecycle_obligations
        assert item.equity_considerations
        assert item.evidence_requirements
        assert item.limitations


def test_intervention_catalogue_ids_are_unique() -> None:
    from heatadapt.api import interventions

    payload = interventions()
    ids = [item.intervention_id for item in payload.interventions]
    assert len(ids) == len(set(ids))


def test_rank_sensitivity_endpoint_returns_user_defined_scenarios() -> None:
    payload = {
        "planning_areas": [
            {
                "area_id": "ward-a",
                "name": "Illustrative Ward A",
                "heat_exposure": 0.8,
                "population_exposure": 0.6,
                "social_vulnerability": 0.7,
                "data_confidence": 0.5,
            }
        ],
        "options": [
            {
                "option_id": "shade-a",
                "area_id": "ward-a",
                "intervention_type": "public shade",
                "capital_cost": 1000,
                "annual_maintenance_cost": 100,
                "benefit_potential": 0.7,
                "feasibility": 0.8,
                "co_benefit": 0.4,
            },
            {
                "option_id": "trees-a",
                "area_id": "ward-a",
                "intervention_type": "tree canopy",
                "capital_cost": 800,
                "annual_maintenance_cost": 150,
                "benefit_potential": 0.8,
                "feasibility": 0.5,
                "co_benefit": 0.8,
            },
        ],
        "scenarios": {
            "heat-led": {
                "heat": 0.6,
                "population": 0.1,
                "vulnerability": 0.1,
                "feasibility": 0.1,
                "co_benefit": 0.1,
            },
            "delivery-led": {
                "heat": 0.1,
                "population": 0.1,
                "vulnerability": 0.1,
                "feasibility": 0.6,
                "co_benefit": 0.1,
            },
        },
        "maintenance_years": 4,
        "cost_unit": "MWK",
    }

    response = client.post("/api/v1/scenarios/rank-sensitivity", json=payload)

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "scenario_estimate"
    assert result["scenario_count"] == 2
    assert result["cost_unit"] == "MWK"
    assert "not probabilities" in result["method_notice"]
    assert len(result["results"]) == 2
    assert all(len(item["scenario_ranks"]) == 2 for item in result["results"])
    assert all(item["evidence_confidence"] == 0.5 for item in result["results"])


def test_rank_sensitivity_rejects_single_scenario() -> None:
    response = client.post(
        "/api/v1/scenarios/rank-sensitivity",
        json={
            "planning_areas": [
                {
                    "area_id": "a",
                    "name": "A",
                    "heat_exposure": 0.5,
                    "population_exposure": 0.5,
                    "social_vulnerability": 0.5,
                }
            ],
            "options": [
                {
                    "option_id": "o",
                    "area_id": "a",
                    "intervention_type": "shade",
                    "capital_cost": 10,
                    "annual_maintenance_cost": 1,
                    "benefit_potential": 0.5,
                    "feasibility": 0.5,
                }
            ],
            "scenarios": {"only": {"heat": 1}},
        },
    )
    assert response.status_code == 422


def test_rank_sensitivity_rejects_unknown_planning_area() -> None:
    response = client.post(
        "/api/v1/scenarios/rank-sensitivity",
        json={
            "planning_areas": [
                {
                    "area_id": "a",
                    "name": "A",
                    "heat_exposure": 0.5,
                    "population_exposure": 0.5,
                    "social_vulnerability": 0.5,
                }
            ],
            "options": [
                {
                    "option_id": "o",
                    "area_id": "missing",
                    "intervention_type": "shade",
                    "capital_cost": 10,
                    "annual_maintenance_cost": 1,
                    "benefit_potential": 0.5,
                    "feasibility": 0.5,
                }
            ],
            "scenarios": {"first": {"heat": 1}, "second": {"vulnerability": 1}},
        },
    )
    assert response.status_code == 422


def test_evidence_register_is_empty_until_sources_are_appraised() -> None:
    response = client.get("/api/v1/evidence")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "evidence_register"
    assert payload["schema_version"] == "1.0.0"
    assert payload["records"] == []
    assert "original publication" in payload["notice"]


def test_evidence_register_validates_local_relevance_and_review_status(
    monkeypatch, tmp_path
) -> None:
    from heatadapt import api

    path = tmp_path / "evidence.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "status": "evidence_register",
                "notice": "Test register.",
                "records": [
                    {
                        "evidence_id": "study-001",
                        "title": "Illustrative study record",
                        "authors": ["Research Group"],
                        "publication_year": 2024,
                        "publisher": "Example publisher",
                        "source_url": "https://example.org/study",
                        "evidence_type": "observational",
                        "geography": "Example city",
                        "climate_context": "Tropical",
                        "spatial_temporal_scope": "City scale, 2020-2022",
                        "method_summary": "Cross-sectional analysis",
                        "population_or_setting": "Urban residents",
                        "findings_summary": "Example finding, not a real evidence claim.",
                        "limitations": ["Illustrative test data only"],
                        "relevance_to_blantyre": "uncertain",
                        "review_status": "screened",
                        "linked_decisions": ["heat indicator selection"],
                        "source_version": "Version 1",
                        "last_reviewed": None,
                        "reviewer_notes": "Test fixture.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "EVIDENCE_PATH", path)

    response = client.get("/api/v1/evidence")

    assert response.status_code == 200
    record = response.json()["records"][0]
    assert record["relevance_to_blantyre"] == "uncertain"
    assert record["review_status"] == "screened"
    assert record["limitations"] == ["Illustrative test data only"]


def test_data_quality_endpoint_reports_metadata_without_claiming_verification() -> None:
    response = client.post(
        "/api/v1/data-quality/assess",
        json={
            "dataset_id": "worldpop-test",
            "file_name": "population.tif",
            "file_size_bytes": 2048,
            "sha256": "a" * 64,
            "retrieved_date": "2026-11-22",
            "data_start": "2025-01-01",
            "data_end": "2025-12-31",
            "declared_crs": "EPSG:4326",
            "expected_crs": "EPSG:4326",
            "feature_count": None,
            "invalid_geometry_count": None,
            "missing_required_count": None,
            "required_value_count": None,
            "nodata_cell_count": 10,
            "total_cell_count": 1000,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["assessment_status"] == "metadata_assessment"
    assert payload["decision_gate"] == "review_required"
    assert payload["checksum_verified"] is False
    assert any(check["check_id"] == "raster_nodata" for check in payload["checks"])
    assert any("did not read or inspect" in item for item in payload["limitations"])


def test_data_quality_endpoint_holds_crs_mismatch() -> None:
    response = client.post(
        "/api/v1/data-quality/assess",
        json={
            "dataset_id": "boundary-test",
            "file_name": "wards.geojson",
            "file_size_bytes": 100,
            "sha256": "b" * 64,
            "retrieved_date": "2026-11-22",
            "declared_crs": "EPSG:32736",
            "expected_crs": "EPSG:4326",
            "feature_count": 26,
            "invalid_geometry_count": 0,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["decision_gate"] == "hold"
    crs_check = next(
        item for item in payload["checks"] if item["check_id"] == "coordinate_reference_system"
    )
    assert crs_check["status"] == "fail"


def test_data_quality_endpoint_rejects_malformed_sha256() -> None:
    response = client.post(
        "/api/v1/data-quality/assess",
        json={
            "dataset_id": "test",
            "file_name": "file.tif",
            "file_size_bytes": 100,
            "sha256": "not-a-digest",
            "retrieved_date": "2026-11-22",
        },
    )

    assert response.status_code == 422


def _geojson_upload_form(dataset_id: str = "blantyre-wards-test") -> dict[str, str]:
    return {
        "dataset_id": dataset_id,
        "source_name": "Illustrative test source",
        "source_url": "https://example.org/boundaries",
        "licence": "CC BY 4.0",
        "source_version": "2026-12-01 release 1",
        "intended_use": "Structural intake test only",
        "id_field": "source_id",
        "name_field": "ward_name",
    }


def _geojson_upload_bytes() -> bytes:
    return json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": "ward-001",
                    "properties": {"source_id": "ward-001", "ward_name": "Illustrative Ward"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [34.0, -15.7],
                                [34.1, -15.7],
                                [34.1, -15.8],
                                [34.0, -15.7],
                                [34.0, -15.7],
                            ]
                        ],
                    },
                }
            ],
        }
    ).encode("utf-8")


def test_geojson_intake_stores_file_and_provenance_without_promoting_catalogue(
    monkeypatch, tmp_path
) -> None:
    from heatadapt import api

    monkeypatch.setattr(api, "INTAKE_STORAGE_PATH", tmp_path / "intake")
    response = client.post(
        "/api/v1/data-intake/geojson",
        files={"file": ("wards.geojson", _geojson_upload_bytes(), "application/geo+json")},
        data=_geojson_upload_form(),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["intake_status"] == "uploaded_pending_review"
    assert payload["decision_gate"] == "review_required"
    assert payload["feature_count"] == 1
    assert payload["sha256"]
    assert payload["authority_confirmed"] is False
    assert payload["catalogue_promoted"] is False
    assert payload["source_version"] == "2026-12-01 release 1"
    assert payload["stored_bytes_verified"] is True
    assert (tmp_path / "intake" / payload["stored_filename"]).is_file()
    manifest = json.loads((tmp_path / "intake" / "blantyre-wards-test.json").read_text())
    assert manifest["sha256"] == payload["sha256"]
    assert manifest["catalogue_promoted"] is False
    assert manifest["source_version"] == "2026-12-01 release 1"


def test_geojson_intake_rejects_invalid_geometry_and_unsafe_dataset_id(
    monkeypatch, tmp_path
) -> None:
    from heatadapt import api

    monkeypatch.setattr(api, "INTAKE_STORAGE_PATH", tmp_path / "intake")
    invalid = client.post(
        "/api/v1/data-intake/geojson",
        files={
            "file": (
                "wards.geojson",
                b'{"type":"FeatureCollection","features":[]}',
                "application/geo+json",
            )
        },
        data=_geojson_upload_form(),
    )
    assert invalid.status_code == 422

    unsafe = client.post(
        "/api/v1/data-intake/geojson",
        files={"file": ("wards.geojson", _geojson_upload_bytes(), "application/geo+json")},
        data=_geojson_upload_form("../outside"),
    )
    assert unsafe.status_code == 422
    assert not (tmp_path / "outside.json").exists()


def test_geojson_intake_rejects_duplicate_dataset_and_content(monkeypatch, tmp_path) -> None:
    from heatadapt import api

    monkeypatch.setattr(api, "INTAKE_STORAGE_PATH", tmp_path / "intake")
    upload = {
        "files": {"file": ("wards.geojson", _geojson_upload_bytes(), "application/geo+json")},
        "data": _geojson_upload_form(),
    }
    assert client.post("/api/v1/data-intake/geojson", **upload).status_code == 200
    assert client.post("/api/v1/data-intake/geojson", **upload).status_code == 409
    duplicate_content = client.post(
        "/api/v1/data-intake/geojson",
        files={
            "file": (
                "same-content.geojson",
                _geojson_upload_bytes(),
                "application/geo+json",
            )
        },
        data=_geojson_upload_form("different-dataset-id"),
    )
    assert duplicate_content.status_code == 409


def test_geojson_intake_requires_https_source_and_geojson_extension(monkeypatch, tmp_path) -> None:
    from heatadapt import api

    monkeypatch.setattr(api, "INTAKE_STORAGE_PATH", tmp_path / "intake")
    insecure = client.post(
        "/api/v1/data-intake/geojson",
        files={"file": ("wards.geojson", _geojson_upload_bytes(), "application/geo+json")},
        data={**_geojson_upload_form(), "source_url": "http://example.org/boundaries"},
    )
    assert insecure.status_code == 422
    unsupported = client.post(
        "/api/v1/data-intake/geojson",
        files={"file": ("wards.zip", _geojson_upload_bytes(), "application/zip")},
        data=_geojson_upload_form(),
    )
    assert unsupported.status_code == 415


def test_geojson_intake_inventory_lists_pending_records_only(monkeypatch, tmp_path) -> None:
    from heatadapt import api

    monkeypatch.setattr(api, "INTAKE_STORAGE_PATH", tmp_path / "intake")
    upload = client.post(
        "/api/v1/data-intake/geojson",
        files={
            "file": (
                "wards.geojson",
                _geojson_upload_bytes(),
                "application/geo+json",
            )
        },
        data=_geojson_upload_form(),
    )
    assert upload.status_code == 200

    response = client.get("/api/v1/data-intake/geojson")

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["records"][0]["dataset_id"] == "blantyre-wards-test"
    assert payload["records"][0]["intake_status"] == "uploaded_pending_review"
    assert payload["records"][0]["catalogue_promoted"] is False
    assert payload["records"][0]["integrity_status"] == "stored_bytes_match"
    assert payload["records"][0]["source_version"] == "2026-12-01 release 1"


def test_unified_data_quality_api_requires_all_seven_reviewed_categories() -> None:
    import hashlib

    from heatadapt.data_quality import REQUIRED_REPORT_CATEGORIES

    checks = [
        {
            "check_id": f"api-{category}",
            "category": category,
            "status": "passed",
            "source_sha256": hashlib.sha256(category.encode()).hexdigest(),
            "summary": f"Reviewed {category} report.",
            "limitations": ["Underlying source needs independent scrutiny."],
            "reviewed_by": "independent reviewer",
            "reviewed_at": "2026-11-23",
        }
        for category in REQUIRED_REPORT_CATEGORIES
    ]

    response = client.post("/api/v1/data-quality/compile", json={"checks": checks})

    assert response.status_code == 200
    result = response.json()
    assert result["overall_status"] == "ready_for_analysis"
    assert result["check_count"] == 7
    assert result["missing_categories"] == []


def test_unified_data_quality_api_blocks_missing_and_held_checks() -> None:
    import hashlib

    checks = [
        {
            "check_id": "boundary-review",
            "category": "boundary",
            "status": "hold",
            "source_sha256": hashlib.sha256(b"boundary").hexdigest(),
            "summary": "Boundary authority is unresolved.",
            "limitations": ["Legal status not established."],
        }
    ]

    response = client.post("/api/v1/data-quality/compile", json={"checks": checks})

    assert response.status_code == 200
    result = response.json()
    assert result["overall_status"] == "hold"
    assert "coverage" in result["missing_categories"]


def test_unified_data_quality_api_rejects_duplicate_categories() -> None:
    import hashlib

    checks = [
        {
            "check_id": f"duplicate-{index}",
            "category": "boundary",
            "status": "review_required",
            "source_sha256": hashlib.sha256(str(index).encode()).hexdigest(),
            "summary": "Review remains pending.",
            "limitations": [],
        }
        for index in range(2)
    ]

    response = client.post("/api/v1/data-quality/compile", json={"checks": checks})

    assert response.status_code == 422


def test_database_connection_classifies_operational_error_without_sqlstate() -> None:
    import psycopg

    from heatadapt.postgres_store import _database_error_reason

    error = psycopg.OperationalError("connection failed")
    assert error.sqlstate is None
    assert _database_error_reason(error) == "connection_failed"


def test_database_connection_classifies_libpq_operational_messages_safely() -> None:
    import psycopg

    from heatadapt.postgres_store import _database_error_reason

    cases = {
        "password authentication failed for user": "authentication_failed",
        "could not translate host name to address": "dns_resolution_failed",
        "connection timeout expired": "connection_timeout",
        "connection refused": "connection_refused",
        "SSL certificate verify failed": "ssl_error",
    }
    for message, expected in cases.items():
        error = psycopg.OperationalError(message)
        assert _database_error_reason(error) == expected


def test_database_connection_classifies_programming_errors_safely() -> None:
    import psycopg

    from heatadapt.postgres_store import _database_error_reason

    cases = {
        "permission denied for schema uhi": "permission_denied",
        'relation "uhi.application_records" does not exist': "required_table_missing",
        'column "payloadx" does not exist': "database_column_missing",
        "syntax error at or near SELECT": "sql_syntax_error",
        "invalid connection option sslmode": "invalid_connection_option",
        "invalid dsn missing parameter": "invalid_connection_string",
        "unclassified driver issue": "database_programming_error",
    }
    for message, expected in cases.items():
        error = psycopg.ProgrammingError(message)
        assert error.sqlstate is None
        assert _database_error_reason(error) == expected


def test_database_connection_classifies_postgres_sqlstates() -> None:
    import psycopg

    from heatadapt.postgres_store import _database_error_reason

    cases = [
        (psycopg.errors.UndefinedTable, "required_table_missing"),
        (psycopg.errors.UndefinedColumn, "database_column_missing"),
        (psycopg.errors.SyntaxError, "sql_syntax_error"),
        (psycopg.errors.InsufficientPrivilege, "permission_denied"),
    ]
    for error_class, expected in cases:
        error = error_class("database operation failed")
        assert _database_error_reason(error) == expected


def test_source_provenance_register_maps_product_records_to_catalogue_families() -> None:
    response = client.get("/api/v1/source-provenance")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "source_provenance_register"
    assert payload["total_sources"] == len(payload["items"])
    assert payload["recorded_sources"] == 8
    assert payload["complete_sources"] == 0
    assert payload["unrecognized_record_count"] == 0
    assert payload["source_record_count"] == len(payload["source_records"])
    assert payload["source_record_count"] == 11

    by_id = {item["dataset_id"]: item for item in payload["items"]}
    assert by_id["worldpop-population"]["source_record_count"] == 1
    assert by_id["landsat-collection-2-level-2"]["source_record_count"] == 1
    assert by_id["sentinel-2-level-2a"]["source_record_count"] == 1
    assert by_id["openstreetmap-malawi"]["source_record_count"] == 1
    assert by_id["esa-worldcover-2021"]["source_record_count"] == 1
    assert by_id["world-bank-malawi-city-extents"]["source_record_count"] == 1
    assert by_id["masdap-malawi-spatial-data-platform"]["source_record_count"] == 4
    assert by_id["sentinel3-slstr-lst"]["source_record_count"] == 1
    assert all(
        item["provenance_status"] == "not_recorded"
        for item in payload["items"]
        if item["source_record_count"] == 0
    )
    masdap = [
        record for record in payload["source_records"]
        if record["catalogue_source_id"] == "masdap-malawi-spatial-data-platform"
    ]
    assert len(masdap) == 4
    assert all(record["record_status"] == "candidate_only" for record in masdap)
    assert by_id["worldpop-population"]["source_sha256"] is not None
    assert by_id["world-bank-malawi-city-extents"]["source_sha256"] == "8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7"
    assert by_id["sentinel3-slstr-lst"]["source_sha256"] is None
    worldpop_record = next(
        record for record in payload["source_records"]
        if record["provenance_dataset_id"] == "worldpop-malawi-2024-constrained-100m-r2025a-v1"
    )
    assert worldpop_record["acquired_at"] is None
    assert worldpop_record["retrieved_at"] is not None
    assert all(
        record["catalogue_source_id"] in by_id
        for record in payload["source_records"]
    )



def test_source_provenance_reports_partial_records_and_missing_fields(
    monkeypatch, tmp_path
) -> None:
    manifest = tmp_path / "source_provenance.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "records": [
                    {
                        "dataset_id": "worldpop-population",
                        "source_version": "Global2 R2025A",
                        "validation_status": "not_started",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("heatadapt.api.SOURCE_PROVENANCE_PATH", manifest)

    response = client.get("/api/v1/source-provenance")

    assert response.status_code == 200
    item = next(
        row for row in response.json()["items"] if row["dataset_id"] == "worldpop-population"
    )
    assert item["provenance_status"] == "partial"
    assert item["source_version"] == "Global2 R2025A"
    assert "source_sha256" in item["missing_fields"]
    assert "reviewer" in item["missing_fields"]


def test_source_provenance_marks_fully_documented_record_complete(monkeypatch, tmp_path) -> None:
    manifest = tmp_path / "source_provenance.json"
    digest = "a" * 64
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "records": [
                    {
                        "dataset_id": "worldpop-population",
                        "source_version": "Global2 R2025A",
                        "acquired_at": "2026-12-21T09:00:00+02:00",
                        "source_sha256": digest,
                        "artifact_reference": "data/intake/worldpop/blantyre.tif",
                        "validation_status": "passed",
                        "validation_report_sha256": "b" * 64,
                        "reviewed_at": "2026-12-21T10:00:00+02:00",
                        "reviewer": "Data reviewer",
                        "review_notes": "Checksum and raster metadata reviewed.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("heatadapt.api.SOURCE_PROVENANCE_PATH", manifest)

    response = client.get("/api/v1/source-provenance")

    assert response.status_code == 200
    item = next(
        row for row in response.json()["items"] if row["dataset_id"] == "worldpop-population"
    )
    assert item["provenance_status"] == "complete"
    assert item["missing_fields"] == []
    assert response.json()["complete_sources"] == 1


def test_source_provenance_rejects_unknown_dataset_ids(monkeypatch, tmp_path) -> None:
    manifest = tmp_path / "source_provenance.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "records": [{"dataset_id": "unknown-source"}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("heatadapt.api.SOURCE_PROVENANCE_PATH", manifest)

    response = client.get("/api/v1/source-provenance")

    assert response.status_code == 422


def test_source_provenance_rejects_duplicate_dataset_ids(monkeypatch, tmp_path) -> None:
    manifest = tmp_path / "source_provenance.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "records": [
                    {"dataset_id": "worldpop-population"},
                    {"dataset_id": "worldpop-population"},
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("heatadapt.api.SOURCE_PROVENANCE_PATH", manifest)

    response = client.get("/api/v1/source-provenance")

    assert response.status_code == 422


def test_source_provenance_requires_timezone_aware_timestamps_and_safe_paths(
    monkeypatch, tmp_path
) -> None:
    manifest = tmp_path / "source_provenance.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "records": [
                    {
                        "dataset_id": "worldpop-population",
                        "acquired_at": "2026-12-21T09:00:00",
                        "artifact_reference": "../outside.tif",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("heatadapt.api.SOURCE_PROVENANCE_PATH", manifest)

    response = client.get("/api/v1/source-provenance")

    assert response.status_code == 422


def test_source_provenance_rejects_blank_metadata_values(monkeypatch, tmp_path) -> None:
    manifest = tmp_path / "source_provenance.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "records": [{"dataset_id": "worldpop-population", "source_version": "   "}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("heatadapt.api.SOURCE_PROVENANCE_PATH", manifest)

    response = client.get("/api/v1/source-provenance")

    assert response.status_code == 422


def test_geojson_intake_inventory_recomputes_stored_checksum(monkeypatch, tmp_path) -> None:
    from heatadapt import api

    intake_dir = tmp_path / "intake"
    monkeypatch.setattr(api, "INTAKE_STORAGE_PATH", intake_dir)
    uploaded = client.post(
        "/api/v1/data-intake/geojson",
        files={"file": ("wards.geojson", _geojson_upload_bytes(), "application/geo+json")},
        data=_geojson_upload_form(),
    )
    assert uploaded.status_code == 200
    stored = intake_dir / uploaded.json()["stored_filename"]
    stored.write_bytes(b"tampered bytes")

    inventory = client.get("/api/v1/data-intake/geojson")

    assert inventory.status_code == 200
    item = inventory.json()["records"][0]
    assert item["integrity_status"] == "stored_bytes_mismatch"
    assert item["catalogue_promoted"] is False


def test_geojson_intake_inventory_reports_missing_stored_file(monkeypatch, tmp_path) -> None:
    from heatadapt import api

    intake_dir = tmp_path / "intake"
    monkeypatch.setattr(api, "INTAKE_STORAGE_PATH", intake_dir)
    uploaded = client.post(
        "/api/v1/data-intake/geojson",
        files={"file": ("wards.geojson", _geojson_upload_bytes(), "application/geo+json")},
        data=_geojson_upload_form(),
    )
    assert uploaded.status_code == 200
    (intake_dir / uploaded.json()["stored_filename"]).unlink()

    inventory = client.get("/api/v1/data-intake/geojson")

    assert inventory.status_code == 200
    assert inventory.json()["records"][0]["integrity_status"] == "stored_file_missing"


def test_geojson_intake_rejects_blank_source_version(monkeypatch, tmp_path) -> None:
    from heatadapt import api

    monkeypatch.setattr(api, "INTAKE_STORAGE_PATH", tmp_path / "intake")
    response = client.post(
        "/api/v1/data-intake/geojson",
        files={"file": ("wards.geojson", _geojson_upload_bytes(), "application/geo+json")},
        data={**_geojson_upload_form(), "source_version": "   "},
    )
    assert response.status_code == 422


def test_csv_artifact_intake_persists_and_rechecks_stored_bytes(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "blantyre-population-table",
            "source_name": "Test custodian",
            "source_url": "https://example.org/data.csv",
            "licence": "CC BY 4.0",
            "source_version": "2026 release 1",
            "intended_use": "Planning-area population join review",
        },
        files={"file": ("population.csv", b"area_id,population\nA,10\nB,\n", "text/csv")},
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["stored_bytes_verified"] is True
    assert payload["inspection"]["column_count"] == 2
    assert payload["inspection"]["data_rows"] == 2
    assert payload["inspection"]["blank_cells"] == 1
    assert payload["catalogue_promoted"] is False

    inventory = client.get("/api/v1/data-intake/artifacts")
    assert inventory.status_code == 200
    assert inventory.json()["records"][0]["integrity_status"] == "stored_bytes_match"


def test_csv_artifact_intake_holds_malformed_row_width(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "malformed-table",
            "source_name": "Test custodian",
            "source_url": "https://example.org/data.csv",
            "licence": "Unknown",
            "source_version": "release 1",
            "intended_use": "Structure review",
        },
        files={"file": ("table.csv", b"area_id,value\nA,1,extra\n", "text/csv")},
    )
    assert response.status_code == 201
    assert response.json()["decision_gate"] == "hold"
    assert response.json()["inspection"]["malformed_rows"] == 1


def test_artifact_intake_rejects_non_tiff_raster_candidate(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "invalid-raster",
            "source_name": "Test custodian",
            "source_url": "https://example.org/raster.tif",
            "licence": "Unknown",
            "source_version": "release 1",
            "intended_use": "Raster review",
        },
        files={"file": ("raster.tif", b"not a tiff", "image/tiff")},
    )
    assert response.status_code == 422
    assert "TIFF" in response.json()["detail"]


def test_worldpop_raster_profile_requires_release_grid_and_boundary_provenance(
    monkeypatch, tmp_path
) -> None:
    _install_test_boundary(monkeypatch, tmp_path, "a" * 64)
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "worldpop-profile",
            "source_name": "WorldPop",
            "source_url": "https://example.org/population.tif",
            "licence": "CC BY 4.0",
            "source_version": "Global2 R2025A",
            "intended_use": "Modelled population screening",
            "profile": "worldpop_population_raster",
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-99999",
            "boundary_sha256": "a" * 64,
        },
        files={
            "file": (
                "population.tif",
                _tiny_geotiff_bytes(resolution=100.0, nodata=-99999.0),
                "image/tiff",
            )
        },
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "review_required"
    assert report["unverified_declarations"]
    assert "CRS" in report["notice"]


def test_worldpop_table_profile_flags_duplicate_ids_and_invalid_population(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "worldpop-table-profile",
            "source_name": "WorldPop",
            "source_url": "https://example.org/population.csv",
            "licence": "CC BY 4.0",
            "source_version": "Global2 R2025A",
            "intended_use": "Population table review",
            "profile": "worldpop_population_table",
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "population_type": "total population",
        },
        files={
            "file": ("population.csv", b"area_id,population\nA,10\nA,-2\nB,unknown\n", "text/csv")
        },
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "hold"
    failed = {item["check"] for item in report["checks"] if item["status"] == "fail"}
    assert "duplicate_area_ids" in failed
    assert "negative_population_values" in failed
    assert "invalid_population_values" in failed


def test_landsat_scene_profile_checks_scene_dates_and_cloud_cover(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "landsat-scene-profile",
            "source_name": "Microsoft Planetary Computer",
            "source_url": "https://example.org/scenes.csv",
            "licence": "STAC source metadata",
            "source_version": "Landsat Collection 2 Level-2",
            "intended_use": "Scene discovery review",
            "profile": "landsat_scene_table",
            "source_product": "Landsat Collection 2 Level-2",
            "stac_collection": "landsat-c2-l2",
        },
        files={
            "file": (
                "scenes.csv",
                b"item_id,acquired_at,cloud_cover_percent,platform,collection_id\nscene-1,not-a-date,120,Landsat 8,landsat-c2-l2\n",
                "text/csv",
            )
        },
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "hold"
    failed = {item["check"] for item in report["checks"] if item["status"] == "fail"}
    assert "invalid_acquisition_dates" in failed
    assert "invalid_cloud_cover_percent" in failed


def test_landsat_lst_raster_profile_accepts_complete_declarations_as_unverified(
    monkeypatch, tmp_path
) -> None:
    _install_test_boundary(monkeypatch, tmp_path, "b" * 64)
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "landsat-lst-raster-profile",
            "source_name": "Microsoft Planetary Computer",
            "source_url": "https://example.org/lwir11.tif",
            "licence": "Landsat Collection 2 terms",
            "source_version": "Landsat Collection 2 Level-2",
            "intended_use": "LST processing review",
            "profile": "landsat_lst_raster",
            "source_product": "Landsat Collection 2 Level-2",
            "scene_id": "LC08_L2SP_167071_20251201_20251208_02_T1",
            "acquired_at": "2025-12-01",
            "platform": "Landsat 8",
            "raster_variable": "surface_temperature",
            "band_asset": "lwir11",
            "units": "scaled_dn",
            "qa_assets": "qa_pixel, qa_radsat, st_qa",
            "boundary_sha256": "b" * 64,
        },
        files={"file": ("lwir11.tif", _tiny_geotiff_bytes(resolution=30.0), "image/tiff")},
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "review_required"
    assert "band_asset" in report["unverified_declarations"]
    assert "qa_assets" in report["unverified_declarations"]
    assert response.json()["catalogue_promoted"] is False


def test_worldpop_table_profile_accepts_valid_rows_without_imputation(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "worldpop-table-valid",
            "source_name": "WorldPop",
            "source_url": "https://example.org/population.csv",
            "licence": "CC BY 4.0",
            "source_version": "Global2 R2025A",
            "intended_use": "Population table review",
            "profile": "worldpop_population_table",
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "population_type": "total population",
        },
        files={"file": ("population.csv", b"area_id,population\nA,10\nB,0\n", "text/csv")},
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "review_required"
    assert all(item["status"] != "fail" for item in report["checks"])


def test_sentinel2_ndvi_table_profile_checks_ranges_and_pixel_support(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "sentinel-ndvi-summary",
            "source_name": "Sentinel-2 processing pipeline",
            "source_url": "https://example.org/ndvi.csv",
            "licence": "Copernicus data terms",
            "source_version": "Sentinel-2 L2A scene",
            "intended_use": "Planning-area vegetation indicator review",
            "profile": "sentinel2_ndvi_table",
            "source_product": "Sentinel-2",
            "index_definition": "(B08-B04)/(B08+B04)",
            "cloud_mask_asset": "SCL",
        },
        files={
            "file": (
                "ndvi.csv",
                b"planning_area_id,mean,median,p10,p90,valid_pixel_count,polygon_pixel_count,valid_fraction\nA,0.4,0.5,0.2,0.8,80,100,0.8\nB,1.4,0.5,0.2,0.8,80,100,0.8\n",
                "text/csv",
            )
        },
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "hold"
    failed = {item["check"] for item in report["checks"] if item["status"] == "fail"}
    assert "ndvi_range_or_quantile_order" in failed


def test_worldcover_class_table_profile_rejects_unknown_class_code(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "worldcover-summary",
            "source_name": "ESA WorldCover",
            "source_url": "https://example.org/worldcover.csv",
            "licence": "CC BY 4.0",
            "source_version": "2021 v200",
            "intended_use": "Planning-area land-cover summary review",
            "profile": "worldcover_class_table",
            "source_product": "ESA WorldCover",
            "classification_year": "2021",
            "worldcover_version": "v200",
        },
        files={
            "file": (
                "worldcover.csv",
                b"planning_area_id,class_code,class_name,pixel_count,area_km2,area_fraction\nA,999,Unknown,100,1.2,0.5\n",
                "text/csv",
            )
        },
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "hold"
    assert any(
        item["check"] == "invalid_class_or_area_values" and item["status"] == "fail"
        for item in report["checks"]
    )


def test_worldcover_raster_profile_requires_historical_release_metadata(
    monkeypatch, tmp_path
) -> None:
    _install_test_boundary(monkeypatch, tmp_path, "b" * 64)
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "worldcover-2021",
            "source_name": "ESA WorldCover",
            "source_url": "https://example.org/worldcover.tif",
            "licence": "CC BY 4.0",
            "source_version": "2021 v200",
            "intended_use": "Historical land-cover context review",
            "profile": "worldcover_class_raster",
            "source_product": "ESA WorldCover",
            "classification_year": "2021",
            "worldcover_version": "v200",
            "spatial_resolution": "10m",
            "raster_variable": "land_cover_class",
            "class_scheme": "ESA_WorldCover_11_class",
            "boundary_sha256": "b" * 64,
        },
        files={
            "file": (
                "worldcover.tif",
                _tiny_geotiff_bytes(resolution=10.0, dtype="uint8", nodata=0, fill_value=10),
                "image/tiff",
            )
        },
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "review_required"
    assert "CRS" in report["notice"]


def test_geotiff_inspection_records_actual_raster_metadata(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "metadata-geotiff",
            "source_name": "Test raster",
            "source_url": "https://example.org/raster.tif",
            "licence": "Test licence",
            "source_version": "fixture-1",
            "intended_use": "Metadata inspection test",
            "profile": "generic",
        },
        files={"file": ("raster.tif", _tiny_geotiff_bytes(resolution=30.0), "image/tiff")},
    )
    assert response.status_code == 201
    metadata = response.json()["inspection"]["raster_metadata"]
    assert metadata["width"] == 10
    assert metadata["height"] == 10
    assert metadata["band_count"] == 1
    assert metadata["crs"] == "EPSG:32736"
    assert metadata["resolution"] == [30.0, 30.0]
    assert metadata["nodata_values"] == [-9999.0]
    assert response.json()["inspection"]["pixel_values_inspected"] is False


def test_worldpop_profile_holds_when_declared_resolution_disagrees_with_raster(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "worldpop-resolution-mismatch",
            "source_name": "WorldPop",
            "source_url": "https://example.org/population.tif",
            "licence": "CC BY 4.0",
            "source_version": "Global2 R2025A",
            "intended_use": "Population screening",
            "profile": "worldpop_population_raster",
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "a" * 64,
        },
        files={"file": ("population.tif", _tiny_geotiff_bytes(resolution=30.0), "image/tiff")},
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "hold"
    assert any(
        item["check"] == "declared_spatial_resolution" and item["status"] == "fail"
        for item in report["checks"]
    )


def test_worldpop_raster_profile_holds_for_missing_crs_and_multiple_bands(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    response = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            "dataset_id": "worldpop-invalid-grid",
            "source_name": "WorldPop",
            "source_url": "https://example.org/population.tif",
            "licence": "CC BY 4.0",
            "source_version": "Global2 R2025A",
            "intended_use": "Population screening",
            "profile": "worldpop_population_raster",
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "c" * 64,
        },
        files={
            "file": (
                "population.tif",
                _tiny_geotiff_bytes(resolution=100.0, count=2, crs=None),
                "image/tiff",
            )
        },
    )
    assert response.status_code == 201
    report = response.json()["profile_report"]
    assert report["status"] == "hold"
    failed = {item["check"] for item in report["checks"] if item["status"] == "fail"}
    assert "valid_crs" in failed
    assert "single_population_band" in failed


def _boundary_geojson_for_test(*, overlaps: bool = True) -> dict:
    """Return a WGS84 polygon inside or outside the small fixture raster."""
    if overlaps:
        coordinates = [
            [
                [500010, 7999990],
                [500090, 7999990],
                [500090, 7999910],
                [500010, 7999910],
                [500010, 7999990],
            ]
        ]
    else:
        coordinates = [
            [
                [600000, 7999900],
                [600900, 7999900],
                [600900, 7999100],
                [600000, 7999100],
                [600000, 7999900],
            ]
        ]
    geometry = transform_geom(
        "EPSG:32736",
        "EPSG:4326",
        {"type": "Polygon", "coordinates": coordinates},
    )
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {"area_id": "test-area"}, "geometry": geometry}
        ],
    }


def test_raster_alignment_checks_active_boundary_checksum_and_overlap() -> None:
    raw = _tiny_geotiff_bytes(resolution=100.0)
    inspection = inspect_artifact(raw, ".tif")
    report = validate_dataset_profile(
        raw,
        ".tif",
        "worldpop_population_raster",
        {
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "a" * 64,
        },
        inspection,
        boundary_geojson=_boundary_geojson_for_test(),
        active_boundary_sha256="a" * 64,
    )
    checks = {item["check"]: item for item in report["checks"]}
    assert checks["active_boundary_checksum"]["status"] == "pass"
    assert checks["study_boundary_pixel_coverage"]["status"] == "pass"
    assert checks["study_boundary_pixel_coverage"]["observed"]["coverage_fraction"] > 0


def test_raster_alignment_holds_for_boundary_checksum_mismatch() -> None:
    raw = _tiny_geotiff_bytes(resolution=100.0)
    report = validate_dataset_profile(
        raw,
        ".tif",
        "worldpop_population_raster",
        {
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "b" * 64,
        },
        inspect_artifact(raw, ".tif"),
        boundary_geojson=_boundary_geojson_for_test(),
        active_boundary_sha256="a" * 64,
    )
    assert report["status"] == "hold"
    assert any(
        item["check"] == "active_boundary_checksum" and item["status"] == "fail"
        for item in report["checks"]
    )


def test_raster_alignment_holds_when_boundary_is_outside_raster_extent() -> None:
    raw = _tiny_geotiff_bytes(resolution=100.0)
    report = validate_dataset_profile(
        raw,
        ".tif",
        "worldpop_population_raster",
        {
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "a" * 64,
        },
        inspect_artifact(raw, ".tif"),
        boundary_geojson=_boundary_geojson_for_test(overlaps=False),
        active_boundary_sha256="a" * 64,
    )
    assert report["status"] == "hold"
    assert any(
        item["check"] == "study_boundary_pixel_coverage" and item["status"] == "fail"
        for item in report["checks"]
    )


def _install_test_boundary(monkeypatch, tmp_path, checksum: str) -> None:
    """Provide a validated study-boundary response and matching active file hash."""
    from types import SimpleNamespace

    boundary_path = tmp_path / "active-boundary.geojson"
    boundary_path.write_text("test boundary bytes", encoding="utf-8")
    monkeypatch.setattr("heatadapt.api.get_boundary_path", lambda: boundary_path)
    monkeypatch.setattr(
        "heatadapt.api._file_sha256",
        lambda path: (
            checksum if path == boundary_path else hashlib.sha256(path.read_bytes()).hexdigest()
        ),
    )
    from rasterio.warp import transform_geom

    small_boundary = transform_geom(
        "EPSG:32736",
        "EPSG:4326",
        {
            "type": "Polygon",
            "coordinates": [
                [
                    [500010, 7999910],
                    [500090, 7999910],
                    [500090, 7999990],
                    [500010, 7999990],
                    [500010, 7999910],
                ]
            ],
        },
    )
    monkeypatch.setattr(
        "heatadapt.api.get_boundary",
        lambda: SimpleNamespace(
            status="available",
            geojson={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"area_id": "api-test-area"},
                        "geometry": small_boundary,
                    }
                ],
            },
        ),
    )


def test_raster_alignment_holds_for_rotated_pixel_grid() -> None:
    raw = _tiny_geotiff_bytes(resolution=100.0, rotation=5.0)
    report = validate_dataset_profile(
        raw,
        ".tif",
        "worldpop_population_raster",
        {
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "a" * 64,
        },
        inspect_artifact(raw, ".tif"),
        boundary_geojson=_boundary_geojson_for_test(),
        active_boundary_sha256="a" * 64,
    )
    assert report["status"] == "hold"
    assert any(
        item["check"] == "north_up_square_pixel_grid" and item["status"] == "fail"
        for item in report["checks"]
    )


def test_raster_alignment_holds_when_boundary_pixel_coverage_is_below_threshold() -> None:
    raw = _tiny_geotiff_bytes(resolution=100.0)
    # The test boundary extends beyond the raster footprint while retaining overlap.
    partial = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"area_id": "partial-area"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [499500, 7999900],
                            [500900, 7999900],
                            [500900, 7999100],
                            [499500, 7999100],
                            [499500, 7999900],
                        ]
                    ],
                },
            }
        ],
    }
    from rasterio.warp import transform_geom

    partial["features"][0]["geometry"] = transform_geom(
        "EPSG:32736", "EPSG:4326", partial["features"][0]["geometry"]
    )
    report = validate_dataset_profile(
        raw,
        ".tif",
        "worldpop_population_raster",
        {
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "a" * 64,
        },
        inspect_artifact(raw, ".tif"),
        boundary_geojson=partial,
        active_boundary_sha256="a" * 64,
    )
    check = next(
        item for item in report["checks"] if item["check"] == "study_boundary_pixel_coverage"
    )
    assert check["status"] == "fail"
    assert check["observed"]["coverage_fraction"] < 0.99


def test_worldpop_raster_pixel_screening_rejects_negative_population() -> None:
    raw = _tiny_geotiff_bytes(resolution=100.0, fill_value=-2.0)
    report = validate_dataset_profile(
        raw,
        ".tif",
        "worldpop_population_raster",
        {
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "a" * 64,
        },
        inspect_artifact(raw, ".tif"),
        boundary_geojson=_boundary_geojson_for_test(),
        active_boundary_sha256="a" * 64,
    )
    check = next(item for item in report["checks"] if item["check"] == "profile_pixel_value_domain")
    assert check["status"] == "fail"
    assert check["observed"]["invalid_pixel_count"] > 0
    assert report["pixel_values_inspected"] is True


def test_ndvi_raster_pixel_screening_rejects_values_outside_unit_interval() -> None:
    raw = _tiny_geotiff_bytes(resolution=10.0, fill_value=1.2)
    from rasterio.warp import transform_geom

    ndvi_boundary_geometry = transform_geom(
        "EPSG:32736",
        "EPSG:4326",
        {
            "type": "Polygon",
            "coordinates": [
                [
                    [500010, 7999910],
                    [500090, 7999910],
                    [500090, 7999990],
                    [500010, 7999990],
                    [500010, 7999910],
                ]
            ],
        },
    )
    ndvi_boundary = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"area_id": "ndvi-area"},
                "geometry": ndvi_boundary_geometry,
            }
        ],
    }
    report = validate_dataset_profile(
        raw,
        ".tif",
        "sentinel2_ndvi_raster",
        {
            "source_product": "Sentinel-2",
            "scene_id": "scene-1",
            "acquired_at": "2025-10-01",
            "raster_variable": "ndvi",
            "red_asset": "B04",
            "nir_asset": "B08",
            "cloud_mask_asset": "SCL",
            "index_definition": "(B08-B04)/(B08+B04)",
            "boundary_sha256": "a" * 64,
        },
        inspect_artifact(raw, ".tif"),
        boundary_geojson=ndvi_boundary,
        active_boundary_sha256="a" * 64,
    )
    check = next(item for item in report["checks"] if item["check"] == "profile_pixel_value_domain")
    assert check["status"] == "fail"
    assert check["observed"]["invalid_pixel_count"] > 0


def test_raster_pixel_screening_holds_when_all_boundary_pixels_are_nodata() -> None:
    raw = _tiny_geotiff_bytes(resolution=100.0, nodata=1.0, fill_value=1.0)
    report = validate_dataset_profile(
        raw,
        ".tif",
        "worldpop_population_raster",
        {
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "1",
            "boundary_sha256": "a" * 64,
        },
        inspect_artifact(raw, ".tif"),
        boundary_geojson=_boundary_geojson_for_test(),
        active_boundary_sha256="a" * 64,
    )
    check = next(item for item in report["checks"] if item["check"] == "boundary_valid_data_pixels")
    assert check["status"] == "fail"
    assert check["observed"]["valid_data_pixel_count"] == 0
    assert check["observed"]["nodata_pixel_count"] > 0


def test_worldcover_raster_pixel_screening_rejects_undocumented_class_code() -> None:
    raw = _tiny_geotiff_bytes(resolution=10.0, dtype="uint8", nodata=0, fill_value=101)
    from rasterio.warp import transform_geom

    class_boundary_geometry = transform_geom(
        "EPSG:32736",
        "EPSG:4326",
        {
            "type": "Polygon",
            "coordinates": [
                [
                    [500010, 7999910],
                    [500090, 7999910],
                    [500090, 7999990],
                    [500010, 7999990],
                    [500010, 7999910],
                ]
            ],
        },
    )
    class_boundary = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"area_id": "class-area"},
                "geometry": class_boundary_geometry,
            }
        ],
    }
    report = validate_dataset_profile(
        raw,
        ".tif",
        "worldcover_class_raster",
        {
            "source_product": "ESA WorldCover",
            "classification_year": "2021",
            "worldcover_version": "v200",
            "spatial_resolution": "10m",
            "raster_variable": "land_cover_class",
            "class_scheme": "ESA_WorldCover_11_class",
            "boundary_sha256": "a" * 64,
        },
        inspect_artifact(raw, ".tif"),
        boundary_geojson=class_boundary,
        active_boundary_sha256="a" * 64,
    )
    check = next(item for item in report["checks"] if item["check"] == "profile_pixel_value_domain")
    assert check["status"] == "fail"
    assert check["observed"]["invalid_pixel_count"] > 0


def test_raster_grid_comparison_identifies_integer_pixel_origin_offset() -> None:
    candidate = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500000.0, 0.0, -10.0, 8000000.0],
    }
    reference = {
        "crs": "urn:ogc:def:crs:EPSG::32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500100.0, 0.0, -10.0, 7999900.0],
    }
    report = compare_raster_grids(candidate, reference)
    assert report["status"] == "grid_aligned"
    assert report["grid_aligned"] is True
    assert report["origin_offset_pixels"] == {"columns": 10, "rows": 10}


def test_raster_grid_comparison_requires_resampling_for_different_resolution() -> None:
    candidate = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500000.0, 0.0, -10.0, 8000000.0],
    }
    reference = {
        "crs": "EPSG:32736",
        "resolution": [30.0, 30.0],
        "transform": [30.0, 0.0, 500000.0, 0.0, -30.0, 8000000.0],
    }
    report = compare_raster_grids(candidate, reference)
    assert report["status"] == "resampling_required"
    assert report["grid_aligned"] is False


def test_raster_grid_comparison_detects_fractional_pixel_origin_mismatch() -> None:
    candidate = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500000.0, 0.0, -10.0, 8000000.0],
    }
    reference = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500005.0, 0.0, -10.0, 8000000.0],
    }
    report = compare_raster_grids(candidate, reference)
    assert report["status"] == "origin_mismatch"
    assert report["grid_aligned"] is False


def test_raster_grid_comparison_requires_reprojection_for_different_crs() -> None:
    candidate = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500000.0, 0.0, -10.0, 8000000.0],
    }
    reference = {
        "crs": "EPSG:4326",
        "resolution": [0.0001, 0.0001],
        "transform": [0.0001, 0.0, 35.0, 0.0, -0.0001, -15.0],
    }
    report = compare_raster_grids(candidate, reference)
    assert report["status"] == "reprojection_required"
    assert report["grid_aligned"] is False


def test_artifact_intake_compares_only_verified_rasters_with_same_boundary(
    monkeypatch, tmp_path
) -> None:
    _install_test_boundary(monkeypatch, tmp_path, "a" * 64)
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    test_identities = {
        "uploader-session": {
            "subject": "11111111-1111-4111-8111-111111111111",
            "roles": ["artifact_reviewer", "artifact_approver"],
        },
        "reviewer-session": {
            "subject": "22222222-2222-4222-8222-222222222222",
            "roles": ["artifact_reviewer"],
        },
        "same-reviewer-approver-session": {
            "subject": "22222222-2222-4222-8222-222222222222",
            "roles": ["artifact_approver"],
        },
        "approver-session": {
            "subject": "33333333-3333-4333-8333-333333333333",
            "roles": ["artifact_approver"],
        },
    }

    def fake_supabase_identity(authorization, *, required=True):
        if not authorization:
            if required:
                raise HTTPException(status_code=401, detail="Sign in required")
            return None
        token = authorization.removeprefix("Bearer ")
        return test_identities[token]

    monkeypatch.setattr(
        "heatadapt.api._supabase_identity_from_authorization", fake_supabase_identity
    )
    uploader_headers = {"Authorization": "Bearer uploader-session"}
    reviewer_headers = {"Authorization": "Bearer reviewer-session"}
    same_reviewer_approver_headers = {"Authorization": "Bearer same-reviewer-approver-session"}
    approver_headers = {"Authorization": "Bearer approver-session"}
    common = {
        "source_name": "Test data custodian",
        "source_url": "https://example.org/raster.tif",
        "licence": "CC BY 4.0",
        "source_version": "test release",
    }
    first = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            **common,
            "dataset_id": "grid-reference-worldpop",
            "intended_use": "Population screening",
            "profile": "worldpop_population_raster",
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "a" * 64,
        },
        files={
            "file": (
                "population.tif",
                _tiny_geotiff_bytes(resolution=100.0, fill_value=2.0),
                "image/tiff",
            )
        },
        headers=uploader_headers,
    )
    assert first.status_code == 201

    second = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            **common,
            "dataset_id": "grid-candidate-ndvi",
            "intended_use": "Vegetation indicator screening",
            "profile": "sentinel2_ndvi_raster",
            "source_product": "Sentinel-2",
            "scene_id": "scene-grid-test",
            "acquired_at": "2025-10-01",
            "raster_variable": "ndvi",
            "red_asset": "B04",
            "nir_asset": "B08",
            "cloud_mask_asset": "SCL",
            "index_definition": "(B08-B04)/(B08+B04)",
            "boundary_sha256": "a" * 64,
        },
        files={
            "file": (
                "ndvi.tif",
                _tiny_geotiff_bytes(resolution=10.0, fill_value=0.25),
                "image/tiff",
            )
        },
        headers=uploader_headers,
    )
    assert second.status_code == 201
    comparison = second.json()["grid_compatibility"]
    assert comparison["compared_dataset_count"] == 1
    assert comparison["comparisons"][0]["dataset_id"] == "grid-reference-worldpop"
    assert comparison["comparisons"][0]["status"] == "resampling_required"
    assert comparison["comparisons"][0]["grid_aligned"] is False
    evidence = comparison["comparisons"][0]["validation_evidence"]
    assert evidence["evidence_status"] == "screening_evidence_only"
    assert evidence["approval_granted"] is False
    assert evidence["candidate"]["sha256"] == second.json()["sha256"]
    assert len(evidence["reference"]["sha256"]) == 64
    evidence_digest = evidence.pop("evidence_sha256")
    assert (
        evidence_digest
        == hashlib.sha256(
            json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
    )

    monkeypatch.setattr("heatadapt.api.ARTIFACT_REVIEW_PATH", tmp_path / "reviews")
    review_payload = {
        "disposition": "approve_screening_evidence",
        "reason": "Reviewed the recorded grid and validity support evidence.",
        "evidence_sha256": evidence_digest,
        "candidate_sha256": second.json()["sha256"],
        "expected_version": 0,
    }
    no_identity = client.post(
        "/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews",
        json=review_payload,
    )
    assert no_identity.status_code == 401

    self_review = client.post(
        "/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews",
        json=review_payload,
        headers=uploader_headers,
    )
    assert self_review.status_code == 403

    approval_before_review = client.post(
        "/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews",
        json=review_payload,
        headers=approver_headers,
    )
    assert approval_before_review.status_code == 409

    reviewer_approval = client.post(
        "/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews",
        json=review_payload,
        headers=reviewer_headers,
    )
    assert reviewer_approval.status_code == 403

    revision_payload = {
        **review_payload,
        "disposition": "request_revision",
        "reason": "Request a second independent review of the screening evidence.",
    }
    first_review = client.post(
        "/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews",
        json=revision_payload,
        headers=reviewer_headers,
    )
    assert first_review.status_code == 201
    assert first_review.json()["version"] == 1

    same_person_approval = client.post(
        "/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews",
        json={**review_payload, "expected_version": 1},
        headers=same_reviewer_approver_headers,
    )
    assert same_person_approval.status_code == 403

    decision = client.post(
        "/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews",
        json={**review_payload, "expected_version": 1},
        headers=approver_headers,
    )
    assert decision.status_code == 201
    assert decision.json()["version"] == 2
    assert decision.json()["catalogue_promoted"] is False
    assert decision.json()["scientific_approval_granted"] is False
    assert decision.json()["identity_verified"] is True
    assert decision.json()["reviewer_subject"] == "33333333-3333-4333-8333-333333333333"
    assert decision.json()["reviewer_roles"] == ["artifact_approver"]

    history = client.get("/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews")
    assert history.status_code == 200
    assert history.json()["verified"] is True
    assert history.json()["current_version"] == 2
    assert history.json()["events"][0]["evidence_sha256"] == evidence_digest
    assert history.json()["events"][0]["reviewer_subject"] == "22222222-2222-4222-8222-222222222222"
    assert history.json()["events"][1]["reviewer_subject"] == "33333333-3333-4333-8333-333333333333"

    stale = client.post(
        "/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews",
        json=review_payload,
        headers=approver_headers,
    )
    assert stale.status_code == 409

    event_path = next((tmp_path / "reviews" / "grid-candidate-ndvi").glob("*.json"))
    event = json.loads(event_path.read_text(encoding="utf-8"))
    event["reason"] = "tampered reviewer rationale"
    event_path.write_text(json.dumps(event), encoding="utf-8")
    tampered_history = client.get("/api/v1/data-intake/artifacts/grid-candidate-ndvi/reviews")
    assert tampered_history.status_code == 409


def test_artifact_grid_comparison_excludes_rasters_with_different_boundary_hash(
    monkeypatch, tmp_path
) -> None:
    _install_test_boundary(monkeypatch, tmp_path, "a" * 64)
    monkeypatch.setattr("heatadapt.api.ARTIFACT_INTAKE_PATH", tmp_path)
    common = {
        "source_name": "Test data custodian",
        "source_url": "https://example.org/raster.tif",
        "licence": "CC BY 4.0",
        "source_version": "test release",
    }
    first = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            **common,
            "dataset_id": "boundary-a-raster",
            "intended_use": "Population screening",
            "profile": "worldpop_population_raster",
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "a" * 64,
        },
        files={
            "file": (
                "population-a.tif",
                _tiny_geotiff_bytes(resolution=100.0, fill_value=3.0),
                "image/tiff",
            )
        },
    )
    assert first.status_code == 201

    monkeypatch.setattr(
        "heatadapt.api._file_sha256",
        lambda path: (
            "b" * 64
            if path.name == "active-boundary.geojson"
            else hashlib.sha256(path.read_bytes()).hexdigest()
        ),
    )
    second = client.post(
        "/api/v1/data-intake/artifacts",
        data={
            **common,
            "dataset_id": "boundary-b-raster",
            "intended_use": "Population screening",
            "profile": "worldpop_population_raster",
            "source_product": "WorldPop Global2 R2025A",
            "data_year": "2025",
            "spatial_resolution": "100m",
            "raster_variable": "population",
            "units": "people_per_cell",
            "nodata_value": "-9999",
            "boundary_sha256": "b" * 64,
        },
        files={
            "file": (
                "population-b.tif",
                _tiny_geotiff_bytes(resolution=100.0, fill_value=4.0),
                "image/tiff",
            )
        },
    )
    assert second.status_code == 201
    comparison = second.json()["grid_compatibility"]
    assert comparison["status"] == "no_verified_comparison_available"
    assert comparison["compared_dataset_count"] == 0
    assert comparison["excluded_reference_count"] == 1


def test_raster_grid_comparison_reports_dimensions_and_extent_overlap() -> None:
    candidate = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500000.0, 0.0, -10.0, 8000000.0],
        "width": 100,
        "height": 80,
        "bounds": [500000.0, 7999200.0, 501000.0, 8000000.0],
    }
    reference = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500100.0, 0.0, -10.0, 7999900.0],
        "width": 40,
        "height": 30,
        "bounds": [500100.0, 7999600.0, 500500.0, 7999900.0],
    }
    report = compare_raster_grids(candidate, reference)
    assert report["status"] == "grid_aligned"
    assert report["same_dimensions"] is False
    assert report["bounds_overlap"]["intersects"] is True
    assert report["bounds_overlap"]["bounds"] == [500100.0, 7999600.0, 500500.0, 7999900.0]


def test_raster_grid_comparison_flags_aligned_but_disjoint_extents() -> None:
    candidate = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 500000.0, 0.0, -10.0, 8000000.0],
        "width": 10,
        "height": 10,
        "bounds": [500000.0, 7999900.0, 500100.0, 8000000.0],
    }
    reference = {
        "crs": "EPSG:32736",
        "resolution": [10.0, 10.0],
        "transform": [10.0, 0.0, 501000.0, 0.0, -10.0, 7999000.0],
        "width": 10,
        "height": 10,
        "bounds": [501000.0, 7998900.0, 501100.0, 7999000.0],
    }
    report = compare_raster_grids(candidate, reference)
    assert report["status"] == "grid_aligned_no_overlap"
    assert report["grid_aligned"] is True
    assert report["spatial_overlap"] is False


def _masked_test_raster_bytes(values: np.ndarray, *, origin_x: float = 500000.0) -> bytes:
    profile = {
        "driver": "GTiff",
        "width": int(values.shape[1]),
        "height": int(values.shape[0]),
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:32736",
        "transform": from_origin(origin_x, 8000000.0, 10.0, 10.0),
        "nodata": -9999.0,
    }
    with MemoryFile() as memory_file:
        with memory_file.open(**profile) as dataset:
            dataset.write(values.astype("float32"), 1)
        return memory_file.read()


def test_raster_validity_support_compares_shared_nodata_masks_only() -> None:
    candidate = np.ones((4, 4), dtype="float32")
    reference = np.full((4, 4), 2.0, dtype="float32")
    candidate[0, 0] = -9999.0
    candidate[0, 1] = -9999.0
    reference[0, 1] = -9999.0
    reference[1, 1] = -9999.0

    report = compare_raster_validity_support(
        _masked_test_raster_bytes(candidate),
        _masked_test_raster_bytes(reference),
    )
    assert report["status"] == "compared"
    assert report["overlap_pixel_count"] == 16
    assert report["candidate_valid_pixel_count"] == 14
    assert report["reference_valid_pixel_count"] == 14
    assert report["both_valid_pixel_count"] == 13
    assert report["either_valid_pixel_count"] == 15
    assert report["shared_valid_fraction"] == 0.8125
    assert report["jaccard_valid_support"] == round(13 / 15, 6)


def test_raster_validity_support_reports_non_overlapping_extents() -> None:
    values = np.ones((4, 4), dtype="float32")
    report = compare_raster_validity_support(
        _masked_test_raster_bytes(values),
        _masked_test_raster_bytes(values, origin_x=501000.0),
    )
    assert report == {"status": "no_spatial_overlap", "overlap_pixel_count": 0}


def test_supabase_identity_uses_verified_app_metadata_not_user_metadata(monkeypatch) -> None:
    from heatadapt import api as api_module
    from heatadapt.api import _supabase_identity_from_authorization

    monkeypatch.setenv("HEATADAPT_SUPABASE_URL", "https://uhi-test.supabase.co")
    monkeypatch.setenv("HEATADAPT_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": "44444444-4444-4444-8444-444444444444",
                    "app_metadata": {"heatadapt_roles": ["artifact_reviewer"]},
                    "user_metadata": {"heatadapt_roles": ["artifact_approver"]},
                }
            ).encode("utf-8")

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["authorization"] = request.get_header("Authorization")
        captured["apikey"] = request.get_header("Apikey")
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("heatadapt.api.urlopen", fake_urlopen)
    monkeypatch.setattr(
        api_module, "get_account_state", lambda subject: {"status": "active", "version": 0}
    )
    identity = _supabase_identity_from_authorization("Bearer supabase-user-access-token")

    assert identity == {
        "subject": "44444444-4444-4444-8444-444444444444",
        "email": None,
        "email_confirmed_at": None,
        "app_metadata": {"heatadapt_roles": ["artifact_reviewer"]},
        "roles": ["artifact_reviewer"],
    }
    assert captured["url"] == "https://uhi-test.supabase.co/auth/v1/user"
    assert captured["authorization"] == "Bearer supabase-user-access-token"
    assert captured["apikey"] == "sb_publishable_test"
    assert captured["timeout"] == 8


def test_reviewer_admin_role_assignment_preserves_metadata_and_records_audit(monkeypatch) -> None:
    from heatadapt import api as api_module

    target_id = "55555555-5555-4555-8555-555555555555"
    actor = {
        "subject": "66666666-6666-4666-8666-666666666666",
        "roles": ["platform_admin"],
    }
    calls = []
    audit_events = []
    account = {
        "id": target_id,
        "email": "reviewer@example.org",
        "app_metadata": {"provider": "email", "providers": ["email"], "other_claim": "preserved"},
    }

    monkeypatch.setattr(api_module, "_require_platform_admin", lambda authorization: actor)
    monkeypatch.setattr(
        api_module, "get_account_state", lambda subject: {"status": "active", "version": 0}
    )
    monkeypatch.setattr(
        api_module, "run_with_governance_lock", lambda operation: operation()
    )

    def read_audit():
        return {
            "verified": True,
            "event_count": len(audit_events),
            "events": list(audit_events),
        }

    def record_role_change(**event):
        audit_events.append({"phase": event["phase"], "outcome": event["outcome"]})

    monkeypatch.setattr(api_module, "read_reviewer_role_audit", read_audit)
    monkeypatch.setattr(api_module, "record_reviewer_role_change", record_role_change)

    def fake_admin_request(method, path, payload=None):
        calls.append((method, path, payload))
        if method == "GET" and path == f"users/{actor['subject']}":
            return {
                "id": actor["subject"],
                "email": "admin@example.org",
                "app_metadata": {"heatadapt_roles": ["platform_admin"]},
            }
        if method == "GET" and path == f"users/{target_id}":
            return account
        if method == "PUT" and path == f"users/{target_id}":
            account["app_metadata"] = payload["app_metadata"]
            return {"user": account}
        if method == "GET" and path.startswith("users?page="):
            return {"users": [account]}
        raise AssertionError(f"Unexpected Supabase Admin request: {method} {path}")

    monkeypatch.setattr(api_module, "_supabase_admin_request", fake_admin_request)

    response = client.put(
        f"/api/v1/admin/reviewer-accounts/{target_id}/roles",
        json={"roles": ["artifact_reviewer", "artifact_approver"]},
        headers={"Authorization": "Bearer platform-admin-session"},
    )

    assert response.status_code == 200
    assert response.json()["roles"] == ["artifact_approver", "artifact_reviewer"]
    assert account["app_metadata"]["provider"] == "email"
    assert account["app_metadata"]["other_claim"] == "preserved"
    assert account["app_metadata"]["heatadapt_roles"] == ["artifact_approver", "artifact_reviewer"]
    assert calls[-1][0] == "PUT"
    assert [event["phase"] for event in audit_events] == ["requested", "completed"]

    listing = client.get(
        "/api/v1/admin/reviewer-accounts?page=1&per_page=100",
        headers={"Authorization": "Bearer platform-admin-session"},
    )
    assert listing.status_code == 200
    assert listing.json()["accounts"][0]["roles"] == ["artifact_approver", "artifact_reviewer"]

    audit = client.get(
        "/api/v1/admin/reviewer-role-audit",
        headers={"Authorization": "Bearer platform-admin-session"},
    )
    assert audit.status_code == 200
    assert audit.json()["verified"] is True
    assert audit.json()["event_count"] == 2


def test_reviewer_admin_rejects_self_role_change(monkeypatch) -> None:
    from heatadapt import api as api_module

    subject = "77777777-7777-4777-8777-777777777777"
    monkeypatch.setattr(
        api_module,
        "_require_platform_admin",
        lambda authorization: {"subject": subject, "roles": ["platform_admin"]},
    )
    monkeypatch.setattr(
        api_module,
        "get_reviewer_role_audit",
        lambda authorization: {"verified": True},
    )
    response = client.put(
        f"/api/v1/admin/reviewer-accounts/{subject}/roles",
        json={"roles": ["artifact_approver"]},
        headers={"Authorization": "Bearer platform-admin-session"},
    )
    assert response.status_code == 409


def test_reviewer_admin_requires_platform_admin(monkeypatch) -> None:
    from heatadapt import api as api_module

    def deny(authorization):
        raise HTTPException(status_code=403, detail="Platform administrator role required")

    monkeypatch.setattr(api_module, "_require_platform_admin", deny)
    response = client.get(
        "/api/v1/admin/reviewer-accounts",
        headers={"Authorization": "Bearer ordinary-user-session"},
    )
    assert response.status_code == 403


def test_reviewer_role_audit_exposes_unverified_database_chain(monkeypatch) -> None:
    from heatadapt import admin_governance_store
    from heatadapt import api as api_module

    event_hash = "0" * 64
    event = {
        "event_id": 1,
        "chain_position": 1,
        "event_uuid": "77777777-7777-4777-8777-777777777777",
        "occurred_at": "2026-12-21T10:00:00+00:00",
        "actor_subject": "88888888-8888-4888-8888-888888888888",
        "actor_email": None,
        "action": "reviewer_roles_requested",
        "target_subject": "99999999-9999-4999-8999-999999999999",
        "target_email": None,
        "outcome": "succeeded",
        "reason": None,
        "request_id": "tampered-test",
        "details": {},
        "previous_event_hash": None,
        "event_hash": event_hash,
        "event_verified": False,
    }

    class FakeCursor:
        def __init__(self, *, rows=None, row=None):
            self.rows = rows
            self.row = row

        def fetchall(self):
            return self.rows

        def fetchone(self):
            return self.row

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            if "WITH chain AS" in query:
                return FakeCursor(rows=[event])
            if "SELECT count(*)" in query:
                return FakeCursor(row={"event_count": 1})
            return FakeCursor(
                row={"last_chain_position": 1, "last_event_hash": event_hash}
            )

    monkeypatch.setattr(admin_governance_store, "_require_storage", lambda: None)
    monkeypatch.setattr(admin_governance_store, "_connect", lambda: FakeConnection())
    monkeypatch.setattr(
        api_module,
        "_require_platform_admin",
        lambda authorization: {
            "subject": "88888888-8888-4888-8888-888888888888",
            "roles": ["platform_admin"],
        },
    )

    response = client.get(
        "/api/v1/admin/reviewer-role-audit",
        headers={"Authorization": "Bearer platform-admin-session"},
    )
    assert response.status_code == 200
    assert response.json()["verified"] is False
    assert response.json()["event_count"] == 1


def test_supabase_identity_recognizes_platform_admin_only_from_app_metadata(monkeypatch) -> None:
    from heatadapt import api as api_module
    from heatadapt.api import _supabase_identity_from_authorization

    monkeypatch.setenv("HEATADAPT_SUPABASE_URL", "https://uhi-test.supabase.co")
    monkeypatch.setenv("HEATADAPT_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                    "app_metadata": {"heatadapt_roles": ["platform_admin"]},
                    "user_metadata": {"heatadapt_roles": []},
                }
            ).encode("utf-8")

    monkeypatch.setattr("heatadapt.api.urlopen", lambda request, timeout: FakeResponse())
    monkeypatch.setattr(
        api_module, "get_account_state", lambda subject: {"status": "active", "version": 0}
    )
    identity = _supabase_identity_from_authorization("Bearer verified-admin-session")
    assert identity == {
        "subject": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        "email": None,
        "email_confirmed_at": None,
        "app_metadata": {"heatadapt_roles": ["platform_admin"]},
        "roles": ["platform_admin"],
    }


def test_admin_mfa_status_reads_verified_factors_from_auth_admin_api(monkeypatch) -> None:
    import base64

    from heatadapt import api as api_module

    subject = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": subject, "aal": "aal1"}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    calls = []

    def fake_admin_request(method, path, *, payload=None):
        calls.append((method, path, payload))
        return [
            {"id": "verified-totp", "factor_type": "totp", "status": "verified"},
            {"id": "unverified-totp", "factor_type": "totp", "status": "unverified"},
            {"id": "verified-webauthn", "factor_type": "webauthn", "status": "verified"},
        ]

    monkeypatch.setattr(api_module, "_supabase_admin_request", fake_admin_request)

    status = api_module._admin_mfa_status(f"Bearer header.{payload}.signature")

    assert calls == [("GET", f"users/{subject}/factors", None)]
    assert status == {
        "aal": "aal1",
        "aal2_verified": False,
        "has_verified_factor": True,
        "verified_factor_types": ["totp"],
        "factor_count": 1,
        "unverified_factors": [
            {
                "id": "unverified-totp",
                "factor_type": "totp",
                "friendly_name": None,
            }
        ],
    }


def test_admin_mfa_requirement_still_requires_aal2_and_verified_factor(monkeypatch) -> None:
    from heatadapt import api as api_module

    status = {
        "aal": "aal1",
        "aal2_verified": False,
        "has_verified_factor": True,
        "verified_factor_types": ["totp"],
        "factor_count": 1,
    }
    monkeypatch.setattr(api_module, "_admin_mfa_status", lambda authorization: status)

    try:
        api_module._require_admin_mfa("Bearer aal1-session")
    except HTTPException as error:
        assert error.status_code == 403
        assert error.detail["code"] == "admin_mfa_required"
    else:
        raise AssertionError("An aal1 session must not satisfy the administrator MFA gate")

    status.update({"aal": "aal2", "aal2_verified": True})
    assert api_module._require_admin_mfa("Bearer aal2-session")["aal"] == "aal2"

    status.update({"has_verified_factor": False, "verified_factor_types": [], "factor_count": 0})
    try:
        api_module._require_admin_mfa("Bearer aal2-without-factor")
    except HTTPException as error:
        assert error.status_code == 403
        assert error.detail["code"] == "admin_mfa_required"
    else:
        raise AssertionError("An aal2 session without a verified factor must be rejected")
