from __future__ import annotations

import hashlib
import json

from fastapi.testclient import TestClient

from heatadapt import api


def _write_extract(tmp_path, boundary_hash: str):
    extract = tmp_path / "osm.geojson"
    document = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "osm_reference": "way/123",
                    "tags": {"building": "yes"},
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[35.0, -15.8], [35.001, -15.8], [35.001, -15.801], [35.0, -15.8]]
                    ],
                },
            }
        ],
    }
    extract.write_text(json.dumps(document), encoding="utf-8")
    digest = hashlib.sha256(extract.read_bytes()).hexdigest()
    sidecar = {
        "record_type": "openstreetmap_context_extract",
        "status": "downloaded_spatially_clipped_pending_source_and_completeness_review",
        "retrieved_at_utc": "2026-12-20T00:00:00+00:00",
        "source": {
            "attribution": "© OpenStreetMap contributors",
            "licence": "Open Database License (ODbL)",
            "boundary_status": "provisional_not_authoritative",
            "boundary_sha256": boundary_hash,
            "osm_base_timestamp": "2026-12-19T00:00:00Z",
        },
        "results": {"output_sha256": digest, "features_written": 1},
        "limitations": ["OSM completeness is unknown."],
    }
    extract.with_suffix(".geojson.json").write_text(json.dumps(sidecar), encoding="utf-8")
    return extract


def test_osm_geometry_endpoint_returns_extract_with_provenance(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 200
    payload = response.json()
    assert payload["feature_count"] == 1
    assert payload["features"][0]["properties"]["tags"]["building"] == "yes"
    assert payload["provenance"]["attribution"] == "© OpenStreetMap contributors"
    assert payload["status"] == "review_required"


def test_osm_geometry_endpoint_rejects_stale_boundary(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("current boundary", encoding="utf-8")
    extract = _write_extract(tmp_path, "b" * 64)
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 409


def test_osm_geometry_endpoint_rejects_extract_checksum_mismatch(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    extract.write_text(extract.read_text(encoding="utf-8") + " ", encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 422


def test_osm_geometry_endpoint_holds_when_extract_missing(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: tmp_path / "missing.geojson")

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 503
