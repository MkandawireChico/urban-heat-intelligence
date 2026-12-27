from __future__ import annotations

import hashlib
import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from heatadapt.landsat_composite import build_reviewed_landsat_composite


def _raster(path, values, scene_id):
    array = np.asarray(values, dtype="float32")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype="float32",
        crs="EPSG:32736",
        transform=from_origin(500000, 8240000, 30, 30),
        nodata=-9999.0,
    ) as dataset:
        dataset.write(array, 1)
        dataset.update_tags(
            1,
            units="degrees_Celsius",
            quantity="satellite_land_surface_temperature",
            source_scene_id=scene_id,
            acquired_at="2025-10-15T07:40:00Z",
        )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _quality_report(tmp_path, *, second_origin=500000):
    first = tmp_path / "scene-a.tif"
    second = tmp_path / "scene-b.tif"
    first_hash = _raster(first, [[20, 30], [-9999, 40]], "scene-a")
    if second_origin == 500000:
        second_hash = _raster(second, [[22, 28], [35, -9999]], "scene-b")
    else:
        with rasterio.open(
            second,
            "w",
            driver="GTiff",
            width=2,
            height=2,
            count=1,
            dtype="float32",
            crs="EPSG:32736",
            transform=from_origin(second_origin, 8240000, 30, 30),
            nodata=-9999.0,
        ) as dataset:
            dataset.write(np.asarray([[22, 28], [35, -9999]], dtype="float32"), 1)
            dataset.update_tags(
                1,
                units="degrees_Celsius",
                quantity="satellite_land_surface_temperature",
                source_scene_id="scene-b",
                acquired_at="2025-11-15T07:40:00Z",
            )
        second_hash = hashlib.sha256(second.read_bytes()).hexdigest()
    report = tmp_path / "quality.json"
    report.write_text(
        json.dumps(
            {
                "record_type": "landsat_scene_quality_assessment",
                "status": "candidate_set_ready_for_manual_review",
                "exact_grid_compatibility": second_origin == 500000,
                "eligible_scene_count": 2,
                "scenes": [
                    {
                        "scene_id": "scene-a",
                        "status": "candidate_for_composite_review",
                        "rejection_reasons": [],
                        "processed_raster": str(first.resolve()),
                        "processed_raster_sha256": first_hash,
                        "acquired_at": "2025-10-15T07:40:00Z",
                        "platform": "landsat-8",
                        "scene_cloud_cover_percent": 10.0,
                        "valid_pixel_fraction": 0.8,
                    },
                    {
                        "scene_id": "scene-b",
                        "status": "candidate_for_composite_review",
                        "rejection_reasons": [],
                        "processed_raster": str(second.resolve()),
                        "processed_raster_sha256": second_hash,
                        "acquired_at": "2025-11-15T07:40:00Z",
                        "platform": "landsat-9",
                        "scene_cloud_cover_percent": 12.0,
                        "valid_pixel_fraction": 0.8,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    return report, first, second


def test_composite_requires_explicit_manual_review_confirmation(tmp_path):
    quality, _, _ = _quality_report(tmp_path)
    with pytest.raises(ValueError, match="Manual review confirmation is required"):
        build_reviewed_landsat_composite(
            quality,
            tmp_path / "median.tif",
            tmp_path / "count.tif",
            tmp_path / "composite.json",
            minimum_observations=1,
            manual_review_confirmed=False,
        )


def test_composite_builds_median_and_observation_count_after_review(tmp_path):
    quality, _, _ = _quality_report(tmp_path)

    report = build_reviewed_landsat_composite(
        quality,
        tmp_path / "median.tif",
        tmp_path / "count.tif",
        tmp_path / "composite.json",
        minimum_observations=2,
        manual_review_confirmed=True,
    )

    with rasterio.open(tmp_path / "median.tif") as dataset:
        values = dataset.read(1, masked=True)
        assert values[0, 0] == pytest.approx(21.0)
        assert values[0, 1] == pytest.approx(29.0)
        assert np.ma.getmaskarray(values).tolist() == [[False, False], [True, True]]
        assert dataset.tags(1)["statistic"] == "per_pixel_median"
    with rasterio.open(tmp_path / "count.tif") as dataset:
        assert dataset.read(1).tolist() == [[2, 2], [1, 1]]

    assert report["status"] == "review_required"
    assert report["input_scene_count"] == 2
    assert report["composite"]["valid_pixels"] == 2
    assert report["manual_review_confirmed"] is True
    assert json.loads((tmp_path / "composite.json").read_text())["quality_report_sha256"]


def test_composite_rejects_quality_report_on_hold(tmp_path):
    quality, _, _ = _quality_report(tmp_path)
    document = json.loads(quality.read_text())
    document["status"] = "hold_grid_alignment_required"
    quality.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match="not ready for manual review"):
        build_reviewed_landsat_composite(
            quality,
            tmp_path / "median.tif",
            tmp_path / "count.tif",
            tmp_path / "composite.json",
            minimum_observations=1,
            manual_review_confirmed=True,
        )


def test_composite_rejects_changed_raster_bytes(tmp_path):
    quality, first, _ = _quality_report(tmp_path)
    first.write_bytes(b"changed")

    with pytest.raises(ValueError, match="checksum mismatch"):
        build_reviewed_landsat_composite(
            quality,
            tmp_path / "median.tif",
            tmp_path / "count.tif",
            tmp_path / "composite.json",
            minimum_observations=1,
            manual_review_confirmed=True,
        )


def test_composite_rejects_quality_report_with_incompatible_grids(tmp_path):
    quality, _, _ = _quality_report(tmp_path, second_origin=500030)
    document = json.loads(quality.read_text())
    document["exact_grid_compatibility"] = False
    quality.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match="exact grid compatibility"):
        build_reviewed_landsat_composite(
            quality,
            tmp_path / "median.tif",
            tmp_path / "count.tif",
            tmp_path / "composite.json",
            minimum_observations=1,
            manual_review_confirmed=True,
        )
