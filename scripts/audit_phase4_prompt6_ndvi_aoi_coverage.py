#!/usr/bin/env python3
"""Measure Sentinel-2 valid support against the exact Blantyre boundary mask."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from shapely.geometry import mapping


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def summarise_masks(
    study_mask: np.ndarray,
    scene_masks: dict[str, np.ndarray],
    area_masks: list[tuple[str, str, np.ndarray]],
) -> dict[str, Any]:
    if study_mask.ndim != 2 or not study_mask.any():
        raise ValueError("Study mask must be a non-empty 2D array")
    if len(scene_masks) != 2:
        raise ValueError("Exactly two reviewed Sentinel-2 scene masks are required")
    shape = study_mask.shape
    if any(mask.shape != shape for mask in scene_masks.values()):
        raise ValueError("Scene masks must match the study mask shape")
    if len({identifier for identifier, _, _ in area_masks}) != len(area_masks):
        raise ValueError("Planning-area IDs must be unique")
    if len(area_masks) != 26:
        raise ValueError("Exactly 26 provisional planning areas are required")

    union = np.logical_or.reduce(list(scene_masks.values()))
    common = np.logical_and.reduce(list(scene_masks.values()))
    total = int(study_mask.sum())
    union_count = int((union & study_mask).sum())
    common_count = int((common & study_mask).sum())
    scenes = []
    for date, mask in sorted(scene_masks.items()):
        count = int((mask & study_mask).sum())
        scenes.append({
            "date": date,
            "valid_pixels_in_study_area": count,
            "valid_fraction_of_study_area": count / total,
        })

    areas = []
    area_union = np.zeros(shape, dtype=bool)
    area_cell_total = 0
    for identifier, name, mask in area_masks:
        if mask.shape != shape:
            raise ValueError(f"Planning-area mask shape mismatch for {identifier}")
        scoped = mask & study_mask
        area_union |= scoped
        cells = int(scoped.sum())
        area_cell_total += cells
        row: dict[str, Any] = {
            "area_id": identifier,
            "area_name": name,
            "study_area_pixels": cells,
        }
        for date, scene_mask in sorted(scene_masks.items()):
            valid = int((scene_mask & scoped).sum())
            row[f"{date}_valid_pixels"] = valid
            row[f"{date}_valid_fraction"] = valid / cells if cells else None
        union_area = int((union & scoped).sum())
        common_area = int((common & scoped).sum())
        row["union_valid_pixels"] = union_area
        row["union_valid_fraction"] = union_area / cells if cells else None
        row["common_valid_pixels"] = common_area
        row["common_valid_fraction"] = common_area / cells if cells else None
        areas.append(row)

    area_union_cells = int(area_union.sum())
    return {
        "record_type": "sentinel2_ndvi_exact_aoi_coverage_audit",
        "status": "diagnostic_complete_review_required",
        "study_area_pixels": total,
        "scene_count": len(scene_masks),
        "scene_union_valid_pixels": union_count,
        "scene_union_valid_fraction_of_study_area": union_count / total,
        "scene_common_valid_pixels": common_count,
        "scene_common_valid_fraction_of_study_area": common_count / total,
        "scene_support": scenes,
        "planning_area_count": len(areas),
        "planning_area_union_pixels": area_union_cells,
        "planning_area_coverage_of_study_mask": area_union_cells / total,
        "planning_area_pixel_sum": area_cell_total,
        "planning_area_union_missing_study_pixels": total - area_union_cells,
        "planning_area_overlap_cells": area_cell_total - area_union_cells,
        "areas": areas,
        "limitations": [
            "This is spatial support QA for two dates, not a seasonal comparison or annual baseline.",
            "NDVI is spectral greenness, not canopy, shade, biomass, cooling or personal heat exposure.",
            "Coverage fractions use pixel centres (all_touched=false) on the exact 10 m NDVI grid.",
        ],
    }


def build_audit(
    mask_dir: Path,
    study_boundary: Path,
    planning_areas_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    masks = sorted(mask_dir.glob("ndvi_valid_mask_*.tif"))
    if len(masks) != 2:
        raise ValueError(f"Expected two reviewed scene masks, found {len(masks)}")
    study = gpd.read_file(study_boundary)
    areas = gpd.read_file(planning_areas_path)
    if study.empty or study.crs is None or areas.empty or areas.crs is None:
        raise ValueError("Study boundary and planning areas must be non-empty with declared CRS")
    if len(areas) != 26 or "ID_" not in areas.columns:
        raise ValueError("Planning geography must contain 26 features with ID_")

    scene_masks: dict[str, np.ndarray] = {}
    scene_metadata: list[dict[str, Any]] = []
    with rasterio.open(masks[0]) as reference:
        if reference.crs is None or reference.nodata != 0:
            raise ValueError("NDVI scene mask must declare CRS and zero nodata")
        profile = {
            "crs": reference.crs.to_string(),
            "width": reference.width,
            "height": reference.height,
            "transform": list(reference.transform)[:6],
            "resolution_m": abs(float(reference.transform.a)),
        }
        study = study.to_crs(reference.crs)
        areas = areas.to_crs(reference.crs)
        study_geometry = study.geometry.union_all()
        study_mask = geometry_mask(
            [mapping(study_geometry)],
            out_shape=(reference.height, reference.width),
            transform=reference.transform,
            invert=True,
            all_touched=False,
        )
        area_masks = []
        for _, row in areas.iterrows():
            identifier = str(row["ID_"])
            name = str(row.get("NAME1_", row.get("NAME2_", identifier)))
            area_masks.append((
                identifier,
                name,
                geometry_mask(
                    [mapping(row.geometry)],
                    out_shape=(reference.height, reference.width),
                    transform=reference.transform,
                    invert=True,
                    all_touched=False,
                ),
            ))

        for path in masks:
            match = re.search(r"_(20\d{6})T", path.name)
            if not match:
                raise ValueError(f"Cannot parse acquisition date from {path.name}")
            date = datetime.strptime(match.group(1), "%Y%m%d").date().isoformat()
            with rasterio.open(path) as dataset:
                if (
                    dataset.crs != reference.crs
                    or dataset.transform != reference.transform
                    or dataset.width != reference.width
                    or dataset.height != reference.height
                ):
                    raise ValueError(f"Scene mask grid differs from reference: {path.name}")
                values = dataset.read(1)
                if not np.isin(np.unique(values), [0, 1]).all():
                    raise ValueError(f"Scene mask must contain only 0/1 values: {path.name}")
                scene_masks[date] = values.astype(bool)
                scene_metadata.append({
                    "date": date,
                    "file": path.name,
                    "sha256": sha256(path),
                    "valid_pixels_in_raster_window": int(values.sum()),
                })

    report = summarise_masks(study_mask, scene_masks, area_masks)
    report["grid"] = profile
    report["study_boundary_sha256"] = sha256(study_boundary)
    report["planning_areas_sha256"] = sha256(planning_areas_path)
    report["scene_inputs"] = scene_metadata
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "sentinel2_ndvi_exact_aoi_coverage.json"
    csv_path = output_dir / "sentinel2_ndvi_planning_area_coverage.csv"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    import pandas as pd
    pd.DataFrame(report["areas"]).to_csv(csv_path, index=False, lineterminator="\n")
    report["outputs"] = {csv_path.name: sha256(csv_path)}
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    checksums_path = output_dir / "sentinel2_ndvi_exact_aoi_coverage_checksums.json"
    checksums_path.write_text(json.dumps({
        "json_sha256": sha256(json_path),
        "csv_sha256": sha256(csv_path),
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mask-dir", type=Path, required=True)
    parser.add_argument("--study-boundary", type=Path, required=True)
    parser.add_argument("--planning-areas", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = build_audit(args.mask_dir, args.study_boundary, args.planning_areas, args.output_dir)
    print(json.dumps({
        "status": report["status"],
        "study_area_pixels": report["study_area_pixels"],
        "union_valid_pixels": report["scene_union_valid_pixels"],
        "union_valid_fraction": report["scene_union_valid_fraction_of_study_area"],
        "common_valid_pixels": report["scene_common_valid_pixels"],
        "planning_area_count": report["planning_area_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
