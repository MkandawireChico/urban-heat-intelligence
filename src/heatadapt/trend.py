"""Blockwise multi-year linear trend screening for season-matched Landsat LST."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_manifest(path: Path) -> tuple[list[dict[str, Any]], dict[int, Path], dict[int, Path]]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot read trend manifest: {error}") from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("periods"), list):
        raise ValueError("Manifest must be an object with a periods array")
    periods = manifest["periods"]
    if len(periods) < 3:
        raise ValueError("At least three annual periods are required for trend screening")
    records: list[dict[str, Any]] = []
    lst_paths: dict[int, Path] = {}
    count_paths: dict[int, Path] = {}
    month_sets: list[set[int]] = []
    date_windows: list[tuple[tuple[int, int], tuple[int, int]]] = []
    for item in periods:
        if not isinstance(item, dict):
            raise ValueError("Each period entry must be an object")
        try:
            year = int(item["year"])
            start = date.fromisoformat(item["start_date"])
            end = date.fromisoformat(item["end_date"])
            lst = (path.parent / item["lst_path"]).resolve()
            count = (path.parent / item["count_path"]).resolve()
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Invalid period manifest entry: {error}") from error
        if start.year != year or end.year != year or end < start:
            raise ValueError(
                "Each date window must be valid and contained within its declared year"
            )
        months = set(range(start.month, end.month + 1)) if start.year == end.year else set()
        month_sets.append(months)
        date_windows.append(((start.month, start.day), (end.month, end.day)))
        if year in lst_paths:
            raise ValueError(f"Duplicate annual period: {year}")
        if not lst.is_file() or not count.is_file():
            raise ValueError(f"Missing LST or observation-count file for year {year}")
        expected_lst = item.get("lst_sha256")
        expected_count = item.get("count_sha256")
        if expected_lst and _sha256(lst) != expected_lst:
            raise ValueError(f"LST checksum mismatch for year {year}")
        if expected_count and _sha256(count) != expected_count:
            raise ValueError(f"Observation-count checksum mismatch for year {year}")
        lst_paths[year] = lst
        count_paths[year] = count
        records.append(
            {
                "year": year,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "lst_path": str(lst),
                "count_path": str(count),
                "lst_sha256": _sha256(lst),
                "count_sha256": _sha256(count),
            }
        )
    if len(set(lst_paths)) != len(records):
        raise ValueError("Annual years must be unique")
    all_inputs = list(lst_paths.values()) + list(count_paths.values())
    if len({item.resolve() for item in all_inputs}) != len(all_inputs):
        raise ValueError("Every annual LST and count input must be a distinct file")
    if len(set().union(*month_sets)) == 0 or any(
        months != month_sets[0] for months in month_sets[1:]
    ):
        raise ValueError("All annual periods must cover the same calendar months")
    if any(window != date_windows[0] for window in date_windows[1:]):
        raise ValueError("Annual periods must use identical start and end month/day boundaries")
    years = sorted(lst_paths)
    if years != [record["year"] for record in records]:
        raise ValueError("Manifest periods must be ordered by ascending year")
    if len(years) != len(set(years)):
        raise ValueError("Annual years must be unique")
    return records, lst_paths, count_paths


def calculate_lst_trend(
    manifest_path: str | Path,
    slope_output: str | Path,
    year_count_output: str | Path,
    r_squared_output: str | Path,
    *,
    minimum_observations: int,
    minimum_years: int = 3,
    force: bool = False,
) -> dict[str, Any]:
    """Calculate per-pixel OLS LST slope (°C/year) from annual composites.

    A pixel contributes one annual value only when its annual valid-observation
    count meets the explicit threshold. Trend estimates require minimum_years.
    """
    manifest = Path(manifest_path).resolve()
    if minimum_observations < 1 or minimum_years < 3:
        raise ValueError("minimum_observations must be positive and minimum_years at least 3")
    records, lst_paths, count_paths = _read_manifest(manifest)
    if minimum_years > len(records):
        raise ValueError("minimum_years exceeds the number of annual periods")
    outputs = [
        Path(slope_output).resolve(),
        Path(year_count_output).resolve(),
        Path(r_squared_output).resolve(),
    ]
    if len(set(outputs)) != 3:
        raise ValueError("Slope, year-count and R-squared outputs must be different files")
    inputs = {manifest, *lst_paths.values(), *count_paths.values()}
    if any(output in inputs for output in outputs):
        raise ValueError("Trend outputs must not overwrite the manifest or any input raster")
    existing = [path for path in outputs if path.exists()]
    if existing and not force:
        raise FileExistsError(f"Refusing to overwrite existing outputs: {existing}")

    datasets: list[Any] = []
    count_datasets: list[Any] = []
    temporary = [path.with_name(f".{path.name}.tmp.tif") for path in outputs]
    try:
        for record in records:
            year = record["year"]
            lst = rasterio.open(lst_paths[year])
            count = rasterio.open(count_paths[year])
            datasets.append(lst)
            count_datasets.append(count)
        reference = datasets[0]
        grid = (reference.width, reference.height, reference.crs, reference.transform)
        for lst, count in zip(datasets, count_datasets, strict=True):
            for source in (lst, count):
                if source.count != 1 or source.crs is None or source.nodata is None:
                    raise ValueError(
                        "Every annual raster must have one band, CRS and declared NoData"
                    )
                if (source.width, source.height, source.crs, source.transform) != grid:
                    raise ValueError("All annual LST and count rasters must share an exact grid")
            if count.dtypes[0] not in {"uint8", "uint16", "uint32", "int16", "int32", "int64"}:
                raise ValueError("Observation-count rasters must use an integer data type")
            tags = lst.tags(1)
            if (
                tags.get("units") != "degrees_Celsius"
                or tags.get("quantity") != "satellite_land_surface_temperature"
            ):
                raise ValueError("Annual composites must be tagged as Celsius satellite LST")
        profile = reference.profile.copy()
        profile.update(driver="GTiff", count=1, compress="deflate")
        for path in temporary:
            path.parent.mkdir(parents=True, exist_ok=True)
        valid_trend_pixels = 0
        total_pixels = reference.width * reference.height
        grid_metadata = {
            "crs": str(reference.crs),
            "width": reference.width,
            "height": reference.height,
            "transform": list(reference.transform),
        }
        with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
            with (
                rasterio.open(
                    temporary[0], "w", **{**profile, "dtype": "float32", "nodata": -9999.0}
                ) as slope_dst,
                rasterio.open(
                    temporary[1], "w", **{**profile, "dtype": "uint16", "nodata": 0}
                ) as count_dst,
                rasterio.open(
                    temporary[2], "w", **{**profile, "dtype": "float32", "nodata": -9999.0}
                ) as r2_dst,
            ):
                for _, window in reference.block_windows(1):
                    rows: list[np.ndarray] = []
                    masks: list[np.ndarray] = []
                    for lst, count in zip(datasets, count_datasets, strict=True):
                        values = lst.read(1, window=window, masked=True)
                        observations = count.read(1, window=window, masked=True)
                        data = np.asarray(values.data, dtype=np.float64)
                        counts = np.asarray(observations.data)
                        if np.any((~np.ma.getmaskarray(observations)) & (counts < 0)):
                            raise ValueError("Observation counts must not be negative")
                        valid = (
                            ~np.ma.getmaskarray(values)
                            & np.isfinite(data)
                            & ~np.ma.getmaskarray(observations)
                            & (counts >= minimum_observations)
                        )
                        rows.append(data)
                        masks.append(valid)
                    matrix = np.stack(rows, axis=0)
                    valid = np.stack(masks, axis=0)
                    n = valid.sum(axis=0).astype(np.float64)
                    x = np.asarray([record["year"] for record in records], dtype=np.float64)
                    x3 = x[:, None, None]
                    y = np.where(valid, matrix, 0.0)
                    sx = (valid * x3).sum(axis=0)
                    sy = y.sum(axis=0)
                    sxx = (valid * x3 * x3).sum(axis=0)
                    sxy = (y * x3).sum(axis=0)
                    denominator = n * sxx - sx * sx
                    accepted = (n >= minimum_years) & (denominator > 0)
                    slope = np.full(n.shape, -9999.0, dtype=np.float32)
                    intercept = np.zeros(n.shape, dtype=np.float64)
                    slope_values = np.zeros(n.shape, dtype=np.float64)
                    slope_values[accepted] = (
                        n[accepted] * sxy[accepted] - sx[accepted] * sy[accepted]
                    ) / denominator[accepted]
                    intercept[accepted] = (
                        sy[accepted] - slope_values[accepted] * sx[accepted]
                    ) / n[accepted]
                    slope[accepted] = slope_values[accepted].astype(np.float32)
                    ss_total = np.zeros(n.shape, dtype=np.float64)
                    ss_residual = np.zeros(n.shape, dtype=np.float64)
                    fitted = intercept[None, :, :] + slope_values[None, :, :] * x3
                    ss_total = (
                        np.where(valid, matrix - (sy / np.maximum(n, 1))[None, :, :], 0.0) ** 2
                    ).sum(axis=0)
                    ss_residual = (np.where(valid, matrix - fitted, 0.0) ** 2).sum(axis=0)
                    r2 = np.full(n.shape, -9999.0, dtype=np.float32)
                    variable = accepted & (ss_total > 0)
                    r2[variable] = np.clip(
                        1.0 - ss_residual[variable] / ss_total[variable], 0.0, 1.0
                    )
                    constant = accepted & (ss_total == 0)
                    r2[constant] = 1.0
                    slope_dst.write(slope, 1, window=window)
                    count_values = np.where(accepted, n, 0).astype(np.uint16)
                    count_dst.write(count_values, 1, window=window)
                    count_dst.write_mask(accepted.astype(np.uint8) * 255, window=window)
                    r2_dst.write(r2, 1, window=window)
                    r2_dst.write_mask(accepted.astype(np.uint8) * 255, window=window)
                    valid_trend_pixels += int(accepted.sum())
                common = {
                    "quantity": "satellite_land_surface_temperature_linear_trend",
                    "periods": json.dumps(records, sort_keys=True),
                    "minimum_observations_per_annual_composite": str(minimum_observations),
                    "minimum_years_per_pixel": str(minimum_years),
                    "interpretation": "Descriptive per-pixel ordinary least squares fit; not climate attribution or causal intervention effect",
                }
                slope_dst.update_tags(1, units="degrees_Celsius_per_year", **common)
                count_dst.update_tags(
                    1, **{**common, "units": "years", "quantity": "valid_annual_period_count"}
                )
                r2_dst.update_tags(
                    1, **{**common, "units": "dimensionless", "quantity": "linear_fit_r_squared"}
                )
        for temp, final in zip(temporary, outputs, strict=True):
            temp.replace(final)
    finally:
        for dataset in datasets + count_datasets:
            dataset.close()
        for path in temporary:
            path.unlink(missing_ok=True)

    first_start = date.fromisoformat(records[0]["start_date"])
    first_end = date.fromisoformat(records[0]["end_date"])
    return {
        "record_type": "multi_year_satellite_lst_trend_screening",
        "status": "review_required" if valid_trend_pixels else "hold",
        "period_count": len(records),
        "first_year": records[0]["year"],
        "last_year": records[-1]["year"],
        "calendar_months": sorted(set(range(first_start.month, first_end.month + 1))),
        "annual_window": {
            "start_month_day": first_start.strftime("%m-%d"),
            "end_month_day": first_end.strftime("%m-%d"),
        },
        "minimum_observations_per_period_pixel": minimum_observations,
        "minimum_years_per_pixel": minimum_years,
        "valid_trend_pixels": valid_trend_pixels,
        "valid_trend_fraction": valid_trend_pixels / total_pixels if total_pixels else 0.0,
        "outputs": {
            "slope": str(outputs[0]),
            "year_count": str(outputs[1]),
            "r_squared": str(outputs[2]),
            "sha256": {path.name: _sha256(path) for path in outputs},
        },
        "input_periods": records,
        "grid": grid_metadata,
        "limitations": [
            "The fitted slope is a descriptive linear association, not a statistically tested trend or climate attribution.",
            "Annual composites must use comparable scene selection, processing, QA, temporal windows and measurement units.",
            "Same calendar months do not remove interannual weather variability or sensor and atmospheric differences.",
            "Spatially uneven missing observations can alter which years contribute at each pixel.",
            "Landsat surface temperature is not air temperature, indoor temperature or personal heat exposure.",
            "No intervention causality, health outcome or ward-level heat-risk inference is produced.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("slope_output")
    parser.add_argument("year_count_output")
    parser.add_argument("r_squared_output")
    parser.add_argument("--minimum-observations", type=int, required=True)
    parser.add_argument("--minimum-years", type=int, default=3)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = calculate_lst_trend(
            args.manifest,
            args.slope_output,
            args.year_count_output,
            args.r_squared_output,
            minimum_observations=args.minimum_observations,
            minimum_years=args.minimum_years,
            force=args.force,
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"Temporal trend calculation failed: {error}\n")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "review_required" else 1


if __name__ == "__main__":
    raise SystemExit(main())
