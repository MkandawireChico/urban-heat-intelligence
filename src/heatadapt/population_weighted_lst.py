"""Population-weighted satellite surface-temperature screening."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.errors import WindowError  # type: ignore[import-untyped]
from rasterio.features import geometry_mask, geometry_window  # type: ignore[import-untyped]
from rasterio.windows import transform as window_transform  # type: ignore[import-untyped]
from shapely.geometry import mapping  # type: ignore[import-untyped]


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def summarise_population_weighted_lst_by_area(
    population_raster_path: str | Path,
    lst_raster_path: str | Path,
    areas: Any,
    id_field: str,
    *,
    population_metadata_path: str | Path,
    boundary_file: str | Path | None = None,
) -> list[dict[str, str | int | float | None]]:
    """Calculate population-weighted satellite LST on an identical raster grid.

    Both rasters must already share the exact CRS, dimensions and affine
    transform. The population sidecar must identify a WorldPop population
    layer and match the population raster checksum. No resampling, reprojection,
    imputation or partial-cell allocation is performed.

    The weighted mean is sum(population_cell * LST_cell) / sum(population_cell)
    over jointly valid cells whose centres fall inside each polygon. It is a
    spatial screening indicator, not personal, indoor or air-temperature
    exposure and not a health-risk estimate.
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
    if not set(areas.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Planning areas must contain only Polygon or MultiPolygon features")

    population_hash = _sha256(population_raster_path)
    boundary_hash = _sha256(boundary_file) if boundary_file is not None else None
    with Path(population_metadata_path).open(encoding="utf-8") as source:
        sidecar = json.load(source)
    if not isinstance(sidecar, dict):
        raise ValueError("Population metadata sidecar must contain a JSON object")
    metadata = sidecar.get("metadata")
    request = sidecar.get("request")
    if not isinstance(metadata, dict) or not isinstance(request, dict):
        raise ValueError("Population sidecar must contain metadata and request objects")
    if metadata.get("file_sha256") != population_hash:
        raise ValueError("Population sidecar checksum does not match raster bytes")
    if request.get("layer") != "population":
        raise ValueError("Population sidecar must identify the population layer")
    if boundary_hash is not None:
        source_boundary = sidecar.get("source_boundary")
        if not isinstance(source_boundary, dict):
            raise ValueError("Population sidecar does not record source boundary provenance")
        declared_boundary = source_boundary.get("sha256")
        if declared_boundary != boundary_hash:
            raise ValueError("Boundary file checksum does not match population sidecar")

    results: list[dict[str, str | int | float | None]] = []
    with (
        rasterio.open(population_raster_path) as population,
        rasterio.open(lst_raster_path) as temperature,
    ):
        if population.count != 1 or temperature.count != 1:
            raise ValueError("Population and LST rasters must each contain one band")
        if population.crs is None or temperature.crs is None:
            raise ValueError("Both rasters must declare a CRS")
        if population.dtypes[0] not in {"float32", "float64"}:
            raise ValueError("Population raster must use floating-point values")
        if temperature.dtypes[0] not in {"float32", "float64"}:
            raise ValueError("LST raster must use floating-point values")
        if population.nodata is None or temperature.nodata is None:
            raise ValueError("Both rasters must declare NoData")
        tags = temperature.tags(1)
        if tags.get("units") != "degrees_Celsius":
            raise ValueError("LST raster must declare units=degrees_Celsius")
        if tags.get("quantity") != "satellite_land_surface_temperature":
            raise ValueError("LST raster must identify satellite land-surface temperature")
        if (
            population.crs != temperature.crs
            or population.width != temperature.width
            or population.height != temperature.height
            or population.transform != temperature.transform
        ):
            raise ValueError(
                "Population and LST rasters must have exactly matching CRS, dimensions "
                "and transform; prepare and document alignment before analysis"
            )

        lst_hash = _sha256(lst_raster_path)
        projected = areas.to_crs(population.crs)
        for identifier, geometry in zip(
            identifiers.astype(str).tolist(),
            projected.geometry.tolist(),
            strict=True,
        ):
            try:
                window = geometry_window(population, [mapping(geometry)])
            except WindowError:
                window = None
            if window is None or window.width <= 0 or window.height <= 0:
                results.append(
                    {
                        id_field: identifier,
                        "status": "no_raster_pixels",
                        "pixels_in_area": 0,
                        "valid_population_pixels": 0,
                        "joint_valid_pixels": 0,
                        "valid_population_people": None,
                        "represented_population_people": None,
                        "population_support_fraction": None,
                        "population_weighted_lst_celsius": None,
                        "population_raster_sha256": population_hash,
                        "lst_raster_sha256": lst_hash,
                        "boundary_sha256": boundary_hash,
                        "population_data_year": request.get("year"),
                        "temperature_units": "degrees_Celsius",
                    }
                )
                continue

            window_shape = (int(window.height), int(window.width))
            inside = geometry_mask(
                [mapping(geometry)],
                out_shape=window_shape,
                transform=window_transform(window, population.transform),
                invert=True,
                all_touched=False,
            )
            pop_masked = population.read(1, window=window, masked=True)
            lst_masked = temperature.read(1, window=window, masked=True)
            pop_values = np.asarray(pop_masked.data, dtype=np.float64)
            lst_values = np.asarray(lst_masked.data, dtype=np.float64)
            pop_valid = inside & ~np.ma.getmaskarray(pop_masked) & np.isfinite(pop_values)
            lst_valid = inside & ~np.ma.getmaskarray(lst_masked) & np.isfinite(lst_values)
            if np.any(pop_values[pop_valid] < 0):
                raise ValueError(
                    f"Population raster contains negative values in area {identifier!r}"
                )
            joint = pop_valid & lst_valid
            valid_population = pop_values[pop_valid]
            represented_population = pop_values[joint]
            valid_people = float(valid_population.sum(dtype=np.float64))
            represented_people = float(represented_population.sum(dtype=np.float64))
            joint_count = int(joint.sum())
            weighted_mean = None
            if represented_people > 0:
                weighted_mean = float(
                    np.sum(
                        pop_values[joint] * lst_values[joint],
                        dtype=np.float64,
                    )
                    / represented_people
                )
            if not pop_valid.any():
                status = "no_valid_population"
            elif not joint.any():
                status = "no_joint_valid_pixels"
            elif represented_people == 0:
                status = "zero_population_support"
            else:
                status = "review_required"

            results.append(
                {
                    id_field: identifier,
                    "status": status,
                    "pixels_in_area": int(inside.sum()),
                    "valid_population_pixels": int(pop_valid.sum()),
                    "joint_valid_pixels": joint_count,
                    "zero_population_pixels": int(np.count_nonzero(pop_values[pop_valid] == 0)),
                    "valid_population_people": valid_people if pop_valid.any() else None,
                    "represented_population_people": represented_people,
                    "population_support_fraction": (
                        represented_people / valid_people if valid_people > 0 else None
                    ),
                    "population_weighted_lst_celsius": weighted_mean,
                    "population_raster_sha256": population_hash,
                    "lst_raster_sha256": _sha256(lst_raster_path),
                    "boundary_sha256": boundary_hash,
                    "population_data_year": request.get("year"),
                    "temperature_units": "degrees_Celsius",
                    "pixel_inclusion_rule": "cell_centre_all_touched_false",
                }
            )
    return results
