from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from heatadapt import residential_geography


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _point_feature(name: str, longitude: float, latitude: float) -> dict[str, object]:
    return {
        "type": "Feature",
        "properties": {"name": name},
        "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
    }


def _review_fixture(root: Path) -> tuple[Path, Path, Path, Path]:
    source_dir = root / "source"
    source_dir.mkdir()
    source_path = source_dir / "published_residential_points.geojson"
    source_document = {
        "type": "FeatureCollection",
        "bbox": [34.0, -16.0, 36.0, -15.0],
        "features": [
            _point_feature("Inside", 35.0, -15.7),
            _point_feature("Outside", 35.5, -15.7),
            _point_feature("Boundary edge", 34.9, -15.7),
        ],
    }
    source_path.write_text(json.dumps(source_document), encoding="utf-8")
    manifest = {
        "status": residential_geography.EXPECTED_SOURCE_STATUS,
        "source": {"doi": "10.5281/zenodo.15487740"},
        "files": {
            ".geojson": {
                "filename": source_path.name,
                "sha256": _sha256(source_path),
            }
        },
        "validation": {
            "geojson": {
                "coordinate_reference_system": ("EPSG:4326 (as described by the publication)")
            }
        },
    }
    manifest_path = source_dir / ("blantyre_residential_locations_zenodo_15487740.manifest.json")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    boundary_path = root / "boundary.geojson"
    polygon = {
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
    }
    boundary_path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": polygon,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    boundary_metadata = {
        "status": residential_geography.EXPECTED_BOUNDARY_STATUS,
        "source": {
            "dataset": "World Bank Malawi City Extents",
            "layer": "MWI_BlantyreCity",
            "archive_sha256": "a" * 64,
            "feature_count": 26,
        },
        "processing": {
            "output_crs": "EPSG:4326",
            "feature_count": 1,
            "output_sha256": _sha256(boundary_path),
            "area_km2_equal_area_epsg6933": 12.3,
        },
    }
    boundary_metadata_path = root / "boundary.geojson.json"
    boundary_metadata_path.write_text(
        json.dumps(boundary_metadata),
        encoding="utf-8",
    )
    return source_dir, boundary_path, boundary_metadata_path, source_path


def test_geographic_review_classifies_inside_outside_and_boundary_points(
    tmp_path: Path,
) -> None:
    source_dir, boundary, metadata, source_path = _review_fixture(tmp_path)
    original_source = source_path.read_bytes()
    output_dir = tmp_path / "review"
    report = residential_geography.review_residential_geography(
        source_dir, boundary, metadata, output_dir
    )

    assert report["classification"]["source_point_count"] == 3
    assert report["classification"]["inside_provisional_city_outline"] == 2
    assert report["classification"]["outside_provisional_city_outline"] == 1
    assert report["classification"]["reconciled_total"] == 3
    assert report["status"] == "geographic_review_completed_using_provisional_boundary"
    assert source_path.read_bytes() == original_source

    classified_path = output_dir / "blantyre_residential_locations_boundary_review.geojson"
    classified = json.loads(classified_path.read_text(encoding="utf-8"))
    relations = [
        feature["properties"]["uhi_boundary_relation"] for feature in classified["features"]
    ]
    assert relations == [
        "inside_provisional_city_outline",
        "outside_provisional_city_outline",
        "inside_provisional_city_outline",
    ]
    city_only_path = output_dir / "blantyre_residential_locations_inside_provisional_city.geojson"
    city_only = json.loads(city_only_path.read_text(encoding="utf-8"))
    assert len(city_only["features"]) == 2
    assert "bbox" not in city_only
    assert report["outputs"]["all_points_sha256"] == _sha256(classified_path)
    assert report["outputs"]["inside_points_sha256"] == _sha256(city_only_path)


def test_geographic_review_rejects_boundary_checksum_mismatch(
    tmp_path: Path,
) -> None:
    source_dir, boundary, metadata, _source_path = _review_fixture(tmp_path)
    boundary.write_text(boundary.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="(?i)boundary GeoJSON checksum"):
        residential_geography.review_residential_geography(
            source_dir, boundary, metadata, tmp_path / "review"
        )


def test_geographic_review_rejects_unreviewed_boundary_status(
    tmp_path: Path,
) -> None:
    source_dir, boundary, metadata, _source_path = _review_fixture(tmp_path)
    payload = json.loads(metadata.read_text(encoding="utf-8"))
    payload["status"] = "verified_official_boundary"
    metadata.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="provisional boundary status"):
        residential_geography.review_residential_geography(
            source_dir, boundary, metadata, tmp_path / "review"
        )


def test_geographic_review_protects_existing_outputs(tmp_path: Path) -> None:
    source_dir, boundary, metadata, _source_path = _review_fixture(tmp_path)
    output_dir = tmp_path / "review"
    output_dir.mkdir()
    existing = output_dir / "blantyre_residential_locations_boundary_review.geojson"
    existing.write_text("preserve", encoding="utf-8")
    with pytest.raises(FileExistsError, match="already exist"):
        residential_geography.review_residential_geography(
            source_dir, boundary, metadata, output_dir
        )
    assert existing.read_text(encoding="utf-8") == "preserve"


def test_geographic_review_rejects_wrong_boundary_layer_metadata(
    tmp_path: Path,
) -> None:
    source_dir, boundary, metadata, _source_path = _review_fixture(tmp_path)
    payload = json.loads(metadata.read_text(encoding="utf-8"))
    payload["source"]["layer"] = "another_layer"
    metadata.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="26-polygon World Bank layer"):
        residential_geography.review_residential_geography(
            source_dir, boundary, metadata, tmp_path / "review"
        )
