"""Aggregate quality-masked Landsat LST onto a coarser analysis grid."""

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
from pyproj import CRS
from rasterio.enums import Resampling  # type: ignore[import-untyped]
from rasterio.warp import reproject  # type: ignore[import-untyped]


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def aggregate_landsat_lst_to_grid(
    lst_raster_path: str | Path,
    target_grid_path: str | Path,
    output_path: str | Path,
    *,
    minimum_valid_fraction: float | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Aggregate Celsius LST to an equal-CRS, same-or-coarser target grid.

    Temperature uses GDAL average resampling. A companion raster reports the
    fraction of source pixel support with valid temperature in each target
    cell. The operation does not reproject, extrapolate or infer missing data.
    """
    source_path = Path(lst_raster_path)
    target_path = Path(target_grid_path)
    output = Path(output_path)
    coverage_output = output.with_name(f"{output.stem}_valid_fraction{output.suffix}")
    sidecar_output = output.with_suffix(output.suffix + ".json")
    inputs = {source_path.resolve(), target_path.resolve()}
    outputs = {output.resolve(), coverage_output.resolve(), sidecar_output.resolve()}
    if len(outputs) != 3 or outputs.intersection(inputs):
        raise ValueError("Output paths must be distinct from each other and all inputs")
    if minimum_valid_fraction is not None and (
        not math.isfinite(minimum_valid_fraction)
        or not 0 < minimum_valid_fraction <= 1
    ):
        raise ValueError("minimum_valid_fraction must be greater than 0 and at most 1")
    if not source_path.is_file() or not target_path.is_file():
        raise FileNotFoundError("LST source raster and target analysis grid are required")
    if not force and any(path.exists() for path in (output, coverage_output, sidecar_output)):
        raise FileExistsError("One or more LST aggregation outputs already exist")

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_paths: list[str] = []
    try:
        with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
            if source.count != 1 or target.count < 1:
                raise ValueError("LST source and target grid must each contain a raster band")
            if source.crs is None or target.crs is None:
                raise ValueError("LST source and target grid must declare a CRS")
            if source.crs != target.crs:
                raise ValueError(
                    "LST source and target grid CRS must match; reproject separately "
                    "with documented provenance before aggregation"
                )
            if source.crs.is_geographic:
                raise ValueError("LST aggregation requires a projected CRS")
            if source.nodata is None or not math.isfinite(float(source.nodata)):
                raise ValueError("LST source must declare a finite NoData value")
            if source.dtypes[0] not in {"float32", "float64"}:
                raise ValueError("LST source must use floating-point values")
            tags = source.tags(1)
            if tags.get("units") != "degrees_Celsius":
                raise ValueError("LST source must declare units=degrees_Celsius")
            if tags.get("quantity") != "satellite_land_surface_temperature":
                raise ValueError("LST source must identify satellite land-surface temperature")

            source_transform = source.transform
            target_transform = target.transform
            for transform, label in (
                (source_transform, "LST source"),
                (target_transform, "target"),
            ):
                values = [
                    transform.a,
                    transform.b,
                    transform.c,
                    transform.d,
                    transform.e,
                    transform.f,
                ]
                if (
                    not np.isfinite(values).all()
                    or transform.a <= 0
                    or transform.e >= 0
                    or transform.b != 0
                    or transform.d != 0
                ):
                    raise ValueError(f"{label} grid must be finite, north-up and unrotated")
            target_crs = CRS.from_user_input(target.crs)
            if not target_crs.axis_info or target_crs.axis_info[0].unit_conversion_factor != 1:
                raise ValueError("Target analysis grid must use metre-based projected units")
            source_cell_area = abs(source_transform.a * source_transform.e)
            target_cell_area = abs(target_transform.a * target_transform.e)
            if (
                target_transform.a + 1e-8 < source_transform.a
                or abs(target_transform.e) + 1e-8 < abs(source_transform.e)
            ):
                raise ValueError(
                    "Target grid is finer than the Landsat source. "
                    "The target must not be finer in either dimension; this operation "
                    "aggregates LST and does not upsample it."
                )
            tolerance_x = abs(target_transform.a) * 1e-7
            tolerance_y = abs(target_transform.e) * 1e-7
            source_bounds = source.bounds
            target_bounds = target.bounds
            if (
                target_bounds.left < source_bounds.left - tolerance_x
                or target_bounds.bottom < source_bounds.bottom - tolerance_y
                or target_bounds.right > source_bounds.right + tolerance_x
                or target_bounds.top > source_bounds.top + tolerance_y
            ):
                raise ValueError(
                    "Target grid extends beyond the LST source footprint; "
                    "restrict the analysis grid to the observed raster footprint"
                )

            profile = target.profile.copy()
            profile.update(
                driver="GTiff",
                count=1,
                dtype="float32",
                nodata=-9999.0,
                compress="deflate",
                predictor=3,
            )
            coverage_profile = profile.copy()
            coverage_profile.update(dtype="float32", nodata=-9999.0)
            with tempfile.NamedTemporaryFile(
                dir=output.parent, prefix=f".{output.name}.", delete=False
            ) as temporary:
                temperature_temp = temporary.name
            temporary_paths.append(temperature_temp)
            with tempfile.NamedTemporaryFile(
                dir=output.parent, prefix=f".{coverage_output.name}.", delete=False
            ) as temporary:
                coverage_temp = temporary.name
            temporary_paths.append(coverage_temp)

            valid_temp: str | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    dir=output.parent, prefix=".lst_validity.", delete=False
                ) as temporary:
                    valid_temp = temporary.name
                temporary_paths.append(valid_temp)
                validity_profile = source.profile.copy()
                validity_profile.update(
                    driver="GTiff",
                    count=1,
                    dtype="uint8",
                    nodata=None,
                    compress="deflate",
                    predictor=2,
                )
                with rasterio.open(valid_temp, "w", **validity_profile) as validity:
                    valid_source_pixels = 0
                    invalid_source_pixels = 0
                    for _, window in source.block_windows(1):
                        values = source.read(1, window=window, masked=True)
                        data = np.asarray(values.data, dtype=np.float64)
                        masked = np.ma.getmaskarray(values)
                        if np.any(~masked & ~np.isfinite(data)):
                            raise ValueError("LST contains non-finite unmasked values")
                        valid = ~masked
                        validity.write(valid.astype(np.uint8), 1, window=window)
                        valid_source_pixels += int(valid.sum())
                        invalid_source_pixels += int(valid.size - valid.sum())
                if valid_source_pixels == 0:
                    raise ValueError("LST source contains no valid temperature pixels")

                with (
                    rasterio.open(temperature_temp, "w", **profile) as temperature_dst,
                    rasterio.open(coverage_temp, "w", **coverage_profile) as coverage_dst,
                    rasterio.open(valid_temp) as validity_src,
                ):
                    temperature_values = np.full(
                        (target.height, target.width), -9999.0, dtype=np.float32,
                    )
                    coverage_values = np.full(
                        (target.height, target.width), -9999.0, dtype=np.float32,
                    )
                    reproject(
                        source=rasterio.band(source, 1),
                        destination=temperature_values,
                        src_transform=source.transform,
                        src_crs=source.crs,
                        src_nodata=source.nodata,
                        dst_transform=target.transform,
                        dst_crs=target.crs,
                        dst_nodata=-9999.0,
                        resampling=Resampling.average,
                        init_dest_nodata=True,
                        num_threads=2,
                    )
                    reproject(
                        source=rasterio.band(validity_src, 1),
                        destination=coverage_values,
                        src_transform=validity_src.transform,
                        src_crs=validity_src.crs,
                        dst_transform=target.transform,
                        dst_crs=target.crs,
                        dst_nodata=-9999.0,
                        resampling=Resampling.average,
                        init_dest_nodata=True,
                        num_threads=2,
                    )
                    coverage_valid = (
                        np.isfinite(coverage_values)
                        & (coverage_values >= 0)
                        & (coverage_values <= 1)
                    )
                    any_valid_support = coverage_valid & (coverage_values > 0)
                    if not any_valid_support.any():
                        raise ValueError(
                            "No target analysis cells have valid Landsat temperature support"
                        )
                    accepted = any_valid_support.copy()
                    if minimum_valid_fraction is not None:
                        accepted &= coverage_values >= minimum_valid_fraction
                    temperature_values[~accepted] = -9999.0
                    temperature_dst.write(temperature_values, 1)
                    temperature_dst.write_mask(accepted.astype(np.uint8) * 255)
                    coverage_values[~coverage_valid] = -9999.0
                    coverage_dst.write(coverage_values, 1)
                    coverage_dst.write_mask(coverage_valid.astype(np.uint8) * 255)
                    accepted_values = temperature_values[accepted]
                    report = {
                        "record_type": "landsat_lst_grid_aggregation",
                        "method": "GDAL average resampling of valid Celsius LST pixels",
                        "source_lst_sha256": _sha256(source_path),
                        "target_grid_sha256": _sha256(target_path),
                        "source_dataset_tags": source.tags(),
                        "source_band_tags": tags,
                        "source_crs": source.crs.to_string(),
                        "target_crs": target.crs.to_string(),
                        "source_width": source.width,
                        "source_height": source.height,
                        "target_width": target.width,
                        "target_height": target.height,
                        "source_pixel_area_m2": source_cell_area,
                        "target_pixel_area_m2": target_cell_area,
                        "source_pixel_width_m": source_transform.a,
                        "source_pixel_height_m": abs(source_transform.e),
                        "target_pixel_width_m": target_transform.a,
                        "target_pixel_height_m": abs(target_transform.e),
                        "source_valid_pixels": valid_source_pixels,
                        "source_invalid_pixels": invalid_source_pixels,
                        "target_valid_pixels": int(accepted.sum()),
                        "target_valid_fraction": (
                            float(accepted.sum()) / (target.width * target.height)
                            if target.width * target.height
                            else 0.0
                        ),
                        "target_cells_with_any_valid_support": int(
                            (coverage_valid & (coverage_values > 0)).sum()
                        ),
                        "minimum_valid_fraction": minimum_valid_fraction,
                        "minimum_observed_valid_fraction": (
                            float(coverage_values[coverage_valid].min())
                            if coverage_valid.any()
                            else None
                        ),
                        "maximum_observed_valid_fraction": (
                            float(coverage_values[coverage_valid].max())
                            if coverage_valid.any()
                            else None
                        ),
                        "minimum_temperature_celsius": (
                            float(accepted_values.min()) if accepted_values.size else None
                        ),
                        "maximum_temperature_celsius": (
                            float(accepted_values.max()) if accepted_values.size else None
                        ),
                        "valid_fraction_semantics": (
                            "fraction of source raster pixel support valid within each target cell"
                        ),
                        "limitations": [
                            "Values are satellite land-surface temperature, not air or "
                            "personal exposure.",
                            "Average resampling is an area-support aggregation, not "
                            "population weighting.",
                            "NoData support is excluded; coverage fraction must be reviewed.",
                            "No reprojection, extrapolation, gap filling or cloud "
                            "correction is performed.",
                            "The target grid must be no finer in either dimension and "
                            "contained in the source footprint.",
                        ],
                    }
                    temperature_dst.update_tags(**source.tags())
                    temperature_dst.update_tags(1, **tags)
                    temperature_dst.update_tags(
                        1,
                        units="degrees_Celsius",
                        quantity="satellite_land_surface_temperature",
                        aggregation="average",
                        source_lst_sha256=report["source_lst_sha256"],
                        target_grid_sha256=report["target_grid_sha256"],
                        minimum_valid_fraction=(
                            str(minimum_valid_fraction)
                            if minimum_valid_fraction is not None
                            else "not_applied"
                        ),
                        interpretation_limit=(
                            "Aggregated satellite land-surface temperature; "
                            "not air temperature or personal heat exposure"
                        ),
                    )
                    coverage_dst.update_tags(
                        1,
                        units="fraction",
                        quantity="valid_source_pixel_support_fraction",
                        aggregation="average_of_binary_validity",
                    )
            finally:
                if valid_temp is not None and valid_temp in temporary_paths:
                    try:
                        os.unlink(valid_temp)
                    except FileNotFoundError:
                        pass
                    temporary_paths.remove(valid_temp)

        output_hash = _sha256(temperature_temp)
        coverage_hash = _sha256(coverage_temp)
        report.update(
            output_lst_sha256=output_hash,
            output_coverage_sha256=coverage_hash,
            output_lst=output.name,
            output_coverage=coverage_output.name,
        )
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output.parent,
            prefix=f".{sidecar_output.name}.",
            delete=False,
        ) as temporary:
            sidecar_temp = temporary.name
            temporary_paths.append(sidecar_temp)
            json.dump(report, temporary, indent=2, sort_keys=True)
            temporary.write("\n")
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temperature_temp, output)
        temporary_paths.remove(temperature_temp)
        os.replace(coverage_temp, coverage_output)
        temporary_paths.remove(coverage_temp)
        os.replace(sidecar_temp, sidecar_output)
        temporary_paths.remove(sidecar_temp)
    finally:
        for path in temporary_paths:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass

    report["output"] = str(output)
    report["coverage_output"] = str(coverage_output)
    report["sidecar"] = str(sidecar_output)
    return report
