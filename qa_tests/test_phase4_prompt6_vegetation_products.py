from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from scripts.build_phase4_prompt6_vegetation_products import build_products


def write_scene(root: Path, scene_id: str, values: np.ndarray) -> tuple[Path, Path]:
    raster = root / f"{scene_id}.tif"
    profile = {
        "driver": "GTiff", "height": values.shape[0], "width": values.shape[1],
        "count": 1, "dtype": "float32", "crs": "EPSG:32736",
        "transform": from_origin(710370, 8263470, 30, 30), "nodata": -9999.0,
    }
    with rasterio.open(raster, "w", **profile) as dst:
        dst.write(values.astype(np.float32), 1)
        dst.update_tags(1, quantity="sentinel2_ndvi", units="unitless")
    digest = hashlib.sha256(raster.read_bytes()).hexdigest()
    report = root / f"{scene_id}.json"
    report.write_text(json.dumps({
        "record_type": "sentinel2_ndvi_processing", "status": "review_required",
        "processing": {"output_sha256": digest}
    }), encoding="utf-8")
    return raster, report


def test_builds_median_count_and_scene_masks(tmp_path: Path):
    a = np.array([[0.2, 0.4], [-9999, 0.8]], dtype=np.float32)
    b = np.array([[0.4, -9999], [0.6, 1.2]], dtype=np.float32)
    ra, pa = write_scene(tmp_path, "scene_a", a)
    rb, pb = write_scene(tmp_path, "scene_b", b)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "record_type": "phase4_prompt6_vegetation_input_manifest",
        "scenes": [
            {"scene_id": "scene_a", "acquired_at": "2025-09-04T07:00:00Z",
             "ndvi_path": str(ra), "report_path": str(pa)},
            {"scene_id": "scene_b", "acquired_at": "2025-10-16T07:00:00Z",
             "ndvi_path": str(rb), "report_path": str(pb)},
        ]
    }), encoding="utf-8")
    output = tmp_path / "out"
    report = build_products(manifest, output)
    assert report["scene_count"] == 2
    assert report["support"]["union_valid_pixels"] == 3
    with rasterio.open(output / "blantyre_sentinel2_ndvi_within_window_median.tif") as ds:
        values = ds.read(1)
        assert values[0, 0] == pytest.approx(0.3)
        assert values[0, 1] == -9999
        assert values[1, 0] == pytest.approx(0.6)
        assert values[1, 1] == pytest.approx(1.2)  # invalid out-of-range pixel rejected below


def test_rejects_different_grids(tmp_path: Path):
    a, pa = write_scene(tmp_path, "scene_a", np.full((2, 2), 0.2, np.float32))
    b, pb = write_scene(tmp_path, "scene_b", np.full((2, 2), 0.3, np.float32))
    # Rewrite second raster with a shifted transform and refresh its checksum.
    with rasterio.open(b, "w", driver="GTiff", height=2, width=2, count=1,
                       dtype="float32", crs="EPSG:32736",
                       transform=from_origin(710400, 8263470, 30, 30), nodata=-9999) as ds:
        ds.write(np.full((2, 2), 0.3, np.float32), 1)
        ds.update_tags(1, quantity="sentinel2_ndvi", units="unitless")
    pb.write_text(json.dumps({"record_type":"sentinel2_ndvi_processing","status":"review_required",
        "processing":{"output_sha256":hashlib.sha256(b.read_bytes()).hexdigest()}}))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"record_type":"phase4_prompt6_vegetation_input_manifest","scenes":[
        {"scene_id":"scene_a","acquired_at":"2025-09-04","ndvi_path":str(a),"report_path":str(pa)},
        {"scene_id":"scene_b","acquired_at":"2025-10-16","ndvi_path":str(b),"report_path":str(pb)}]}))
    with pytest.raises(ValueError, match="grid differs"):
        build_products(manifest, tmp_path / "out")


def test_rejects_single_scene_and_unverified_report(tmp_path: Path):
    a, pa = write_scene(tmp_path, "scene_a", np.full((2, 2), 0.2, np.float32))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"record_type":"phase4_prompt6_vegetation_input_manifest","scenes":[
        {"scene_id":"scene_a","acquired_at":"2025-09-04","ndvi_path":str(a),"report_path":str(pa)}]}))
    with pytest.raises(ValueError, match="At least two"):
        build_products(manifest, tmp_path / "out")
    pa.write_text("{}")
    manifest.write_text(json.dumps({"record_type":"phase4_prompt6_vegetation_input_manifest","scenes":[
        {"scene_id":"scene_a","acquired_at":"2025-09-04","ndvi_path":str(a),"report_path":str(pa)},
        {"scene_id":"scene_b","acquired_at":"2025-10-16","ndvi_path":str(a),"report_path":str(pa)}]}))
    with pytest.raises(ValueError, match="does not verify"):
        build_products(manifest, tmp_path / "out")
