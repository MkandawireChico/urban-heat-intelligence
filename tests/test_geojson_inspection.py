"""Tests for file-aware GeoJSON inspection."""

import hashlib
import json

import pytest

from heatadapt.geojson import inspect_boundary_geojson


def test_inspection_reports_file_hash_and_identifier_completeness(tmp_path) -> None:
    feature = {
        "type": "Feature",
        "id": "ward-01",
        "properties": {"ward_name": "Central"},
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [[34.9, -15.9], [35.0, -15.9], [35.0, -15.8], [34.9, -15.8], [34.9, -15.9]]
            ],
        },
    }
    payload = {"type": "FeatureCollection", "features": [feature, feature]}
    path = tmp_path / "wards.geojson"
    raw = json.dumps(payload).encode("utf-8")
    path.write_bytes(raw)

    result = inspect_boundary_geojson(path)

    assert result.file_size_bytes == len(raw)
    assert result.sha256 == hashlib.sha256(raw).hexdigest()
    assert result.feature_count == 2
    assert result.unique_id_count == 1
    assert result.duplicate_ids == ("ward-01",)
    assert result.missing_id_count == 0
    assert result.missing_name_count == 0


def test_inspection_counts_missing_ids_and_names(tmp_path) -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[34.9, -15.9], [35.0, -15.9], [35.0, -15.8], [34.9, -15.8], [34.9, -15.9]]
                    ],
                },
            }
        ],
    }
    path = tmp_path / "missing-fields.geojson"
    path.write_text(json.dumps(payload), encoding="utf-8")

    result = inspect_boundary_geojson(path)

    assert result.missing_id_count == 1
    assert result.missing_name_count == 1
    assert result.unique_id_count == 0


def test_inspection_rejects_non_object_properties(tmp_path) -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": ["not", "an", "object"],
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[34.9, -15.9], [35.0, -15.9], [35.0, -15.8], [34.9, -15.8], [34.9, -15.9]]
                    ],
                },
            }
        ],
    }
    path = tmp_path / "bad-properties.geojson"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="properties must be an object"):
        inspect_boundary_geojson(path)
