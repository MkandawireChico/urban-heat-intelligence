from __future__ import annotations

import hashlib
import json

from fastapi.testclient import TestClient

from heatadapt import api


def _report(boundary_hash: str) -> dict:
    digest = "a" * 64
    return {
        "record_type": "planning_area_osm_context_indicators",
        "schema_version": "1.0",
        "geographic_unit": "planning_area",
        "area_id_field": "area_id",
        "area_count": 1,
        "planning_area_coverage_fraction": 1.0,
        "planning_area_coverage_status": "complete_within_osm_study_boundary",
        "overall_status": "review_required",
        "provenance": {
            "osm_geojson_sha256": digest,
            "osm_metadata_sha256": digest,
            "planning_areas_sha256": digest,
            "planning_areas_metadata_sha256": digest,
            "osm_study_boundary_sha256": boundary_hash,
            "osm_attribution": "© OpenStreetMap contributors",
            "osm_licence": "Open Database License (ODbL)",
        },
        "records": [
            {
                "area_id": "A1",
                "record_status": "review_required",
                "mapped_building_count": 3,
                "mapped_building_footprint_percent": 12.5,
                "mapped_road_length_km_per_km2": 4.2,
                "mapped_amenity_count": 2,
                "osm_completeness_status": "unknown_volunteered_geographic_information",
            }
        ],
        "method": {"area_measurement_crs": "EPSG:32736"},
        "limitations": ["OSM coverage is incomplete and unknown."],
    }


def _client_report(monkeypatch, tmp_path, payload: dict):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    sidecar = boundary.with_suffix(boundary.suffix + ".json")
    sidecar.write_text(
        json.dumps({"processing": {"output_sha256": boundary_hash}}), encoding="utf-8"
    )
    sidecar_hash = hashlib.sha256(sidecar.read_bytes()).hexdigest()
    payload["provenance"]["planning_areas_sha256"] = boundary_hash
    payload["provenance"]["planning_areas_metadata_sha256"] = sidecar_hash
    report = tmp_path / "osm.json"
    report.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_planning_areas_path", lambda: boundary)
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_area_indicators_path", lambda: report)
    return TestClient(api.app), boundary_hash


def test_osm_indicator_endpoint_returns_boundary_checked_report(monkeypatch, tmp_path):
    payload = _report("0" * 64)
    client, boundary_hash = _client_report(monkeypatch, tmp_path, payload)
    payload["provenance"]["osm_study_boundary_sha256"] = boundary_hash
    report_path = tmp_path / "osm.json"
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    response = client.get("/api/v1/osm-area-indicators")

    assert response.status_code == 200
    assert response.json()["records"][0]["mapped_building_count"] == 3
    assert response.json()["overall_status"] == "review_required"


def test_osm_indicator_endpoint_holds_when_report_missing(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_area_indicators_path", lambda: tmp_path / "missing.json")

    assert TestClient(api.app).get("/api/v1/osm-area-indicators").status_code == 503


def test_osm_indicator_endpoint_rejects_stale_boundary(monkeypatch, tmp_path):
    client, _ = _client_report(monkeypatch, tmp_path, _report("b" * 64))

    response = client.get("/api/v1/osm-area-indicators")

    assert response.status_code == 409


def test_osm_indicator_endpoint_rejects_unknown_completeness_changed_to_verified(
    monkeypatch, tmp_path
):
    payload = _report("0" * 64)
    payload["records"][0]["osm_completeness_status"] = "verified_complete"
    client, boundary_hash = _client_report(monkeypatch, tmp_path, payload)
    payload["provenance"]["osm_study_boundary_sha256"] = boundary_hash
    (tmp_path / "osm.json").write_text(json.dumps(payload), encoding="utf-8")

    response = client.get("/api/v1/osm-area-indicators")

    assert response.status_code == 422


def test_osm_indicator_csv_includes_attribution_and_structured_columns(monkeypatch, tmp_path):
    payload = _report("0" * 64)
    client, boundary_hash = _client_report(monkeypatch, tmp_path, payload)
    payload["provenance"]["osm_study_boundary_sha256"] = boundary_hash
    (tmp_path / "osm.json").write_text(json.dumps(payload), encoding="utf-8")

    response = client.get("/api/v1/osm-area-indicators.csv")

    assert response.status_code == 200
    assert response.headers["x-osm-attribution"] == "Copyright OpenStreetMap contributors"
    assert "mapped_building_count" in response.text
    assert "A1" in response.text
