"""Audit native ASTER GED emissivity support against Landsat ST masks."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject, transform_geom


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_mask(path: Path, *, positive_only: bool = False) -> tuple[np.ndarray, dict[str, Any]]:
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError(f"Raster has no CRS: {path}")
        values = src.read(1)
        mask = src.read_masks(1) > 0
        if positive_only:
            mask &= values > 0
        metadata = {
            "path": str(path),
            "sha256": _sha256(path),
            "crs": src.crs.to_string(),
            "width": src.width,
            "height": src.height,
            "transform": list(src.transform)[:6],
            "bounds": list(src.bounds),
            "resolution": [abs(src.transform.a), abs(src.transform.e)],
            "nodata": src.nodata,
            "valid_pixels": int(mask.sum()),
        }
        return mask, metadata


def _project_mask(
    source_mask: np.ndarray,
    source_path: Path,
    target_path: Path,
) -> tuple[np.ndarray, dict[str, Any]]:
    with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
        projected = np.zeros((target.height, target.width), dtype=np.uint8)
        reproject(
            source=source_mask.astype(np.uint8),
            destination=projected,
            src_transform=source.transform,
            src_crs=source.crs,
            src_nodata=0,
            dst_transform=target.transform,
            dst_crs=target.crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
            init_dest_nodata=True,
        )
        return projected > 0, {
            "crs": target.crs.to_string(),
            "width": target.width,
            "height": target.height,
            "transform": list(target.transform)[:6],
        }


def _safe_fraction(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def audit(
    *,
    boundary_path: Path,
    ged_band13_path: Path,
    ged_band14_path: Path,
    ged_num_obs_path: Path,
    landsat_st_b10_path: Path,
    landsat_st_emis_path: Path,
    output_path: Path,
) -> dict[str, Any]:
    boundary_doc = json.loads(boundary_path.read_text(encoding="utf-8"))
    geometries = [
        feature["geometry"]
        for feature in boundary_doc.get("features", [])
        if isinstance(feature, dict) and isinstance(feature.get("geometry"), dict)
    ]
    if not geometries:
        raise ValueError("Boundary GeoJSON contains no polygon geometry")

    b13, m13 = _read_mask(ged_band13_path, positive_only=True)
    b14, m14 = _read_mask(ged_band14_path, positive_only=True)
    observations, mobs = _read_mask(ged_num_obs_path, positive_only=True)
    with rasterio.open(ged_band13_path) as native:
        native_crs = native.crs
        native_transform = native.transform
        native_shape = (native.height, native.width)
    for path in (ged_band14_path, ged_num_obs_path):
        with rasterio.open(path) as candidate:
            if (
                candidate.crs != native_crs
                or candidate.transform != native_transform
                or (candidate.height, candidate.width) != native_shape
            ):
                raise ValueError(f"ASTER GED rasters are not aligned to Band 13: {path}")

    projected_geometries = [
        transform_geom("EPSG:4326", native_crs, geometry) for geometry in geometries
    ]
    native_aoi = geometry_mask(
        projected_geometries,
        out_shape=native_shape,
        transform=native_transform,
        invert=True,
        all_touched=False,
    )
    ged_joint = b13 & b14 & observations & native_aoi
    ged_band13_only = b13 & native_aoi
    ged_band14_only = b14 & native_aoi
    ged_obs_only = observations & native_aoi

    landsat_b10, landsat_meta = _read_mask(landsat_st_b10_path)
    landsat_emis, emis_meta = _read_mask(landsat_st_emis_path)
    with rasterio.open(landsat_st_b10_path) as target:
        landsat_aoi_geometries = [
            transform_geom("EPSG:4326", target.crs, geometry) for geometry in geometries
        ]
        landsat_aoi = geometry_mask(
            landsat_aoi_geometries,
            out_shape=(target.height, target.width),
            transform=target.transform,
            invert=True,
            all_touched=False,
        )
    with rasterio.open(landsat_st_b10_path) as st_source, rasterio.open(landsat_st_emis_path) as emis_source:
        if (
            st_source.crs != emis_source.crs
            or st_source.transform != emis_source.transform
            or st_source.width != emis_source.width
            or st_source.height != emis_source.height
        ):
            raise ValueError("Landsat ST_B10 and ST_EMIS rasters are not aligned to the same grid")
    if landsat_b10.shape != landsat_emis.shape:
        raise ValueError("Landsat ST_B10 and ST_EMIS rasters have different shapes")
    if not np.array_equal(landsat_b10, landsat_emis):
        raise ValueError("Landsat ST_B10 and ST_EMIS source masks differ")

    ged_on_landsat, landsat_grid = _project_mask(
        ged_joint, ged_band13_path, landsat_st_b10_path
    )
    b10_aoi = landsat_b10 & landsat_aoi
    emis_aoi = landsat_emis & landsat_aoi
    ged_aoi = ged_on_landsat & landsat_aoi
    both = ged_aoi & b10_aoi
    ged_without_lst = ged_aoi & ~b10_aoi
    lst_without_ged = b10_aoi & ~ged_aoi
    report = {
        "schema_version": "1.0.0",
        "record_type": "aster_ged_landsat_emissivity_support_audit",
        "status": "diagnostic_only_causal_attribution_not_proven",
        "study_boundary": {
            "path": str(boundary_path),
            "sha256": _sha256(boundary_path),
        },
        "aster_ged_native": {
            "dataset": "NASA/ASTER_GED/AG100_003",
            "band13": m13,
            "band14": m14,
            "num_obs": mobs,
            "native_aoi_cells": int(native_aoi.sum()),
            "band13_valid_aoi_cells": int(ged_band13_only.sum()),
            "band14_valid_aoi_cells": int(ged_band14_only.sum()),
            "num_obs_positive_aoi_cells": int(ged_obs_only.sum()),
            "joint_valid_cells": int(ged_joint.sum()),
            "joint_valid_fraction_of_native_aoi": _safe_fraction(
                int(ged_joint.sum()), int(native_aoi.sum())
            ),
            "validity_rule": "source raster mask valid and stored value > 0 for both emissivity bands; source mask valid and num_obs > 0",
        },
        "landsat_scene": {
            "st_b10": landsat_meta,
            "st_emis": emis_meta,
            "aoi_cells": int(landsat_aoi.sum()),
            "st_b10_valid_aoi_cells": int(b10_aoi.sum()),
            "st_emis_valid_aoi_cells": int(emis_aoi.sum()),
            "st_b10_st_emis_masks_equal": True,
        },
        "cross_grid_comparison": {
            "aster_ged_support_nearest_projected_to_landsat_grid": True,
            "landsat_grid": landsat_grid,
            "ged_support_cells_on_landsat_grid": int(ged_aoi.sum()),
            "both_ged_and_st_b10_cells": int(both.sum()),
            "ged_support_without_st_b10_cells": int(ged_without_lst.sum()),
            "st_b10_without_ged_support_cells": int(lst_without_ged.sum()),
            "fraction_of_st_b10_valid_cells_with_ged_support": _safe_fraction(
                int(both.sum()), int(b10_aoi.sum())
            ),
            "fraction_of_ged_support_cells_with_st_b10": _safe_fraction(
                int(both.sum()), int(ged_aoi.sum())
            ),
            "interpretation": (
                "Nearest-neighbour projection is a footprint comparison only. "
                "It does not create 30 m emissivity information or establish causality."
            ),
        },
        "limits": [
            "ASTER GED emissivity is a climatological ancillary input, not a contemporaneous Landsat observation.",
            "Spatial agreement or disagreement does not prove the cause of Landsat ST fill values.",
            "The cross-grid comparison uses nearest-neighbour mask projection and is not a native-resolution accuracy assessment.",
            "No missing thermal values are filled, and no Landsat product is promoted to analytical readiness.",
            "Landsat land-surface temperature is not air temperature, indoor temperature, personal exposure or clinical heat risk.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--ged-band13", type=Path, required=True)
    parser.add_argument("--ged-band14", type=Path, required=True)
    parser.add_argument("--ged-num-obs", type=Path, required=True)
    parser.add_argument("--landsat-st-b10", type=Path, required=True)
    parser.add_argument("--landsat-st-emis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(
        boundary_path=args.boundary,
        ged_band13_path=args.ged_band13,
        ged_band14_path=args.ged_band14,
        ged_num_obs_path=args.ged_num_obs,
        landsat_st_b10_path=args.landsat_st_b10,
        landsat_st_emis_path=args.landsat_st_emis,
        output_path=args.output,
    )
    print(json.dumps({
        "native_ged_valid_fraction": result["aster_ged_native"]["joint_valid_fraction_of_native_aoi"],
        "landsat_st_b10_valid_cells": result["landsat_scene"]["st_b10_valid_aoi_cells"],
        "fraction_of_st_b10_with_ged_support": result["cross_grid_comparison"]["fraction_of_st_b10_valid_cells_with_ged_support"],
        "status": result["status"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
