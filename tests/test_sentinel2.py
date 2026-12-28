from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from heatadapt import sentinel2
from heatadapt.stac import SceneRecord


def _boundary(path: Path) -> Path:
    path.write_text(
        json.dumps(
            {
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
        ),
        encoding="utf-8",
    )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(path.suffix + ".json").write_text(
        json.dumps(
            {
                "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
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


def test_sentinel2_discovery_records_scene_metadata_and_redacts_asset_queries(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    captured: dict[str, object] = {}

    def fake_search(**kwargs):
        captured.update(kwargs)
        return [
            SceneRecord(
                item_id="S2A_TEST",
                collection_id="sentinel-2-l2a",
                acquired_at="2025-10-15T08:12:00Z",
                cloud_cover_percent=7.5,
                platform="sentinel-2a",
                instruments=("msi",),
                assets={
                    "B04": "https://example.test/B04.jp2?token=secret",
                    "B08": "https://example.test/B08.jp2?token=secret",
                    "SCL": "https://example.test/SCL.jp2",
                },
                geometry={"type": "Polygon", "coordinates": []},
                processing_level="L2A",
                epsg=32736,
                ground_sample_distance_meters=10,
            )
        ]

    monkeypatch.setattr(sentinel2, "search_stac_scenes", fake_search)
    boundary = _boundary(tmp_path / "boundary.geojson")
    output = tmp_path / "sentinel2.json"
    result = sentinel2.discover_sentinel2_scenes(
        boundary,
        output,
        start_date="2025-09-01",
        end_date="2025-11-30",
    )

    scene = result["scenes"][0]
    assert result["source"]["collection"] == "sentinel-2-l2a"
    assert scene["ndvi_asset_pair_available"] is True
    assert scene["assets"]["B04"] == "https://example.test/B04.jp2"
    assert "token" not in scene["assets"]["B04"]
    assert captured["collection_ids"] == ["sentinel-2-l2a"]
    assert output.is_file()


def test_sentinel2_discovery_marks_missing_ndvi_assets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        sentinel2,
        "search_stac_scenes",
        lambda **kwargs: [
            SceneRecord(
                item_id="S2B_NO_RED",
                collection_id="sentinel-2-l2a",
                acquired_at="2025-10-15T08:12:00Z",
                cloud_cover_percent=12,
                platform="sentinel-2b",
                instruments=("msi",),
                assets={"B08": "https://example.test/B08.jp2"},
                geometry=None,
            )
        ],
    )
    result = sentinel2.discover_sentinel2_scenes(
        _boundary(tmp_path / "boundary.geojson"),
        tmp_path / "sentinel2.json",
        start_date="2025-09-01",
        end_date="2025-11-30",
    )
    assert result["scenes"][0]["ndvi_asset_pair_available"] is False
    assert result["scenes"][0]["missing_ndvi_assets"] == ["B04"]


def test_sentinel2_discovery_rejects_multi_feature_boundary(tmp_path: Path) -> None:
    boundary = _boundary(tmp_path / "boundary.geojson")
    document = json.loads(boundary.read_text(encoding="utf-8"))
    document["features"].append(document["features"][0])
    boundary.write_text(json.dumps(document), encoding="utf-8")
    sidecar_path = boundary.with_suffix(boundary.suffix + ".json")
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    sidecar["processing"]["output_sha256"] = hashlib.sha256(
        boundary.read_bytes()
    ).hexdigest()
    sidecar_path.write_text(json.dumps(sidecar), encoding="utf-8")
    with pytest.raises(ValueError, match="one dissolved"):
        sentinel2.discover_sentinel2_scenes(
            boundary,
            tmp_path / "sentinel2.json",
            start_date="2025-09-01",
            end_date="2025-11-30",
        )


def test_sentinel2_discovery_rejects_boundary_sidecar_checksum_mismatch(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(sentinel2, "search_stac_scenes", lambda **kwargs: [])
    boundary = _boundary(tmp_path / "boundary.geojson")
    sidecar = boundary.with_suffix(boundary.suffix + ".json")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["processing"]["output_sha256"] = "0" * 64
    sidecar.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="checksum"):
        sentinel2.discover_sentinel2_scenes(
            boundary,
            tmp_path / "sentinel2.json",
            start_date="2025-09-01",
            end_date="2025-11-30",
        )
