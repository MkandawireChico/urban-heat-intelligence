"""Rebuild and freeze the 30 m Blantyre thermal coverage denominator."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import geopandas as gpd
import rasterio
from rasterio.features import geometry_mask

from heatadapt.analysis_grid import create_analysis_grid

CANDIDATE_STUDY_CELLS = (262_633,)
HISTORICAL_STUDY_CELL_COUNTS = (262_646, 262_667)
TARGET_CRS = "EPSG:32736"
RESOLUTION_M = 30.0
ORIGIN_X = 0.0
ORIGIN_Y = 0.0
COVERAGE_TARGET = 0.00990


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def minimum_valid_cells(denominator: int, target: float = COVERAGE_TARGET) -> int:
    if denominator <= 0 or not math.isfinite(target) or not 0 < target <= 1:
        raise ValueError("Denominator must be positive and target must be in (0, 1]")
    return math.ceil(denominator * target)


def build_report(boundary_path: Path, output_dir: Path) -> dict[str, Any]:
    if not boundary_path.is_file():
        raise FileNotFoundError(boundary_path)
    boundary = gpd.read_file(boundary_path)
    if boundary.empty or boundary.crs is None:
        raise ValueError("Study boundary must be non-empty and declare a CRS")
    if boundary.geometry.isna().any() or boundary.geometry.is_empty.any():
        raise ValueError("Study boundary contains null or empty geometry")
    if not boundary.geometry.is_valid.all():
        raise ValueError("Study boundary contains invalid geometry")
    if not set(boundary.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Study boundary must contain polygonal geometry")

    output_dir.mkdir(parents=True, exist_ok=True)
    grid_path = output_dir / "blantyre_thermal_coverage_grid_30m_epsg32736.tif"
    grid = create_analysis_grid(
        boundary_path,
        grid_path,
        target_crs=TARGET_CRS,
        resolution_m=RESOLUTION_M,
        origin_x=ORIGIN_X,
        origin_y=ORIGIN_Y,
        force=True,
    )
    with rasterio.open(grid_path) as src:
        projected = boundary.to_crs(src.crs)
        dissolved = projected.geometry.union_all()
        inside = geometry_mask(
            [dissolved],
            out_shape=(src.height, src.width),
            transform=src.transform,
            invert=True,
            all_touched=False,
        )
        denominator = int(inside.sum())
        grid_details = {
            "crs": src.crs.to_string(),
            "width": src.width,
            "height": src.height,
            "rectangular_cells": int(src.width * src.height),
            "transform": list(src.transform)[:6],
            "bounds": list(src.bounds),
            "resolution_m": RESOLUTION_M,
            "origin": [ORIGIN_X, ORIGIN_Y],
            "mask_rule": "pixel centre inside dissolved study boundary; all_touched=false",
        }

    baseline_fraction = 0.001378170839884721
    matched_candidate = denominator if denominator in CANDIDATE_STUDY_CELLS else None
    target_minimum = minimum_valid_cells(denominator)
    report = {
        "schema_version": "1.0.0",
        "record_type": "phase4_prompt1_thermal_coverage_definition",
        "status": "denominator_resolved" if matched_candidate is not None else "denominator_mismatch",
        "study_boundary": {
            "file": boundary_path.as_posix(),
            "sha256": sha256(boundary_path),
            "feature_count": len(boundary),
            "source_crs": boundary.crs.to_string(),
        },
        "fixed_grid": grid_details,
        "study_area_cells": denominator,
        "candidate_study_area_cells": list(CANDIDATE_STUDY_CELLS),
        "historical_superseded_study_area_cell_counts": list(HISTORICAL_STUDY_CELL_COUNTS),
        "historical_superseded_study_area_cell_counts": list(HISTORICAL_STUDY_CELL_COUNTS),
        "matched_candidate_study_area_cells": matched_candidate,
        "grid_template": {
            "file": grid_path.name,
            "sha256": sha256(grid_path),
            "metadata": grid,
        },
        "acceptance_rule": {
            "measure": "unique post-QA valid thermal cells in the temporal union, counted on this fixed grid",
            "coverage_target_fraction": COVERAGE_TARGET,
            "coverage_target_percent": COVERAGE_TARGET * 100,
            "minimum_valid_cells": target_minimum,
            "integer_rule": "ceil(target_fraction * study_area_cells)",
            "pass_condition": "post_qa_union_valid_cells >= minimum_valid_cells",
            "threshold_type": "project-defined screening requirement, not a published scientific standard",
        },
        "baseline_reconciliation": {
            "phase3_prompt2_baseline_union_coverage_fraction": baseline_fraction,
            "legacy_grid_crs": "EPSG:32636",
            "legacy_coverage_fraction": baseline_fraction,
            "legacy_implied_valid_cells": 362,
            "new_grid_crs": TARGET_CRS,
            "new_grid_denominator": denominator,
            "new_grid_valid_cell_count": None,
            "new_grid_coverage_fraction": None,
            "interpretation": "The legacy fraction belongs to the earlier EPSG:32636 diagnostic grid. Recompute the original per-scene masks on EPSG:32736 before carrying its numerator or fraction forward.",
        },
        "separate_diagnostics": {
            "common_scene_intersection": "report separately; never substitute for temporal union coverage",
            "per_area_support": "report for each of the 26 provisional planning areas; no NSO 23-ward crosswalk",
            "per_scene_support": "report separately by acquisition date",
        },
        "scientific_restrictions": [
            "A temporal union is evidence of where at least one accepted observation exists, not persistent or simultaneous city-wide coverage.",
            "Passing the union threshold does not by itself approve a composite, seasonal comparison, trend or representativeness claim.",
            "Do not interpolate or manufacture missing thermal observations.",
            "Landsat land-surface temperature is not air temperature, indoor temperature, personal exposure or clinical heat risk.",
            "The 26 source polygons are provisional planning areas, not confirmed NSO census wards.",
        ],
    }
    output = output_dir / "phase4_prompt1_thermal_coverage_definition.json"
    output.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    if matched_candidate is None:
        raise ValueError(
            f"Thermal grid denominator {denominator:,} matches neither documented candidate "
            f"{CANDIDATE_STUDY_CELLS}. See {output}"
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-boundary", type=Path, default=Path("data/boundaries/processed/blantyre_city_2018.geojson"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports/phase4_prompt1"))
    args = parser.parse_args()
    report = build_report(args.study_boundary, args.output_dir)
    print(json.dumps({
        "status": report["status"],
        "study_area_cells": report["study_area_cells"],
        "coverage_target_percent": report["acceptance_rule"]["coverage_target_percent"],
        "minimum_valid_cells": report["acceptance_rule"]["minimum_valid_cells"],
        "grid": report["fixed_grid"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
