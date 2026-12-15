"""Conservative alignment of population counts to an analysis raster grid."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from pyproj import CRS, Geod
from rasterio.enums import Resampling  # type: ignore[import-untyped]
from rasterio.warp import reproject, transform_bounds  # type: ignore[import-untyped]

POPULATION_NODATA = -99999.0


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _maximum_source_cell_dimensions_m(dataset: Any) -> tuple[float, float]:
    """Return conservative maximum geodesic source-cell width and height."""
    geod = Geod(ellps="WGS84")
    transform = dataset.transform
    maximum_width = 0.0
    maximum_height = 0.0
    for row in range(dataset.height):
        top = transform.f + row * transform.e
        bottom = top + transform.e
        left = transform.c
        right = left + transform.a
        _, _, width = geod.inv(left, top, right, top)
        _, _, height = geod.inv(left, top, left, bottom)
        maximum_width = max(maximum_width, abs(float(width)))
        maximum_height = max(maximum_height, abs(float(height)))
    return maximum_width, maximum_height


def _sum_valid_population(dataset: Any) -> tuple[float, int, int]:
    total = 0.0
    valid_cells = 0
    zero_cells = 0
    for _, window in dataset.block_windows(1):
        values = dataset.read(1, window=window, masked=True)
        data = np.asarray(values.data, dtype=np.float64)
        masked = np.ma.getmaskarray(values)
        if np.any(~masked & ~np.isfinite(data)):
            raise ValueError("Population raster contains non-finite unmasked values")
        valid = ~masked
        if np.any(data[valid] < 0):
            raise ValueError("Population raster contains negative valid values")
        total += float(data[valid].sum(dtype=np.float64))
        valid_cells += int(valid.sum())
        zero_cells += int(np.count_nonzero(data[valid] == 0))
    return total, valid_cells, zero_cells


def align_population_raster_to_grid(
    population_raster_path: str | Path,
    target_grid_path: str | Path,
    output_path: str | Path,
    *,
    population_metadata_path: str | Path,
    boundary_file: str | Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Align people-per-cell estimates to a target grid using sum resampling.

    The target raster supplies only the output CRS, transform, width and height.
    Its pixel values are not used. The full transformed source footprint must
    fit inside the target grid; otherwise alignment is rejected to prevent
    silent population loss. GDAL's sum resampling aggregates source cell totals
    onto same-resolution or coarser destination cells. Finer target grids are
    rejected because sum resampling would duplicate extensive values. The
    report compares source and destination sums.
    """
    source_path = Path(population_raster_path)
    target_path = Path(target_grid_path)
    output = Path(output_path)
    sidecar_path = Path(population_metadata_path)
    output_sidecar = output.with_suffix(output.suffix + ".json")
    if output.resolve() in {source_path.resolve(), target_path.resolve()}:
        raise ValueError("Output path must differ from both input rasters")
    if not source_path.is_file() or not target_path.is_file() or not sidecar_path.is_file():
        raise FileNotFoundError(
            "Population raster, target grid and population sidecar are required"
        )
    if not force and (output.exists() or output_sidecar.exists()):
        raise FileExistsError(f"Output raster or sidecar already exists: {output}")
    with sidecar_path.open(encoding="utf-8") as stream:
        sidecar = json.load(stream)
    if not isinstance(sidecar, dict):
        raise ValueError("Population metadata sidecar must contain a JSON object")
    metadata = sidecar.get("metadata")
    request = sidecar.get("request")
    if not isinstance(metadata, dict) or not isinstance(request, dict):
        raise ValueError("Population sidecar must contain metadata and request objects")
    if request.get("layer") != "population":
        raise ValueError("Population sidecar must identify the population layer")
    if not isinstance(metadata.get("data_source"), str):
        raise ValueError("Population sidecar must identify the population data source")
    source_hash = _sha256(source_path)
    if metadata.get("file_sha256") != source_hash:
        raise ValueError("Population sidecar checksum does not match source raster")
    if boundary_file is not None:
        boundary = sidecar.get("source_boundary")
        if not isinstance(boundary, dict) or boundary.get("sha256") != _sha256(boundary_file):
            raise ValueError("Boundary file checksum does not match population sidecar")

    output.parent.mkdir(parents=True, exist_ok=True)
    raster_temp: str | None = None
    sidecar_temp: str | None = None
    try:
        with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
            if source.count != 1 or target.count < 1:
                raise ValueError(
                    "Population source and target grid must each contain a raster band"
                )
            if source.crs is None or target.crs is None:
                raise ValueError("Both source population and target grid must declare a CRS")
            if source.crs.to_epsg() != 4326:
                raise ValueError("WorldPop source population raster must use EPSG:4326")
            if source.nodata is None:
                raise ValueError("Population source raster must declare NoData")
            if not math.isfinite(float(source.nodata)):
                raise ValueError("Population source raster NoData value must be finite")
            if source.dtypes[0] not in {"float32", "float64"}:
                raise ValueError("Population source raster must use floating-point values")
            source_transform = source.transform
            if (
                not np.isfinite(
                    [
                        source_transform.a,
                        source_transform.b,
                        source_transform.c,
                        source_transform.d,
                        source_transform.e,
                        source_transform.f,
                    ]
                ).all()
                or source_transform.a <= 0
                or source_transform.e >= 0
                or source_transform.b != 0
                or source_transform.d != 0
            ):
                raise ValueError("Population source grid must be finite, north-up and unrotated")
            if target.crs.is_geographic:
                raise ValueError("Target analysis grid must use a projected CRS")
            target_crs = CRS.from_user_input(target.crs)
            if not target_crs.axis_info or target_crs.axis_info[0].unit_conversion_factor != 1:
                raise ValueError("Target analysis grid must use metre-based projected units")
            transform = target.transform
            if (
                not np.isfinite(
                    [transform.a, transform.b, transform.c, transform.d, transform.e, transform.f]
                ).all()
                or transform.a <= 0
                or transform.e >= 0
                or transform.b != 0
                or transform.d != 0
            ):
                raise ValueError("Target grid must be finite, north-up and unrotated")
            target_cell_area = abs(transform.a * transform.e)
            maximum_source_width, maximum_source_height = (
                _maximum_source_cell_dimensions_m(source)
            )
            if (
                transform.a + 1e-8 < maximum_source_width
                or abs(transform.e) + 1e-8 < maximum_source_height
            ):
                raise ValueError(
                    "Target grid is finer than the WorldPop source cells. "
                    "Use a grid no finer in either dimension so sum resampling "
                    "aggregates population instead of duplicating source cell totals."
                )
            target_bounds = target.bounds
            source_bounds_target = transform_bounds(
                source.crs,
                target.crs,
                *source.bounds,
                densify_pts=21,
            )
            tolerance_x = abs(transform.a) * 1e-7
            tolerance_y = abs(transform.e) * 1e-7
            if (
                source_bounds_target[0] < target_bounds.left - tolerance_x
                or source_bounds_target[1] < target_bounds.bottom - tolerance_y
                or source_bounds_target[2] > target_bounds.right + tolerance_x
                or source_bounds_target[3] > target_bounds.top + tolerance_y
            ):
                raise ValueError(
                    "Target grid does not fully contain the transformed population "
                    "raster footprint; expand the target grid to avoid losing population"
                )
            source_total, source_valid, source_zero = _sum_valid_population(source)
            if source_valid == 0:
                raise ValueError("Population source raster contains no valid cells")
            profile = {
                "driver": "GTiff",
                "width": target.width,
                "height": target.height,
                "count": 1,
                "dtype": "float64",
                "crs": target.crs,
                "transform": target.transform,
                "nodata": POPULATION_NODATA,
                "compress": "deflate",
                "predictor": 3,
                "tiled": True,
            }
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=output.parent, prefix=f".{output.name}.", delete=False
            ) as temporary:
                raster_temp = temporary.name
            with rasterio.open(raster_temp, "w", **profile) as destination:
                destination.write(
                    np.full((target.height, target.width), POPULATION_NODATA, dtype=np.float64),
                    1,
                )
                reproject(
                    source=rasterio.band(source, 1),
                    destination=rasterio.band(destination, 1),
                    src_transform=source.transform,
                    src_crs=source.crs,
                    src_nodata=source.nodata,
                    dst_transform=target.transform,
                    dst_crs=target.crs,
                    dst_nodata=POPULATION_NODATA,
                    resampling=Resampling.sum,
                    init_dest_nodata=True,
                    num_threads=2,
                )
                destination.update_tags(
                    1,
                    quantity="modelled_population_people_per_cell",
                    units="people_per_cell",
                    resampling="sum",
                    source_population_sha256=source_hash,
                    source_population_crs=source.crs.to_string(),
                    target_grid_sha256=_sha256(target_path),
                    interpretation_limit=(
                        "Modelled population estimates redistributed by area-overlap "
                        "sum resampling; not census counts"
                    ),
                )
            with rasterio.open(raster_temp) as aligned:
                destination_total, destination_valid, destination_zero = _sum_valid_population(
                    aligned
                )
                conservation_error = destination_total - source_total
                relative_error = (
                    abs(conservation_error) / source_total
                    if source_total > 0
                    else abs(conservation_error)
                )
                if not math.isfinite(destination_total) or relative_error > 1e-5:
                    raise ValueError(
                        "Population sum conservation check failed: "
                        f"source={source_total}, aligned={destination_total}, "
                        f"relative_error={relative_error}"
                    )
                report = {
                    "record_type": "population_grid_alignment",
                    "method": "GDAL sum resampling of people-per-cell values",
                    "source_population_sha256": source_hash,
                    "target_grid_sha256": _sha256(target_path),
                    "source_crs": source.crs.to_string(),
                    "target_crs": target.crs.to_string(),
                    "source_width": source.width,
                    "source_height": source.height,
                    "target_width": target.width,
                    "target_height": target.height,
                    "target_pixel_width_m": abs(transform.a),
                    "target_pixel_height_m": abs(transform.e),
                    "maximum_source_cell_width_m": maximum_source_width,
                    "maximum_source_cell_height_m": maximum_source_height,
                    "target_cell_width_m": transform.a,
                    "target_cell_height_m": abs(transform.e),
                    "target_cell_area_m2": target_cell_area,
                    "source_population_sum_people": source_total,
                    "aligned_population_sum_people": destination_total,
                    "population_sum_difference_people": conservation_error,
                    "relative_population_sum_error": relative_error,
                    "source_valid_cells": source_valid,
                    "aligned_valid_cells": destination_valid,
                    "source_valid_zero_cells": source_zero,
                    "aligned_valid_zero_cells": destination_zero,
                    "source_nodata": source.nodata,
                    "destination_nodata": POPULATION_NODATA,
                    "resampling": "sum",
                    "full_source_footprint_contained": True,
                    "limitations": [
                        "Population values are modelled estimates, not census counts.",
                        "Sum resampling redistributes cell totals by spatial overlap; "
                        "it does not create new demographic information.",
                        "Target grid must fully contain the transformed source raster footprint.",
                        "Alignment does not validate source authority, temporal fitness "
                        "or boundary legality.",
                        "NoData remains distinct from valid zero population.",
                        "Grid alignment does not establish personal heat exposure or health risk.",
                    ],
                }
            updated_sidecar = dict(sidecar)
            updated_metadata = dict(metadata)
            updated_metadata.update(
                file_sha256=_sha256(raster_temp),
                file_bytes=Path(raster_temp).stat().st_size,
                data_source=metadata.get("data_source", "WorldPop") + " (sum-aligned)",
            )
            updated_sidecar["metadata"] = updated_metadata
            updated_sidecar["alignment"] = report
            updated_sidecar["alignment"]["output_sha256"] = updated_metadata["file_sha256"]
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=output.parent,
                prefix=f".{output_sidecar.name}.",
                delete=False,
            ) as temporary:
                sidecar_temp = temporary.name
                json.dump(updated_sidecar, temporary, indent=2, sort_keys=True)
                temporary.write("\n")
                temporary.flush()
                os.fsync(temporary.fileno())
        os.replace(raster_temp, output)
        raster_temp = None
        os.replace(sidecar_temp, output_sidecar)
        sidecar_temp = None
    finally:
        for temporary_path in (raster_temp, sidecar_temp):
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except FileNotFoundError:
                    pass

    report["output"] = str(output)
    report["output_sidecar"] = str(output_sidecar)
    report["output_sha256"] = updated_metadata["file_sha256"]
    return report
