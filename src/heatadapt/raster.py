"""File-level Landsat Collection 2 raster processing.

The function writes a single-band land-surface temperature GeoTIFF in Celsius.
It preserves the input grid and CRS; reprojection and clipping are separate steps.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]

from heatadapt.landsat import (
    KELVIN_TO_CELSIUS,
    LANDSAT_C2_EXCLUDED_QA_PIXEL_BITS,
    LANDSAT_C2_FILL_VALUE,
    LANDSAT_C2_ST_OFFSET_K,
    LANDSAT_C2_ST_SCALE,
)

OUTPUT_NODATA = -9999.0


def process_landsat_surface_temperature(
    st_band_path: str | Path,
    qa_pixel_path: str | Path,
    output_path: str | Path,
    qa_radsat_path: str | Path | None = None,
    st_qa_path: str | Path | None = None,
    max_st_uncertainty_kelvin: float | None = None,
) -> dict[str, int | float | str]:
    """Convert Landsat ST and QA GeoTIFFs into a masked Celsius GeoTIFF.

    Inputs must be single-band rasters on the same grid. The output retains
    their CRS, transform and dimensions. Non-zero QA_RADSAT values are masked
    when that band is supplied. No reprojection, clipping or scene selection
    takes place here.
    """
    output = Path(output_path)
    input_paths = [Path(st_band_path), Path(qa_pixel_path)]
    if qa_radsat_path is not None:
        input_paths.append(Path(qa_radsat_path))
    if st_qa_path is not None:
        input_paths.append(Path(st_qa_path))
    if max_st_uncertainty_kelvin is not None:
        if not np.isfinite(max_st_uncertainty_kelvin) or max_st_uncertainty_kelvin < 0:
            raise ValueError("max_st_uncertainty_kelvin must be finite and non-negative")
        if st_qa_path is None:
            raise ValueError("st_qa_path is required when an ST_QA threshold is supplied")
    if output.resolve() in {path.resolve() for path in input_paths}:
        raise ValueError("Output path must differ from every input path")

    with (
        rasterio.open(st_band_path) as st_src,
        rasterio.open(qa_pixel_path) as qa_src,
    ):
        if st_src.count != 1 or qa_src.count != 1:
            raise ValueError("ST_B10 and QA_PIXEL inputs must each contain one band")
        _require_matching_grid(st_src, qa_src, "QA_PIXEL")
        if st_src.crs is None:
            raise ValueError("Input rasters must declare a CRS")

        st_band = st_src.read(1, masked=True)
        qa_band = qa_src.read(1, masked=True)
        st_dn = np.asarray(st_band.data)
        qa_pixel = np.asarray(qa_band.data)
        invalid = (
            np.ma.getmaskarray(st_band)
            | np.ma.getmaskarray(qa_band)
            | ~np.isfinite(st_dn)
            | ~np.isfinite(qa_pixel)
            | (st_dn == LANDSAT_C2_FILL_VALUE)
            | ((qa_pixel.astype(np.uint32) & LANDSAT_C2_EXCLUDED_QA_PIXEL_BITS) != 0)
        )
        if st_qa_path is not None:
            with rasterio.open(st_qa_path) as st_qa_src:
                if st_qa_src.count != 1:
                    raise ValueError("ST_QA input must contain one band")
                _require_matching_grid(st_src, st_qa_src, "ST_QA")
                st_qa_band = st_qa_src.read(1, masked=True)
                st_qa_values = np.asarray(st_qa_band.data, dtype=np.float32)
                st_qa_invalid = (
                    np.ma.getmaskarray(st_qa_band) | ~np.isfinite(st_qa_values)
                )
                if max_st_uncertainty_kelvin is not None:
                    uncertainty_kelvin = st_qa_values * 0.01
                    invalid |= st_qa_invalid | (
                        uncertainty_kelvin > max_st_uncertainty_kelvin
                    )

        if qa_radsat_path is not None:
            with rasterio.open(qa_radsat_path) as qa_radsat_src:
                if qa_radsat_src.count != 1:
                    raise ValueError("QA_RADSAT input must contain one band")
                _require_matching_grid(st_src, qa_radsat_src, "QA_RADSAT")
                saturation_band = qa_radsat_src.read(1, masked=True)
                invalid |= (
                    np.ma.getmaskarray(saturation_band)
                    | (np.asarray(saturation_band.data) != 0)
                )

        temperature_c = (
            st_dn.astype(np.float32) * LANDSAT_C2_ST_SCALE
            + LANDSAT_C2_ST_OFFSET_K
            - KELVIN_TO_CELSIUS
        ).astype(np.float32)
        temperature_c[invalid] = OUTPUT_NODATA

        profile = st_src.profile.copy()
        profile.update(
            driver="GTiff",
            count=1,
            dtype="float32",
            nodata=OUTPUT_NODATA,
            compress="deflate",
            predictor=3,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(output, "w", **profile) as destination:
            destination.write(temperature_c, 1)
            destination.write_mask((~invalid).astype(np.uint8) * 255)
            destination.update_tags(
                1,
                units="degrees_Celsius",
                quantity="satellite_land_surface_temperature",
                source_product="Landsat Collection 2 Level-2",
                source_band="ST_B10 or ST_B6",
                scale_factor=str(LANDSAT_C2_ST_SCALE),
                additive_offset_kelvin=str(LANDSAT_C2_ST_OFFSET_K),
                kelvin_to_celsius_offset=str(KELVIN_TO_CELSIUS),
                masked_qa_pixel_bits="0,1,2,3,4,5",
                qa_radsat_applied=str(qa_radsat_path is not None).lower(),
                st_qa_threshold_applied=str(max_st_uncertainty_kelvin is not None).lower(),
                st_qa_threshold_kelvin=(
                    str(max_st_uncertainty_kelvin)
                    if max_st_uncertainty_kelvin is not None
                    else "not_applied"
                ),
                st_qa_scale_factor_kelvin="0.01",
                interpretation_limit=(
                    "Land-surface temperature at satellite overpass; "
                    "not air temperature or personal heat exposure"
                ),
            )

        valid_count = int((~invalid).sum())
        total_count = int(invalid.size)
        valid_values = temperature_c[~invalid]
        return {
            "output": str(output),
            "width": int(st_src.width),
            "height": int(st_src.height),
            "valid_pixels": valid_count,
            "masked_pixels": total_count - valid_count,
            "valid_fraction": valid_count / total_count if total_count else 0.0,
            "minimum_celsius": float(valid_values.min()) if valid_count else float("nan"),
            "maximum_celsius": float(valid_values.max()) if valid_count else float("nan"),
        }


def _require_matching_grid(
    reference: Any,
    candidate: Any,
    label: str,
) -> None:
    if (
        reference.width != candidate.width
        or reference.height != candidate.height
        or reference.transform != candidate.transform
        or reference.crs != candidate.crs
    ):
        raise ValueError(f"{label} raster must match the ST raster grid and CRS")


def inspect_worldpop_population_raster(
    raster_path: str | Path,
    *,
    expected_total_population: float | None = None,
    expected_bounds: tuple[float, float, float, float] | None = None,
) -> dict[str, Any]:
    """Inspect a WorldPop people-per-cell raster using bounded-memory windows.

    NoData cells are excluded from population sums. Valid zero cells remain
    valid observations and are counted separately. The function does not
    reproject, resample, clip or infer population in missing cells. A checksum
    is calculated from the original file bytes.
    """
    import hashlib

    path = Path(raster_path)
    if expected_total_population is not None and (
        not np.isfinite(expected_total_population) or expected_total_population < 0
    ):
        raise ValueError("expected_total_population must be finite and not negative")
    if expected_bounds is not None:
        west, south, east, north = expected_bounds
        if (
            not all(np.isfinite(value) for value in expected_bounds)
            or west >= east
            or south >= north
            or west < -180
            or east > 180
            or south < -90
            or north > 90
        ):
            raise ValueError("expected_bounds must be ordered WGS84 bounds")

    digest = hashlib.sha256()
    with path.open("rb") as source_file:
        for chunk in iter(lambda: source_file.read(1024 * 1024), b""):
            digest.update(chunk)
    file_sha256 = digest.hexdigest()

    with rasterio.open(path) as source:
        if source.count != 1:
            raise ValueError("WorldPop population raster must contain one band")
        if source.crs is None or source.crs.to_epsg() != 4326:
            raise ValueError("WorldPop population raster must use EPSG:4326")
        if source.nodata is None:
            raise ValueError("WorldPop population raster must declare nodata")
        if source.dtypes[0] not in {"float32", "float64"}:
            raise ValueError("WorldPop population raster must use a floating-point dtype")
        if source.width < 1 or source.height < 1:
            raise ValueError("WorldPop population raster must have positive dimensions")

        transform = source.transform
        if (
            not np.isfinite(
                [transform.a, transform.b, transform.c, transform.d, transform.e, transform.f]
            ).all()
            or transform.a <= 0
            or transform.e >= 0
            or transform.b != 0
            or transform.d != 0
        ):
            raise ValueError("WorldPop raster must use a finite north-up, unrotated grid")

        bounds = source.bounds
        bounds_wgs84 = [
            float(bounds.left),
            float(bounds.bottom),
            float(bounds.right),
            float(bounds.top),
        ]
        if (
            bounds.left < -180
            or bounds.right > 180
            or bounds.bottom < -90
            or bounds.top > 90
        ):
            raise ValueError("WorldPop raster bounds fall outside WGS84 coordinate ranges")
        overlaps_expected_bounds = None
        if expected_bounds is not None:
            west, south, east, north = expected_bounds
            overlaps_expected_bounds = not (
                bounds.right <= west
                or bounds.left >= east
                or bounds.top <= south
                or bounds.bottom >= north
            )

        population_sum = 0.0
        valid_count = 0
        zero_count = 0
        minimum_value: float | None = None
        maximum_value: float | None = None
        total_count = int(source.width * source.height)
        for _, window in source.block_windows(1):
            values = source.read(1, window=window, masked=True).astype(np.float64)
            data = np.asarray(values.data)
            masked = np.ma.getmaskarray(values) | ~np.isfinite(data)
            valid_values = data[~masked]
            if np.any(valid_values < 0):
                raise ValueError("WorldPop valid cells contain negative population values")
            if valid_values.size:
                population_sum += float(valid_values.sum(dtype=np.float64))
                valid_count += int(valid_values.size)
                zero_count += int(np.count_nonzero(valid_values == 0))
                window_minimum = float(valid_values.min())
                window_maximum = float(valid_values.max())
                minimum_value = (
                    window_minimum
                    if minimum_value is None
                    else min(minimum_value, window_minimum)
                )
                maximum_value = (
                    window_maximum
                    if maximum_value is None
                    else max(maximum_value, window_maximum)
                )

        result: dict[str, Any] = {
            "path": str(path),
            "file_bytes": path.stat().st_size,
            "file_sha256": file_sha256,
            "driver": source.driver,
            "crs": source.crs.to_string(),
            "width": int(source.width),
            "height": int(source.height),
            "band_count": int(source.count),
            "dtype": source.dtypes[0],
            "bounds_wgs84": bounds_wgs84,
            "pixel_size_degrees": [float(transform.a), float(abs(transform.e))],
            "transform": [float(value) for value in transform[:6]],
            "pixel_count": total_count,
            "valid_pixel_count": valid_count,
            "nodata_or_nonfinite_pixel_count": total_count - valid_count,
            "valid_pixel_fraction": valid_count / total_count if total_count else 0.0,
            "zero_population_pixel_count": zero_count,
            "nodata_value": float(source.nodata),
            "population_sum_people": population_sum,
            "minimum_valid_cell_people": minimum_value,
            "maximum_valid_cell_people": maximum_value,
            "expected_total_population_people": expected_total_population,
            "difference_from_expected_people": (
                population_sum - expected_total_population
                if expected_total_population is not None
                else None
            ),
            "expected_bounds_wgs84": list(expected_bounds) if expected_bounds else None,
            "overlaps_expected_bounds": overlaps_expected_bounds,
            "band_tags": source.tags(1),
            "dataset_tags": source.tags(),
            "interpretation": (
                "WorldPop modelled people-per-cell estimates, not census counts. "
                "Valid zero cells are retained; NoData and non-finite cells are excluded."
            ),
        }
        if overlaps_expected_bounds is False:
            raise ValueError("WorldPop raster bounds do not overlap the expected study area")
        return result
