from __future__ import annotations

import hashlib
import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from heatadapt.scene_quality import assess_landsat_scene_quality


def _scene_sidecar(tmp_path, scene_id, *, fraction=0.8, x_origin=500000):
    raster_path = tmp_path / f"{scene_id}_lst.tif"
    values = np.asarray([[28.0, 29.0], [30.0, 31.0]], dtype="float32")
    with rasterio.open(
        raster_path,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="float32",
        crs="EPSG:32736",
        transform=from_origin(x_origin, 8240000, 30, 30),
        nodata=-9999.0,
    ) as dataset:
        dataset.write(values, 1)
        dataset.update_tags(
            1,
            units="degrees_Celsius",
            quantity="satellite_land_surface_temperature",
            source_scene_id=scene_id,
            acquired_at="2025-10-15T07:40:00Z",
        )
    digest = hashlib.sha256(raster_path.read_bytes()).hexdigest()
    sidecar_path = tmp_path / f"{scene_id}_lst.tif.json"
    sidecar_path.write_text(
        json.dumps(
            {
                "record_type": "landsat_surface_temperature_processing",
                "scene": {
                    "item_id": scene_id,
                    "acquired_at": "2025-10-15T07:40:00Z",
                    "platform": "landsat-8",
                    "processing_level": "L2SP",
                    "cloud_cover_percent": 12.0,
                },
                "output": {
                    "file": raster_path.name,
                    "sha256": digest,
                    "valid_pixel_fraction": fraction,
                },
                "inputs": {
                    key: {"sha256": "a" * 64}
                    for key in ("surface_temperature", "qa_pixel", "qa_radsat", "st_qa")
                },
            }
        ),
        encoding="utf-8",
    )
    return sidecar_path, raster_path


def test_scene_quality_gate_accepts_matching_verified_scene_candidates(tmp_path):
    first, _ = _scene_sidecar(tmp_path, "scene-a")
    second, _ = _scene_sidecar(tmp_path, "scene-b")
    output = tmp_path / "quality.json"

    result = assess_landsat_scene_quality(
        [first, second],
        output,
        minimum_valid_pixel_fraction=0.5,
    )

    assert result["status"] == "candidate_set_ready_for_manual_review"
    assert result["eligible_scene_count"] == 2
    assert result["exact_grid_compatibility"] is True
    assert all(item["status"] == "candidate_for_composite_review" for item in result["scenes"])
    assert json.loads(output.read_text())["record_type"] == "landsat_scene_quality_assessment"


def test_scene_quality_gate_holds_scenes_below_pixel_coverage_threshold(tmp_path):
    first, _ = _scene_sidecar(tmp_path, "scene-a", fraction=0.4)
    second, _ = _scene_sidecar(tmp_path, "scene-b", fraction=0.8)

    result = assess_landsat_scene_quality(
        [first, second],
        tmp_path / "quality.json",
        minimum_valid_pixel_fraction=0.5,
    )

    assert result["eligible_scene_count"] == 1
    rejected = next(item for item in result["scenes"] if item["scene_id"] == "scene-a")
    assert rejected["rejection_reasons"] == ["valid_pixel_fraction_below_threshold"]
    assert result["status"] == "hold_insufficient_eligible_scenes"


def test_scene_quality_gate_detects_output_checksum_mismatch(tmp_path):
    first, raster = _scene_sidecar(tmp_path, "scene-a")
    second, _ = _scene_sidecar(tmp_path, "scene-b")
    raster.write_bytes(b"changed raster bytes")

    result = assess_landsat_scene_quality(
        [first, second],
        tmp_path / "quality.json",
        minimum_valid_pixel_fraction=0.5,
    )

    rejected = next(item for item in result["scenes"] if item["scene_id"] == "scene-a")
    assert "processed_raster_checksum_mismatch" in rejected["rejection_reasons"]


def test_scene_quality_gate_holds_different_raster_grids(tmp_path):
    first, _ = _scene_sidecar(tmp_path, "scene-a")
    second, _ = _scene_sidecar(tmp_path, "scene-b", x_origin=500030)

    result = assess_landsat_scene_quality(
        [first, second],
        tmp_path / "quality.json",
        minimum_valid_pixel_fraction=0.5,
    )

    assert result["status"] == "hold_grid_alignment_required"
    assert result["eligible_scene_count"] == 0
    assert result["candidate_scene_count"] == 2
    assert all(
        "processed_scene_grids_do_not_match" in item["rejection_reasons"]
        for item in result["scenes"]
    )


def test_scene_quality_gate_rejects_invalid_threshold_and_duplicate_inputs(tmp_path):
    first, _ = _scene_sidecar(tmp_path, "scene-a")
    second, _ = _scene_sidecar(tmp_path, "scene-b")
    with pytest.raises(ValueError, match="between 0 and 1"):
        assess_landsat_scene_quality(
            [first, second],
            tmp_path / "quality.json",
            minimum_valid_pixel_fraction=1.5,
        )


def test_scene_quality_gate_rejects_duplicate_scene_ids(tmp_path):
    first, _ = _scene_sidecar(tmp_path, "scene-a")

    result = assess_landsat_scene_quality(
        [first, first],
        tmp_path / "quality.json",
        minimum_valid_pixel_fraction=0.5,
    )

    assert result["eligible_scene_count"] == 1
    duplicate = result["scenes"][1]
    assert "duplicate_scene_id" in duplicate["rejection_reasons"]
