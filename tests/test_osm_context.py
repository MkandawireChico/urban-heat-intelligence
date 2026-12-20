from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from heatadapt import osm_context


def _boundary(path: Path) -> Path:
    document = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [34.9, -15.8],
                    [35.2, -15.8],
                    [35.2, -15.5],
                    [34.9, -15.5],
                    [34.9, -15.8],
                ]],
            },
        }],
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(path.suffix + ".json").write_text(
        json.dumps({
            "status": (
                "provisional_for_pipeline_development_and_initial_city_wide_screening"
            ),
            "source": {"layer": "MWI_BlantyreCity", "feature_count": 26},
            "processing": {
                "output_crs": "EPSG:4326",
                "feature_count": 1,
                "output_sha256": digest,
            },
        }),
        encoding="utf-8",
    )
    return path


def _response() -> dict[str, object]:
    return {
        "osm3s": {"timestamp_osm_base": "2026-12-19T12:00:00Z"},
        "elements": [
            {
                "type": "way",
                "id": 11,
                "tags": {"building": "yes", "name": "Clinic building"},
                "geometry": [
                    {"lon": 34.95, "lat": -15.70},
                    {"lon": 35.00, "lat": -15.70},
                    {"lon": 35.00, "lat": -15.65},
                    {"lon": 34.95, "lat": -15.65},
                    {"lon": 34.95, "lat": -15.70},
                ],
            },
            {
                "type": "way",
                "id": 12,
                "tags": {"highway": "residential"},
                "geometry": [
                    {"lon": 34.85, "lat": -15.70},
                    {"lon": 35.05, "lat": -15.70},
                ],
            },
            {
                "type": "node",
                "id": 13,
                "lon": 35.10,
                "lat": -15.60,
                "tags": {"amenity": "school"},
            },
            {
                "type": "node",
                "id": 14,
                "lon": 35.50,
                "lat": -15.60,
                "tags": {"amenity": "hospital"},
            },
            {
                "type": "relation",
                "id": 15,
                "tags": {"building": "yes"},
            },
        ],
    }


def test_osm_context_clips_features_and_records_provenance(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    captured: dict[str, object] = {}

    def fake_request(endpoint, query, *, timeout_seconds):
        captured["endpoint"] = endpoint
        captured["query"] = query
        captured["timeout"] = timeout_seconds
        return _response()

    monkeypatch.setattr(osm_context, "_request_overpass", fake_request)
    boundary = _boundary(tmp_path / "boundary.geojson")
    output = tmp_path / "osm.geojson"
    metadata = osm_context.acquire_osm_context(boundary, output)

    collection = json.loads(output.read_text(encoding="utf-8"))
    references = {feature["id"] for feature in collection["features"]}
    assert references == {"way/11", "way/12", "node/13"}
    assert metadata["results"]["features_written"] == 3
    assert metadata["results"]["category_feature_counts"] == {
        "amenity": 1,
        "building": 1,
        "highway": 1,
    }
    assert metadata["source"]["osm_base_timestamp"] == "2026-12-19T12:00:00Z"
    assert metadata["source"]["licence"] == "Open Database License (ODbL)"
    assert "35.2100000" in str(captured["query"])
    assert (tmp_path / "osm.geojson.json").is_file()


def test_osm_context_rejects_boundary_checksum_mismatch(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(osm_context, "_request_overpass", lambda *args, **kwargs: _response())
    boundary = _boundary(tmp_path / "boundary.geojson")
    sidecar = boundary.with_suffix(boundary.suffix + ".json")
    document = json.loads(sidecar.read_text(encoding="utf-8"))
    document["processing"]["output_sha256"] = "0" * 64
    sidecar.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match="checksum"):
        osm_context.acquire_osm_context(boundary, tmp_path / "osm.geojson")


def test_osm_context_protects_existing_outputs(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(osm_context, "_request_overpass", lambda *args, **kwargs: _response())
    boundary = _boundary(tmp_path / "boundary.geojson")
    output = tmp_path / "osm.geojson"
    output.write_text("keep", encoding="utf-8")

    with pytest.raises(FileExistsError):
        osm_context.acquire_osm_context(boundary, output)
    assert output.read_text(encoding="utf-8") == "keep"


def test_osm_context_rejects_non_https_endpoint(tmp_path: Path) -> None:
    boundary = _boundary(tmp_path / "boundary.geojson")
    with pytest.raises(ValueError, match="HTTPS"):
        osm_context.acquire_osm_context(
            boundary,
            tmp_path / "osm.geojson",
            endpoint="http://overpass-api.de/api/interpreter",
        )


def test_osm_geometry_rejects_invalid_coordinate_values() -> None:
    assert osm_context._element_geometry({
        "type": "node",
        "id": 99,
        "lon": 500,
        "lat": -15.6,
    }) is None
    assert osm_context._element_geometry({
        "type": "way",
        "id": 100,
        "tags": {"highway": "residential"},
        "geometry": [
            {"lon": 35.0, "lat": -15.6},
            {"lon": float("nan"), "lat": -15.7},
        ],
    }) is None
