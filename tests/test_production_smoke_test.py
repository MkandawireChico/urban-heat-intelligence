"""Contract tests for the read-only production smoke checks."""

import pytest

from scripts.production_smoke_test import (
    validate_boundary,
    validate_datasets,
    validate_health,
    validate_health_database,
    validate_project,
    validate_readiness,
)


def test_health_contract_accepts_expected_service() -> None:
    assert validate_health({
        "status": "ok",
        "service": "urban-heat-intelligence-api",
    }) is None


def test_health_contract_rejects_wrong_service() -> None:
    with pytest.raises(ValueError, match="unexpected health response"):
        validate_health({"status": "ok", "service": "another-api"})


def test_project_contract_requires_blantyre_identity_and_notice() -> None:
    assert validate_project({
        "name": "Urban Heat Intelligence",
        "study_area": "Blantyre",
        "country": "Malawi",
        "scientific_notice": "LST is not personal heat exposure.",
    }) is None


def test_dataset_contract_rejects_missing_provenance_fields() -> None:
    with pytest.raises(ValueError, match="missing required fields"):
        validate_datasets([{"dataset_id": "landsat"}])


def test_readiness_contract_checks_item_count() -> None:
    with pytest.raises(ValueError, match="does not match total_sources"):
        validate_readiness({
            "total_sources": 2,
            "verified_sources": 0,
            "downloaded_sources": 0,
            "assessed_sources": 0,
            "planned_sources": 2,
            "items": [{}],
        })


def test_boundary_contract_warns_when_geometry_is_missing() -> None:
    warning = validate_boundary({
        "status": "missing",
        "validation_note": "No boundary file configured.",
    })
    assert warning == "No boundary file configured."


def test_boundary_contract_accepts_available_geojson() -> None:
    assert validate_boundary({
        "status": "available",
        "feature_count": 26,
        "geojson": {"type": "FeatureCollection", "features": [{}]},
    }) is None


def test_database_contract_requires_connected_uhi_schema() -> None:
    assert validate_health_database({
        "status": "ok",
        "database": "connected",
        "schema": "uhi",
    }) is None
