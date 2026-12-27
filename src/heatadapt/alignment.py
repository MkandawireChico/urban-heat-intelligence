"""Assess spatial compatibility between a raster grid and planning-area polygons."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from pyproj import CRS, Transformer
from rasterio.errors import WindowError  # type: ignore[import-untyped]
from rasterio.features import geometry_mask, geometry_window  # type: ignore[import-untyped]
from rasterio.transform import xy  # type: ignore[import-untyped]
from rasterio.windows import transform as window_transform  # type: ignore[import-untyped]
from shapely.geometry import Polygon, mapping
from shapely.ops import transform as transform_geometry


def assess_raster_boundary_compatibility(
    raster_path: str | Path,
    areas: Any,
    id_field: str,
) -> dict[str, Any]:
    """Report CRS, grid and polygon footprint compatibility without changing inputs.

    Vector geometries are transformed in memory to the raster CRS for spatial
    comparison, then to EPSG:6933 for area ratios. Raster pixels are never
    resampled, shifted, clipped or rewritten.
    """
    if areas.empty:
        raise ValueError("Planning-area layer contains no features")
    if areas.crs is None:
        raise ValueError("Planning-area layer must declare a CRS")
    if id_field not in areas.columns:
        raise ValueError(f"ID field {id_field!r} is missing from planning areas")
    identifiers = areas[id_field]
    if identifiers.isna().any() or identifiers.astype(str).duplicated().any():
        raise ValueError("Planning-area identifiers must be non-null and unique")
    if areas.geometry.isna().any() or areas.geometry.is_empty.any():
        raise ValueError("Planning areas contain null or empty geometries")
    if not areas.geometry.is_valid.all():
        raise ValueError("Planning areas contain invalid geometries")
    if not set(areas.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Planning areas must contain only Polygon or MultiPolygon features")

    with rasterio.open(raster_path) as dataset:
        if dataset.crs is None:
            raise ValueError("Raster must declare a CRS")
        if dataset.width <= 0 or dataset.height <= 0:
            raise ValueError("Raster dimensions must be positive")
        transform = dataset.transform
        if not all(
            value == value
            for value in (
                transform.a,
                transform.b,
                transform.c,
                transform.d,
                transform.e,
                transform.f,
            )
        ):
            raise ValueError("Raster affine transform contains non-finite values")
        if transform.a == 0 or transform.e == 0:
            raise ValueError("Raster pixel dimensions must be non-zero")

        raster_crs = CRS.from_user_input(dataset.crs)
        boundary_crs = CRS.from_user_input(areas.crs)
        projected_areas = areas.to_crs(dataset.crs)
        corners = [
            xy(transform, 0, 0, offset="ul"),
            xy(transform, 0, dataset.width, offset="ul"),
            xy(transform, dataset.height, dataset.width, offset="ul"),
            xy(transform, dataset.height, 0, offset="ul"),
        ]
        footprint = Polygon(corners)
        if footprint.is_empty or not footprint.is_valid or footprint.area <= 0:
            raise ValueError("Raster affine transform does not define a valid footprint")

        to_equal_area = Transformer.from_crs(dataset.crs, "EPSG:6933", always_xy=True)
        raster_footprint_equal_area = transform_geometry(to_equal_area.transform, footprint)
        area_results: list[dict[str, Any]] = []
        for identifier, geometry in zip(
            identifiers.astype(str).tolist(),
            projected_areas.geometry.tolist(),
            strict=True,
        ):
            area_equal_area = transform_geometry(to_equal_area.transform, geometry)
            total_area = float(area_equal_area.area)
            overlap_area = float(area_equal_area.intersection(raster_footprint_equal_area).area)
            fraction = min(1.0, max(0.0, overlap_area / total_area)) if total_area > 0 else None
            if fraction is None or fraction == 0:
                status = "outside_raster"
            elif fraction < 1.0 - 1e-9:
                status = "partial_coverage"
            else:
                status = "within_raster"
            # Inspect valid pixels independently from geometric footprint overlap.
            # A polygon can lie inside the raster extent while many cells are NoData.
            try:
                window = geometry_window(dataset, [geometry])
            except WindowError:
                window = None
            if window is None or window.width <= 0 or window.height <= 0:
                pixel_count = 0
                valid_count = 0
            else:
                masked = dataset.read(1, window=window, masked=True)
                values = np.asarray(masked.data)
                invalid = np.ma.getmaskarray(masked) | ~np.isfinite(values)
                inside = geometry_mask(
                    [mapping(geometry)],
                    out_shape=(int(window.height), int(window.width)),
                    transform=window_transform(window, transform),
                    invert=True,
                    all_touched=False,
                )
                pixel_count = int(inside.sum())
                valid_count = int((inside & ~invalid).sum())

            valid_fraction = valid_count / pixel_count if pixel_count else None
            if pixel_count == 0:
                valid_data_status = "no_raster_pixels"
            elif valid_count == 0:
                valid_data_status = "no_valid_pixels"
            elif valid_count < pixel_count:
                valid_data_status = "incomplete_valid_data"
            else:
                valid_data_status = "complete_valid_data"

            area_results.append(
                {
                    id_field: identifier,
                    "status": status,
                    "area_coverage_fraction": fraction,
                    "area_sq_m": total_area,
                    "overlap_area_sq_m": overlap_area,
                    "pixels_in_area": pixel_count,
                    "valid_pixels": valid_count,
                    "nodata_or_nonfinite_pixels": pixel_count - valid_count,
                    "valid_pixel_fraction": valid_fraction,
                    "valid_data_status": valid_data_status,
                    "pixel_inclusion_rule": "cell_centre_all_touched_false",
                }
            )

        areas_with_valid_data = sum(
            item["valid_data_status"] in {"complete_valid_data", "incomplete_valid_data"}
            for item in area_results
        )
        valid_data_assessment = (
            "hold"
            if areas_with_valid_data == 0
            else "review_required"
            if any(item["valid_data_status"] != "complete_valid_data" for item in area_results)
            else "complete"
        )
        all_covered = all(item["status"] == "within_raster" for item in area_results)
        any_overlap = any(item["status"] != "outside_raster" for item in area_results)
        north_up = transform.b == 0 and transform.d == 0 and transform.a > 0 and transform.e < 0
        same_crs = raster_crs.equals(boundary_crs)
        alignment_status = (
            "hold"
            if not any_overlap
            else "aligned"
            if same_crs and all_covered and north_up
            else "review_required"
        )
        return {
            "record_type": "raster_boundary_compatibility",
            "alignment_status": alignment_status,
            "raster": {
                "width": dataset.width,
                "height": dataset.height,
                "band_count": dataset.count,
                "crs": raster_crs.to_string(),
                "bounds": [
                    dataset.bounds.left,
                    dataset.bounds.bottom,
                    dataset.bounds.right,
                    dataset.bounds.top,
                ],
                "transform": list(transform)[:6],
                "pixel_size": [transform.a, transform.e],
                "north_up_grid": north_up,
                "nodata": dataset.nodata,
            },
            "boundary": {
                "crs": boundary_crs.to_string(),
                "feature_count": len(area_results),
                "reprojected_in_memory_for_comparison": not same_crs,
            },
            "crs_matches": same_crs,
            "areas": area_results,
            "valid_data_assessment": valid_data_assessment,
            "areas_with_valid_data": areas_with_valid_data,
            "limitations": [
                (
                    "Vector reprojection is performed in memory for comparison only; "
                    "source files are unchanged."
                ),
                "No raster reprojection, resampling, shifting or clipping is performed.",
                (
                    "Area coverage uses EPSG:6933 footprint geometry. Valid-pixel coverage is "
                    "a separate band-1 cell-centre diagnostic."
                ),
                (
                    "Valid-pixel coverage excludes masks, NoData and non-finite values. It "
                    "does not measure representativeness or spatially patterned missingness."
                ),
                (
                    "Aligned grids do not establish source authority, positional accuracy, "
                    "temporal comparability or analytical fitness."
                ),
                (
                    "An aligned result is a spatial compatibility finding only, not approval "
                    "for analysis."
                ),
            ],
        }
