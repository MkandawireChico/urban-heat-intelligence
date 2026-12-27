from __future__ import annotations

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from heatadapt.zonal import summarise_raster_by_area


def _write_raster(path, values, *, nodata=-9999.0):
    array = np.asarray(values, dtype="float32")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype="float32",
        crs="EPSG:32636",
        transform=from_origin(0, 2, 1, 1),
        nodata=nodata,
    ) as dataset:
        dataset.write(array, 1)


def test_summarises_valid_pixels_per_polygon(tmp_path):
    raster = tmp_path / "indicator.tif"
    _write_raster(raster, [[10, 20], [30, -9999]])
    areas = gpd.GeoDataFrame(
        {"area_code": ["north", "south"]},
        geometry=[box(0, 1, 2, 2), box(0, 0, 2, 1)],
        crs="EPSG:32636",
    )

    result = summarise_raster_by_area(raster, areas, "area_code")

    assert result[0]["area_code"] == "north"
    assert result[0]["pixels_in_area"] == 2
    assert result[0]["valid_pixels"] == 2
    assert result[0]["valid_fraction"] == 1.0
    assert result[0]["mean"] == 15.0
    assert result[0]["median"] == 15.0
    assert result[0]["p90"] == 19.0
    assert result[1]["pixels_in_area"] == 2
    assert result[1]["valid_pixels"] == 1
    assert result[1]["valid_fraction"] == 0.5
    assert result[1]["mean"] == 30.0


def test_returns_null_statistics_when_area_has_no_valid_pixels(tmp_path):
    raster = tmp_path / "indicator.tif"
    _write_raster(raster, [[-9999, -9999], [-9999, -9999]])
    areas = gpd.GeoDataFrame(
        {"area_code": ["empty"]},
        geometry=[box(0, 0, 2, 2)],
        crs="EPSG:32636",
    )

    result = summarise_raster_by_area(raster, areas, "area_code")

    assert result[0]["pixels_in_area"] == 4
    assert result[0]["valid_pixels"] == 0
    assert result[0]["valid_fraction"] == 0.0
    assert result[0]["mean"] is None


def test_rejects_duplicate_area_identifiers(tmp_path):
    raster = tmp_path / "indicator.tif"
    _write_raster(raster, [[1, 2], [3, 4]])
    areas = gpd.GeoDataFrame(
        {"area_code": ["same", "same"]},
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
        crs="EPSG:32636",
    )

    import pytest

    with pytest.raises(ValueError, match="must be unique"):
        summarise_raster_by_area(raster, areas, "area_code")


def _write_worldpop_raster(path, values, *, nodata=-99999.0):
    array = np.asarray(values, dtype="float32")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
        nodata=nodata,
    ) as dataset:
        dataset.write(array, 1)


def test_worldpop_population_aggregation_preserves_zero_and_excludes_nodata(tmp_path):
    from heatadapt.zonal import summarise_worldpop_population_by_area

    raster = tmp_path / "worldpop.tif"
    boundary = tmp_path / "wards.geojson"
    _write_worldpop_raster(raster, [[10, 0], [5, -99999]])
    boundary.write_text("boundary bytes", encoding="utf-8")
    areas = gpd.GeoDataFrame(
        {"ward_code": ["A", "B"]},
        geometry=[
            box(33.7, -15.801, 33.701, -15.8),
            box(33.701, -15.802, 33.702, -15.8),
        ],
        crs="EPSG:4326",
    )

    result = summarise_worldpop_population_by_area(
        raster, areas, "ward_code", boundary_file=boundary
    )

    assert result[0]["status"] == "review_required"
    assert result[0]["population_estimate_people"] == 10.0
    assert result[0]["valid_pixels"] == 1
    assert result[0]["zero_population_pixels"] == 0
    assert result[1]["population_estimate_people"] == 0.0
    assert result[1]["valid_pixels"] == 1
    assert result[1]["zero_population_pixels"] == 1
    assert result[1]["raster_sha256"]
    assert result[0]["boundary_sha256"] == result[1]["boundary_sha256"]


def test_worldpop_population_aggregation_returns_null_when_no_valid_cells(tmp_path):
    from heatadapt.zonal import summarise_worldpop_population_by_area

    raster = tmp_path / "worldpop-empty.tif"
    _write_worldpop_raster(raster, [[-99999, -99999]])
    areas = gpd.GeoDataFrame(
        {"ward_code": ["empty"]},
        geometry=[box(33.7, -15.801, 33.702, -15.8)],
        crs="EPSG:4326",
    )

    result = summarise_worldpop_population_by_area(raster, areas, "ward_code")

    assert result[0]["status"] == "no_valid_pixels"
    assert result[0]["population_estimate_people"] is None
    assert result[0]["valid_fraction"] == 0.0


def test_worldpop_population_aggregation_rejects_mismatched_sidecar_hash(tmp_path):
    import json

    import pytest

    from heatadapt.zonal import summarise_worldpop_population_by_area

    raster = tmp_path / "worldpop.tif"
    sidecar = tmp_path / "worldpop.tif.json"
    _write_worldpop_raster(raster, [[10]])
    sidecar.write_text(
        json.dumps(
            {
                "metadata": {"file_sha256": "0" * 64},
                "request": {"layer": "population", "year": 2025},
            }
        ),
        encoding="utf-8",
    )
    areas = gpd.GeoDataFrame(
        {"ward_code": ["A"]},
        geometry=[box(33.7, -15.801, 33.701, -15.8)],
        crs="EPSG:4326",
    )

    with pytest.raises(ValueError, match="sidecar checksum"):
        summarise_worldpop_population_by_area(raster, areas, "ward_code", metadata_path=sidecar)


def test_worldpop_population_aggregation_accepts_flat_sidecar(tmp_path):
    import hashlib
    import json

    import geopandas as gpd
    from shapely.geometry import box

    from heatadapt.zonal import summarise_worldpop_population_by_area

    raster = tmp_path / "worldpop.tif"
    sidecar = tmp_path / "worldpop.tif.json"
    _write_worldpop_raster(raster, [[10, 0], [5, -99999]])
    sidecar.write_text(
        json.dumps(
            {
                "file_sha256": hashlib.sha256(raster.read_bytes()).hexdigest(),
                "data_year": 2024,
                "nominal_resolution": "3 arc-seconds (~100 m at the equator)",
                "population_layer": "constrained population count",
                "provider": "WorldPop",
                "release": "R2025A",
                "dataset_id": "worldpop-malawi-2024",
            }
        ),
        encoding="utf-8",
    )
    areas = gpd.GeoDataFrame(
        {"ward_code": ["A"]},
        geometry=[box(33.701, -15.802, 33.702, -15.8)],
        crs="EPSG:4326",
    )
    boundary = tmp_path / "boundary.geojson"
    areas.to_file(boundary, driver="GeoJSON")

    result = summarise_worldpop_population_by_area(
        raster,
        areas,
        "ward_code",
        metadata_path=sidecar,
        boundary_file=boundary,
    )

    assert result[0]["status"] == "review_required"
    assert result[0]["raster_sha256"] == hashlib.sha256(raster.read_bytes()).hexdigest()
    assert result[0]["data_year"] == 2024
    assert result[0]["resolution"] == "100m"
    assert result[0]["source_product"] == "WorldPop R2025A"


def test_worldpop_population_aggregation_requires_worldpop_geographic_grid(tmp_path):
    import pytest

    from heatadapt.zonal import summarise_worldpop_population_by_area

    raster = tmp_path / "projected.tif"
    _write_raster(raster, [[10]])
    areas = gpd.GeoDataFrame(
        {"ward_code": ["A"]},
        geometry=[box(0, 0, 1, 1)],
        crs="EPSG:32636",
    )

    with pytest.raises(ValueError, match="EPSG:4326"):
        summarise_worldpop_population_by_area(raster, areas, "ward_code")


def _write_landsat_temperature(path, values, *, nodata=-9999.0):
    array = np.asarray(values, dtype="float32")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype="float32",
        crs="EPSG:32636",
        transform=from_origin(0, 2, 1, 1),
        nodata=nodata,
    ) as dataset:
        dataset.write(array, 1)
        dataset.update_tags(
            1,
            units="degrees_Celsius",
            quantity="satellite_land_surface_temperature",
        )


def test_landsat_temperature_summary_reports_coverage_and_distribution(tmp_path):
    from heatadapt.zonal import summarise_landsat_temperature_by_area

    raster = tmp_path / "lst.tif"
    boundary = tmp_path / "wards.geojson"
    boundary.write_text("boundary source bytes", encoding="utf-8")
    _write_landsat_temperature(raster, [[20, 22], [24, -9999]])
    areas = gpd.GeoDataFrame(
        {"ward_code": ["north", "south"]},
        geometry=[box(0, 1, 2, 2), box(0, 0, 2, 1)],
        crs="EPSG:32636",
    )

    result = summarise_landsat_temperature_by_area(
        raster, areas, "ward_code", boundary_file=boundary
    )

    assert result[0]["status"] == "review_required"
    assert result[0]["valid_pixels"] == 2
    assert result[0]["valid_fraction"] == 1.0
    assert result[0]["mean_celsius"] == 21.0
    assert result[0]["median_celsius"] == 21.0
    assert result[0]["p90_celsius"] == 21.8
    assert result[1]["valid_pixels"] == 1
    assert result[1]["valid_fraction"] == 0.5
    assert result[1]["median_celsius"] == 24.0
    assert result[0]["raster_sha256"]
    assert result[0]["boundary_sha256"] == result[1]["boundary_sha256"]


def test_landsat_temperature_summary_requires_pipeline_unit_metadata(tmp_path):
    import pytest

    from heatadapt.zonal import summarise_landsat_temperature_by_area

    raster = tmp_path / "unlabelled.tif"
    _write_raster(raster, [[20, 22]])
    areas = gpd.GeoDataFrame(
        {"ward_code": ["A"]},
        geometry=[box(0, 1, 2, 2)],
        crs="EPSG:32636",
    )

    with pytest.raises(ValueError, match="degrees_Celsius"):
        summarise_landsat_temperature_by_area(raster, areas, "ward_code")


def test_landsat_temperature_summary_returns_null_for_no_valid_pixels(tmp_path):
    from heatadapt.zonal import summarise_landsat_temperature_by_area

    raster = tmp_path / "empty-lst.tif"
    _write_landsat_temperature(raster, [[-9999, -9999]])
    areas = gpd.GeoDataFrame(
        {"ward_code": ["empty"]},
        geometry=[box(0, 1, 2, 2)],
        crs="EPSG:32636",
    )

    result = summarise_landsat_temperature_by_area(raster, areas, "ward_code")

    assert result[0]["status"] == "no_valid_pixels"
    assert result[0]["valid_fraction"] == 0.0
    assert result[0]["median_celsius"] is None


def test_landsat_temperature_summary_applies_explicit_coverage_threshold(tmp_path):
    from heatadapt.zonal import summarise_landsat_temperature_by_area

    raster = tmp_path / "partial-lst.tif"
    _write_landsat_temperature(raster, [[20, -9999], [24, -9999]])
    areas = gpd.GeoDataFrame(
        {"ward_code": ["partial"]},
        geometry=[box(0, 0, 2, 2)],
        crs="EPSG:32636",
    )

    result = summarise_landsat_temperature_by_area(
        raster, areas, "ward_code", minimum_valid_fraction=0.75
    )

    assert result[0]["valid_fraction"] == 0.5
    assert result[0]["minimum_valid_fraction"] == 0.75
    assert result[0]["status"] == "insufficient_coverage"


def test_landsat_temperature_summary_rejects_invalid_coverage_threshold(tmp_path):
    import pytest

    from heatadapt.zonal import summarise_landsat_temperature_by_area

    raster = tmp_path / "lst.tif"
    _write_landsat_temperature(raster, [[20]])
    areas = gpd.GeoDataFrame(
        {"ward_code": ["A"]},
        geometry=[box(0, 1, 1, 2)],
        crs="EPSG:32636",
    )

    with pytest.raises(ValueError, match="between 0 and 1"):
        summarise_landsat_temperature_by_area(
            raster, areas, "ward_code", minimum_valid_fraction=1.5
        )
