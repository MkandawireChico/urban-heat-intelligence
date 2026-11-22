"""Contract tests for the read-only project API."""

import json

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
            "coordinates": [[[34.0, -15.7], [34.1, -15.7], [34.1, -15.8],
                             [34.0, -15.7]]],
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
                "heat": 0.6, "population": 0.1, "vulnerability": 0.1,
                "feasibility": 0.1, "co_benefit": 0.1,
            },
            "delivery-led": {
                "heat": 0.1, "population": 0.1, "vulnerability": 0.1,
                "feasibility": 0.6, "co_benefit": 0.1,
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
            "planning_areas": [{"area_id": "a", "name": "A", "heat_exposure": 0.5,
                                "population_exposure": 0.5, "social_vulnerability": 0.5}],
            "options": [{"option_id": "o", "area_id": "a", "intervention_type": "shade",
                         "capital_cost": 10, "annual_maintenance_cost": 1,
                         "benefit_potential": 0.5, "feasibility": 0.5}],
            "scenarios": {"only": {"heat": 1}},
        },
    )
    assert response.status_code == 422


def test_rank_sensitivity_rejects_unknown_planning_area() -> None:
    response = client.post(
        "/api/v1/scenarios/rank-sensitivity",
        json={
            "planning_areas": [{"area_id": "a", "name": "A", "heat_exposure": 0.5,
                                "population_exposure": 0.5, "social_vulnerability": 0.5}],
            "options": [{"option_id": "o", "area_id": "missing", "intervention_type": "shade",
                         "capital_cost": 10, "annual_maintenance_cost": 1,
                         "benefit_potential": 0.5, "feasibility": 0.5}],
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
        json.dumps({
            "schema_version": "1.0.0",
            "status": "evidence_register",
            "notice": "Test register.",
            "records": [{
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
            }],
        }),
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
        item for item in payload["checks"]
        if item["check_id"] == "coordinate_reference_system"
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
