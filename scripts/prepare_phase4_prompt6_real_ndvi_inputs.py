#!/usr/bin/env python3
"""Prepare checksum-verified Blantyre Sentinel-2 NDVI clips for Prompt 6."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import rasterio

ROUTINE_DATES = ("2025-09-04", "2025-10-16")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare(audit_path: Path, artifact_root: Path, output_dir: Path) -> dict[str, Any]:
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    if audit.get("record_type") != "phase3_prompt3_sentinel2_native_asset_and_ndvi_audit":
        raise ValueError("Unexpected Sentinel-2 audit record type")
    decision = audit.get("decision", {})
    if not decision.get("source_assets_reacquired") or not decision.get("all_source_hashes_match_prior_records"):
        raise ValueError("Sentinel-2 source assets have not passed checksum verification")
    if not decision.get("all_ndvi_processing_summaries_match_prior_records"):
        raise ValueError("Full-scene NDVI processing summaries have not passed verification")
    if not decision.get("all_planning_area_summary_lineage_matches"):
        raise ValueError("Planning-area lineage checks have not passed")

    by_date = {row.get("date"): row for row in audit.get("scenes", [])}
    output_dir.mkdir(parents=True, exist_ok=True)
    scenes = []
    for acquired in ROUTINE_DATES:
        row = by_date.get(acquired)
        if not isinstance(row, dict) or row.get("routine_comparison_eligible") is not True:
            raise ValueError(f"Routine NDVI scene is missing or ineligible: {acquired}")
        if not row.get("all_source_asset_hashes_match_prior_records"):
            raise ValueError(f"Source asset checksum mismatch: {acquired}")
        if not row.get("ndvi_processing_summary_matches_prior"):
            raise ValueError(f"NDVI processing summary mismatch: {acquired}")
        if not row.get("planning_area_coverage_review", {}).get("lineage_matches"):
            raise ValueError(f"Planning-area lineage mismatch: {acquired}")

        source = artifact_root / "ndvi" / acquired / "ndvi_blantyre_window.tif"
        if not source.is_file() or sha256(source) != row.get("blantyre_clip_sha256"):
            raise ValueError(f"AOI clip checksum mismatch: {acquired}")
        scene_id = row.get("item_id")
        if not isinstance(scene_id, str) or not scene_id:
            raise ValueError(f"Missing Sentinel-2 scene ID: {acquired}")

        target = output_dir / f"ndvi_{acquired}.tif"
        report_path = target.with_suffix(target.suffix + ".json")
        if target.exists():
            target.unlink()
        with rasterio.open(source) as src:
            if src.count != 1 or src.crs is None or src.nodata is None:
                raise ValueError(f"AOI clip lacks required raster metadata: {acquired}")
            if src.crs.to_string() != "EPSG:32736":
                raise ValueError(f"Unexpected Sentinel-2 clip CRS: {src.crs}")
            profile = src.profile.copy()
            with rasterio.open(target, "w", **profile) as dst:
                for _, window in src.block_windows(1):
                    dst.write(src.read(1, window=window), 1, window=window)
                dst.update_tags(1, quantity="sentinel2_ndvi", units="unitless",
                                scene_id=scene_id, acquired_at=row["acquired_at"])
        output_hash = sha256(target)
        report = {
            "record_type": "sentinel2_ndvi_processing",
            "status": "review_required",
            "scene_id": scene_id,
            "acquired_at": row["acquired_at"],
            "processing": {
                "output_sha256": output_hash,
                "upstream_full_scene_output_sha256": row["ndvi_output_container_sha256"],
                "upstream_full_scene_pixel_array_sha256": row["ndvi_pixel_array_sha256_little_endian_float32_row_major"],
                "source_asset_checksums_verified": True,
                "ndvi_processing_summary_verified": True,
                "planning_area_lineage_verified": True,
                "aoi_clip_sha256_verified": True,
                "aoi_valid_fraction": row["blantyre_aoi"]["valid_aoi_fraction"],
                "routine_comparison_eligible": True,
            },
            "raster": row["raster"],
            "limitations": [
                "This is a Blantyre boundary-masked window extracted from a verified full Sentinel-2 scene.",
                "The source scene and output retain review_required status; checksum verification is not analytical acceptance.",
                "NDVI measures spectral greenness, not canopy, shade, biomass, cooling, air temperature or heat risk.",
            ],
        }
        report_path.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
        scenes.append({
            "scene_id": scene_id,
            "acquired_at": row["acquired_at"],
            "ndvi_path": str(target),
            "report_path": str(report_path),
            "output_sha256": output_hash,
            "aoi_valid_fraction": row["blantyre_aoi"]["valid_aoi_fraction"],
        })

    manifest = {
        "record_type": "phase4_prompt6_vegetation_input_manifest",
        "study_area": "Blantyre, Malawi",
        "source_audit": str(audit_path),
        "source_audit_sha256": sha256(audit_path),
        "scene_selection_rule": "Only the 2025-09-04 and 2025-10-16 scenes previously marked routine_comparison_eligible; November scenes excluded.",
        "scenes": scenes,
    }
    manifest_path = output_dir / "phase4_prompt6_vegetation_input_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", required=True, type=Path)
    parser.add_argument("--artifact-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    result = prepare(args.audit, args.artifact_root, args.output_dir)
    print(json.dumps({"success": True, "scene_count": len(result["scenes"]),
                      "manifest": str(args.output_dir / "phase4_prompt6_vegetation_input_manifest.json")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
