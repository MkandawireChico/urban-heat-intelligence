from __future__ import annotations

import hashlib
import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from heatadapt.population_alignment import align_population_raster_to_grid


def _write_raster(path, values, *, crs, transform, nodata=-99999.0):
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
        transform=transform,
        nodata=nodata,
    ) as dataset:
        dataset.write(array, 1)


def _sidecar(population_path, path, *, boundary_hash=None):
    digest = hashlib.sha256(population_path.read_bytes()).hexdigest()
    value = {
        "metadata": {
            "file_sha256": digest,
            "file_bytes": population_path.stat().st_size,
            "data_source": "WorldPop Global2 R2025A",
        },
        "request": {"layer": "population", "year": 2025, "resolution": "100m"},
        "source_boundary": {"sha256": boundary_hash},
    }
    path.write_text(json.dumps(value), encoding="utf-8")


def test_population_alignment_conserves_population_and_updates_sidecar(tmp_path):
    population = tmp_path / "population.tif"
    target = tmp_path / "target.tif"
    sidecar = tmp_path / "population.tif.json"
    output = tmp_path / "aligned.tif"
    source_transform = from_origin(33.7, -15.8, 0.001, 0.001)
    _write_raster(population, [[1, 3], [0, 2]], crs="EPSG:4326", transform=source_transform)
    # Use a target grid whose projected bounds fully contain the transformed source.
    with rasterio.open(population) as source:
        from rasterio.warp import transform_bounds

        bounds = transform_bounds(source.crs, "EPSG:32736", *source.bounds, densify_pts=21)
    target_width = int(np.ceil((bounds[2] - bounds[0]) / 250))
    target_height = int(np.ceil((bounds[3] - bounds[1]) / 250))
    _write_raster(
        target,
        np.zeros((target_height, target_width)),
        crs="EPSG:32736",
        transform=from_origin(bounds[0], bounds[3], 250, 250),
    )
    _sidecar(population, sidecar)

    report = align_population_raster_to_grid(
        population,
        target,
        output,
        population_metadata_path=sidecar,
    )

    assert report["source_population_sum_people"] == pytest.approx(6)
    assert report["aligned_population_sum_people"] == pytest.approx(6, rel=1e-5)
    assert report["relative_population_sum_error"] <= 1e-5
    with rasterio.open(output) as aligned:
        assert aligned.crs.to_epsg() == 32736
        assert aligned.dtypes[0] == "float64"
        assert aligned.tags(1)["resampling"] == "sum"
    updated = json.loads((tmp_path / "aligned.tif.json").read_text())
    assert updated["metadata"]["file_sha256"] == report["output_sha256"]
    assert updated["request"]["layer"] == "population"
    assert updated["alignment"]["resampling"] == "sum"


def test_population_alignment_rejects_target_that_would_clip_source(tmp_path):
    population = tmp_path / "population.tif"
    target = tmp_path / "target.tif"
    sidecar = tmp_path / "population.json"
    _write_raster(
        population,
        [[1, 2], [3, 4]],
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
    )
    _write_raster(
        target,
        [[0]],
        crs="EPSG:32736",
        transform=from_origin(788000, 8253000, 250, 250),
    )
    _sidecar(population, sidecar)

    with pytest.raises(ValueError, match="fully contain"):
        align_population_raster_to_grid(
            population,
            target,
            tmp_path / "aligned.tif",
            population_metadata_path=sidecar,
        )


def test_population_alignment_rejects_stale_population_sidecar(tmp_path):
    population = tmp_path / "population.tif"
    target = tmp_path / "target.tif"
    sidecar = tmp_path / "population.json"
    _write_raster(
        population,
        [[1, 2], [3, 4]],
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
    )
    _write_raster(
        target,
        np.zeros((10, 10)),
        crs="EPSG:32736",
        transform=from_origin(787000, 8254000, 250, 250),
    )
    _sidecar(population, sidecar)
    sidecar.write_text(sidecar.read_text().replace("population", "other"), encoding="utf-8")

    with pytest.raises(ValueError, match="identify the population"):
        align_population_raster_to_grid(
            population,
            target,
            tmp_path / "aligned.tif",
            population_metadata_path=sidecar,
        )


def test_population_alignment_keeps_valid_zero_population_distinct(tmp_path):
    population = tmp_path / "population.tif"
    target = tmp_path / "target.tif"
    sidecar = tmp_path / "population.json"
    _write_raster(
        population,
        [[0, 0], [0, 0]],
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
    )
    with rasterio.open(population) as source:
        from rasterio.warp import transform_bounds

        bounds = transform_bounds(source.crs, "EPSG:32736", *source.bounds, densify_pts=21)
    width = int(np.ceil((bounds[2] - bounds[0]) / 250))
    height = int(np.ceil((bounds[3] - bounds[1]) / 250))
    _write_raster(
        target,
        np.zeros((height, width)),
        crs="EPSG:32736",
        transform=from_origin(bounds[0], bounds[3], 250, 250),
    )
    _sidecar(population, sidecar)

    report = align_population_raster_to_grid(
        population,
        target,
        tmp_path / "aligned.tif",
        population_metadata_path=sidecar,
    )

    assert report["source_population_sum_people"] == 0
    assert report["aligned_population_sum_people"] == 0
    assert report["source_valid_zero_cells"] == 4


def test_population_alignment_cli_writes_report(tmp_path):
    population = tmp_path / "population.tif"
    target = tmp_path / "target.tif"
    sidecar = tmp_path / "population.json"
    output = tmp_path / "aligned.tif"
    _write_raster(
        population,
        [[1, 2], [3, 4]],
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
    )
    with rasterio.open(population) as source:
        from rasterio.warp import transform_bounds

        bounds = transform_bounds(source.crs, "EPSG:32736", *source.bounds, densify_pts=21)
    width = int(np.ceil((bounds[2] - bounds[0]) / 250))
    height = int(np.ceil((bounds[3] - bounds[1]) / 250))
    _write_raster(
        target,
        np.zeros((height, width)),
        crs="EPSG:32736",
        transform=from_origin(bounds[0], bounds[3], 250, 250),
    )
    _sidecar(population, sidecar)

    from heatadapt.validation import main

    exit_code = main(
        [
            "align-population-raster",
            str(population),
            str(target),
            str(output),
            "--population-metadata-sidecar",
            str(sidecar),
        ]
    )

    assert exit_code == 0
    assert output.exists()
    assert (tmp_path / "aligned.tif.json").exists()


def test_population_alignment_excludes_nodata_but_retains_valid_zero(tmp_path):
    population = tmp_path / "population.tif"
    target = tmp_path / "target.tif"
    sidecar = tmp_path / "population.json"
    _write_raster(
        population,
        [[0, -99999], [3, 2]],
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
    )
    with rasterio.open(population) as source:
        from rasterio.warp import transform_bounds

        bounds = transform_bounds(source.crs, "EPSG:32736", *source.bounds, densify_pts=21)
    width = int(np.ceil((bounds[2] - bounds[0]) / 250))
    height = int(np.ceil((bounds[3] - bounds[1]) / 250))
    _write_raster(
        target,
        np.zeros((height, width)),
        crs="EPSG:32736",
        transform=from_origin(bounds[0], bounds[3], 250, 250),
    )
    _sidecar(population, sidecar)

    report = align_population_raster_to_grid(
        population,
        target,
        tmp_path / "aligned.tif",
        population_metadata_path=sidecar,
    )

    assert report["source_population_sum_people"] == pytest.approx(5)
    assert report["source_valid_cells"] == 3
    assert report["source_valid_zero_cells"] == 1


def test_population_alignment_rejects_finer_target_grid(tmp_path):
    population = tmp_path / "population.tif"
    target = tmp_path / "target.tif"
    sidecar = tmp_path / "population.json"
    _write_raster(
        population,
        [[1, 2], [3, 4]],
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
    )
    with rasterio.open(population) as source:
        from rasterio.warp import transform_bounds

        bounds = transform_bounds(source.crs, "EPSG:32736", *source.bounds, densify_pts=21)
    width = int(np.ceil((bounds[2] - bounds[0]) / 50))
    height = int(np.ceil((bounds[3] - bounds[1]) / 50))
    _write_raster(
        target,
        np.zeros((height, width)),
        crs="EPSG:32736",
        transform=from_origin(bounds[0], bounds[3], 50, 50),
    )
    _sidecar(population, sidecar)

    with pytest.raises(ValueError, match="finer than the WorldPop source"):
        align_population_raster_to_grid(
            population,
            target,
            tmp_path / "aligned.tif",
            population_metadata_path=sidecar,
        )


def test_population_alignment_rejects_grid_finer_in_one_dimension(tmp_path):
    population = tmp_path / "population.tif"
    target = tmp_path / "target.tif"
    sidecar = tmp_path / "population.json"
    _write_raster(
        population,
        [[1, 2], [3, 4]],
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
    )
    with rasterio.open(population) as source:
        from rasterio.warp import transform_bounds

        bounds = transform_bounds(source.crs, "EPSG:32736", *source.bounds, densify_pts=21)
    width = int(np.ceil((bounds[2] - bounds[0]) / 50))
    height = int(np.ceil((bounds[3] - bounds[1]) / 500))
    _write_raster(
        target,
        np.zeros((height, width)),
        crs="EPSG:32736",
        transform=from_origin(bounds[0], bounds[3], 50, 500),
    )
    _sidecar(population, sidecar)

    with pytest.raises(ValueError, match="finer in either dimension"):
        align_population_raster_to_grid(
            population,
            target,
            tmp_path / "aligned.tif",
            population_metadata_path=sidecar,
        )
