"""Tests for raster and planning-boundary compatibility diagnostics."""

import numpy as np
import geopandas as gpd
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
