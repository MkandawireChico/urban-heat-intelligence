#!/usr/bin/env python3
"""Align WorldPop population counts to the frozen 100 m Blantyre grid.

Population is a count per source pixel. GDAL's sum resampler distributes
contributing source counts by overlap; bilinear interpolation is prohibited.
The output is a modelled estimate and remains review_required.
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
from rasterio.features import geometry_mask, rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

EXPECTED_SOURCE_SHA256 = "44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88"
EXPECTED_BOUNDARY_SHA256 = "16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291"
EXPECTED_INSIDE_CELLS = 23636
EXPECTED_PLANNING_AREAS = 26
SOURCE_NODATA = -99999.0
OUTPUT_NODATA = -9999.0
FULL_SUPPORT_THRESHOLD = 0.999


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_grid(record_path: Path) -> tuple[dict[str, Any], rasterio.Affine]:
    record = json.loads(record_path.read_text(encoding="utf-8"))
    if record.get("record_type") != "phase2_prompt6_analysis_geography_grid_freeze":
        raise ValueError("Unexpected frozen-grid record type")
    grid = record["grid"]
    if grid.get("crs") != "EPSG:32736" or grid.get("resolution_m") != 100:
        raise ValueError("Population processing requires the frozen EPSG:32736 100 m grid")
    bounds = grid["bounds"]
    width, height = int(grid["width"]), int(grid["height"])
    transform = from_origin(float(bounds["west"]), float(bounds["north"]), 100, 100)
    if (width, height) != (175, 216) or list(transform)[:6] != [100, 0, 710300, 0, -100, 8263500]:
        raise ValueError("Frozen-grid dimensions or affine transform differ from the approved record")
    return record, transform


def remap_population_counts(
    source_values: np.ndarray,
    source_valid: np.ndarray,
    source_transform: rasterio.Affine,
    source_crs: rasterio.crs.CRS,
    source_nodata: float,
    target_shape: tuple[int, int],
    target_transform: rasterio.Affine,
    target_crs: rasterio.crs.CRS,
) -> tuple[np.ndarray, np.ndarray]:
    """Return overlap-weighted population counts and valid-source fractions."""
    height, width = target_shape
    population = np.full((height, width), OUTPUT_NODATA, dtype=np.float32)
    reproject(
        source=source_values, destination=population,
        src_transform=source_transform, src_crs=source_crs, src_nodata=source_nodata,
        dst_transform=target_transform, dst_crs=target_crs,
        dst_nodata=OUTPUT_NODATA, resampling=Resampling.sum, init_dest_nodata=True,
    )
    support = np.zeros((height, width), dtype=np.float32)
    reproject(
        source=source_valid.astype(np.float32), destination=support,
        src_transform=source_transform, src_crs=source_crs, src_nodata=None,
        dst_transform=target_transform, dst_crs=target_crs,
        dst_nodata=0.0, resampling=Resampling.average, init_dest_nodata=True,
    )
    return population, support


def encode_support_layers(
    study_mask: np.ndarray,
    source_support_fraction: np.ndarray,
    count_available: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Encode count availability separately from source fraction and outside area."""
    fraction = np.where(study_mask, source_support_fraction, -1.0).astype(np.float32)
    mask = np.where(study_mask, count_available.astype(np.uint8), 255).astype(np.uint8)
    return fraction, mask


def build_population_products(
    source_path: Path,
    boundary_path: Path,
    grid_record_path: Path,
    output_dir: Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    for path in (source_path, boundary_path, grid_record_path):
        if not path.is_file():
            raise FileNotFoundError(path)
    source_hash = sha256(source_path)
    boundary_hash = sha256(boundary_path)
    if source_hash != EXPECTED_SOURCE_SHA256:
        raise ValueError(f"WorldPop source checksum mismatch: {source_hash}")
    if boundary_hash != EXPECTED_BOUNDARY_SHA256:
        raise ValueError(f"Planning-area boundary checksum mismatch: {boundary_hash}")

    grid_record, target_transform = load_grid(grid_record_path)
    frame = gpd.read_file(boundary_path)
    if len(frame) != EXPECTED_PLANNING_AREAS or frame.crs is None or frame.crs.to_epsg() != 4326:
        raise ValueError("Expected the 26-feature EPSG:4326 provisional planning-area layer")
    id_field = "CODE"
    if id_field not in frame.columns:
        raise ValueError("Stable planning-area CODE field is missing")
    if frame[id_field].isna().any():
        raise ValueError("Planning-area identifiers must be present and unique")
    ids = frame[id_field].astype(str)
    if ids.duplicated().any():
        raise ValueError("Planning-area identifiers must be present and unique")
    if frame.geometry.isna().any() or frame.geometry.is_empty.any() or not frame.geometry.is_valid.all():
        raise ValueError("Planning-area geometries must be valid and non-empty")

    width, height = int(grid_record["grid"]["width"]), int(grid_record["grid"]["height"])
    target_crs = rasterio.crs.CRS.from_epsg(32736)
    projected = frame.to_crs(target_crs)
    dissolved = projected.geometry.union_all()
    study_mask = geometry_mask(
        [dissolved], out_shape=(height, width), transform=target_transform,
        all_touched=False, invert=True,
    )
    if int(study_mask.sum()) != EXPECTED_INSIDE_CELLS:
        raise ValueError(
            f"Frozen study mask differs: expected {EXPECTED_INSIDE_CELLS}, found {int(study_mask.sum())}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    population_path = output_dir / "worldpop_2024_population_count_100m_epsg32736.tif"
    support_path = output_dir / "worldpop_2024_valid_source_fraction_100m_epsg32736.tif"
    mask_path = output_dir / "worldpop_2024_valid_mask_100m_epsg32736.tif"
    area_csv_path = output_dir / "worldpop_2024_planning_area_population.csv"
    report_path = output_dir / "phase4_prompt7_population_processing.json"
    outputs = [population_path, support_path, mask_path, area_csv_path, report_path]
    if not force and any(path.exists() for path in outputs):
        raise FileExistsError("One or more population outputs already exist; pass --force to replace")

    with rasterio.open(source_path) as src:
        if src.count != 1 or src.crs is None or src.crs.to_epsg() != 4326:
            raise ValueError("WorldPop input must be a single-band EPSG:4326 raster")
        if src.dtypes[0] != "float32" or src.nodata != SOURCE_NODATA:
            raise ValueError("WorldPop dtype or NoData differs from the verified source")
        if abs(abs(src.transform.a) - 1 / 1200) > 1e-8 or abs(abs(src.transform.e) - 1 / 1200) > 1e-8:
            raise ValueError("WorldPop source is not the verified 3-arc-second grid")
        src_values = src.read(1)
        src_valid = (src.read_masks(1) > 0) & np.isfinite(src_values) & (src_values != src.nodata)
        if np.any(src_valid & (src_values < 0)):
            raise ValueError("WorldPop contains negative valid population counts")

        target_population, target_support = remap_population_counts(
            src_values, src_valid, src.transform, src.crs, src.nodata,
            (height, width), target_transform, target_crs,
        )

        # Independent source-grid centre-in-boundary total for a transparent
        # conservation diagnostic. Boundary rasterisation differs by grid, so
        # this is a comparison, not an exact equality test.
        source_geometry = frame.to_crs(src.crs).geometry.union_all()
        source_study_mask = geometry_mask(
            [source_geometry], out_shape=(src.height, src.width),
            transform=src.transform, all_touched=False, invert=True,
        )
        source_inside = src_valid & source_study_mask
        source_masked_sum = float(src_values[source_inside].astype(np.float64).sum())
        source_valid_cells_inside = int(source_inside.sum())
        source_grid = {
            "width": src.width, "height": src.height, "crs": src.crs.to_string(),
            "transform": list(src.transform)[:6], "dtype": src.dtypes[0],
            "nodata": src.nodata, "resolution_degrees": list(src.res),
        }

    target_population[~study_mask] = OUTPUT_NODATA
    target_support[~study_mask] = 0.0
    supported = study_mask & (target_support > 0.0) & np.isfinite(target_population) & (target_population != OUTPUT_NODATA)
    target_population[study_mask & ~supported] = OUTPUT_NODATA
    full = study_mask & (target_support >= FULL_SUPPORT_THRESHOLD)
    partial = supported & ~full
    missing = study_mask & ~supported
    support_fraction_output, valid_mask = encode_support_layers(study_mask, target_support, supported)

    profile = {
        "driver": "GTiff", "height": height, "width": width, "count": 1,
        "crs": target_crs, "transform": target_transform,
        "compress": "deflate", "tiled": False, "BIGTIFF": "IF_SAFER",
    }
    with rasterio.open(population_path, "w", **profile, dtype="float32", nodata=OUTPUT_NODATA) as dst:
        dst.write(target_population, 1)
        dst.update_tags(
            quantity="modelled_population_count", units="people_per_100m_target_cell",
            source="WorldPop Malawi constrained population 2024 R2025A v1 alpha",
            resampling="GDAL Resampling.sum; overlap-weighted source-count remapping",
            source_sha256=source_hash, grid_crs="EPSG:32736", grid_resolution_m="100",
        )
    with rasterio.open(support_path, "w", **profile, dtype="float32", nodata=-1.0) as dst:
        dst.write(support_fraction_output, 1)
        dst.update_tags(
            quantity="valid_source_area_fraction", units="fraction_0_to_1",
            missing_inside_study_area="0", outside_study_area="-1 (NoData)",
        )
    with rasterio.open(mask_path, "w", **profile, dtype="uint8", nodata=255) as dst:
        dst.write(valid_mask, 1)
        dst.update_tags(
            quantity="population_valid_support_mask", units="boolean",
            no_valid_source_support="0", valid_source_support="1",
            outside_study_area="255 (NoData)",
        )

    area_rows: list[dict[str, Any]] = []
    owner_count = np.zeros((height, width), dtype=np.uint8)
    for (_, row), geom in zip(frame.iterrows(), projected.geometry):
        area_id = str(row[id_field])
        area_name = str(row.get("TA_NAME", row.get("NAME1_", area_id)))
        area_mask = geometry_mask(
            [geom], out_shape=(height, width), transform=target_transform,
            all_touched=False, invert=True,
        ) & study_mask
        owner_count += area_mask.astype(np.uint8)
        area_supported = area_mask & supported
        area_full = area_mask & full
        area_partial = area_mask & partial
        area_missing = area_mask & missing
        observed_total = float(target_population[area_supported].astype(np.float64).sum())
        full_only_total = float(target_population[area_full].astype(np.float64).sum())
        partial_scaled_total = float(
            (target_population[area_partial] / target_support[area_partial]).astype(np.float64).sum()
        ) if area_partial.any() else 0.0
        area_rows.append({
            "planning_area_code": area_id,
            "planning_area_name": area_name,
            "grid_cells": int(area_mask.sum()),
            "supported_cells": int(area_supported.sum()),
            "full_support_cells": int(area_full.sum()),
            "partial_support_cells": int(area_partial.sum()),
            "missing_cells": int(area_missing.sum()),
            "valid_cell_fraction": float(area_supported.sum() / area_mask.sum()) if area_mask.any() else 0.0,
            "worldpop_modelled_count_observed_support": observed_total,
            "worldpop_modelled_count_full_support_only": full_only_total,
            "partial_cell_population_uniform_density_adjustment": partial_scaled_total,
            "worldpop_modelled_count_partial_cell_adjusted_total": full_only_total + partial_scaled_total,
            "sensitivity_excludes_fully_missing_cells": True,
        })

    with area_csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(area_rows[0].keys()))
        writer.writeheader()
        writer.writerows(area_rows)

    overlap_cells = int((owner_count > 1).sum())
    unassigned_cells = int((study_mask & (owner_count == 0)).sum())
    total_count = float(target_population[supported].astype(np.float64).sum())
    full_count = float(target_population[full].astype(np.float64).sum())
    partial_scaled_count = float(
        (target_population[partial] / target_support[partial]).astype(np.float64).sum()
    ) if partial.any() else 0.0
    area_source_total = sum(row["worldpop_modelled_count_observed_support"] for row in area_rows)
    report: dict[str, Any] = {
        "schema_version": "1.0.0",
        "record_type": "phase4_prompt7_population_processing",
        "status": "review_required",
        "study_area": "Blantyre City, Malawi",
        "population_interpretation": "WorldPop modelled population estimates for 2024; not census observations, enumerated residents or real-time population.",
        "source": {
            "provider": "WorldPop, University of Southampton",
            "product": "Malawi constrained population counts, 2024, R2025A v1 alpha",
            "doi": "10.5258/SOTON/WP00839",
            "licence": "CC BY 4.0",
            "source_file": source_path.name,
            "sha256": source_hash,
            "source_grid": source_grid,
        },
        "target_grid": {
            "crs": "EPSG:32736", "resolution_m": 100,
            "width": width, "height": height,
            "transform": list(target_transform)[:6],
            "study_mask_rule": "cell centre inside dissolved union of 26 provisional planning areas; all_touched=false",
            "study_grid_cells": int(study_mask.sum()),
            "frozen_grid_record": grid_record_path.as_posix(),
            "frozen_grid_template_sha256": grid_record["grid"]["template_sha256"],
            "boundary_sha256": boundary_hash,
        },
        "resampling": {
            "method": "rasterio.warp.reproject with GDAL Resampling.sum",
            "semantics": "overlap-weighted remapping of source population counts; output values are estimated people per 100 m target cell",
            "bilinear_or_cubic_population_interpolation": False,
            "source_native_resolution": "3 arc-seconds; approximately 100 m with latitude-dependent dimensions",
            "target_resolution": "100 m projected grid",
            "limitation": "Remapping changes the cell support. It does not add source detail or justify sub-100 m interpretation.",
        },
        "support": {
            "supported_cells": int(supported.sum()),
            "full_support_cells": int(full.sum()),
            "partial_support_cells": int(partial.sum()),
            "missing_cells": int(missing.sum()),
            "zero_source_support_cells": int((study_mask & (target_support <= 0.0)).sum()),
            "positive_source_support_without_count_result_cells": int((study_mask & (target_support > 0.0) & ~supported).sum()),
            "supported_fraction_of_study_grid": float(supported.sum() / study_mask.sum()),
            "full_support_fraction_of_study_grid": float(full.sum() / study_mask.sum()),
            "partial_support_fraction_of_study_grid": float(partial.sum() / study_mask.sum()),
            "missing_fraction_of_study_grid": float(missing.sum() / study_mask.sum()),
            "full_support_threshold": FULL_SUPPORT_THRESHOLD,
        },
        "population_totals": {
            "observed_support_sum": total_count,
            "full_support_cells_only_sum": full_count,
            "partial_cell_uniform_density_adjustment_only": partial_scaled_count,
            "partial_cell_uniform_density_adjusted_total": full_count + partial_scaled_count,
            "missing_cells_population_unestimated": int(missing.sum()),
            "zero_source_support_cells": int((study_mask & (target_support <= 0.0)).sum()),
            "positive_source_support_without_count_result_cells": int((study_mask & (target_support > 0.0) & ~supported).sum()),
            "sensitivity_note": "Adjusted total equals full-support counts plus partial-cell counts divided by their valid-source fraction. This assumes uniform population density within partially supported cells. Cells without a remapped count are excluded, including zero-source-support cells and tiny positive-support slivers where the sum resampler produced NoData; none are imputed.",
            "planning_area_observed_support_sum": area_source_total,
        },
        "conservation_diagnostic": {
            "source_grid_population_sum_for_source_pixel_centres_inside_boundary": source_masked_sum,
            "source_grid_valid_cells_inside_boundary": source_valid_cells_inside,
            "target_grid_population_sum_for_supported_target_cells": total_count,
            "absolute_difference": abs(total_count - source_masked_sum),
            "relative_difference_vs_source_grid_centre_mask": (
                abs(total_count - source_masked_sum) / source_masked_sum if source_masked_sum else None
            ),
            "assessment": "diagnostic_only_different_source_and_target_pixel-centre_boundary_masks",
            "interpretation": "Both totals use centre-in-boundary masks on different grids. Their difference includes boundary discretisation and reprojection effects; do not interpret as a pure algorithmic loss.",
        },
        "planning_area_quality": {
            "area_count": len(area_rows),
            "overlap_cells": overlap_cells,
            "unassigned_study_cells": unassigned_cells,
            "area_sum_equals_city_sum": bool(np.isclose(area_source_total, total_count, rtol=1e-6, atol=1e-4)) if overlap_cells == 0 and unassigned_cells == 0 else False,
            "summary_csv": area_csv_path.name,
        },
        "products": {
            "aligned_population_count_raster": population_path.name,
            "valid_source_fraction_raster": support_path.name,
            "valid_support_mask": mask_path.name,
            "planning_area_summary_csv": area_csv_path.name,
        },
        "output_checksums": {path.name: sha256(path) for path in [population_path, support_path, mask_path, area_csv_path]},
        "limitations": [
            "WorldPop R2025A v1 is an alpha release and contains modelled estimates.",
            "The 26 World Bank polygons are provisional planning areas, not confirmed legal wards.",
            "The separate 23 NSO 2018 wards have no approved crosswalk to the 26 planning areas; no NSO population join is performed.",
            "Partial-cell density scaling is sensitivity analysis only and is not an observed population count.",
            "No population is imputed into cells with zero source support or cells where the count resampler produced no result.",
            "A 100 m target grid does not imply 100 m positional or thematic accuracy.",
            "Population totals do not establish heat exposure, vulnerability, health risk or intervention suitability.",
        ],
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--grid-record", type=Path, default=Path("data/reference/phase2_prompt6_analysis_geography_grid_freeze.json"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    result = build_population_products(args.source, args.boundary, args.grid_record, args.output_dir, force=args.force)
    print(json.dumps({
        "success": True, "status": result["status"],
        "study_grid_cells": result["target_grid"]["study_grid_cells"],
        "supported_cells": result["support"]["supported_cells"],
        "missing_cells": result["support"]["missing_cells"],
        "observed_support_population_sum": result["population_totals"]["observed_support_sum"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
