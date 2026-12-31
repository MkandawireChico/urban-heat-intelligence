"""Reacquire and audit ESA WorldCover 2021 v200 for provisional Blantyre geometry."""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
import rasterio
from heatadapt.worldcover import CLASS_LEGEND, discover_worldcover_tiles
from heatadapt.worldcover_processing import clip_worldcover_mosaic, compile_worldcover_area_summary, download_worldcover_tiles

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def inspect_raster(path: Path) -> dict[str, Any]:
    import numpy as np
    with rasterio.open(path) as raster:
        if raster.count != 1 or raster.crs is None or raster.crs.to_epsg() != 4326:
            raise ValueError("Clipped WorldCover must be a single-band EPSG:4326 raster")
        if raster.dtypes[0] != "uint8":
            raise ValueError("Clipped WorldCover must preserve uint8 categorical values")
        expected = 1 / 12000
        if abs(raster.res[0] - expected) > 1e-10 or abs(abs(raster.res[1]) - expected) > 1e-10:
            raise ValueError(f"Unexpected native WorldCover pixel size: {raster.res}")
        values = raster.read(1, masked=True)
        observed = sorted(int(value) for value in np.unique(values.compressed()))
        unknown = sorted(set(observed) - set(CLASS_LEGEND))
        if unknown:
            raise ValueError(f"Unsupported class codes in clipped raster: {unknown}")
        valid = int(values.count())
        return {
            "width": raster.width, "height": raster.height,
            "crs": raster.crs.to_string(), "transform": list(raster.transform)[:6],
            "resolution_degrees": list(raster.res), "nodata": raster.nodata,
            "dtype": raster.dtypes[0], "pixel_count": int(values.size),
            "valid_classified_pixel_count": valid,
            "nodata_pixel_count": int(values.size) - valid,
            "valid_classified_pixel_fraction": valid / values.size if values.size else 0,
            "observed_class_codes": observed,
            "class_legend": {str(code): CLASS_LEGEND[code] for code in observed},
        }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--planning-areas", type=Path, required=True)
    parser.add_argument("--area-id-field", default="source_id")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/worldcover"))
    args = parser.parse_args()
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    discovery_path = output / "worldcover_discovery.json"
    tile_dir = output / "tiles"
    clipped_path = output / "blantyre_worldcover_2021_v200.tif"
    summary_path = output / "worldcover_planning_area_summary.json"
    discovery = discover_worldcover_tiles(args.boundary, discovery_path, year=2021)
    if discovery["source"]["tile_count"] != 1:
        raise ValueError(f"Expected one ESA tile for Blantyre, got {discovery['source']['tile_count']}")
    manifest = download_worldcover_tiles(discovery_path, tile_dir)
    manifest_path = tile_dir / "worldcover_download_manifest.json"
    clip_report = clip_worldcover_mosaic(manifest_path, args.boundary, clipped_path)
    summary = compile_worldcover_area_summary(
        clipped_path, clipped_path.with_suffix(".tif.json"), args.planning_areas,
        args.boundary, summary_path, area_id_field=args.area_id_field,
    )
    raster_review = inspect_raster(clipped_path)
    if summary["area_count"] != 26:
        raise ValueError(f"Expected 26 provisional planning areas, got {summary['area_count']}")
    if any(row["unsupported_class_pixel_count"] for row in summary["records"]):
        raise ValueError("Unsupported class codes were found inside planning areas")
    if any(row["valid_pixel_fraction"] != 1 for row in summary["records"]):
        raise ValueError("At least one planning area has incomplete classified-pixel coverage")
    result = {
        "record_type": "phase3_prompt4_worldcover_processing_verification",
        "schema_version": "1.0.0",
        "reviewed_at_utc": datetime.now(UTC).isoformat(),
        "status": "source_and_processing_verified_local_accuracy_not_assessed",
        "source": {
            "provider": "European Space Agency WorldCover",
            "product": "ESA WorldCover 2021 v200",
            "doi": "https://doi.org/10.5281/zenodo.7254221",
            "licence": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
            "attribution": "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium",
            "resolution_m": 10, "class_codes": CLASS_LEGEND,
            "tile_count": len(manifest["tiles"]), "tiles": manifest["tiles"],
        },
        "boundary": {
            "path": str(args.boundary), "sha256": sha256(args.boundary),
            "status": "provisional_2018_world_bank_geometry_not_authoritative",
            "planning_area_count": summary["area_count"],
            "planning_areas_sha256": sha256(args.planning_areas),
        },
        "raster": {**raster_review, "sha256": sha256(clipped_path), "path": str(clipped_path)},
        "summary": {
            "path": str(summary_path), "sha256": sha256(summary_path),
            "valid_coverage_min": min(row["valid_pixel_fraction"] for row in summary["records"]),
            "valid_coverage_max": max(row["valid_pixel_fraction"] for row in summary["records"]),
            "unsupported_class_pixel_count": sum(row["unsupported_class_pixel_count"] for row in summary["records"]),
        },
        "method": {
            "source_grid": "native 10 m geographic WorldCover grid, EPSG:4326",
            "planning_area_inclusion": "pixel centre; all_touched=False",
            "class_area": "geodesic WGS84 pixel area by raster row",
            "missing_values": "NoData excluded from class fractions; never converted to a class",
            "resampling": "No resampling applied to native 10 m categorical source",
        },
        "limitations": [
            "A 100% valid classified-pixel fraction is coverage, not thematic accuracy.",
            "No local reference sample, confusion matrix or field validation exists for Blantyre.",
            "WorldCover 2021 is historical and is not a 2026 land-cover survey.",
            "Class 50 is built-up classification, not a building footprint, condition, occupancy or impervious-surface measurement.",
            "Class 10 tree cover does not measure canopy height, health, shade access or cooling.",
            "The 26 World Bank polygons are provisional planning areas, not confirmed legal wards or the separate 23 NSO 2018 wards.",
            "Class fractions do not establish intervention suitability or heat exposure.",
        ],
    }
    (output / "verification.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"success": True, "tile_count": len(manifest["tiles"]), "area_count": summary["area_count"],
        "valid_coverage_min": result["summary"]["valid_coverage_min"],
        "valid_coverage_max": result["summary"]["valid_coverage_max"],
        "raster_sha256": result["raster"]["sha256"], "status": result["status"]}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
