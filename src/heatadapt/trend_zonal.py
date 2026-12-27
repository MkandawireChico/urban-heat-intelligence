"""Summarise supported per-pixel Landsat temperature trends by planning area."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import geopandas as gpd  # type: ignore[import-untyped]
import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.errors import WindowError  # type: ignore[import-untyped]
from rasterio.features import (
    geometry_mask,  # type: ignore[import-untyped]
    geometry_window,  # type: ignore[import-untyped]
)
from rasterio.windows import transform as window_transform  # type: ignore[import-untyped]
from shapely.geometry import box, mapping  # type: ignore[import-untyped]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def summarise_trends_by_area(
    slope_path: str | Path,
    year_count_path: str | Path,
    r_squared_path: str | Path,
    boundary_path: str | Path,
    *,
    id_field: str,
    minimum_years: int,
    minimum_valid_fraction: float,
    near_zero_threshold_celsius_per_year: float = 0.01,
) -> dict[str, Any]:
    """Summarise supported pixel trends using cell-centre polygon inclusion."""
    paths = [
        Path(value).resolve()
        for value in (slope_path, year_count_path, r_squared_path, boundary_path)
    ]
    slope_file, count_file, r2_file, boundary_file = paths
    if len(set(paths)) != 4:
        raise ValueError("Trend rasters and boundary must be separate files")
    if minimum_years < 3:
        raise ValueError("minimum_years must be at least three")
    if not 0 <= minimum_valid_fraction <= 1:
        raise ValueError("minimum_valid_fraction must be between zero and one")
    if (
        not np.isfinite(near_zero_threshold_celsius_per_year)
        or near_zero_threshold_celsius_per_year < 0
    ):
        raise ValueError("near_zero_threshold must be finite and non-negative")

    areas = gpd.read_file(boundary_file)
    if areas.empty or areas.crs is None:
        raise ValueError("Boundary layer must be non-empty and declare a CRS")
    if id_field not in areas.columns:
        raise ValueError(f"Boundary layer is missing ID field {id_field!r}")
    identifiers = areas[id_field]
    if identifiers.isna().any() or identifiers.astype(str).duplicated().any():
        raise ValueError("Planning area IDs must be non-null and unique")
    if (
        areas.geometry.isna().any()
        or areas.geometry.is_empty.any()
        or not areas.geometry.is_valid.all()
    ):
        raise ValueError("Planning areas must have non-empty valid geometries")
    if not set(areas.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Planning areas must contain only Polygon or MultiPolygon features")

    checksums = {path.name: _sha256(path) for path in paths}
    summaries: list[dict[str, Any]] = []
    with (
        rasterio.open(slope_file) as slope,
        rasterio.open(count_file) as counts,
        rasterio.open(r2_file) as r2,
    ):
        reference = slope
        for source in (slope, counts, r2):
            if source.count != 1 or source.crs is None or source.nodata is None:
                raise ValueError("Each trend raster must have one band, CRS and declared NoData")
            if (source.width, source.height, source.crs, source.transform) != (
                reference.width,
                reference.height,
                reference.crs,
                reference.transform,
            ):
                raise ValueError(
                    "Trend slope, year-count and R-squared rasters must share an exact grid"
                )
        if slope.tags(1).get("units") != "degrees_Celsius_per_year":
            raise ValueError("Slope raster must declare degrees_Celsius_per_year")
        if counts.tags(1).get("quantity") != "valid_annual_period_count":
            raise ValueError("Year-count raster must identify valid annual-period counts")
        if r2.tags(1).get("quantity") != "linear_fit_r_squared":
            raise ValueError("R-squared raster must identify linear fit R-squared")
        projected = areas.to_crs(reference.crs)
        raster_footprint = box(*reference.bounds)
        if reference.crs.is_projected:
            # Keep both geometries in the raster's projected coordinate system.
            # Reprojecting polygon edges independently introduces small boundary
            # approximation errors, which can misclassify fully covered areas.
            footprint_geometries = projected.geometry.tolist()
            footprint_measure = raster_footprint
        else:
            equal_area = projected.to_crs("EPSG:6933")
            footprint_geometries = equal_area.geometry.tolist()
            footprint_measure = (
                gpd.GeoSeries([raster_footprint], crs=reference.crs).to_crs("EPSG:6933").iloc[0]
            )

        for (identifier, geometry), area_measure_geometry in zip(
            zip(identifiers.astype(str).tolist(), projected.geometry.tolist(), strict=True),
            footprint_geometries,
            strict=True,
        ):
            area_size = float(area_measure_geometry.area)
            footprint_fraction = (
                float(area_measure_geometry.intersection(footprint_measure).area / area_size)
                if area_size > 0
                else 0.0
            )
            try:
                window = geometry_window(reference, [mapping(geometry)])
            except WindowError:
                window = None
            if window is None or window.width <= 0 or window.height <= 0:
                summaries.append(
                    {
                        id_field: identifier,
                        "status": "outside_raster",
                        "pixels_in_area": 0,
                        "valid_trend_pixels": 0,
                        "valid_trend_fraction": None,
                        "raster_footprint_fraction": footprint_fraction,
                        "mean_slope_celsius_per_year": None,
                        "median_slope_celsius_per_year": None,
                        "p10_slope_celsius_per_year": None,
                        "p90_slope_celsius_per_year": None,
                        "mean_r_squared": None,
                        "positive_slope_pixels": 0,
                        "negative_slope_pixels": 0,
                        "near_zero_slope_pixels": 0,
                        "mean_valid_years": None,
                        "minimum_valid_fraction": minimum_valid_fraction,
                        "minimum_years_per_pixel": minimum_years,
                        "near_zero_threshold_celsius_per_year": near_zero_threshold_celsius_per_year,
                        "r_squared_interpretation": "descriptive_fit_statistic_not_significance",
                    }
                )
                continue

            inside = geometry_mask(
                [mapping(geometry)],
                out_shape=(int(window.height), int(window.width)),
                transform=window_transform(window, reference.transform),
                invert=True,
                all_touched=False,
            )
            total = int(inside.sum())
            slope_values = slope.read(1, window=window, masked=True)
            year_values = counts.read(1, window=window, masked=True)
            r2_values = r2.read(1, window=window, masked=True)
            slope_data = np.asarray(slope_values.data, dtype=np.float64)
            year_data = np.asarray(year_values.data, dtype=np.float64)
            r2_data = np.asarray(r2_values.data, dtype=np.float64)
            valid = (
                inside
                & ~np.ma.getmaskarray(slope_values)
                & ~np.ma.getmaskarray(year_values)
                & ~np.ma.getmaskarray(r2_values)
                & np.isfinite(slope_data)
                & np.isfinite(year_data)
                & np.isfinite(r2_data)
                & (year_data >= minimum_years)
                & (year_data == np.floor(year_data))
                & (r2_data >= 0)
                & (r2_data <= 1)
            )
            selected = slope_data[valid]
            selected_years = year_data[valid]
            selected_r2 = r2_data[valid]
            valid_count = int(selected.size)
            fraction = valid_count / total if total else None
            status = "no_valid_trend_pixels"
            if valid_count:
                status = "review_required"
                if footprint_fraction < 1.0 - 1e-9:
                    status = "partial_raster_footprint"
                elif fraction is not None and fraction < minimum_valid_fraction:
                    status = "insufficient_coverage"
            summaries.append(
                {
                    id_field: identifier,
                    "status": status,
                    "pixels_in_area": total,
                    "valid_trend_pixels": valid_count,
                    "valid_trend_fraction": fraction,
                    "raster_footprint_fraction": footprint_fraction,
                    "minimum_valid_fraction": minimum_valid_fraction,
                    "minimum_years_per_pixel": minimum_years,
                    "mean_slope_celsius_per_year": float(selected.mean()) if valid_count else None,
                    "median_slope_celsius_per_year": float(np.median(selected))
                    if valid_count
                    else None,
                    "p10_slope_celsius_per_year": float(np.percentile(selected, 10))
                    if valid_count
                    else None,
                    "p90_slope_celsius_per_year": float(np.percentile(selected, 90))
                    if valid_count
                    else None,
                    "mean_r_squared": float(selected_r2.mean()) if valid_count else None,
                    "positive_slope_pixels": int(
                        (selected > near_zero_threshold_celsius_per_year).sum()
                    ),
                    "negative_slope_pixels": int(
                        (selected < -near_zero_threshold_celsius_per_year).sum()
                    ),
                    "near_zero_slope_pixels": int(
                        (np.abs(selected) <= near_zero_threshold_celsius_per_year).sum()
                    ),
                    "near_zero_threshold_celsius_per_year": near_zero_threshold_celsius_per_year,
                    "mean_valid_years": float(selected_years.mean()) if valid_count else None,
                    "r_squared_interpretation": "descriptive_fit_statistic_not_significance",
                }
            )

    status = "review_required"
    if not any(row["valid_trend_pixels"] for row in summaries):
        status = "hold"
    elif any(row["status"] != "review_required" for row in summaries):
        status = "review_required"
    return {
        "record_type": "planning_area_satellite_lst_trend_summary",
        "schema_version": "1.0",
        "status": status,
        "area_count": len(summaries),
        "minimum_years_per_pixel": minimum_years,
        "minimum_valid_fraction": minimum_valid_fraction,
        "near_zero_threshold_celsius_per_year": near_zero_threshold_celsius_per_year,
        "pixel_inclusion_rule": "cell_centre_all_touched_false",
        "checksums": checksums,
        "records": summaries,
        "limitations": [
            "Area summaries describe supported pixel-level linear fits, not statistical significance or confidence intervals.",
            "R-squared is a fit descriptor and is not a test of trend significance.",
            "Averages over pixels do not account for spatial autocorrelation or unequal pixel representativeness.",
            "Coverage is the fraction of cell centres inside each polygon with a valid trend estimate, not population coverage.",
            "Area boundaries and raster support may be incomplete or non-authoritative.",
            "Landsat surface temperature is not air temperature, indoor temperature or personal heat exposure.",
            "No climate attribution, intervention causality, health outcome or ward-level heat-risk inference is produced.",
        ],
    }


def write_summary(
    report: dict[str, Any], json_output: str | Path, csv_output: str | Path, *, force: bool = False
) -> None:
    json_path, csv_path = Path(json_output), Path(csv_output)
    if json_path.resolve() == csv_path.resolve():
        raise ValueError("JSON and CSV outputs must be different files")
    existing = [path for path in (json_path, csv_path) if path.exists()]
    if existing and not force:
        raise FileExistsError(f"Refusing to overwrite existing outputs: {existing}")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    records = report["records"]
    fields = list(records[0]) if records else []
    json_temp = json_path.with_name(f".{json_path.name}.tmp")
    csv_temp = csv_path.with_name(f".{csv_path.name}.tmp")
    try:
        json_temp.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        with csv_temp.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            if fields:
                writer.writeheader()
                writer.writerows(records)
        json_temp.replace(json_path)
        csv_temp.replace(csv_path)
    finally:
        json_temp.unlink(missing_ok=True)
        csv_temp.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slope")
    parser.add_argument("year_count")
    parser.add_argument("r_squared")
    parser.add_argument("boundary")
    parser.add_argument("--id-field", required=True)
    parser.add_argument("--minimum-years", type=int, required=True)
    parser.add_argument("--minimum-valid-fraction", type=float, required=True)
    parser.add_argument("--near-zero-threshold", type=float, default=0.01)
    parser.add_argument("--json-output", required=True)
    parser.add_argument("--csv-output", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = summarise_trends_by_area(
            args.slope,
            args.year_count,
            args.r_squared,
            args.boundary,
            id_field=args.id_field,
            minimum_years=args.minimum_years,
            minimum_valid_fraction=args.minimum_valid_fraction,
            near_zero_threshold_celsius_per_year=args.near_zero_threshold,
        )
        write_summary(report, args.json_output, args.csv_output, force=args.force)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Trend area summary failed: {error}\n")
    print(
        json.dumps(
            {
                "record_type": report["record_type"],
                "status": report["status"],
                "area_count": report["area_count"],
                "json_output": args.json_output,
                "csv_output": args.csv_output,
            },
            indent=2,
        )
    )
    return 0 if report["status"] == "review_required" else 1


if __name__ == "__main__":
    raise SystemExit(main())
