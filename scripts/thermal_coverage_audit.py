"""Diagnose Landsat scene support inside the Blantyre study boundary.

This report separates ST_B10 source-data support from the post-QA LST mask.
It does not approve a composite or alter analytical coverage thresholds.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window
from shapely.geometry import mapping, shape
from shapely.ops import transform as transform_geometry

from heatadapt.analysis_grid import create_analysis_grid


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fraction(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def reproject_valid_mask(path: Path, grid_path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    with rasterio.open(path) as source, rasterio.open(grid_path) as grid:
        if source.crs is None or grid.crs is None:
            raise ValueError(f"Raster CRS is missing: {path}")
        source_mask = (source.read_masks(1) > 0).astype(np.uint8)
        valid_rows = np.flatnonzero(source_mask.any(axis=1))
        valid_columns = np.flatnonzero(source_mask.any(axis=0))
        source_valid_pixels = int(source_mask.sum())
        source_valid_bounds = None
        if source_valid_pixels:
            source_valid_window = Window(
                int(valid_columns[0]),
                int(valid_rows[0]),
                int(valid_columns[-1] - valid_columns[0] + 1),
                int(valid_rows[-1] - valid_rows[0] + 1),
            )
            source_valid_bounds = list(source.window_bounds(source_valid_window))
        destination = np.zeros((grid.height, grid.width), dtype=np.uint8)
        reproject(
            source=source_mask,
            destination=destination,
            src_transform=source.transform,
            src_crs=source.crs,
            src_nodata=0,
            dst_transform=grid.transform,
            dst_crs=grid.crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
        )
        metadata = {
            "path": str(path),
            "sha256": sha256(path),
            "crs": source.crs.to_string(),
            "width": source.width,
            "height": source.height,
            "transform": list(source.transform)[:6],
            "bounds": list(source.bounds),
            "dtype": source.dtypes[0],
            "nodata": source.nodata,
            "source_valid_pixels_total": source_valid_pixels,
            "source_valid_pixel_fraction": fraction(source_valid_pixels, source.width * source.height),
            "source_valid_pixel_bounds": source_valid_bounds,
        }
    return destination.astype(bool), metadata


DEFAULT_TARGET_CRS = "EPSG:32736"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", required=True, type=Path)
    parser.add_argument("--pipeline-run", required=True, type=Path)
    parser.add_argument("--scene-root", required=True, type=Path)
    parser.add_argument("--study-boundary", required=True, type=Path)
    parser.add_argument("--planning-areas", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--target-crs", default=DEFAULT_TARGET_CRS)
    parser.add_argument("--resolution-m", type=float, default=30.0)
    args = parser.parse_args()

    for path in (
        args.selection,
        args.pipeline_run,
        args.study_boundary,
        args.planning_areas,
    ):
        if not path.is_file():
            parser.error(f"Required input does not exist: {path}")

    selection = json.loads(args.selection.read_text(encoding="utf-8"))
    run = json.loads(args.pipeline_run.read_text(encoding="utf-8"))
    if selection.get("record_type") != "landsat_scene_selection":
        parser.error("Selection input is not a Landsat scene-selection report")
    if run.get("record_type") != "landsat_selected_scene_pipeline_run":
        parser.error("Pipeline input is not a Landsat pipeline run report")

    selected = {
        item["item_id"]: item
        for item in selection.get("selected_scenes", [])
        if isinstance(item, dict) and isinstance(item.get("item_id"), str)
    }
    processed = [
        item for item in run.get("scene_results", [])
        if isinstance(item, dict) and item.get("status") == "processed"
    ]
    if len(processed) < 2:
        parser.error("At least two processed scenes are required for union/common diagnostics")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    grid_path = args.output_dir / "blantyre_30m_diagnostic_grid.tif"
    grid_report = create_analysis_grid(
        args.study_boundary,
        grid_path,
        target_crs=args.target_crs,
        resolution_m=args.resolution_m,
        origin_x=0.0,
        origin_y=0.0,
        force=True,
    )

    study = gpd.read_file(args.study_boundary)
    areas = gpd.read_file(args.planning_areas)
    if study.empty or study.crs is None or areas.empty or areas.crs is None:
        parser.error("Study boundary and planning areas must be non-empty with declared CRS")
    if len(areas) != 26:
        parser.error(f"Expected 26 provisional planning areas; found {len(areas)}")

    with rasterio.open(grid_path) as grid:
        target_crs = grid.crs
        transform = grid.transform
        shape_ = (grid.height, grid.width)
        target_grid = {
            "crs": grid.crs.to_string(),
            "width": grid.width,
            "height": grid.height,
            "transform": list(grid.transform)[:6],
            "resolution_m": args.resolution_m,
        }

    study = study.to_crs(target_crs)
    areas = areas.to_crs(target_crs)
    study_geometry = study.geometry.union_all()
    study_mask = geometry_mask(
        [mapping(study_geometry)],
        out_shape=shape_,
        transform=transform,
        invert=True,
        all_touched=False,
    )
    study_pixel_count = int(study_mask.sum())
    if study_pixel_count == 0:
        parser.error("Study boundary contains no cell centres on the diagnostic grid")

    area_masks: list[tuple[str, str, np.ndarray]] = []
    for index, row in areas.iterrows():
        geometry = row.geometry
        identifier = str(row.get("ID_", ""))
        if not identifier:
            parser.error(f"Planning area at row {index} has no ID_")
        name = str(row.get("NAME1_", row.get("NAME2_", identifier)))
        mask = geometry_mask(
            [mapping(geometry)],
            out_shape=shape_,
            transform=transform,
            invert=True,
            all_touched=False,
        )
        area_masks.append((identifier, name, mask & study_mask))

    transformer = Transformer.from_crs("EPSG:4326", target_crs, always_xy=True)
    scene_rows: list[dict[str, Any]] = []
    raw_masks: list[np.ndarray] = []
    processed_masks: list[np.ndarray] = []
    footprint_masks: list[np.ndarray] = []
    scene_metadata: list[dict[str, Any]] = []

    for result in processed:
        scene_id = str(result["scene_id"])
        scene = selected.get(scene_id)
        if scene is None or not isinstance(scene.get("geometry"), dict):
            raise ValueError(f"Selected scene geometry is missing for {scene_id}")
        geometry = transform_geometry(transformer.transform, shape(scene["geometry"]))
        footprint_mask = geometry_mask(
            [mapping(geometry)],
            out_shape=shape_,
            transform=transform,
            invert=True,
            all_touched=False,
        )
        raw_path = args.scene_root / scene_id / "lwir11.tif"
        processed_path = Path(str(result["processed_raster"]))
        if not processed_path.is_absolute():
            processed_path = Path.cwd() / processed_path
        if not raw_path.is_file() or not processed_path.is_file():
            raise FileNotFoundError(f"Missing raw or processed raster for {scene_id}")

        raw_mask, raw_meta = reproject_valid_mask(raw_path, grid_path)
        processed_mask, processed_meta = reproject_valid_mask(processed_path, grid_path)
        raw_masks.append(raw_mask)
        processed_masks.append(processed_mask)
        footprint_masks.append(footprint_mask)

        footprint_pixels = int((footprint_mask & study_mask).sum())
        raw_pixels = int((raw_mask & study_mask).sum())
        processed_pixels = int((processed_mask & study_mask).sum())
        source_metadata_path = args.scene_root / scene_id / "scene_metadata.json"
        mtl_path = args.scene_root / scene_id / "mtl.json"
        source_metadata = json.loads(source_metadata_path.read_text(encoding="utf-8"))
        mtl_metadata = json.loads(mtl_path.read_text(encoding="utf-8"))
        scene_row = {
            "source_scene_metadata": source_metadata.get("scene", {}),
            "source_mtl_metadata": mtl_metadata,
            "scene_id": scene_id,
            "acquired_at": scene.get("acquired_at"),
            "cloud_cover_percent": scene.get("cloud_cover_percent"),
            "study_area_pixels": study_pixel_count,
            "stac_footprint_pixels": footprint_pixels,
            "raw_st_pixel_support": raw_pixels,
            "post_qa_lst_valid_pixels": processed_pixels,
            "stac_footprint_coverage_fraction": fraction(footprint_pixels, study_pixel_count),
            "raw_st_valid_fraction_of_study_area": fraction(raw_pixels, study_pixel_count),
            "post_qa_valid_fraction_of_study_area": fraction(processed_pixels, study_pixel_count),
            "post_qa_retention_of_raw_st": fraction(processed_pixels, raw_pixels),
            "post_qa_support_within_stac_footprint": fraction(processed_pixels, footprint_pixels),
            "raw_raster": raw_meta,
            "processed_raster": processed_meta,
        }
        scene_rows.append(scene_row)
        scene_metadata.append({
            "scene_id": scene_id,
            "acquired_at": scene.get("acquired_at"),
            "raw_mask": raw_mask,
            "processed_mask": processed_mask,
            "footprint_mask": footprint_mask,
        })

    raw_union = np.logical_or.reduce(raw_masks)
    raw_common = np.logical_and.reduce(raw_masks)
    processed_union = np.logical_or.reduce(processed_masks)
    processed_common = np.logical_and.reduce(processed_masks)
    footprint_union = np.logical_or.reduce(footprint_masks)
    footprint_common = np.logical_and.reduce(footprint_masks)

    def count_in_study(mask: np.ndarray) -> int:
        return int((mask & study_mask).sum())

    overall = {
        "study_area_pixels": study_pixel_count,
        "scene_count_processed": len(processed_masks),
        "footprint_union_pixels": count_in_study(footprint_union),
        "footprint_common_pixels": count_in_study(footprint_common),
        "raw_st_union_pixels": count_in_study(raw_union),
        "raw_st_common_pixels": count_in_study(raw_common),
        "post_qa_union_pixels": count_in_study(processed_union),
        "post_qa_common_pixels": count_in_study(processed_common),
        "footprint_union_coverage_fraction": fraction(count_in_study(footprint_union), study_pixel_count),
        "footprint_common_coverage_fraction": fraction(count_in_study(footprint_common), study_pixel_count),
        "raw_st_union_coverage_fraction": fraction(count_in_study(raw_union), study_pixel_count),
        "raw_st_common_coverage_fraction": fraction(count_in_study(raw_common), study_pixel_count),
        "post_qa_union_coverage_fraction": fraction(count_in_study(processed_union), study_pixel_count),
        "post_qa_common_coverage_fraction": fraction(count_in_study(processed_common), study_pixel_count),
    }

    area_rows: list[dict[str, Any]] = []
    for identifier, name, area_mask in area_masks:
        total = int(area_mask.sum())
        row: dict[str, Any] = {
            "area_id": identifier,
            "source_area_name": name,
            "study_area_pixels": total,
        }
        for scene_meta in scene_metadata:
            scene_id = scene_meta["scene_id"]
            footprint_count = int((scene_meta["footprint_mask"] & area_mask).sum())
            raw_count = int((scene_meta["raw_mask"] & area_mask).sum())
            valid_count = int((scene_meta["processed_mask"] & area_mask).sum())
            row[f"{scene_id}_footprint_fraction"] = fraction(footprint_count, total)
            row[f"{scene_id}_raw_st_valid_fraction"] = fraction(raw_count, total)
            row[f"{scene_id}_post_qa_valid_fraction"] = fraction(valid_count, total)
        row["raw_st_union_valid_fraction"] = fraction(int((raw_union & area_mask).sum()), total)
        row["raw_st_common_valid_fraction"] = fraction(int((raw_common & area_mask).sum()), total)
        row["post_qa_union_valid_fraction"] = fraction(int((processed_union & area_mask).sum()), total)
        row["post_qa_common_valid_fraction"] = fraction(int((processed_common & area_mask).sum()), total)
        area_rows.append(row)

    raw_support_path = args.output_dir / "landsat_raw_st_support_union.tif"
    post_qa_support_path = args.output_dir / "landsat_post_qa_support_union.tif"
    with rasterio.open(grid_path) as grid:
        mask_profile = grid.profile.copy()
        mask_profile.update(driver="GTiff", count=1, dtype="uint8", nodata=0, compress="deflate")
    for output_path, mask in (
        (raw_support_path, raw_union & study_mask),
        (post_qa_support_path, processed_union & study_mask),
    ):
        with rasterio.open(output_path, "w", **mask_profile) as destination:
            destination.write(mask.astype(np.uint8), 1)

    report = {
        "record_type": "landsat_study_area_coverage_diagnostic",
        "status": "diagnostic_complete_not_scientific_approval",
        "created_at_utc": run.get("created_at_utc"),
        "selection_sha256": sha256(args.selection),
        "pipeline_run_sha256": sha256(args.pipeline_run),
        "study_boundary_sha256": sha256(args.study_boundary),
        "planning_areas_sha256": sha256(args.planning_areas),
        "target_grid": target_grid,
        "grid_template_report": grid_report,
        "overall": overall,
        "diagnostic_rasters": {
            "raw_st_support_union": raw_support_path.name,
            "post_qa_support_union": post_qa_support_path.name,
        },
        "scenes": scene_rows,
        "planning_areas": area_rows,
        "limitations": [
            "This is a support diagnostic, not approval of a Landsat composite.",
            "STAC geometry measures nominal scene footprint; raster masks measure valid pixel support.",
            "Raw ST_B10 validity is distinct from post-QA LST validity.",
            "The 30 m delivered grid does not represent the native thermal measurement resolution.",
            "A valid-pixel fraction does not establish representativeness or seasonal comparability.",
            "Surface temperature is not air temperature, indoor temperature or personal heat exposure.",
            "The 26 source polygons are provisional planning areas, not confirmed NSO census wards.",
        ],
    }

    json_path = args.output_dir / "landsat_coverage_diagnostic.json"
    csv_path = args.output_dir / "landsat_scene_coverage.csv"
    area_csv_path = args.output_dir / "landsat_area_coverage.csv"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    for path, rows in ((csv_path, scene_rows), (area_csv_path, area_rows)):
        fields = list(rows[0]) if rows else []
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    print(json.dumps({"status": report["status"], "overall": overall, "outputs": [str(json_path), str(csv_path), str(area_csv_path)]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
