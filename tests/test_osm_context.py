from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from shapely.geometry import box

from heatadapt import osm_context


def _boundary(path: Path) -> Path:
    document = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [34.9, -15.8],
                            [35.2, -15.8],
                            [35.2, -15.5],
                            [34.9, -15.5],
                            [34.9, -15.8],
                        ]
                    ],
                },
            }
        ],
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(path.suffix + ".json").write_text(
        json.dumps(
            {
                "status": ("provisional_for_pipeline_development_and_initial_city_wide_screening"),
                "source": {"layer": "MWI_BlantyreCity", "feature_count": 26},
                "processing": {
                    "output_crs": "EPSG:4326",
                    "feature_count": 1,
                    "output_sha256": digest,
                },
            }
        ),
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
    assert metadata["source"]["batch_count"] == 16
    assert len(metadata["results"]["batches"]) == 16
    assert "35.2000000" in str(captured["query"])
    assert "35.2100000" not in str(captured["query"])
    assert metadata["source"]["query_bbox_padding_degrees"] == 0.0
    assert (tmp_path / "osm.geojson.json").is_file()
    assert not list(tmp_path.glob(".*.osm_batch_*.tmp.json"))


def test_build_osm_query_uses_focused_filters_and_exact_extent() -> None:
    query = osm_context._build_query(
        (-15.8, 34.9, -15.5, 35.2),
        timeout_seconds=120,
    )

    bbox = "-15.8000000,34.9000000,-15.5000000,35.2000000"
    assert bbox in query
    assert "-15.8100000" not in query
    assert "35.2100000" not in query
    assert 'way["building"]' in query
    assert 'way["highway"]' in query
    assert 'amenity"~"^(hospital|clinic|doctors|health_centre|school|college|university)$"' in query
    assert 'node["amenity"~"' in query
    assert 'way["healthcare"]' in query
    assert 'way["leisure"~"^(park|garden|recreation_ground)$"' in query
    assert 'way["landuse"~"^(grass|forest|meadow|reservoir|basin)$"' in query
    assert 'way["natural"~"^(wood|grassland|meadow|water|wetland)$"' in query
    assert 'way["waterway"~"^(river|stream|canal)$"' in query
    assert 'way["amenity"]' not in query
    assert 'node["amenity"]' not in query


def test_build_osm_batch_queries_covers_exact_extent_without_padding() -> None:
    queries = osm_context._build_batch_queries(
        (-15.8, 34.9, -15.5, 35.2),
        timeout_seconds=120,
    )

    assert len(queries) == 16
    joined = "\n".join(queries)
    assert "-15.8000000,34.9000000" in joined
    assert "-15.5000000,35.2000000" in joined
    assert "-15.8100000" not in joined
    assert "35.2100000" not in joined
    assert len(set(queries)) == 16


def test_failed_osm_batch_preserves_outputs_and_cleans_temporary_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    call_count = 0

    def fake_request(endpoint, query, *, timeout_seconds):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise RuntimeError("batch interrupted")
        return _response()

    monkeypatch.setattr(osm_context, "_request_overpass", fake_request)
    boundary = _boundary(tmp_path / "boundary.geojson")
    output = tmp_path / "osm.geojson"
    output.write_text("keep-existing-output", encoding="utf-8")
    metadata = tmp_path / "osm.geojson.json"
    metadata.write_text("keep-existing-metadata", encoding="utf-8")

    with pytest.raises(RuntimeError, match="batch interrupted"):
        osm_context.acquire_osm_context(boundary, output, force=True)

    assert output.read_text(encoding="utf-8") == "keep-existing-output"
    assert metadata.read_text(encoding="utf-8") == "keep-existing-metadata"
    assert not list(tmp_path.glob(".*.osm_batch_*.tmp.json"))


def test_duplicate_elements_across_batches_are_removed() -> None:
    boundary = box(34.9, -15.8, 35.2, -15.5)
    duplicate = {
        "type": "way",
        "id": 11,
        "tags": {"building": "yes"},
        "geometry": [
            {"lon": 34.95, "lat": -15.70},
            {"lon": 35.00, "lat": -15.70},
            {"lon": 35.00, "lat": -15.65},
            {"lon": 34.95, "lat": -15.65},
            {"lon": 34.95, "lat": -15.70},
        ],
    }

    features, _, skipped = osm_context._normalise_elements(
        [duplicate, duplicate],
        boundary,
    )

    assert len(features) == 1
    assert features[0]["id"] == "way/11"
    assert skipped == 0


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
    assert (
        osm_context._element_geometry(
            {
                "type": "node",
                "id": 99,
                "lon": 500,
                "lat": -15.6,
            }
        )
        is None
    )
    assert (
        osm_context._element_geometry(
            {
                "type": "way",
                "id": 100,
                "tags": {"highway": "residential"},
                "geometry": [
                    {"lon": 35.0, "lat": -15.6},
                    {"lon": float("nan"), "lat": -15.7},
                ],
            }
        )
        is None
    )
