from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from heatadapt import residential_geography


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _review_fixture(root: Path) -> tuple[Path, Path, Path, Path]:
    source_dir = root / "source"
    source_dir.mkdir()
    source_path = source_dir / "published_residential_points.geojson"
    source_document = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {"name": "Inside"}, "geometry": {"type": "Point", "coordinates": [35.0, -15.7]}},
            {"type": "Feature", "properties": {"name": "Outside"}, "geometry": {"type": "Point", "coordinates": [35.5, -15.7]}},
            {"type": "Feature", "properties": {"name": "Boundary edge"}, "geometry": {"type": "Point", "coordinates": [34.9, -15.7]}},
        ],
    }
    source_path.write_text(json.dumps(source_document), encoding="utf-8")
    manifest = {
        "status": residential_geography.EXPECTED_SOURCE_STATUS,
        "source": {"doi": "10.5281/zenodo.15487740"},
        "files": {".geojson": {"filename": source_path.name, "sha256": _sha256(source_path)}},
        "validation": {"geojson": {"coordinate_reference_system": "EPSG:4326 (as described by the publication)"}},
    }
    (source_dir / "blantyre_residential_locations_zenodo_15487740.manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    boundary_path = root / "boundary.geojson"
    boundary_path.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[34.9, -15.8], [35.2, -15.8], [35.2, -15.5], [34.9, -15.5], [34.9, -15.8]]],
            },
        }],
    }), encoding="utf-8")
    boundary_metadata = {
        "status": residential_geography.EXPECTED_BOUNDARY_STATUS,
        "source": {"dataset": "World Bank Malawi City Extents", "archive_sha256": "a" * 64, "feature_count": 26},
        "processing": {
            "output_crs": "EPSG:4326",
            "output_sha256": _sha256(boundary_path),
            "area_km2_equal_area_epsg6933": 12.3,
        },
    }
    boundary_metadata_path = root / "boundary.geojson.json"
    boundary_metadata_path.write_text(json.dumps(boundary_metadata), encoding="utf-8")
    return source_dir, boundary_path, boundary_metadata_path, source_path


def test_geographic_review_classifies_inside_outside_and_boundary_points(tmp_path: Path) -> None:
    source_dir, boundary, metadata, source_path = _review_fixture(tmp_path)
    original_source = source_path.read_bytes()
    report = residential_geography.review_residential_geography(
        source_dir, boundary, metadata, tmp_path / "review"
    )

    assert report["classification"]["source_point_count"] == 3
    assert report["classification"]["inside_provisional_city_outline"] == 2
    assert report["classification"]["outside_provisional_city_outline"] == 1
    assert report["classification"]["reconciled_total"] == 3
    assert report["status"] == "geographic_review_completed_using_provisional_boundary"
    assert source_path.read_bytes() == original_source

    classified = json.loads(
        (tmp_path / "review" / "blantyre_residential_locations_boundary_review.geojson").read_text()
    )
    relations = [feature["properties"]["uhi_boundary_relation"] for feature in classified["features"]]
    assert relations == [
        "inside_provisional_city_outline",
        "outside_provisional_city_outline",
        "inside_provisional_city_outline",
    ]
    city_only = json.loads(
        (tmp_path / "review" / "blantyre_residential_locations_inside_provisional_city.geojson").read_text()
    )
    assert len(city_only["features"]) == 2


def test_geographic_review_rejects_boundary_checksum_mismatch(tmp_path: Path) -> None:
    source_dir, boundary, metadata, _source_path = _review_fixture(tmp_path)
    boundary.write_text(boundary.read_text() + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="boundary GeoJSON checksum"):
        residential_geography.review_residential_geography(
            source_dir, boundary, metadata, tmp_path / "review"
        )


def test_geographic_review_rejects_unreviewed_boundary_status(tmp_path: Path) -> None:
    source_dir, boundary, metadata, _source_path = _review_fixture(tmp_path)
    payload = json.loads(metadata.read_text())
    payload["status"] = "verified_official_boundary"
    metadata.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="provisional boundary status"):
        residential_geography.review_residential_geography(
            source_dir, boundary, metadata, tmp_path / "review"
        )


def test_geographic_review_protects_existing_outputs(tmp_path: Path) -> None:
    source_dir, boundary, metadata, _source_path = _review_fixture(tmp_path)
    output = tmp_path / "review"
    output.mkdir()
    existing = output / "blantyre_residential_locations_boundary_review.geojson"
    existing.write_text("preserve", encoding="utf-8")
    with pytest.raises(FileExistsError, match="already exist"):
        residential_geography.review_residential_geography(source_dir, boundary, metadata, output)
    assert existing.read_text(encoding="utf-8") == "preserve"
