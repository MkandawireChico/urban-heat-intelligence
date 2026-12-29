from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject, transform_geom


def _valid_mask_on_grid(
    path: Path,
    *,
    shape: tuple[int, int],
    transform: rasterio.Affine,
    crs: rasterio.crs.CRS,
) -> tuple[np.ndarray, dict[str, Any]]:
    with rasterio.open(path) as source:
        if source.crs is None:
            raise ValueError(f"Raster has no declared CRS: {path}")
        source_mask = (source.read_masks(1) > 0).astype(np.uint8)
        destination = np.zeros(shape, dtype=np.uint8)
        reproject(
            source=source_mask,
            destination=destination,
            src_transform=source.transform,
            src_crs=source.crs,
            src_nodata=0,
            dst_transform=transform,
            dst_crs=crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
            init_dest_nodata=True,
        )
        metadata = {
            "path": str(path),
            "crs": source.crs.to_string() if source.crs else None,
            "width": source.width,
            "height": source.height,
            "transform": list(source.transform)[:6],
            "bounds": list(source.bounds),
            "nodata": source.nodata,
            "source_valid_pixels": int(source_mask.sum()),
            "source_valid_fraction": float(source_mask.mean()),
        }
    return destination > 0, metadata


def _fraction(numerator: int, denominator: int) -> float:
    return float(numerator / denominator) if denominator else 0.0


def run_probe(
    *,
    scene_id: str,
    scene_dir: Path,
    boundary_path: Path,
    grid_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    boundary_document = json.loads(boundary_path.read_text(encoding="utf-8"))
    geometries = [
        feature["geometry"]
        for feature in boundary_document.get("features", [])
        if isinstance(feature, dict) and isinstance(feature.get("geometry"), dict)
    ]
    if not geometries:
        raise ValueError("Study boundary has no usable GeoJSON geometries")

    with rasterio.open(grid_path) as grid:
        grid_shape = (grid.height, grid.width)
        grid_transform = grid.transform
        grid_crs = grid.crs
        profile = grid.profile.copy()
    if grid_crs is None:
        raise ValueError("Diagnostic grid has no CRS")

    projected_geometries = [
        transform_geom("EPSG:4326", grid_crs, geometry)
        for geometry in geometries
    ]
    study_mask = geometry_mask(
        projected_geometries,
        out_shape=grid_shape,
        transform=grid_transform,
        invert=True,
        all_touched=False,
    )
    study_pixels = int(study_mask.sum())
    if study_pixels == 0:
        raise ValueError("Study boundary does not overlap the diagnostic grid")

    bands: dict[str, np.ndarray] = {}
    metadata: dict[str, Any] = {}
    for key, filename in (
        ("st_b10", "lwir11.tif"),
        ("st_emis", "emis.tif"),
        ("st_emsd", "emsd.tif"),
    ):
        mask, details = _valid_mask_on_grid(
            scene_dir / filename,
            shape=grid_shape,
            transform=grid_transform,
            crs=grid_crs,
        )
        bands[key] = mask & study_mask
        metadata[key] = details

    st = bands["st_b10"]
    emis = bands["st_emis"]
    emsd = bands["st_emsd"]
    report = {
        "record_type": "landsat_emissivity_support_probe",
        "status": "diagnostic_only_not_scientific_approval",
        "scene_id": scene_id,
        "study_area_pixels": study_pixels,
        "bands": {
            key: {
                **metadata[key],
                "valid_pixels_in_study_area": int(mask.sum()),
                "valid_fraction_of_study_area": _fraction(int(mask.sum()), study_pixels),
            }
            for key, mask in bands.items()
        },
        "overlap": {
            "st_b10_and_emissivity_pixels": int((st & emis).sum()),
            "st_b10_without_emissivity_pixels": int((st & ~emis).sum()),
            "emissivity_without_st_b10_pixels": int((emis & ~st).sum()),
            "st_b10_and_emissivity_stdev_pixels": int((st & emsd).sum()),
            "st_b10_and_emissivity_fraction": _fraction(int((st & emis).sum()), int(st.sum())),
        },
        "interpretation_limits": [
            "This single-scene probe tests spatial mask agreement only.",
            "A matching emissivity and ST_B10 mask supports an emissivity-data-gap explanation but does not prove the upstream ASTER GED cause.",
            "No cloud, uncertainty or analytical-readiness thresholds are changed.",
            "The 30 m output grid does not represent the native thermal measurement resolution.",
            "Land-surface temperature is not air temperature or personal heat exposure.",
        ],
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    mask_profile = profile.copy()
    mask_profile.update(driver="GTiff", count=1, dtype="uint8", nodata=0, compress="deflate")
    for key, mask in bands.items():
        with rasterio.open(output_dir / f"{key}_support.tif", "w", **mask_profile) as target:
            target.write(mask.astype(np.uint8), 1)
    report_path = output_dir / "landsat_emissivity_support_probe.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Landsat ST_B10 and emissivity masks.")
    parser.add_argument("--scene-id", required=True)
    parser.add_argument("--scene-dir", type=Path, required=True)
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--grid", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = run_probe(
        scene_id=args.scene_id,
        scene_dir=args.scene_dir,
        boundary_path=args.boundary,
        grid_path=args.grid,
        output_dir=args.output_dir,
    )
    print(json.dumps(report["overlap"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
