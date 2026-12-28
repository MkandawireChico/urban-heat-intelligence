"""Bounded structural inspection and dataset-specific intake profiles."""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
from datetime import date
from typing import Any

PROFILES = {
    "generic": "Generic file structure only",
    "worldpop_population_raster": "WorldPop population raster",
    "worldpop_population_table": "WorldPop population table",
    "landsat_lst_raster": "Landsat surface-temperature raster",
    "landsat_scene_table": "Landsat scene inventory table",
    "sentinel2_ndvi_raster": "Sentinel-2 NDVI raster",
    "sentinel2_ndvi_table": "Sentinel-2 NDVI planning-area table",
    "worldcover_class_raster": "ESA WorldCover 2021 classification raster",
    "worldcover_class_table": "ESA WorldCover planning-area class table",
}


def inspect_artifact(raw: bytes, suffix: str) -> dict[str, Any]:
    """Inspect CSV structure or GeoTIFF metadata without altering source bytes or reading pixels."""
    digest = hashlib.sha256(raw).hexdigest()
    if suffix == ".csv":
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("CSV must use UTF-8 or UTF-8 with BOM encoding") from error
        if not text.strip():
            raise ValueError("CSV file contains no tabular data")
        dialect: type[csv.Dialect]
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.reader(io.StringIO(text, newline=""), dialect)
        try:
            header = next(reader)
        except StopIteration as error:
            raise ValueError("CSV header is missing") from error
        if not header or any(not cell.strip() for cell in header):
            raise ValueError("CSV contains an empty header")
        normalised = [cell.strip().casefold() for cell in header]
        if len(set(normalised)) != len(normalised):
            raise ValueError("CSV contains duplicate header names")
        row_count = blank_rows = malformed_rows = blank_cells = 0
        for row in reader:
            if not row or all(not cell.strip() for cell in row):
                blank_rows += 1
                continue
            row_count += 1
            if len(row) != len(header):
                malformed_rows += 1
            blank_cells += sum(not cell.strip() for cell in row)
        return {
            "format": "csv",
            "sha256": digest,
            "file_size_bytes": len(raw),
            "encoding": "utf-8-sig-compatible",
            "delimiter": dialect.delimiter,
            "columns": header,
            "column_count": len(header),
            "data_rows": row_count,
            "blank_rows": blank_rows,
            "malformed_rows": malformed_rows,
            "blank_cells": blank_cells,
            "decision_gate": "hold" if malformed_rows else "review_required",
        }
    if suffix in {".tif", ".tiff"}:
        if len(raw) < 8 or raw[:4] not in {b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"}:
            raise ValueError("Raster upload is not a recognised TIFF or BigTIFF container")
        try:
            from rasterio.io import MemoryFile
        except ImportError:
            return {
                "format": "geotiff_candidate",
                "sha256": digest,
                "file_size_bytes": len(raw),
                "container_header": "tiff_or_bigtiff",
                "decision_gate": "review_required",
                "raster_metadata_status": "unavailable_rasterio_not_installed",
            }
        try:
            with MemoryFile(raw) as memory_file:
                with memory_file.open() as dataset:
                    pixel_count = int(dataset.width) * int(dataset.height)
                    if dataset.width <= 0 or dataset.height <= 0 or dataset.count <= 0:
                        raise ValueError("GeoTIFF has invalid dimensions or no raster bands")
                    if pixel_count > 250_000_000 or dataset.count > 64:
                        raise ValueError(
                            "GeoTIFF dimensions or band count exceed intake inspection limits"
                        )
                    bounds = dataset.bounds
                    crs = dataset.crs
                    transform_values = [float(value) for value in dataset.transform[:6]]
                    bounds_values = [
                        float(bounds.left),
                        float(bounds.bottom),
                        float(bounds.right),
                        float(bounds.top),
                    ]
                    resolution_values = [abs(float(dataset.res[0])), abs(float(dataset.res[1]))]
                    scale_values = [float(value) for value in dataset.scales]
                    offset_values = [float(value) for value in dataset.offsets]
                    if not all(
                        math.isfinite(value)
                        for value in transform_values
                        + bounds_values
                        + resolution_values
                        + scale_values
                        + offset_values
                    ):
                        raise ValueError(
                            "GeoTIFF contains non-finite transform, bounds, resolution, scale or offset metadata"
                        )
                    nodata_values = [
                        (float(value) if math.isfinite(float(value)) else "NaN")
                        if value is not None
                        else None
                        for value in dataset.nodatavals
                    ]
                    resolution_metres_approx = None
                    if crs and crs.is_geographic:
                        geod = crs.get_geod()
                        centre_col, centre_row = dataset.width / 2, dataset.height / 2
                        centre_x, centre_y = (
                            transform_values[0] * centre_col
                            + transform_values[1] * centre_row
                            + transform_values[2],
                            transform_values[3] * centre_col
                            + transform_values[4] * centre_row
                            + transform_values[5],
                        )
                        next_x = centre_x + transform_values[0]
                        next_y = centre_y + transform_values[3]
                        horizontal = abs(geod.inv(centre_x, centre_y, next_x, centre_y)[2])
                        vertical = abs(
                            geod.inv(centre_x, centre_y, centre_x, next_y)[2]
                        )
                        resolution_metres_approx = [horizontal, vertical]
                    metadata = {
                        "driver": dataset.driver,
                        "width": int(dataset.width),
                        "height": int(dataset.height),
                        "band_count": int(dataset.count),
                        "dtypes": list(dataset.dtypes),
                        "crs": crs.to_string() if crs else None,
                        "crs_is_projected": bool(crs.is_projected) if crs else False,
                        "crs_is_geographic": bool(crs.is_geographic) if crs else False,
                        "crs_linear_units": crs.linear_units if crs and crs.is_projected else None,
                        "bounds": bounds_values,
                        "transform": transform_values,
                        "resolution": resolution_values,
                        "resolution_metres_approx": resolution_metres_approx,
                        "nodata_values": nodata_values,
                        "scales": scale_values,
                        "offsets": offset_values,
                        "descriptions": list(dataset.descriptions),
                        "band_units": list(dataset.units),
                        "tags": {
                            key: value
                            for key, value in dataset.tags().items()
                            if key.casefold()
                            in {
                                "product_id",
                                "landsat_product_id",
                                "scene_id",
                                "processing_level",
                                "date_acquired",
                                "acquisition_date",
                                "sensor",
                                "platform",
                                "product_version",
                            }
                        },
                        "pixel_count": pixel_count,
                    }
        except ValueError:
            raise
        except Exception as error:
            raise ValueError(
                f"GeoTIFF metadata inspection failed: {type(error).__name__}"
            ) from error
        return {
            "format": "geotiff",
            "sha256": digest,
            "file_size_bytes": len(raw),
            "container_header": "tiff_or_bigtiff",
            "decision_gate": "review_required",
            "raster_metadata_status": "inspected",
            "raster_metadata": metadata,
            "pixel_values_inspected": False,
        }
    raise ValueError("Supported formats are CSV and GeoTIFF (.tif or .tiff)")


def validate_dataset_profile(
    raw: bytes,
    suffix: str,
    profile: str,
    declarations: dict[str, str],
    inspection: dict[str, Any],
    boundary_geojson: dict[str, Any] | None = None,
    active_boundary_sha256: str | None = None,
) -> dict[str, Any]:
    """Check dataset declarations, selected CSV values and GeoTIFF metadata."""
    if profile not in PROFILES:
        raise ValueError(f"Unknown dataset profile. Choose one of: {', '.join(PROFILES)}")
    if profile == "generic":
        return {
            "profile": profile,
            "profile_label": PROFILES[profile],
            "status": "generic_review_only",
            "checks": [],
            "blocking_issues": [],
            "unverified_declarations": [],
        }

    checks: list[dict[str, Any]] = []
    issues: list[str] = []
    unverified: list[str] = []
    raster = inspection.get("raster_metadata")

    def check_raster_metadata(field: str, passed: bool, observed: Any, expected: str) -> None:
        checks.append(
            {
                "check": field,
                "status": "pass" if passed else "fail",
                "observed": observed,
                "expected": expected,
            }
        )
        if not passed:
            issues.append(f"GeoTIFF metadata check failed: {field} (expected {expected})")

    if suffix in {".tif", ".tiff"} and profile != "generic" and raster is None:
        issues.append(
            "GeoTIFF metadata inspection is unavailable; install the API geospatial dependency set"
        )
    if raster is not None and profile.endswith("_raster"):
        boundary_digest = declarations.get("boundary_sha256", "").strip().lower()
        if boundary_geojson is None or not active_boundary_sha256:
            checks.append(
                {
                    "check": "active_boundary_available",
                    "status": "fail",
                    "observed": "unavailable",
                    "expected": "validated active study boundary",
                }
            )
            issues.append(
                "Raster alignment cannot be assessed because the active study boundary is unavailable"
            )
        else:
            digest_matches = boundary_digest == active_boundary_sha256.lower()
            checks.append(
                {
                    "check": "active_boundary_checksum",
                    "status": "pass" if digest_matches else "fail",
                    "observed": boundary_digest or None,
                    "expected": active_boundary_sha256.lower(),
                }
            )
            if not digest_matches:
                issues.append(
                    "Declared boundary checksum does not match the active validated study boundary"
                )
            else:
                try:
                    import numpy as np
                    from rasterio.features import geometry_mask, geometry_window
                    from rasterio.io import MemoryFile
                    from rasterio.warp import transform_geom
                    from rasterio.windows import Window

                    features = boundary_geojson.get("features", [])
                    geometries = [
                        transform_geom("EPSG:4326", raster["crs"], feature["geometry"])
                        for feature in features
                        if isinstance(feature, dict) and isinstance(feature.get("geometry"), dict)
                    ]
                    if not geometries:
                        raise ValueError("Active boundary has no polygon geometries")
                    with MemoryFile(raw) as memory_file:
                        with memory_file.open() as dataset:
                            requested = geometry_window(dataset, geometries, boundless=True)
                            requested = Window(
                                int(requested.col_off),
                                int(requested.row_off),
                                int(requested.width),
                                int(requested.height),
                            )
                            requested_cells = int(requested.width * requested.height)
                            if requested_cells <= 0 or requested_cells > 20_000_000:
                                raise ValueError(
                                    "Boundary pixel-centre coverage window exceeds the 20 million cell safety limit"
                                )
                            boundary_pixel_count = 0
                            covered_pixel_count = 0
                            valid_data_pixel_count = 0
                            nodata_pixel_count = 0
                            nonfinite_pixel_count = 0
                            invalid_value_pixel_count = 0
                            observed_minimum: float | None = None
                            observed_maximum: float | None = None
                            profile_nodata = dataset.nodata
                            if profile_nodata is not None and not math.isfinite(
                                float(profile_nodata)
                            ):
                                profile_nodata = "NaN"
                            raster_col_start = max(0, int(requested.col_off))
                            raster_row_start = max(0, int(requested.row_off))
                            raster_col_end = min(
                                dataset.width, int(requested.col_off + requested.width)
                            )
                            raster_row_end = min(
                                dataset.height, int(requested.row_off + requested.height)
                            )
                            for row_start in range(0, int(requested.height), 512):
                                for col_start in range(0, int(requested.width), 512):
                                    tile_height = min(512, int(requested.height) - row_start)
                                    tile_width = min(512, int(requested.width) - col_start)
                                    tile = Window(
                                        requested.col_off + col_start,
                                        requested.row_off + row_start,
                                        tile_width,
                                        tile_height,
                                    )
                                    inside = geometry_mask(
                                        geometries,
                                        out_shape=(tile_height, tile_width),
                                        transform=dataset.window_transform(tile),
                                        invert=True,
                                        all_touched=False,
                                    )
                                    boundary_pixel_count += int(inside.sum())
                                    global_row_start = int(tile.row_off)
                                    global_col_start = int(tile.col_off)
                                    overlap_row_start = max(global_row_start, raster_row_start)
                                    overlap_col_start = max(global_col_start, raster_col_start)
                                    overlap_row_end = min(
                                        global_row_start + tile_height, raster_row_end
                                    )
                                    overlap_col_end = min(
                                        global_col_start + tile_width, raster_col_end
                                    )
                                    if (
                                        overlap_row_end > overlap_row_start
                                        and overlap_col_end > overlap_col_start
                                    ):
                                        local = inside[
                                            overlap_row_start - global_row_start : overlap_row_end
                                            - global_row_start,
                                            overlap_col_start - global_col_start : overlap_col_end
                                            - global_col_start,
                                        ]
                                        covered_count = int(local.sum())
                                        covered_pixel_count += covered_count
                                        if covered_count:
                                            overlap_tile = Window(
                                                overlap_col_start,
                                                overlap_row_start,
                                                overlap_col_end - overlap_col_start,
                                                overlap_row_end - overlap_row_start,
                                            )
                                            values = dataset.read(
                                                1, window=overlap_tile, masked=False
                                            )
                                            source_mask = (
                                                dataset.read_masks(1, window=overlap_tile) > 0
                                            )
                                            finite = np.isfinite(values)
                                            valid = local & source_mask & finite
                                            nodata_pixel_count += int((local & ~source_mask).sum())
                                            nonfinite_pixel_count += int(
                                                (local & source_mask & ~finite).sum()
                                            )
                                            valid_count = int(valid.sum())
                                            valid_data_pixel_count += valid_count
                                            if valid_count:
                                                valid_values = values[valid]
                                                local_min = float(valid_values.min())
                                                local_max = float(valid_values.max())
                                                observed_minimum = (
                                                    local_min
                                                    if observed_minimum is None
                                                    else min(observed_minimum, local_min)
                                                )
                                                observed_maximum = (
                                                    local_max
                                                    if observed_maximum is None
                                                    else max(observed_maximum, local_max)
                                                )
                                                if profile == "worldpop_population_raster":
                                                    invalid_value_pixel_count += int(
                                                        (valid_values < 0).sum()
                                                    )
                                                elif profile == "sentinel2_ndvi_raster":
                                                    invalid_value_pixel_count += int(
                                                        (
                                                            (valid_values < -1.0)
                                                            | (valid_values > 1.0)
                                                        ).sum()
                                                    )
                                                elif profile == "worldcover_class_raster":
                                                    allowed = np.isin(
                                                        valid_values,
                                                        [
                                                            10,
                                                            20,
                                                            30,
                                                            40,
                                                            50,
                                                            60,
                                                            70,
                                                            80,
                                                            90,
                                                            95,
                                                            100,
                                                        ],
                                                    )
                                                    invalid_value_pixel_count += int(
                                                        (~allowed).sum()
                                                    )
                                                elif profile == "landsat_lst_raster":
                                                    units = (
                                                        declarations.get("units", "")
                                                        .strip()
                                                        .casefold()
                                                    )
                                                    if units == "degrees_celsius":
                                                        invalid_value_pixel_count += int(
                                                            (
                                                                (valid_values < -50.0)
                                                                | (valid_values > 80.0)
                                                            ).sum()
                                                        )
                                                    elif units == "kelvin":
                                                        invalid_value_pixel_count += int(
                                                            (
                                                                (valid_values < 223.15)
                                                                | (valid_values > 353.15)
                                                            ).sum()
                                                        )
                            pixel_coverage = (
                                covered_pixel_count / boundary_pixel_count
                                if boundary_pixel_count
                                else 0.0
                            )
                            overlap = Window(
                                raster_col_start,
                                raster_row_start,
                                max(0, raster_col_end - raster_col_start),
                                max(0, raster_row_end - raster_row_start),
                            )
                            overlap_bounds = (
                                dataset.window_bounds(overlap) if covered_pixel_count else None
                            )
                    check_raster_metadata(
                        "boundary_valid_data_pixels",
                        valid_data_pixel_count > 0,
                        {
                            "valid_data_pixel_count": valid_data_pixel_count,
                            "nodata_pixel_count": nodata_pixel_count,
                            "nonfinite_pixel_count": nonfinite_pixel_count,
                            "minimum": observed_minimum,
                            "maximum": observed_maximum,
                            "dataset_nodata": profile_nodata,
                        },
                        "at least one finite, non-NoData pixel inside the study boundary",
                    )
                    check_raster_metadata(
                        "profile_pixel_value_domain",
                        invalid_value_pixel_count == 0,
                        {
                            "invalid_pixel_count": invalid_value_pixel_count,
                            "minimum": observed_minimum,
                            "maximum": observed_maximum,
                        },
                        {
                            "worldpop_population_raster": "non-negative population values",
                            "sentinel2_ndvi_raster": "NDVI values between -1 and 1",
                            "worldcover_class_raster": "ESA WorldCover class codes 10,20,30,40,50,60,70,80,90,95,100",
                            "landsat_lst_raster": "finite values; physical range checked when units are Celsius or Kelvin",
                        }[profile],
                    )
                    check_raster_metadata(
                        "study_boundary_pixel_coverage",
                        boundary_pixel_count > 0 and pixel_coverage >= 0.99,
                        {
                            "boundary_pixel_centres": boundary_pixel_count,
                            "covered_boundary_pixel_centres": covered_pixel_count,
                            "coverage_fraction": round(pixel_coverage, 6),
                            "overlap_window": [
                                overlap.col_off,
                                overlap.row_off,
                                overlap.width,
                                overlap.height,
                            ],
                            "overlap_bounds": list(overlap_bounds) if overlap_bounds else None,
                        },
                        "at least 99% of boundary pixel centres covered by the raster grid",
                    )
                except Exception as error:
                    checks.append(
                        {
                            "check": "study_boundary_pixel_coverage",
                            "status": "fail",
                            "observed": type(error).__name__,
                            "expected": "transformable boundary geometries with at least 99% pixel-centre coverage",
                        }
                    )
                    issues.append(
                        "Raster boundary pixel-centre coverage could not be calculated; check CRS, geometry and raster extent"
                    )

        check_raster_metadata(
            "valid_crs", bool(raster.get("crs")), raster.get("crs"), "a defined CRS"
        )
        check_raster_metadata(
            "nonzero_dimensions",
            raster.get("width", 0) > 0 and raster.get("height", 0) > 0,
            [raster.get("width"), raster.get("height")],
            "positive width and height",
        )
        check_raster_metadata(
            "numeric_band_types",
            bool(raster.get("dtypes"))
            and all(
                dtype.startswith(("int", "uint", "float")) for dtype in raster.get("dtypes", [])
            ),
            raster.get("dtypes"),
            "numeric raster bands",
        )
        geographic_native_grid = profile in {
            "worldpop_population_raster",
            "worldcover_class_raster",
        } and bool(raster.get("crs_is_geographic"))
        projected_metres = bool(raster.get("crs_is_projected")) and str(
            raster.get("crs_linear_units", "")
        ).casefold() in {"metre", "meter", "metres", "meters"}
        check_raster_metadata(
            "compatible_crs_units",
            projected_metres or geographic_native_grid,
            {
                "projected": raster.get("crs_is_projected"),
                "geographic": raster.get("crs_is_geographic"),
                "linear_units": raster.get("crs_linear_units"),
            },
            "projected metre CRS, or geographic CRS for native WorldPop and ESA WorldCover grids",
        )
        transform = raster.get("transform", [])
        valid_transform = (
            len(transform) == 6
            and all(math.isfinite(value) for value in transform)
            and abs(transform[0] * transform[4] - transform[1] * transform[3]) > 0
        )
        check_raster_metadata(
            "finite_affine_transform",
            valid_transform,
            transform,
            "six finite coefficients and a non-zero determinant",
        )
        resolution = raster.get("resolution", [])
        north_up_square = (
            valid_transform
            and len(resolution) == 2
            and abs(transform[1]) <= max(resolution) * 1e-9
            and abs(transform[3]) <= max(resolution) * 1e-9
            and abs(resolution[0] - resolution[1]) <= max(resolution) * 0.01
        )
        check_raster_metadata(
            "north_up_square_pixel_grid",
            north_up_square,
            {
                "resolution": resolution,
                "rotation_terms": [transform[1], transform[3]] if len(transform) == 6 else None,
            },
            "north-up, unrotated grid with square pixels within 1%",
        )

    def require_declaration(field: str, expected: str | None = None) -> None:
        value = declarations.get(field, "").strip()
        if not value:
            issues.append(f"Missing required declaration: {field}")
            checks.append(
                {"check": field, "status": "fail", "observed": None, "expected": expected}
            )
        elif expected is not None and value.casefold() != expected.casefold():
            issues.append(f"{field} must be {expected}")
            checks.append(
                {"check": field, "status": "fail", "observed": value, "expected": expected}
            )
        else:
            checks.append(
                {
                    "check": field,
                    "status": "declared_unverified",
                    "observed": value,
                    "expected": expected,
                }
            )
            unverified.append(field)

    if profile == "worldpop_population_raster":
        if suffix not in {".tif", ".tiff"}:
            issues.append("WorldPop population raster profile requires a GeoTIFF")
        require_declaration("source_product", "WorldPop Global2 R2025A")
        require_declaration("data_year")
        require_declaration("spatial_resolution")
        require_declaration("raster_variable", "population")
        require_declaration("units", "people_per_cell")
        require_declaration("nodata_value")
        require_declaration("boundary_sha256")
        year = declarations.get("data_year", "").strip()
        if year and (not year.isdigit() or not 2015 <= int(year) <= 2030):
            issues.append("WorldPop data_year must be between 2015 and 2030")
        resolution = declarations.get("spatial_resolution", "").strip().casefold()
        if resolution and resolution not in {"100m", "1km"}:
            issues.append("WorldPop spatial_resolution must be 100m or 1km")
        nodata = declarations.get("nodata_value", "").strip()
        if nodata:
            try:
                float(nodata)
            except ValueError:
                issues.append("WorldPop nodata_value must be numeric")
        if raster is not None:
            check_raster_metadata(
                "single_population_band",
                raster.get("band_count") == 1,
                raster.get("band_count"),
                "1 band",
            )
            resolution = declarations.get("spatial_resolution", "").strip().casefold()
            target = 100.0 if resolution == "100m" else 1000.0 if resolution == "1km" else None
            actual = (
                raster.get("resolution_metres_approx")
                if raster.get("crs_is_geographic")
                else raster.get("resolution")
            )
            tolerance = 0.15 if raster.get("crs_is_geographic") else 0.05
            if target is not None and isinstance(actual, list) and len(actual) == 2:
                check_raster_metadata(
                    "declared_spatial_resolution",
                    all(abs(value - target) <= target * tolerance for value in actual),
                    {"metres_approx": actual, "crs_is_geographic": raster.get("crs_is_geographic")},
                    f"{resolution} (±{int(tolerance * 100)}%; geodesic estimate for geographic CRS)",
                )
            nodata = declarations.get("nodata_value", "").strip()
            if nodata and raster.get("nodata_values"):
                try:
                    expected_nodata = float(nodata)
                    check_raster_metadata(
                        "declared_nodata",
                        all(value == expected_nodata for value in raster["nodata_values"]),
                        raster["nodata_values"],
                        nodata,
                    )
                except ValueError:
                    pass
        boundary_hash = declarations.get("boundary_sha256", "").strip()
        if boundary_hash and not re.fullmatch(r"[0-9a-fA-F]{64}", boundary_hash):
            issues.append("boundary_sha256 must be a 64-character hexadecimal digest")

    elif profile == "landsat_lst_raster":
        if suffix not in {".tif", ".tiff"}:
            issues.append("Landsat surface-temperature profile requires a GeoTIFF")
        require_declaration("source_product", "Landsat Collection 2 Level-2")
        require_declaration("scene_id")
        require_declaration("acquired_at")
        require_declaration("platform")
        require_declaration("raster_variable", "surface_temperature")
        require_declaration("band_asset", "lwir11")
        require_declaration("units")
        require_declaration("qa_assets")
        require_declaration("boundary_sha256")
        acquired = declarations.get("acquired_at", "").strip()
        if acquired:
            try:
                date.fromisoformat(acquired[:10])
            except ValueError:
                issues.append("Landsat acquired_at must begin with an ISO date")
        units = declarations.get("units", "").strip().casefold()
        if units and units not in {"degrees_celsius", "kelvin", "scaled_dn"}:
            issues.append("Landsat units must be degrees_celsius, kelvin or scaled_dn")
        qa_assets = {
            part.strip().casefold()
            for part in declarations.get("qa_assets", "").split(",")
            if part.strip()
        }
        required_qa = {"qa_pixel", "qa_radsat", "st_qa"}
        if qa_assets and not required_qa.issubset(qa_assets):
            issues.append("Landsat QA assets must include qa_pixel, qa_radsat and st_qa")
        if raster is not None:
            check_raster_metadata(
                "single_surface_temperature_band",
                raster.get("band_count") == 1,
                raster.get("band_count"),
                "1 derived surface-temperature band",
            )
            actual = raster.get("resolution", [])
            if len(actual) == 2:
                check_raster_metadata(
                    "landsat_30m_grid",
                    all(abs(value - 30.0) <= 0.5 for value in actual),
                    actual,
                    "30 m (±0.5 m)",
                )
        boundary_hash = declarations.get("boundary_sha256", "").strip()
        if boundary_hash and not re.fullmatch(r"[0-9a-fA-F]{64}", boundary_hash):
            issues.append("boundary_sha256 must be a 64-character hexadecimal digest")

    elif profile == "sentinel2_ndvi_raster":
        if suffix not in {".tif", ".tiff"}:
            issues.append("Sentinel-2 NDVI profile requires a GeoTIFF")
        require_declaration("source_product", "Sentinel-2")
        require_declaration("scene_id")
        require_declaration("acquired_at")
        require_declaration("raster_variable", "ndvi")
        require_declaration("red_asset", "B04")
        require_declaration("nir_asset", "B08")
        require_declaration("cloud_mask_asset", "SCL")
        require_declaration("boundary_sha256")
        acquired = declarations.get("acquired_at", "").strip()
        if acquired:
            try:
                date.fromisoformat(acquired[:10])
            except ValueError:
                issues.append("Sentinel-2 acquired_at must begin with an ISO date")
        if raster is not None:
            check_raster_metadata(
                "single_ndvi_band",
                raster.get("band_count") == 1,
                raster.get("band_count"),
                "1 NDVI band",
            )
            if raster.get("dtypes"):
                check_raster_metadata(
                    "floating_ndvi_band",
                    all(dtype.startswith("float") for dtype in raster["dtypes"]),
                    raster["dtypes"],
                    "floating-point NDVI",
                )
            actual = raster.get("resolution", [])
            if len(actual) == 2:
                check_raster_metadata(
                    "sentinel2_10m_grid",
                    all(abs(value - 10.0) <= 0.5 for value in actual),
                    actual,
                    "10 m (±0.5 m)",
                )
        boundary_hash = declarations.get("boundary_sha256", "").strip()
        if boundary_hash and not re.fullmatch(r"[0-9a-fA-F]{64}", boundary_hash):
            issues.append("boundary_sha256 must be a 64-character hexadecimal digest")

    elif profile == "worldcover_class_raster":
        if suffix not in {".tif", ".tiff"}:
            issues.append("ESA WorldCover classification profile requires a GeoTIFF")
        require_declaration("source_product", "ESA WorldCover")
        require_declaration("classification_year", "2021")
        require_declaration("worldcover_version", "v200")
        require_declaration("spatial_resolution", "10m")
        require_declaration("raster_variable", "land_cover_class")
        require_declaration("class_scheme", "ESA_WorldCover_11_class")
        require_declaration("boundary_sha256")
        if raster is not None:
            check_raster_metadata(
                "single_classification_band",
                raster.get("band_count") == 1,
                raster.get("band_count"),
                "1 classification band",
            )
            check_raster_metadata(
                "integer_class_codes",
                bool(raster.get("dtypes"))
                and all(dtype.startswith(("int", "uint")) for dtype in raster.get("dtypes", [])),
                raster.get("dtypes"),
                "integer raster band",
            )
            actual = (
                raster.get("resolution_metres_approx")
                if raster.get("crs_is_geographic")
                else raster.get("resolution")
            )
            tolerance = 0.15 if raster.get("crs_is_geographic") else 0.05
            if isinstance(actual, list) and len(actual) == 2:
                check_raster_metadata(
                    "worldcover_10m_resolution",
                    all(abs(value - 10.0) <= 10.0 * tolerance for value in actual),
                    {"metres_approx": actual, "crs_is_geographic": raster.get("crs_is_geographic")},
                    f"10 m (±{int(tolerance * 100)}%; geodesic estimate for geographic CRS)",
                )
        boundary_hash = declarations.get("boundary_sha256", "").strip()
        if boundary_hash and not re.fullmatch(r"[0-9a-fA-F]{64}", boundary_hash):
            issues.append("boundary_sha256 must be a 64-character hexadecimal digest")

    elif profile == "sentinel2_ndvi_table":
        if suffix != ".csv":
            issues.append("Sentinel-2 NDVI planning-area profile requires CSV")
        columns = {str(column).strip().casefold() for column in inspection.get("columns", [])}
        required = {
            "planning_area_id",
            "mean",
            "median",
            "p10",
            "p90",
            "valid_pixel_count",
            "polygon_pixel_count",
            "valid_fraction",
        }
        missing = sorted(required - columns)
        if missing:
            issues.append(f"NDVI summary is missing columns: {', '.join(missing)}")
        else:
            checks.append(
                {"check": "ndvi_summary_columns", "status": "pass", "observed": sorted(required)}
            )
            ndvi_dialect: type[csv.Dialect] = csv.excel
            try:
                ndvi_dialect = csv.Sniffer().sniff(raw.decode("utf-8-sig")[:8192], delimiters=",;\\t|")
            except csv.Error:
                pass
            reader = csv.DictReader(
                io.StringIO(raw.decode("utf-8-sig"), newline=""), dialect=ndvi_dialect
            )
            seen: set[str] = set()
            duplicate_ids = invalid_values = invalid_ranges = 0
            for row in reader:
                row = {
                    str(key).strip().casefold(): value
                    for key, value in row.items()
                    if key is not None
                }
                area_id = (row.get("planning_area_id") or "").strip()
                if not area_id or area_id in seen:
                    duplicate_ids += 1
                seen.add(area_id)
                try:
                    values = {
                        key: float(row.get(key, ""))
                        for key in ("mean", "median", "p10", "p90", "valid_fraction")
                    }
                    counts = [
                        int(row.get(key, ""))
                        for key in ("valid_pixel_count", "polygon_pixel_count")
                    ]
                    if not all(math.isfinite(value) for value in values.values()):
                        invalid_values += 1
                    if (
                        any(not -1 <= values[key] <= 1 for key in ("mean", "median", "p10", "p90"))
                        or not 0 <= values["valid_fraction"] <= 1
                        or counts[0] < 0
                        or counts[1] < 0
                        or counts[0] > counts[1]
                    ):
                        invalid_ranges += 1
                    if values["p10"] > values["median"] or values["median"] > values["p90"]:
                        invalid_ranges += 1
                except (ValueError, TypeError):
                    invalid_values += 1
            for name, count in (
                ("duplicate_or_missing_planning_area_ids", duplicate_ids),
                ("invalid_ndvi_values_or_counts", invalid_values),
                ("ndvi_range_or_quantile_order", invalid_ranges),
            ):
                checks.append(
                    {"check": name, "status": "pass" if count == 0 else "fail", "count": count}
                )
                if count:
                    issues.append(f"{count} NDVI rows failed {name}")
        require_declaration("source_product", "Sentinel-2")
        require_declaration("index_definition", "(B08-B04)/(B08+B04)")
        require_declaration("cloud_mask_asset", "SCL")

    elif profile == "worldcover_class_table":
        if suffix != ".csv":
            issues.append("ESA WorldCover class summary profile requires CSV")
        columns = {str(column).strip().casefold() for column in inspection.get("columns", [])}
        required = {
            "planning_area_id",
            "class_code",
            "class_name",
            "pixel_count",
            "area_km2",
            "area_fraction",
        }
        missing = sorted(required - columns)
        if missing:
            issues.append(f"WorldCover summary is missing columns: {', '.join(missing)}")
        else:
            checks.append(
                {
                    "check": "worldcover_summary_columns",
                    "status": "pass",
                    "observed": sorted(required),
                }
            )
            worldcover_dialect: type[csv.Dialect] = csv.excel
            try:
                worldcover_dialect = csv.Sniffer().sniff(raw.decode("utf-8-sig")[:8192], delimiters=",;\\t|")
            except csv.Error:
                pass
            reader = csv.DictReader(
                io.StringIO(raw.decode("utf-8-sig"), newline=""), dialect=worldcover_dialect
            )
            allowed_worldcover_classes = {10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100}
            seen_class_keys: set[tuple[str, str]] = set()
            invalid_rows = duplicates = row_count = 0
            class_names = {
                10: "tree cover",
                20: "shrubland",
                30: "grassland",
                40: "cropland",
                50: "built-up",
                60: "bare / sparse vegetation",
                70: "snow and ice",
                80: "permanent water bodies",
                90: "herbaceous wetland",
                95: "mangroves",
                100: "moss and lichen",
            }
            for row in reader:
                row_count += 1
                row = {
                    str(key).strip().casefold(): value
                    for key, value in row.items()
                    if key is not None
                }
                key = (
                    (row.get("planning_area_id") or "").strip(),
                    (row.get("class_code") or "").strip(),
                )
                if not key[0] or key in seen_class_keys:
                    duplicates += 1
                seen_class_keys.add(key)
                try:
                    code = int(key[1])
                    pixels = int(row.get("pixel_count", ""))
                    area = float(row.get("area_km2", ""))
                    fraction = float(row.get("area_fraction", ""))
                    class_name = (row.get("class_name") or "").strip().casefold()
                    if (
                        code not in allowed_worldcover_classes
                        or class_name != class_names.get(code)
                        or pixels < 0
                        or not math.isfinite(area)
                        or area < 0
                        or not math.isfinite(fraction)
                        or not 0 <= fraction <= 1
                    ):
                        invalid_rows += 1
                except (ValueError, TypeError):
                    invalid_rows += 1
            if row_count == 0:
                issues.append("WorldCover class table contains no rows")
            for name, count in (
                ("duplicate_area_class_pairs", duplicates),
                ("invalid_class_or_area_values", invalid_rows),
            ):
                checks.append(
                    {"check": name, "status": "pass" if count == 0 else "fail", "count": count}
                )
                if count:
                    issues.append(f"{count} WorldCover rows failed {name}")
        require_declaration("source_product", "ESA WorldCover")
        require_declaration("classification_year", "2021")
        require_declaration("worldcover_version", "v200")

    elif profile == "worldpop_population_table":
        if suffix != ".csv":
            issues.append("WorldPop population table profile requires CSV")
        columns = {str(column).strip().casefold() for column in inspection.get("columns", [])}
        area_keys = {"area_id", "planning_area_id", "ward_code", "source_id"}
        population_keys = {"population", "population_count", "total_population"}
        if not columns.intersection(area_keys):
            issues.append(f"CSV needs one area key column: {', '.join(sorted(area_keys))}")
        else:
            checks.append(
                {
                    "check": "area_key_column",
                    "status": "pass",
                    "observed": sorted(columns.intersection(area_keys)),
                }
            )
        if not columns.intersection(population_keys):
            issues.append(f"CSV needs one population column: {', '.join(sorted(population_keys))}")
        else:
            checks.append(
                {
                    "check": "population_value_column",
                    "status": "pass",
                    "observed": sorted(columns.intersection(population_keys)),
                }
            )
        if columns.intersection(area_keys) and columns.intersection(population_keys):
            population_dialect: type[csv.Dialect] = csv.excel
            try:
                population_dialect = csv.Sniffer().sniff(raw.decode("utf-8-sig")[:8192], delimiters=",;\t|")
            except csv.Error:
                pass
            reader = csv.DictReader(
                io.StringIO(raw.decode("utf-8-sig"), newline=""), dialect=population_dialect
            )
            area_column = next(
                name for name in reader.fieldnames or [] if name.strip().casefold() in area_keys
            )
            population_column = next(
                name
                for name in reader.fieldnames or []
                if name.strip().casefold() in population_keys
            )
            seen_ids: set[str] = set()
            duplicate_ids = missing_values = invalid_values = negative_values = row_count = 0
            for row in reader:
                row_count += 1
                area_id = (row.get(area_column) or "").strip()
                value = (row.get(population_column) or "").strip()
                if not area_id:
                    missing_values += 1
                elif area_id in seen_ids:
                    duplicate_ids += 1
                else:
                    seen_ids.add(area_id)
                if not value:
                    missing_values += 1
                else:
                    try:
                        numeric = float(value)
                        if not math.isfinite(numeric):
                            invalid_values += 1
                        elif numeric < 0:
                            negative_values += 1
                    except ValueError:
                        invalid_values += 1
            if row_count == 0:
                issues.append("WorldPop population table contains no data rows")
            for check, count in (
                ("duplicate_area_ids", duplicate_ids),
                ("missing_key_or_population_values", missing_values),
                ("invalid_population_values", invalid_values),
                ("negative_population_values", negative_values),
            ):
                checks.append(
                    {"check": check, "status": "pass" if count == 0 else "fail", "count": count}
                )
                if count:
                    issues.append(f"{count} rows failed {check}")
        require_declaration("source_product", "WorldPop Global2 R2025A")
        require_declaration("data_year")
        require_declaration("population_type")
        year = declarations.get("data_year", "").strip()
        if year and (not year.isdigit() or not 2015 <= int(year) <= 2030):
            issues.append("WorldPop data_year must be between 2015 and 2030")

    elif profile == "landsat_scene_table":
        if suffix != ".csv":
            issues.append("Landsat scene inventory profile requires CSV")
        columns = {str(column).strip().casefold() for column in inspection.get("columns", [])}
        required = {"item_id", "acquired_at", "cloud_cover_percent", "platform", "collection_id"}
        missing = sorted(required - columns)
        if missing:
            issues.append(f"Landsat scene inventory is missing columns: {', '.join(missing)}")
        else:
            checks.append(
                {"check": "scene_inventory_columns", "status": "pass", "observed": sorted(required)}
            )
            scene_dialect: type[csv.Dialect] = csv.excel
            try:
                scene_dialect = csv.Sniffer().sniff(raw.decode("utf-8-sig")[:8192], delimiters=",;\t|")
            except csv.Error:
                pass
            reader = csv.DictReader(
                io.StringIO(raw.decode("utf-8-sig"), newline=""), dialect=scene_dialect
            )
            seen_items: set[str] = set()
            duplicate_items = invalid_dates = invalid_cloud = row_count = 0
            for row in reader:
                row_count += 1
                normalised_row = {
                    str(key).strip().casefold(): value
                    for key, value in row.items()
                    if key is not None
                }
                item_id = (normalised_row.get("item_id") or "").strip()
                if not item_id or item_id in seen_items:
                    duplicate_items += 1
                seen_items.add(item_id)
                try:
                    date.fromisoformat((normalised_row.get("acquired_at") or "").strip()[:10])
                except ValueError:
                    invalid_dates += 1
                try:
                    cloud = float((normalised_row.get("cloud_cover_percent") or "").strip())
                    if not math.isfinite(cloud) or not 0 <= cloud <= 100:
                        invalid_cloud += 1
                except ValueError:
                    invalid_cloud += 1
            if row_count == 0:
                issues.append("Landsat scene inventory contains no scene rows")
            for check, count in (
                ("duplicate_or_missing_scene_ids", duplicate_items),
                ("invalid_acquisition_dates", invalid_dates),
                ("invalid_cloud_cover_percent", invalid_cloud),
            ):
                checks.append(
                    {"check": check, "status": "pass" if count == 0 else "fail", "count": count}
                )
                if count:
                    issues.append(f"{count} scene records failed {check}")
        require_declaration("source_product", "Landsat Collection 2 Level-2")
        require_declaration("stac_collection", "landsat-c2-l2")

    if inspection.get("malformed_rows", 0):
        issues.append("CSV contains rows whose width differs from the header")
    return {
        "profile": profile,
        "profile_label": PROFILES[profile],
        "status": "hold" if issues else "review_required",
        "checks": checks,
        "blocking_issues": sorted(set(issues)),
        "unverified_declarations": sorted(set(unverified)),
        "pixel_values_inspected": any(
            item.get("check") == "boundary_valid_data_pixels" for item in checks
        ),
        "pixel_value_scope": "Band 1 values at pixel centres inside the active boundary; NoData, finite values and profile-specific ranges only."
        if any(item.get("check") == "boundary_valid_data_pixels" for item in checks)
        else "No pixel values inspected.",
        "notice": "Raster CRS, grid, polygon pixel-centre coverage and selected pixel-value domains are screened against the active boundary. Only band 1 cells whose centres fall inside the boundary are read. Pixel screening does not validate calibration, QA masks, source authenticity or scientific suitability.",
    }


def compare_raster_grids(candidate: dict[str, Any], reference: dict[str, Any]) -> dict[str, Any]:
    """Compare two north-up raster grids without resampling or changing either raster."""
    from rasterio.crs import CRS

    candidate_crs = candidate.get("crs")
    reference_crs = reference.get("crs")
    candidate_bounds = candidate.get("bounds")
    reference_bounds = reference.get("bounds")
    candidate_width, candidate_height = candidate.get("width"), candidate.get("height")
    reference_width, reference_height = reference.get("width"), reference.get("height")
    bounds_overlap = None
    if (
        isinstance(candidate_bounds, list)
        and len(candidate_bounds) == 4
        and isinstance(reference_bounds, list)
        and len(reference_bounds) == 4
        and all(
            isinstance(value, (int, float)) and math.isfinite(value)
            for value in candidate_bounds + reference_bounds
        )
    ):
        left = max(candidate_bounds[0], reference_bounds[0])
        bottom = max(candidate_bounds[1], reference_bounds[1])
        right = min(candidate_bounds[2], reference_bounds[2])
        top = min(candidate_bounds[3], reference_bounds[3])
        bounds_overlap = {
            "intersects": right > left and top > bottom,
            "bounds": [left, bottom, right, top] if right > left and top > bottom else None,
        }
    base = {
        "candidate_crs": candidate_crs,
        "reference_crs": reference_crs,
        "candidate_resolution": candidate.get("resolution"),
        "reference_resolution": reference.get("resolution"),
        "candidate_dimensions": {"width": candidate_width, "height": candidate_height},
        "reference_dimensions": {"width": reference_width, "height": reference_height},
        "same_dimensions": candidate_width == reference_width
        and candidate_height == reference_height,
        "candidate_bounds": candidate_bounds,
        "reference_bounds": reference_bounds,
        "bounds_overlap": bounds_overlap,
        "candidate_transform": candidate.get("transform"),
        "reference_transform": reference.get("transform"),
    }
    if not candidate_crs or not reference_crs:
        return {
            **base,
            "status": "hold_missing_crs",
            "grid_aligned": False,
            "action": "Resolve and validate both raster coordinate reference systems.",
        }
    try:
        same_crs = CRS.from_user_input(candidate_crs) == CRS.from_user_input(reference_crs)
    except Exception:
        return {
            **base,
            "status": "hold_invalid_crs",
            "grid_aligned": False,
            "action": "Repair invalid raster CRS metadata before comparing grids.",
        }
    if not same_crs:
        return {
            **base,
            "status": "reprojection_required",
            "grid_aligned": False,
            "action": "Reproject one dataset to a documented common analysis CRS and grid before cell-wise comparison.",
        }

    candidate_transform = candidate.get("transform")
    reference_transform = reference.get("transform")
    if (
        not isinstance(candidate_transform, list)
        or len(candidate_transform) != 6
        or not isinstance(reference_transform, list)
        or len(reference_transform) != 6
        or not all(
            isinstance(value, (int, float)) and math.isfinite(value)
            for value in candidate_transform + reference_transform
        )
    ):
        return {
            **base,
            "status": "hold_invalid_transform",
            "grid_aligned": False,
            "action": "Repair affine transform metadata before comparing grids.",
        }

    ca, cb, cc, cd, ce, cf = candidate_transform
    ra, rb, rc, rd, re, rf = reference_transform
    scale = max(abs(ca), abs(ce), abs(ra), abs(re), 1.0)
    tolerance = scale * 1e-8
    same_pixel_vectors = (
        abs(ca - ra) <= tolerance
        and abs(cb - rb) <= tolerance
        and abs(cd - rd) <= tolerance
        and abs(ce - re) <= tolerance
    )
    if not same_pixel_vectors:
        return {
            **base,
            "status": "resampling_required",
            "grid_aligned": False,
            "action": "Choose and document a target resolution, resampling method and common grid before comparing cell values.",
        }
    if abs(ca) <= 0 or abs(ce) <= 0:
        return {
            **base,
            "status": "hold_invalid_pixel_size",
            "grid_aligned": False,
            "action": "Repair zero-sized pixel dimensions.",
        }
    column_shift = (rc - cc) / ca
    row_shift = (rf - cf) / ce
    column_aligned = abs(column_shift - round(column_shift)) <= 1e-6
    row_aligned = abs(row_shift - round(row_shift)) <= 1e-6
    if column_aligned and row_aligned:
        no_overlap = bounds_overlap is not None and not bounds_overlap["intersects"]
        return {
            **base,
            "status": "grid_aligned_no_overlap" if no_overlap else "grid_aligned",
            "grid_aligned": True,
            "spatial_overlap": not no_overlap,
            "origin_offset_pixels": {"columns": round(column_shift), "rows": round(row_shift)},
            "action": (
                "The pixel lattice is aligned, but raster extents do not overlap."
                if no_overlap
                else "Grid cell geometry is aligned. Compare masks, valid-data support and semantics before combining values."
            ),
        }
    return {
        **base,
        "status": "origin_mismatch",
        "grid_aligned": False,
        "origin_offset_pixels": {"columns": column_shift, "rows": row_shift},
        "action": "Snap or resample to a documented common grid before cell-wise comparison.",
    }


def compare_raster_validity_support(candidate_raw: bytes, reference_raw: bytes) -> dict[str, Any]:
    """Compare finite, non-NoData support on the shared native grid; never compare values."""
    import numpy as np
    from rasterio.io import MemoryFile
    from rasterio.windows import Window

    with (
        MemoryFile(candidate_raw) as candidate_memory,
        MemoryFile(reference_raw) as reference_memory,
    ):
        with candidate_memory.open() as candidate, reference_memory.open() as reference:
            if candidate.crs != reference.crs:
                return {
                    "status": "not_comparable",
                    "reason": "Coordinate reference systems differ.",
                }
            if (
                candidate.transform.a != reference.transform.a
                or candidate.transform.b != reference.transform.b
                or candidate.transform.d != reference.transform.d
                or candidate.transform.e != reference.transform.e
            ):
                return {
                    "status": "not_comparable",
                    "reason": "Pixel vectors differ; resampling is required.",
                }
            if candidate.transform.b != 0 or candidate.transform.d != 0:
                return {"status": "not_comparable", "reason": "Only north-up grids are supported."}
            left = max(candidate.bounds.left, reference.bounds.left)
            bottom = max(candidate.bounds.bottom, reference.bounds.bottom)
            right = min(candidate.bounds.right, reference.bounds.right)
            top = min(candidate.bounds.top, reference.bounds.top)
            if right <= left or top <= bottom:
                return {"status": "no_spatial_overlap", "overlap_pixel_count": 0}
            pixel_width = candidate.transform.a
            pixel_height = candidate.transform.e
            candidate_col = round((left - candidate.transform.c) / pixel_width)
            candidate_row = round((top - candidate.transform.f) / pixel_height)
            reference_col = round((left - reference.transform.c) / pixel_width)
            reference_row = round((top - reference.transform.f) / pixel_height)
            width = round((right - left) / pixel_width)
            height = round((bottom - top) / pixel_height)
            if width <= 0 or height <= 0 or width * height > 20_000_000:
                return {
                    "status": "hold_overlap_window_limit",
                    "overlap_pixel_count": max(0, width) * max(0, height),
                    "limit_pixels": 20_000_000,
                }
            candidate_valid = reference_valid = both_valid = either_valid = 0
            for row_offset in range(0, height, 512):
                rows = min(512, height - row_offset)
                candidate_chunk = Window(candidate_col, candidate_row + row_offset, width, rows)
                reference_chunk = Window(reference_col, reference_row + row_offset, width, rows)
                candidate_values = candidate.read(1, window=candidate_chunk, masked=False)
                reference_values = reference.read(1, window=reference_chunk, masked=False)
                candidate_mask = candidate.read_masks(1, window=candidate_chunk) > 0
                reference_mask = reference.read_masks(1, window=reference_chunk) > 0
                candidate_mask &= np.isfinite(candidate_values)
                reference_mask &= np.isfinite(reference_values)
                candidate_valid += int(candidate_mask.sum())
                reference_valid += int(reference_mask.sum())
                both_valid += int((candidate_mask & reference_mask).sum())
                either_valid += int((candidate_mask | reference_mask).sum())
            total = width * height
            return {
                "status": "compared",
                "overlap_pixel_count": total,
                "candidate_valid_pixel_count": candidate_valid,
                "reference_valid_pixel_count": reference_valid,
                "both_valid_pixel_count": both_valid,
                "either_valid_pixel_count": either_valid,
                "shared_valid_fraction": round(both_valid / total, 6),
                "jaccard_valid_support": round(both_valid / either_valid, 6)
                if either_valid
                else None,
                "notice": "Compares only finite, non-NoData mask support on the shared native grid. Pixel values and scientific semantics are not compared.",
            }
