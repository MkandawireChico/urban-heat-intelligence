from __future__ import annotations

import hashlib
import json

import pytest

from heatadapt import worldcover


def _boundary(tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[35, -16], [36, -16], [36, -15], [35, -16]]],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    digest = hashlib.sha256(boundary.read_bytes()).hexdigest()
    sidecar = {
        "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
        "processing": {"output_crs": "EPSG:4326", "output_sha256": digest},
    }
    boundary.with_suffix(".geojson.json").write_text(json.dumps(sidecar), encoding="utf-8")
    return boundary


def test_worldcover_discovery_records_tiles_and_licence(monkeypatch, tmp_path):
    boundary = _boundary(tmp_path)
    scene = type(
        "Scene",
        (),
        {
            "item_id": "ESA_WorldCover_10m_2021_v200_S15E033",
            "collection_id": "esa-worldcover",
            "acquired_at": "2021-01-01T00:00:00Z",
            "epsg": 4326,
            "ground_sample_distance_meters": 10,
            "bbox": (33, -18, 36, -15),
            "assets": {"map": "https://example.org/worldcover.tif?token=secret"},
            "asset_metadata": {"map": {"type": "image/tiff"}},
        },
    )()
    monkeypatch.setattr(worldcover, "search_stac_scenes", lambda **kwargs: [scene])
    output = tmp_path / "worldcover.json"

    result = worldcover.discover_worldcover_tiles(boundary, output)

    assert result["source"]["tile_count"] == 1
    assert result["source"]["product_version"] == "v200"
    assert result["source"]["licence"] == "CC BY 4.0"
    assert result["tiles"][0]["map_asset"].startswith(
        "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    )
    assert result["tiles"][0]["tile_code"] == "S15E033"
    assert "secret" not in output.read_text(encoding="utf-8")
    assert result["class_legend"]["50"] == "built_up"


def test_worldcover_discovery_rejects_unsupported_year(tmp_path):
    boundary = _boundary(tmp_path)

    with pytest.raises(ValueError, match="2021 v200 only"):
        worldcover.discover_worldcover_tiles(boundary, tmp_path / "worldcover.json", year=2019)


def test_worldcover_discovery_rejects_boundary_checksum_mismatch(tmp_path):
    boundary = _boundary(tmp_path)
    sidecar_path = boundary.with_suffix(".geojson.json")
    metadata = json.loads(sidecar_path.read_text(encoding="utf-8"))
    metadata["processing"]["output_sha256"] = "0" * 64
    sidecar_path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="checksum"):
        worldcover.discover_worldcover_tiles(boundary, tmp_path / "worldcover.json")
