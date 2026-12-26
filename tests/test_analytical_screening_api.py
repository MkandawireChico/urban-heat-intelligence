from __future__ import annotations

import hashlib
import json


def _screening_payload(boundary_hash: str) -> dict:
    digest = "a" * 64
    return {
        "record_type": "planning_area_analytical_screening_dataset",
        "geographic_unit": "planning_area",
        "ward_equivalence_confirmed": False,
        "schema_version": "1.0",
        "overall_status": "review_required",
        "area_count": 1,
        "area_id_field": "area_code",
        "grid": {"resolution_m": 100},
        "provenance": {
            "grid_sha256": digest,
            "boundary_sha256": boundary_hash,
            "population_sha256": digest,
            "population_sidecar_sha256": digest,
            "lst_sha256": digest,
            "lst_sidecar_sha256": digest,
            "lst_coverage_sha256": digest,
        },
        "records": [
            {
                "area_code": "A1",
                "record_status": "review_required",
                "population_estimate_people": None,
                "lst_mean_celsius": None,
                "population_weighted_lst_celsius": None,
            }
        ],
        "limitations": ["Screening only. Not a heat-risk estimate."],
    }


def test_analytical_screening_api_returns_report_with_matching_boundary(
    monkeypatch, tmp_path
) -> None:
    from heatadapt import api

    boundary = tmp_path / "boundary.geojson"
    boundary.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    report = tmp_path / "screening.json"
    report.write_text(json.dumps(_screening_payload(boundary_hash)), encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_analytical_screening_path", lambda: report)

    from fastapi.testclient import TestClient

    result = TestClient(api.app).get("/api/v1/analytical-screening")

    assert result.status_code == 200
    payload = result.json()
    assert payload["area_count"] == 1
    assert payload["records"][0]["area_code"] == "A1"
    assert payload["records"][0]["population_weighted_lst_celsius"] is None


def test_analytical_screening_api_preserves_spatial_readiness_assessment(
    monkeypatch, tmp_path
) -> None:
    from fastapi.testclient import TestClient

    from heatadapt import api

    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    payload = _screening_payload(boundary_hash)
    payload["readiness_assessment"] = {
        "overall_status": "review_required",
        "exact_grid_compatibility": {
            "population": True,
            "landsat_lst": True,
            "landsat_valid_fraction": True,
        },
        "boundary_crs": "EPSG:4326",
        "area_count": 1,
        "areas": [{"area_id": "A1", "status": "review_required", "grid_cells": 12}],
        "limitations": ["Technical screening only."],
    }
    report = tmp_path / "screening.json"
    report.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_analytical_screening_path", lambda: report)

    response = TestClient(api.app).get("/api/v1/analytical-screening")

    assert response.status_code == 200
    readiness = response.json()["readiness_assessment"]
    assert readiness["exact_grid_compatibility"]["population"] is True
    assert readiness["areas"][0]["area_id"] == "A1"


def test_analytical_screening_api_returns_503_when_report_is_missing(
    monkeypatch, tmp_path
) -> None:
    from fastapi.testclient import TestClient

    from heatadapt import api

    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(
        api, "get_analytical_screening_path", lambda: tmp_path / "missing.json"
    )

    response = TestClient(api.app).get("/api/v1/analytical-screening")

    assert response.status_code == 503


def test_analytical_screening_api_rejects_stale_boundary_version(
    monkeypatch, tmp_path
) -> None:
    from fastapi.testclient import TestClient

    from heatadapt import api

    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("current boundary", encoding="utf-8")
    report = tmp_path / "screening.json"
    report.write_text(json.dumps(_screening_payload("b" * 64)), encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_analytical_screening_path", lambda: report)

    response = TestClient(api.app).get("/api/v1/analytical-screening")

    assert response.status_code == 409
    assert "different boundary version" in response.json()["detail"]


def test_analytical_screening_api_rejects_duplicate_area_ids(
    monkeypatch, tmp_path
) -> None:
    from fastapi.testclient import TestClient

    from heatadapt import api

    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    payload = _screening_payload(boundary_hash)
    payload["area_count"] = 2
    payload["records"].append(dict(payload["records"][0]))
    report = tmp_path / "screening.json"
    report.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_analytical_screening_path", lambda: report)

    response = TestClient(api.app).get("/api/v1/analytical-screening")

    assert response.status_code == 422


def test_analytical_screening_csv_export_preserves_headers_and_null_cells(
    monkeypatch, tmp_path
) -> None:
    from fastapi.testclient import TestClient

    from heatadapt import api

    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    payload = _screening_payload(boundary_hash)
    report = tmp_path / "screening.json"
    report.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_analytical_screening_path", lambda: report)

    response = TestClient(api.app).get("/api/v1/analytical-screening.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["x-screening-boundary-sha256"] == boundary_hash
    assert "population_weighted_lst_celsius" in response.text
    assert "A1,review_required,,," in response.text
    assert "attachment;" in response.headers["content-disposition"]
