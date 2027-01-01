from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from scripts.prepare_phase4_prompt6_real_ndvi_inputs import prepare


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_prepare_requires_verified_audit_and_builds_two_scene_manifest(tmp_path: Path) -> None:
    artifact = tmp_path / "sentinel2"
    rows = []
    for date, scene_id in [
        ("2025-09-04", "S2C_MSIL2A_20250904"),
        ("2025-10-16", "S2A_MSIL2A_20251016"),
        ("2025-11-02", "S2A_MSIL2A_20251102"),
        ("2025-11-28", "S2B_MSIL2A_20251128"),
    ]:
        folder = artifact / "ndvi" / date
        folder.mkdir(parents=True)
        raster = folder / "ndvi_blantyre_window.tif"
        with rasterio.open(
            raster, "w", driver="GTiff", width=3, height=2, count=1,
            dtype="float32", crs="EPSG:32736", transform=from_origin(700000, 8200000, 10, 10),
            nodata=-9999.0,
        ) as dst:
            dst.write(np.array([[0.1, 0.2, -9999], [0.3, 0.4, 0.5]], dtype=np.float32), 1)
        eligible = date in ("2025-09-04", "2025-10-16")
        rows.append({
            "date": date, "item_id": scene_id, "acquired_at": date + "T07:00:00Z",
            "routine_comparison_eligible": eligible,
            "all_source_asset_hashes_match_prior_records": True,
            "ndvi_processing_summary_matches_prior": True,
            "planning_area_coverage_review": {"lineage_matches": True},
            "blantyre_clip_sha256": digest(raster),
            "blantyre_aoi": {"valid_aoi_fraction": 0.9},
            "ndvi_output_container_sha256": "a" * 64,
            "ndvi_pixel_array_sha256_little_endian_float32_row_major": "b" * 64,
            "raster": {"crs": "EPSG:32736", "width": 3, "height": 2},
        })
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps({
        "record_type": "phase3_prompt3_sentinel2_native_asset_and_ndvi_audit",
        "decision": {"source_assets_reacquired": True, "all_source_hashes_match_prior_records": True,
                     "all_ndvi_processing_summaries_match_prior_records": True,
                     "all_planning_area_summary_lineage_matches": True},
        "scenes": rows,
    }))
    manifest = prepare(audit, artifact, tmp_path / "prepared")
    assert len(manifest["scenes"]) == 2
    for scene in manifest["scenes"]:
        raster = Path(scene["ndvi_path"])
        report = json.loads(Path(scene["report_path"]).read_text())
        assert digest(raster) == report["processing"]["output_sha256"]
        with rasterio.open(raster) as src:
            assert src.tags(1)["quantity"] == "sentinel2_ndvi"
            assert src.tags(1)["units"] == "unitless"


def test_prepare_rejects_unverified_source_decision(tmp_path: Path) -> None:
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps({
        "record_type": "phase3_prompt3_sentinel2_native_asset_and_ndvi_audit",
        "decision": {"source_assets_reacquired": False},
        "scenes": [],
    }))
    try:
        prepare(audit, tmp_path, tmp_path / "out")
    except ValueError as exc:
        assert "source assets" in str(exc)
    else:
        raise AssertionError("Expected unverified source audit to be rejected")
