from __future__ import annotations

import hashlib
import json

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from heatadapt.population_weighted_lst import summarise_population_weighted_lst_by_area


def _write_pair(
    population_path,
    lst_path,
    population,
    temperature,
    *,
    crs="EPSG:4326",
    lst_transform=None,
):
    transform = from_origin(33.7, -15.8, 0.001, 0.001)
    for path, values in (
        (population_path, population),
        (lst_path, temperature),
    ):
        array = np.asarray(values, dtype="float32")
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=array.shape[1],
            height=array.shape[0],
            count=1,
            dtype="float32",
            crs=crs,
            transform=(
                lst_transform if path == lst_path and lst_transform is not None else transform
            ),
            nodata=-9999.0,
        ) as dataset:
            dataset.write(array, 1)
            if path == lst_path:
                dataset.update_tags(
                    1,
                    units="degrees_Celsius",
                    quantity="satellite_land_surface_temperature",
                )


def _sidecar(population_path, path, *, boundary_hash=None, layer="population"):
    digest = hashlib.sha256(population_path.read_bytes()).hexdigest()
    value = {
        "metadata": {"file_sha256": digest},
        "request": {"layer": layer, "year": 2025},
        "source_boundary": {"sha256": boundary_hash},
    }
    path.write_text(json.dumps(value), encoding="utf-8")


def _areas():
    return gpd.GeoDataFrame(
        {"ward_code": ["A"]},
        geometry=[box(33.7, -15.802, 33.702, -15.8)],
        crs="EPSG:4326",
    )


def test_population_weighted_lst_uses_joint_valid_pixels_and_population_weights(tmp_path):
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    sidecar = tmp_path / "population.json"
    _write_pair(population, lst, [[1, 3], [0, 2]], [[20, 30], [40, -9999]])
    _sidecar(population, sidecar)

    result = summarise_population_weighted_lst_by_area(
        population, lst, _areas(), "ward_code", population_metadata_path=sidecar
    )[0]

    assert result["status"] == "review_required"
    assert result["population_weighted_lst_celsius"] == pytest.approx(27.5)
    assert result["valid_population_people"] == 6.0
    assert result["represented_population_people"] == 4.0
    assert result["population_support_fraction"] == pytest.approx(2 / 3)
    assert result["valid_population_pixels"] == 4
    assert result["joint_valid_pixels"] == 3
    assert result["zero_population_pixels"] == 1
    assert result["temperature_units"] == "degrees_Celsius"


def test_population_weighted_lst_does_not_treat_zero_population_as_nodata(tmp_path):
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    sidecar = tmp_path / "population.json"
    _write_pair(population, lst, [[0, 0], [0, 0]], [[20, 30], [40, 50]])
    _sidecar(population, sidecar)

    result = summarise_population_weighted_lst_by_area(
        population, lst, _areas(), "ward_code", population_metadata_path=sidecar
    )[0]

    assert result["status"] == "zero_population_support"
    assert result["valid_population_pixels"] == 4
    assert result["zero_population_pixels"] == 4
    assert result["valid_population_people"] == 0.0
    assert result["population_weighted_lst_celsius"] is None


def test_population_weighted_lst_rejects_grid_mismatch(tmp_path):
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    sidecar = tmp_path / "population.json"
    _write_pair(
        population,
        lst,
        [[1, 2], [3, 4]],
        [[20, 30], [40, 50]],
        lst_transform=from_origin(33.701, -15.8, 0.001, 0.001),
    )
    _sidecar(population, sidecar)

    with pytest.raises(ValueError, match="exactly matching"):
        summarise_population_weighted_lst_by_area(
            population, lst, _areas(), "ward_code", population_metadata_path=sidecar
        )


def test_population_weighted_lst_rejects_wrong_sidecar_layer(tmp_path):
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    sidecar = tmp_path / "population.json"
    _write_pair(population, lst, [[1, 2], [3, 4]], [[20, 30], [40, 50]])
    _sidecar(population, sidecar, layer="other")

    with pytest.raises(ValueError, match="identify the population"):
        summarise_population_weighted_lst_by_area(
            population, lst, _areas(), "ward_code", population_metadata_path=sidecar
        )


def test_population_weighted_lst_rejects_negative_population(tmp_path):
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    sidecar = tmp_path / "population.json"
    _write_pair(population, lst, [[-1, 2], [3, 4]], [[20, 30], [40, 50]])
    _sidecar(population, sidecar)

    with pytest.raises(ValueError, match="negative values"):
        summarise_population_weighted_lst_by_area(
            population, lst, _areas(), "ward_code", population_metadata_path=sidecar
        )


def test_population_weighted_lst_cli_writes_a_screening_report(tmp_path):
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    sidecar = tmp_path / "population.json"
    boundary = tmp_path / "wards.geojson"
    output = tmp_path / "report.json"
    _write_pair(population, lst, [[1, 3], [0, 2]], [[20, 30], [40, -9999]])
    _areas().to_file(boundary, driver="GeoJSON")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    _sidecar(population, sidecar, boundary_hash=boundary_hash)

    from heatadapt.validation import main

    exit_code = main(
        [
            "summarise-population-weighted-lst",
            str(population),
            str(lst),
            str(boundary),
            "--id-field",
            "ward_code",
            "--population-metadata-sidecar",
            str(sidecar),
            "--output",
            str(output),
        ]
    )

    report = json.loads(output.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert report["record_type"] == "population_weighted_satellite_lst_screening"
    assert report["areas"][0]["population_weighted_lst_celsius"] == pytest.approx(27.5)
    assert "not personal exposure" in " ".join(report["limitations"])


def test_population_weighted_lst_returns_null_when_temperature_support_is_absent(tmp_path):
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    sidecar = tmp_path / "population.json"
    _write_pair(population, lst, [[1, 2], [3, 4]], [[-9999, -9999], [-9999, -9999]])
    _sidecar(population, sidecar)

    result = summarise_population_weighted_lst_by_area(
        population, lst, _areas(), "ward_code", population_metadata_path=sidecar
    )[0]

    assert result["status"] == "no_joint_valid_pixels"
    assert result["valid_population_people"] == 10.0
    assert result["represented_population_people"] == 0.0
    assert result["population_support_fraction"] == 0.0
    assert result["population_weighted_lst_celsius"] is None
