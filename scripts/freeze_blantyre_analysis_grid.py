#!/usr/bin/env python3
"""Build the frozen 100 m Blantyre planning-area grid and centre-in-polygon mask."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask

from heatadapt.analysis_grid import create_analysis_grid

BOUNDARY = Path("data/boundaries/processed/blantyre_wards_2018.geojson")
SIDECAR = Path("data/boundaries/processed/blantyre_wards_2018.geojson.json")
EXPECTED_BOUNDARY_SHA256 = "16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291"
EXPECTED_SIDECAR_SHA256 = "773d7dfa334d5522a93ffc62c8073ff5396015d7"
EXPECTED_FEATURES = 26
EXPECTED_ID_FIELD = "CODE"
TARGET_CRS = "EPSG:32736"
RESOLUTION_M = 100.0


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_mask(boundary_path: Path, grid_path: Path, mask_path: Path) -> dict[str, Any]:
    frame = gpd.read_file(boundary_path)
    with rasterio.open(grid_path) as grid:
        projected = frame.to_crs(grid.crs)
        dissolved = projected.geometry.union_all()
        inside = geometry_mask(
            [dissolved],
            out_shape=(grid.height, grid.width),
            transform=grid.transform,
            all_touched=False,
            invert=True,
        )
        profile = grid.profile.copy()
        profile.update(driver="GTiff", count=1, dtype="uint8", nodata=0, compress="deflate")
        mask_path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(mask_path, "w", **profile) as output:
            output.write(inside.astype(np.uint8), 1)
            output.update_tags(
                role="study_area_mask",
                value_1="cell centre falls inside dissolved union of 26 provisional planning areas",
                value_0="cell centre falls outside dissolved planning-area union",
                source_boundary_sha256=sha256(boundary_path),
                target_crs=TARGET_CRS,
                resolution_m=str(RESOLUTION_M),
                all_touched="false",
            )
        return {
            "file": mask_path.as_posix(),
            "sha256": sha256(mask_path),
            "inside_cells": int(inside.sum()),
            "outside_cells": int(inside.size - inside.sum()),
            "total_cells": int(inside.size),
            "inside_area_km2_cell_count_approx": float(inside.sum() * RESOLUTION_M * RESOLUTION_M / 1_000_000),
            "mask_rule": "cell centre within dissolved union; all_touched=false",
        }


def freeze(output_dir: Path, boundary_path: Path, sidecar_path: Path) -> dict[str, Any]:
    if not boundary_path.is_file() or not sidecar_path.is_file():
        raise FileNotFoundError("The preserved World Bank boundary and metadata sidecar are required")
    boundary_hash = sha256(boundary_path)
    if boundary_hash != EXPECTED_BOUNDARY_SHA256:
        raise ValueError(f"Unexpected planning-area boundary checksum: {boundary_hash}")
    sidecar_hash = sha256(sidecar_path)
    if sidecar_hash != EXPECTED_SIDECAR_SHA256:
        raise ValueError(f"Unexpected planning-area sidecar checksum: {sidecar_hash}")
    metadata = json.loads(sidecar_path.read_text(encoding="utf-8"))
    if metadata.get("source", {}).get("provider") != "World Bank Data Catalog":
        raise ValueError("Boundary source provider does not match the frozen source record")
    if metadata.get("processing", {}).get("feature_count") != EXPECTED_FEATURES:
        raise ValueError("Boundary metadata does not declare 26 planning areas")

    frame = gpd.read_file(boundary_path)
    if len(frame) != EXPECTED_FEATURES or frame.crs is None or frame.crs.to_epsg() != 4326:
        raise ValueError("Expected 26-feature EPSG:4326 planning-area GeoJSON")
    if EXPECTED_ID_FIELD not in frame.columns:
        raise ValueError(f"Required stable source identifier field {EXPECTED_ID_FIELD!r} is missing")
    if frame[EXPECTED_ID_FIELD].isna().any() or frame[EXPECTED_ID_FIELD].astype(str).duplicated().any():
        raise ValueError("Planning-area CODE identifiers must be present and unique")
    if frame.geometry.isna().any() or frame.geometry.is_empty.any() or not frame.geometry.is_valid.all():
        raise ValueError("Planning-area geometries must be non-empty and valid")
    if not set(frame.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Planning-area geometry must be polygonal")

    output_dir.mkdir(parents=True, exist_ok=True)
    grid_path = output_dir / "blantyre_analysis_grid_100m_epsg32736.tif"
    mask_path = output_dir / "blantyre_study_area_mask_100m_epsg32736.tif"
    grid_report = create_analysis_grid(
        boundary_path,
        grid_path,
        target_crs=TARGET_CRS,
        resolution_m=RESOLUTION_M,
        origin_x=0.0,
        origin_y=0.0,
        buffer_m=0.0,
    )
    mask_report = build_mask(boundary_path, grid_path, mask_path)

    projected = frame.to_crs(TARGET_CRS)
    dissolved = projected.geometry.union_all()
    report: dict[str, Any] = {
        "schema_version": "1.0.0",
        "record_type": "frozen_blantyre_analysis_geography_and_grid",
        "status": "frozen_for_reproducible_city_wide_screening_not_authoritative_ward_analysis",
        "review_date": "2026-12-31",
        "analysis_geography": {
            "source": "World Bank Malawi City Extents, dataset 0042046",
            "source_url": "https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents",
            "source_archive_sha256": metadata["source"]["archive_sha256"],
            "boundary_file": boundary_path.as_posix(),
            "boundary_sha256": boundary_hash,
            "boundary_sidecar_sha256": sidecar_hash,
            "source_crs": "EPSG:4326",
            "feature_count": len(frame),
            "stable_identifier_field": EXPECTED_ID_FIELD,
            "stable_identifiers": sorted(frame[EXPECTED_ID_FIELD].astype(str).tolist()),
            "classification": "26 provisional planning areas",
            "dissolved_union_area_km2_epsg32736": float(dissolved.area / 1_000_000),
            "boundary_authority": "not confirmed as current legal or planning boundary",
        },
        "separate_statistical_geography": {
            "source": "NSO 2018 Blantyre City census reference",
            "ward_count": 23,
            "status": "separate reference geography; no crosswalk or population join approved",
            "population_join_to_planning_areas": False,
        },
        "grid": {
            "crs": TARGET_CRS,
            "linear_units": "metres",
            "resolution_m": RESOLUTION_M,
            "origin_x": 0.0,
            "origin_y": 0.0,
            "buffer_m": 0.0,
            "alignment": "north-up; bounds snapped outward to 100 m multiples from origin (0,0)",
            "bounds": grid_report["bounds"],
            "width": grid_report["width"],
            "height": grid_report["height"],
            "pixel_count": grid_report["pixel_count"],
            "transform": grid_report["transform"],
            "template_file": grid_path.as_posix(),
            "template_sha256": grid_report["output_sha256"],
            "mask": mask_report,
        },
        "resolution_rationale": {
            "selected_nominal_resolution_m": 100,
            "coarsest_core_input": "WorldPop 2024 R2025A v1, 3 arc-second population-count grid, approximately 100 m",
            "other_inputs": [
                "Landsat 8/9 Collection 2 Level-2 surface temperature, nominal 30 m",
                "Sentinel-2 Level-2A B04/B08, 10 m",
                "ESA WorldCover 2021 v200, 10 m",
            ],
            "reason": "A 100 m target avoids presenting the approximately 100 m population product at artificial 10 m or 30 m precision. Finer inputs are aggregated to the shared grid with variable-appropriate methods.",
            "caveat": "WorldPop uses a 3 arc-second geographic grid, so its native cell dimensions vary with latitude and are not exactly 100 m square in EPSG:32736. The 100 m projected grid is a common analytical target, not a claim of exact source-grid congruence.",
        },
        "resampling_and_aggregation_policy": {
            "population_counts": "Use area-weighted conservative remapping where source cells cross target cells; preserve total counts over the same valid footprint. Do not use bilinear interpolation on counts.",
            "continuous_lst_ndvi": "Use valid-pixel-aware area-weighted aggregation or average to 100 m; propagate NoData and report valid source-pixel fraction per target cell.",
            "categorical_worldcover": "Use area fractions by class or majority class with tie handling; do not bilinearly interpolate class codes.",
            "qa_and_masks": "Use nearest-neighbour or conservative logical aggregation appropriate to each QA flag; document per product.",
            "boundary_mask": "Cell-centre inclusion within dissolved 26-area union; keep full rectangular grid template and separate mask."
        },
        "limitations": [
            "The grid supports reproducible city-wide screening on a provisional boundary only.",
            "It does not establish legal boundary authority, ward identity or a crosswalk to NSO census wards.",
            "The 23 NSO ward population records are not joined or allocated to the 26 planning areas.",
            "A 100 m grid does not imply 100 m positional or thematic accuracy.",
            "Landsat land-surface temperature is not air, indoor, personal or clinical heat risk.",
            "The template's constant values are not measurements; the mask is a separate binary geography layer.",
            "The 100 m grid is not suitable for claims finer than the source support or for parcel/building-scale decisions."
        ],
    }
    report_path = output_dir / "blantyre_analysis_geography_grid_freeze.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["freeze_record_file"] = report_path.as_posix()
    report["freeze_record_sha256"] = sha256(report_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", type=Path, default=BOUNDARY)
    parser.add_argument("--sidecar", type=Path, default=SIDECAR)
    parser.add_argument("--output-dir", type=Path, default=Path("build/phase2-prompt6"))
    args = parser.parse_args()
    result = freeze(args.output_dir, args.boundary, args.sidecar)
    print(json.dumps({
        "status": result["status"],
        "planning_areas": result["analysis_geography"]["feature_count"],
        "nso_wards_separate": result["separate_statistical_geography"]["ward_count"],
        "grid": result["grid"],
        "freeze_record_sha256": result["freeze_record_sha256"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
