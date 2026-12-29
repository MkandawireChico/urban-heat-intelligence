from __future__ import annotations

import gzip
import hashlib
import json

import pytest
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
                    "osm_reference": "node/amenity-1",
                    "categories": ["amenity"],
                    "tags": {"amenity": "school", "name": "Example School"},
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[35.0, -15.8], [35.001, -15.8], [35.001, -15.801], [35.0, -15.8]]
                    ],
                },
            },
            {
                "type": "Feature",
                "properties": {
                    "osm_reference": "way/road-1",
                    "categories": ["highway"],
                    "tags": {"highway": "primary", "name": "Example Road"},
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[35.0, -15.8], [35.001, -15.801], [35.002, -15.802]],
                },
            },
            {
                "type": "Feature",
                "properties": {
                    "osm_reference": "node/healthcare-1",
                    "categories": ["healthcare"],
                    "tags": {"healthcare": "clinic", "name": "Example Clinic"},
                },
                "geometry": {"type": "Point", "coordinates": [35.003, -15.803]},
            },
            {
                "type": "Feature",
                "properties": {
                    "osm_reference": "way/building-1",
                    "categories": ["building"],
                    "tags": {"building": "yes"},
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[35.004, -15.8], [35.005, -15.8], [35.005, -15.801], [35.004, -15.8]]
                    ],
                },
            },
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
        "results": {
            "output_sha256": digest,
            "features_written": 4,
            "category_feature_counts": {
                "amenity": 1,
                "building": 1,
                "healthcare": 1,
                "highway": 1,
            },
        },
        "limitations": ["OSM completeness is unknown."],
    }
    extract.with_suffix(".geojson.json").write_text(json.dumps(sidecar), encoding="utf-8")
    return extract


def _rewrite_extract_with_sidecar(extract, document):
    raw = json.dumps(document).encode("utf-8")
    extract.write_bytes(raw)
    sidecar_path = extract.with_suffix(extract.suffix + ".json")
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    sidecar["results"]["output_sha256"] = hashlib.sha256(raw).hexdigest()
    sidecar["results"]["features_written"] = len(document["features"])
    category_counts = {}
    for feature in document["features"]:
        properties = feature.get("properties")
        if not isinstance(properties, dict):
            continue
        for category in properties.get("categories", []):
            category_counts[category] = category_counts.get(category, 0) + 1
    sidecar["results"]["category_feature_counts"] = category_counts
    sidecar_path.write_text(json.dumps(sidecar), encoding="utf-8")


def test_osm_geometry_endpoint_returns_extract_with_provenance(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 200
    payload = response.json()
    assert payload["feature_count"] == 3
    assert payload["features"][0]["properties"]["tags"]["amenity"] == "school"
    assert payload["features"][1]["properties"]["tags"]["highway"] == "primary"
    assert payload["features"][2]["properties"]["tags"]["healthcare"] == "clinic"
    assert payload["provenance"]["omitted_building_feature_count"] == 1
    assert payload["provenance"]["attribution"] == "© OpenStreetMap contributors"
    assert payload["status"] == "review_required"


def test_osm_geometry_endpoint_rejects_stale_boundary(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("current boundary", encoding="utf-8")
    extract = _write_extract(tmp_path, "b" * 64)
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 409


def test_osm_geometry_endpoint_rejects_extract_checksum_mismatch(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    extract.write_text(extract.read_text(encoding="utf-8") + " ", encoding="utf-8")
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 422


def test_osm_geometry_endpoint_holds_when_extract_missing(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: tmp_path / "missing.geojson")

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 503


def test_osm_geometry_endpoint_returns_gzip_extract_with_provenance(
    monkeypatch, tmp_path
):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()

    extract = _write_extract(tmp_path, boundary_hash)
    compressed = extract.with_suffix(extract.suffix + ".gz")
    compressed.write_bytes(gzip.compress(extract.read_bytes()))
    expected_sha256 = hashlib.sha256(extract.read_bytes()).hexdigest()
    extract.unlink()

    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: compressed)
    original_gzip_open = gzip.open
    gzip_open_calls = 0

    def count_gzip_open(*args, **kwargs):
        nonlocal gzip_open_calls
        gzip_open_calls += 1
        return original_gzip_open(*args, **kwargs)

    monkeypatch.setattr(api.gzip, "open", count_gzip_open)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 200
    payload = response.json()
    assert payload["feature_count"] == 3
    assert payload["features"][0]["properties"]["tags"]["amenity"] == "school"
    assert payload["features"][1]["properties"]["tags"]["highway"] == "primary"
    assert payload["features"][2]["properties"]["tags"]["healthcare"] == "clinic"
    assert payload["provenance"]["omitted_building_feature_count"] == 1
    assert payload["status"] == "review_required"
    assert payload["provenance"]["osm_extract_sha256"] == expected_sha256
    assert gzip_open_calls == 1


def test_osm_geometry_endpoint_rejects_gzip_checksum_mismatch(
    monkeypatch, tmp_path
):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()

    extract = _write_extract(tmp_path, boundary_hash)
    compressed = extract.with_suffix(extract.suffix + ".gz")
    compressed.write_bytes(gzip.compress(extract.read_bytes() + b" "))
    extract.unlink()

    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: compressed)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 422


@pytest.mark.parametrize("corruption", ["invalid_deflate", "truncated_footer"])
def test_osm_geometry_endpoint_rejects_malformed_gzip(
    monkeypatch, tmp_path, corruption
):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    valid_gzip = gzip.compress(extract.read_bytes())
    compressed = extract.with_suffix(extract.suffix + ".gz")
    if corruption == "invalid_deflate":
        compressed.write_bytes(valid_gzip[:10] + b"\xff\xff\xff\xff" + valid_gzip[-8:])
    else:
        compressed.write_bytes(valid_gzip[:-3])
    extract.unlink()

    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: compressed)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 422


def test_osm_geometry_endpoint_rejects_oversized_decompressed_extract(
    monkeypatch, tmp_path
):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    compressed = extract.with_suffix(extract.suffix + ".gz")
    compressed.write_bytes(gzip.compress(extract.read_bytes()))
    extract.unlink()
    monkeypatch.setattr(api, "_OSM_CONTEXT_MAX_UNCOMPRESSED_BYTES", 16)
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: compressed)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "OSM geometry overlay exceeds the memory-safe payload limit on this runtime; "
        "area-level OSM indicators remain available"
    )


@pytest.mark.parametrize(
    "sidecar",
    [
        [],
        {
            "record_type": "openstreetmap_context_extract",
            "source": [],
            "results": {},
        },
    ],
)
def test_osm_geometry_endpoint_rejects_malformed_sidecar_objects(
    monkeypatch, tmp_path, sidecar
):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    extract.with_suffix(extract.suffix + ".json").write_text(
        json.dumps(sidecar), encoding="utf-8"
    )
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("sidecar_path", "value"),
    [
        (("retrieved_at_utc",), "not-a-timestamp"),
        (("source", "osm_base_timestamp"), ""),
        (("source", "boundary_sha256"), "not-a-sha256"),
        (("results", "features_written"), True),
        (("results", "category_feature_counts"), []),
        (("limitations",), []),
    ],
)
def test_osm_geometry_endpoint_rejects_invalid_required_sidecar_fields(
    monkeypatch, tmp_path, sidecar_path, value
):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    sidecar_path_on_disk = extract.with_suffix(extract.suffix + ".json")
    sidecar = json.loads(sidecar_path_on_disk.read_text(encoding="utf-8"))
    target = sidecar
    for key in sidecar_path[:-1]:
        target = target[key]
    target[sidecar_path[-1]] = value
    sidecar_path_on_disk.write_text(json.dumps(sidecar), encoding="utf-8")
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 422


@pytest.mark.parametrize(
    "mutation",
    [
        "feature_type",
        "properties_type",
        "missing_geometry",
        "unsupported_geometry",
        "short_line",
        "unclosed_polygon",
        "out_of_range",
        "non_finite",
    ],
)
def test_osm_geometry_endpoint_rejects_malformed_geojson_geometry(
    monkeypatch, tmp_path, mutation
):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("boundary", encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    extract = _write_extract(tmp_path, boundary_hash)
    document = json.loads(extract.read_text(encoding="utf-8"))
    feature = document["features"][0]
    if mutation == "feature_type":
        feature["type"] = "NotFeature"
    elif mutation == "properties_type":
        feature["properties"] = []
    elif mutation == "missing_geometry":
        feature["geometry"] = None
    elif mutation == "unsupported_geometry":
        feature["geometry"] = {"type": "CircularString", "coordinates": []}
    elif mutation == "short_line":
        feature["geometry"] = {"type": "LineString", "coordinates": [[35, -15.8]]}
    elif mutation == "unclosed_polygon":
        feature["geometry"]["coordinates"][0] = [
            [35.0, -15.8],
            [35.001, -15.8],
            [35.001, -15.801],
            [35.0, -15.801],
        ]
    elif mutation == "out_of_range":
        feature["geometry"] = {"type": "Point", "coordinates": [181, -15]}
    else:
        feature["geometry"] = {"type": "Point", "coordinates": [float("nan"), -15]}
    _rewrite_extract_with_sidecar(extract, document)

    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_osm_context_extract_path", lambda: extract)

    response = TestClient(api.app).get("/api/v1/osm-context-geometry")

    assert response.status_code == 422
