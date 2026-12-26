"""Compile planning-area NDVI summaries from a reviewed Sentinel-2 raster."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from pyproj import Transformer
from rasterio.features import geometry_mask  # type: ignore[import-untyped]
from rasterio.mask import mask as raster_mask  # type: ignore[import-untyped]
from shapely.geometry import shape
from shapely.ops import transform as transform_geometry


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compile_sentinel2_planning_area_ndvi(
    ndvi_path: str | Path,
    ndvi_report_path: str | Path,
    planning_areas_path: str | Path,
    boundary_path: str | Path,
    output_path: str | Path,
    *,
    area_id_field: str,
    force: bool = False,
) -> dict[str, Any]:
    """Summarise NDVI by planning polygon without converting missing values to zero."""
    raster_path, report_path = Path(ndvi_path), Path(ndvi_report_path)
    areas_path, boundary_file, output = map(Path, (planning_areas_path, boundary_path, output_path))
    output_meta = output.with_suffix(output.suffix + ".json")
    inputs = (raster_path, report_path, areas_path, boundary_file)
    for path in inputs:
        if not path.is_file():
            raise FileNotFoundError(path)
    if not area_id_field.strip():
        raise ValueError("area_id_field must not be empty")
    if not force and (output.exists() or output_meta.exists()):
        raise FileExistsError(f"Output exists: {output}; pass --force to replace it")

    ndvi_report = json.loads(report_path.read_text(encoding="utf-8"))
    if (
        ndvi_report.get("record_type") != "sentinel2_ndvi_processing"
        or ndvi_report.get("status") != "review_required"
        or ndvi_report.get("processing", {}).get("output_sha256") != _sha256(raster_path)
    ):
        raise ValueError("NDVI processing report does not verify the supplied raster")
    boundary_sidecar = boundary_file.with_suffix(boundary_file.suffix + ".json")
    area_sidecar = areas_path.with_suffix(areas_path.suffix + ".json")
    if not boundary_sidecar.is_file() or not area_sidecar.is_file():
        raise FileNotFoundError("Boundary and planning-area metadata sidecars are required")
    boundary_meta = json.loads(boundary_sidecar.read_text(encoding="utf-8"))
    area_meta = json.loads(area_sidecar.read_text(encoding="utf-8"))
    boundary_hash, areas_hash = _sha256(boundary_file), _sha256(areas_path)
    if boundary_meta.get("processing", {}).get("output_sha256") != boundary_hash:
        raise ValueError("Boundary checksum does not match its sidecar")
    if area_meta.get("processing", {}).get("output_sha256") != areas_hash:
        raise ValueError("Planning-area checksum does not match its sidecar")
    if boundary_meta.get("planning_areas", {}).get("output_sha256") != areas_hash:
        raise ValueError("Planning-area output checksum is not registered in the boundary metadata")
    if (
        boundary_meta.get("status")
        != "provisional_for_pipeline_development_and_initial_city_wide_screening"
    ):
        raise ValueError("Boundary is not the declared provisional boundary")
    area_doc = json.loads(areas_path.read_text(encoding="utf-8"))
    if area_doc.get("type") != "FeatureCollection" or not isinstance(
        area_doc.get("features"), list
    ):
        raise ValueError("Planning-area input must be a GeoJSON FeatureCollection")

    output_records: list[dict[str, Any]] = []
    with rasterio.open(raster_path) as raster:
        if raster.count != 1 or raster.crs is None or raster.nodata is None:
            raise ValueError("NDVI raster must have one band, a CRS and an explicit NoData value")
        tags = raster.tags(1)
        if tags.get("quantity") != "sentinel2_ndvi" or tags.get("units") != "unitless":
            raise ValueError("Raster tags do not identify unitless Sentinel-2 NDVI")
        for index, feature in enumerate(area_doc["features"]):
            properties = feature.get("properties")
            geometry_doc = feature.get("geometry")
            if not isinstance(properties, dict) or not isinstance(
                properties.get(area_id_field), (str, int)
            ):
                raise ValueError(f"Planning-area feature {index + 1} lacks {area_id_field}")
            area_id = str(properties[area_id_field]).strip()
            if not area_id:
                raise ValueError("Planning-area IDs must not be empty")
            if not isinstance(geometry_doc, dict):
                raise ValueError(f"Planning-area feature {index + 1} has no geometry")
            geometry = shape(geometry_doc)
            if (
                geometry.is_empty
                or not geometry.is_valid
                or geometry.geom_type not in {"Polygon", "MultiPolygon"}
            ):
                raise ValueError(f"Planning-area feature {index + 1} has invalid polygon geometry")
            source_crs = area_meta.get("processing", {}).get("output_crs")
            if not isinstance(source_crs, str) or not source_crs:
                raise ValueError("Planning-area sidecar must declare output CRS")
            transformer = Transformer.from_crs(source_crs, raster.crs, always_xy=True)
            projected = transform_geometry(transformer.transform, geometry)
            try:
                values, window_transform = raster_mask(
                    raster,
                    [projected.__geo_interface__],
                    crop=True,
                    all_touched=False,
                    filled=False,
                )
                inside = geometry_mask(
                    [projected.__geo_interface__],
                    out_shape=values[0].shape,
                    transform=window_transform,
                    invert=True,
                    all_touched=False,
                )
            except ValueError:
                values = np.ma.masked_all((1, 0, 0), dtype=np.float32)
                inside = np.zeros((0, 0), dtype=bool)
            data = np.asarray(values[0].data, dtype=np.float64)
            valid = (
                inside
                & ~np.ma.getmaskarray(values[0])
                & np.isfinite(data)
                & (data != raster.nodata)
            )
            total = int(inside.sum())
            sample = data[valid]
            count = int(sample.size)
            output_records.append(
                {
                    area_id_field: area_id,
                    "ndvi_mean": float(sample.mean()) if count else None,
                    "ndvi_median": float(np.median(sample)) if count else None,
                    "ndvi_p10": float(np.percentile(sample, 10)) if count else None,
                    "ndvi_p90": float(np.percentile(sample, 90)) if count else None,
                    "valid_pixel_count": count,
                    "polygon_pixel_count": total,
                    "valid_pixel_fraction": count / total if total else None,
                    "status": "review_required" if count else "no_valid_ndvi_pixels",
                    "interpretation": "spectral_vegetation_greenness_not_canopy_or_cooling",
                }
            )
    identifiers = [row[area_id_field] for row in output_records]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Planning-area identifiers must be unique")
    report: dict[str, Any] = {
        "record_type": "sentinel2_planning_area_ndvi_summary",
        "schema_version": "1.0",
        "status": "review_required",
        "geographic_unit": "planning_area",
        "area_id_field": area_id_field,
        "area_count": len(output_records),
        "created_at_utc": datetime.now(UTC).isoformat(),
        "provenance": {
            "ndvi_raster_sha256": _sha256(raster_path),
            "ndvi_processing_report_sha256": _sha256(report_path),
            "planning_areas_sha256": areas_hash,
            "planning_areas_metadata_sha256": _sha256(area_sidecar),
            "boundary_sha256": boundary_hash,
            "boundary_metadata_sha256": _sha256(boundary_sidecar),
            "scene_id": ndvi_report.get("scene", {}).get("item_id"),
            "acquired_at": ndvi_report.get("scene", {}).get("acquired_at"),
            "crs": "raster CRS; planning polygons transformed using pyproj",
        },
        "method": {
            "zonal_rule": "pixel centre inside polygon",
            "statistics": ["mean", "median", "p10", "p90"],
            "no_data_policy": "preserve missing values; never coerce to zero",
            "overlap_policy": "planning polygons are summarised independently",
        },
        "records": output_records,
        "limitations": [
            (
                "NDVI describes spectral vegetation greenness, not canopy cover, "
                "species, biomass, shade or cooling."
            ),
            (
                "Planning-area polygons inherit the provisional 2018 World Bank "
                "geography and are not confirmed current wards."
            ),
            (
                "A zero valid-pixel count means no valid raster pixels intersected "
                "the polygon, not zero vegetation."
            ),
            (
                "NDVI is not land-cover classification, land-surface temperature, "
                "air temperature or personal heat exposure."
            ),
            (
                "Single-scene summaries are not seasonal averages and require "
                "visual and scientific review."
            ),
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    temporary.replace(output)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndvi", required=True, type=Path)
    parser.add_argument("--ndvi-report", required=True, type=Path)
    parser.add_argument("--planning-areas", required=True, type=Path)
    parser.add_argument("--boundary", required=True, type=Path)
    parser.add_argument("--area-id-field", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = compile_sentinel2_planning_area_ndvi(
            args.ndvi,
            args.ndvi_report,
            args.planning_areas,
            args.boundary,
            args.output,
            area_id_field=args.area_id_field,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Sentinel-2 zonal NDVI compilation failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {"success": True, "area_count": result["area_count"], "status": result["status"]},
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
