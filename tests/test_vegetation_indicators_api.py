from __future__ import annotations

import hashlib
import json

from fastapi.testclient import TestClient

from heatadapt import api


def _payload(boundary_hash: str) -> dict:
    digest = "a" * 64
    return {
        "record_type": "sentinel2_planning_area_ndvi_summary",
        "schema_version": "1.0",
        "status": "review_required",
        "geographic_unit": "planning_area",
        "area_id_field": "area_id",
        "area_count": 1,
        "provenance": {
            "ndvi_raster_sha256": digest,
            "ndvi_processing_report_sha256": digest,
            "planning_areas_sha256": digest,
            "planning_areas_metadata_sha256": digest,
            "boundary_sha256": boundary_hash,
            "boundary_metadata_sha256": digest,
        },
        "records": [
            {
                "area_id": "A1",
                "ndvi_mean": 0.42,
                "ndvi_median": 0.4,
                "ndvi_p10": 0.2,
                "ndvi_p90": 0.7,
                "valid_pixel_count": 80,
                "polygon_pixel_count": 100,
                "valid_pixel_fraction": 0.8,
                "status": "review_required",
            }
        ],
        "limitations": ["NDVI is not canopy cover or cooling."],
    }


def _stamp(payload, boundary):
    sidecar = boundary.with_suffix(boundary.suffix + ".json")
    metadata = json.loads(sidecar.read_text(encoding="utf-8"))
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    registration = metadata.get("processing") or metadata.get("planning_areas") or {}
    registration["output_sha256"] = boundary_hash
    if "processing" in metadata:
        metadata["processing"] = registration
    else:
        metadata["planning_areas"] = registration
    sidecar.write_text(json.dumps(metadata), encoding="utf-8")
    sidecar_hash = hashlib.sha256(sidecar.read_bytes()).hexdigest()
    payload["provenance"]["planning_areas_sha256"] = boundary_hash
    payload["provenance"]["planning_areas_metadata_sha256"] = sidecar_hash
    payload["provenance"]["boundary_metadata_sha256"] = sidecar_hash


def _client(monkeypatch, tmp_path, payload):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("active boundary", encoding="utf-8")
    sidecar = boundary.with_suffix(boundary.suffix + ".json")
    payload["provenance"]["planning_areas_sha256"] = "b" * 64
    sidecar.write_text(
        json.dumps({"planning_areas": {"output_sha256": "b" * 64}}), encoding="utf-8"
    )
    payload["provenance"]["boundary_metadata_sha256"] = hashlib.sha256(
        sidecar.read_bytes()
    ).hexdigest()
    report = tmp_path / "vegetation.json"
    report.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_planning_areas_path", lambda: boundary)
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_vegetation_indicators_path", lambda: report)
    return TestClient(api.app), hashlib.sha256(boundary.read_bytes()).hexdigest(), report


def test_vegetation_endpoint_returns_boundary_checked_ndvi(monkeypatch, tmp_path):
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, _payload("0" * 64))
    payload = _payload(boundary_hash)
    _stamp(payload, api.get_planning_areas_path())
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    response = client.get("/api/v1/vegetation-indicators")

    assert response.status_code == 200
    assert response.json()["records"][0]["ndvi_mean"] == 0.42


def test_vegetation_endpoint_rejects_stale_boundary(monkeypatch, tmp_path):
    client, _, _ = _client(monkeypatch, tmp_path, _payload("b" * 64))

    response = client.get("/api/v1/vegetation-indicators")

    assert response.status_code == 409


def test_vegetation_endpoint_rejects_invalid_ndvi_range(monkeypatch, tmp_path):
    payload = _payload("0" * 64)
    payload["records"][0]["ndvi_mean"] = 1.4
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, payload)
    payload["provenance"]["boundary_sha256"] = boundary_hash
    _stamp(payload, api.get_planning_areas_path())
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    response = client.get("/api/v1/vegetation-indicators")

    assert response.status_code == 422


def test_vegetation_endpoint_holds_when_report_missing(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("active boundary", encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_vegetation_indicators_path", lambda: tmp_path / "missing.json")

    assert TestClient(api.app).get("/api/v1/vegetation-indicators").status_code == 503


def test_vegetation_endpoint_rejects_pixel_support_mismatch(monkeypatch, tmp_path):
    payload = _payload("0" * 64)
    payload["records"][0]["valid_pixel_fraction"] = 0.9
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, payload)
    payload["provenance"]["boundary_sha256"] = boundary_hash
    _stamp(payload, api.get_planning_areas_path())
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    assert client.get("/api/v1/vegetation-indicators").status_code == 422


def test_vegetation_endpoint_rejects_inconsistent_percentiles(monkeypatch, tmp_path):
    payload = _payload("0" * 64)
    payload["records"][0]["ndvi_p10"] = 0.6
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, payload)
    payload["provenance"]["boundary_sha256"] = boundary_hash
    _stamp(payload, api.get_planning_areas_path())
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    assert client.get("/api/v1/vegetation-indicators").status_code == 422


def test_vegetation_csv_exports_pixel_support_and_guards_formula_ids(monkeypatch, tmp_path):
    payload = _payload("0" * 64)
    payload["records"][0]["area_id"] = '=HYPERLINK("https://example.org")'
    payload["provenance"]["scene_id"] = "S2A_test_scene"
    payload["provenance"]["acquired_at"] = "2025-10-01T00:00:00Z"
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, payload)
    payload["provenance"]["boundary_sha256"] = boundary_hash
    _stamp(payload, api.get_planning_areas_path())
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    response = client.get("/api/v1/vegetation-indicators.csv")

    assert response.status_code == 200
    assert response.headers["x-data-source"] == "Sentinel-2 Level-2A"
    assert "valid_pixel_count" in response.text and "scene_id" in response.text
    assert "'=HYPERLINK" in response.text


def test_vegetation_endpoint_rejects_stale_planning_area_version(monkeypatch, tmp_path):
    payload = _payload("0" * 64)
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, payload)
    payload["provenance"]["boundary_sha256"] = boundary_hash
    payload["provenance"]["planning_areas_sha256"] = "c" * 64
    _stamp(payload, api.get_planning_areas_path())
    payload["provenance"]["planning_areas_sha256"] = "c" * 64
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    assert client.get("/api/v1/vegetation-indicators").status_code == 409


def test_vegetation_endpoint_holds_without_planning_area_registration(monkeypatch, tmp_path):
    payload = _payload("0" * 64)
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, payload)
    boundary = api.get_boundary_path()
    sidecar = boundary.with_suffix(boundary.suffix + ".json")
    sidecar.write_text(json.dumps({}), encoding="utf-8")
    payload["provenance"]["boundary_sha256"] = boundary_hash
    payload["provenance"]["boundary_metadata_sha256"] = hashlib.sha256(
        sidecar.read_bytes()
    ).hexdigest()
    payload["provenance"]["planning_areas_metadata_sha256"] = hashlib.sha256(
        sidecar.read_bytes()
    ).hexdigest()
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    assert client.get("/api/v1/vegetation-indicators").status_code == 503


def test_vegetation_endpoint_rejects_stale_boundary_metadata(monkeypatch, tmp_path):
    payload = _payload("0" * 64)
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, payload)
    boundary = api.get_boundary_path()
    sidecar = boundary.with_suffix(boundary.suffix + ".json")
    sidecar.write_text(
        json.dumps({"planning_areas": {"output_sha256": "b" * 64}, "revision": 2}), encoding="utf-8"
    )
    payload["provenance"]["boundary_sha256"] = boundary_hash
    payload["provenance"]["boundary_metadata_sha256"] = "d" * 64
    payload["provenance"]["planning_areas_metadata_sha256"] = hashlib.sha256(
        sidecar.read_bytes()
    ).hexdigest()
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    assert client.get("/api/v1/vegetation-indicators").status_code == 409


def test_vegetation_endpoint_rejects_non_object_boundary_metadata(monkeypatch, tmp_path):
    payload = _payload("0" * 64)
    client, boundary_hash, report_path = _client(monkeypatch, tmp_path, payload)
    boundary = api.get_boundary_path()
    sidecar = boundary.with_suffix(boundary.suffix + ".json")
    sidecar.write_text("[]", encoding="utf-8")
    payload["provenance"]["boundary_sha256"] = boundary_hash
    payload["provenance"]["boundary_metadata_sha256"] = hashlib.sha256(
        sidecar.read_bytes()
    ).hexdigest()
    payload["provenance"]["planning_areas_metadata_sha256"] = hashlib.sha256(
        sidecar.read_bytes()
    ).hexdigest()
    report_path.write_text(json.dumps(payload), encoding="utf-8")

    assert client.get("/api/v1/vegetation-indicators").status_code == 422
