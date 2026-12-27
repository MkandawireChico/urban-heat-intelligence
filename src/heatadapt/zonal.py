"""Summarise raster indicators within planning-area polygons."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.features import geometry_mask  # type: ignore[import-untyped]
from shapely.geometry import mapping  # type: ignore[import-untyped]


def summarise_raster_by_area(
    raster_path: str | Path,
    areas: Any,
    id_field: str,
) -> list[dict[str, str | int | float | None]]:
    """Calculate transparent per-area summaries for a single-band raster.

    Polygons are reprojected to the raster CRS. Pixel inclusion follows the
    raster cell-centre rule (all_touched=False). No interpolation or
    downscaling occurs. Valid fraction is valid raster pixels divided by
    raster pixels intersecting each polygon under this inclusion rule.
    """
    if areas.empty:
        raise ValueError("Planning-area layer contains no features")
    if areas.crs is None:
        raise ValueError("Planning-area layer must declare a CRS")
    if id_field not in areas.columns:
        raise ValueError(f"ID field {id_field!r} is missing from planning areas")
    identifiers = areas[id_field]
    if identifiers.isna().any():
        raise ValueError("Planning-area identifiers must not be null")
    if identifiers.astype(str).duplicated().any():
        raise ValueError("Planning-area identifiers must be unique")
    if areas.geometry.isna().any() or areas.geometry.is_empty.any():
        raise ValueError("Planning areas contain null or empty geometries")
    if not areas.geometry.is_valid.all():
        raise ValueError("Planning areas contain invalid geometries")
    allowed = {"Polygon", "MultiPolygon"}
    found = set(areas.geometry.geom_type.unique())
    if not found.issubset(allowed):
        raise ValueError(f"Planning areas must be polygons; found {sorted(found)}")

    summaries: list[dict[str, str | int | float | None]] = []
    with rasterio.open(raster_path) as dataset:
        if dataset.count != 1:
            raise ValueError("Indicator raster must contain exactly one band")
        if dataset.crs is None:
            raise ValueError("Indicator raster must declare a CRS")
        projected = areas.to_crs(dataset.crs)
        raster = dataset.read(1, masked=True)
        values = np.asarray(raster.data, dtype=np.float64)
        raster_invalid = np.ma.getmaskarray(raster) | ~np.isfinite(values)

        for identifier, geometry in zip(
            identifiers.astype(str).tolist(),
            projected.geometry.tolist(),
            strict=True,
        ):
            inside = geometry_mask(
                [mapping(geometry)],
                out_shape=(dataset.height, dataset.width),
                transform=dataset.transform,
                invert=True,
                all_touched=False,
            )
            inside_count = int(inside.sum())
            valid = inside & ~raster_invalid
            valid_values = values[valid]
            valid_count = int(valid_values.size)
            summaries.append(
                {
                    id_field: identifier,
                    "raster_crs": dataset.crs.to_string(),
                    "pixels_in_area": inside_count,
                    "valid_pixels": valid_count,
                    "valid_fraction": (valid_count / inside_count if inside_count else 0.0),
                    "mean": float(valid_values.mean()) if valid_count else None,
                    "median": float(np.median(valid_values)) if valid_count else None,
                    "p90": (float(np.percentile(valid_values, 90)) if valid_count else None),
                    "minimum": float(valid_values.min()) if valid_count else None,
                    "maximum": float(valid_values.max()) if valid_count else None,
                }
            )
    return summaries


def summarise_worldpop_population_by_area(
    raster_path: str | Path,
    areas: Any,
    id_field: str,
    *,
    boundary_file: str | Path | None = None,
    metadata_path: str | Path | None = None,
) -> list[dict[str, str | int | float | None]]:
    """Aggregate modelled WorldPop people-per-cell values by polygon.

    Uses a bounded raster window per polygon and the cell-centre inclusion
    rule. NoData and non-finite values are excluded; valid zero cells count
    as valid observations. The function does not allocate partial pixels,
    reproject the raster, interpolate values or infer missing population.
    """
    import hashlib
    import json

    from rasterio.errors import WindowError  # type: ignore[import-untyped]
    from rasterio.features import geometry_window  # type: ignore[import-untyped]
    from rasterio.windows import transform as window_transform  # type: ignore[import-untyped]

    if areas.empty:
        raise ValueError("Planning-area layer contains no features")
    if areas.crs is None:
        raise ValueError("Planning-area layer must declare a CRS")
    if id_field not in areas.columns:
        raise ValueError(f"ID field {id_field!r} is missing from planning areas")
    identifiers = areas[id_field]
    if identifiers.isna().any():
        raise ValueError("Planning-area identifiers must not be null")
    if identifiers.astype(str).duplicated().any():
        raise ValueError("Planning-area identifiers must be unique")
    if areas.geometry.isna().any() or areas.geometry.is_empty.any():
        raise ValueError("Planning areas contain null or empty geometries")
    if not areas.geometry.is_valid.all():
        raise ValueError("Planning areas contain invalid geometries")
    if not set(areas.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Planning areas must contain only Polygon or MultiPolygon features")

    def checksum(path: str | Path) -> str:
        digest = hashlib.sha256()
        with Path(path).open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    raster_hash = checksum(raster_path)
    boundary_hash = checksum(boundary_file) if boundary_file is not None else None
    sidecar: dict[str, Any] | None = None
    nested_metadata: dict[str, Any] = {}
    nested_request: dict[str, Any] = {}
    if metadata_path is not None:
        with Path(metadata_path).open(encoding="utf-8") as source:
            loaded = json.load(source)
        if not isinstance(loaded, dict):
            raise ValueError("WorldPop metadata sidecar must contain a JSON object")
        sidecar = loaded
        nested_metadata = sidecar.get("metadata")
        nested_request = sidecar.get("request")
        metadata = nested_metadata if isinstance(nested_metadata, dict) else {}
        request = nested_request if isinstance(nested_request, dict) else {}
        sidecar_checksum = (
            metadata.get("file_sha256")
            if isinstance(nested_metadata, dict)
            else sidecar.get("file_sha256")
        )
        if sidecar_checksum != raster_hash:
            raise ValueError("WorldPop sidecar checksum does not match raster bytes")
        population_layer = (
            request.get("layer")
            if isinstance(nested_request, dict)
            else sidecar.get("population_layer")
        )
        if isinstance(nested_request, dict) and population_layer != "population":
            raise ValueError("WorldPop sidecar does not identify the population layer")
        if not isinstance(nested_request, dict) and population_layer not in {
            "population",
            "constrained population count",
        }:
            raise ValueError("WorldPop sidecar does not identify the population layer")
        nested_source_boundary = sidecar.get("source_boundary")
        declared_boundary = (
            nested_source_boundary.get("sha256")
            if isinstance(nested_source_boundary, dict)
            else None
        )
        if boundary_hash is not None and declared_boundary is not None:
            if declared_boundary != boundary_hash:
                raise ValueError("Boundary file checksum does not match WorldPop sidecar")

    summaries: list[dict[str, str | int | float | None]] = []
    with rasterio.open(raster_path) as dataset:
        if dataset.count != 1:
            raise ValueError("WorldPop population raster must contain exactly one band")
        if dataset.crs is None or dataset.crs.to_epsg() != 4326:
            raise ValueError("WorldPop population raster must use EPSG:4326")
        if dataset.nodata is None:
            raise ValueError("WorldPop population raster must declare nodata")
        if dataset.dtypes[0] not in {"float32", "float64"}:
            raise ValueError("WorldPop population raster must use a floating-point dtype")
        projected = areas.to_crs(dataset.crs)
        for identifier, geometry in zip(
            identifiers.astype(str).tolist(),
            projected.geometry.tolist(),
            strict=True,
        ):
            try:
                window = geometry_window(dataset, [mapping(geometry)])
            except WindowError:
                window = None
            if window is None or window.width <= 0 or window.height <= 0:
                summaries.append(
                    {
                        id_field: identifier,
                        "status": "outside_raster",
                        "pixels_in_area": 0,
                        "valid_pixels": 0,
                        "nodata_pixels": 0,
                        "valid_fraction": None,
                        "population_estimate_people": None,
                        "zero_population_pixels": 0,
                        "minimum_cell_people": None,
                        "maximum_cell_people": None,
                        "raster_sha256": raster_hash,
                        "boundary_sha256": boundary_hash,
                        "data_year": (
                            nested_request.get("year")
                            if isinstance(nested_request, dict) and nested_request
                            else sidecar.get("data_year")
                        )
                        if sidecar
                        else None,
                        "resolution": (
                            nested_request.get("resolution")
                            if isinstance(nested_request, dict) and nested_request
                            else (
                                "100m"
                                if "100m" in str(sidecar.get("nominal_resolution", "")).lower()
                                or "100 m" in str(sidecar.get("nominal_resolution", "")).lower()
                                else sidecar.get("nominal_resolution")
                            )
                        )
                        if sidecar
                        else None,
                        "source_product": (
                            nested_metadata.get("data_source")
                            if isinstance(nested_metadata, dict) and nested_metadata
                            else (
                                f"{sidecar.get('provider')} {sidecar.get('release')}"
                                if sidecar.get("provider")
                                else sidecar.get("dataset_id")
                            )
                        )
                        if sidecar
                        else None,
                        "unit": "people_per_cell",
                    }
                )
                continue

            values_masked = dataset.read(1, window=window, masked=True).astype(np.float64)
            values = np.asarray(values_masked.data)
            raster_invalid = np.ma.getmaskarray(values_masked) | ~np.isfinite(values)
            inside = geometry_mask(
                [mapping(geometry)],
                out_shape=(int(window.height), int(window.width)),
                transform=window_transform(window, dataset.transform),
                invert=True,
                all_touched=False,
            )
            selected = inside & ~raster_invalid
            valid_values = values[selected]
            if np.any(valid_values < 0):
                raise ValueError(
                    f"WorldPop raster contains negative population values in area {identifier!r}"
                )
            pixel_count = int(inside.sum())
            valid_count = int(valid_values.size)
            summaries.append(
                {
                    id_field: identifier,
                    "status": "review_required" if valid_count else "no_valid_pixels",
                    "pixels_in_area": pixel_count,
                    "valid_pixels": valid_count,
                    "nodata_pixels": pixel_count - valid_count,
                    "valid_fraction": valid_count / pixel_count if pixel_count else None,
                    "population_estimate_people": (
                        float(valid_values.sum(dtype=np.float64)) if valid_count else None
                    ),
                    "zero_population_pixels": int(np.count_nonzero(valid_values == 0)),
                    "minimum_cell_people": float(valid_values.min()) if valid_count else None,
                    "maximum_cell_people": float(valid_values.max()) if valid_count else None,
                    "raster_sha256": raster_hash,
                    "boundary_sha256": boundary_hash,
                    "data_year": (
                        nested_request.get("year")
                        if isinstance(nested_request, dict) and nested_request
                        else sidecar.get("data_year")
                    )
                    if sidecar
                    else None,
                    "resolution": (
                        nested_request.get("resolution")
                        if isinstance(nested_request, dict) and nested_request
                        else (
                            "100m"
                            if "100m" in str(sidecar.get("nominal_resolution", "")).lower()
                            or "100 m" in str(sidecar.get("nominal_resolution", "")).lower()
                            else sidecar.get("nominal_resolution")
                        )
                    )
                    if sidecar
                    else None,
                    "source_product": (
                        nested_metadata.get("data_source")
                        if isinstance(nested_metadata, dict) and nested_metadata
                        else (
                            f"{sidecar.get('provider')} {sidecar.get('release')}"
                            if sidecar.get("provider")
                            else sidecar.get("dataset_id")
                        )
                    )
                    if sidecar
                    else None,
                    "unit": "people_per_cell",
                }
            )
    return summaries


def summarise_landsat_temperature_by_area(
    raster_path: str | Path,
    areas: Any,
    id_field: str,
    *,
    boundary_file: str | Path | None = None,
    minimum_valid_fraction: float | None = None,
) -> list[dict[str, str | int | float | None]]:
    """Summarise validated Landsat surface temperature by planning area.

    Requires a single-band Celsius LST raster produced by the project
    processing pipeline. Uses bounded per-polygon windows and cell-centre
    inclusion. Percentiles describe valid satellite surface-temperature
    pixels only; they are not air-temperature or human-exposure estimates.
    An optional operator-selected coverage threshold screens sparse results.
    It does not certify analytical fitness.
    """
    import hashlib

    from rasterio.errors import WindowError
    from rasterio.features import geometry_window
    from rasterio.windows import transform as window_transform

    if minimum_valid_fraction is not None and not 0.0 <= minimum_valid_fraction <= 1.0:
        raise ValueError("minimum_valid_fraction must be between 0 and 1")
    if areas.empty:
        raise ValueError("Planning-area layer contains no features")
    if areas.crs is None:
        raise ValueError("Planning-area layer must declare a CRS")
    if id_field not in areas.columns:
        raise ValueError(f"ID field {id_field!r} is missing from planning areas")
    identifiers = areas[id_field]
    if identifiers.isna().any():
        raise ValueError("Planning-area identifiers must not be null")
    if identifiers.astype(str).duplicated().any():
        raise ValueError("Planning-area identifiers must be unique")
    if areas.geometry.isna().any() or areas.geometry.is_empty.any():
        raise ValueError("Planning areas contain null or empty geometries")
    if not areas.geometry.is_valid.all():
        raise ValueError("Planning areas contain invalid geometries")
    if not set(areas.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Planning areas must contain only Polygon or MultiPolygon features")

    def checksum(path: str | Path) -> str:
        digest = hashlib.sha256()
        with Path(path).open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    raster_hash = checksum(raster_path)
    boundary_hash = checksum(boundary_file) if boundary_file is not None else None
    summaries: list[dict[str, str | int | float | None]] = []
    with rasterio.open(raster_path) as dataset:
        if dataset.count != 1:
            raise ValueError("Landsat temperature raster must contain exactly one band")
        if dataset.crs is None:
            raise ValueError("Landsat temperature raster must declare a CRS")
        if dataset.nodata is None:
            raise ValueError("Landsat temperature raster must declare NoData")
        if dataset.dtypes[0] not in {"float32", "float64"}:
            raise ValueError("Landsat temperature raster must use floating-point values")
        tags = dataset.tags(1)
        if tags.get("units") != "degrees_Celsius":
            raise ValueError(
                "Raster must declare units=degrees_Celsius from the LST processing pipeline"
            )
        if tags.get("quantity") != "satellite_land_surface_temperature":
            raise ValueError("Raster must identify satellite land-surface temperature")
        projected = areas.to_crs(dataset.crs)

        for identifier, geometry in zip(
            identifiers.astype(str).tolist(),
            projected.geometry.tolist(),
            strict=True,
        ):
            try:
                window = geometry_window(dataset, [mapping(geometry)])
            except WindowError:
                window = None
            if window is None or window.width <= 0 or window.height <= 0:
                summaries.append(
                    {
                        id_field: identifier,
                        "status": "outside_raster",
                        "pixels_in_area": 0,
                        "valid_pixels": 0,
                        "valid_fraction": None,
                        "mean_celsius": None,
                        "median_celsius": None,
                        "p10_celsius": None,
                        "p90_celsius": None,
                        "minimum_celsius": None,
                        "maximum_celsius": None,
                        "raster_sha256": raster_hash,
                        "boundary_sha256": boundary_hash,
                        "units": "degrees_Celsius",
                    }
                )
                continue

            masked = dataset.read(1, window=window, masked=True)
            values = np.asarray(masked.data, dtype=np.float64)
            invalid = np.ma.getmaskarray(masked) | ~np.isfinite(values)
            inside = geometry_mask(
                [mapping(geometry)],
                out_shape=(int(window.height), int(window.width)),
                transform=window_transform(window, dataset.transform),
                invert=True,
                all_touched=False,
            )
            selected = inside & ~invalid
            valid_values = values[selected]
            pixels = int(inside.sum())
            valid_count = int(valid_values.size)
            valid_fraction = valid_count / pixels if pixels else None
            status = "no_valid_pixels"
            if valid_count:
                status = (
                    "insufficient_coverage"
                    if minimum_valid_fraction is not None
                    and valid_fraction is not None
                    and valid_fraction < minimum_valid_fraction
                    else "review_required"
                )
            summaries.append(
                {
                    id_field: identifier,
                    "status": status,
                    "minimum_valid_fraction": minimum_valid_fraction,
                    "pixels_in_area": pixels,
                    "valid_pixels": valid_count,
                    "valid_fraction": valid_fraction,
                    "mean_celsius": float(valid_values.mean()) if valid_count else None,
                    "median_celsius": float(np.median(valid_values)) if valid_count else None,
                    "p10_celsius": (
                        float(np.percentile(valid_values, 10)) if valid_count else None
                    ),
                    "p90_celsius": (
                        float(np.percentile(valid_values, 90)) if valid_count else None
                    ),
                    "minimum_celsius": float(valid_values.min()) if valid_count else None,
                    "maximum_celsius": float(valid_values.max()) if valid_count else None,
                    "raster_sha256": raster_hash,
                    "boundary_sha256": boundary_hash,
                    "units": "degrees_Celsius",
                }
            )
    return summaries
