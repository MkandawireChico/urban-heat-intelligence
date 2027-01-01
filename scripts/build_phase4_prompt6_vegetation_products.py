#!/usr/bin/env python3
"""Build quality-preserving multi-scene NDVI support products.

This tool produces a within-window median NDVI summary only when supplied
single-scene NDVI rasters share an identical grid and verified processing
reports. It does not infer seasonal change or thermal conditions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import rasterio


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_products(manifest_path: Path, output_dir: Path, *, force: bool = False) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    scenes = manifest.get("scenes")
    if not isinstance(scenes, list) or len(scenes) < 2:
        raise ValueError("At least two verified single-scene NDVI inputs are required")
    if manifest.get("record_type") != "phase4_prompt6_vegetation_input_manifest":
        raise ValueError("Unexpected vegetation input manifest record_type")

    loaded: list[tuple[dict[str, Any], np.ndarray, np.ndarray, dict[str, Any]]] = []
    reference: dict[str, Any] | None = None
    identifiers: set[str] = set()
    dates: list[date] = []
    for item in scenes:
        if not isinstance(item, dict):
            raise ValueError("Each scene entry must be an object")
        scene_id, acquired = item.get("scene_id"), item.get("acquired_at")
        if not isinstance(scene_id, str) or not scene_id or scene_id in identifiers:
            raise ValueError("Scene IDs must be non-empty and unique")
        identifiers.add(scene_id)
        acquired_date = date.fromisoformat(str(acquired)[:10])
        dates.append(acquired_date)
        raster_path, report_path = Path(item["ndvi_path"]), Path(item["report_path"])
        if not raster_path.is_file() or not report_path.is_file():
            raise FileNotFoundError(f"Missing raster or processing report for {scene_id}")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        raster_hash = sha256(raster_path)
        if (
            report.get("record_type") != "sentinel2_ndvi_processing"
            or report.get("status") != "review_required"
            or report.get("processing", {}).get("output_sha256") != raster_hash
        ):
            raise ValueError(f"NDVI report does not verify raster for {scene_id}")
        with rasterio.open(raster_path) as src:
            tags = src.tags(1)
            if src.count != 1 or src.crs is None or src.nodata is None:
                raise ValueError(f"NDVI raster lacks single-band CRS or NoData: {scene_id}")
            if tags.get("quantity") != "sentinel2_ndvi" or tags.get("units") != "unitless":
                raise ValueError(f"Raster is not tagged as unitless Sentinel-2 NDVI: {scene_id}")
            grid = {
                "crs": src.crs.to_string(),
                "transform": list(src.transform)[:6],
                "width": src.width,
                "height": src.height,
                "nodata": src.nodata,
            }
            if reference is None:
                reference = grid
            elif grid != reference:
                raise ValueError(f"Scene grid differs from reference grid: {scene_id}")
            values = src.read(1).astype(np.float32)
            valid = (src.read_masks(1) > 0) & np.isfinite(values) & (values != src.nodata)
            if np.any(valid & ((values < -1.0) | (values > 1.0))):
                raise ValueError(f"NDVI values outside [-1, 1] for {scene_id}")
            loaded.append((item, values, valid, {"sha256": raster_hash, **grid}))

    assert reference is not None
    output_dir.mkdir(parents=True, exist_ok=True)
    median_path = output_dir / "blantyre_sentinel2_ndvi_within_window_median.tif"
    count_path = output_dir / "blantyre_sentinel2_ndvi_valid_observation_count.tif"
    report_path = output_dir / "phase4_prompt6_vegetation_products.json"
    paths = [median_path, count_path, report_path]
    paths.extend(output_dir / f"ndvi_valid_mask_{item[0]['scene_id']}.tif" for item in loaded)
    if not force and any(path.exists() for path in paths):
        raise FileExistsError("One or more output products exist; pass --force to replace")

    stack = np.stack([np.where(valid, values, np.nan) for _, values, valid, _ in loaded])
    count = np.sum(np.isfinite(stack), axis=0).astype(np.uint16)
    with np.errstate(all="ignore"):
        median = np.nanmedian(stack, axis=0).astype(np.float32)
    median[count == 0] = -9999.0

    with rasterio.open(loaded[0][0]["ndvi_path"]) as src:
        profile = src.profile.copy()
    # Source rasters may carry tiny or incompatible tile dimensions. Do not
    # inherit their block layout into outputs; striped GeoTIFFs work for both
    # small test fixtures and full-resolution production rasters.
    profile.pop("blockxsize", None)
    profile.pop("blockysize", None)
    profile.update(driver="GTiff", count=1, compress="deflate", tiled=False, BIGTIFF="IF_SAFER")
    profile.update(dtype="float32", nodata=-9999.0)
    with rasterio.open(median_path, "w", **profile) as dst:
        dst.write(median, 1)
        dst.update_tags(1, quantity="sentinel2_ndvi", units="unitless",
                        method="per-pixel median of supplied valid single-scene NDVI")
    profile.update(dtype="uint16", nodata=0)
    with rasterio.open(count_path, "w", **profile) as dst:
        dst.write(count, 1)
        dst.update_tags(1, quantity="valid_observation_count", units="scenes")
    scene_summaries = []
    for item, values, valid, metadata in loaded:
        mask_path = output_dir / f"ndvi_valid_mask_{item['scene_id']}.tif"
        mask_profile = profile.copy()
        mask_profile.update(dtype="uint8", nodata=0)
        with rasterio.open(mask_path, "w", **mask_profile) as dst:
            dst.write(valid.astype(np.uint8), 1)
            dst.update_tags(1, quantity="ndvi_valid_pixel_mask", units="boolean",
                            scene_id=item["scene_id"])
        scene_summaries.append({
            "scene_id": item["scene_id"],
            "acquired_at": item["acquired_at"],
            "valid_pixels": int(valid.sum()),
            "grid_pixels": int(valid.size),
            "valid_fraction_of_raster_grid": float(valid.mean()),
            "ndvi_mean": float(values[valid].mean()) if valid.any() else None,
            "ndvi_median": float(np.median(values[valid])) if valid.any() else None,
            "source_sha256": metadata["sha256"],
            "valid_mask": mask_path.name,
        })

    valid_union = int((count > 0).sum())
    total = int(count.size)
    summary: dict[str, Any] = {
        "record_type": "phase4_prompt6_vegetation_products",
        "status": "review_required",
        "study_area": "Blantyre, Malawi",
        "scene_count": len(loaded),
        "date_range": {"start": min(dates).isoformat(), "end": max(dates).isoformat()},
        "grid": reference,
        "support": {
            "union_valid_pixels": valid_union,
            "grid_pixels": total,
            "union_valid_fraction_of_raster_grid": valid_union / total,
            "pixels_with_two_or_more_observations": int((count >= 2).sum()),
        },
        "products": {
            "within_window_median_ndvi": median_path.name,
            "valid_observation_count": count_path.name,
            "scene_valid_masks": [row["valid_mask"] for row in scene_summaries],
        },
        "scenes": scene_summaries,
        "interpretation": "Spectral vegetation greenness summary within the supplied acquisition window.",
        "limitations": [
            "This is not a seasonal comparison, trend or annual baseline.",
            "NDVI is not canopy cover, tree species, biomass, shade or measured cooling.",
            "A raster-grid support fraction is not a study-boundary or planning-area fraction unless the supplied raster is clipped to that exact boundary.",
            "Input scenes retain review_required status; aggregation does not remove source review requirements.",
            "No thermal composite is produced or implied.",
        ],
    }
    report_path.write_text(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
                           encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    result = build_products(args.manifest, args.output_dir, force=args.force)
    print(json.dumps({"success": True, "status": result["status"],
                      "scene_count": result["scene_count"],
                      "union_valid_pixels": result["support"]["union_valid_pixels"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
