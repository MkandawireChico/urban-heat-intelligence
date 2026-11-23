"""Tests for raster and planning-boundary compatibility diagnostics."""

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from heatadapt.alignment import assess_raster_boundary_compatibility


def _raster(path):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
        nodata=-9999.0,
    ) as dataset:
        dataset.write(np.ones((4, 4), dtype="float32"), 1)


def test_alignment_reports_full_and_partial_area_coverage(tmp_path):
    raster = tmp_path / "surface.tif"
    _raster(raster)
    areas = gpd.GeoDataFrame(
        {"ward_code": ["inside", "partial"]},
        geometry=[
            box(33.7002, -15.8038, 33.7018, -15.8012),
            box(33.702, -15.803, 33.705, -15.801),
        ],
        crs="EPSG:4326",
    )

    report = assess_raster_boundary_compatibility(raster, areas, "ward_code")

    assert report["alignment_status"] == "review_required"
    assert report["crs_matches"] is True
    assert report["areas"][0]["status"] == "within_raster"
    assert report["areas"][0]["area_coverage_fraction"] == 1.0
    assert report["areas"][1]["status"] == "partial_coverage"
    assert 0 < report["areas"][1]["area_coverage_fraction"] < 1
    assert report["limitations"]


def test_alignment_holds_when_all_areas_are_outside_raster(tmp_path):
    raster = tmp_path / "surface.tif"
    _raster(raster)
    areas = gpd.GeoDataFrame(
        {"ward_code": ["outside"]},
        geometry=[box(34.0, -15.9, 34.01, -15.89)],
        crs="EPSG:4326",
    )

    report = assess_raster_boundary_compatibility(raster, areas, "ward_code")

    assert report["alignment_status"] == "hold"
    assert report["areas"][0]["status"] == "outside_raster"
    assert report["areas"][0]["area_coverage_fraction"] == 0.0
    assert report["areas"][0]["valid_data_status"] == "no_raster_pixels"
    assert report["valid_data_assessment"] == "hold"


def test_alignment_records_crs_mismatch_without_changing_source_crs(tmp_path):
    raster = tmp_path / "surface.tif"
    _raster(raster)
    areas = gpd.GeoDataFrame(
        {"ward_code": ["inside"]},
        geometry=[box(33.7002, -15.8038, 33.7018, -15.8012)],
        crs="EPSG:4326",
    ).to_crs("EPSG:3857")
    original_crs = areas.crs

    report = assess_raster_boundary_compatibility(raster, areas, "ward_code")

    assert report["crs_matches"] is False
    assert report["boundary"]["reprojected_in_memory_for_comparison"] is True
    assert report["alignment_status"] == "review_required"
    assert areas.crs == original_crs


def test_alignment_reports_valid_pixel_coverage_separately_from_footprint(tmp_path):
    raster = tmp_path / "partly_nodata.tif"
    values = np.ones((4, 4), dtype="float32")
    values[0, 0] = -9999.0
    values[0, 1] = np.nan
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
        nodata=-9999.0,
    ) as dataset:
        dataset.write(values, 1)
    areas = gpd.GeoDataFrame(
        {"ward_code": ["covered"]},
        geometry=[box(33.7, -15.804, 33.704, -15.8)],
        crs="EPSG:4326",
    )

    report = assess_raster_boundary_compatibility(raster, areas, "ward_code")
    result = report["areas"][0]

    assert result["status"] == "within_raster"
    assert result["area_coverage_fraction"] == 1.0
    assert result["pixels_in_area"] == 16
    assert result["valid_pixels"] == 14
    assert result["nodata_or_nonfinite_pixels"] == 2
    assert result["valid_pixel_fraction"] == 14 / 16
    assert result["valid_data_status"] == "incomplete_valid_data"
    assert result["pixel_inclusion_rule"] == "cell_centre_all_touched_false"
    assert report["valid_data_assessment"] == "review_required"
    assert report["areas_with_valid_data"] == 1


def test_alignment_distinguishes_full_footprint_with_no_valid_data(tmp_path):
    raster = tmp_path / "all_nodata.tif"
    values = np.full((4, 4), -9999.0, dtype="float32")
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
        nodata=-9999.0,
    ) as dataset:
        dataset.write(values, 1)
    areas = gpd.GeoDataFrame(
        {"ward_code": ["empty"]},
        geometry=[box(33.7, -15.804, 33.704, -15.8)],
        crs="EPSG:4326",
    )

    report = assess_raster_boundary_compatibility(raster, areas, "ward_code")
    result = report["areas"][0]

    assert result["status"] == "within_raster"
    assert result["pixels_in_area"] == 16
    assert result["valid_pixels"] == 0
    assert result["valid_pixel_fraction"] == 0.0
    assert result["valid_data_status"] == "no_valid_pixels"
    assert report["valid_data_assessment"] == "hold"
    assert report["areas_with_valid_data"] == 0
