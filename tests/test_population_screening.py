from __future__ import annotations

import hashlib
import json

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from heatadapt.population_screening import run_population_weighted_lst_screening


def _write_raster(path, values, *, quantity, units, nodata=-9999.0):
    array = np.asarray(values, dtype="float32")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype="float32",
        crs="EPSG:32736",
        transform=from_origin(500000, 8240060, 30, 30),
        nodata=nodata,
    ) as dataset:
        dataset.write(array, 1)
        dataset.update_tags(1, quantity=quantity, units=units)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inputs(tmp_path):
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    population_hash = _write_raster(
        population,
        [[1, 2], [3, 4]],
        quantity="modelled_population_people_per_cell",
        units="people_per_cell",
    )
    _write_raster(
        lst,
        [[20, 30], [40, 50]],
        quantity="satellite_land_surface_temperature",
        units="degrees_Celsius",
    )
    metadata = tmp_path / "population.tif.json"
    metadata.write_text(
        json.dumps(
            {
                "metadata": {
                    "data_source": "WorldPop",
                    "file_sha256": population_hash,
                },
                "request": {"layer": "population", "year": 2025},
            }
        ),
        encoding="utf-8",
    )
    boundary = tmp_path / "areas.geojson"
    areas = gpd.GeoDataFrame(
        {"area_code": ["A1"]},
        geometry=[box(500000, 8240000, 500060, 8240060)],
        crs="EPSG:32736",
    )
    areas.to_file(boundary, driver="GeoJSON")
    return population, lst, boundary, metadata


def test_screening_writes_auditable_area_result(tmp_path):
    population, lst, boundary, metadata = _inputs(tmp_path)

    report = run_population_weighted_lst_screening(
        population,
        lst,
        boundary,
        metadata,
        tmp_path / "screening.csv",
        tmp_path / "screening.json",
        id_field="area_code",
        minimum_population_support_fraction=0.75,
        confirm_area_boundary_review=True,
    )

    assert report["status"] == "screening_only_review_required"
    assert report["area_count"] == 1
    assert report["areas_meeting_support_threshold"] == 1
    area = report["areas"][0]
    assert area["area_code"] == "A1"
    assert area["population_weighted_lst_celsius"] == pytest.approx(40.0)
    assert area["population_support_fraction"] == pytest.approx(1.0)
    assert area["support_gate"] == "meets_operator_threshold"
    csv_text = (tmp_path / "screening.csv").read_text(encoding="utf-8")
    assert "population_weighted_lst_celsius" in csv_text
    assert "40.0" in csv_text
    saved = json.loads((tmp_path / "screening.json").read_text(encoding="utf-8"))
    assert saved["population_raster_sha256"] == report["population_raster_sha256"]


def test_screening_requires_boundary_review_confirmation(tmp_path):
    population, lst, boundary, metadata = _inputs(tmp_path)
    with pytest.raises(ValueError, match="boundary review confirmation"):
        run_population_weighted_lst_screening(
            population,
            lst,
            boundary,
            metadata,
            tmp_path / "screening.csv",
            tmp_path / "screening.json",
            id_field="area_code",
            minimum_population_support_fraction=0.75,
            confirm_area_boundary_review=False,
        )


def test_screening_preserves_missing_population_support(tmp_path):
    population, lst, boundary, metadata = _inputs(tmp_path)
    with rasterio.open(lst, "r+") as dataset:
        values = dataset.read(1)
        values[:] = -9999.0
        dataset.write(values, 1)

    report = run_population_weighted_lst_screening(
        population,
        lst,
        boundary,
        metadata,
        tmp_path / "screening.csv",
        tmp_path / "screening.json",
        id_field="area_code",
        minimum_population_support_fraction=0.75,
        confirm_area_boundary_review=True,
    )

    area = report["areas"][0]
    assert area["population_weighted_lst_celsius"] is None
    assert area["population_support_fraction"] == 0.0
    assert area["support_gate"] == "below_operator_threshold"
    assert area["status"] == "no_joint_valid_pixels"


def test_screening_rejects_invalid_support_threshold(tmp_path):
    population, lst, boundary, metadata = _inputs(tmp_path)
    with pytest.raises(ValueError, match=r"must be in \(0, 1\]"):
        run_population_weighted_lst_screening(
            population,
            lst,
            boundary,
            metadata,
            tmp_path / "screening.csv",
            tmp_path / "screening.json",
            id_field="area_code",
            minimum_population_support_fraction=0,
            confirm_area_boundary_review=True,
        )


def test_screening_refuses_overwrite_by_default(tmp_path):
    population, lst, boundary, metadata = _inputs(tmp_path)
    csv_output = tmp_path / "screening.csv"
    csv_output.write_text("preserve me", encoding="utf-8")
    with pytest.raises(FileExistsError):
        run_population_weighted_lst_screening(
            population,
            lst,
            boundary,
            metadata,
            csv_output,
            tmp_path / "screening.json",
            id_field="area_code",
            minimum_population_support_fraction=0.75,
            confirm_area_boundary_review=True,
        )
    assert csv_output.read_text(encoding="utf-8") == "preserve me"
