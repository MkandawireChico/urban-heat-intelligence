from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from heatadapt.analysis_readiness import assess_analysis_readiness


def _raster(path, data, *, dtype="float32", nodata=-9999, tags=None):
    array = np.asarray(data, dtype=dtype)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype=dtype,
        crs="EPSG:32736",
        transform=from_origin(0, 200, 100, 100),
        nodata=nodata,
    ) as dst:
        dst.write(array, 1)
        if tags:
            dst.update_tags(1, **tags)


def _fixtures(tmp_path):
    grid = tmp_path / "grid.tif"
    population = tmp_path / "population.tif"
    lst = tmp_path / "lst.tif"
    coverage = tmp_path / "coverage.tif"
    boundary = tmp_path / "areas.geojson"
    pop_sidecar = tmp_path / "population.json"
    lst_sidecar = tmp_path / "lst.json"
    _raster(
        grid,
        [[1, 1], [1, 1]],
        dtype="uint8",
        nodata=None,
        tags={"role": "analysis_grid_template_only"},
    )
    _raster(population, [[10, 0], [20, 30]], tags={"units": "people_per_cell"})
    _raster(
        lst,
        [[30, 31], [32, 33]],
        tags={
            "units": "degrees_Celsius",
            "quantity": "satellite_land_surface_temperature",
        },
    )
    _raster(coverage, [[1, 0.8], [1, 0.5]], tags={"units": "fraction"})
    gpd.GeoDataFrame(
        {"ward_code": ["W1"]}, geometry=[box(0, 0, 200, 200)], crs="EPSG:32736"
    ).to_file(boundary, driver="GeoJSON")
    import hashlib

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    pop_sidecar.write_text(
        json.dumps(
            {
                "metadata": {"file_sha256": sha(population)},
                "alignment": {"output_sha256": sha(population), "target_grid_sha256": sha(grid)},
            }
        )
    )
    lst_sidecar.write_text(
        json.dumps(
            {
                "target_grid_sha256": sha(grid),
                "output_lst_sha256": sha(lst),
                "output_coverage_sha256": sha(coverage),
            }
        )
    )
    return grid, boundary, population, pop_sidecar, lst, lst_sidecar, coverage


def test_readiness_accepts_exact_grids_and_reports_support(tmp_path):
    paths = _fixtures(tmp_path)
    result = assess_analysis_readiness(*paths, id_field="ward_code")
    assert result["overall_status"] == "ready_for_review"
    assert all(result["exact_grid_compatibility"].values())
    area = result["areas"][0]
    assert area["grid_cells"] == 4
    assert area["population_valid_cells"] == 4
    assert area["zero_population_cells"] == 1
    assert area["mean_lst_source_valid_fraction"] == pytest.approx(0.825)


def test_readiness_rejects_stale_population_provenance(tmp_path):
    paths = list(_fixtures(tmp_path))
    paths[2].write_bytes(paths[2].read_bytes() + b"changed")
    import pytest

    with pytest.raises(ValueError, match="checksum"):
        assess_analysis_readiness(*paths, id_field="ward_code")


def test_readiness_rejects_grid_mismatch(tmp_path):
    paths = list(_fixtures(tmp_path))
    _raster(
        paths[4],
        [[30]],
        tags={
            "units": "degrees_Celsius",
            "quantity": "satellite_land_surface_temperature",
        },
    )
    import hashlib

    sidecar = json.loads(paths[5].read_text())
    sidecar["output_lst_sha256"] = hashlib.sha256(paths[4].read_bytes()).hexdigest()
    paths[5].write_text(json.dumps(sidecar))
    import pytest

    with pytest.raises(ValueError, match="grid"):
        assess_analysis_readiness(*paths, id_field="ward_code")
