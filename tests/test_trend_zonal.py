from __future__ import annotations

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from heatadapt.trend_zonal import summarise_trends_by_area


def _write(path, values, *, quantity, units, nodata):
    array = np.asarray(values)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype=array.dtype,
        crs="EPSG:32736",
        transform=from_origin(0, 200, 100, 100),
        nodata=nodata,
    ) as dataset:
        dataset.write(array, 1)
        dataset.update_tags(1, quantity=quantity, units=units)


def _inputs(tmp_path):
    import geopandas as gpd

    slope = tmp_path / "slope.tif"
    count = tmp_path / "years.tif"
    r2 = tmp_path / "r2.tif"
    boundary = tmp_path / "areas.geojson"
    _write(
        slope,
        [[1.0, 2.0], [-1.0, -9999.0]],
        quantity="satellite_land_surface_temperature_linear_trend",
        units="degrees_Celsius_per_year",
        nodata=-9999.0,
    )
    _write(
        count,
        np.array([[4, 4], [4, 0]], dtype="uint16"),
        quantity="valid_annual_period_count",
        units="years",
        nodata=0,
    )
    _write(
        r2,
        [[0.9, 0.8], [0.7, -9999.0]],
        quantity="linear_fit_r_squared",
        units="dimensionless",
        nodata=-9999.0,
    )
    frame = gpd.GeoDataFrame(
        {"ward_code": ["A", "B"], "geometry": [box(0, 100, 200, 200), box(0, 0, 200, 100)]},
        crs="EPSG:32736",
    )
    frame.to_file(boundary, driver="GeoJSON")
    return slope, count, r2, boundary


def test_summarises_area_trends_and_keeps_nodata_out_of_denominator(tmp_path):
    slope, count, r2, boundary = _inputs(tmp_path)
    report = summarise_trends_by_area(
        slope,
        count,
        r2,
        boundary,
        id_field="ward_code",
        minimum_years=3,
        minimum_valid_fraction=0.5,
    )
    a, b = report["records"]
    assert a["pixels_in_area"] == 2
    assert a["valid_trend_pixels"] == 2
    assert a["mean_slope_celsius_per_year"] == pytest.approx(1.5)
    assert a["positive_slope_pixels"] == 2
    assert b["pixels_in_area"] == 2
    assert b["valid_trend_pixels"] == 1
    assert b["valid_trend_fraction"] == pytest.approx(0.5)
    assert b["negative_slope_pixels"] == 1


def test_low_area_coverage_is_flagged(tmp_path):
    slope, count, r2, boundary = _inputs(tmp_path)
    report = summarise_trends_by_area(
        slope,
        count,
        r2,
        boundary,
        id_field="ward_code",
        minimum_years=3,
        minimum_valid_fraction=0.75,
    )
    assert report["records"][1]["status"] == "insufficient_coverage"


def test_rejects_mismatched_trend_raster_grid(tmp_path):
    slope, count, r2, boundary = _inputs(tmp_path)
    _write(r2, [[0.9]], quantity="linear_fit_r_squared", units="dimensionless", nodata=-9999.0)
    with pytest.raises(ValueError, match="exact grid"):
        summarise_trends_by_area(
            slope,
            count,
            r2,
            boundary,
            id_field="ward_code",
            minimum_years=3,
            minimum_valid_fraction=0.5,
        )


def test_requires_supported_minimum_years(tmp_path):
    slope, count, r2, boundary = _inputs(tmp_path)
    with pytest.raises(ValueError, match="at least three"):
        summarise_trends_by_area(
            slope,
            count,
            r2,
            boundary,
            id_field="ward_code",
            minimum_years=2,
            minimum_valid_fraction=0.5,
        )


def test_flags_polygon_partly_outside_raster_footprint(tmp_path):
    import geopandas as gpd

    slope, count, r2, boundary = _inputs(tmp_path)
    frame = gpd.GeoDataFrame(
        {"ward_code": ["PARTIAL"], "geometry": [box(-100, 100, 100, 200)]},
        crs="EPSG:32736",
    )
    frame.to_file(boundary, driver="GeoJSON")
    report = summarise_trends_by_area(
        slope,
        count,
        r2,
        boundary,
        id_field="ward_code",
        minimum_years=3,
        minimum_valid_fraction=0.5,
    )
    record = report["records"][0]
    assert record["raster_footprint_fraction"] == pytest.approx(0.5)
    assert record["status"] == "partial_raster_footprint"
